#!/usr/bin/env bash
# One-time setup in a fresh session: flag SVGs + Python deps
set -e
cd "$(dirname "$0")/.."
if [ ! -d flags ]; then
  tmp=$(mktemp -d)
  (cd "$tmp" && npm pack flag-icons --silent >/dev/null && tar xzf flag-icons-*.tgz)
  cp -r "$tmp/package/flags/4x3" flags
fi
pip install cairosvg pillow numpy --break-system-packages -q
