#!/usr/bin/env bash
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
