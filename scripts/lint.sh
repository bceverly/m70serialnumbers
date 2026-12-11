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
# Lint everything. Any finding from any tool fails the run.
#
#   scripts/lint.sh          check
#   scripts/lint.sh --fix    reformat with black first, then check
set -uo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1
VENV=.venv
PY_TARGETS=(m70serialnumbers migrations tests scripts)
FAILED=()

section() { printf '\n\033[1;94m▸ %s\033[0m\n' "$*"; }
ok()      { printf '  \033[92m✓\033[0m %s\n' "$*"; }
bad()     { printf '  \033[91m✗\033[0m %s\n' "$*"; FAILED+=("$1"); }

if [ "${1:-}" = "--fix" ]; then
  section "black (reformatting)"
  "$VENV/bin/black" -q "${PY_TARGETS[@]}"
fi

section "black"
if "$VENV/bin/black" --check -q "${PY_TARGETS[@]}"; then ok "formatted"; else bad black; fi

section "pylint (application, migrations and scripts)"
if "$VENV/bin/pylint" m70serialnumbers migrations scripts/*.py; then ok "no messages"; else bad pylint; fi

section "pylint (tests)"
# pytest fixtures are injected by parameter name, which pylint reads as
# shadowing; that one check is off for the tests only.
if "$VENV/bin/pylint" --disable=redefined-outer-name tests; then
  ok "no messages"
else
  bad pylint-tests
fi

section "shellcheck"
if ! command -v shellcheck >/dev/null 2>&1; then
  bad "shellcheck (not installed: sudo apt install shellcheck)"
elif shellcheck -x scripts/*.sh .githooks/* debian/postinst debian/postrm; then
  ok "no findings"
else
  bad shellcheck
fi

printf '\n'
if [ ${#FAILED[@]} -eq 0 ]; then
  printf '\033[1;92m✓ Lint clean.\033[0m\n\n'
  exit 0
fi
printf '\033[1;91m✗ Lint failed: %s\033[0m\n\n' "${FAILED[*]}"
exit 1
