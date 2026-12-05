#!/usr/bin/env bash
# Login-node setup of the Epzero 1.0.1 twin of the shared LongEval environment (docs/rerun-v101.md).
# Creates build/pace-longeval/venv-v101: Python 3.12 from the existing staging (uv), every package of the frozen
# research/longeval/requirements.txt at the same version except Epzero (1.0.1 instead of 0.5.0). The shared venv the
# original runs used is not touched. Run once from the LongEval checkout, before submitting any *-v101 package:
#   bash scripts/pace/longeval-v101-env.sh            (or, from an unpacked package: bash PACKAGE/scripts/pace/...)
set -euo pipefail
ROOT="${LONGEVAL_ROOT:-$PWD}"
STAGE="$ROOT/build/pace-longeval"
UV="$STAGE/tools/bin/uv"
VENV="$STAGE/venv-v101"
REQUIREMENTS="${REQUIREMENTS:-$ROOT/research/longeval/requirements.txt}"
[ -x "$UV" ] || { echo "missing $UV: run from the LongEval checkout whose staging exists" >&2; exit 1; }
[ -f "$REQUIREMENTS" ] || { echo "missing $REQUIREMENTS" >&2; exit 1; }
exec 9>"$STAGE/setup.lock"
flock -n 9 || { echo 'Another setup or job holds the research environment lock' >&2; exit 1; }
if [ -x "$VENV/bin/python" ]; then
    "$VENV/bin/python" -c 'import epzero; assert epzero.__version__ == "1.0.1", epzero.__version__' \
        && { echo "$VENV already holds Epzero 1.0.1"; exit 0; }
    echo "$VENV exists without Epzero 1.0.1: remove it and run again" >&2; exit 1
fi
export UV_PYTHON_INSTALL_DIR="$STAGE/python" UV_CACHE_DIR="$STAGE/uv-cache" PIP_DISABLE_PIP_VERSION_CHECK=1
"$UV" venv --python 3.12 --seed "$VENV"
PINS="$(mktemp)"
sed 's/^epzero==.*/epzero==1.0.1/' "$REQUIREMENTS" > "$PINS"
grep -q '^epzero==1.0.1$' "$PINS" || { echo 'requirements do not pin epzero' >&2; exit 1; }
"$VENV/bin/python" -m pip install --only-binary=:all: -r "$PINS"
"$VENV/bin/python" -c 'import epzero, faiss; assert epzero.__version__ == "1.0.1", epzero.__version__'
{ date -u; "$VENV/bin/python" --version; "$VENV/bin/python" -m pip freeze; } > "$STAGE/venv-v101-receipt.txt"
rm -f "$PINS"
echo "Ready: $VENV (Epzero 1.0.1). Receipt: $STAGE/venv-v101-receipt.txt"
