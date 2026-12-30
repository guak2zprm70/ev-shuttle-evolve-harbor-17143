#!/usr/bin/env python3
"""Checkpoint probe m4_ada_and_detour_cap for milestone M4.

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
    print(json.dumps({"milestone_id": "M4", "probe": "m4_ada_and_detour_cap", "ok": ok, "detail": detail}, sort_keys=True))
    return 0 if ok else 1

def main():
    engine = DispatchEngine(
        line_graph(),
        [Shuttle("plain", "p0", 90.0), Shuttle("lift", "p1", 90.0, ada=True)],
        ["p5"],
    )
    result = engine.dispatch(3, "p0", "p5", wheelchair=True, pooled_route_km=13.5)
    replay = engine.replay_receipt(result["receipt_id"])
    ok = (
        result["shuttle_id"] == "lift"
        and result["detour_ratio"] == 1.35
        and replay["drift_usd"] == 0.0
    )
    detail = {"shuttle_id": result["shuttle_id"], "detour_ratio": result["detour_ratio"]}
    return report(ok, detail)


if __name__ == "__main__":
    raise SystemExit(main())
