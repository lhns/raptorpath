#!/bin/sh
# Package one release binary: raptorpath-<version>-<target>.tar.gz in <outdir>.
# usage: tools/release/package.sh <version> <target> <binary> <outdir>
# Run from the repo root. The archive holds one directory with the binary, README,
# both licences, the CHANGELOG and the example config.
set -eu
VERSION=$1; TARGET=$2; BIN=$3; OUT=$4
NAME="raptorpath-$VERSION-$TARGET"
STAGE=$(mktemp -d)
trap 'rm -rf "$STAGE"' EXIT
mkdir -p "$STAGE/$NAME/examples" "$OUT"
cp "$BIN" "$STAGE/$NAME/raptorpath"
chmod 755 "$STAGE/$NAME/raptorpath"
cp README.md LICENSE-MIT LICENSE-APACHE CHANGELOG.md "$STAGE/$NAME/"
cp examples/raptorpath.toml "$STAGE/$NAME/examples/"
# Fixed owner and sorted names: the same inputs give the same archive.
tar --sort=name --owner=0 --group=0 --numeric-owner -C "$STAGE" -cf - "$NAME" | gzip -n > "$OUT/$NAME.tar.gz"
echo "$OUT/$NAME.tar.gz"
