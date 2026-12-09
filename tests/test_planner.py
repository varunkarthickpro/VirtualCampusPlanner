import itertools
import random

import pytest

from campus_planner import CampusGraph, Edge, Node, NoRouteError, plan_route, plan_tour
from campus_planner.algorithms import (bfs_fewest_hops, dijkstra_array, dijkstra_heap, floyd_warshall,
                                       reconstruct, weighted_adjacency)
from campus_planner.analysis import accessibility_detours, verify_against_floyd
from campus_planner.cli import main as cli_main


@pytest.fixture(scope="module")
def g():
    return CampusGraph.from_csv()


def tiny():
    """A - B - C plus a long direct A - C path, and stairs B - D."""
    t = CampusGraph()
    for i, n in enumerate("ABCD"):
        t.add_node(Node(n, n, "place", i * 10, 0, 0))
    t.add_edge(Edge("A", "B", 10, "footpath", True, False))
    t.add_edge(Edge("B", "C", 10, "footpath", True, False))
    t.add_edge(Edge("A", "C", 25, "road", True, False))
    t.add_edge(Edge("B", "D", 5, "stairs", False, False))
    return t


# ---------------------------------------------------------------- data ----

def test_map_loads(g):
    assert len(g.nodes) == 27 and len(g.edges) == 46


def test_every_edge_positive_and_known(g):
    for e in g.edges:
        assert e.distance > 0 and e.u in g.nodes and e.v in g.nodes


def test_map_connected_in_both_modes(g):
    for acc in (False, True):
        dist, _ = dijkstra_heap(weighted_adjacency(g, accessible_only=acc), "MAIN_GATE")
        assert set(dist) == set(g.nodes)


def test_stairs_are_never_accessible(g):
    assert all(not e.accessible for e in g.edges if e.path_type == "stairs")


# ------------------------------------------------------------ algorithms ----

def test_dijkstra_picks_shorter_two_hop_path():
    adj = weighted_adjacency(tiny())
    dist, prev = dijkstra_heap(adj, "A")
    assert dist["C"] == 20 and reconstruct(prev, "A", "C") == ["A", "B", "C"]


def test_bfs_takes_fewest_hops():
    assert bfs_fewest_hops(weighted_adjacency(tiny()), "A", "C") == ["A", "C"]


def test_accessible_mode_drops_stairs():
    t = tiny()
    with pytest.raises(NoRouteError):
        plan_route(t, "A", "D", accessible=True)
    assert plan_route(t, "A", "D").path == ["A", "B", "D"]


def test_same_start_and_end(g):
    r = plan_route(g, "LIBRARY", "LIBRARY")
    assert r.path == ["LIBRARY"] and r.distance_m == 0


@pytest.mark.parametrize("seed", range(5))
def test_heap_array_floyd_agree_on_random_graphs(seed):
    rnd = random.Random(seed)
    n = 40
    adj = {i: [] for i in range(n)}
    for i in range(1, n):  # spanning tree keeps it connected
        j, w = rnd.randrange(i), rnd.uniform(1, 50)
        adj[i].append((j, w)); adj[j].append((i, w))
    for _ in range(60):
        i, j, w = rnd.randrange(n), rnd.randrange(n), rnd.uniform(1, 50)
        if i != j:
            adj[i].append((j, w)); adj[j].append((i, w))
    nodes, fw = floyd_warshall(adj)
    for s in range(0, n, 7):
        h, _ = dijkstra_heap(adj, s)
        a, _ = dijkstra_array(adj, s)
        for t in range(n):
            assert h[t] == pytest.approx(a[t]) == pytest.approx(fw[nodes.index(s)][nodes.index(t)])


def test_campus_dijkstra_matches_floyd(g):
    for metric, acc in itertools.product(("distance", "time"), (False, True)):
        assert verify_against_floyd(g, metric, acc) == 0


def test_negative_weight_rejected():
    with pytest.raises(ValueError):
        dijkstra_heap({"a": [("b", -1)], "b": []}, "a")


# --------------------------------------------------------------- planner ----

def test_gate_to_arvr_standard_uses_stairs(g):
    r = plan_route(g, "Main Gate", "AR/VR Lab")
    assert r.path[0] == "MAIN_GATE" and r.path[-1] == "ARVR_LAB"
    assert any(s["path_type"] == "stairs" for s in r.steps)


def test_gate_to_arvr_step_free_uses_lift(g):
    r = plan_route(g, "MAIN_GATE", "ARVR_LAB", accessible=True)
    types = [s["path_type"] for s in r.steps]
    assert "lift" in types and "stairs" not in types


def test_step_free_never_shorter(g):
    for row in accessibility_detours(g):
        assert row["step_free_m"] >= row["standard_m"] - 1e-6


def test_route_totals_add_up(g):
    r = plan_route(g, "HOSTEL_G", "CSE_LAB", metric="time")
    assert r.time_s == pytest.approx(sum(s["time_s"] for s in r.steps), abs=0.2)
    assert r.distance_m == pytest.approx(sum(s["distance_m"] for s in r.steps), abs=0.2)


def test_time_metric_never_slower_than_distance_route(g):
    for a, b in [("MAIN_GATE", "CSE_LAB"), ("HOSTEL_B", "LIBRARY"), ("BUS_BAY", "FOOTBALL")]:
        assert plan_route(g, a, b, metric="time").time_s <= plan_route(g, a, b).time_s + 0.2


def test_name_lookup(g):
    assert g.resolve("football") == "FOOTBALL"
    assert g.resolve("main_gate") == "MAIN_GATE"
    assert g.resolve("bus") == "BUS_BAY"
    with pytest.raises(KeyError):
        g.resolve("block")        # ambiguous: several blocks
    with pytest.raises(KeyError):
        g.resolve("swimming pool")  # missing


def test_tour_methods(g):
    stops = ["LIBRARY", "CSE_LAB", "FOOD_COURT", "FOOTBALL", "AUDITORIUM"]
    exact = plan_tour(g, "MAIN_GATE", stops, method="exact", round_trip=True)
    greedy = plan_tour(g, "MAIN_GATE", stops, method="greedy", round_trip=True)
    two = plan_tour(g, "MAIN_GATE", stops, method="greedy+2opt", round_trip=True)
    assert exact.order[0] == exact.order[-1] == "MAIN_GATE"
    assert set(exact.order) == {"MAIN_GATE", *stops}
    assert exact.distance_m <= two.distance_m + 1e-6 <= greedy.distance_m + 1e-6
    assert exact.full_path[0] == "MAIN_GATE"


def test_cli_route(capsys):
    assert cli_main(["route", "MAIN_GATE", "LIBRARY", "--accessible"]) == 0
    out = capsys.readouterr().out
    assert "step-free" in out and "Total:" in out


def test_cli_bad_place(capsys):
    assert cli_main(["route", "MAIN_GATE", "nowhere"]) == 1
