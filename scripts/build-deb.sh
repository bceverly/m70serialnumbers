#!/usr/bin/env bash
#
# Build the Debian package.
#
#   scripts/build-deb.sh            binary .deb (signed if DEBSIGN_KEYID is set)
#   scripts/build-deb.sh --source   signed source package for the Launchpad PPA
#
# debian/changelog and debian/control are generated here: the version comes
# from pyproject.toml (written by `make release`), and the maintainer from
# DEBFULLNAME / DEBEMAIL, which must match the signing key's user ID.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

MODE=binary
case "${1:-}" in
  --source) MODE=source ;;
  "") ;;
  *) echo "Unknown option: $1" >&2; exit 2 ;;
esac

VERSION="$(sed -n 's/^version = "\(.*\)"/\1/p' pyproject.toml)"
[ -n "$VERSION" ] || { echo "No version in pyproject.toml" >&2; exit 1; }
SERIES="${SERIES:-resolute}"
: "${DEBFULLNAME:?set DEBFULLNAME (must match the signing key)}"
: "${DEBEMAIL:?set DEBEMAIL (must match the signing key)}"
[ -d vendor/wheels ] || { echo "vendor/wheels is missing; run make vendor" >&2; exit 1; }

# The ~ sorts before anything, so a later build for a newer series upgrades.
DEB_VERSION="${VERSION}~${SERIES}1"

sed -e "s|@DEBFULLNAME@|$DEBFULLNAME|" -e "s|@DEBEMAIL@|$DEBEMAIL|" \
  debian/control.in > debian/control
cat > debian/changelog <<CHANGELOG
m70serialnumbers ($DEB_VERSION) $SERIES; urgency=medium

  * Release $VERSION.

 -- $DEBFULLNAME <$DEBEMAIL>  $(date -R)
CHANGELOG
printf 'Building m70serialnumbers %s for %s (%s)\n' "$DEB_VERSION" "$SERIES" "$MODE"

if [ -n "${DEBSIGN_KEYID:-}" ]; then
  SIGN=("-k${DEBSIGN_KEYID}")
else
  SIGN=(-us -uc)
  echo "DEBSIGN_KEYID not set: building unsigned (fine locally, not for Launchpad)"
fi

if [ "$MODE" = source ]; then
  # -sa: include the full source (with the vendored wheels) in the upload.
  dpkg-buildpackage -S -sa -d "${SIGN[@]}"
else
  dpkg-buildpackage -b "${SIGN[@]}"
  if command -v lintian >/dev/null 2>&1; then
    # Shipping a virtualenv in /opt trips checks that assume distro Python
    # packaging; those are suppressed, everything else is reported.
    lintian --suppress-tags embedded-library,dir-or-file-in-opt,unusual-interpreter,\
unstripped-binary-or-object,extra-license-file,script-not-executable,\
shared-library-lacks-prerequisites,package-contains-documentation-outside-usr-share-doc \
      "../m70serialnumbers_${DEB_VERSION}_amd64.deb" || true
  fi
fi
ls -l ../m70serialnumbers_"${DEB_VERSION}"* 2>/dev/null || true
