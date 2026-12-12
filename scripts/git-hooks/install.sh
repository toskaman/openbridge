#!/bin/sh
# Install the local pre-commit hook that runs dev/check_whats_new.py (AGENTS.md).
# Run from anywhere inside the repository: sh scripts/git-hooks/install.sh
# Remove it with: rm "$(git rev-parse --git-path hooks/pre-commit)"
set -eu
cd "$(git rev-parse --show-toplevel)"
dest="$(git rev-parse --git-path hooks/pre-commit)"
if [ -e "$dest" ] && ! grep -q 'check_whats_new' "$dest"; then
  echo "A different pre-commit hook already exists: $dest" >&2
  echo "Move it away, then run this script again." >&2
  exit 1
fi
cp scripts/git-hooks/pre-commit "$dest"
chmod +x "$dest" 2>/dev/null || true
echo "Installed $dest: it runs python -m dev.check_whats_new --staged."
echo "One-off bypass: git commit --no-verify"
