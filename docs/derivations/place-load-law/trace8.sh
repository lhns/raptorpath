# Traced re-runs of six round-2 rows (place-load-law.md §8.1). Launch: HI_DIR=<scratch> HI_REPO=<repo> DSCRIPT=trace8.sh DRUSTFLAGS='--cfg tokio_unstable' sh ../sim-c8-honest-inputs/dcargo.sh pltr b2193de6 'bash /out/trace8.sh'
# Ports are round 2's (rows.sh: port base + 8 x job index); FWX W256 s201 ran at W272 s201's port and is still identical.
set -u
cargo test --release -p raptorpath --features sim,test-seams --test sim_full_store --no-run > /out/build.txt 2>&1 || { tail -20 /out/build.txt; exit 3; }
BIN=$(grep -o '(/target/[^)]*sim_full_store-[0-9a-f]*)' /out/build.txt | tr -d '()' | tail -1)
cp "$BIN" /out/bin-f; sha256sum /out/bin-f
mkdir -p /out/rows
X="RWM_TEST_PLACE_WIN=152.6,95.4 RWM_TEST_PLACE_EXCESS=1"
run1() { # arm W seed port env
  FS_TRACE=1 FS_OUT=/out/rows FS_ARM=$1W$2 FS_SEED=$3 FS_PORT=$4 FS_ENV="RWM_STORE_PATH_POOL=$(($2/2)) $5" \
    /out/bin-f --ignored --nocapture --exact row > /out/rows/$1-W$2-s$3.stdout 2>&1; echo "$1 W$2 s$3 rc=$?" >> /out/done; }
run1 FWX 304 201 24408 "$X" &
run1 FWX 304 202 24416 "$X" &
run1 FWX 304 203 24424 "$X" &
wait
run1 FWX 288 202 24336 "$X" &
run1 FW 304 201 22408 "RWM_TEST_PLACE_WIN=152.6,95.4" &
run1 FWX 256 201 24248 "$X" &
wait
echo all_done
