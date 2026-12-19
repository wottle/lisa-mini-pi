#!/usr/bin/env bash
# What the GPIO power button does while Basilisk II is running: asks its window to close. Basilisk II turns that into
# the Mac's Power key (upstream video_x.cpp: ClientMessage WM_DELETE_WINDOW -> ADBKeyDown(0x7f)), and Mac OS 7.5.3
# shows its own dialog, "Are you sure you want to shut down your computer now?" with Restart, Cancel and Shut Down.
# Nothing here answers it: the user confirms with a click (or Return), so a stray press cannot lose work, and an
# application with unsaved changes asks about them as it would on a real Mac. When the guest has shut down,
# Basilisk II exits and the picker comes back. Confirmed on the Pi 4B/5's packaged build, 0.9.20240402, with the
# real launcher, 2026-12-18; the earlier note (2026-09-24) that this did nothing did not hold for that build.
#
# A second press within a few seconds is ignored, so a double press cannot confuse the guest.
#
# Overrides for tests: DISPLAY, X11_CLOSE (the program that sends the close request), XDOTOOL, POWER_STAMP (the
# file that remembers the last press), POWER_GAP (seconds), POWER_LOG.
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export DISPLAY="${DISPLAY:-:0}"
X11_CLOSE="${X11_CLOSE:-$SCRIPT_DIR/x11-close-window.py}"
XDOTOOL="${XDOTOOL:-xdotool}"
STAMP="${POWER_STAMP:-${XDG_RUNTIME_DIR:-/tmp}/basilisk-power.stamp}"
GAP="${POWER_GAP:-3}"
LOG="${POWER_LOG:-$HOME/basilisk-power.log}"

log() { echo "$(date '+%Y-%m-%d %H:%M:%S') $*" >> "$LOG"; }

now=$(date +%s)
if [ -f "$STAMP" ]; then
  last=$(cat "$STAMP" 2>/dev/null || echo 0)
  if [ $((now - last)) -lt "$GAP" ]; then
    log "ignored: a press $((now - last)) s ago"
    exit 0
  fi
fi
echo "$now" > "$STAMP" 2>/dev/null || true

window="$("$XDOTOOL" search --onlyvisible --name '^Basilisk II$' 2>/dev/null | head -1)"
if [ -z "$window" ]; then
  log "no Basilisk II window found: nothing sent"
  exit 1
fi
if "$X11_CLOSE" "$window"; then
  log "close request sent to window $window"
else
  log "sending the close request to window $window failed"
  exit 1
fi
