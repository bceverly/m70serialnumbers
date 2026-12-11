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
# Install the git hooks from .githooks into .git/hooks by copying them (no
# git command needed). A hook that is not ours is backed up first.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
MARKER="# m70serialnumbers: installed by scripts/install-hooks.sh"

[ -d .git ] || { echo "Not a git repository; nothing to install."; exit 0; }
mkdir -p .git/hooks
for source in .githooks/*; do
  name="$(basename "$source")"
  target=".git/hooks/$name"
  if [ -f "$target" ] && ! grep -qF "$MARKER" "$target"; then
    mv "$target" "$target.backup.$(date +%Y%m%d%H%M%S)"
    echo "  existing $name backed up"
  fi
  { head -1 "$source"; echo "$MARKER"; tail -n +2 "$source"; } > "$target"
  chmod +x "$target"
  echo "  installed $name"
done
echo "pre-push now runs make headers-check, lint, security and test before every push."
