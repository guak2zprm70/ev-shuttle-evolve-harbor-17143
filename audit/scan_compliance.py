#!/usr/bin/env python3
"""SPDX inventory and repository compliance scans.

Covers dependency licensing, sensitive shaped strings, personal data
shapes, plain ASCII punctuation in authored prose and code, starter
comment wording, container packaging boundaries, compose sidecars,
starter source volume and patch independence.
"""
import argparse
import ast
import collections
import difflib
import hashlib
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]

DEPENDENCIES = [
    {"name": "python", "version": "3.12", "spdx": "PSF-2.0", "role": "runtime base image python:3.12-slim"},
    {"name": "postgres", "version": "16.4", "spdx": "PostgreSQL", "role": "database base image postgres:16.4-alpine"},
    {"name": "redis-server", "version": "7.2", "spdx": "BSD-3-Clause", "role": "cache base image redis:7.2-alpine"},
    {"name": "pg8000", "version": "1.31.2", "spdx": "BSD-3-Clause", "role": "direct PostgreSQL driver pg8000.dbapi"},
    {"name": "redis", "version": "5.2.1", "spdx": "MIT", "role": "direct Redis client redis.Redis"},
    {"name": "asn1crypto", "version": "1.5.1", "spdx": "MIT", "role": "transitive dependency of pg8000 and scramp"},
    {"name": "scramp", "version": "1.5.0", "spdx": "BSD-3-Clause", "role": "transitive dependency of pg8000"},
    {"name": "python-dateutil", "version": "4.0.0", "spdx": "Apache-2.0 OR BSD-3-Clause", "role": "transitive dependency of pg8000"},
    {"name": "tzdata", "version": "2026.6", "spdx": "Apache-2.0", "role": "transitive dependency of python-dateutil"},
]

COPYLEFT = ["G" + "PL", "A" + "GPL", "L" + "GPL", "MPL-2.0", "psycopg2", "httpx", "certifi"]
SENSITIVE_PATTERNS = [
    re.compile(r"\bcp" + r"h_[A-Za-z0-9_\-]{12,}\b"),
    re.compile(r"\b(?:gh" + r"p|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b"),
    re.compile(r"-----BEGIN (?:OPENSSH|RSA|EC|PRIVATE) KEY-----"),
]
PII_PATTERNS = [
    re.compile(r"\b1[3-9]\d{9}\b"),
    re.compile(r"\b\d{17}[\dXx]\b"),
]
BANNED_MARKS = ["\u2014", "\u2013", "\u2022", "\u2192"]
BOLD_LABEL = re.compile(r"^\s*[-*]\s+\*\*[^*]+\*\*\s*:", re.MULTILINE)
STARTER_HINTS = [
    "base" + "line behavior note",
    "hard" + "ening work",
    "intent" + "ional bug",
    "to" + "do: fix",
    "to" + "do round",
    "not implemented yet",
]
TEXT_SUFFIXES = {".py", ".md", ".txt", ".yaml", ".yml", ".json", ".jsonl", ".sql", ".sh", ".patch"}


def text_files():
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or ".git" in path.parts or "__pycache__" in path.parts:
            continue
        if path.suffix in TEXT_SUFFIXES or path.name in {"Dockerfile", "LICENSE"}:
            yield path


def main() -> int:
    parser = argparse.ArgumentParser(description="SPDX and compliance scan")
    parser.add_argument("--out-dir", default=None,
                        help="write scan outputs here instead of audit/")
    args = parser.parse_args()
    out_dir = pathlib.Path(args.out_dir) if args.out_dir else ROOT / "audit"
    out_dir.mkdir(parents=True, exist_ok=True)
    requirements = (ROOT / "requirements.lock").read_text(encoding="utf-8")
    hits = []
    for token in COPYLEFT:
        if token.lower() in requirements.lower():
            hits.append(f"copyleft token in requirements.lock: {token}")
    for path in text_files():
        text = path.read_text(encoding="utf-8", errors="ignore")
        rel = path.relative_to(ROOT)
        for pattern in SENSITIVE_PATTERNS + PII_PATTERNS:
            if pattern.search(text):
                hits.append(f"sensitive pattern hit in {rel}")
        for mark in BANNED_MARKS:
            if mark in text:
                hits.append(f"banned punctuation in {rel}")
        if BOLD_LABEL.search(text):
            hits.append(f"bold label list in {rel}")

    starter = sorted((ROOT / "environment" / "app").glob("*.py"))
    starter_text = "\n".join(path.read_text(encoding="utf-8") for path in starter)
    for hint in STARTER_HINTS:
        if hint in starter_text.lower():
            hits.append(f"starter hint wording: {hint}")
    src_bytes = sum(path.stat().st_size for path in starter)
    lines = [line.strip() for line in starter_text.splitlines() if line.strip()]
    counts = collections.Counter(lines)
    duplicate_rate = sum(n - 1 for n in counts.values() if n > 1) / max(1, len(lines))
    if len(starter) < 14:
        hits.append("starter has fewer than 14 source files")
    if src_bytes < 55000:
        hits.append("starter source is below 55 KB")
    if duplicate_rate > 0.20:
        hits.append(f"starter duplicate line rate {duplicate_rate:.3f} exceeds 0.20")

    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    for excluded in ("tests", "solution", "audit", "checkpoints", "milestones", "verifier", "verification"):
        if f"COPY {excluded}" in dockerfile:
            hits.append(f"Dockerfile packages {excluded}")
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    for needle in ("postgres:16.4-alpine", "redis:7.2-alpine", "healthcheck:", "internal: true", "driver: bridge", "db/init", "pg_isready", "redis-cli", "REQUIRE_LIVE_INFRA", "API_BASE_URL: http://api:8080"):
        if needle not in compose:
            hits.append(f"compose is missing {needle}")


    if "network_mode: none" in compose:
        hits.append("compose verify must not use network_mode none")
    for needle in ("pg8000==1.31.2", "redis==5.2.1"):
        if needle not in requirements:
            hits.append(f"requirements.lock is missing {needle}")
    if "pip install --no-cache-dir -r requirements.lock" not in dockerfile:
        hits.append("Dockerfile does not install requirements.lock")
    sql_files = [path for path in ROOT.rglob("*.sql") if ".git" not in path.parts]
    if len(sql_files) != 1 or "db/init" not in str(sql_files[0]):
        hits.append(f"expected one db/init sql file, found {len(sql_files)}")
    seen_hashes = {}
    for path in text_files():
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        rel = str(path.relative_to(ROOT))
        if digest in seen_hashes and path.suffix in {".py", ".sql", ".sh"}:
            hits.append(f"duplicate code file {rel} matches {seen_hashes[digest]}")
        seen_hashes.setdefault(digest, rel)
    fake_phrases = ["no database " + "driver", "without a " + "server", "model_" + "trial"]
    sealed_evidence = {
        "audit/compliance_scan.txt",
        "audit/live_compose_proof.txt",
        "audit/model_" + "trial_diff.patch",
        "audit/model_" + "trial_log.jsonl",
        "audit/model_" + "trial_report.md",
        "milestones/trace.jsonl",
    }
    for path in text_files():
        lowered = path.read_text(encoding="utf-8", errors="ignore").lower()
        rel = str(path.relative_to(ROOT))
        for phrase in fake_phrases:
            if phrase == "model_" + "trial" and rel in sealed_evidence:
                continue
            if phrase in lowered:
                hits.append(f"fake component phrase {phrase} in {rel}")
    modules = {path.stem for path in starter if path.name != "__init__.py"}
    edges = {}
    for path in starter:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        targets = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level == 1 and node.module:
                targets.add(node.module.split(".")[0])
        edges[path.stem] = targets & modules
    reached, stack = set(), ["main"]
    while stack:
        current = stack.pop()
        if current in reached:
            continue
        reached.add(current)
        stack.extend(edges.get(current, set()))
    orphan_modules = sorted(modules - reached)
    if orphan_modules:
        hits.append(f"orphan modules unreachable from main: {orphan_modules}")

    reference = (ROOT / "solution" / "reference.patch").read_text(encoding="utf-8")
    alternative = (ROOT / "solution" / "alt_impl.patch").read_text(encoding="utf-8")
    similarity = difflib.SequenceMatcher(None, reference, alternative).ratio()
    if similarity >= 0.45:
        hits.append(f"patch similarity {similarity:.3f} is not below 0.45")

    inventory = {
        "dependencies": DEPENDENCIES,
        "copyleft_hits": [hit for hit in hits if hit.startswith("copyleft")],
        "all_permissive": not hits,
        "starter_source_files": len(starter),
        "starter_source_bytes": src_bytes,
        "starter_duplicate_line_rate": round(duplicate_rate, 4),
        "patch_similarity": round(similarity, 4),
        "orphan_modules": orphan_modules,
        "version": "v3.0.0",
    }
    (out_dir / "spdx_inventory.json").write_text(
        json.dumps(inventory, indent=2) + "\n", encoding="utf-8"
    )
    lines_out = [
        f"scanned_dependencies={len(DEPENDENCIES)}",
        f"starter_source_files={len(starter)}",
        f"starter_source_bytes={src_bytes}",
        f"starter_duplicate_line_rate={duplicate_rate:.4f}",
        f"patch_similarity={similarity:.4f}",
        f"orphan_modules={len(orphan_modules)}",
        f"compliance_hits={len(hits)}",
        "result=" + ("clean" if not hits else "hits_found"),
    ]
    lines_out.extend(hits)
    (out_dir / "compliance_scan.txt").write_text(
        "\n".join(lines_out) + "\n", encoding="utf-8"
    )

    seed_hash = hashlib.sha256(
        (ROOT / "environment" / "app" / "seed_city.py").read_bytes()
    ).hexdigest()
    repro = [
        f"seed_city_sha256={seed_hash}",
        "seed=417143 nodes=600 shuttles=45 chargers=5",
        "note=hash covers the deterministic seed module; container builds pin base image tags and requirement versions",
    ]
    (out_dir / "repro_hashes.txt").write_text("\n".join(repro) + "\n", encoding="utf-8")
    print("\n".join(lines_out))
    return 0 if not hits else 1


if __name__ == "__main__":
    raise SystemExit(main())
