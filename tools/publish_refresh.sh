#!/bin/bash
# Refresh the citation metrics on this machine and publish them if they changed.
#
#   bash tools/publish_refresh.sh
#
# Google Scholar answers a home or office connection but refuses GitHub's
# servers, so this half of the refresh runs here: weekly through a scheduled
# task in the Claude desktop app, or by hand at any time. It pulls first, reads
# the public Scholar profile once, rebuilds the pages and pushes. It stops
# without touching anything if the folder has uncommitted work in it.
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -n "$(git status --porcelain)" ]; then
  echo "Stopped: this folder has uncommitted changes, so nothing was refreshed."
  git status --short
  exit 2
fi

git pull --rebase --quiet
out="$(mktemp -d)"
python3 tools/refresh.py --out "$out"

if [ -z "$(git status --porcelain content/)" ]; then
  echo "Nothing to publish."
  exit 0
fi

python3 build.py
git add -A
git commit --quiet -F "$out/commit_message.txt"
git push --quiet origin main
echo "Published: $(git log -1 --pretty=%s) ($(git rev-parse --short HEAD))"
