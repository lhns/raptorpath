set -u
# §7: the replacement for the void FW W 256 cell (b2193de6, arm FW, honest window), seeds 231-240, P = 2.
echo "start=$(date -u +%FT%TZ)"
bash /out/rows.sh FW "256" "231 232 233 234 235 236 237 238 239 240" "RWM_TEST_PLACE_WIN=152.6,95.4" 2 20000 > /out/log-FW 2>&1
echo "all_done=$(date -u +%FT%TZ)"
