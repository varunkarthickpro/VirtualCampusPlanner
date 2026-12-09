"""Benchmark: heap Dijkstra vs array (O(V^2)) Dijkstra vs NetworkX, and tour methods.

Usage:  python scripts/benchmark.py
Writes results/benchmark_dijkstra.csv and results/benchmark_tours.csv
"""
from __future__ import annotations

import csv
import math
import random
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from campus_planner import CampusGraph, plan_tour  # noqa: E402
from campus_planner.algorithms import dijkstra_array, dijkstra_heap  # noqa: E402

try:
    import networkx as nx
except ImportError:  # optional
    nx = None

RESULTS = ROOT / "results"
RESULTS.mkdir(exist_ok=True)


def random_campus(n: int, seed: int, k: int = 4):
    """Connected random 'campus': n points in a square, each joined to its k nearest
    neighbours (like buildings joined by paths); separate pieces are then linked."""
    rnd = random.Random(seed)
    side = 100 * math.sqrt(n)
    pts = [(rnd.uniform(0, side), rnd.uniform(0, side)) for _ in range(n)]
    adj = {i: [] for i in range(n)}
    seen = set()

    def link(i, j):
        if i != j and (min(i, j), max(i, j)) not in seen:
            seen.add((min(i, j), max(i, j)))
            w = math.dist(pts[i], pts[j])
            adj[i].append((j, w)); adj[j].append((i, w))

    # grid bucketing so building the graph stays fast
    cell = side / max(1, int(math.sqrt(n / 4)))
    grid = {}
    for i, p in enumerate(pts):
        grid.setdefault((int(p[0] // cell), int(p[1] // cell)), []).append(i)
    for i, p in enumerate(pts):
        cx, cy = int(p[0] // cell), int(p[1] // cell)
        cand = [j for dx in (-1, 0, 1) for dy in (-1, 0, 1) for j in grid.get((cx + dx, cy + dy), [])]
        for j in sorted(cand, key=lambda j: math.dist(p, pts[j]))[1:k + 1]:
            link(i, j)
    # join any separate components so every node is reachable
    comp, cid = {}, 0
    for s in range(n):
        if s in comp:
            continue
        stack = [s]; comp[s] = cid
        while stack:
            u = stack.pop()
            for v, _ in adj[u]:
                if v not in comp:
                    comp[v] = cid; stack.append(v)
        cid += 1
    reps = {}
    for v, c in comp.items():
        reps.setdefault(c, v)
    r = list(reps.values())
    for a, b in zip(r, r[1:]):
        link(a, b)
    return adj


def timeit(fn, repeats=3):
    ts = []
    for _ in range(repeats):
        t0 = time.perf_counter(); fn(); ts.append(time.perf_counter() - t0)
    return statistics.median(ts) * 1000  # ms


def bench_dijkstra():
    rows = []
    for n in [27, 50, 100, 200, 400, 800, 1600, 3200, 6400]:
        adj = random_campus(n, seed=n)
        e = sum(len(v) for v in adj.values()) // 2
        src = 0
        d_heap, _ = dijkstra_heap(adj, src)
        heap_ms = timeit(lambda: dijkstra_heap(adj, src))
        arr_ms = None
        if n <= 3200:
            d_arr, _ = dijkstra_array(adj, src)
            assert all(abs(d_heap[k] - d_arr[k]) < 1e-6 for k in d_heap), "heap and array disagree"
            arr_ms = timeit(lambda: dijkstra_array(adj, src), repeats=1 if n >= 1600 else 3)
        nx_ms = None
        if nx is not None:
            G = nx.Graph()
            for u, lst in adj.items():
                for v, w in lst:
                    G.add_edge(u, v, weight=w)
            ref = nx.single_source_dijkstra_path_length(G, src)
            assert all(abs(ref[k] - d_heap[k]) < 1e-6 for k in ref), "networkx disagrees"
            nx_ms = timeit(lambda: nx.single_source_dijkstra_path_length(G, src))
        rows.append({"nodes": n, "edges": e, "heap_ms": round(heap_ms, 3),
                     "array_ms": round(arr_ms, 3) if arr_ms is not None else "",
                     "networkx_ms": round(nx_ms, 3) if nx_ms is not None else ""})
        print(rows[-1])
    with open(RESULTS / "benchmark_dijkstra.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    return rows


def bench_tours(trials: int = 40):
    g = CampusGraph.from_csv()
    places = sorted(n.id for n in g.places())
    rnd = random.Random(7)
    rows = []
    for k in [3, 4, 5, 6, 7, 8]:
        for t in range(trials):
            stops = rnd.sample(places, k + 1)
            start, rest = stops[0], stops[1:]
            res = {}
            for method in ["exact", "greedy", "greedy+2opt"]:
                t0 = time.perf_counter()
                tour = plan_tour(g, start, rest, method=method, round_trip=True)
                res[method] = (tour.distance_m, (time.perf_counter() - t0) * 1000)
            opt = res["exact"][0]
            rows.append({"stops": k, "trial": t,
                         "exact_m": opt, "greedy_m": res["greedy"][0], "greedy2opt_m": res["greedy+2opt"][0],
                         "greedy_gap_pct": round(100 * (res["greedy"][0] - opt) / opt, 2),
                         "greedy2opt_gap_pct": round(100 * (res["greedy+2opt"][0] - opt) / opt, 2),
                         "exact_ms": round(res["exact"][1], 2), "greedy_ms": round(res["greedy"][1], 2),
                         "greedy2opt_ms": round(res["greedy+2opt"][1], 2)})
    with open(RESULTS / "benchmark_tours.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    print(f"tour trials: {len(rows)}")
    return rows


if __name__ == "__main__":
    bench_dijkstra()
    bench_tours()
