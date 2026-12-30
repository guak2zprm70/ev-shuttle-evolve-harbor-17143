#!/bin/sh
# Checkpoint verifier for probe m4_ada_and_detour_cap.
export PYTHONDONTWRITEBYTECODE=1
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
TMP_FILE=$(mktemp)
python3 -B "$SCRIPT_DIR/check.py" > "$TMP_FILE" 2>&1
CODE=$?
cat "$TMP_FILE"
rm -f "$TMP_FILE"
if [ "$CODE" -ne 0 ]; then
  exit 1
fi
exit 0
