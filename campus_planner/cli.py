"""Command-line interface.

Examples
    python -m campus_planner places
    python -m campus_planner route "Main Gate" "AR/VR Lab"
    python -m campus_planner route MAIN_GATE ARVR_LAB --accessible --metric time
    python -m campus_planner tour MAIN_GATE LIBRARY CSE_LAB FOOD_COURT FOOTBALL --round-trip
"""
from __future__ import annotations

import argparse
import json
import sys

from .graph import CampusGraph
from .planner import NoRouteError, plan_route, plan_tour


def _fmt_time(s: float) -> str:
    m, s = divmod(int(round(s)), 60)
    return f"{m} min {s:02d} s"


def _print_route(r, g):
    mode = "step-free (wheelchair accessible)" if r.accessible_mode else "standard"
    print(f"Route: {g.nodes[r.path[0]].name} -> {g.nodes[r.path[-1]].name}  [{mode}, by {r.metric}]")
    for i, s in enumerate(r.steps, 1):
        print(f"  {i:2d}. {s['text']}")
    print(f"Total: {r.distance_m:.0f} m, about {_fmt_time(r.time_s)} walking, {len(r.steps)} segments")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="campus_planner", description="Alliance University Virtual Campus Tour Planner")
    p.add_argument("--nodes", help="nodes CSV (default data/campus_nodes.csv)")
    p.add_argument("--edges", help="edges CSV (default data/campus_edges.csv)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("places", help="list places on the map")

    r = sub.add_parser("route", help="shortest route between two places")
    r.add_argument("start"); r.add_argument("end")
    r.add_argument("--accessible", action="store_true", help="avoid stairs (step-free route)")
    r.add_argument("--metric", choices=["distance", "time"], default="distance")
    r.add_argument("--json", action="store_true")

    t = sub.add_parser("tour", help="plan a tour that visits several places")
    t.add_argument("start"); t.add_argument("stops", nargs="+")
    t.add_argument("--accessible", action="store_true")
    t.add_argument("--metric", choices=["distance", "time"], default="distance")
    t.add_argument("--round-trip", action="store_true", help="come back to the start")
    t.add_argument("--method", choices=["auto", "exact", "greedy", "greedy+2opt"], default="auto")

    a = p.parse_args(argv)
    g = CampusGraph.from_csv(a.nodes, a.edges)
    try:
        if a.cmd == "places":
            for n in sorted(g.places(), key=lambda n: n.category):
                fl = f", floor {n.floor}" if n.floor else ""
                print(f"{n.id:<12} {n.name:<38} [{n.category}{fl}]")
        elif a.cmd == "route":
            route = plan_route(g, a.start, a.end, a.accessible, a.metric)
            if a.json:
                print(json.dumps(route.__dict__, indent=2))
            else:
                _print_route(route, g)
        elif a.cmd == "tour":
            tour = plan_tour(g, a.start, a.stops, a.accessible, a.metric, a.round_trip, a.method)
            print("Visiting order: " + " -> ".join(g.nodes[s].name for s in tour.order))
            for leg in tour.legs:
                print()
                _print_route(leg, g)
            print(f"\nTour total: {tour.distance_m:.0f} m, about {_fmt_time(tour.time_s)} ({tour.method})")
    except (KeyError, NoRouteError) as e:
        print(f"error: {e.args[0] if e.args else e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
