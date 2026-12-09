"""Campus map stored as a weighted, undirected graph (adjacency list)."""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# Average walking speeds (metres per second) for each kind of path.
WALK_SPEED = {
    "road": 1.3,
    "footpath": 1.3,
    "corridor": 1.2,
    "ramp": 1.0,
    "stairs": 0.6,
    "lift": 1.0,
}
LIFT_WAIT_S = 40.0  # average wait for the lift


@dataclass(frozen=True)
class Node:
    id: str
    name: str
    category: str
    x: float
    y: float
    floor: int
    description: str = ""


@dataclass(frozen=True)
class Edge:
    u: str
    v: str
    distance: float
    path_type: str
    accessible: bool
    covered: bool

    @property
    def time_s(self) -> float:
        t = self.distance / WALK_SPEED.get(self.path_type, 1.3)
        if self.path_type == "lift":
            t += LIFT_WAIT_S
        return t

    def weight(self, metric: str = "distance") -> float:
        if metric == "distance":
            return self.distance
        if metric == "time":
            return self.time_s
        raise ValueError(f"unknown metric {metric!r} (use 'distance' or 'time')")


@dataclass
class CampusGraph:
    nodes: dict[str, Node] = field(default_factory=dict)
    adj: dict[str, list[tuple[str, Edge]]] = field(default_factory=dict)
    edges: list[Edge] = field(default_factory=list)

    # ---------- building ----------
    def add_node(self, node: Node) -> None:
        if node.id in self.nodes:
            raise ValueError(f"duplicate node {node.id}")
        self.nodes[node.id] = node
        self.adj.setdefault(node.id, [])

    def add_edge(self, edge: Edge) -> None:
        for end in (edge.u, edge.v):
            if end not in self.nodes:
                raise KeyError(f"edge refers to unknown node {end}")
        if edge.distance <= 0:
            raise ValueError("edge distance must be positive")
        self.edges.append(edge)
        self.adj[edge.u].append((edge.v, edge))
        self.adj[edge.v].append((edge.u, edge))

    @classmethod
    def from_csv(cls, nodes_csv: Path | str | None = None, edges_csv: Path | str | None = None) -> "CampusGraph":
        nodes_csv = Path(nodes_csv or DATA_DIR / "campus_nodes.csv")
        edges_csv = Path(edges_csv or DATA_DIR / "campus_edges.csv")
        g = cls()
        with open(nodes_csv, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                g.add_node(Node(r["id"], r["name"], r["category"], float(r["x_m"]),
                                float(r["y_m"]), int(r["floor"]), r.get("description", "")))
        with open(edges_csv, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                g.add_edge(Edge(r["from"], r["to"], float(r["distance_m"]), r["path_type"],
                                r["wheelchair_accessible"] == "1", r["covered"] == "1"))
        return g

    # ---------- queries ----------
    def neighbors(self, node_id: str, accessible_only: bool = False):
        for nb, e in self.adj[node_id]:
            if accessible_only and not e.accessible:
                continue
            yield nb, e

    def edge_between(self, u: str, v: str, accessible_only: bool = False, metric: str = "distance") -> Edge:
        """Cheapest edge joining u and v (there may be more than one)."""
        best = None
        for nb, e in self.neighbors(u, accessible_only):
            if nb == v and (best is None or e.weight(metric) < best.weight(metric)):
                best = e
        if best is None:
            raise KeyError(f"no edge {u}-{v}")
        return best

    def resolve(self, key: str) -> str:
        """Accept a node id or (part of) a place name, case-insensitive."""
        if key in self.nodes:
            return key
        k = key.strip().lower()
        for nid in self.nodes:
            if nid.lower() == k:
                return nid
        matches = [n.id for n in self.nodes.values() if k in n.name.lower() or k in n.id.lower()]
        if len(matches) == 1:
            return matches[0]
        if not matches:
            raise KeyError(f"no place matches {key!r}")
        # prefer places where the text is a whole word of the name ("bus" -> Bus Bay, not Business)
        words = [m for m in matches
                 if k in self.nodes[m].name.lower().replace("(", " ").replace(")", " ").replace(",", " ").split()]
        if len(words) == 1:
            return words[0]
        raise KeyError(f"{key!r} is ambiguous: {', '.join(matches)}")

    def places(self):
        """Real destinations (junctions and lift lobbies are hidden from menus)."""
        return [n for n in self.nodes.values() if n.category not in ("junction", "access")]

    def __len__(self) -> int:
        return len(self.nodes)
