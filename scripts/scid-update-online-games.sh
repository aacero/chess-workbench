#!/usr/bin/env bash
set -euo pipefail

# Weekly Blunderbase -> SCID online games updater.
# Rebuilds changed online_{blitz,rapid,classical}.si5 databases and mirrors
# them to the read-only scid-web host (if SCID_WEB_SYNC_HOST is configured).

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

out="$("$SCRIPT_DIR/blunderbase-games-to-scid" --import-si5 2>&1)"
printf '%s\n' "$out"

if grep -q 'IMPORTED=1' <<<"$out"; then
  if [ -x "$SCRIPT_DIR/scid-sync-to-server" ]; then
    "$SCRIPT_DIR/scid-sync-to-server"
  fi
fi
