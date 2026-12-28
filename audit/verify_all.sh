#!/usr/bin/env bash
# Clean room verification. Runs offline with the Python standard library.
# Container path: docker compose build, then docker compose run --rm verifier
# Local path: bash audit/verify_all.sh
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
mkdir -p audit
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
fail=0

copy_repo() {
  mkdir -p "$1"
  tar --exclude='./.git' --exclude='__pycache__' --exclude='.pytest_cache' -cf - . | (cd "$1" && tar -xf -)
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

echo "== negative controls =="
python3 audit/run_negative_controls.py || fail=1

echo "== mutation testing =="
python3 audit/run_mutants.py || fail=1

echo "== milestones structure =="
python3 audit/verify_milestones.py || fail=1

echo "== compliance scan =="
python3 audit/scan_compliance.py || fail=1

echo "== anti cheat suite on reference =="
(cd "$WORK/reference" && python3 -m unittest discover -s tests -p 'test_anti_cheat.py' 2>&1) | tail -n 3

echo "== sha256 sums =="
find . -type f -not -path './.git/*' -not -path '*/__pycache__/*' -not -name 'SHA256SUMS' -print0 \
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
