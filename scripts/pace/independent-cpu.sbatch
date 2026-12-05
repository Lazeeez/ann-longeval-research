#!/usr/bin/env bash
# Independent CPU validation/cost run; no dependency on arXiv job 7458177 and no GPU request.
# Submit from Epzero after extracting independent-20261202.tar.gz.
#SBATCH --job-name=oryx-independent
#SBATCH --account=coc
#SBATCH --qos=coc-ice
#SBATCH --partition=coc-cpu,ice-cpu
#SBATCH --constraint=gold6226
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=24
#SBATCH --exclusive
#SBATCH --mem=64G
#SBATCH --tmp=20G
#SBATCH --time=04:00:00
#SBATCH --output=oryx-independent-%j.log
set -euo pipefail
ROOT="${SLURM_SUBMIT_DIR:?submit from Epzero}"
PACKAGE="$ROOT/independent-20261202"
BOOTSTRAP_PYTHON="${ORYX_PYTHON:-$ROOT/build/pace-longeval/venv/bin/python}"
OUTPUT="$ROOT/build/pace-independent/jobs/${SLURM_JOB_ID:?requires Slurm}"
mkdir -p "$(dirname "$OUTPUT")"
mkdir "$OUTPUT"
PHASE=preflight
finish() {
    code=$?
    trap - EXIT
    if [ -n "${STAGE:-}" ] && [ -d "$STAGE/evidence" ]; then
        if ! cp -a "$STAGE/evidence/." "$OUTPUT/"; then
            echo "Evidence copy failed; node-local evidence: $STAGE/evidence" >&2
            code=1
            PHASE="${PHASE}-copy-failed"
        fi
    fi
    printf 'exit_code=%s phase=%s\n' "$code" "$PHASE" > "$OUTPUT/status.txt"
    if ! (cd "$OUTPUT" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS); then
        code=1
        printf 'exit_code=1 phase=%s-checksum-failed\n' "$PHASE" > "$OUTPUT/status.txt"
    fi
    exit "$code"
}
trap finish EXIT
test -x "$BOOTSTRAP_PYTHON"
(cd "$PACKAGE" && sha256sum --check --quiet --strict SHA256SUMS)
cp "$PACKAGE/SHA256SUMS" "$OUTPUT/package-SHA256SUMS"
TEMP_ROOT="${SLURM_TMPDIR:-${TMPDIR:-}}"
: "${TEMP_ROOT:?Slurm must supply node-local temporary storage}"
TEMP_ROOT="$(realpath -e "$TEMP_ROOT")"
FSTYPES="$(findmnt -rn -o FSTYPE -T "$TEMP_ROOT")"
test -n "$FSTYPES"
while IFS= read -r fs; do
    case "$fs" in xfs|ext4|ext3|btrfs|zfs) ;; *) echo "Not a recognized node-local filesystem: $fs" >&2; exit 1;; esac
done <<< "$FSTYPES"
"$BOOTSTRAP_PYTHON" -c 'import shutil,sys; assert shutil.disk_usage(sys.argv[1]).free >= 12*1024**3' "$TEMP_ROOT"
STAGE="$(mktemp -d "$TEMP_ROOT/oryx-independent-${SLURM_JOB_ID}.XXXXXX")"
mkdir "$STAGE/evidence" "$STAGE/tmp"
export TMPDIR="$STAGE/tmp" PIP_CACHE_DIR="$STAGE/pip-cache"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 CMAKE_BUILD_PARALLEL_LEVEL=4
module purge
module load gcc/13.3.0
"$BOOTSTRAP_PYTHON" -m venv "$STAGE/venv"
PYTHON="$STAGE/venv/bin/python"
PHASE=environment
"$PYTHON" -m pip install --only-binary=:all: numpy==2.4.6 pytest==8.3.5 pytrec-eval-terrier==0.5.11 PyYAML==6.0.3 > "$STAGE/evidence/environment.log" 2>&1
"$PYTHON" -c 'import pytrec_eval, yaml' >> "$STAGE/evidence/environment.log" 2>&1
PHASE=build
"$PYTHON" -m pip install --no-deps "$PACKAGE/engine" -Cbuild-dir="$STAGE/cmake" > "$STAGE/evidence/build.log" 2>&1
"$PYTHON" -m pip freeze > "$STAGE/evidence/packages.txt"
{ date -u; lscpu; } > "$STAGE/evidence/hardware.txt"
PHASE=tests
"$PYTHON" -m pytest -q -p no:cacheprovider --basetemp="$STAGE/pytest" \
    --junitxml="$STAGE/evidence/tests.xml" "$PACKAGE/scripts/pace/tests" \
    "$PACKAGE/engine/python/tests/test_ir.py" "$PACKAGE/engine/python/tests/test_snapshots.py" \
    "$PACKAGE/engine/python/tests/test_collection_cli.py" "$PACKAGE/engine/python/tests/test_collection_ids.py" \
    "$PACKAGE/engine/python/tests/test_collection_compact.py" "$PACKAGE/engine/python/tests/test_storage_reclamation.py" \
    "$PACKAGE/engine/python/tests/test_ingest.py" "$PACKAGE/engine/python/tests/test_epzero.py" \
    "$PACKAGE/engine/python/tests/test_auto.py" "$PACKAGE/engine/python/tests/test_metadata.py" > "$STAGE/evidence/tests.log" 2>&1
# All workloads run sequentially on one exclusive node. This avoids the overlapping local
# diagnostic activity that disqualifies the development run's timings from performance claims.
PHASE=budget
"$PYTHON" "$PACKAGE/scripts/pace/stream_budget.py" run "$PACKAGE/data/fashion-budget.npz" "$STAGE/evidence/budget" > "$STAGE/evidence/budget.log" 2>&1
"$PYTHON" "$PACKAGE/scripts/pace/audit_stream_budget.py" "$PACKAGE/data/fashion-budget.npz" "$STAGE/evidence/budget" "$STAGE/evidence/budget-audit.json"
PHASE=mechanism
"$PYTHON" "$PACKAGE/scripts/pace/arrival_mechanism.py" "$PACKAGE/data/fashion-mechanism.npz" "$STAGE/evidence/mechanism" > "$STAGE/evidence/mechanism.log" 2>&1
"$PYTHON" "$PACKAGE/scripts/pace/audit_arrival_mechanism.py" "$PACKAGE/data/fashion-mechanism.npz" "$STAGE/evidence/mechanism" "$STAGE/evidence/mechanism-audit.json"
PHASE=sustained
"$PYTHON" "$PACKAGE/scripts/pace/collection_sustained.py" "$STAGE/evidence/sustained" > "$STAGE/evidence/sustained.log" 2>&1
PHASE=recovery
"$PYTHON" "$PACKAGE/scripts/pace/collection_recovery.py" run "$STAGE/evidence/recovery" --cycles 48 > "$STAGE/evidence/recovery.log" 2>&1
PHASE=done
echo 'Completed independent CPU development validation. This is not paper-scale efficacy evidence.'
