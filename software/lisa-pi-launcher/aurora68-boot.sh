#!/usr/bin/env bash
# Restarts this Pi once into Aurora68's bare-metal Lisa mode (no Linux
# underneath), the way the picker's AURORA68 card does. Unlike every other
# system in config.json this is not an emulator that runs on top of Linux and
# comes back when it exits: the whole Pi restarts.
#
# HOW IT GETS THERE: a one-shot "tryboot" restart. Aurora68's boot files live
# in /boot/firmware/aurora68/ and /boot/firmware/tryboot.txt is Aurora68's
# config.txt plus os_prefix=aurora68/ (both put there by provision.sh
# --aurora68-card). The firmware reads tryboot.txt instead of config.txt for
# ONE boot when Linux restarts with the argument "0 tryboot". The next restart,
# or a power cycle, reads the ordinary config.txt again, so the Pi always falls
# back to Raspberry Pi OS and the picker. Nothing is ever swapped in config.txt.
#
# HOW IT COMES BACK: Aurora68 restarts the Pi itself when Lisa OS turns itself
# off (its lisa.off=restart option, set by provision.sh), and a power cut or
# power cycle always lands in Linux because tryboot lasts one boot.
#
# This script refuses (exit 1, reason on stderr and in the log) on a board it
# has not been written for, or when Aurora68's files are not all there, rather
# than restarting the Pi into something that will not boot. The picker shows
# that as LAUNCH FAILED.
#
# NOT YET CONFIRMED ON HARDWARE (2026-12-16): that a Pi 3's firmware honours
# "0 tryboot" (Raspberry Pi's documentation describes it for the Pi 4 and 5
# bootloader), that os_prefix also covers Aurora68's cmdline.txt, initramfs and
# DTB, and that the kiosk user may restart with an argument (see the polkit
# rule). See the plan's Step 0 and docs/software-setup.md section 11.
#
# Overrides for tests: AURORA68_BOOT (the boot partition), AURORA68_MODEL_FILE,
# AURORA68_REBOOT_CMD (default: systemctl reboot --reboot-argument="0 tryboot"),
# AURORA68_LOG, AURORA68_WIFI_SYNC and AURORA68_RESTART_HELPER (the two root helpers), AURORA68_SUDO (default
# "sudo -n"; empty to run them directly).
set -uo pipefail

BOOT="${AURORA68_BOOT:-/boot/firmware}"
DIR="$BOOT/aurora68"
MODEL_FILE="${AURORA68_MODEL_FILE:-/proc/device-tree/model}"
LOG="${AURORA68_LOG:-$HOME/aurora68-boot.log}"

log() {
  echo "$(date '+%Y-%m-%d %H:%M:%S') $*" >> "$LOG"
}

refuse() {
  log "refused: $*"
  echo "aurora68-boot: $*" >&2
  exit 1
}

# Boards Aurora68's Lisa mode runs on. Pi 3: tested on a 3A+ by its author, and
# on a 3B by the owner of this repo. Pi 4B: the kernel of Aurora68's `pi4` branch
# (USB keyboard and mouse through the VL805, the card through EMMC2) reached the
# Lisa Office System desktop on the owner's Pi 4B (2026-12-18); a kernel without
# that work cannot read the card or the USB-A ports, and the picker cannot tell
# which kernel is installed. The Pi 400 and the CM4 have the same chips but have
# not been tried; the Pi 5 has no Aurora68 support.
MODEL="$(tr -d '\0' < "$MODEL_FILE" 2>/dev/null || true)"
case "$MODEL" in
  "Raspberry Pi 3 Model B"*|"Raspberry Pi 3 Model A Plus"*|"Raspberry Pi 4 Model B"*) ;;
  "") refuse "cannot read the board model from $MODEL_FILE" ;;
  *) refuse "this board ($MODEL) is not supported by Aurora68 yet; supported: Raspberry Pi 3 Model B, B+ and A+, and Raspberry Pi 4 Model B" ;;
esac

log "script start on: $MODEL"

for f in "$DIR/kernel8.img" "$DIR/cmdline.txt" "$DIR/aurora68.cpio" "$BOOT/tryboot.txt"; do
  [ -f "$f" ] || refuse "missing $f (run provision.sh --aurora68-card <folder>)"
done
ls "$DIR"/*.dtb >/dev/null 2>&1 || refuse "no .dtb in $DIR (provision.sh copies the board's own)"

# The Pi's Wi-Fi network goes into Aurora68's cmdline.txt before every restart, so the bare-metal Lisa joins the
# same network (system/aurora68-wifi-sync, installed with a sudoers entry by provision.sh --aurora68-card). A
# failure is logged and the restart goes on: Aurora68 then starts with whatever network its cmdline.txt had.
WIFI_SYNC="${AURORA68_WIFI_SYNC:-/usr/local/sbin/aurora68-wifi-sync}"
if [ -x "$WIFI_SYNC" ]; then
  read -r -a WIFI_SUDO <<< "${AURORA68_SUDO-sudo -n}"
  out="$(${WIFI_SUDO[@]+"${WIFI_SUDO[@]}"} "$WIFI_SYNC" 2>&1)"; code=$?
  log "wifi: ${out:-no answer (exit $code)}"
else
  log "wifi: $WIFI_SYNC is not installed: Aurora68 keeps the network its cmdline.txt has"
fi

# The restart: through system/aurora68-restart (root's: systemd 257's systemctl writes the reboot parameter file
# itself, and an ordinary user is refused), else, where that is not installed, systemctl as this user (older systemd
# asks logind, and polkit decides).
RESTART_HELPER="${AURORA68_RESTART_HELPER:-/usr/local/sbin/aurora68-restart}"
if [ -n "${AURORA68_REBOOT_CMD:-}" ]; then
  read -r -a REBOOT_CMD <<< "$AURORA68_REBOOT_CMD"
elif [ -x "$RESTART_HELPER" ]; then
  read -r -a REBOOT_SUDO <<< "${AURORA68_SUDO-sudo -n}"
  REBOOT_CMD=(${REBOOT_SUDO[@]+"${REBOOT_SUDO[@]}"} "$RESTART_HELPER")
else
  REBOOT_CMD=(systemctl reboot --reboot-argument="0 tryboot")
fi

sync
log "restarting into Aurora68: ${REBOOT_CMD[*]}"
if ! restart_out="$("${REBOOT_CMD[@]}" 2>&1)"; then
  refuse "the restart command failed: ${REBOOT_CMD[*]}: ${restart_out:-no message}"
fi
log "restart queued"
exit 0
