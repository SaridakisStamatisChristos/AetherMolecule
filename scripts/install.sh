#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
bundle="${1:-}"
envdir="${2:-.venv}"
if [[ -n "$bundle" && ! -f "$bundle/requirements.lock" ]]; then
  echo "Offline bundle requires requirements.lock and wheelhouse/" >&2; exit 2
fi
python3 -m venv "$envdir"
if [[ -n "$bundle" ]]; then
  "$envdir/bin/python" -m pip install --no-index --find-links "$bundle/wheelhouse" --require-hashes -r "$bundle/requirements.lock"
else
  "$envdir/bin/python" -m pip install .
fi
"$envdir/bin/python" -m pip check
"$envdir/bin/aethermolecule" doctor
