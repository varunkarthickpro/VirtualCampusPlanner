# Virtual Campus Tour Planner: Alliance University

[![tests](https://github.com/varunkarthickpro/VirtualCampusPlanner/actions/workflows/tests.yml/badge.svg)](https://github.com/varunkarthickpro/VirtualCampusPlanner/actions/workflows/tests.yml)

A route planner for **Alliance University, Central Campus** (Chikkahagade, Anekal–Chandapura Road, Bengaluru). Blocks, labs and facilities are stored as a **weighted graph**, and
**Dijkstra's algorithm** finds the shortest route between any two places. It can also find the
**step-free (wheelchair accessible)** route, plan a **multi-stop campus tour**, and show the route on a
**2D map and an interactive 3D view** (WebXR-ready for AR/VR students).

> Course project, Topics: DSA II, AR/VR.
> Alliance University, IT ARVR / IT DA / CC IT · Class in-charge: Sudhir Chaudhary

**Live demo:** https://varunkarthickpro.github.io/VirtualCampusPlanner/ (GitHub Pages from the `docs/` folder; enable it under Settings → Pages → Deploy from branch `main`, folder `/docs`). You can also open `docs/index.html` directly.

![Main Gate to AR/VR Lab](results/charts/route_gate_to_arvr.png)

---

## 1. Problem

New students, visitors and parents find it hard to get around the large Alliance University campus. People in wheelchairs
also need routes that avoid steps. The task:

* **Analyse:** map campus blocks, labs and facilities as a graph. Find the shortest routes between
  points, and compare them with step-free routes.
* **Build:** a tour planner that uses Dijkstra's algorithm, plus an optional 3D/AR view of the route.
* **Data:** a campus map built by the team.

## 2. Data: the team-built campus map

| File | What it holds |
|---|---|
| `data/campus_nodes.csv` | 27 nodes: 22 places (blocks, labs, hostels, sports, food) plus 5 junctions and lift lobbies. Each has `x_m`, `y_m` (metres from the main gate) and `floor`. |
| `data/campus_edges.csv` | 46 two-way paths. Each has `distance_m`, `path_type` (road, footpath, corridor, ramp, stairs, lift), `wheelchair_accessible` and `covered`. |

How the map was made: the positions of the blocks were marked on a satellite view of the Alliance University Central Campus,
and path lengths were taken from the straight-line distance between points. Roads and footpaths
were given +15% because they are not perfectly straight. Stairs between floors add 12 m per floor
(4 m floor height). Stairs are marked **not accessible**, and ramps and lifts are marked
**accessible**. To adjust the map to real measurements, edit the two CSV files. No code changes
are needed. Then run `python scripts/export_web.py` to refresh the web demo.

## 3. How to run

Python 3.10+ is required. The planner itself uses only the standard library.

```bash
git clone https://github.com/varunkarthickpro/VirtualCampusPlanner.git
cd VirtualCampusPlanner
pip install -r requirements.txt        # matplotlib, pytest, networkx (only needed for charts/tests/benchmarks)

python -m campus_planner places                                     # list places
python -m campus_planner route "Main Gate" "AR/VR Lab"              # shortest route
python -m campus_planner route MAIN_GATE ARVR_LAB --accessible      # step-free route (lift, no stairs)
python -m campus_planner route HOSTEL_G CSE_LAB --metric time       # quickest instead of shortest
python -m campus_planner tour MAIN_GATE LIBRARY CSE_LAB FOOD_COURT FOOTBALL --round-trip

python -m pytest -q                    # 24 tests
python scripts/benchmark.py            # timing comparisons -> results/benchmark_*.csv
python scripts/run_analysis.py         # all analysis + charts -> results/ and results/charts/
```

To open the **website** locally, serve the `docs/` folder and open it in a browser:

```bash
cd docs
python -m http.server 8000      # then open http://localhost:8000
```

* `docs/index.html`: animated project website (GSAP scroll animations, live Dijkstra route, step-by-step walkthrough).
* `docs/planner.html`: the interactive planner (2D map + 3D/VR view).

GSAP and three.js are bundled in `docs/vendor/`, so the site works offline.

### Sample output

```
$ python -m campus_planner route "Main Gate" "AR/VR Lab" --accessible
Route: Main Gate -> AR/VR Lab (Block A, 3rd floor)  [step-free (wheelchair accessible), by distance]
   1. Walk along the road to Security Office (75 m)
   2. Walk along the road to Entrance Junction (75 m)
   3. Walk along the road to Central Plaza (132 m)
   4. Walk along the footpath to Engineering Block A (134 m)
   5. Walk along the corridor to Block A Lift Lobby (25 m)
   6. Take the lift to floor 3 and go to AR/VR Lab (Block A, 3rd floor) (42 m incl. vertical)
Total: 483 m, about 7 min 03 s walking, 6 segments

$ python -m campus_planner tour MAIN_GATE LIBRARY CSE_LAB FOOD_COURT FOOTBALL --round-trip
Visiting order: Main Gate -> Central Library -> Computer Labs (Block A, 2nd floor) -> Football Ground -> Food Court -> Main Gate
...
Tour total: 1839 m, about 25 min 50 s (exact)
```

## 4. Design

| Part | Choice | Why |
|---|---|---|
| Graph | Adjacency list `{node: [(neighbour, edge), ...]}` | The campus is sparse (average degree 3.4), so an adjacency list uses O(V+E) memory. |
| Shortest path | Dijkstra with a binary heap (`heapq`), O((V+E) log V), with early stop at the target | All weights are positive (metres or seconds). |
| Baseline | Dijkstra with an array scan, O(V²); BFS (fewest segments); Floyd–Warshall, O(V³) | Used to compare speed and to check correctness. |
| Step-free mode | The same Dijkstra on a filtered graph that leaves out `stairs` edges | Needs no separate algorithm. |
| Time mode | Edge weight = distance / walking speed (stairs 0.6 m/s, ramp 1.0, path 1.3), plus a 40 s wait for the lift | Lets the planner choose the quickest route instead of the shortest. |
| Tours | Distance matrix from Dijkstra, then the stop order is chosen by exact search (≤ 8 stops), nearest neighbour, or nearest neighbour + 2-opt | Choosing the order of stops is a small travelling-salesman problem. |
| 3D / AR | three.js scene: buildings as blocks, floors as height, route as a tube with a walking marker, and a WebXR "Enter VR" button | Covers the AR/VR part of the topic. |

```
campus_planner/
  graph.py       CampusGraph, Node, Edge, CSV loader, name lookup
  algorithms.py  dijkstra_heap, dijkstra_array, bfs_fewest_hops, floyd_warshall
  planner.py     plan_route (with turn-by-turn steps), plan_tour
  analysis.py    detours, hubs, closeness, BFS vs Dijkstra, path-closure impact
  cli.py         command-line interface
data/            team-built campus map (CSV)
docs/            website (index.html), planner (planner.html, 2D + 3D), bundled libraries (vendor/)
scripts/         benchmark.py, run_analysis.py, export_web.py
results/         CSV results, summary.json, charts/
report/          analysis report (DOCX + PDF) and presentation slides
tests/           pytest suite
```

## 5. Key findings

All figures come from `scripts/run_analysis.py` and `scripts/benchmark.py`.

* **Correctness:** Dijkstra and Floyd–Warshall agree on every one of 27 × 27 node pairs, in all
  four modes (distance or time, standard or step-free). The heap version, the array version and
  NetworkX agree on random graphs with up to 6,400 nodes.
* **Accessibility:** every place can be reached step-free. However, **74 of 231 place pairs (32%)**
  need a longer route, which adds **31 m on average**. The worst outdoor case is
  Amphitheatre → Library: 180 m with steps, but 376 m step-free (+109%). Adding a ramp at the
  library's front steps would remove most of the detours.
* **Hubs:** Engineering Block A, Central Plaza and the North Walkway lie on the most shortest routes
  (82, 81 and 77 of 231). These are good places for signboards and a help desk.
* **Weak links:** closing the Block A to North Walkway path makes 74 routes longer, by 43 m per trip
  on average. No single closed path cuts the campus in two.
* **BFS vs Dijkstra:** for 91 of 231 pairs, the route with the fewest segments is longer in
  metres, by up to 226 m. This is why weights matter.
* **Distance vs time:** 52 pairs get a different route when the planner optimises for time,
  because stairs and lifts are slow.
* **Speed:** the heap version of Dijkstra takes 0.04 ms on the campus and 3.7 ms on 3,200 nodes.
  The O(V²) array version takes 172 ms on 3,200 nodes, about 46× slower.
* **Tours:** nearest neighbour alone is 2–12% longer than the best tour. With 2-opt added it is
  within 0.5% of the best, and at 8 stops it runs about 80× faster than exact search.

| Chart | |
|---|---|
| ![](results/charts/campus_map.png) | ![](results/charts/route_comparison.png) |
| ![](results/charts/accessibility_detours.png) | ![](results/charts/hubs.png) |
| ![](results/charts/dijkstra_runtime.png) | ![](results/charts/tour_methods.png) |

## 6. Deliverables

1. This repository: code, data and README.
2. Analysis report: `report/Virtual_Campus_Tour_Planner_Report.pdf` (also `.docx`).
3. Presentation: `report/Virtual_Campus_Tour_Planner_Slides.pptx`, a 5-minute talk with a live demo
   (CLI and web demo).

## 7. Team

| Member | Role |
|---|---|
| Varun Karthick K | Team lead, graph algorithms (Dijkstra, tours), integration |
| _add name_ | Campus map data collection (nodes and edges CSV) |
| _add name_ | Testing and benchmarking, charts |
| _add name_ | 3D/AR web view and presentation |

## 8. Limitations and next steps

* Distances are estimated from the campus layout. Walking the routes and measuring them would make
  the map more exact.
* Floors are modelled only for Block A's labs. Other buildings can be added in the same way, as
  floor nodes joined by stairs and lift edges.
* Possible additions: live closures (events, rain, using the `covered` flag), A* search with
  straight-line distance as the heuristic, and an AR marker mode on phones.
