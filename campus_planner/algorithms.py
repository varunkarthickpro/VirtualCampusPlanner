"""Shortest-path algorithms used by the planner.

All functions work on a plain weighted adjacency list:
    adj = {node: [(neighbour, weight), ...], ...}
so the same code runs on the campus map and on the random graphs used
in the benchmarks.

* dijkstra_heap   - Dijkstra with a binary heap (priority queue), O((V+E) log V)
* dijkstra_array  - textbook Dijkstra with a linear scan for the minimum, O(V^2)
* bfs_fewest_hops - breadth-first search, ignores weights (fewest segments)
* floyd_warshall  - all-pairs shortest paths, O(V^3), used for analysis
"""
from __future__ import annotations

import heapq
import math
from collections import deque

INF = math.inf

Adjacency = dict  # dict[str, list[tuple[str, float]]]


def weighted_adjacency(graph, metric: str = "distance", accessible_only: bool = False) -> Adjacency:
    """Turn a CampusGraph into a plain adjacency list for one metric / mode."""
    adj = {n: [] for n in graph.nodes}
    for u in graph.nodes:
        for v, e in graph.neighbors(u, accessible_only):
            adj[u].append((v, e.weight(metric)))
    return adj


def reconstruct(prev: dict, source, target) -> list:
    if source == target:
        return [source]
    if target not in prev:
        return []
    path = [target]
    while path[-1] != source:
        path.append(prev[path[-1]])
    path.reverse()
    return path


def dijkstra_heap(adj: Adjacency, source, target=None):
    """Return (dist, prev). Stops early once `target` is settled."""
    dist = {source: 0.0}
    prev = {}
    done = set()
    pq = [(0.0, source)]
    while pq:
        d, u = heapq.heappop(pq)
        if u in done:
            continue  # stale queue entry
        done.add(u)
        if u == target:
            break
        for v, w in adj[u]:
            if w < 0:
                raise ValueError("Dijkstra needs non-negative weights")
            nd = d + w
            if nd < dist.get(v, INF):
                dist[v] = nd
                prev[v] = u
                heapq.heappush(pq, (nd, v))
    return dist, prev


def dijkstra_array(adj: Adjacency, source, target=None):
    """O(V^2) Dijkstra: picks the closest unvisited node by scanning all nodes."""
    dist = {n: INF for n in adj}
    dist[source] = 0.0
    prev = {}
    unvisited = set(adj)
    while unvisited:
        u = min(unvisited, key=dist.__getitem__)
        if dist[u] == INF:
            break
        unvisited.remove(u)
        if u == target:
            break
        for v, w in adj[u]:
            nd = dist[u] + w
            if nd < dist[v]:
                dist[v] = nd
                prev[v] = u
    return {k: v for k, v in dist.items() if v < INF}, prev


def bfs_fewest_hops(adj: Adjacency, source, target):
    prev = {}
    seen = {source}
    q = deque([source])
    while q:
        u = q.popleft()
        if u == target:
            break
        for v, _ in adj[u]:
            if v not in seen:
                seen.add(v)
                prev[v] = u
                q.append(v)
    return reconstruct(prev, source, target)


def floyd_warshall(adj: Adjacency):
    nodes = list(adj)
    idx = {n: i for i, n in enumerate(nodes)}
    n = len(nodes)
    d = [[INF] * n for _ in range(n)]
    for i in range(n):
        d[i][i] = 0.0
    for u, lst in adj.items():
        for v, w in lst:
            i, j = idx[u], idx[v]
            if w < d[i][j]:
                d[i][j] = w
    for k in range(n):
        dk = d[k]
        for i in range(n):
            dik = d[i][k]
            if dik == INF:
                continue
            di = d[i]
            for j in range(n):
                nd = dik + dk[j]
                if nd < di[j]:
                    di[j] = nd
    return nodes, d


def path_cost(adj: Adjacency, path: list) -> float:
    total = 0.0
    for a, b in zip(path, path[1:]):
        total += min(w for v, w in adj[a] if v == b)
    return total
