#!/usr/bin/env bash
# Public-prefix replay of the released CleanANN artifact; independent of arXiv 7458177.
# Submit from Epzero after extracting cleanann-execution-20261202.tar.gz.
#SBATCH --job-name=cleanann-replay
#SBATCH --account=coc
#SBATCH --qos=coc-ice
#SBATCH --partition=coc-cpu,ice-cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=64
#SBATCH --exclusive
#SBATCH --mem=200G
#SBATCH --tmp=80G
#SBATCH --time=15:50:00
#SBATCH --output=cleanann-replay-%j.log
set -euo pipefail
ROOT="${SLURM_SUBMIT_DIR:?submit from Epzero}"
PACKAGE="$ROOT/cleanann-execution-20261202"
BOOTSTRAP="${CLEANANN_PYTHON:-$ROOT/build/pace-longeval/venv/bin/python}"
OUTPUT="$ROOT/build/pace-cleanann-replay/jobs/${SLURM_JOB_ID:?requires Slurm}"
export PYTHONDONTWRITEBYTECODE=1
PHASE=preflight
mkdir -p "$(dirname "$OUTPUT")"
mkdir "$OUTPUT"
finish() {
    code=$?
    trap - EXIT
    if [ -n "${STAGE:-}" ] && [ -d "$STAGE/evidence" ]; then
        if ! cp -a "$STAGE/evidence/." "$OUTPUT/"; then
            code=1
            PHASE="${PHASE}-evidence-copy-failed"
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
test -x "$BOOTSTRAP"
test "${SLURM_CPUS_PER_TASK:-0}" -ge 64
(cd "$PACKAGE" && sha256sum --check --quiet --strict SHA256SUMS)
cp "$PACKAGE/manifest.json" "$OUTPUT/"
cp "$PACKAGE/SHA256SUMS" "$OUTPUT/package-SHA256SUMS"
TEMP_ROOT="${SLURM_TMPDIR:-${TMPDIR:-}}"
: "${TEMP_ROOT:?Slurm must provide node-local storage}"
TEMP_ROOT="$(realpath -e "$TEMP_ROOT")"
FSTYPES="$(findmnt -rn -o FSTYPE -T "$TEMP_ROOT")"
test -n "$FSTYPES"
while IFS= read -r fs; do
    case "$fs" in xfs|ext4|ext3|btrfs|zfs) ;; *) echo "Not a local filesystem: $fs" >&2; exit 1;; esac
done <<< "$FSTYPES"
"$BOOTSTRAP" -c 'import shutil,sys; assert shutil.disk_usage(sys.argv[1]).free >= 60*1024**3, "need 60 GiB free node-local space"' "$TEMP_ROOT"
STAGE="$(mktemp -d "$TEMP_ROOT/cleanann-replay-${SLURM_JOB_ID}.XXXXXX")"
mkdir "$STAGE/evidence" "$STAGE/tmp"
export TMPDIR="$STAGE/tmp" PIP_CACHE_DIR="$STAGE/pip-cache"
export CARGO_HOME="$STAGE/cargo" RUSTUP_HOME="$STAGE/rustup" CARGO_TARGET_DIR="$STAGE/target"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
{ date -u; lscpu; free -b; findmnt -T "$STAGE"; scontrol show job "$SLURM_JOB_ID"; } > "$STAGE/evidence/hardware.txt"
module purge
module load gcc/13.3.0
PHASE=environment
"$BOOTSTRAP" -m venv "$STAGE/venv"
PYTHON="$STAGE/venv/bin/python"
"$PYTHON" -m pip install --only-binary=:all: numpy==2.4.6 PyYAML==6.0.3 pytest==9.2.0 > "$STAGE/evidence/environment.log" 2>&1
"$PYTHON" -m pip freeze > "$STAGE/evidence/packages.txt"
"$PYTHON" "$PACKAGE/cleanann_execution.py" verify-package "$PACKAGE" > "$STAGE/evidence/package-check.json"
PHASE=tests
"$PYTHON" -m pytest -q -p no:cacheprovider --basetemp="$STAGE/pytest" \
    --junitxml="$STAGE/evidence/tests.xml" "$PACKAGE/tests" > "$STAGE/evidence/tests.log" 2>&1
PHASE=toolchain
cd "$STAGE"
curl --fail --location --silent --show-error https://static.rust-lang.org/rustup/dist/x86_64-unknown-linux-gnu/rustup-init -o rustup-init
curl --fail --location --silent --show-error https://static.rust-lang.org/rustup/dist/x86_64-unknown-linux-gnu/rustup-init.sha256 -o rustup-init.sha256
sha256sum --check rustup-init.sha256 > "$STAGE/evidence/toolchain-check.txt"
chmod u+x rustup-init
./rustup-init -y --no-modify-path --profile minimal --default-toolchain 1.92.0 > "$STAGE/evidence/toolchain.log" 2>&1
export PATH="$CARGO_HOME/bin:$PATH"
rustc +1.92.0 --version > "$STAGE/evidence/rust-version.txt"
PHASE=build
cp -a "$PACKAGE/upstream" "$STAGE/source"
cd "$STAGE/source"
cargo +1.92.0 build --locked --release -p diskann-benchmark --jobs 8 > "$STAGE/evidence/build.log" 2>&1
sha256sum "$CARGO_TARGET_DIR/release/diskann-benchmark" > "$STAGE/evidence/binary.sha256"
PHASE=download
/usr/bin/time -v -o "$STAGE/evidence/download-resources.txt" "$PYTHON" "$PACKAGE/msturing_download.py" "$STAGE/data" > "$STAGE/evidence/download.log" 2>&1
cp "$STAGE/data/complete.json" "$STAGE/evidence/data-provenance.json"
PHASE=groundtruth
/usr/bin/time -v -o "$STAGE/evidence/groundtruth-resources.txt" "$PYTHON" "$PACKAGE/cleanann_groundtruth.py" prepare \
    "$STAGE/data/base.fbin" "$STAGE/data/queries.fbin" "$PACKAGE/msturing-10M_slidingwindow_runbook.yaml" msturing-10M \
    --workers 64 --output "$STAGE/truth" > "$STAGE/evidence/groundtruth.log" 2>&1
cp "$STAGE/truth/plan.json" "$STAGE/evidence/groundtruth-plan.json"
cp "$STAGE/truth/complete.json" "$STAGE/evidence/groundtruth-complete.json"
PHASE=truth-audit
"$PYTHON" "$PACKAGE/cleanann_execution.py" audit-truth "$STAGE/data" "$STAGE/truth" "$STAGE/data/truth-audit.json" > "$STAGE/evidence/truth-audit.log" 2>&1
cp "$STAGE/data/truth-audit.json" "$STAGE/evidence/"
cp "$PACKAGE/msturing-replay.json" "$PACKAGE/msturing-10M_slidingwindow_runbook.yaml" "$STAGE/data/"
mkdir "$STAGE/data/gt"
find "$STAGE/truth/gt" -maxdepth 1 -type f -exec ln {} "$STAGE/data/gt/" \;
PHASE=replay
/usr/bin/time -v -o "$STAGE/evidence/replay-resources.txt" "$PYTHON" "$PACKAGE/cleanann_execution.py" run \
    "$CARGO_TARGET_DIR/release/diskann-benchmark" "$STAGE/data" "$STAGE/evidence/replay" > "$STAGE/evidence/replay.log" 2>&1
PHASE=done
printf 'Completed public-prefix artifact replay: %s\n' "$OUTPUT"
