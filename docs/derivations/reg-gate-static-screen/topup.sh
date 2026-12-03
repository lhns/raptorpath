#!/bin/bash
# The one top-up round (§5): seeds 421-424 at the cells `sgs.py topup` lists, for every arm. usage: topup.sh "<cells>"
set -u
cp /src/docs/derivations/reg-gate-static-screen/rows.sh /out/rows.sh
C="$1"; S="421 422 423 424"
bash /out/rows.sh M "$C" "$S" "" 4 20000 Mt > /out/log-Mt 2>&1 &
bash /out/rows.sh R "$C" "$S" "RWM_QUIC_CC=bbr_rs" 4 22000 Rt > /out/log-Rt 2>&1 &
bash /out/rows.sh G "$C" "$S" "RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1" 4 24000 Gt > /out/log-Gt 2>&1 &
bash /out/rows.sh G7 "$C" "$S" "RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1 RWM_TEST_HOFF_L_MS=7.2" 4 34000 G7t > /out/log-G7t 2>&1 &
wait; echo "topup_done=$(date -u +%FT%TZ)"
