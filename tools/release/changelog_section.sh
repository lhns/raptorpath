#!/bin/sh
# Print the CHANGELOG.md section whose heading starts with "## <version>" (the
# heading line itself excluded). Fails if there is none or it is empty: rename
# "## Unreleased" to "## <version> - <date>" before tagging.
# usage: tools/release/changelog_section.sh <version> [CHANGELOG.md]
set -eu
VERSION=$1; FILE=${2:-CHANGELOG.md}
awk -v v="$VERSION" '
  /^## / { if (on) exit; h = substr($0, 4); if (h == v || index(h, v " ") == 1) { on = 1; next } }
  on { print }
' "$FILE" > "${TMPDIR:-/tmp}/changelog_section.$$"
if ! grep -q '[^[:space:]]' "${TMPDIR:-/tmp}/changelog_section.$$"; then
  rm -f "${TMPDIR:-/tmp}/changelog_section.$$"
  echo "no CHANGELOG section for $VERSION in $FILE" >&2
  exit 1
fi
cat "${TMPDIR:-/tmp}/changelog_section.$$"; rm -f "${TMPDIR:-/tmp}/changelog_section.$$"
