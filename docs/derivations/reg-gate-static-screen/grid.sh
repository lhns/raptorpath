#!/bin/bash
# Scored stage (reg-gate-static-screen.md §9): one container, one build, the three arms concurrently (P = 6 each,
# their own port bases), static cells at seeds 401-412, the W 2048 control at seeds 401-420, and the identity row
# M W 320 s42 on the same binary. Run in /src by dcargo.sh (DRUSTFLAGS="--cfg tokio_unstable").
set -u
cp /src/docs/derivations/reg-gate-static-screen/rows.sh /out/rows.sh
WS="192 224 256 288 304 320 336 352 384 448 512 640 768"
S12="401 402 403 404 405 406 407 408 409 410 411 412"
S20="$S12 413 414 415 416 417 418 419 420"
echo "start=$(date -u +%FT%TZ)"
run_arm() {  # arm env portbase
  bash /out/rows.sh "$1" "$WS" "$S12" "$2" 6 "$3" "$1" > "/out/log-$1" 2>&1
  bash /out/rows.sh "$1" 2048 "$S20" "$2" 6 "$(( $3 + 1000 ))" "$1c" > "/out/log-$1c" 2>&1
}
run_arm M "" 20000 &
run_arm R "RWM_QUIC_CC=bbr_rs" 22000 &
run_arm G "RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1" 24000 &
bash /out/rows.sh idM 320 42 "" 1 26000 > /out/log-idM 2>&1 &
wait
echo "all_done=$(date -u +%FT%TZ)"
