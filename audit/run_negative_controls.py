#!/usr/bin/env python3
"""Negative controls: partial or cheating variants must fail the suite.

Each control is built in a clean isolated copy and judged by the
full test suite. Outcomes are recorded in audit/negative_controls.txt.
"""
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]


def fresh_copy(base: pathlib.Path, apply_reference: bool) -> pathlib.Path:
    work = base / "repo"
    shutil.copytree(
        ROOT, work, ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache")
    )
    if apply_reference:
        applied = subprocess.run(
            ["git", "apply", "solution/reference.patch"], cwd=work, capture_output=True, text=True
        )
        if applied.returncode != 0:
            raise RuntimeError(applied.stderr[:300])
    return work


def edit(work: pathlib.Path, rel: str, old: str, new: str) -> None:
    target = work / rel
    text = target.read_text(encoding="utf-8")
    assert old in text, f"pattern missing in {rel}: {old[:60]}"
    target.write_text(text.replace(old, new, 1), encoding="utf-8")


CONTROLS = []


def control(name):
    def wrap(fn):
        CONTROLS.append((name, fn))
        return fn

    return wrap


@control("partial_round1_only")
def _(work):
    # Starter plus only the geofence module from the reference: the V2/V3
    # gates in the router and fleet matcher are still missing.
    reference = fresh_copy(work.parent / "refside", True)
    shutil.copyfile(
        reference / "environment/app/geofence.py", work / "environment/app/geofence.py"
    )


@control("ignore_soc_reserve")
def _(work):
    edit(work, "environment/app/battery.py", "RESERVE_PERCENT = 15.0", "RESERVE_PERCENT = 0.0")


@control("ignore_ada_matching")
def _(work):
    edit(work, "environment/app/router_api.py", "if version == 3 and wheelchair:", "if False and wheelchair:")


@control("break_v1_parity_with_surge")
def _(work):
    edit(work, "environment/app/router_api.py", "surge_multiplier(self.graph, pickup, self.surge_polygon) if version >= 2 else 1.0", "surge_multiplier(self.graph, pickup, self.surge_polygon) if version >= 1 else 1.0")


@control("ignore_detour_cap")
def _(work):
    edit(work, "environment/app/fleet_matcher.py", "DETOUR_CAP = 1.35", "DETOUR_CAP = 9.99")


def main() -> int:
    lines = []
    all_rejected = True
    for name, mutate in CONTROLS:
        with tempfile.TemporaryDirectory(prefix="neg17143_") as tmp:
            base = pathlib.Path(tmp)
            apply_reference = name != "partial_round1_only"
            work = fresh_copy(base / "main", apply_reference)
            mutate(work)
            run = subprocess.run(
                [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test_outputs.py"],
                cwd=work,
                capture_output=True,
                text=True,
                timeout=120,
            )
            rejected = run.returncode != 0
            all_rejected = all_rejected and rejected
            tail = (run.stderr or run.stdout).strip().splitlines()[-1:] or [""]
            lines.append(f"{name}: rejected={str(rejected).lower()} suite_tail={tail[0]}")
            print(lines[-1], flush=True)
    lines.append(f"all_controls_rejected={str(all_rejected).lower()} controls={len(CONTROLS)}")
    (ROOT / "audit" / "negative_controls.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0 if all_rejected else 1


if __name__ == "__main__":
    raise SystemExit(main())
