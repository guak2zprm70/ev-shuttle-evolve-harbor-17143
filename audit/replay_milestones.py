#!/usr/bin/env python3
"""Replay one acceptance probe per milestone against the applied solution.

Run inside a copy where reference.patch or alt_impl.patch is applied.
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "environment"))

from app.fleet_matcher import Shuttle
from app.graph import CityGraph
from app.router_api import DispatchEngine, DispatchError


def line_graph():
    graph = CityGraph()
    for index in range(6):
        graph.add_node(f"p{index}", float(index), 0.0)
    for index in range(5):
        graph.add_edge(f"p{index}", f"p{index + 1}", 2.0)
    return graph


def main() -> int:
    checks = []
    engine = DispatchEngine(line_graph(), [Shuttle("s1", "p0", 90.0)], ["p5"])
    checks.append(("m1_v1_baseline", engine.dispatch(1, "p0", "p3")["route_km"] == 6.0))

    graph = CityGraph()
    graph.add_node("a", 0.0, 0.0)
    graph.add_node("b", 1.0, 0.0)
    graph.add_node("c", 2.0, 0.0)
    graph.add_node("d", 1.0, 1.0)
    graph.add_edge("a", "b", 1.0)
    graph.add_edge("b", "c", 1.0)
    graph.add_edge("a", "d", 1.5)
    graph.add_edge("d", "c", 1.5)
    restricted = [(0.5, -0.5), (1.5, -0.5), (1.5, 0.5), (0.5, 0.5)]
    engine = DispatchEngine(graph, [Shuttle("s1", "a", 90.0)], ["c"], restricted, None)
    checks.append(("m2_geofence_detour", engine.dispatch(2, "a", "c")["path"] == ["a", "d", "c"]))

    engine = DispatchEngine(line_graph(), [Shuttle("s1", "p0", 22.9)], ["p5"])
    try:
        engine.dispatch(2, "p0", "p5")
        checks.append(("m3_soc_reserve", False))
    except DispatchError as error:
        checks.append(("m3_soc_reserve", error.status == 422))

    engine = DispatchEngine(
        line_graph(),
        [Shuttle("plain", "p0", 90.0), Shuttle("lift", "p1", 90.0, ada=True)],
        ["p5"],
    )
    result = engine.dispatch(3, "p0", "p5", wheelchair=True, pooled_route_km=13.5)
    checks.append(("m4_ada_and_detour_cap", result["shuttle_id"] == "lift" and result["detour_ratio"] == 1.35))

    for name, ok in checks:
        print(f"{name}: {'pass' if ok else 'FAIL'}")
    return 0 if all(ok for _, ok in checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
