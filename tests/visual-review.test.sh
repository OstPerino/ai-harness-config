#!/bin/sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
python3 "$ROOT/tests/visual_review_cases.py"
VISUAL_REVIEW_NODE=${VISUAL_REVIEW_NODE:-node}
export VISUAL_REVIEW_NODE
if "$VISUAL_REVIEW_NODE" --version >/dev/null 2>&1; then
  python3 "$ROOT/tests/visual_capture_cases.py"
else
  printf '%s\n' 'visual-review: SKIP Node filesystem/redirect adapter tests (set VISUAL_REVIEW_NODE to a working Node.js); Python tests passed'
fi
