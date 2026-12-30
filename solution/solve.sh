#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
TARGET="${1:-$REPO_ROOT}"
TARGET="$(cd "$TARGET" && pwd)"

if [ "${ALT:-0}" = "1" ]; then
  PATCH="$SCRIPT_DIR/alt_impl.patch"
  LABEL="alt"
else
  PATCH="$SCRIPT_DIR/reference.patch"
  LABEL="reference"
fi

cd "$TARGET"
if git apply --check --reverse "$PATCH" 2>/dev/null; then
  echo "$LABEL already applied in $TARGET"
else
  git apply "$PATCH"
  echo "$LABEL applied in $TARGET"
fi

if [ -d "$TARGET/tests" ]; then
  PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -p 'test_outputs.py'
fi
