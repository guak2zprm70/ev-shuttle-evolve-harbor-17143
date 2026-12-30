#!/usr/bin/env python3
"""Replay every milestone checkpoint script in this tree.

Run inside a copy where reference.patch or alt_impl.patch is applied.
Each checkpoint directory carries its own executable probe, and this
script reports the measured outcome of every probe in DAG order.
"""
import json
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]


def main() -> int:
    dag = json.loads((ROOT / "milestones" / "DAG.json").read_text(encoding="utf-8"))
    all_ok = True
    for node in dag["milestones"]:
        folder = ROOT / node["checkpoint"]
        verify_script = folder / "verify.sh"
        scripts = [verify_script] if verify_script.is_file() else sorted(
            path for path in folder.iterdir() if path.name.startswith("check.")
        )
        if not scripts:
            print(f"{node['probe']}: FAIL no check script")
            all_ok = False
            continue
        for script in scripts:
            command = (
                ["sh", str(script)] if script.suffix == ".sh"
                else [sys.executable, str(script)]
            )
            run = subprocess.run(
                command,
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=120,
                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            )
            output = (run.stdout or run.stderr).strip()
            print(f"{node['probe']}: {'pass' if run.returncode == 0 else 'FAIL'} {output}")
            all_ok = all_ok and run.returncode == 0
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
