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
# Set up a development machine (Ubuntu 26.04):
#   system packages, .venv with the app and dev tools, .venv-semgrep,
#   gitleaks, a development config.yaml, the database and the git hooks.
#
# Snyk is not installed here: install it and run `snyk auth` once (see the
# README), because make security fails without it.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
# shellcheck source=scripts/tool-versions.env
. scripts/tool-versions.env

step() { printf '\n\033[1m%s\033[0m\n' "$*"; }

step "System packages (sudo)"
sudo apt-get update -qq
sudo apt-get install -y -qq python3-venv python3-dev build-essential \
  shellcheck curl make

step "Python environment (.venv)"
python3 -m venv .venv
.venv/bin/pip install --quiet --upgrade pip
.venv/bin/pip install --quiet -r requirements-dev.txt -r requirements-security.txt

step "semgrep (.venv-semgrep)"
python3 -m venv .venv-semgrep
.venv-semgrep/bin/pip install --quiet --upgrade pip
.venv-semgrep/bin/pip install --quiet -r requirements-semgrep.txt

step "gitleaks $GITLEAKS_VERSION"
if gitleaks version 2>/dev/null | grep -q "$GITLEAKS_VERSION"; then
  echo "already installed"
else
  TMP="$(mktemp -d)"
  curl -sSfL --retry 6 --retry-all-errors -o "$TMP/gitleaks.tar.gz" \
    "https://github.com/gitleaks/gitleaks/releases/download/v${GITLEAKS_VERSION}/gitleaks_${GITLEAKS_VERSION}_linux_x64.tar.gz"
  tar -xzf "$TMP/gitleaks.tar.gz" -C "$TMP" gitleaks
  sudo install -m 0755 "$TMP/gitleaks" /usr/local/bin/gitleaks
  rm -rf "$TMP"
fi

step "Config, database and hooks"
scripts/make-dev-config.sh
make --no-print-directory migrate
scripts/install-hooks.sh

if ! command -v snyk >/dev/null 2>&1; then
  printf '\n\033[93mSnyk is not installed.\033[0m make security needs it:\n'
  printf '  curl -sSfL https://static.snyk.io/cli/latest/snyk-linux -o snyk\n'
  printf '  sudo install -m 0755 snyk /usr/local/bin/snyk && rm snyk && snyk auth\n'
fi
printf '\n\033[1;92mReady.\033[0m Try: make start\n\n'
