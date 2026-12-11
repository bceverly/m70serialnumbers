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
# Cut a release.
#
#   make release                   bump the last number of the highest tag
#   make release VERSION=1.2.3.4   set the version explicitly (a leading v is ignored)
#   make force-release [VERSION=…]  the same, without the local checks and
#                                   without the pre-push hook; GitHub CI still
#                                   has to pass before the Release workflow
#                                   publishes anything
#
# Versions have four numbers and tags look like v1.2.3.4. With no tags yet the
# first release is v1.0.0.0.
#
# In order:
#   1. Refuses to run with uncommitted changes (what is checked must be what
#      is pushed).
#   2. Runs make headers-check, make lint, make security and make test, once.
#   3. Shows the next version and asks for confirmation.
#   4. Writes the version into pyproject.toml and m70serialnumbers/__init__.py,
#      refreshes docs/images/coverage.svg, commits, and pushes the branch.
#   5. Tags that commit (the tip) and pushes the tag.
#
# The tag push starts the Release workflow on GitHub: it waits for CI and
# Security to pass on the commit, builds and test-installs the .deb, uploads
# it to the Launchpad PPA, creates the GitHub release and runs the SonarQube
# Cloud analysis.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT" || exit 1

FIRST_VERSION="1.0.0.0"
PATTERN='^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$'

bold() { printf '\n\033[1m%s\033[0m\n' "$*"; }
info() { printf '  \033[96m→\033[0m %s\n' "$*"; }
ok()   { printf '  \033[92m✓\033[0m %s\n' "$*"; }
die()  { printf '  \033[91m✗\033[0m %s\n' "$*" >&2; exit 1; }

[ -d .git ] || die "Not a git repository."

bold "Release"
LATEST="$(git tag -l 'v*' | grep -E '^v[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$' \
          | sed 's/^v//' | sort -V | tail -1)"

if [ -n "${VERSION:-}" ]; then
  NEXT="${VERSION#v}"
  echo "$NEXT" | grep -qE "$PATTERN" || die "VERSION must look like 1.2.3.4, got '$VERSION'."
elif [ -z "$LATEST" ]; then
  NEXT="$FIRST_VERSION"
else
  IFS='.' read -r MAJOR MINOR PATCH BUILD <<< "$LATEST"
  NEXT="${MAJOR}.${MINOR}.${PATCH}.$((BUILD + 1))"
fi
TAG="v$NEXT"
info "Current version: ${LATEST:+v}${LATEST:-(no tags yet)}"
info "Next version:    $TAG"

git rev-parse -q --verify "refs/tags/$TAG" >/dev/null \
  && die "Tag $TAG already exists."

BRANCH="$(git rev-parse --abbrev-ref HEAD)"
[ "$BRANCH" != HEAD ] || die "Detached HEAD; check out a branch first."
git remote get-url origin >/dev/null 2>&1 || die "No 'origin' remote."

if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
  git status --short --untracked-files=no | sed 's/^/    /'
  die "Uncommitted changes. Commit or stash them first."
fi

UPDATE_BADGE=""
FORCE=""
[ "${M70_FORCE_RELEASE:-0}" = 1 ] && FORCE=1

if [ -n "$FORCE" ]; then
  bold "Checks skipped (force-release)"
  info "Nothing is checked here and the pre-push hook is bypassed."
  info "The Release workflow still waits for CI and Security on GitHub."
  PUSH_FLAGS=(--no-verify)
else
  bold "Checks (license headers, lint, security, test)"
  make --no-print-directory headers-check || die "make headers-check failed; nothing was changed."
  make --no-print-directory lint     || die "make lint failed; nothing was changed."
  make --no-print-directory security || die "make security failed; nothing was changed."
  make --no-print-directory test     || die "make test failed; nothing was changed."
  PUSH_FLAGS=()
  UPDATE_BADGE=1
fi
# The pre-push hook sees this and does not run the same checks again.
export M70_RELEASE_CHECKED=1

printf '\n  Release as \033[1;96m%s\033[0m%s? [y/N] ' "$TAG" "${FORCE:+ (forced, unchecked here)}"
read -r REPLY
case "$REPLY" in
  y|Y|yes|YES|Yes) ;;
  *) info "Stopped. Nothing was changed."; exit 0 ;;
esac

bold "Version files"
sed -i -E "s/^version = \"[^\"]*\"/version = \"$NEXT\"/" pyproject.toml
sed -i -E "s/^__version__ = \"[^\"]*\"/__version__ = \"$NEXT\"/" m70serialnumbers/__init__.py
grep -q "^version = \"$NEXT\"" pyproject.toml || die "Could not update pyproject.toml."
grep -q "^__version__ = \"$NEXT\"" m70serialnumbers/__init__.py \
  || die "Could not update m70serialnumbers/__init__.py."
ok "pyproject.toml and m70serialnumbers/__init__.py -> $NEXT"
VERSION_FILES=(pyproject.toml m70serialnumbers/__init__.py)
# The coverage badge comes from the test run above; a forced release ran no
# tests, so it keeps the previous badge.
if [ -n "$UPDATE_BADGE" ]; then
  .venv/bin/python scripts/coverage_badge.py || die "Could not write the coverage badge."
  VERSION_FILES+=(docs/images/coverage.svg)
fi

bold "Publishing"
git add "${VERSION_FILES[@]}" || die "git add failed."
if git diff --cached --quiet; then
  info "Version files already at $NEXT; nothing to commit."
else
  git commit -m "Release $TAG" || die "Commit failed."
  ok "Committed."
fi
git push "${PUSH_FLAGS[@]}" origin "$BRANCH" || die "Push of $BRANCH failed; no tag was created."
ok "Pushed $BRANCH."
git tag -a "$TAG" -m "Release $TAG" || die "Could not create $TAG."
git push "${PUSH_FLAGS[@]}" origin "$TAG" || die "Could not push $TAG (it exists locally: git tag -d $TAG)."
ok "Pushed $TAG."

cat <<DONE

  Released $TAG. The Release workflow on GitHub now builds the package,
  uploads it to ppa:bceverly/m70serialnumbers, creates the GitHub release
  and runs the SonarQube Cloud analysis:

    https://github.com/bceverly/m70serialnumbers/actions

DONE
