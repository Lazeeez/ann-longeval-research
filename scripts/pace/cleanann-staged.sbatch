#!/usr/bin/env bash
#SBATCH --account=coc
#SBATCH --qos=coc-ice
#SBATCH --partition=coc-cpu,ice-cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --mem=64G
#SBATCH --tmp=25G
#SBATCH --output=cleanann-staged-%A_%a.log
# Resources are supplied by submit-cleanann-staged.sh. No --exclusive request.
set -euo pipefail
PHASE=${1:?stage required}
RUN=${2:?persistent run directory required}
ROOT=${SLURM_SUBMIT_DIR:?submit from Epzero}
ADDON="$ROOT/cleanann-staged-20261203"
PACKAGE="$ROOT/cleanann-execution-20261202"
case "$RUN" in "$ROOT/build/pace-cleanann-staged/"*) ;; *) echo 'Unexpected run directory' >&2; exit 2;; esac
case "$PHASE" in prepare|truth|merge|arm|collect) ;; *) exit 2;; esac
(cd "$ADDON" && sha256sum --check --quiet --strict SHA256SUMS)
(cd "$PACKAGE" && sha256sum --check --quiet --strict SHA256SUMS)
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$ADDON:$PACKAGE"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
TASK=${SLURM_ARRAY_TASK_ID:-none}
OUT="$RUN/jobs/${SLURM_JOB_ID}-${PHASE}-${TASK}"
mkdir -p "$RUN/jobs"
mkdir "$OUT"
finish() {
  code=$?
  trap - EXIT
  printf 'exit_code=%s phase=%s\n' "$code" "$PHASE" > "$OUT/status.txt"
  exit "$code"
}
trap finish EXIT
{ date -u; hostname; lscpu; free -b; scontrol show job "$SLURM_JOB_ID"; } > "$OUT/hardware.txt" 2>&1
LOCAL=${SLURM_TMPDIR:-${TMPDIR:-}}
: "${LOCAL:?requires node-local temporary storage}"
LOCAL=$(realpath -e "$LOCAL")
case "$(findmnt -rn -o FSTYPE -T "$LOCAL")" in xfs|ext4|ext3|btrfs|zfs) ;; *) echo 'Not node-local storage' >&2; exit 1;; esac
WORK=$(mktemp -d "$LOCAL/cleanann-staged-${SLURM_JOB_ID}.XXXXXX")
BOOTSTRAP=${CLEANANN_PYTHON:-$ROOT/build/pace-longeval/venv/bin/python}
"$BOOTSTRAP" -m venv "$WORK/venv"
PYTHON="$WORK/venv/bin/python"
export TMPDIR="$WORK" PIP_CACHE_DIR="$WORK/pip-cache"
"$PYTHON" -m pip install --only-binary=:all: numpy==2.4.6 PyYAML==6.0.3 pytest==9.2.0 > "$OUT/environment.log" 2>&1
"$PYTHON" -m pip freeze > "$OUT/packages.txt"
"$PYTHON" -c 'import shutil,sys; assert shutil.disk_usage(sys.argv[1]).free >= 10*1024**3, "need 10 GiB local space"' "$WORK"
if [ "$PHASE" = prepare ]; then
  test ! -e "$RUN/prepared.json"
  cp "$PACKAGE/SHA256SUMS" "$RUN/package-SHA256SUMS"
  cp "$ADDON/SHA256SUMS" "$RUN/addon-SHA256SUMS"
  cp "$OUT/hardware.txt" "$RUN/hardware.txt"
  "$PYTHON" "$PACKAGE/cleanann_execution.py" verify-package "$PACKAGE" > "$OUT/package-check.json"
  "$PYTHON" -m pytest -q -p no:cacheprovider --basetemp="$WORK/frozen-tests" --junitxml="$RUN/tests.xml" "$PACKAGE/tests" > "$OUT/tests.log" 2>&1
  "$PYTHON" -m pytest -q -p no:cacheprovider --basetemp="$WORK/checkpoint-tests" --junitxml="$RUN/checkpoint-tests.xml" "$ADDON/tests" > "$OUT/checkpoint-tests.log" 2>&1
  if [ ! -d "$RUN/data" ]; then
    DATA_STAGE=$(mktemp -d "$RUN/data-attempt.XXXXXX")
    "$PYTHON" "$PACKAGE/msturing_download.py" "$DATA_STAGE/data" > "$OUT/download.log" 2>&1
    mv "$DATA_STAGE/data" "$RUN/data"
  fi
  module purge
  module load gcc/13.3.0
  export CARGO_HOME="$WORK/cargo" RUSTUP_HOME="$WORK/rustup" CARGO_TARGET_DIR="$WORK/target"
  cd "$WORK"
  curl -fsSL https://static.rust-lang.org/rustup/dist/x86_64-unknown-linux-gnu/rustup-init -o rustup-init
  curl -fsSL https://static.rust-lang.org/rustup/dist/x86_64-unknown-linux-gnu/rustup-init.sha256 -o rustup-init.sha256
  sha256sum --check rustup-init.sha256 > "$OUT/rustup-check.txt"
  chmod u+x rustup-init
  ./rustup-init -y --no-modify-path --profile minimal --default-toolchain 1.92.0 > "$OUT/rustup.log" 2>&1
  export PATH="$CARGO_HOME/bin:$PATH"
  rustc +1.92.0 --version > "$OUT/rust-version.txt"
  cp -a "$PACKAGE/upstream" "$WORK/source"
  cd "$WORK/source"
  cargo +1.92.0 build --locked --release -p diskann-benchmark --jobs 8 > "$OUT/build.log" 2>&1
  cp "$CARGO_TARGET_DIR/release/diskann-benchmark" "$RUN/diskann-benchmark.part"
  mv "$RUN/diskann-benchmark.part" "$RUN/diskann-benchmark"
  "$PYTHON" "$ADDON/cleanann_checkpoint_truth.py" init "$RUN/data/base.fbin" "$RUN/data/queries.fbin" \
    "$PACKAGE/msturing-10M_slidingwindow_runbook.yaml" msturing-10M "$RUN/truth" --workers 16 --query-batch 1000 > "$OUT/init.json"
  "$PYTHON" - "$RUN" <<'PY'
from pathlib import Path
import sys
from cleanann_checkpoint_truth import atomic
from cleanann_reproduction import sha256
run=Path(sys.argv[1])
atomic(run/'prepared.json',{'status':'complete','binary_sha256':sha256(run/'diskann-benchmark'),'plan_sha256':sha256(run/'truth/plan.json')})
PY
elif [ "$PHASE" = truth ]; then
  test "${SLURM_CPUS_PER_TASK:-0}" -ge 16
  "$PYTHON" "$ADDON/cleanann_checkpoint_truth.py" shard "$RUN/truth" "$TASK" > "$OUT/shard.json" 2>&1
elif [ "$PHASE" = merge ]; then
  "$PYTHON" "$ADDON/cleanann_checkpoint_truth.py" assemble "$RUN/truth" > "$OUT/assemble.json" 2>&1
  "$PYTHON" "$ADDON/cleanann_staged.py" publish-inputs "$PACKAGE" "$RUN" > "$OUT/truth-audit.log" 2>&1
elif [ "$PHASE" = arm ]; then
  test "${SLURM_CPUS_PER_TASK:-0}" -ge 64
  "$PYTHON" "$ADDON/cleanann_staged.py" arm "$PACKAGE" "$RUN" "$TASK" "$WORK" > "$OUT/arm.json" 2>&1
else
  "$PYTHON" "$ADDON/cleanann_staged.py" collect "$PACKAGE" "$RUN" "$RUN/result-${SLURM_JOB_ID}" > "$OUT/collect.json" 2>&1
fi
