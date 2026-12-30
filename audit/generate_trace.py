#!/usr/bin/env python3
"""Generate milestones/trace.jsonl by running the checkpoint scripts.

The checkpoint probes describe solved behaviour, so generation runs
them inside a copy where a solution patch is applied and records the
measured wall time plus word counts for the probe input files and the
probe output. Usage:

    python3 audit/generate_trace.py --source-root /path/to/solved/copy
"""
import argparse
import datetime
import json
import pathlib
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]


def word_count(text: str) -> int:
    return len(text.split())


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-root", default=str(ROOT))
    parser.add_argument("--output", default=str(ROOT / "milestones" / "trace.jsonl"))
    args = parser.parse_args()
    source = pathlib.Path(args.source_root).resolve()
    dag = json.loads((source / "milestones" / "DAG.json").read_text(encoding="utf-8"))
    entries = []
    for node in dag["milestones"]:
        folder = source / node["checkpoint"]
        script = folder / "check.py"
        record = folder / "checkpoint.json"
        input_text = script.read_text(encoding="utf-8") + record.read_text(encoding="utf-8")
        started = time.perf_counter()
        run = subprocess.run(
            [sys.executable, str(script)],
            cwd=source,
            capture_output=True,
            text=True,
            timeout=120,
        )
        wait_ms = max(1, round((time.perf_counter() - started) * 1000))
        if run.returncode != 0:
            print(f"checkpoint {node['id']} failed: {run.stdout} {run.stderr}")
            return 1
        entries.append(
            {
                "timestamp": datetime.datetime.now(datetime.timezone.utc)
                .isoformat()
                .replace("+00:00", "Z"),
                "wait_ms": wait_ms,
                "input_tokens": word_count(input_text),
                "output_tokens": word_count(run.stdout),
                "milestone_id": node["id"],
                "probe": node["probe"],
                "checkpoint": node["checkpoint"],
                "status": "pass",
            }
        )
        print(json.dumps(entries[-1], sort_keys=True))
    pathlib.Path(args.output).write_text(
        "".join(json.dumps(entry, sort_keys=True) + "\n" for entry in entries),
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
