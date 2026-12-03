#!/bin/bash
# Scored stage (reg-gate-static-screen.md §9): one container, one build, the four arms concurrently (P = 5 each,
# their own port bases), static cells at seeds 401-412, the W 2048 control at seeds 401-420, the identity row
# M W 320 s42 on the same binary, then the top-up round on the same binary. Run in /src by dcargo.sh (DRUSTFLAGS="--cfg tokio_unstable").
set -u
cp /src/docs/derivations/reg-gate-static-screen/rows.sh /out/rows.sh
WS="192 224 256 288 304 320 336 352 384 448 512 640 768"
S12="401 402 403 404 405 406 407 408 409 410 411 412"
S20="$S12 413 414 415 416 417 418 419 420"
echo "start=$(date -u +%FT%TZ)"
# Smoke (not data): one W 512 row per arm at seed 999 on this binary; only the echoes and the cap are read, then the
# rows are moved out of the scored tree. A failing echo stops the run before any scored row.
smoke() {  # arm env portbase gate cc qcc(0|1) [L ms on gate=on lines]
  bash /out/rows.sh "$1" 512 999 "$2" 1 "$3" "s$1" > "/out/log-s$1" 2>&1
  f="/out/rows/c8-100@def-$1W512-s999-r1-a1-all.log"
  q=$(grep -c '^\[QCC\]' "$f" 2>/dev/null); q=${q:-0}
  ok=1
  grep -q "^\[GATES\] .*RWM_HOFF_GATE=$4 " "$f" || ok=0
  grep -q "^\[GATES\] .*RWM_STORE_PATH_POOL=256 " "$f" || ok=0
  grep -q "^\[FSCC\] quic_cc=$5\$" "$f" || ok=0
  grep -q "win=[0-9]*/512 " "$f" || ok=0
  if [ "$6" = 1 ]; then [ "$q" -gt 0 ] || ok=0; else [ "$q" -eq 0 ] || ok=0; fi
  if [ -n "${7:-}" ]; then grep -q "^\[HOFF\] .*gate=on.* L=$7ms" "$f" || ok=0; fi
  [ "$ok" = 1 ] || echo "SMOKE FAIL $1" >> /out/SMOKE
}
GE="RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1"
smoke M "" 30000 0 - 0 & smoke R "RWM_QUIC_CC=bbr_rs" 31000 0 bbr_rs 1 & smoke G "$GE" 32000 1 bbr_rs 1 &
smoke G7 "$GE RWM_TEST_HOFF_L_MS=7.2" 33000 1 bbr_rs 1 7.20 & wait
mkdir -p /out/smoke && mv /out/rows/*s999* /out/smoke/
if [ -f /out/SMOKE ]; then cat /out/SMOKE; echo "stopped: smoke failed"; exit 5; fi
echo "smoke ok $(date -u +%FT%TZ)"
run_arm() {  # arm env portbase
  bash /out/rows.sh "$1" "$WS" "$S12" "$2" 5 "$3" "$1" > "/out/log-$1" 2>&1
  bash /out/rows.sh "$1" 2048 "$S20" "$2" 5 "$(( $3 + 1000 ))" "$1c" > "/out/log-$1c" 2>&1
}
run_arm M "" 20000 &
run_arm R "RWM_QUIC_CC=bbr_rs" 22000 &
run_arm G "$GE" 24000 &
run_arm G7 "$GE RWM_TEST_HOFF_L_MS=7.2" 34000 &
bash /out/rows.sh idM 320 42 "" 1 26000 > /out/log-idM 2>&1 &
wait
echo "all_done=$(date -u +%FT%TZ)"
# The one top-up round runs here, in this container on this binary (§5, §9): the host scores the void fields
# (`sgs.py topup`) and writes /out/TOPUP holding the cell list or "none". No sentinel within 1 h: no top-up.
: > /out/GRID_DONE
for i in $(seq 1 360); do [ -f /out/TOPUP ] && break; sleep 10; done
if [ -f /out/TOPUP ] && [ "$(cat /out/TOPUP)" != none ]; then bash /src/docs/derivations/reg-gate-static-screen/topup.sh "$(cat /out/TOPUP)"; fi
echo "end=$(date -u +%FT%TZ)"
