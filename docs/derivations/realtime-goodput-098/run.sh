#!/bin/sh
# run inside /src: build sim_rt098, then cells in parallel (PAR at a time), dumps in /out/dump
export CARGO_INCREMENTAL=0
cargo test --release -p raptorpath --features sim,test-seams --test sim_rt098 --no-run > /out/build.txt 2>&1
BIN=$(grep -o '/target/[^ )]*sim_rt098-[0-9a-f]*' /out/build.txt | head -1)
echo "bin=$BIN"
[ -x "$BIN" ] || { tail -40 /out/build.txt; exit 1; }
[ -n "${BUILDONLY:-}" ] && exit 0
mkdir -p /out/dump
export BIN
echo $CELLS | tr ' ' '\n' | xargs -P ${PAR:-6} -I{} sh -c 'RT098_SIM=1 RT098_ONLY={} RT098_SEEDS=${SEEDS:-42} RT098_DUMP=/out/dump $BIN rt098_screen --exact --nocapture --test-threads=1 > /out/r-{}.log 2>&1; grep -E "^RT098|panicked" /out/r-{}.log > /out/r-{}.txt'
cat /out/r-*.txt
