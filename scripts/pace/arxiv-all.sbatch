#!/usr/bin/env bash
# Screen A1, whole: encoding, sample, 21 builds and analysis on one GPU node's temporary disk (docs/screen-a1-arxiv-stream.md,
# amendment of 1 December 2026; ARXIV_STREAM.md). Big files never touch scratch: only the analysis and each build's report do.
#   sbatch arxiv-stream-03/scripts/pace/arxiv-all.sbatch       (from the PACE LongEval checkout)
#SBATCH --job-name=arxiv-all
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
#SBATCH --output=arxiv-all-%j.log
set -euo pipefail
cd "${SLURM_SUBMIT_DIR:?submit from the isolated research checkout}"
ROOT="$PWD"
PACKAGE="$ROOT/arxiv-stream-03"
CPU_PYTHON="$ROOT/build/pace-longeval/venv/bin/python"
UV="$ROOT/build/pace-longeval/tools/bin/uv"
OUTPUT="$ROOT/build/pace-arxiv-all/jobs/${SLURM_JOB_ID:?requires a Slurm job}"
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
{ date -u; hostname; lscpu; free -g; df -h "$STAGE"; } > "$OUTPUT/hardware.txt"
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
{ "$GPU_PYTHON" -m pip freeze; echo ---; "$BUILD_PYTHON" -m pip freeze; } > "$OUTPUT/packages.txt"

PHASE=tests
echo "phase=$PHASE"
(cd /tmp && "$CPU_PYTHON" -P -m pytest -q -p no:cacheprovider "$PACKAGE/research/longeval/tests/test_bge_encoder.py" \
    "$PACKAGE/research/arxiv_stream/tests/test_prepare.py" --junitxml="$OUTPUT/tests-encoder.xml")
(cd /tmp && OMP_NUM_THREADS=1 "$BUILD_PYTHON" -P -m pytest -q -p no:cacheprovider "$PACKAGE/research/arxiv_stream/tests" \
    --junitxml="$OUTPUT/tests-stream.xml")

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
export STAGE BUILD_PYTHON OUTPUT
run_arm() {
    local arm=$1 dir="$STAGE/jobs/$1"
    mkdir -p "$dir"
    printf 'arm=%s\n' "$arm" > "$dir/arm.txt"
    local order backend seed
    IFS=- read -r order backend seed <<< "$arm"           # e.g. appended-faiss_hnsw-11, repaired-epzero-29
    local status=0
    if [ "$order" = repaired ]; then
        (cd /tmp && OMP_NUM_THREADS=1 /usr/bin/time -v -o "$dir/resources.txt" "$BUILD_PYTHON" -P -m research.arxiv_stream.stream \
            repaired "$STAGE/sample" "$dir/build" --seed "$seed" --threads 2 > "$dir/build.log" 2>&1) || status=$?
    else
        (cd /tmp && OMP_NUM_THREADS=1 /usr/bin/time -v -o "$dir/resources.txt" "$BUILD_PYTHON" -P -m research.longeval.insertion_pilot \
            run "$STAGE/sample" "$dir/build" --order "$order" --backend "$backend" --seed "$seed" --efs 100 200 400 800 \
            > "$dir/build.log" 2>&1) || status=$?
    fi
    echo "$arm $status" >> "$STAGE/build-status.txt"
    mkdir -p "$OUTPUT/builds/$arm"
    cp "$dir/arm.txt" "$dir/resources.txt" "$dir/build.log" "$OUTPUT/builds/$arm/" 2>/dev/null || true
    [ -f "$dir/build/report.json" ] && cp "$dir/build/report.json" "$OUTPUT/builds/$arm/" || true
    return "$status"
}
export -f run_arm
ARMS=()
for seed in 11 29 47; do ARMS+=("repaired-epzero-$seed"); done      # the slowest (a refine after every month) first
for order in appended reversed shuffled; do for backend in epzero faiss_hnsw; do for seed in 11 29 47; do
    ARMS+=("$order-$backend-$seed"); done; done; done
printf '%s\n' "${ARMS[@]}" | xargs -P "$PARALLEL_BUILDS" -I{} bash -c 'run_arm "$@"' _ {}
[ "$(awk '$2 == 0' "$STAGE/build-status.txt" | wc -l)" -eq "${#ARMS[@]}" ] || { echo "not every build passed" >&2; exit 1; }

PHASE=analysis
echo "phase=$PHASE"
(cd /tmp && "$BUILD_PYTHON" -P -m research.arxiv_stream.analyze "$STAGE/sample" "$STAGE/jobs" "$OUTPUT/a1-analysis.json")
(cd "$OUTPUT" && find . -type f ! -name EVIDENCE-SHA256SUMS ! -name exit-code.txt -print0 | sort -z \
    | xargs -0 sha256sum > EVIDENCE-SHA256SUMS)
PHASE=done
printf 'PASS: arXiv stream, encoded, sampled, 21 builds and analysis on one node: %s\n' "$OUTPUT"
