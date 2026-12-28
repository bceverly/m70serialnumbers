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
# Run every security scanner. Any finding fails the run, and so does a
# scanner that is missing or could not run: a scan that did not happen is not
# a clean result.
#
#   make security
#
# semgrep    rule-based static analysis (Python, Flask, secrets)
# bandit     Python security linter, every severity and confidence level
# pip-audit  known vulnerabilities in the pinned dependencies
# Snyk       dependency vulnerabilities (needs `snyk auth` or SNYK_TOKEN)
# gitleaks   secrets in the working tree
# local      config.yaml permissions and gitignore
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT" || exit 1
VENV="$ROOT/.venv"
REPORTS="$ROOT/.security-reports"
mkdir -p "$REPORTS"
FAILURES=()

section() { printf '\n\033[1;94m▸ %s\033[0m\n' "$*"; }
ok()      { printf '  \033[92m✓\033[0m %s\n' "$*"; }
bad()     { printf '  \033[91m✗\033[0m %s\n' "$*"; FAILURES+=("$1"); }

printf '\n\033[1mSecurity scan\033[0m \033[2m(warnings are failures; missing tools are failures)\033[0m\n'

# ---------------------------------------------------------------------------
section "semgrep"
SEMGREP="$ROOT/.venv-semgrep/bin/semgrep"
if [ -x "$SEMGREP" ]; then
  # semgrep starts a helper it finds on PATH; put its own venv first so a
  # different install elsewhere is not picked up.
  PATH="$ROOT/.venv-semgrep/bin:$PATH"
  if "$SEMGREP" --config=p/security-audit --config=p/secrets --config=p/python \
       --config=p/flask \
       --error --metrics=off --quiet --json --output="$REPORTS/semgrep.json" \
       m70serialnumbers migrations scripts deploy debian .githooks .github >/dev/null 2>&1; then
    ok "no findings"
  else
    bad semgrep "findings or scan error; see .security-reports/semgrep.json"
    "$VENV/bin/python" - "$REPORTS/semgrep.json" <<'PY' | head -40
import json, sys
try:
    data = json.load(open(sys.argv[1], encoding="utf-8"))
except (OSError, ValueError):
    print("    (no readable report)")
    raise SystemExit
for f in data.get("results", []):
    print(f"    {f['path']}:{f['start']['line']}  {f['check_id'].rsplit('.', 1)[-1]}")
for e in data.get("errors", []):
    print(f"    error: {e.get('message', e)}"[:200])
PY
  fi
else
  bad semgrep "not installed (make install-dev)"
fi

# ---------------------------------------------------------------------------
section "bandit"
if [ -x "$VENV/bin/bandit" ]; then
  if "$VENV/bin/bandit" -q -r m70serialnumbers migrations -c pyproject.toml \
       --severity-level all --confidence-level all \
       -f json -o "$REPORTS/bandit.json" >/dev/null 2>&1; then
    ok "no findings"
  else
    bad bandit "findings; see .security-reports/bandit.json"
    "$VENV/bin/bandit" -q -r m70serialnumbers migrations -c pyproject.toml \
      --severity-level all --confidence-level all 2>&1 | head -40
  fi
else
  bad bandit "not installed (make install-dev)"
fi

# ---------------------------------------------------------------------------
section "pip-audit"
# Dated exceptions, "ID expiry". Once the date passes the ID is no longer
# ignored and the scan fails again. Keep in step with .snyk.
#
# CVE-2026-137940 (Pillow): no fixed release yet. The crash needs ImageMath
# divide/modulo, which this app never calls, and uploads are decoded only as
# JPEG, PNG or WebP (photos.py), so TIFF input is refused. Remove once fixed.
PIP_AUDIT_EXCEPTIONS=("CVE-2026-137940 2027-01-31")
IGNORED=()
for exception in "${PIP_AUDIT_EXCEPTIONS[@]}"; do
  read -r id expires <<<"$exception"
  if [[ "$(date -u +%F)" < "$expires" ]]; then
    IGNORED+=(--ignore-vuln "$id")
    printf '  exception until %s: %s\n' "$expires" "$id"
  fi
done
if [ -x "$VENV/bin/pip-audit" ]; then
  if "$VENV/bin/pip-audit" --strict -r requirements.txt -r requirements-dev.txt \
       ${IGNORED[@]+"${IGNORED[@]}"} --desc on > "$REPORTS/pip-audit.txt" 2>&1; then
    ok "no known vulnerabilities (other than any exception above)"
  else
    bad pip-audit "vulnerable packages or audit error"
    tail -20 "$REPORTS/pip-audit.txt" | sed 's/^/    /'
  fi
else
  bad pip-audit "not installed (make install-dev)"
fi

# ---------------------------------------------------------------------------
section "Snyk"
if ! command -v snyk >/dev/null 2>&1; then
  bad snyk "not installed (see README: Security tools)"
elif [ -z "${SNYK_TOKEN:-}" ] && [ ! -f "$HOME/.config/configstore/snyk.json" ]; then
  bad snyk "not authenticated (run 'snyk auth' or export SNYK_TOKEN)"
else
  snyk test --file=requirements.txt --package-manager=pip \
    --command="$VENV/bin/python" --severity-threshold=low \
    --json-file-output="$REPORTS/snyk.json" >/dev/null 2>&1
  case $? in
    0) ok "no vulnerabilities" ;;
    1) bad snyk "vulnerabilities found; see .security-reports/snyk.json" ;;
    *) bad snyk "the scan did not run; see .security-reports/snyk.json" ;;
  esac
fi

# ---------------------------------------------------------------------------
section "gitleaks"
if command -v gitleaks >/dev/null 2>&1; then
  if gitleaks dir . --config .gitleaks.toml --redact --no-banner \
       --report-path "$REPORTS/gitleaks.json" --exit-code 1 >/dev/null 2>&1; then
    ok "no secrets"
  else
    bad gitleaks "possible secrets; see .security-reports/gitleaks.json"
  fi
else
  bad gitleaks "not installed (make install-dev)"
fi

# ---------------------------------------------------------------------------
section "Local checks"
if grep -qx 'config.yaml' .gitignore; then
  ok "config.yaml is gitignored"
else
  bad gitignore "config.yaml is not in .gitignore"
fi
if [ -f config.yaml ]; then
  PERMS="$(stat -c '%a' config.yaml)"
  if [ "$PERMS" = 600 ]; then
    ok "config.yaml is mode 600"
  else
    bad config-permissions "config.yaml is mode $PERMS; run: chmod 600 config.yaml"
  fi
fi

# ---------------------------------------------------------------------------
printf '\n'
if [ ${#FAILURES[@]} -eq 0 ]; then
  printf '\033[1;92m✓ Security scan clean; every tool ran.\033[0m\n\n'
  exit 0
fi
printf '\033[1;91m✗ Security scan failed: %s\033[0m\n\n' "${FAILURES[*]}"
exit 1
