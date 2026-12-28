#!/usr/bin/env python3
"""Validate milestone DAG, checkpoint records and the trace log."""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]


def main() -> int:
    dag = json.loads((ROOT / "milestones" / "DAG.json").read_text(encoding="utf-8"))
    nodes = {node["id"]: node for node in dag["milestones"]}
    errors = []
    for node in dag["milestones"]:
        for dependency in node["depends_on"]:
            if dependency not in nodes:
                errors.append(f"{node['id']} depends on unknown {dependency}")
    visiting, visited = set(), set()

    def visit(node_id):
        if node_id in visiting:
            errors.append(f"cycle through {node_id}")
            return
        if node_id in visited:
            return
        visiting.add(node_id)
        for dependency in nodes[node_id]["depends_on"]:
            if dependency in nodes:
                visit(dependency)
        visiting.discard(node_id)
        visited.add(node_id)

    for node_id in nodes:
        visit(node_id)

    checkpoints = {}
    for milestone in ("m1", "m2", "m3", "m4"):
        folder = ROOT / "checkpoints" / milestone
        record_path = folder / "checkpoint.json"
        if not record_path.is_file() or not (folder / "README.md").is_file():
            errors.append(f"missing checkpoint files for {milestone}")
            continue
        record = json.loads(record_path.read_text(encoding="utf-8"))
        checkpoints[milestone] = record
        for key in ("milestone", "round", "probe", "files"):
            if key not in record:
                errors.append(f"{milestone} checkpoint missing {key}")
        for rel in record.get("files", []):
            if not (ROOT / rel).is_file():
                errors.append(f"{milestone} lists missing file {rel}")

    trace_lines = [
        json.loads(line)
        for line in (ROOT / "milestones" / "trace.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    for entry in trace_lines:
        for key in ("ts", "milestone", "step", "wait_ms", "tokens"):
            if key not in entry:
                errors.append(f"trace entry missing {key}: {entry}")

    report = {
        "milestones": sorted(nodes),
        "acyclic": not any("cycle" in error for error in errors),
        "checkpoints": sorted(checkpoints),
        "trace_entries": len(trace_lines),
        "errors": errors,
        "ok": not errors,
    }
    (ROOT / "audit" / "milestones_report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
