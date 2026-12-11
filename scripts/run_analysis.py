"""Run every analysis on the campus map and draw the charts.

Usage:  python scripts/run_analysis.py      (run scripts/benchmark.py first for timing charts)
Outputs go to results/ (CSV + summary.md) and results/charts/ (PNG).
"""
from __future__ import annotations

import csv
import json
import statistics
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from campus_planner import CampusGraph, plan_route  # noqa: E402
from campus_planner import analysis as A  # noqa: E402

RES = ROOT / "results"
CH = RES / "charts"
CH.mkdir(parents=True, exist_ok=True)

BLUE, ORANGE, GREEN, GREY, RED = "#2a6f97", "#e07a1f", "#2e8b57", "#9aa5b1", "#c0392b"
plt.rcParams.update({"figure.dpi": 130, "font.size": 9, "axes.spines.top": False, "axes.spines.right": False})

CAT_COLOURS = {"entry": "#555", "transport": "#777", "service": "#8e44ad", "junction": "#bbb", "admin": "#34495e",
               "academic": BLUE, "lab": "#1abc9c", "access": "#bbb", "event": ORANGE, "food": "#d35400",
               "hostel": "#7f8c8d", "sports": GREEN}


LABEL_OFFSETS = {"ACAD_A": (-62, -14), "CSE_LAB": (-30, 22), "ARVR_LAB": (8, 30), "ACAD_B": (4, -11),
                 "AMPHI": (-40, -12), "HOSTEL_G": (4, -11)}


def write_csv(name, rows):
    with open(RES / name, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)


def draw_map(g, ax, routes=(), title=""):
    for e in g.edges:
        a, b = g.nodes[e.u], g.nodes[e.v]
        style = dict(color=GREY, lw=1.2, zorder=1)
        if e.path_type == "stairs":
            style.update(ls=(0, (2, 2)), color=RED, lw=1.2)
        elif e.path_type in ("lift", "ramp"):
            style.update(color=GREEN, lw=1.4)
        ax.plot([a.x, b.x], [a.y, b.y], **style)
    for path, colour, label, off in routes:
        xs = [g.nodes[n].x + off for n in path]; ys = [g.nodes[n].y + off for n in path]
        ax.plot(xs, ys, color=colour, lw=4, alpha=.75, zorder=2, label=label, solid_capstyle="round")
    for n in g.nodes.values():
        small = n.category in ("junction", "access")
        ax.scatter(n.x, n.y, s=18 if small else 55, color=CAT_COLOURS.get(n.category, "#333"), zorder=3,
                   edgecolor="white", lw=.8)
        if not small:
            lbl = n.name.split(" (")[0] + (f" (F{n.floor})" if n.floor and n.id != "ARVR_LAB" else "")
            off = LABEL_OFFSETS.get(n.id, (4, 5))
            ax.annotate(lbl, (n.x, n.y), xytext=off, textcoords="offset points", fontsize=6.5, zorder=4,
                        arrowprops=dict(arrowstyle="-", color="#999", lw=.5) if n.id in LABEL_OFFSETS else None)
    ax.set_aspect("equal"); ax.set_xlabel("metres (east)"); ax.set_ylabel("metres (north)")
    ax.set_title(title, fontsize=10, loc="left")
    ax.plot([], [], color=RED, ls=(0, (2, 2)), label="steps (not step-free)")
    ax.plot([], [], color=GREEN, label="ramp / lift")
    ax.legend(loc="upper left", fontsize=7, frameon=False)


def main():
    g = CampusGraph.from_csv()
    summary = {}

    # 1. graph facts
    summary["graph"] = A.graph_summary(g)

    # 2. correctness: Dijkstra vs Floyd-Warshall on every pair, both modes, both metrics
    summary["dijkstra_vs_floyd_mismatches"] = sum(
        A.verify_against_floyd(g, m, acc) for m in ("distance", "time") for acc in (False, True))

    # 3. accessibility detours
    det = A.accessibility_detours(g)
    write_csv("accessibility_detours.csv", det)
    reach = [r for r in det if r["extra_m"] is not None]
    longer = [r for r in reach if r["extra_m"] > 0.05]
    worst = sorted(longer, key=lambda r: -r["extra_pct"])[:10]
    summary["accessibility"] = {
        "place_pairs": len(det), "step_free_reachable": len(reach),
        "pairs_needing_detour": len(longer),
        "pct_pairs_needing_detour": round(100 * len(longer) / len(det), 1),
        "avg_extra_m_when_detour": round(statistics.mean(r["extra_m"] for r in longer), 1) if longer else 0,
        "max_extra_pct": worst[0] if worst else None, "top10": worst,
    }

    # 4. hubs and central places
    hubs = A.hub_counts(g)
    summary["top_hubs"] = [(n, g.nodes[n].name, c) for n, c in hubs.most_common(8)]
    clo = A.closeness(g)
    summary["most_central_places"] = [(n, g.nodes[n].name, round(d, 1)) for n, d in clo[:5]]
    summary["least_central_places"] = [(n, g.nodes[n].name, round(d, 1)) for n, d in clo[-3:]]

    # 5. BFS vs Dijkstra
    hv = A.hops_vs_distance(g)
    write_csv("bfs_vs_dijkstra.csv", hv)
    diff = [r for r in hv if r["bfs_m"] > r["dijkstra_m"] + 0.05]
    summary["bfs_vs_dijkstra"] = {
        "pairs": len(hv), "bfs_path_longer": len(diff),
        "avg_extra_m": round(statistics.mean(r["bfs_m"] - r["dijkstra_m"] for r in diff), 1) if diff else 0,
        "max_extra_m": round(max((r["bfs_m"] - r["dijkstra_m"] for r in diff), default=0), 1)}

    # 6. distance vs time metric
    dif_metric = 0
    for a, b in A.place_pairs(g):
        if plan_route(g, a, b, metric="distance").path != plan_route(g, a, b, metric="time").path:
            dif_metric += 1
    summary["distance_vs_time_routes_differ"] = dif_metric

    # 7. closures
    clos = A.edge_closure_impact(g)
    write_csv("edge_closure_impact.csv", clos)
    summary["critical_paths"] = clos[:8]

    # 8. sample routes
    samples = [("MAIN_GATE", "ARVR_LAB"), ("HOSTEL_G", "CSE_LAB"), ("BUS_BAY", "LIBRARY"),
               ("HOSTEL_B", "AUDITORIUM"), ("ACAD_B", "FOOTBALL"), ("PARKING", "AMPHI")]
    srows = []
    for a, b in samples:
        r1, r2 = plan_route(g, a, b), plan_route(g, a, b, accessible=True)
        srows.append({"from": g.nodes[a].name, "to": g.nodes[b].name,
                      "standard_m": r1.distance_m, "standard_min": round(r1.minutes, 1), "standard_segments": len(r1.steps),
                      "step_free_m": r2.distance_m, "step_free_min": round(r2.minutes, 1), "step_free_segments": len(r2.steps),
                      "standard_path": " > ".join(r1.path), "step_free_path": " > ".join(r2.path)})
    write_csv("sample_routes.csv", srows)
    summary["sample_routes"] = srows

    (RES / "summary.json").write_text(json.dumps(summary, indent=2, default=str))

    # ------------------------------------------------------------- charts
    fig, ax = plt.subplots(figsize=(9, 5.4))
    draw_map(g, ax, title=f"Alliance University Central Campus as a graph ({len(g.nodes)} nodes, {len(g.edges)} paths)")
    fig.tight_layout(); fig.savefig(CH / "campus_map.png"); plt.close(fig)

    # route comparison: the pair with the biggest detour
    big = max(longer, key=lambda r: r["extra_m"])
    a, b = big["from"], big["to"]
    r1, r2 = plan_route(g, a, b), plan_route(g, a, b, accessible=True)
    fig, ax = plt.subplots(figsize=(9, 5.4))
    draw_map(g, ax, routes=[(r1.path, BLUE, f"shortest: {r1.distance_m:.0f} m", -3),
                            (r2.path, ORANGE, f"step-free: {r2.distance_m:.0f} m", 3)],
             title=f"{g.nodes[a].name} to {g.nodes[b].name}: shortest vs step-free route")
    fig.tight_layout(); fig.savefig(CH / "route_comparison.png"); plt.close(fig)

    r = plan_route(g, "MAIN_GATE", "ARVR_LAB"); ra = plan_route(g, "MAIN_GATE", "ARVR_LAB", accessible=True)
    fig, ax = plt.subplots(figsize=(9, 5.4))
    draw_map(g, ax, routes=[(r.path, BLUE, f"shortest (stairs): {r.distance_m:.0f} m, {r.minutes:.1f} min", -3),
                            (ra.path, ORANGE, f"step-free (lift): {ra.distance_m:.0f} m, {ra.minutes:.1f} min", 3)],
             title="Main Gate to AR/VR Lab")
    fig.tight_layout(); fig.savefig(CH / "route_gate_to_arvr.png"); plt.close(fig)

    # detour distribution
    fig, ax = plt.subplots(figsize=(6.5, 3.4))
    vals = [r["extra_pct"] for r in reach]
    bins = [-0.001, 0.001, 5, 10, 20, 40, 100, 200]
    labels = ["0%", "0-5%", "5-10%", "10-20%", "20-40%", "40-100%", ">100%"]
    counts = [sum(1 for v in vals if lo < v <= hi) for lo, hi in zip(bins, bins[1:])]
    ax.bar(labels, counts, color=[GREY] + [ORANGE] * 6)
    for i, c in enumerate(counts):
        ax.text(i, c + 3, str(c), ha="center", fontsize=8)
    ax.set_ylabel("place pairs"); ax.set_title(f"Extra distance on the step-free route (all {len(det)} place pairs)", loc="left", fontsize=10)
    fig.tight_layout(); fig.savefig(CH / "accessibility_detours.png"); plt.close(fig)

    # hubs
    top = hubs.most_common(10)
    fig, ax = plt.subplots(figsize=(6.5, 3.6))
    ax.barh([g.nodes[n].name.split(" (")[0] for n, _ in top][::-1], [c for _, c in top][::-1], color=BLUE)
    ax.set_xlabel("place-to-place shortest routes passing through")
    ax.set_title("Busiest points on campus (route betweenness)", loc="left", fontsize=10)
    fig.tight_layout(); fig.savefig(CH / "hubs.png"); plt.close(fig)

    # closures
    top = [c for c in clos if c["pairs_disconnected"] == 0][:10]
    fig, ax = plt.subplots(figsize=(6.5, 3.6))
    ax.barh([c["edge"].replace("_", " ") for c in top][::-1], [c["avg_increase_m"] for c in top][::-1], color=ORANGE)
    ax.set_xlabel("average extra metres per trip if this path is closed")
    ax.set_title("Most important single paths", loc="left", fontsize=10)
    fig.tight_layout(); fig.savefig(CH / "path_closure_impact.png"); plt.close(fig)

    # benchmarks
    bfile = RES / "benchmark_dijkstra.csv"
    if bfile.exists():
        rows = list(csv.DictReader(open(bfile)))
        n = [int(r["nodes"]) for r in rows]
        fig, ax = plt.subplots(figsize=(6.5, 3.6))
        ax.plot(n, [float(r["heap_ms"]) for r in rows], "o-", color=BLUE, label="Dijkstra + binary heap (ours)")
        arr = [(int(r["nodes"]), float(r["array_ms"])) for r in rows if r["array_ms"]]
        ax.plot(*zip(*arr), "s-", color=ORANGE, label="Dijkstra with array scan O(V²) (ours)")
        nxr = [(int(r["nodes"]), float(r["networkx_ms"])) for r in rows if r["networkx_ms"]]
        if nxr:
            ax.plot(*zip(*nxr), "^--", color=GREY, label="NetworkX (reference)")
        ax.set_xscale("log"); ax.set_yscale("log"); ax.set_xlabel("nodes in graph"); ax.set_ylabel("time per run (ms)")
        ax.axvline(27, color=GREEN, lw=.8, ls=":"); ax.text(29, ax.get_ylim()[1] * .5, "our campus", color=GREEN, fontsize=7)
        ax.legend(frameon=False, fontsize=7.5); ax.set_title("Single-source Dijkstra running time", loc="left", fontsize=10)
        fig.tight_layout(); fig.savefig(CH / "dijkstra_runtime.png"); plt.close(fig)

    tfile = RES / "benchmark_tours.csv"
    if tfile.exists():
        rows = list(csv.DictReader(open(tfile)))
        ks = sorted({int(r["stops"]) for r in rows})
        def avg(col, k): return statistics.mean(float(r[col]) for r in rows if int(r["stops"]) == k)
        fig, (a1, a2) = plt.subplots(1, 2, figsize=(8, 3.3))
        a1.plot(ks, [avg("greedy_gap_pct", k) for k in ks], "o-", color=ORANGE, label="nearest neighbour")
        a1.plot(ks, [avg("greedy2opt_gap_pct", k) for k in ks], "s-", color=BLUE, label="nearest neighbour + 2-opt")
        a1.set_xlabel("stops in tour"); a1.set_ylabel("% longer than best tour"); a1.legend(frameon=False, fontsize=7)
        a1.set_title("Tour length vs exact optimum", loc="left", fontsize=9)
        a2.plot(ks, [avg("exact_ms", k) for k in ks], "o-", color=RED, label="exact (all orders)")
        a2.plot(ks, [avg("greedy2opt_ms", k) for k in ks], "s-", color=BLUE, label="greedy + 2-opt")
        a2.set_yscale("log"); a2.set_xlabel("stops in tour"); a2.set_ylabel("ms per tour"); a2.legend(frameon=False, fontsize=7)
        a2.set_title("Planning time", loc="left", fontsize=9)
        fig.tight_layout(); fig.savefig(CH / "tour_methods.png"); plt.close(fig)
        summary["tours"] = {k: {"greedy_gap_pct": round(avg("greedy_gap_pct", k), 2),
                                "greedy2opt_gap_pct": round(avg("greedy2opt_gap_pct", k), 2),
                                "exact_ms": round(avg("exact_ms", k), 2), "greedy2opt_ms": round(avg("greedy2opt_ms", k), 2),
                                "pct_trials_greedy2opt_optimal": round(100 * sum(1 for r in rows if int(r["stops"]) == k and float(r["greedy2opt_gap_pct"]) < 0.01) / sum(1 for r in rows if int(r["stops"]) == k), 1)}
                            for k in ks}
        (RES / "summary.json").write_text(json.dumps(summary, indent=2, default=str))

    print(json.dumps({k: v for k, v in summary.items() if k not in ("sample_routes",)}, indent=1, default=str)[:6000])


if __name__ == "__main__":
    main()
