#!/usr/bin/env bash
# aurora68-install.sh - puts Aurora68's bare-metal Lisa mode on a Raspberry Pi OS
# boot partition so the picker's AURORA68 card can restart the Pi into it.
# provision.sh runs this for its --aurora68-card flag (check first, at the start
# of the run; install at step 11.5). It can also be run on its own:
#
#   scripts/aurora68-install.sh check   DIR   # board and folder look right?
#   scripts/aurora68-install.sh install DIR   # do it (safe to re-run)
#
# DIR is the folder Aurora68's tools/lisa/mkcard.sh made, or an unpacked release.
#
# HOW IT WORKS. Aurora68 is not an emulator on top of Linux: it is a whole
# kernel the Pi's firmware starts instead of Linux, for ONE boot, when the
# picker's card restarts the Pi with "0 tryboot" (aurora68-boot.sh).
#   /boot/firmware/aurora68/   its kernel8.img, cmdline.txt, aurora68.cpio, a
#                              copy of this board's DTB, the read-mes, licences
#   /boot/firmware/tryboot.txt Aurora68's config.txt plus os_prefix=aurora68/;
#                              the firmware reads it instead of config.txt for
#                              that one boot. The ordinary config.txt is never
#                              touched, so any other restart or a power cycle
#                              comes back to Linux.
#   /boot/firmware/            its data (the Lisa ROMs, the ProFile, clock
#                              files): Aurora68's card code only looks in the
#                              ROOT of the first FAT partition. None of its
#                              names clash with Raspberry Pi OS's.
#
# NEVER run Aurora68's get-firmware.sh here and never copy the card folder's
# own firmware files: that would replace the firmware Linux boots with. This
# script copies none of them.
#
# NOT YET CONFIRMED ON A PI (2026-12-16): that a Pi 3 honours "0 tryboot" and
# that os_prefix covers cmdline.txt, the initramfs and the DTB (the plan's
# Step 0). If Step 0 shows it does not, this layout changes.
#
# THE WI-FI. Aurora68 joins the network its cmdline.txt names, and drives the chip with firmware it reads
# from /boot/firmware/wifi-firmware/. Two things are installed for that: the chip's firmware, the exact files
# Aurora68 pins (checked by SHA-256; see below), and
# system/aurora68-wifi-sync in /usr/local/sbin with a sudoers entry for that one command, which
# aurora68-boot.sh runs before every restart to hand the Pi's Wi-Fi network over (see that file); and
# system/aurora68-restart, the one-shot restart itself, in the same place with its own sudoers entry.
#
# Overrides for tests: AURORA68_BOOT (default /boot/firmware), AURORA68_MODEL_FILE
# (default /proc/device-tree/model), SUDO (default sudo; empty to run unprivileged),
# AURORA68_SBIN (/usr/local/sbin), AURORA68_SUDOERS_DIR (/etc/sudoers.d), AURORA68_USER (the user who
# may run the helper; default the one who ran sudo), AURORA68_FIRMWARE_DIR (/lib/firmware),
# AURORA68_SKIP_VISUDO (do not check the sudoers file with visudo), AURORA68_FW_SUMS (a file of "sha256 name" lines
# in place of the pinned ones).
set -euo pipefail

BOOT="${AURORA68_BOOT:-/boot/firmware}"
MODEL_FILE="${AURORA68_MODEL_FILE:-/proc/device-tree/model}"
SUDO="${SUDO-sudo}"
A_DIR="$BOOT/aurora68"
HERE="$(cd "$(dirname "$0")" && pwd)"
SBIN="${AURORA68_SBIN:-/usr/local/sbin}"
SUDOERS_DIR="${AURORA68_SUDOERS_DIR:-/etc/sudoers.d}"
FWDIR="${AURORA68_FIRMWARE_DIR:-/lib/firmware}"

skip() { echo "    already done, skipping: $*"; }
die() { echo "aurora68-install: $*" >&2; exit 1; }

[ $# -eq 2 ] || die "usage: $0 check|install DIR"
MODE="$1"; CARD="$2"
case "$MODE" in check|install) ;; *) die "usage: $0 check|install DIR" ;; esac

# Boards Aurora68's Lisa mode runs on, each with its own device tree file. The Pi 4B needs the kernel of
# Aurora68's `pi4` branch (its USB and its card reader; an older kernel starts and cannot read either). The
# Pi 400 and the CM4 have the same chips and are not tried; the Pi 5 has no Aurora68 support.
MODEL="$(tr -d '\0' < "$MODEL_FILE" 2>/dev/null || true)"
case "$MODEL" in
  "Raspberry Pi 3 Model B Plus"*) DTB=bcm2710-rpi-3-b-plus.dtb; FWCHIP=43455; FWBOARD=raspberrypi,3-model-b-plus ;;
  "Raspberry Pi 3 Model A Plus"*) DTB=bcm2710-rpi-3-a-plus.dtb; FWCHIP=43455; FWBOARD=raspberrypi,3-model-a-plus ;;
  "Raspberry Pi 3 Model B"*) DTB=bcm2710-rpi-3-b.dtb; FWCHIP=43430; FWBOARD=raspberrypi,3-model-b ;;
  "Raspberry Pi 4 Model B"*) DTB=bcm2711-rpi-4-b.dtb; FWCHIP=43455; FWBOARD=raspberrypi,4-model-b ;;
  *) die "this board (${MODEL:-unknown}) is not supported by Aurora68 yet. Supported: Raspberry Pi 3 Model B, B+ and A+, and Raspberry Pi 4 Model B. Run again without --aurora68-card." ;;
esac

for f in kernel8.img cmdline.txt config.txt aurora68.cpio; do
  [ -f "$CARD/$f" ] || die "$CARD/$f not found. Give the folder Aurora68's tools/lisa/mkcard.sh made."
done
for f in config.txt cmdline.txt "$DTB"; do
  [ -f "$BOOT/$f" ] || die "$BOOT/$f not found, so this is not a Raspberry Pi OS boot partition."
done

if [ "$MODE" = check ]; then
  echo "    Aurora68: $MODEL is supported; $CARD looks complete."
  exit 0
fi

$SUDO mkdir -p "$A_DIR/backup"

# A copy of the two files a bad write to this partition could damage, taken once.
for f in config.txt cmdline.txt; do
  if $SUDO test -f "$A_DIR/backup/$f"; then skip "backup of $f"; else $SUDO cp "$BOOT/$f" "$A_DIR/backup/$f"; fi
done

copy_if_different() {  # copy_if_different <src> <dest>
  if $SUDO test -f "$2" && $SUDO cmp -s "$1" "$2"; then skip "$(basename "$2") (unchanged)"; else $SUDO cp "$1" "$2"; fi
}
copy_if_different "$CARD/kernel8.img" "$A_DIR/kernel8.img"
copy_if_different "$CARD/aurora68.cpio" "$A_DIR/aurora68.cpio"
copy_if_different "$BOOT/$DTB" "$A_DIR/$DTB"
for f in READ-ME-FIRST.txt READ-MORE-MEMORY-FIRST.txt; do
  if [ -f "$CARD/$f" ]; then copy_if_different "$CARD/$f" "$A_DIR/$f"; fi
done
if [ -d "$CARD/LICENSES" ]; then
  $SUDO mkdir -p "$A_DIR/LICENSES"
  for f in "$CARD"/LICENSES/*; do [ -e "$f" ] || continue; copy_if_different "$f" "$A_DIR/LICENSES/$(basename "$f")"; done
fi

# cmdline.txt is copied only the first time, so edits made to it later survive a
# re-run. lisa.off=restart makes Aurora68 restart the Pi back into Linux when
# Lisa OS turns itself off (an option added in Aurora68's lisa-linux-return work;
# until a kernel with it is on the card the word is simply not used).
if $SUDO test -f "$A_DIR/cmdline.txt"; then skip "aurora68/cmdline.txt (kept as it is)"; else $SUDO cp "$CARD/cmdline.txt" "$A_DIR/cmdline.txt"; fi
if $SUDO grep -q 'lisa.off=' "$A_DIR/cmdline.txt"; then
  skip "lisa.off= (already in aurora68/cmdline.txt)"
else
  $SUDO sed -i.bak '1s/[[:space:]]*$/ lisa.off=restart/' "$A_DIR/cmdline.txt"
  $SUDO rm -f "$A_DIR/cmdline.txt.bak"
fi

# The empty ProFile goes in the root only if there is none there already.
if [ -f "$CARD/lisa-profile.dc42" ]; then
  if $SUDO test -e "$BOOT/lisa-profile.dc42"; then skip "lisa-profile.dc42 (one is there already)"; else $SUDO cp "$CARD/lisa-profile.dc42" "$BOOT/lisa-profile.dc42"; fi
fi

# tryboot.txt: the card folder's config.txt plus os_prefix=aurora68/. A
# tryboot.txt this script did not write is left alone.
TRYBOOT="$BOOT/tryboot.txt"
TMP="$(mktemp)"
trap 'rm -f "$TMP"' EXIT
{ echo "# written by aurora68-install.sh: Aurora68's config.txt, read for one boot only"
  echo "os_prefix=aurora68/"
  cat "$CARD/config.txt"; } > "$TMP"
if $SUDO test -f "$TRYBOOT" && ! $SUDO grep -q '^# written by aurora68-install.sh' "$TRYBOOT"; then
  echo "    $TRYBOOT exists and was not written by this script; leaving it alone." >&2
  echo "    Add os_prefix=aurora68/ and Aurora68's config.txt lines to it yourself, or move it aside and re-run." >&2
elif $SUDO test -f "$TRYBOOT" && $SUDO cmp -s "$TMP" "$TRYBOOT"; then
  skip "tryboot.txt (unchanged)"
else
  $SUDO cp "$TMP" "$TRYBOOT"
fi

# The Wi-Fi chip's firmware, where the kernel looks for it (wifi-firmware/ in the root of the first partition).
#
# It must be the exact files Aurora68 pins (its tools/get-firmware.sh: Cypress 7.45.241 from the bullseye branch of
# RPi-Distro/firmware-nonfree). Aurora68 joins a WPA2 network with the chip firmware's own WPA handler, and the
# newer 7.45.265 that Raspberry Pi OS trixie ships has none: the chip then scans and picks the network and never
# joins ("this firmware has no WPA supplicant", seen on a Pi 4 on 2026-12-18). So every file is checked against
# the SHA-256 Aurora68 pins, and a file that does not match is not copied. The source, in order: the card
# folder's own wifi-firmware/ (run Aurora68's get-firmware.sh in that folder, never on the Linux boot partition:
# it fetches Raspberry Pi boot files too, which this script does not copy), then Linux's /lib/firmware (an
# older Raspberry Pi OS ships the pinned version).
FW_SUMS_DEFAULT='0717f8e798f3962230e76e9d840385ba127a38d31d6a55acd5c97cf53e4acc9d cyfmac43430-sdio.bin
3376b9c9b32d16bf762e21c7fafb665365070ae240d092498d0d1987c22022aa cyfmac43430-sdio.clm_blob
fc3949a4c32f07c18308e7e145c7615be314158e7d714a80e04e4791f16495f9 brcmfmac43430-sdio.txt
8868b5420be1191355d62690da4d96d14d30c1b3899d02fd15e9d664596650f9 cyfmac43455-sdio-standard.bin
9823842cae9fb9a5dd1e5fb31f595516ec7deee341354bef30bb3026eee29cc1 cyfmac43455-sdio.clm_blob
ca709be81a78bdb6932936374f39943acbd7af07fae6151011127599a3ce9e3d brcmfmac43455-sdio.txt'
if [ -n "${AURORA68_FW_SUMS:-}" ]; then FW_SUMS="$(cat "$AURORA68_FW_SUMS")"; else FW_SUMS="$FW_SUMS_DEFAULT"; fi
sha256_of() { if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d' ' -f1; else shasum -a 256 "$1" | cut -d' ' -f1; fi; }
$SUDO mkdir -p "$BOOT/wifi-firmware"
FW_BAD=0
fw_copy() {  # fw_copy <destination name> <candidate paths under the Linux firmware folder>...
  dest="$1"; shift
  want="$(printf '%s\n' "$FW_SUMS" | awk -v n="$dest" '$2==n{print $1}')"
  use=""; mismatched=""
  for src in "$CARD/wifi-firmware/$dest" $(for c in "$@"; do echo "$FWDIR/$c"; done); do
    [ -e "$src" ] || continue
    if [ -z "$want" ] || [ "$(sha256_of "$src")" = "$want" ]; then use="$src"; break; fi
    mismatched="$mismatched $src"
  done
  if [ -n "$use" ]; then
    if $SUDO test -f "$BOOT/wifi-firmware/$dest" && $SUDO cmp -s "$use" "$BOOT/wifi-firmware/$dest"; then
      skip "wifi-firmware/$dest (unchanged)"
    else
      $SUDO cp -L "$use" "$BOOT/wifi-firmware/$dest"
    fi
  else
    FW_BAD=1
    if [ -n "$mismatched" ]; then
      echo "    $dest: not the file Aurora68 needs (checksum differs):$mismatched" >&2
    else
      echo "    $dest: not found in $CARD/wifi-firmware or $FWDIR" >&2
    fi
  fi
}
case "$FWCHIP" in
  43455)
    fw_copy cyfmac43455-sdio-standard.bin cypress/cyfmac43455-sdio-standard.bin cypress/cyfmac43455-sdio.bin brcm/brcmfmac43455-sdio.bin
    fw_copy cyfmac43455-sdio.clm_blob cypress/cyfmac43455-sdio.clm_blob brcm/brcmfmac43455-sdio.clm_blob
    fw_copy brcmfmac43455-sdio.txt "brcm/brcmfmac43455-sdio.$FWBOARD.txt" brcm/brcmfmac43455-sdio.txt ;;
  43430)
    fw_copy cyfmac43430-sdio.bin cypress/cyfmac43430-sdio.bin brcm/brcmfmac43430-sdio.bin
    fw_copy cyfmac43430-sdio.clm_blob cypress/cyfmac43430-sdio.clm_blob brcm/brcmfmac43430-sdio.clm_blob
    fw_copy brcmfmac43430-sdio.txt "brcm/brcmfmac43430-sdio.$FWBOARD.txt" brcm/brcmfmac43430-sdio.txt ;;
esac
if [ "$FW_BAD" = 1 ]; then
  echo "    Aurora68's Wi-Fi will not join a network without those files. In the card folder run: sh get-firmware.sh" >&2
  echo "    (it checks each file against Aurora68's pinned checksums), then run this again. Everything else is installed." >&2
fi

# The two root helpers, and a sudoers entry for each by name, for the user who runs the picker:
# aurora68-wifi-sync (hands the Pi's Wi-Fi network over) and aurora68-restart (the one-shot restart: systemd 257's
# systemctl writes the reboot parameter file itself, so an ordinary user cannot do it).
HELPERS="aurora68-wifi-sync aurora68-restart"
HELPER_DIR="$HERE/../software/lisa-pi-launcher/system"
WUSER="${AURORA68_USER:-${SUDO_USER:-$(id -un)}}"
SUDOERS_TMP="$(mktemp)"
trap 'rm -f "$TMP" "$SUDOERS_TMP"' EXIT
printf '# written by aurora68-install.sh: the picker (user %s) may run these two helpers, and nothing else\n' "$WUSER" > "$SUDOERS_TMP"
HELPERS_OK=1
for h in $HELPERS; do
  if [ ! -f "$HELPER_DIR/$h" ]; then
    echo "    $HELPER_DIR/$h not found: Aurora68's $h is not installed" >&2
    HELPERS_OK=0
    continue
  fi
  $SUDO mkdir -p "$SBIN"
  if $SUDO test -f "$SBIN/$h" && $SUDO cmp -s "$HELPER_DIR/$h" "$SBIN/$h"; then
    skip "$SBIN/$h (unchanged)"
  else
    $SUDO cp "$HELPER_DIR/$h" "$SBIN/$h"
  fi
  $SUDO chmod 0755 "$SBIN/$h"
  if [ -n "$SUDO" ] || [ "$(id -u)" = 0 ]; then $SUDO chown root:root "$SBIN/$h"; fi
  printf '%s ALL=(root) NOPASSWD: %s/%s\n' "$WUSER" "$SBIN" "$h" >> "$SUDOERS_TMP"
done
if [ "$HELPERS_OK" = 1 ]; then
  if [ -z "${AURORA68_SKIP_VISUDO:-}" ] && command -v visudo >/dev/null 2>&1 && ! visudo -cf "$SUDOERS_TMP" >/dev/null 2>&1; then
    echo "    the sudoers entry for $WUSER did not pass visudo: the helpers are not usable by the picker" >&2
  elif $SUDO test -f "$SUDOERS_DIR/lisa-aurora68-wifi" && $SUDO cmp -s "$SUDOERS_TMP" "$SUDOERS_DIR/lisa-aurora68-wifi"; then
    skip "sudoers entry (unchanged)"
  else
    $SUDO mkdir -p "$SUDOERS_DIR"
    $SUDO cp "$SUDOERS_TMP" "$SUDOERS_DIR/lisa-aurora68-wifi"
    $SUDO chmod 0440 "$SUDOERS_DIR/lisa-aurora68-wifi"
    if [ -n "$SUDO" ] || [ "$(id -u)" = 0 ]; then $SUDO chown root:root "$SUDOERS_DIR/lisa-aurora68-wifi"; fi
  fi
fi
sync
echo "    Aurora68 is installed. The picker shows its AURORA68 card after the next launcher start (reboot)."
