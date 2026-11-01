#!/bin/sh
# Download Open E-Commerce 1.0 (Harvard Dataverse, CC0) and check its SHA-256.
# The file is kept only if the checksum matches. If data/amazon-purchases.csv
# already exists (e.g. downloaded by hand), only the checksum is checked.
set -eu
cd "$(dirname "$0")"
URL="https://dataverse.harvard.edu/api/access/datafile/7616235"
SHA="6efb098a6e01a9acb6e215402a450f4a848ed1b102ca016f9be6c4f03c585e1e"
OUT=amazon-purchases.csv

sha() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -d' ' -f1
}

if [ -f "$OUT" ]; then
  if [ "$(sha "$OUT")" = "$SHA" ]; then
    echo "OK: $OUT is present and its SHA-256 matches"; exit 0
  fi
  echo "FAIL: $OUT exists but its SHA-256 does not match; delete it and rerun" >&2
  exit 1
fi
TMP="$OUT.part.$$"
trap 'rm -f "$TMP"' EXIT
if ! curl --fail --location --show-error --retry 3 --output "$TMP" "$URL"; then
  echo "FAIL: download did not complete; see docs/reproduction.md" >&2
  exit 1
fi
GOT="$(sha "$TMP")"
if [ "$GOT" != "$SHA" ]; then
  echo "FAIL: SHA-256 is $GOT, expected $SHA; the file was not kept" >&2
  exit 1
fi
mv "$TMP" "$OUT"
trap - EXIT
echo "OK: $OUT downloaded and SHA-256 checked"
