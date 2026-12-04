#!/bin/bash
# usage: rows.sh <arm> "<W list: numbers or dyn>" "<seed list>" "<extra env K=V ...>" [parallel] [port base] [tag]
# tag (default: the arm) names the build log, binary copy and job list, so one arm can run two invocations at once.
# Arms that run at the same time in one container need different port bases (the sim binds a real socket per row).
# Builds sim_full_store (release, sim+test-seams) in /src, then runs one row per (W, seed), P at a time.
set -u
cp_bin() { cp "$1" "/out/bin-$2"; echo "/out/bin-$2"; }
ARM=$1; WS=$2; SEEDS=$3; XENV=$4; P=${5:-8}; PB=${6:-30000}; TAG=${7:-$1}
cargo test --release -p raptorpath --features sim,test-seams --test sim_full_store --no-run > /out/build-$TAG.txt 2>&1 || { tail -20 /out/build-$TAG.txt; exit 3; }
tail -3 /out/build-$TAG.txt
BIN0=$(grep -o '(/target/[^)]*sim_full_store-[0-9a-f]*)' /out/build-$TAG.txt | tr -d '()' | tail -1)
[ -x "$BIN0" ] || { echo "no binary"; exit 4; }
BIN=$(cp_bin "$BIN0" "$TAG")
BINSHA=$(sha256sum $BIN | cut -d' ' -f1); echo "bin=$BIN0 copy=$BIN sha256=$BINSHA"
echo "arm=$ARM ws=$WS seeds=$SEEDS xenv=$XENV"
mkdir -p /out/rows; : > /out/jobs-$TAG
i=0; for W in $WS; do for s in $SEEDS; do i=$((i+1)); echo "$i $W $s" >> /out/jobs-$TAG; done; done
run1() {
  local i=$1 W=$2 s=$3 e
  if [ "$W" = dyn ]; then e="$XENV"; else e="RWM_STORE_PATH_POOL=$((W / 2)) $XENV"; fi
  FS_OUT=/out/rows FS_ARM=${ARM}W$W FS_SEED=$s FS_PORT=$((PB + i * 8)) FS_ENV="$e" \
    "$BIN" --ignored --nocapture --exact row > /out/rows/$ARM-W$W-s$s.stdout 2>&1
  echo "$ARM W$W s$s rc=$? $(date -u +%FT%TZ) bin_sha=$BINSHA" >> /out/done
}
export -f run1; export BIN ARM XENV BINSHA PB
echo "first_row_start=$(date -u +%FT%TZ)"
xargs -P "$P" -L 1 bash -c 'run1 "$@"' _ < /out/jobs-$TAG
echo "all_done=$(date -u +%FT%TZ)"
