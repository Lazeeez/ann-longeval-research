#!/usr/bin/env bash
# Small native readiness job. No real datasets, GPU, or paper-result claims.
# Submit from the existing PACE LongEval checkout after unpacking the verified package.
#SBATCH --job-name=cleanann-ready
#SBATCH --account=coc
#SBATCH --qos=coc-ice
#SBATCH --partition=coc-cpu,ice-cpu
#SBATCH --constraint=gold6226
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=48G
#SBATCH --tmp=20G
#SBATCH --time=01:00:00
#SBATCH --output=cleanann-ready-%j.log
set -euo pipefail
cd "${SLURM_SUBMIT_DIR:?submit from the research checkout}"
ROOT="$PWD"
PACKAGE="$ROOT/cleanann-readiness-01"
PYTHON="${CLEANANN_PYTHON:-$ROOT/build/pace-longeval/venv/bin/python}"
OUTPUT="$ROOT/build/pace-cleanann-readiness/jobs/${SLURM_JOB_ID:?requires Slurm}"
PHASE=preflight
mkdir -p "$(dirname "$OUTPUT")"
mkdir "$OUTPUT"
finish() {
    code=$?
    trap - EXIT
    if [ -n "${STAGE:-}" ]; then
        for file in build.log native-tests.log python-tests.log readiness.json packages.txt; do
            [ ! -f "$STAGE/$file" ] || cp "$STAGE/$file" "$OUTPUT/" || true
        done
        if [ -d "$STAGE/inputs" ]; then
            find "$STAGE/inputs" -maxdepth 1 -type f -name '*.json' -exec cp {} "$OUTPUT/" \; || true
        fi
        if [ -d "$STAGE/results" ]; then cp -a "$STAGE/results" "$OUTPUT/" || true; fi
    fi
    printf 'exit_code=%s phase=%s\n' "$code" "$PHASE" | tee "$OUTPUT/status.txt"
    (cd "$OUTPUT" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS) || true
    exit "$code"
}
trap finish EXIT
test -x "$PYTHON"
(cd "$PACKAGE" && sha256sum --check --quiet --strict SHA256SUMS)
"$PYTHON" "$PACKAGE/cleanann_reproduction.py" verify "$PACKAGE"
cp "$PACKAGE/provenance.json" "$PACKAGE/manifest.json" "$OUTPUT/"
{ date -u; hostname; lscpu; } > "$OUTPUT/hardware.txt"

# Never put toolchains, Cargo caches, compiled objects, or generated vectors on shared scratch.
TEMP_ROOT="${SLURM_TMPDIR:-${TMPDIR:-}}"
: "${TEMP_ROOT:?no node-local temporary directory supplied by Slurm}"
TEMP_ROOT="$(realpath -e "$TEMP_ROOT")"
FSTYPES="$(findmnt -rn -o FSTYPE -T "$TEMP_ROOT")"
test -n "$FSTYPES"
while IFS= read -r fs; do
    case "$fs" in xfs|ext4|ext3|btrfs|zfs) ;; *) echo "Not a recognized local filesystem: $fs" >&2; exit 1;; esac
done <<< "$FSTYPES"
"$PYTHON" -c 'import shutil,sys; assert shutil.disk_usage(sys.argv[1]).free >= 15*1024**3, "need 15 GiB node disk"' "$TEMP_ROOT"
STAGE="$(mktemp -d "$TEMP_ROOT/cleanann-${SLURM_JOB_ID}.XXXXXX")"
export TMPDIR="$STAGE/tmp" CARGO_HOME="$STAGE/cargo" RUSTUP_HOME="$STAGE/rustup"
export CARGO_TARGET_DIR="$STAGE/target" PIP_CACHE_DIR="$STAGE/pip-cache"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
mkdir "$TMPDIR"
cp -a "$PACKAGE/upstream" "$STAGE/source"

PHASE=environment
module purge
module load gcc/13.3.0
"$PYTHON" -m venv "$STAGE/venv"
PYTHON="$STAGE/venv/bin/python"
"$PYTHON" -m pip install --only-binary=:all: numpy==2.4.6 pytest==9.2.0
"$PYTHON" -m pip freeze > "$STAGE/packages.txt"
cd "$STAGE"
curl --fail --location --silent --show-error https://static.rust-lang.org/rustup/dist/x86_64-unknown-linux-gnu/rustup-init -o rustup-init
curl --fail --location --silent --show-error https://static.rust-lang.org/rustup/dist/x86_64-unknown-linux-gnu/rustup-init.sha256 -o rustup-init.sha256
sha256sum --check rustup-init.sha256
chmod u+x rustup-init
./rustup-init -y --no-modify-path --profile minimal --default-toolchain 1.92.0
export PATH="$CARGO_HOME/bin:$PATH"
rustc +1.92.0 --version > "$OUTPUT/rust-version.txt"

PHASE=python-tests
"$PYTHON" -m pytest -q -p no:cacheprovider "$PACKAGE/test_cleanann_reproduction.py" \
    --basetemp="$STAGE/pytest" --junitxml="$OUTPUT/python-tests.xml" > "$STAGE/python-tests.log" 2>&1
PHASE=build
cd "$STAGE/source"
# Debug build deliberately: this job tests execution, not performance.
cargo +1.92.0 build --locked -p diskann-benchmark --jobs "${SLURM_CPUS_PER_TASK:-8}" > "$STAGE/build.log" 2>&1
# Preserve the unmodified-source executable before compiling a separate test source tree.
cp "$CARGO_TARGET_DIR/debug/diskann-benchmark" "$STAGE/benchmark-unmodified"
sha256sum "$STAGE/benchmark-unmodified" > "$OUTPUT/benchmark.sha256"
PHASE=native-tests
cp -a "$STAGE/source" "$STAGE/test-source"
cd "$STAGE/test-source"
patch --batch --forward -p1 < "$PACKAGE/cleanann-test-provider.patch" > "$OUTPUT/test-patch.log"
cargo +1.92.0 test --locked -p diskann-benchmark-core --features bigann \
    streaming::executors::bigann:: --jobs "${SLURM_CPUS_PER_TASK:-8}" \
    -- --skip file_based_error_tests > "$STAGE/native-tests.log" 2>&1
grep -q 'test result: ok. 22 passed; 0 failed' "$STAGE/native-tests.log"
PHASE=prepare
"$PYTHON" "$PACKAGE/cleanann_reproduction.py" prepare "$STAGE/inputs" > "$STAGE/readiness.json"
mkdir "$STAGE/results"
PHASE=smoke
cd "$STAGE/inputs"
for arm in bridges-off insert-bridges service-bridges wide-window-control; do
    "$STAGE/benchmark-unmodified" run --input-file "$STAGE/inputs/$arm.json" \
        --output-file "$STAGE/results/$arm.json" > "$STAGE/results/$arm.log" 2>&1
done
PHASE=validate-results
"$PYTHON" "$PACKAGE/cleanann_reproduction.py" summarize "$STAGE/inputs" "$STAGE/results" > "$STAGE/results/summary.json"
PHASE=done
printf 'PASS: native readiness only; full CleanANN reproduction remains pending\n'
