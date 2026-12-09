"""Analysis of the campus graph: routes, accessibility, hubs and weak links."""
from __future__ import annotations

import itertools
import statistics
from collections import Counter

from .algorithms import INF, bfs_fewest_hops, dijkstra_heap, floyd_warshall, path_cost, reconstruct, weighted_adjacency
from .graph import CampusGraph


def graph_summary(g: CampusGraph) -> dict:
    degrees = [len(g.adj[n]) for n in g.nodes]
    types = Counter(e.path_type for e in g.edges)
    return {
        "nodes": len(g.nodes),
        "places": len(g.places()),
        "edges": len(g.edges),
        "total_path_length_m": round(sum(e.distance for e in g.edges), 1),
        "avg_degree": round(statistics.mean(degrees), 2),
        "max_degree": max(degrees),
        "accessible_edges_pct": round(100 * sum(e.accessible for e in g.edges) / len(g.edges), 1),
        "covered_edges_pct": round(100 * sum(e.covered for e in g.edges) / len(g.edges), 1),
        "edge_types": dict(types),
    }


def place_pairs(g: CampusGraph):
    ids = sorted(n.id for n in g.places())
    return list(itertools.combinations(ids, 2))


def all_pairs(g: CampusGraph, metric="distance", accessible=False) -> dict:
    """All-pairs shortest distances with Dijkstra from every node."""
    adj = weighted_adjacency(g, metric, accessible)
    return {s: dijkstra_heap(adj, s)[0] for s in g.nodes}


def verify_against_floyd(g: CampusGraph, metric="distance", accessible=False) -> int:
    """Number of node pairs where Dijkstra and Floyd-Warshall disagree (should be 0)."""
    adj = weighted_adjacency(g, metric, accessible)
    nodes, fw = floyd_warshall(adj)
    dj = all_pairs(g, metric, accessible)
    bad = 0
    for i, a in enumerate(nodes):
        for j, b in enumerate(nodes):
            x, y = fw[i][j], dj[a].get(b, INF)
            if (x == INF) != (y == INF) or (x != INF and abs(x - y) > 1e-6):
                bad += 1
    return bad


def accessibility_detours(g: CampusGraph) -> list[dict]:
    """Extra distance a wheelchair user walks compared with the standard route."""
    std = all_pairs(g, "distance", False)
    acc = all_pairs(g, "distance", True)
    rows = []
    for a, b in place_pairs(g):
        d1, d2 = std[a][b], acc[a].get(b, INF)
        rows.append({"from": a, "to": b, "standard_m": round(d1, 1),
                     "step_free_m": round(d2, 1) if d2 < INF else None,
                     "extra_m": round(d2 - d1, 1) if d2 < INF else None,
                     "extra_pct": round(100 * (d2 - d1) / d1, 1) if d2 < INF else None})
    return rows


def hub_counts(g: CampusGraph, accessible=False) -> Counter:
    """How many place-to-place shortest routes pass THROUGH each node
    (a simple betweenness measure)."""
    adj = weighted_adjacency(g, "distance", accessible)
    c = Counter()
    for a in [n.id for n in g.places()]:
        _, prev = dijkstra_heap(adj, a)
        for b in [n.id for n in g.places()]:
            if a < b:
                for mid in reconstruct(prev, a, b)[1:-1]:
                    c[mid] += 1
    return c


def closeness(g: CampusGraph) -> list[tuple[str, float]]:
    """Average distance from each place to every other place (lower = more central)."""
    ap = all_pairs(g)
    ids = [n.id for n in g.places()]
    out = [(a, statistics.mean(ap[a][b] for b in ids if b != a)) for a in ids]
    return sorted(out, key=lambda x: x[1])


def hops_vs_distance(g: CampusGraph) -> list[dict]:
    """Compare BFS (fewest segments) with Dijkstra (shortest distance)."""
    adj = weighted_adjacency(g)
    rows = []
    for a, b in place_pairs(g):
        bfs_path = bfs_fewest_hops(adj, a, b)
        dist, prev = dijkstra_heap(adj, a, b)
        dj_path = reconstruct(prev, a, b)
        rows.append({"from": a, "to": b, "bfs_hops": len(bfs_path) - 1, "bfs_m": round(path_cost(adj, bfs_path), 1),
                     "dijkstra_hops": len(dj_path) - 1, "dijkstra_m": round(dist[b], 1)})
    return rows


def edge_closure_impact(g: CampusGraph) -> list[dict]:
    """Close one path at a time (repairs, rain, events) and measure the effect."""
    base = all_pairs(g)
    pairs = place_pairs(g)
    base_total = sum(base[a][b] for a, b in pairs)
    out = []
    for i, e in enumerate(g.edges):
        adj = {n: [] for n in g.nodes}
        for j, f in enumerate(g.edges):
            if j != i:
                adj[f.u].append((f.v, f.distance)); adj[f.v].append((f.u, f.distance))
        cut, total, affected = 0, 0.0, 0
        cache = {}
        for a, b in pairs:
            if a not in cache:
                cache[a] = dijkstra_heap(adj, a)[0]
            d = cache[a].get(b, INF)
            if d == INF:
                cut += 1
            else:
                total += d
                if d > base[a][b] + 1e-6:
                    affected += 1
        out.append({"edge": f"{e.u}-{e.v}", "path_type": e.path_type, "pairs_disconnected": cut,
                    "pairs_longer": affected,
                    "avg_increase_m": round((total - base_total) / len(pairs), 2) if cut == 0 else None})
    return sorted(out, key=lambda r: (-r["pairs_disconnected"], -(r["avg_increase_m"] or 0)))
