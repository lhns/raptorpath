#!/bin/sh
# Witness R (release identity) for the screen's binary: the branch changes no file that enters the release
# binary. Every path that differs from the base must lie under raptorpath/tests/ or docs/ (test code and
# documents are not compiled into `cargo build --release -p raptorpath`). usage: sh check_r.sh <base> <ref> > identity-r.txt
B=$1; H=$2
echo "base $B = $(git rev-parse "$B"); ref $H = $(git rev-parse "$H")"
echo "paths that differ:"; git diff --name-only "$B" "$H" | sed 's/^/  /'
bad=$(git diff --name-only "$B" "$H" | grep -v '^raptorpath/tests/' | grep -v '^docs/')
if [ -z "$bad" ]; then echo "RESULT PASS: only raptorpath/tests/ and docs/ differ from $B"; else echo "RESULT FAIL: $bad"; fi
