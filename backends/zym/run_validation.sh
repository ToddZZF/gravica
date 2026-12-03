#!/usr/bin/env bash
# Cross-check the Symbolica and Zym backends on every tensor component of the
# benchmark metrics, then compare them numerically with SymPy.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PY="${PY:-$REPO/.venv-bench/bin/python}"
# By default use the zym wheel installed in the environment.  Set ZYM_PY to a
# source tree's python/ directory to test an in-tree build instead.
ZYM_PY="${ZYM_PY:-}"
cd "$REPO"

"$PY" backends/zym/dump_components.py symbolica
PYTHONPATH="$REPO/backends/zym_backend${ZYM_PY:+:$ZYM_PY}" "$PY" backends/zym/dump_components.py zym
"$PY" backends/zym/compare_components.py
