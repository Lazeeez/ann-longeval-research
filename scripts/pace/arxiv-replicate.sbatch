#!/usr/bin/env bash
# Screen A1 replication (docs/screen-a1-replication.md): the same encoding, sample, 21 builds and analysis as
# arxiv-all.sbatch (job 7458177) on one GPU node's temporary disk, plus what that job discarded: every build's per-query
# tables, the primary-width labels and the sample's targets, cohorts and months (research.arxiv_stream.retain, a few
# hundred MB), and measure 3 as specified (research.arxiv_stream.age_curve). Document vectors never touch scratch. The
# evidence checksums are written last, after every copy, and the compute node's name is kept out of the evidence.
#   sbatch arxiv-replicate-01/scripts/pace/arxiv-replicate.sbatch       (from the PACE LongEval checkout)
#SBATCH --job-name=arxiv-replicate
#SBATCH --account=coc
#SBATCH --qos=coc-ice
#SBATCH --partition=coc-gpu,ice-gpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=16
#SBATCH --gres=gpu:h200:1
#SBATCH --mem=200G
#SBATCH --tmp=80G
#SBATCH --time=15:50:00
#SBATCH --output=arxiv-replicate-%j.log
set -euo pipefail
cd "${SLURM_SUBMIT_DIR:?submit from the isolated research checkout}"
ROOT="$PWD"
PACKAGE="$ROOT/arxiv-replicate-01"
CPU_PYTHON="$ROOT/build/pace-longeval/venv/bin/python"
UV="$ROOT/build/pace-longeval/tools/bin/uv"
OUTPUT="$ROOT/build/pace-arxiv-replicate/jobs/${SLURM_JOB_ID:?requires a Slurm job}"
PARALLEL_BUILDS=8
MIN_GPU_MIB=15000
PHASE=initialization
mkdir -p "$(dirname "$OUTPUT")"
mkdir "$OUTPUT"
finish() {
    code=$?
    if [ -n "${STAGE:-}" ]; then
        [ -f "$STAGE/vectors/report.json" ] && cp "$STAGE/vectors/report.json" "$OUTPUT/encoding-report.json" || true
        [ -f "$STAGE/sample/sample.json" ] && cp "$STAGE/sample/sample.json" "$OUTPUT/" || true
        [ -f "$STAGE/build-status.txt" ] && cp "$STAGE/build-status.txt" "$OUTPUT/" || true
    fi
    printf '%s\n' "$code" > "$OUTPUT/exit-code.txt" || true
    # The node's name, wherever it was written (pytest's junit XML records it), becomes pace-compute-node.
    "$CPU_PYTHON" - "$OUTPUT" "$(hostname)" <<'PY' || true
import pathlib, sys
root, node = pathlib.Path(sys.argv[1]), sys.argv[2]
for p in root.rglob('*'):
    if p.is_file() and p.suffix in ('.xml', '.txt', '.json', '.log', '.csv'):
        text = p.read_text(errors='surrogateescape')
        if node in text:
            p.write_text(text.replace(node, 'pace-compute-node'), errors='surrogateescape')
PY
    # Checksums last, so they cover every file the job wrote, including the ones copied above.
    (cd "$OUTPUT" && find . -type f ! -name EVIDENCE-SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > EVIDENCE-SHA256SUMS) || true
    printf 'exit_code=%s phase=%s\n' "$code" "$PHASE"
    exit "$code"
}
trap finish EXIT

PHASE=package
echo "phase=$PHASE"
(cd "$PACKAGE" && sha256sum --check --quiet --strict SHA256SUMS)
cp "$PACKAGE/manifest.json" "$OUTPUT/"

PHASE=gpu
echo "phase=$PHASE"
command -v nvidia-smi > /dev/null || { echo "nvidia-smi not found" >&2; exit 1; }
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader | tee "$OUTPUT/gpu.txt"
MIB="$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | head -n 1 | tr -d ' ')"
[ "$MIB" -ge "$MIN_GPU_MIB" ] || { echo "GPU has ${MIB} MiB" >&2; exit 1; }

PHASE=environment
echo "phase=$PHASE"
source "$PACKAGE/scripts/pace/longeval-node-env.sh"
STAGE="$LONGEVAL_NODE_STAGE"
/usr/bin/python3 - "$STAGE" <<'PY'
import shutil, sys
free = shutil.disk_usage(sys.argv[1]).free
if free < 40 * 1024**3:
    raise SystemExit(f'need at least 40 GiB free on the node disk; found {free / 1024**3:.0f} GiB')
PY
cp -a "$PACKAGE" "$STAGE/package"
PACKAGE="$STAGE/package"
export PYTHONPATH="$PACKAGE" PIP_DISABLE_PIP_VERSION_CHECK=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false
{ date -u; echo "node=pace-compute-node"; lscpu; free -g; df -h "$STAGE"; } > "$OUTPUT/hardware.txt"
# The encoder's environment (as the LongEval BGE arm) and the builds' (Epzero 0.6.0 and FAISS 1.16.0, as the builds of
# arxiv-stream.sbatch), both on node disk.
"$UV" venv --python "$CPU_PYTHON" --seed "$STAGE/gpu-venv"
GPU_PYTHON="$STAGE/gpu-venv/bin/python"
"$GPU_PYTHON" -m pip install --only-binary=:all: torch==2.9.0 --index-url https://download.pytorch.org/whl/cu128
"$GPU_PYTHON" -m pip install --only-binary=:all: -r "$PACKAGE/research/longeval/encoder-requirements.txt"
"$GPU_PYTHON" -c 'import torch; assert torch.cuda.is_available(), "CUDA is not available"'
"$UV" venv --python "$CPU_PYTHON" --seed "$STAGE/build-venv"
BUILD_PYTHON="$STAGE/build-venv/bin/python"
"$BUILD_PYTHON" -m pip install --only-binary=:all: epzero==0.6.0 faiss-cpu==1.16.0 numpy==2.4.6 pytest==8.3.5
# The current-release arm (docs/screen-a1-replication.md, "Current release"): Epzero 1.0.1, everything else identical.
"$UV" venv --python "$CPU_PYTHON" --seed "$STAGE/build-v1-venv"
BUILD_V1_PYTHON="$STAGE/build-v1-venv/bin/python"
"$BUILD_V1_PYTHON" -m pip install --only-binary=:all: epzero==1.0.1 faiss-cpu==1.16.0 numpy==2.4.6 pytest==8.3.5
{ "$GPU_PYTHON" -m pip freeze; echo ---; "$BUILD_PYTHON" -m pip freeze; echo ---; "$BUILD_V1_PYTHON" -m pip freeze; } \
    > "$OUTPUT/packages.txt"

PHASE=tests
echo "phase=$PHASE"
(cd /tmp && "$CPU_PYTHON" -P -m pytest -q -p no:cacheprovider "$PACKAGE/research/longeval/tests/test_bge_encoder.py" \
    "$PACKAGE/research/arxiv_stream/tests/test_prepare.py" --junitxml="$OUTPUT/tests-encoder.xml")
(cd /tmp && OMP_NUM_THREADS=1 "$BUILD_PYTHON" -P -m pytest -q -p no:cacheprovider "$PACKAGE/research/arxiv_stream/tests" \
    --junitxml="$OUTPUT/tests-stream.xml")
(cd /tmp && OMP_NUM_THREADS=1 "$BUILD_V1_PYTHON" -P -m pytest -q -p no:cacheprovider "$PACKAGE/research/arxiv_stream/tests" \
    --junitxml="$OUTPUT/tests-stream-epzero-1.0.1.xml")

PHASE=model
echo "phase=$PHASE"
(cd /tmp && HF_HUB_OFFLINE=0 "$GPU_PYTHON" -P -m research.longeval.bge_encoder fetch "$STAGE/model") > "$OUTPUT/model-identity.json"

PHASE=encode
echo "phase=$PHASE"
nvidia-smi --query-gpu=timestamp,utilization.gpu,memory.used --format=csv -l 60 > "$OUTPUT/gpu-usage.csv" &
SMI_PID=$!
(cd /tmp && OMP_NUM_THREADS=16 /usr/bin/time -v -o "$OUTPUT/encode-resources.txt" "$GPU_PYTHON" -P -m research.arxiv_stream.encode \
    "$STAGE/model" "$PACKAGE/inputs" "$STAGE/vectors" --device cuda --batch-size 256)
kill "$SMI_PID" 2>/dev/null || true
rm -rf "$STAGE/model" "$STAGE/gpu-venv"

PHASE=sample
echo "phase=$PHASE"
(cd /tmp && OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 /usr/bin/time -v -o "$OUTPUT/sample-resources.txt" "$BUILD_PYTHON" -P \
    -m research.arxiv_stream.stream sample "$STAGE/vectors" "$PACKAGE/inputs" "$STAGE/sample")

PHASE=builds
echo "phase=$PHASE"
export STAGE BUILD_PYTHON BUILD_V1_PYTHON OUTPUT
run_arm() {
    # `v1:ARM` builds ARM with Epzero 1.0.1 into jobs-v1/ (the current-release arm); plain ARM is the replication.
    local spec=$1 arm=$1 jobs=jobs python=$BUILD_PYTHON
    if [ "${spec#v1:}" != "$spec" ]; then arm=${spec#v1:}; jobs=jobs-v1; python=$BUILD_V1_PYTHON; fi
    local dir="$STAGE/$jobs/$arm"
    mkdir -p "$dir"
    printf 'arm=%s\n' "$arm" > "$dir/arm.txt"
    local order backend seed
    IFS=- read -r order backend seed <<< "$arm"           # e.g. appended-faiss_hnsw-11, repaired-epzero-29
    local status=0
    if [ "$order" = repaired ]; then
        (cd /tmp && OMP_NUM_THREADS=1 /usr/bin/time -v -o "$dir/resources.txt" "$python" -P -m research.arxiv_stream.stream \
            repaired "$STAGE/sample" "$dir/build" --seed "$seed" --threads 2 > "$dir/build.log" 2>&1) || status=$?
    else
        (cd /tmp && OMP_NUM_THREADS=1 /usr/bin/time -v -o "$dir/resources.txt" "$python" -P -m research.longeval.insertion_pilot \
            run "$STAGE/sample" "$dir/build" --order "$order" --backend "$backend" --seed "$seed" --efs 100 200 400 800 \
            > "$dir/build.log" 2>&1) || status=$?
    fi
    echo "$spec $status" >> "$STAGE/build-status.txt"
    local out="$OUTPUT/builds/$arm"
    [ "$jobs" = jobs-v1 ] && out="$OUTPUT/builds-epzero-1.0.1/$arm"
    mkdir -p "$out"
    cp "$dir/arm.txt" "$dir/resources.txt" "$dir/build.log" "$out/" 2>/dev/null || true
    [ -f "$dir/build/report.json" ] && cp "$dir/build/report.json" "$out/" || true
    return "$status"
}
export -f run_arm
ARMS=()
# The slowest (a refine after every month) first, both releases; then the replication's order builds; then 1.0.1's.
for seed in 11 29 47; do ARMS+=("repaired-epzero-$seed" "v1:repaired-epzero-$seed"); done
for order in appended reversed shuffled; do for backend in epzero faiss_hnsw; do for seed in 11 29 47; do
    ARMS+=("$order-$backend-$seed"); done; done; done
for order in appended reversed shuffled; do for seed in 11 29 47; do ARMS+=("v1:$order-epzero-$seed"); done; done
printf '%s\n' "${ARMS[@]}" | xargs -P "$PARALLEL_BUILDS" -I{} bash -c 'run_arm "$@"' _ {}
[ "$(awk '$2 == 0' "$STAGE/build-status.txt" | wc -l)" -eq "${#ARMS[@]}" ] || { echo "not every build passed" >&2; exit 1; }

PHASE=retain
echo "phase=$PHASE"
(cd /tmp && "$BUILD_PYTHON" -P -m research.arxiv_stream.retain "$STAGE/sample" "$STAGE/jobs" "$STAGE/retained")
cp -a "$STAGE/retained" "$OUTPUT/retained"
(cd /tmp && "$BUILD_PYTHON" -P -m research.arxiv_stream.retain "$STAGE/sample" "$STAGE/jobs-v1" "$STAGE/retained-v1")
cp -a "$STAGE/retained-v1" "$OUTPUT/retained-epzero-1.0.1"

PHASE=analysis
echo "phase=$PHASE"
# One analysis per release, by the same unchanged code; each retained copy must reproduce its analysis byte for byte
# (it is what anyone can audit later).
analyse() {  # jobs-folder output-stem retained-folder
    (cd /tmp && "$BUILD_PYTHON" -P -m research.arxiv_stream.analyze "$STAGE/sample" "$STAGE/$1" "$OUTPUT/$2.json")
    (cd /tmp && "$BUILD_PYTHON" -P -m research.arxiv_stream.age_curve "$STAGE/sample" "$STAGE/$1" "$OUTPUT/$2-age-curve.json")
    (cd /tmp && "$BUILD_PYTHON" -P -m research.arxiv_stream.analyze "$OUTPUT/$3/sample" "$OUTPUT/$3/jobs" "$STAGE/$2-from-retained.json")
    cmp "$OUTPUT/$2.json" "$STAGE/$2-from-retained.json" || { echo "$3 does not reproduce $2" >&2; exit 1; }
}
analyse jobs a1-analysis retained
analyse jobs-v1 a1-analysis-epzero-1.0.1 retained-epzero-1.0.1
PHASE=done
printf 'PASS: arXiv replication: encoded, sampled, %s builds (21 on Epzero 0.6.0 and FAISS, 12 on Epzero 1.0.1), retained and analysed on one node: %s\n' \
    "${#ARMS[@]}" "$OUTPUT"
