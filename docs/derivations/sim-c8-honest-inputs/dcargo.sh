#!/bin/sh
# Recovered copy of scratchpad/dk/dcargo.sh (dk is wiped by another session's dock.sh); base dir moved to dk5.
# usage: dcargo.sh <label> <git-ref> <shell command run in /src>
set -u
L=$1; REF=$2; shift 2
S=${HI_DIR:?set HI_DIR to a scratch folder}
R=${HI_REPO:?set HI_REPO to the repository checkout}
SRC=$S/src-$L; OUT=$S/out-$L
rm -rf "$SRC" "$OUT" && mkdir -p "$SRC" "$OUT"
git -C "$R" -c core.autocrlf=false -c core.eol=lf archive "$REF" | tar -x -C "$SRC"
[ -n "${DSCRIPT:-}" ] && cp "$DSCRIPT" "$OUT/"
echo "ref=$REF sha=$(git -C "$R" rev-parse "$REF")" > "$OUT/log"
docker rm -f "dc-$L" >/dev/null 2>&1
MSYS_NO_PATHCONV=1 docker run -d --name "dc-$L" \
  -v "$(cygpath -w "$SRC"):/src" -v "$(cygpath -w "$OUT"):/out" \
  -v "${DVOL:-dctarget-$L}:/target" -v dccargo:/usr/local/cargo/registry \
  -e CARGO_TARGET_DIR=/target -e RUSTFLAGS="${DRUSTFLAGS:-}" -w /src rust:1-slim-bookworm \
  sh -c "( $* ) >> /out/log 2>&1; echo \"exit \$?\" >> /out/log"
echo "started dc-$L; log: $OUT/log"
