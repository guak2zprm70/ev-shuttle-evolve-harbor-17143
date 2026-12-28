#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if git apply --check --reverse solution/reference.patch 2>/dev/null; then
  echo "reference already applied"
else
  git apply solution/reference.patch
  echo "reference applied"
fi
python3 -m unittest discover -s tests -p 'test_outputs.py'
