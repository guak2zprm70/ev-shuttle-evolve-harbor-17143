#!/usr/bin/env python3
"""Real mutation testing against the behavior suite.

Each mutant is a single semantic edit applied to a clean copy of this repo
with solution/reference.patch applied. A mutant is killed when the test
suite fails. Results land in audit/mutation_report.json.
"""
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]

MUTANTS = [
    ("graph_minutes_factor", "environment/app/graph.py", "km * 2.4", "km * 2.0"),
    ("graph_candidate_sign", "environment/app/graph.py", "candidate = km_so_far + edge.km", "candidate = km_so_far - edge.km"),
    ("graph_avoid_ignored", "environment/app/graph.py", "if edge.target in blocked:", "if False:"),
    ("surge_multiplier_value", "environment/app/geofence.py", "SURGE_MULTIPLIER = 1.5", "SURGE_MULTIPLIER = 1.4"),
    ("geofence_boundary_outside", "environment/app/geofence.py", "if _on_segment(point, previous, current):\n            return True", "if _on_segment(point, previous, current):\n            return False"),
    ("geofence_never_inside", "environment/app/geofence.py", "    return inside", "    return False"),
    ("soc_per_km", "environment/app/fleet_matcher.py", "SOC_PER_KM = 0.8", "SOC_PER_KM = 0.7"),
    ("soc_reserve_lower", "environment/app/fleet_matcher.py", "SOC_RESERVE_PERCENT = 15.0", "SOC_RESERVE_PERCENT = 14.0"),
    ("soc_reserve_higher", "environment/app/fleet_matcher.py", "SOC_RESERVE_PERCENT = 15.0", "SOC_RESERVE_PERCENT = 16.0"),
    ("charger_trigger_lower", "environment/app/fleet_matcher.py", "CHARGER_TRIGGER_PERCENT = 30.0", "CHARGER_TRIGGER_PERCENT = 29.0"),
    ("charger_trigger_higher", "environment/app/fleet_matcher.py", "CHARGER_TRIGGER_PERCENT = 30.0", "CHARGER_TRIGGER_PERCENT = 31.0"),
    ("detour_cap_wider", "environment/app/fleet_matcher.py", "DETOUR_CAP = 1.35", "DETOUR_CAP = 1.40"),
    ("detour_cap_strict", "environment/app/fleet_matcher.py", "return detour_ratio(pooled_km, direct_km) <= DETOUR_CAP + 1e-9", "return detour_ratio(pooled_km, direct_km) < DETOUR_CAP"),
    ("charger_farthest", "environment/app/fleet_matcher.py", "if best_km is None or km < best_km - 1e-12:", "if best_km is None or km > best_km + 1e-12:"),
    ("base_fare", "environment/app/router_api.py", "BASE_FARE_USD = 2.50", "BASE_FARE_USD = 3.50"),
    ("fare_per_km", "environment/app/router_api.py", "FARE_PER_KM_USD = 1.10", "FARE_PER_KM_USD = 1.20"),
    ("soc_gate_v3_only", "environment/app/router_api.py", "            if version >= 2:\n                soc_result", "            if version >= 3:\n                soc_result"),
    ("ada_gate_all_versions", "environment/app/router_api.py", "if version == 3 and wheelchair:", "if version >= 2 and wheelchair:"),
    ("ada_gate_removed", "environment/app/router_api.py", "if version == 3 and wheelchair:", "if False and wheelchair:"),
    ("detour_gate_removed", "environment/app/router_api.py", "if version == 3 and pooled_route_km is not None:", "if False and pooled_route_km is not None:"),
    ("nearest_sort_reversed", "environment/app/router_api.py", "evaluated.sort(key=lambda item: (item[0], item[1]))", "evaluated.sort(key=lambda item: (-item[0], item[1]))"),
    ("capacity_strict", "environment/app/router_api.py", "shuttle.available and shuttle.capacity >= passengers", "shuttle.available and shuttle.capacity > passengers"),
    ("availability_ignored", "environment/app/router_api.py", "if shuttle.available and shuttle.capacity >= passengers", "if shuttle.capacity >= passengers"),
    ("surge_v3_only", "environment/app/router_api.py", "        if version >= 2:\n            multiplier", "        if version >= 3:\n            multiplier"),
    ("v1_geofence_applied", "environment/app/router_api.py", "if version == 1 or not self.restricted_polygon:", "if not self.restricted_polygon:"),
    ("ada_status_wrong", "environment/app/router_api.py", 'raise DispatchError(409, "ada_unavailable")', 'raise DispatchError(422, "ada_unavailable")'),
    ("soc_status_wrong", "environment/app/router_api.py", 'raise DispatchError(422, "soc_reserve_unserviceable")', 'raise DispatchError(409, "soc_reserve_unserviceable")'),
    ("receipt_drift", "environment/app/router_api.py", '"drift_usd": round(recomputed - stored["fare_usd"], 2)', '"drift_usd": round(recomputed - stored["fare_usd"] + 0.01, 2)'),
]


def fresh_reference_copy(base: pathlib.Path) -> pathlib.Path:
    work = base / "repo"
    shutil.copytree(
        ROOT,
        work,
        ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache"),
    )
    applied = subprocess.run(
        ["git", "apply", "solution/reference.patch"], cwd=work, capture_output=True, text=True
    )
    if applied.returncode != 0:
        raise RuntimeError(f"reference patch failed: {applied.stderr[:300]}")
    return work


def main() -> int:
    started = time.time()
    results = []
    for name, rel, old, new in MUTANTS:
        with tempfile.TemporaryDirectory(prefix="mutant17143_") as tmp:
            work = fresh_reference_copy(pathlib.Path(tmp))
            target = work / rel
            text = target.read_text(encoding="utf-8")
            if old not in text:
                results.append({"mutant": name, "status": "invalid", "detail": "pattern missing"})
                continue
            target.write_text(text.replace(old, new, 1), encoding="utf-8")
            run = subprocess.run(
                [sys.executable, "-m", "unittest", "-f", "discover", "-s", "tests", "-p", "test_outputs.py"],
                cwd=work,
                capture_output=True,
                text=True,
                timeout=120,
            )
            killed = run.returncode != 0
            results.append(
                {"mutant": name, "file": rel, "status": "killed" if killed else "survived"}
            )
            print(f"{name}: {'killed' if killed else 'SURVIVED'}", flush=True)
    killed_count = sum(1 for item in results if item["status"] == "killed")
    total = len(results)
    report = {
        "total_mutants": total,
        "killed": killed_count,
        "survived": total - killed_count,
        "kill_rate_percent": round(100.0 * killed_count / total, 2) if total else 0.0,
        "duration_seconds": round(time.time() - started, 3),
        "results": results,
    }
    out = ROOT / "audit" / "mutation_report.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: report[key] for key in ("total_mutants", "killed", "kill_rate_percent", "duration_seconds")}))
    return 0 if report["kill_rate_percent"] >= 85.0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
