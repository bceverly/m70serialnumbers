#!/usr/bin/env bash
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
echo "pre-push now runs make lint, make security and make test before every push."
