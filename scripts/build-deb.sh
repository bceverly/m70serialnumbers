#!/usr/bin/env bash
# Copyright (c) 2026 Bryan C. Everly
# All rights reserved.
# SPDX-License-Identifier: BSD-3-Clause
#
# Redistribution and use in source and binary forms, with or without
# modification, are permitted provided that the following conditions are met:
#
# 1. Redistributions of source code must retain the above copyright notice, this
#    list of conditions and the following disclaimer.
#
# 2. Redistributions in binary form must reproduce the above copyright notice,
#    this list of conditions and the following disclaimer in the documentation
#    and/or other materials provided with the distribution.
#
# 3. Neither the name of the copyright holder nor the names of its
#    contributors may be used to endorse or promote products derived from
#    this software without specific prior written permission.
#
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
# AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
# IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
# DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
# FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
# DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
# SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
# CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
# OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
# OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
#
# Build the Debian package.
#
#   scripts/build-deb.sh            binary .deb, never signed (no gpg prompt)
#   scripts/build-deb.sh --source   source package for the Launchpad PPA, signed
#                                   with DEBSIGN_KEYID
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

# Only the source upload is signed: Launchpad checks that signature, and
# nothing checks one on a binary .deb. Signing local test builds only made
# gpg ask for a passphrase.
if [ "$MODE" = source ] && [ -n "${DEBSIGN_KEYID:-}" ]; then
  SIGN=("-k${DEBSIGN_KEYID}")
else
  SIGN=(-us -uc)
  [ "$MODE" = source ] && echo "DEBSIGN_KEYID not set: source package is unsigned (Launchpad will reject it)"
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
