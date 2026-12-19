#!/usr/bin/env bash
# Persistent power-button watcher: meant to run continuously for the whole
# time the Pi is on (started once at boot alongside the launcher's X
# session), not just while LisaEm is running.
#
# On each GPIO17 press, dispatches to whichever emulator is currently
# running - each one's shutdown trigger was individually verified (source
# review and/or live testing, not guessed) to be a real clean-shutdown
# path, not a kill:
#   - LisaEm: F12, its power-button hotkey (see software-setup.md §1).
#   - Previous: F10, its documented clean-shutdown key (software-setup.md
#     §6), same as pressing it manually inside NeXTSTEP.
#   - LinApple: F12, its quit hotkey - user-confirmed on real hardware
#     (2026-09-24), not source-reviewed like the others above (Apple II
#     has no ADB/soft-power concept for this to map onto the way the Mac
#     emulators' shutdowns do; F12 here is simply LinApple's own quit
#     binding).
#   - GSplus (Apple IIgs): asks the window manager to close its window,
#     `wmctrl -x -c gsplus.gsplus`. GSplus has no quit key (plain F12 does
#     nothing; Ctrl+F12 is the IIgs reset), but closing its window is a
#     clean quit. It is closed by window class rather than by sending
#     Alt+F4, so it does not depend on which window has keyboard focus.
#     Confirmed on real hardware (2026-11-25): run from ssh while GSplus
#     was started by the real launcher, GSplus was gone within a second,
#     the picker came back and the LED went off. Not yet tried with the
#     physical button and gpiomon.
#   - Basilisk II: basilisk-power.sh asks its window to close (a WM_DELETE_WINDOW
#     message, which Basilisk II turns into the Mac's Power key); Mac OS 7.5.3
#     then shows its own shut-down dialog and the user answers it. Confirmed on
#     the Pi with the real launcher on 2026-12-18 (the packaged build is
#     0.9.20240402; the 2026-09-24 note that it did nothing did not hold for
#     it). Nothing answers the dialog, on purpose: a stray press cannot lose work.
#   - Mini vMac: deliberately NOT handled, just ignored if the button is
#     pressed while it runs. This fork has no safe host-triggerable shutdown at
#     all - no signal handler, buffered disk writes only flushed on a clean
#     exit, and its own force-quit path (Ctrl+Q+Y) is documented by the emulator
#     itself as a disk-corruption risk - and no Power key. Clicking the Finder's
#     Special > Shut Down from outside was tried on 2026-12-18 and does not
#     work in its full-screen mode: the emulator re-centres the real pointer
#     after every event, so the guest pointer cannot be steered to a menu item.
#     Shut it down from inside the guest.
#   - Nothing running (the launcher menu is showing): power on the Lisa
#     via lisa-run-with-led.sh, i.e. the button "powers on" the Lisa the
#     same way a real one would.
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

RUN_SCRIPT="${RUN_SCRIPT:-$SCRIPT_DIR/lisa-run-with-led.sh}"
# Matches the launcher's own config.json invocation (-k implies -p -d -F
# plus quit-on-poweroff). No -M/-M- flag, the same as the launcher's
# own invocation. (The older lisa-fixes-1024x768 branch registered no -M
# flag, so passing one made LisaEm reject the whole command line.)
RUN_ARGS=(-k -d)

echo "Watching GPIO17 for power-button presses (Ctrl+C to stop)..."
gpiomon --bias=pull-down --edges=rising --debounce-period=20ms --chip=gpiochip0 17 | while read -r _; do
  if pgrep -f "bin/lisaem" >/dev/null 2>&1; then
    echo "power button pressed - LisaEm is running, sending F12"
    DISPLAY=:0 xdotool key --clearmodifiers F12
  elif pgrep -x previous >/dev/null 2>&1; then
    echo "power button pressed - Previous is running, sending F10"
    DISPLAY=:0 xdotool key --clearmodifiers F10
  elif pgrep -x linapple >/dev/null 2>&1; then
    echo "power button pressed - LinApple is running, sending F12"
    DISPLAY=:0 xdotool key --clearmodifiers F12
  elif pgrep -x gsplus >/dev/null 2>&1; then
    echo "power button pressed - GSplus is running, asking the window manager to close it"
    DISPLAY=:0 wmctrl -x -c gsplus.gsplus
  elif pgrep -x BasiliskII >/dev/null 2>&1; then
    echo "power button pressed - Basilisk II is running, asking it to show Mac OS's shut-down dialog"
    "$SCRIPT_DIR/basilisk-power.sh"
  elif pgrep -x minivmac >/dev/null 2>&1; then
    echo "power button pressed - Mini vMac is running, no safe host-side shutdown trigger exists - ignoring"
  else
    echo "power button pressed - nothing is running, powering on Lisa"
    "$RUN_SCRIPT" "${RUN_ARGS[@]}" &
  fi
done
