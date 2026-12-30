#!/usr/bin/env python3
"""Checkpoint probe m1_v1_baseline for milestone M1.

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
    print(json.dumps({"milestone_id": "M1", "probe": "m1_v1_baseline", "ok": ok, "detail": detail}, sort_keys=True))
    return 0 if ok else 1

def main():
    engine = DispatchEngine(line_graph(), [Shuttle("s1", "p0", 90.0)], ["p5"])
    result = engine.dispatch(1, "p0", "p3")
    ok = result["route_km"] == 6.0 and result["fare_usd"] == 9.10
    return report(ok, {"route_km": result["route_km"], "fare_usd": result["fare_usd"]})


if __name__ == "__main__":
    raise SystemExit(main())
