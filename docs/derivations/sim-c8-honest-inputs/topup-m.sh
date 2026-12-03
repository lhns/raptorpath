set -u
echo "start=$(date -u +%FT%TZ)"
bash /out/rows.sh M "256 2048" "221 222 223 224" "" 2 20000 > /out/log-M 2>&1 &
bash /out/rows.sh MW "256 2048" "221 222 223 224" "RWM_TEST_PLACE_WIN=152.6,95.4" 2 22000 > /out/log-MW 2>&1 &
bash /out/rows.sh MWT30 "256 2048" "221 222 223 224" "RWM_TEST_PLACE_WIN=152.6,95.4 RWM_PLACE_T=0.30" 2 24000 > /out/log-MWT30 2>&1 &
bash /out/rows.sh MWT60 "256 2048" "221 222 223 224" "RWM_TEST_PLACE_WIN=152.6,95.4 RWM_PLACE_T=0.60" 2 26000 > /out/log-MWT60 2>&1 &
wait
echo "all_done=$(date -u +%FT%TZ)"
