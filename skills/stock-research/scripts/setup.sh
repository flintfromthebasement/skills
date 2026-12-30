#!/usr/bin/env bash
# setup.sh — idempotent installer for the stock-research skill.
#
# What it does:
#   1. Verifies python3 is available (and checks optional node for chart-urls.mjs).
#   2. Ensures yfinance, pandas, numpy, and Pillow (>=10.1) are importable (installs via pip if missing).
#   3. Smoke-tests stock-data.py, render_chart.py, and (if node is present) chart-urls.mjs.
#      Zero npm packages are required.
#   4. Writes an install receipt so re-runs are fast no-ops.
#
# Optional env vars (read strictly from the environment — never stored by this script):
#   PERPLEXITY_API_KEY — enables scripts/perplexity.sh for live news, earnings reactions, and catalysts
#
# Safe to re-run. Pass --force to reinstall, --yes for unattended.

set -euo pipefail

SKILL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/stock-research"
RECEIPT="$CONFIG_DIR/.installed"

ASSUME_YES=0
FORCE=0
for arg in "$@"; do
  case "$arg" in
    --yes|-y) ASSUME_YES=1 ;;
    --force) FORCE=1 ;;
    --help|-h)
      sed -n '2,/^$/p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
  esac
done

log()  { printf '[stock-research] %s\n' "$*"; }
warn() { printf '[stock-research] WARN: %s\n' "$*" >&2; }
die()  { printf '[stock-research] ERROR: %s\n' "$*" >&2; exit 1; }

check_py_deps() {
  python3 -c '
import yfinance, pandas, numpy, PIL
from PIL import Image
parts = tuple(int(x) for x in PIL.__version__.split(".")[:2])
assert parts >= (10, 1), f"Pillow>=10.1 required, found {PIL.__version__}"
' >/dev/null 2>&1
}

# 1. Skip if already installed and core deps are importable
if [[ -f "$RECEIPT" && $FORCE -eq 0 ]]; then
  if check_py_deps; then
    log "already installed — receipt at $RECEIPT"
    log "re-run with --force to reinstall"
    exit 0
  fi
  warn "receipt present but Python dependencies missing or outdated — continuing setup"
fi

# 2. Verify runtimes
command -v python3 >/dev/null 2>&1 || die "python3 is required but not on PATH"

# 3. Ensure Python packages (yfinance, pandas, numpy, Pillow>=10.1)
ensure_py_pkg() {
  local check_cmd="$1" pkg="$2"
  if python3 -c "$check_cmd" >/dev/null 2>&1; then
    log "$pkg already importable"
    return 0
  fi
  log "$pkg missing or outdated — installing..."
  if python3 -m pip --version >/dev/null 2>&1; then
    if [[ $ASSUME_YES -eq 1 ]]; then
      python3 -m pip install --user --upgrade "$pkg" >/dev/null 2>&1 || python3 -m pip install --upgrade "$pkg"
    else
      python3 -m pip install --user --upgrade "$pkg" || python3 -m pip install --upgrade "$pkg"
    fi
  else
    die "pip not available. Install manually: python3 -m pip install --user '$pkg'"
  fi
  python3 -c "$check_cmd" >/dev/null 2>&1 || die "$pkg still not importable after install. Try: python3 -m pip install --user '$pkg'"
}

ensure_py_pkg "import yfinance" "yfinance"
ensure_py_pkg "import pandas" "pandas"
ensure_py_pkg "import numpy" "numpy"
ensure_py_pkg "import PIL; assert tuple(int(x) for x in PIL.__version__.split('.')[:2]) >= (10, 1)" "Pillow>=10.1"

# 4. Permissions & smoke tests
chmod +x \
  "$SKILL_DIR/scripts/stock-data.py" \
  "$SKILL_DIR/scripts/render_chart.py" \
  "$SKILL_DIR/scripts/chart-urls.mjs" \
  "$SKILL_DIR/scripts/perplexity.sh" 2>/dev/null || true

if python3 "$SKILL_DIR/scripts/stock-data.py" --help >/dev/null 2>&1; then
  log "stock-data.py OK"
else
  warn "stock-data.py smoke test failed"
fi

if python3 "$SKILL_DIR/scripts/render_chart.py" --help >/dev/null 2>&1; then
  log "render_chart.py OK"
else
  warn "render_chart.py smoke test failed"
fi

if command -v node >/dev/null 2>&1; then
  if node "$SKILL_DIR/scripts/chart-urls.mjs" AAPL --json >/dev/null 2>&1; then
    log "chart-urls.mjs OK (optional clickable link helper)"
  else
    warn "chart-urls.mjs smoke test failed"
  fi
else
  log "note: node not found — optional scripts/chart-urls.mjs skipped (render_chart.py works without Node)."
fi

# Optional Perplexity heads-up (env only)
if [[ -z "${PERPLEXITY_API_KEY:-}" ]]; then
  log "note: PERPLEXITY_API_KEY not set — quotes, fundamentals, options, and annotated PNG charts work keyless; set PERPLEXITY_API_KEY for scripts/perplexity.sh news/catalyst research."
fi

# 5. Write receipt last
mkdir -p "$CONFIG_DIR"
{
  printf 'installed_at=%s\n' "$(date -Iseconds)"
  printf 'skill_dir=%s\n' "$SKILL_DIR"
  printf 'yfinance=%s\n' "$(python3 -c 'import yfinance; print(getattr(yfinance,"__version__","unknown"))' 2>/dev/null || echo unknown)"
  printf 'pandas=%s\n' "$(python3 -c 'import pandas; print(getattr(pandas,"__version__","unknown"))' 2>/dev/null || echo unknown)"
  printf 'numpy=%s\n' "$(python3 -c 'import numpy; print(getattr(numpy,"__version__","unknown"))' 2>/dev/null || echo unknown)"
  printf 'pillow=%s\n' "$(python3 -c 'import PIL; print(getattr(PIL,"__version__","unknown"))' 2>/dev/null || echo unknown)"
  printf 'node=%s\n' "$(node --version 2>/dev/null || echo none)"
} > "$RECEIPT"

log "done. receipt at $RECEIPT"
