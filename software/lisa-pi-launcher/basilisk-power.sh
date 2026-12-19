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
# Overrides for tests: DISPLAY, X11_CLOSE (the program that sends the close request), XDOTOOL, PGREP, POWER_STAMP (the
# file that remembers the last press), POWER_GAP (seconds), POWER_LOG.
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export DISPLAY="${DISPLAY:-:0}"
X11_CLOSE="${X11_CLOSE:-$SCRIPT_DIR/x11-close-window.py}"
XDOTOOL="${XDOTOOL:-xdotool}"
PGREP="${PGREP:-pgrep}"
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

# The window is found by the emulator's process ID, never by its title. Basilisk II (the packaged SDL2 build) has two
# windows: a 10x10 helper that ignores the request, and the screen, visible. The screen's title, "Basilisk II", is
# set in the modern UTF-8 property only, which xdotool's --name search (3.20160805) cannot see, so a search by name
# finds nothing even though `xdotool getwindowname` reads it (found on the Pi 2026-12-18: three button presses, all
# "no window found"). SDL sets _NET_WM_PID on its windows, and the search by PID finds the right one every time.
pid="$("$PGREP" -x BasiliskII | head -1)"
if [ -z "$pid" ]; then
  log "Basilisk II is not running: nothing sent"
  exit 1
fi
window="$("$XDOTOOL" search --onlyvisible --pid "$pid" 2>/dev/null | head -1)"
if [ -z "$window" ]; then
  log "no visible window for Basilisk II (pid $pid) yet: nothing sent"
  exit 1
fi
if "$X11_CLOSE" "$window"; then
  log "close request sent to window $window"
else
  log "sending the close request to window $window failed"
  exit 1
fi
