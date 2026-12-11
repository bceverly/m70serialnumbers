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
