#!/usr/bin/env bash
set -euo pipefail

# Weekly Blunderbase -> SCID blunder drill updater.
# Uses a 14-day lookback window with 4-field FEN deduplication (--append) so no
# new blunders are missed if the workstation is offline or analysis finishes late,
# while preserving all existing drills.

CFG="${CHESS_WORKBENCH_CONFIG:-$HOME/.config/chess-workbench/config.env}"
# shellcheck disable=SC1090
[ -f "$CFG" ] && source "$CFG"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

DAYS="${BLUNDER_DAYS:-14}"
AMOUNT="${BLUNDER_AMOUNT:-500}"
MAX_PER_GAME="${BLUNDER_MAX_PER_GAME:-3}"
MIN_WIN_LOSS="${BLUNDER_MIN_WIN_LOSS:-15.0}"
SINCE="${BLUNDER_SINCE:-2023-01-01}"

out="$("$SCRIPT_DIR/blunderbase-to-scid-drills" \
  --append \
  --days "$DAYS" \
  --since "$SINCE" \
  --max-per-game "$MAX_PER_GAME" \
  --min-win-loss "$MIN_WIN_LOSS" \
  --amount "$AMOUNT" \
  --import-si5 2>&1)"
printf '%s\n' "$out"

if grep -q '^SCID_IMPORTED=' <<<"$out"; then
  if [ -x "$SCRIPT_DIR/scid-sync-to-server" ]; then
    "$SCRIPT_DIR/scid-sync-to-server"
  fi
fi
