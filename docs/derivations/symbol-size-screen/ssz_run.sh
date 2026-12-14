#!/bin/bash
# usage: ssz_run.sh <outdir> <point> <s> <cpu> <seed> <port>
W=/c/Users/pierr/AppData/Local/Temp/claude/c92d18e023ce8566/28b06ad0-9458-4799-81e9-72731fe0b356/scratchpad/wt-ssz
out=$1; pt=$2; s=$3; cpu=$4; seed=$5; port=$6
case $pt in bulk) h=bulk; d=;; auto) h=auto; d=;; d5) h=auto; d=5;; rt) h=realtime; d=;; esac
f=$out/$pt-s$s-c$cpu-$seed.log
[ -s $f ] && exit 0
cd $W
env RUSTFLAGS="--cfg tokio_unstable" SSZ_OUT=$(cygpath -w $f) SSZ_HINT=$h SSZ_LEG=100,5,3,0.025,1265000,2 SSZ_SEED=$seed SSZ_BYTES=30000000 SSZ_PORT=$port RWM_SYMBOL_SIZE_PROTO=$s $( [ $cpu != 0 ] && echo SSZ_CPU_US=$cpu ) $( [ -n "$d" ] && echo RWM_DELTA=$d ) \
  cargo test -q -p raptorpath --features sim,test-seams --test sim_symbol_size_screen ssz_cell -- --exact --nocapture > $out/$pt-s$s-c$cpu-$seed.run 2>&1
echo "done $pt s$s c$cpu $seed rc=$? $(head -1 $f 2>/dev/null)"
