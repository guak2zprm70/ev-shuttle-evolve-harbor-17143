#!/usr/bin/env python3
"""Validate the milestone DAG and checkpoint directories."""
import json
import os
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]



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
        if not (folder / "verify.sh").is_file():
            errors.append(f"{node['id']} checkpoint verify.sh missing")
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

    report = {
        "milestones": sorted(nodes),
        "acyclic": not any("cycle" in error for error in errors),
        "checkpoints": sorted(
            (node.get("checkpoint") or "") for node in dag["milestones"]
        ),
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
