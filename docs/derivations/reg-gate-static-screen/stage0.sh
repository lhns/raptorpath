#!/bin/bash
# Stage 0 (fidelity, reported, not scored): the three arms at the default store (no store knob), seeds 42 7 11 501 502 503,
# plus the identity row M W 320 s42 against sim-c8-honest-inputs' fidelity row. Run in /src by dcargo.sh.
set -u
cp /src/docs/derivations/reg-gate-static-screen/rows.sh /out/rows.sh
S="42 7 11 501 502 503"
echo "start=$(date -u +%FT%TZ)"
bash /out/rows.sh M dyn "$S" "" 6 20000 > /out/log-M 2>&1 &
bash /out/rows.sh R dyn "$S" "RWM_QUIC_CC=bbr_rs" 6 22000 > /out/log-R 2>&1 &
bash /out/rows.sh G dyn "$S" "RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1" 6 24000 > /out/log-G 2>&1 &
bash /out/rows.sh idM 320 42 "" 1 26000 > /out/log-idM 2>&1 &
wait
echo "all_done=$(date -u +%FT%TZ)"
