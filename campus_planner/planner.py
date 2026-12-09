"""Route and tour planning on top of the shortest-path algorithms."""
from __future__ import annotations

import itertools
from dataclasses import dataclass, field

from .algorithms import dijkstra_heap, reconstruct, weighted_adjacency
from .graph import CampusGraph


@dataclass
class Route:
    path: list[str]
    distance_m: float
    time_s: float
    accessible_mode: bool
    metric: str
    steps: list[dict] = field(default_factory=list)

    @property
    def found(self) -> bool:
        return bool(self.path)

    @property
    def minutes(self) -> float:
        return self.time_s / 60


class NoRouteError(Exception):
    pass


def _directions(graph: CampusGraph, path: list[str], accessible: bool, metric: str) -> list[dict]:
    steps = []
    for a, b in zip(path, path[1:]):
        e = graph.edge_between(a, b, accessible, metric)
        na, nb = graph.nodes[a], graph.nodes[b]
        if e.path_type == "lift":
            how = f"Take the lift to floor {nb.floor}" if nb.floor else "Take the lift down to the ground floor"
        elif e.path_type == "stairs":
            how = "Take the steps"
        elif e.path_type == "ramp":
            how = "Use the ramp"
        else:
            how = "Walk along the " + e.path_type
        steps.append({
            "from": a, "to": b, "from_name": na.name, "to_name": nb.name,
            "path_type": e.path_type, "distance_m": e.distance, "time_s": round(e.time_s, 1),
            "covered": e.covered,
            "text": (f"{how} and go to {nb.name} ({e.distance:.0f} m incl. vertical)" if e.path_type == "lift"
                     else f"{how} to {nb.name} ({e.distance:.0f} m)"),
        })
    return steps


def plan_route(graph: CampusGraph, start: str, end: str, accessible: bool = False,
               metric: str = "distance") -> Route:
    """Shortest route between two places. `metric` is 'distance' or 'time'."""
    s, t = graph.resolve(start), graph.resolve(end)
    adj = weighted_adjacency(graph, metric, accessible)
    dist, prev = dijkstra_heap(adj, s, t)
    path = reconstruct(prev, s, t)
    if not path:
        raise NoRouteError(f"no {'step-free ' if accessible else ''}route from {s} to {t}")
    steps = _directions(graph, path, accessible, metric)
    return Route(path=path,
                 distance_m=round(sum(x["distance_m"] for x in steps), 1),
                 time_s=round(sum(x["time_s"] for x in steps), 1),
                 accessible_mode=accessible, metric=metric, steps=steps)


# ---------------------------------------------------------------- tours ----

@dataclass
class Tour:
    order: list[str]           # stops in visiting order (start first)
    legs: list[Route]
    distance_m: float
    time_s: float
    method: str

    @property
    def full_path(self) -> list[str]:
        out = []
        for leg in self.legs:
            out.extend(leg.path if not out else leg.path[1:])
        return out


def _cost_matrix(graph, stops, accessible, metric):
    adj = weighted_adjacency(graph, metric, accessible)
    m = {}
    for a in stops:
        dist, _ = dijkstra_heap(adj, a)
        for b in stops:
            if b not in dist:
                raise NoRouteError(f"{b} cannot be reached from {a}")
            m[a, b] = dist[b]
    return m


def _tour_cost(order, m, round_trip):
    c = sum(m[a, b] for a, b in zip(order, order[1:]))
    return c + (m[order[-1], order[0]] if round_trip else 0)


def _nearest_neighbour(start, rest, m):
    order, left = [start], set(rest)
    while left:
        nxt = min(left, key=lambda s: (m[order[-1], s], s))
        order.append(nxt)
        left.remove(nxt)
    return order


def _two_opt(order, m, round_trip):
    best = order[:]
    improved = True
    while improved:
        improved = False
        for i in range(1, len(best) - 1):
            for j in range(i + 1, len(best)):
                cand = best[:i] + best[i:j + 1][::-1] + best[j + 1:]
                if _tour_cost(cand, m, round_trip) + 1e-9 < _tour_cost(best, m, round_trip):
                    best, improved = cand, True
    return best


def plan_tour(graph: CampusGraph, start: str, stops: list[str], accessible: bool = False,
              metric: str = "distance", round_trip: bool = False, method: str = "auto") -> Tour:
    """Order the stops to keep the walk short.

    method: 'exact' (tries every order, fine up to ~8 stops), 'greedy'
    (nearest neighbour), 'greedy+2opt' or 'auto' (exact when small).
    """
    start = graph.resolve(start)
    rest = list(dict.fromkeys(graph.resolve(s) for s in stops if graph.resolve(s) != start))
    m = _cost_matrix(graph, [start] + rest, accessible, metric)
    if method == "auto":
        method = "exact" if len(rest) <= 8 else "greedy+2opt"
    if method == "exact":
        best = min(([start, *p] for p in itertools.permutations(rest)),
                   key=lambda o: _tour_cost(o, m, round_trip), default=[start])
    elif method == "greedy":
        best = _nearest_neighbour(start, rest, m)
    elif method == "greedy+2opt":
        best = _two_opt(_nearest_neighbour(start, rest, m), m, round_trip)
    else:
        raise ValueError(f"unknown method {method}")
    seq = best + ([start] if round_trip else [])
    legs = [plan_route(graph, a, b, accessible, metric) for a, b in zip(seq, seq[1:])]
    return Tour(order=seq, legs=legs,
                distance_m=round(sum(l.distance_m for l in legs), 1),
                time_s=round(sum(l.time_s for l in legs), 1), method=method)
