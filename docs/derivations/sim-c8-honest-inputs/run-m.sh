set -u
echo "start=$(date -u +%FT%TZ)"
bash /out/rows.sh M "192 224 256 272 288 304 320 336 384 448 2048 dyn" "201 202 203 204 205 206 207 208 209 210" "" 2 20000 > /out/log-M 2>&1 &
bash /out/rows.sh MW "192 224 256 272 288 304 320 336 384 448 2048 dyn" "201 202 203 204 205 206 207 208 209 210" "RWM_TEST_PLACE_WIN=152.6,95.4" 2 22000 > /out/log-MW 2>&1 &
bash /out/rows.sh MWT30 "192 224 256 272 288 304 320 336 384 448 2048" "201 202 203 204 205 206 207 208 209 210" "RWM_TEST_PLACE_WIN=152.6,95.4 RWM_PLACE_T=0.30" 2 24000 > /out/log-MWT30 2>&1 &
bash /out/rows.sh MWT60 "192 224 256 272 288 304 320 336 384 448 2048" "201 202 203 204 205 206 207 208 209 210" "RWM_TEST_PLACE_WIN=152.6,95.4 RWM_PLACE_T=0.60" 2 26000 > /out/log-MWT60 2>&1 &
bash /out/rows.sh M "272 288 304 320 336" "211 212 213 214 215 216" "" 2 28000 Mx > /out/log-Mx 2>&1 &
bash /out/rows.sh idM "320" "42" "" 1 30000 > /out/log-idM 2>&1 &
wait
echo "all_done=$(date -u +%FT%TZ)"
