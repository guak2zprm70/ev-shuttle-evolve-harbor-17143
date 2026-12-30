#!/usr/bin/env bash
# Clean room verification. Runs offline with the Python standard library.
# Container path: docker compose build, then docker compose run --rm app
# Local path: bash audit/verify_all.sh
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
mkdir -p audit
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
export PYTHONDONTWRITEBYTECODE=1
fail=0

copy_repo() {
  mkdir -p "$1"
  tar --exclude='./.git' --exclude='__pycache__' --exclude='.pytest_cache' --exclude='.ruff_cache' -cf - . | (cd "$1" && tar -xf -)
}

run_suite() {
  (cd "$1" && python3 -m unittest discover -s tests 2>&1)
}

echo "== nop baseline must fail =="
copy_repo "$WORK/nop"
run_suite "$WORK/nop" > audit/nop_result.txt 2>&1
nop_code=$?
echo "nop_exit=$nop_code" >> audit/nop_result.txt
tail -n 4 audit/nop_result.txt
if [ "$nop_code" -eq 0 ]; then echo "ERROR nop passed"; fail=1; fi

echo "== reference must pass =="
copy_repo "$WORK/reference"
(cd "$WORK/reference" && git apply solution/reference.patch)
run_suite "$WORK/reference" > audit/oracle_result.txt 2>&1
ref_code=$?
echo "reference_exit=$ref_code" >> audit/oracle_result.txt
tail -n 4 audit/oracle_result.txt
if [ "$ref_code" -ne 0 ]; then echo "ERROR reference failed"; fail=1; fi

echo "== milestone replay on reference =="
(cd "$WORK/reference" && python3 audit/replay_milestones.py) > audit/milestone_replay.txt 2>&1
replay_code=$?
cat audit/milestone_replay.txt
if [ "$replay_code" -ne 0 ]; then fail=1; fi

echo "== alt implementation must pass =="
copy_repo "$WORK/alt"
(cd "$WORK/alt" && git apply solution/alt_impl.patch)
run_suite "$WORK/alt" > audit/alt_impl_result.txt 2>&1
alt_code=$?
echo "alt_exit=$alt_code" >> audit/alt_impl_result.txt
tail -n 4 audit/alt_impl_result.txt
if [ "$alt_code" -ne 0 ]; then echo "ERROR alt failed"; fail=1; fi

echo "== solve script modes =="
copy_repo "$WORK/solve_reference"
(cd "$WORK/solve_reference" && bash solution/solve.sh > "$WORK/solve_reference.log" 2>&1)
solve_ref_code=$?
tail -n 3 "$WORK/solve_reference.log"
if [ "$solve_ref_code" -ne 0 ]; then echo "ERROR solve reference failed"; fail=1; fi
copy_repo "$WORK/solve_alt_target"
ALT=1 bash "$ROOT/solution/solve.sh" "$WORK/solve_alt_target" > "$WORK/solve_alt.log" 2>&1
solve_alt_code=$?
tail -n 3 "$WORK/solve_alt.log"
if [ "$solve_alt_code" -ne 0 ]; then echo "ERROR solve alt target failed"; fail=1; fi

echo "== negative controls =="
python3 audit/run_negative_controls.py || fail=1

echo "== mutation testing =="
python3 audit/run_mutants.py || fail=1

echo "== milestones structure =="
python3 audit/verify_milestones.py || fail=1

echo "== compliance scan =="
python3 audit/scan_compliance.py || fail=1

echo "== clean isolated replay report =="
python3 - "$nop_code" "$ref_code" "$alt_code" "$solve_ref_code" "$solve_alt_code" "$replay_code" <<'PYEOF'
import datetime
import json
import pathlib
import sys

labels = ["nop", "oracle", "alt", "solve_reference", "solve_alt_target", "milestone_replay"]
codes = [int(value) for value in sys.argv[1:]]
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
entries = [
    {"timestamp": stamp, "stage": label, "exit_code": code}
    for label, code in zip(labels, codes)
]
pathlib.Path("audit/isolated_replay_log.jsonl").write_text(
    "".join(json.dumps(entry, sort_keys=True) + "\n" for entry in entries),
    encoding="utf-8",
)
lines = [
    "# Clean isolated replay report",
    "",
    "Each stage ran in a fresh temporary copy of this tree with no",
    "network use and no installed packages beyond the standard library.",
    "The starter copy received no patch, the oracle copy received",
    "solution/reference.patch, and the alternative copy received",
    "solution/alt_impl.patch. Solve script stages exercised the no",
    "argument form and the ALT target path form. Milestone replay ran",
    "every checkpoint script inside the oracle copy.",
    "",
]
for entry in entries:
    lines.append(f"stage {entry['stage']} exit {entry['exit_code']} at {stamp}")
lines.append("")
lines.append("Recorded outputs sit beside this report in audit/nop_result.txt,")
lines.append("audit/oracle_result.txt, audit/alt_impl_result.txt and")
lines.append("audit/milestone_replay.txt. Mutation and negative control")
lines.append("outcomes are recorded by their own scripts in the same folder.")
pathlib.Path("audit/clean_replay_report.md").write_text(
    "\n".join(lines) + "\n", encoding="utf-8"
)
print("replay report written")
PYEOF

echo "== sha256 sums =="
find . -type f -not -path './.git/*' -not -path '*/__pycache__/*' -not -name '*.pyc' -not -name 'SHA256SUMS' -print0 \
  | sort -z | xargs -0 sha256sum > "$WORK/SHA256SUMS.tmp"
sed -i 's|  \./|  |' "$WORK/SHA256SUMS.tmp"
mv "$WORK/SHA256SUMS.tmp" audit/SHA256SUMS
sha256sum -c audit/SHA256SUMS > "$WORK/sha_check.txt" 2>&1
sha_code=$?
echo "sha256sum_check_exit=$sha_code files=$(wc -l < audit/SHA256SUMS)"
if [ "$sha_code" -ne 0 ]; then cat "$WORK/sha_check.txt"; fail=1; fi

if [ "$fail" -eq 0 ]; then
  echo "VERIFY_ALL_PASS nop_exit=$nop_code reference_exit=$ref_code alt_exit=$alt_code"
else
  echo "VERIFY_ALL_FAIL"
fi
exit "$fail"
