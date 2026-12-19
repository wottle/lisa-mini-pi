#!/usr/bin/env bash
# Launches Basilisk II (classic Mac OS 7.5.3): lights the power LED (GPIO18) while it runs and turns it off once it
# exits, however it exits. Mirrors previous-run-with-led.sh. The GPIO power-button watcher asks Basilisk II to shut
# the guest down (basilisk-power.sh: a window-close request, which Basilisk turns into the Mac's Power key; Mac OS
# then shows its own "Are you sure you want to shut down your computer now?" dialog for the user to answer), and
# this LED is the visual signal that the button will do something.
#
# Arguments are passed on to Basilisk II (config.json launches it with none; its prefs are in
# ~/.config/BasiliskII/prefs).
set -euo pipefail

BASILISK_BIN="${BASILISK_BIN:-/usr/bin/BasiliskII}"
LED_PIN=18
LOG="$HOME/basilisk-run-with-led.log"

log() {
  echo "$(date '+%Y-%m-%d %H:%M:%S') $*" >> "$LOG"
}

turn_off_led() {
  pinctrl set "$LED_PIN" dl >/dev/null 2>&1 || true
  log "LED off"
}
trap turn_off_led EXIT

log "script start, args: $*"
pinctrl set "$LED_PIN" op dh 2>/dev/null || true
log "LED on - starting Basilisk II ($BASILISK_BIN)"
status=0
"$BASILISK_BIN" "$@" || status=$?
log "Basilisk II exited (status $status)"
exit "$status"
