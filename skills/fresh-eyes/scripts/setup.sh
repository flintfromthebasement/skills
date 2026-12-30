#!/usr/bin/env bash
# Installs Playwright for fresh-eyes app mode into ~/.cache/fresh-eyes. Text, video and image modes need no setup.
# Idempotent: writes a receipt to ${XDG_CONFIG_HOME:-~/.config}/fresh-eyes/.installed; pass --force to reinstall.
set -euo pipefail

DATA_DIR="${FRESH_EYES_PLAYWRIGHT_DIR:-$HOME/.cache/fresh-eyes}"
PLAYWRIGHT_VERSION="1.64.1"
RECEIPT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/fresh-eyes"
RECEIPT="$RECEIPT_DIR/.installed"

if [ "${1:-}" != "--force" ] && [ -f "$RECEIPT" ] && [ -d "$DATA_DIR/node_modules/playwright" ]; then
  echo "fresh-eyes already set up ($RECEIPT). Use --force to reinstall."
  exit 0
fi

command -v node >/dev/null || { echo "Node.js 20+ is required: https://nodejs.org (or: brew install node)" >&2; exit 1; }
NODE_MAJOR=$(node -p 'process.versions.node.split(".")[0]')
[ "$NODE_MAJOR" -ge 20 ] || { echo "Node.js 20+ is required (found $(node --version))." >&2; exit 1; }
command -v claude >/dev/null || echo "Note: testers run through the Claude Code CLI ('claude'); install it before running sessions." >&2
command -v ffmpeg >/dev/null || echo "Note: video mode needs ffmpeg and ffprobe on PATH." >&2

mkdir -p "$DATA_DIR"
cd "$DATA_DIR"
cat > package.json <<JSON
{
  "name": "fresh-eyes-runtime",
  "private": true,
  "dependencies": { "playwright": "$PLAYWRIGHT_VERSION" }
}
JSON
npm install --no-audit --no-fund --loglevel=error
npx --no-install playwright install chromium || echo "Chromium download failed; app mode will try installed Google Chrome instead." >&2

mkdir -p "$RECEIPT_DIR"
cat > "$RECEIPT" <<EOF
installed_at=$(date -u +%Y-%m-%dT%H:%M:%SZ)
playwright_dir=$DATA_DIR
playwright_version=$PLAYWRIGHT_VERSION
node=$(node --version)
EOF
echo "fresh-eyes app mode ready in $DATA_DIR"
