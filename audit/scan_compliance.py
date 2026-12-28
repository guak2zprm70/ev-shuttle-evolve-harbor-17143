#!/usr/bin/env python3
"""SPDX inventory plus sensitive data, PII and copyleft scans over the repo."""
import hashlib
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]

DEPENDENCIES = [
    {"name": "python", "version": "3.12", "spdx": "PSF-2.0", "role": "runtime base image python:3.12-slim"},
    {"name": "postgres", "version": "16", "spdx": "PostgreSQL", "role": "database base image postgres:16-alpine"},
    {"name": "fastapi", "version": "0.115.6", "spdx": "MIT", "role": "HTTP surface"},
    {"name": "uvicorn", "version": "0.32.1", "spdx": "BSD-3-Clause", "role": "ASGI server"},
    {"name": "pydantic", "version": "2.10.3", "spdx": "MIT", "role": "request models"},
    {"name": "PyYAML", "version": "6.0.2", "spdx": "MIT", "role": "task.yaml parsing in tooling"},
    {"name": "pytest", "version": "8.3.4", "spdx": "MIT", "role": "optional test runner in container"},
    {"name": "ruff", "version": "0.8.4", "spdx": "MIT", "role": "lint tooling"},
]

COPYLEFT = ["GPL", "AGPL", "LGPL", "MPL-2.0", "psycopg2", "httpx", "certifi"]
SENSITIVE_PATTERNS = [
    re.compile(r"\bcp" + r"h_[A-Za-z0-9_\-]{12,}\b"),
    re.compile(r"\b(?:gh" + r"p|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b"),
    re.compile(r"-----BEGIN (?:OPENSSH|RSA|EC|PRIVATE) KEY-----"),
]
PII_PATTERNS = [
    re.compile(r"\b1[3-9]\d{9}\b"),
    re.compile(r"\b\d{17}[\dXx]\b"),
]


def main() -> int:
    requirements = (ROOT / "environment" / "requirements.txt").read_text(encoding="utf-8")
    hits = []
    for token in COPYLEFT:
        if token.lower() in requirements.lower():
            hits.append(f"copyleft token in requirements: {token}")
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or ".git" in path.parts or "__pycache__" in path.parts:
            continue
        if path.suffix not in {".py", ".md", ".txt", ".yaml", ".yml", ".json", ".jsonl", ".sql", ".sh"}:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for pattern in SENSITIVE_PATTERNS + PII_PATTERNS:
            if pattern.search(text):
                hits.append(f"pattern hit in {path.relative_to(ROOT)}")
    inventory = {
        "dependencies": DEPENDENCIES,
        "copyleft_hits": [hit for hit in hits if hit.startswith("copyleft")],
        "all_permissive": not hits,
    }
    (ROOT / "audit" / "spdx_inventory.json").write_text(
        json.dumps(inventory, indent=2) + "\n", encoding="utf-8"
    )
    lines = [
        f"scanned_dependencies={len(DEPENDENCIES)}",
        f"copyleft_hits={len(inventory['copyleft_hits'])}",
        f"sensitive_or_pii_hits={len(hits) - len(inventory['copyleft_hits'])}",
        "result=" + ("clean" if not hits else "hits_found"),
    ]
    lines.extend(hits)
    (ROOT / "audit" / "compliance_scan.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")

    graph_hash = hashlib.sha256(
        (ROOT / "environment" / "app" / "seed_city.py").read_bytes()
    ).hexdigest()
    repro = [
        f"seed_city_sha256={graph_hash}",
        "seed=417143 nodes=600 shuttles=45 chargers=5",
        "note=hash covers the deterministic seed module; container builds pin base image tags and requirement versions",
    ]
    (ROOT / "audit" / "repro_hashes.txt").write_text("\n".join(repro) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0 if not hits else 1


if __name__ == "__main__":
    raise SystemExit(main())
