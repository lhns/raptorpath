#!/bin/bash
# Stage 0b and G7's stage 0 (fidelity, reported, not scored), one container, one binary (with the L seam):
#  - R and G at static W 320 and 512 (pool W/2), seeds 42 7 11 501 502 503: does leg 1 leave bbr_rs's start-up window?
#  - G7 (the gate with RWM_TEST_HOFF_L_MS=7.2) at the default store and at W 320 / 512, same seeds.
#  - arm-off identity: M, R, G at the default store s42 (to be byte-equal to stage 0's rows, built without the seam),
#    and M W 320 s42 (witness I). Run in /src by dcargo.sh.
set -u
cp /src/docs/derivations/reg-gate-static-screen/rows.sh /out/rows.sh
S="42 7 11 501 502 503"
G="RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1"
echo "start=$(date -u +%FT%TZ)"
bash /out/rows.sh R "320 512" "$S" "RWM_QUIC_CC=bbr_rs" 4 20000 > /out/log-R 2>&1 &
bash /out/rows.sh G "320 512" "$S" "$G" 4 22000 > /out/log-G 2>&1 &
bash /out/rows.sh G7 "dyn 320 512" "$S" "$G RWM_TEST_HOFF_L_MS=7.2" 6 24000 > /out/log-G7 2>&1 &
bash /out/rows.sh idM "dyn 320" 42 "" 2 26000 > /out/log-idM 2>&1 &
bash /out/rows.sh idR dyn 42 "RWM_QUIC_CC=bbr_rs" 1 27000 > /out/log-idR 2>&1 &
bash /out/rows.sh idG dyn 42 "$G" 1 28000 > /out/log-idG 2>&1 &
wait
echo "all_done=$(date -u +%FT%TZ)"
