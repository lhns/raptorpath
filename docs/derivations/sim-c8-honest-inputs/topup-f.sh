set -u
echo "start=$(date -u +%FT%TZ)"
bash /out/rows.sh F "256 2048" "221 222 223 224" "" 2 20000 > /out/log-F 2>&1 &
bash /out/rows.sh FW "256 2048" "221 222 223 224" "RWM_TEST_PLACE_WIN=152.6,95.4" 2 22000 > /out/log-FW 2>&1 &
bash /out/rows.sh FWX "256 2048" "221 222 223 224" "RWM_TEST_PLACE_WIN=152.6,95.4 RWM_TEST_PLACE_EXCESS=1" 2 24000 > /out/log-FWX 2>&1 &
bash /out/rows.sh FWXT30 "256 2048" "221 222 223 224" "RWM_TEST_PLACE_WIN=152.6,95.4 RWM_TEST_PLACE_EXCESS=1 RWM_PLACE_T=0.30" 2 26000 > /out/log-FWXT30 2>&1 &
bash /out/rows.sh FWXT60 "256 2048" "221 222 223 224" "RWM_TEST_PLACE_WIN=152.6,95.4 RWM_TEST_PLACE_EXCESS=1 RWM_PLACE_T=0.60" 2 28000 > /out/log-FWXT60 2>&1 &
wait
echo "all_done=$(date -u +%FT%TZ)"
