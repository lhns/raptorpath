set -u
BIN=/out/bin-FW
sha256sum $BIN
FS_OUT=/out/idrows FS_ARM=idFWW320 FS_SEED=101 FS_PORT=31008 FS_ENV="RWM_STORE_PATH_POOL=160 RWM_TEST_PLACE_WIN=152.6,95.4" "$BIN" --ignored --nocapture --exact row > /out/id7.stdout 2>&1; echo "id rc=$?"
