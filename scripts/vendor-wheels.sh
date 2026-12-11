#!/usr/bin/env bash
#
# Download every runtime dependency as a wheel into vendor/wheels, so the
# Debian package can be built on a Launchpad builder, which has no network.
#
# Run it on the Ubuntu release being built for (26.04, Python 3.14): wheels
# carry the Python ABI in their names.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEST="$ROOT/vendor/wheels"

rm -rf "$DEST"
mkdir -p "$DEST"
printf 'Vendoring wheels for %s into %s\n' "$(python3 -V)" "$DEST"

# Wheels only: a source distribution would need a compiler and the network
# on the builder.
python3 -m pip download --requirement "$ROOT/requirements.txt" \
  --dest "$DEST" --only-binary=:all: --quiet

if find "$DEST" \( -name '*.tar.gz' -o -name '*.zip' \) | grep -q .; then
  echo "vendor/wheels contains a source distribution; the offline build would fail." >&2
  exit 1
fi
printf '%s wheels, %s\n' "$(find "$DEST" -name '*.whl' | wc -l)" "$(du -sh "$DEST" | cut -f1)"
