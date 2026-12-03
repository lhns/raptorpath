set -u
# §7 top-up (only if `score3.py topup` lists FW at 256 after the replacement): seeds 241-244, one round.
echo "start=$(date -u +%FT%TZ)"
bash /out/rows.sh FW "256" "241 242 243 244" "RWM_TEST_PLACE_WIN=152.6,95.4" 2 21000 > /out/log-FW 2>&1
echo "all_done=$(date -u +%FT%TZ)"
