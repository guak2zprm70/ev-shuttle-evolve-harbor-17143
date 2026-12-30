#!/usr/bin/env python3
"""Checkpoint probe m3_soc_reserve for milestone M3.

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
    print(json.dumps({"milestone_id": "M3", "probe": "m3_soc_reserve", "ok": ok, "detail": detail}, sort_keys=True))
    return 0 if ok else 1

def main():
    exact = DispatchEngine(line_graph(), [Shuttle("s1", "p0", 23.0)], ["p5"])
    served = exact.dispatch(2, "p0", "p5")
    low = DispatchEngine(line_graph(), [Shuttle("s1", "p0", 22.9)], ["p5"])
    rejected = False
    try:
        low.dispatch(2, "p0", "p5")
    except DispatchError as error:
        rejected = error.status == 422 and error.code == "soc_reserve_unserviceable"
    ok = served["final_soc_percent"] == 15.0 and rejected
    return report(ok, {"final_soc_percent": served["final_soc_percent"], "rejected": rejected})


if __name__ == "__main__":
    raise SystemExit(main())
