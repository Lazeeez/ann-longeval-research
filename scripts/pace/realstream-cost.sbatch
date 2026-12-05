#!/usr/bin/env bash
# Exploratory LongEval cost grid. Each array task runs seven arms sequentially.
#SBATCH --job-name=oryx-real-cost
#SBATCH --account=coc
#SBATCH --qos=coc-ice
#SBATCH --partition=coc-cpu,ice-cpu
#SBATCH --constraint=gold6226
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=24
#SBATCH --exclusive
#SBATCH --mem=64G
#SBATCH --tmp=160G
#SBATCH --time=15:50:00
#SBATCH --array=0-8%1
#SBATCH --output=oryx-real-cost-%A_%a.log
set -euo pipefail
ROOT="${SLURM_SUBMIT_DIR:?submit from Epzero}"
PACKAGE="$ROOT/realstream-cost-20261202"
BOOTSTRAP="${ORYX_PYTHON:-$ROOT/build/pace-longeval/venv/bin/python}"
TASK="${SLURM_ARRAY_TASK_ID:?requires array task}"
case "$TASK" in [0-8]) ;; *) echo 'unexpected task' >&2; exit 2;; esac
SEEDS=(17 29 43)
FRACTIONS=(0 0.1 0.3)
SEED="${SEEDS[$((TASK / 3))]}"
FRACTION="${FRACTIONS[$((TASK % 3))]}"
OUTPUT="$ROOT/build/pace-realstream-cost/jobs/${SLURM_ARRAY_JOB_ID}_${TASK}"
mkdir -p "$(dirname "$OUTPUT")"
mkdir "$OUTPUT"
PHASE=preflight
finish() {
    code=$?
    trap - EXIT
    if [ -n "${STAGE:-}" ] && [ -d "$STAGE/evidence" ]; then
        if ! cp -a "$STAGE/evidence/." "$OUTPUT/"; then code=1; PHASE="${PHASE}-copy-failed"; fi
    fi
    printf 'exit_code=%s phase=%s\n' "$code" "$PHASE" > "$OUTPUT/status.txt"
    if ! (cd "$OUTPUT" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS); then
        code=1
        printf 'exit_code=1 phase=%s-checksum-failed\n' "$PHASE" > "$OUTPUT/status.txt"
    fi
    exit "$code"
}
trap finish EXIT
test -x "$BOOTSTRAP"
(cd "$PACKAGE" && sha256sum --check --quiet --strict SHA256SUMS)
cp "$PACKAGE/SHA256SUMS" "$OUTPUT/package-SHA256SUMS"
cp "$PACKAGE/protocol.json" "$OUTPUT/"
TEMP_ROOT="${SLURM_TMPDIR:-${TMPDIR:-}}"
: "${TEMP_ROOT:?Slurm must provide node-local storage}"
TEMP_ROOT="$(realpath -e "$TEMP_ROOT")"
FSTYPES="$(findmnt -rn -o FSTYPE -T "$TEMP_ROOT")"
test -n "$FSTYPES"
while IFS= read -r fs; do
    case "$fs" in xfs|ext4|ext3|btrfs|zfs) ;; *) echo "Not a local filesystem: $fs" >&2; exit 1;; esac
done <<< "$FSTYPES"
"$BOOTSTRAP" -c 'import shutil,sys; assert shutil.disk_usage(sys.argv[1]).free >= 130*1024**3, "need 130 GiB free node-local disk"' "$TEMP_ROOT"
STAGE="$(mktemp -d "$TEMP_ROOT/oryx-cost-${SLURM_JOB_ID}.XXXXXX")"
mkdir "$STAGE/evidence" "$STAGE/tmp"
export TMPDIR="$STAGE/tmp" PIP_CACHE_DIR="$STAGE/pip-cache" PYTHONDONTWRITEBYTECODE=1
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 CMAKE_BUILD_PARALLEL_LEVEL=4
export PYTHONPATH="$PACKAGE/legacy"
module purge
module load gcc/13.3.0
PHASE=environment
"$BOOTSTRAP" -m venv "$STAGE/venv"
PYTHON="$STAGE/venv/bin/python"
"$PYTHON" -m pip install --only-binary=:all: numpy==2.4.6 pytest==9.2.0 lz4==4.4.5 npids==0.1.3 > "$STAGE/evidence/environment.log" 2>&1
PHASE=build
"$PYTHON" -m pip install --no-deps "$PACKAGE/engine" -Cbuild-dir="$STAGE/cmake" > "$STAGE/evidence/build.log" 2>&1
"$PYTHON" -m pip freeze > "$STAGE/evidence/packages.txt"
{ date -u; lscpu; free -b; scontrol show job "$SLURM_JOB_ID"; } > "$STAGE/evidence/hardware.txt"
printf 'seed=%s deletion_fraction=%s\n' "$SEED" "$FRACTION" > "$STAGE/evidence/task.txt"
PHASE=tests
"$PYTHON" -m pytest -q -p no:cacheprovider "$PACKAGE/scripts/pace/tests" \
    --basetemp="$STAGE/pytest" --junitxml="$STAGE/evidence/tests.xml" > "$STAGE/evidence/tests.log" 2>&1
PHASE=prepare-dense
cd "$STAGE"
/usr/bin/time -v -o "$STAGE/evidence/preparation-resources.txt" "$PYTHON" -m research.longeval prepare-dense \
    "$STAGE/dense" --output "$STAGE/preparation" > "$STAGE/evidence/preparation.log" 2>&1
cp "$STAGE/preparation/job.json" "$STAGE/evidence/preparation.json"
cp "$STAGE/preparation/vectors/audit.json" "$STAGE/evidence/vector-audit.json"
PHASE=sample
/usr/bin/time -v -o "$STAGE/evidence/sample-resources.txt" "$PYTHON" -m research.longeval.insertion_pilot prepare \
    "$STAGE/dense" "$PACKAGE/legacy/inputs" "$STAGE/sample" --count 300000 > "$STAGE/evidence/sample.log" 2>&1
cp "$STAGE/sample/sample.json" "$STAGE/evidence/"
"$PYTHON" "$PACKAGE/scripts/pace/realstream_cost.py" prepare "$STAGE/sample" "$STAGE/inputs" > "$STAGE/evidence/input-preparation.log" 2>&1
cp "$STAGE/inputs/complete.json" "$STAGE/evidence/input-provenance.json"
PHASE=measure
/usr/bin/time -v -o "$STAGE/evidence/measurement-resources.txt" "$PYTHON" "$PACKAGE/scripts/pace/realstream_cost.py" run \
    "$STAGE/inputs" "$STAGE/evidence/budget" --seed "$SEED" --fraction "$FRACTION" > "$STAGE/evidence/measurement.log" 2>&1
PHASE=done
printf 'Completed real-stream cost task %s: %s\n' "$TASK" "$OUTPUT"
