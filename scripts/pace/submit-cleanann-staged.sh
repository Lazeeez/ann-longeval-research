#!/usr/bin/env bash
set -euo pipefail
ROOT=$(pwd -P)
ADDON="$ROOT/cleanann-staged-20261203"
PACKAGE="$ROOT/cleanann-execution-20261202"
(cd "$ADDON" && sha256sum --check --quiet --strict SHA256SUMS)
(cd "$PACKAGE" && sha256sum --check --quiet --strict SHA256SUMS)
mkdir -p "$ROOT/build/pace-cleanann-staged"
RUN=$(mktemp -d "$ROOT/build/pace-cleanann-staged/run-20261203.XXXXXX")
SBATCH="$ADDON/cleanann-staged.sbatch"
# Enforce the observed coc-ice per-job CPU-minute cap before asking Slurm.
for pair in '8 120' '16 950' '8 470' '64 470' '2 60'; do
  read -r cpus minutes <<< "$pair"
  test "$((cpus * minutes))" -le 30720
  memory=64G
  if [ "$cpus" -eq 64 ]; then memory=200G; fi
  sbatch --test-only --cpus-per-task="$cpus" --mem="$memory" --time="$minutes" "$SBATCH" prepare "$RUN" > "$RUN/preflight-${cpus}-${minutes}.txt" 2>&1
done
submit() {
  local phase=$1; shift
  local answer id
  answer=$(sbatch --parsable --job-name="cln3-$phase" "$@" "$SBATCH" "$phase" "$RUN")
  id=${answer%%;*}
  case "$id" in ''|*[!0-9]*) echo 'Unexpected job ID' >&2; return 1;; esac
  printf '%s\n' "$id" > "$RUN/$phase-job.txt"
  printf '%s\n' "$id"
}
prepare=$(submit prepare --cpus-per-task=8 --time=02:00:00)
truth=$(submit truth --cpus-per-task=16 --time=15:50:00 --array=0-9%1 --dependency="afterok:$prepare" --kill-on-invalid-dep=yes)
merge=$(submit merge --cpus-per-task=8 --time=07:50:00 --dependency="afterok:$truth" --kill-on-invalid-dep=yes)
arm=$(submit arm --cpus-per-task=64 --mem=200G --time=07:50:00 --array=0-2%1 --dependency="afterok:$merge" --kill-on-invalid-dep=yes)
collect=$(submit collect --cpus-per-task=2 --time=01:00:00 --dependency="afterok:$arm" --kill-on-invalid-dep=yes)
printf 'Run directory: %s\nprepare=%s truth=%s merge=%s arm=%s collect=%s\n' "$RUN" "$prepare" "$truth" "$merge" "$arm" "$collect"
printf 'All replacement jobs accepted. Old blocked job 7478691 was NOT cancelled.\n'
squeue -j "$prepare,$truth,$merge,$arm,$collect" -o '%.18i %.20j %.12T %R'
