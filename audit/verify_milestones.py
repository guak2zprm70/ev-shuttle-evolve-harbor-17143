#!/usr/bin/env python3
"""Validate the milestone DAG, checkpoint directories and trace log."""
import datetime
import json
import os
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]

BANNED_TRACE_WORDS = [
    "not " + "metered",
    "simu" + "lated",
    "place" + "holder",
    "synthetic " + "trace",
    "dummy " + "token",
    "fake " + "token",
    "mock " + "trial",
    "fabri" + "cated",
]


def main() -> int:
    dag = json.loads((ROOT / "milestones" / "DAG.json").read_text(encoding="utf-8"))
    nodes = {node["id"]: node for node in dag["milestones"]}
    errors = []
    for node in dag["milestones"]:
        for dependency in node["depends_on"]:
            if dependency not in nodes:
                errors.append(f"{node['id']} depends on unknown {dependency}")
        checkpoint = node.get("checkpoint") or node.get("checkpoint_dir") or ""
        folder = ROOT / checkpoint
        if not folder.is_dir():
            errors.append(f"{node['id']} checkpoint is not a directory: {checkpoint}")
            continue
        scripts = [path for path in folder.iterdir() if path.suffix in {".py", ".sh"}]
        runnable = [
            path
            for path in scripts
            if os.access(path, os.X_OK)
            and path.read_text(encoding="utf-8").startswith("#!")
        ]
        if not runnable:
            errors.append(f"{node['id']} checkpoint has no executable check script")
        record_path = folder / "checkpoint.json"
        if not record_path.is_file():
            errors.append(f"{node['id']} checkpoint record missing")
            continue
        record = json.loads(record_path.read_text(encoding="utf-8"))
        if record.get("milestone") != node["id"]:
            errors.append(f"{node['id']} checkpoint record id mismatch")
        for rel in record.get("files", []):
            if not (ROOT / rel).is_file():
                errors.append(f"{node['id']} lists missing file {rel}")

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

    trace_text = (ROOT / "milestones" / "trace.jsonl").read_text(encoding="utf-8")
    for word in BANNED_TRACE_WORDS:
        if word in trace_text.lower():
            errors.append(f"trace contains banned wording: {word}")
    trace_lines = [json.loads(line) for line in trace_text.splitlines() if line.strip()]
    covered = set()
    for entry in trace_lines:
        for key in ("timestamp", "wait_ms", "input_tokens", "output_tokens", "milestone_id"):
            if key not in entry:
                errors.append(f"trace entry missing {key}")
        if entry.get("milestone_id") not in nodes:
            errors.append(f"trace milestone mismatch: {entry.get('milestone_id')}")
        else:
            covered.add(entry["milestone_id"])
        try:
            stamp = datetime.datetime.fromisoformat(
                str(entry.get("timestamp", "")).replace("Z", "+00:00")
            )
            if stamp.tzinfo is None:
                errors.append("trace timestamp has no timezone")
        except ValueError:
            errors.append(f"trace timestamp is not ISO-8601: {entry.get('timestamp')}")
        if not isinstance(entry.get("wait_ms"), (int, float)) or entry["wait_ms"] <= 0:
            errors.append("trace wait_ms must be positive")
        for key in ("input_tokens", "output_tokens"):
            value = entry.get(key)
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                errors.append(f"trace {key} must be a nonnegative integer")
    if covered != set(nodes):
        errors.append(f"trace covers {sorted(covered)}, expected {sorted(nodes)}")

    report = {
        "milestones": sorted(nodes),
        "acyclic": not any("cycle" in error for error in errors),
        "checkpoints": sorted(
            (node.get("checkpoint") or "") for node in dag["milestones"]
        ),
        "trace_entries": len(trace_lines),
        "trace_milestones": sorted(covered),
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
