#!/bin/sh
# build the screen binary into /out, then optional cells in parallel
export CARGO_INCREMENTAL=0
if [ ! -x /out/screenbin ]; then
  cargo test --release -p raptorpath --features sim,test-seams --test sim_systematic_screen --no-run > /out/build.txt 2>&1
  BIN=$(grep -o '/target/[^ )]*sim_systematic_screen-[0-9a-f]*' /out/build.txt | head -1)
  [ -x "$BIN" ] || { tail -40 /out/build.txt; exit 1; }
  cp "$BIN" /out/screenbin
fi
[ -n "${BUILDONLY:-}" ] && exit 0
mkdir -p /out/dump
echo $CELLS | tr ' ' '\n' | xargs -P ${PAR:-6} -I{} sh -c 'SYST_SIM=1 SYST_ONLY={} SYST_SEEDS=${SEEDS:-301} SYST_DUMP=/out/dump /out/screenbin systematic_screen --exact --nocapture --test-threads=1 > /out/r-{}.log 2>&1; grep -E "^SYST|panicked" /out/r-{}.log > /out/r-{}.txt'
cat /out/r-*.txt
