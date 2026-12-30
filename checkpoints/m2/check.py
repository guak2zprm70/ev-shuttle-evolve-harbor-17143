#!/usr/bin/env python3
"""Checkpoint probe m2_geofence_detour for milestone M2.

Run inside a copy where a solution patch has been applied. Prints one
JSON line describing the measured outcome and exits nonzero on failure.
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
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


def report(ok, detail):
    print(json.dumps({"milestone_id": "M2", "probe": "m2_geofence_detour", "ok": ok, "detail": detail}, sort_keys=True))
    return 0 if ok else 1

def main():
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
    surge = [(-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)]
    detour = DispatchEngine(graph, [Shuttle("s1", "a", 90.0)], ["c"], restricted, None)
    routed = detour.dispatch(2, "a", "c")
    priced = DispatchEngine(graph, [Shuttle("s1", "a", 90.0)], ["c"], None, surge)
    fare = priced.dispatch(2, "a", "c")
    ok = routed["path"] == ["a", "d", "c"] and fare["surge_multiplier"] == 1.5
    return report(ok, {"path": routed["path"], "surge_multiplier": fare["surge_multiplier"]})


if __name__ == "__main__":
    raise SystemExit(main())
