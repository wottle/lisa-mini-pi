#!/usr/bin/env bash
# provision.sh - Automates the Lisa Mini Pi software setup on a fresh
# Raspberry Pi OS (64-bit, "trixie") install.
#
# WHAT THIS SCRIPT DOES: installs/builds every emulator, the kiosk
# launcher, the GPIO power-button/LED plumbing, systemd units, the
# polkit rule, and (optionally) the boot splash - everything currently
# spread across docs/software-setup.md and software/lisa-pi-launcher/
# SETUP.md, automated into one idempotent pass.
#
# WHAT THIS SCRIPT DELIBERATELY DOES NOT DO: place any ROM or OS disk
# image. Every one of those is copyrighted and this project has never
# redistributed them - see "not redistributed here" throughout the docs
# above. You must legally source your own and drop them into the paths
# this script prints at the end. This is also why there is no
# "pre-packaged SD card image" for this project: an image with those
# assets baked in would be a real copyright problem, not just a style
# choice.
#
# USAGE: read this script before running it, like any script that
# invokes sudo. It's meant to be run interactively by you, on the Pi
# itself, over SSH or at the console - not by an automated agent.
#
#   ./provision.sh                 # install everything (Lisa, Basilisk
#                                   # II, Mini vMac, Previous, LinApple)
#   ./provision.sh --skip-next --skip-apple2
#                                   # skip Previous/LinApple - the
#                                   # project's own Pi 3B doesn't have
#                                   # the RAM/performance headroom for
#                                   # them (see docs/software-setup.md's
#                                   # Pi 3B note); this script warns and
#                                   # suggests this automatically on a
#                                   # <1.5GB-RAM machine, but never decides
#                                   # for you.
#   ./provision.sh --skip-gs        # skip GSplus (Apple IIgs)
#   ./provision.sh --skip-lisaem    # skip LisaEm and the wxWidgets build it
#                                   # needs (the slowest step by far), e.g. on
#                                   # a Pi whose Lisa is Aurora68
#   ./provision.sh --skip-minivmac  # skip Mini vMac (Mac OS 6)
#                                   # The picker hides the tile of whatever
#                                   # is not installed. Basilisk II (Mac OS 7)
#                                   # is always installed.
#   ./provision.sh --skip-boot-splash
#                                   # skip the custom boot splash/rainbow
#                                   # screen changes (cosmetic only)
#   ./provision.sh --skip-audio     # don't write /etc/asound.conf (the
#                                   # HDMI audio default, step 10.5). Use
#                                   # this if your audio isn't the LCD
#                                   # controller board's HDMI output.
#                                   # HDMI_AUDIO_CARD=vc4hdmi0 overrides the
#                                   # card chosen from the connected port.
#
#   ./provision.sh --aurora68-card DIR
#                                   # also set up Aurora68's bare-metal Lisa
#                                   # mode (step 11.5): DIR is the folder that
#                                   # Aurora68's tools/lisa/mkcard.sh made (or
#                                   # an unpacked release zip). Adds the
#                                   # picker's AURORA68 card. Pi 3 and Pi 4B (the
#                                   # Pi 4 needs Aurora68's pi4 kernel; no Pi 400,
#                                   # CM4 or Pi 5). Without the flag
#                                   # nothing about Aurora68 is touched. See
#                                   # docs/software-setup.md section 11.
#
# Safe to re-run: every step checks for existing work first and skips
# it, so an interrupted run (or a deliberate second pass after fixing
# something) doesn't redo completed steps or duplicate config.
#
# LisaEm comes from the pi-fuji-media branch: the Pi fixes (1024x768 fill
# mode, signed-char fix, kiosk options) plus the emulated FujiNet serial
# port and its M: media device, which Lisa Store uses to browse the
# catalog and mount disk images. The FujiNet's web fetches run the curl
# command (installed in step 1), so wx needs no web-request support. An existing ~/lisaem-fixes-src is left alone; see
# docs/lisa-store-setup.md to switch an older install over.
#
# LisaEm's floppy and power-switch sounds use wxSound, which only has an
# audio backend if wxWidgets is built with SDL (--with-sdl, needs
# libsdl1.2-dev from step 1). Without it wxSound falls back to /dev/dsp,
# which does not exist on this OS, and LisaEm is silent. An existing wx or
# LisaEm built without SDL is rebuilt (slow: wx takes a long while on a Pi).
#
# Version pins (wxWidgets 3.2.1, Previous 4.4-0wmlive1, LinApple
# v3.0-beta-3) match what docs/software-setup.md documents as
# known-working as of 2026-09-25 - like the docs themselves, these will
# go stale as newer releases ship. Check docs/software-setup.md §6-7 for
# current download URLs if a step 404s.
set -euo pipefail

SKIP_LISAEM=0
SKIP_MINIVMAC=0
SKIP_NEXT=0
SKIP_APPLE2=0
SKIP_BOOT_SPLASH=0
SKIP_GS=0
SKIP_AUDIO=0
AURORA68_CARD=""
while [ $# -gt 0 ]; do
  arg="$1"; shift
  case "$arg" in
    --skip-lisaem) SKIP_LISAEM=1 ;;
    --skip-minivmac) SKIP_MINIVMAC=1 ;;
    --skip-next) SKIP_NEXT=1 ;;
    --skip-apple2) SKIP_APPLE2=1 ;;
    --skip-boot-splash) SKIP_BOOT_SPLASH=1 ;;
    --skip-gs) SKIP_GS=1 ;;
    --skip-audio) SKIP_AUDIO=1 ;;
    --aurora68-card)
      [ $# -gt 0 ] || { echo "--aurora68-card needs a folder (see --help)" >&2; exit 1; }
      AURORA68_CARD="$1"; shift ;;
    --aurora68-card=*) AURORA68_CARD="${arg#*=}" ;;
    -h|--help)
      grep '^#' "$0" | sed 's/^#//'
      exit 0
      ;;
    *)
      echo "Unknown argument: $arg (see --help)" >&2
      exit 1
      ;;
  esac
done

step() { echo; echo "==> $*"; }
skip() { echo "    already done, skipping: $*"; }

if [ "$(id -u)" -eq 0 ]; then
  echo "Run this as your normal user, not root - it calls sudo itself where needed." >&2
  exit 1
fi

# Aurora68 (step 11.5) is checked now, before anything is installed, so that a
# wrong board or folder stops the run at the start rather than at the end.
# The work itself is in aurora68-install.sh (so it can be tested on its own).
AURORA68_INSTALL="$(cd "$(dirname "$0")" && pwd)/aurora68-install.sh"
if [ -n "$AURORA68_CARD" ]; then
  "$AURORA68_INSTALL" check "$AURORA68_CARD" || exit 1
fi

TOTAL_RAM_KB="$(awk '/MemTotal/ {print $2}' /proc/meminfo 2>/dev/null || echo 0)"
if [ "$TOTAL_RAM_KB" -gt 0 ] && [ "$TOTAL_RAM_KB" -lt 1572864 ] && { [ "$SKIP_NEXT" -eq 0 ] || [ "$SKIP_APPLE2" -eq 0 ]; }; then
  echo
  echo "This machine has under 1.5GB RAM (Pi 3B territory). The project's own"
  echo "Pi 3B doesn't get Previous/LinApple installed - not enough headroom"
  echo "on top of LisaEm/Basilisk II/Mini vMac (see docs/software-setup.md's"
  echo "Pi 3B note). Consider re-running with --skip-next --skip-apple2."
  read -rp "Install what you chose anyway? [y/N] " REPLY
  [ "$REPLY" = "y" ] || [ "$REPLY" = "Y" ] || exit 1
fi

# ---------------------------------------------------------------------
step "1. Base packages"
# ---------------------------------------------------------------------
sudo apt update
sudo apt install -y \
  git build-essential curl \
  python3-pip python3-venv python3-pygame python3-pil \
  basilisk2 \
  openbox xserver-xorg xinit x11-xserver-utils libx11-dev x11-utils \
  gpiod xdotool xterm wmctrl xbindkeys
if [ "$SKIP_LISAEM" -eq 0 ]; then
  sudo apt install -y libgtk-3-dev libsdl1.2-dev   # only wxWidgets (LisaEm) is built with these
fi

# ---------------------------------------------------------------------
step "2. GPIO pin state (LED off, button input with pull-down)"
# ---------------------------------------------------------------------
pinctrl set 18 op dl
pinctrl set 17 ip pd

# ---------------------------------------------------------------------
if [ "$SKIP_LISAEM" -eq 0 ]; then
step "3. wxWidgets 3.2.1 (GTK), needed by LisaEm"
# ---------------------------------------------------------------------
# The upstream LisaEm project's own scripts/build-wx3.2.1-gtk.sh, adapted
# for a single fixed version/target rather than its multi-version loop -
# this project's SETUP.md had never actually captured this before.
WX_PREFIX=/usr/local/wx3.2.1-gtk
# True when the installed wx was configured with SDL (wxSound's audio backend).
wx_has_sdl() { grep -qs 'define wxUSE_LIBSDL 1' "$WX_PREFIX"/lib/wx/include/*/wx/setup.h; }
if [ -x "$WX_PREFIX/bin/wx-config" ] && wx_has_sdl; then
  skip "wxWidgets 3.2.1 with SDL (found $WX_PREFIX/bin/wx-config)"
else
  if [ -x "$WX_PREFIX/bin/wx-config" ]; then
    echo "    installed wxWidgets was built without SDL (LisaEm would be silent):"
    echo "    rebuilding it with --with-sdl. This takes a while."
  fi
  mkdir -p ~/wx-build
  cd ~/wx-build
  if [ ! -d wxWidgets-3.2.1 ]; then
    curl -L https://github.com/wxWidgets/wxWidgets/releases/download/v3.2.1/wxWidgets-3.2.1.tar.bz2 \
      -o wxWidgets-3.2.1.tar.bz2
    tar xjf wxWidgets-3.2.1.tar.bz2
  fi
  cd wxWidgets-3.2.1
  rm -rf build-gtk
  mkdir build-gtk
  cd build-gtk
  CFLAGS="-fPIC" CXXFLAGS="-fPIC" ../configure \
    --with-gtk --enable-unicode --disable-debug --disable-shared \
    --without-expat --disable-richtext \
    --with-libpng=builtin --with-libjpeg=builtin --with-libtiff=builtin --with-libxpm=builtin \
    --with-sdl \
    --prefix="$WX_PREFIX"
  make -j"$(nproc)"
  sudo make install
fi
export PATH="$WX_PREFIX/bin:$PATH"
else
  step "3. wxWidgets - skipped (--skip-lisaem)"
fi

# ---------------------------------------------------------------------
if [ "$SKIP_LISAEM" -eq 0 ]; then
step "4. LisaEm (wottle/lisaem, pi-fuji-media branch)"
# ---------------------------------------------------------------------
LISAEM_DIR=~/lisaem-fixes-src
if [ -x "$LISAEM_DIR/bin/lisaem" ] && ldd "$LISAEM_DIR/bin/lisaem" 2>/dev/null | grep -q libSDL2; then
  skip "LisaEm with SDL audio (found $LISAEM_DIR/bin/lisaem)"
else
  if [ -x "$LISAEM_DIR/bin/lisaem" ]; then
    echo "    existing LisaEm does not link SDL (silent); rebuilding against the SDL wxWidgets."
  fi
  if [ ! -d "$LISAEM_DIR" ]; then
    git clone --branch pi-fuji-media https://github.com/wottle/lisaem.git "$LISAEM_DIR"
  fi
  ( cd "$LISAEM_DIR" && PATH="$WX_PREFIX/bin:$PATH" ./build.sh clean build )
fi
else
  step "4. LisaEm - skipped (--skip-lisaem)"
fi

# ---------------------------------------------------------------------
if [ "$SKIP_MINIVMAC" -eq 0 ]; then
step "5. Mini vMac (erichelgeson/minivmac fork)"
# ---------------------------------------------------------------------
MINIVMAC_SRC=~/minivmac-erich
MINIVMAC_FINAL=~/minivmac-final
if [ -x "$MINIVMAC_FINAL/minivmac" ]; then
  skip "Mini vMac (found $MINIVMAC_FINAL/minivmac)"
else
  if [ ! -d "$MINIVMAC_SRC" ]; then
    git clone https://github.com/erichelgeson/minivmac.git "$MINIVMAC_SRC"
  fi
  (
    cd "$MINIVMAC_SRC"
    gcc -o setup_t setup/tool.c
    ./setup_t -t xgen -cpu x64 -m II -ndp 1 -fullscreen 1 \
      -hres 512 -vres 342 -mf 2 -magnify 1 > setup.sh
    bash setup.sh
    mkdir -p bld
    # this fork's generated Makefile is missing include paths - see
    # SETUP.md §5 for why.
    sed -i 's/mk_COptions = -c$/mk_COptions = -c -g -Icfg\/ -Isrc\//' Makefile
    make
  )
  mkdir -p "$MINIVMAC_FINAL"
  cp "$MINIVMAC_SRC/minivmac" "$MINIVMAC_FINAL/minivmac"
fi
else
  step "5. Mini vMac - skipped (--skip-minivmac)"
fi

# ---------------------------------------------------------------------
if [ "$SKIP_NEXT" -eq 0 ]; then
step "6. Previous (NeXT emulator)"
# ---------------------------------------------------------------------
if dpkg -s previous >/dev/null 2>&1; then
  skip "Previous (dpkg already has it installed)"
else
  TMP_DEB=/tmp/previous_arm64.deb
  curl -L -o "$TMP_DEB" http://previous.nextcommunity.net/release/previous_4.4-0wmlive1_arm64.deb
  sudo apt-get install -y "$TMP_DEB"
fi
else
  step "6. Previous (NeXT emulator) - skipped (--skip-next)"
fi

# ---------------------------------------------------------------------
if [ "$SKIP_APPLE2" -eq 0 ]; then
step "7. LinApple (Apple II emulator) + Total Replay"
# ---------------------------------------------------------------------
if dpkg -s linapple >/dev/null 2>&1; then
  skip "LinApple (dpkg already has it installed)"
else
  TMP_DEB=/tmp/linapple_arm64.deb
  curl -L -o "$TMP_DEB" \
    https://github.com/linappleii/linapple/releases/download/v3.0-beta-3/linapple-v3.0-beta-3-linux-arm64.deb
  sudo apt-get install -y "$TMP_DEB"
fi

# Two real packaging bugs in this beta's arm64 .deb on Debian trixie -
# see docs/software-setup.md §7 for the full explanation of each.
sudo apt-get install -y libsdl3-image0
LIBZIP_SO="$(find /usr/lib -maxdepth 2 -name 'libzip.so.5.*' 2>/dev/null | sort -V | tail -1)"
if [ -n "$LIBZIP_SO" ] && [ ! -e /usr/lib/aarch64-linux-gnu/libzip.so.4 ]; then
  sudo ln -sf "$LIBZIP_SO" /usr/lib/aarch64-linux-gnu/libzip.so.4
  sudo ldconfig
fi
if command -v linapple >/dev/null 2>&1 && ldd "$(command -v linapple)" | grep -q "not found"; then
  echo "WARNING: linapple still has unresolved libraries - check manually:" >&2
  ldd "$(command -v linapple)" | grep "not found" >&2
fi

TOTAL_REPLAY=~/TotalReplay_v6.1.hdv
if [ -f "$TOTAL_REPLAY" ]; then
  skip "Total Replay disk image (found $TOTAL_REPLAY)"
else
  curl -L -o "$TOTAL_REPLAY" "https://archive.org/download/TotalReplay/Total%20Replay%20v6.1.hdv"
fi
else
  step "7. LinApple (Apple II emulator) - skipped (--skip-apple2)"
fi

# ---------------------------------------------------------------------
if [ "$SKIP_GS" -eq 0 ]; then
step "7.5. GSplus (Apple IIgs emulator)"
# ---------------------------------------------------------------------
# GSplus is a KEGS-based IIgs emulator (GPL-3.0). The project publishes an
# official Linux arm64 build; it needs only the system SDL3 (Debian 13 ships
# it). Pinned to one release and checked against its SHA-256, so a changed
# download is refused. See docs/software-setup.md section 7.5.
GSPLUS_VERSION=1.38.0
GSPLUS_SHA256=497dc858590c9b3c805e33bd0808491f18f5f8f1446f4b2ab0affc21669e0c58
GSPLUS_URL="https://github.com/digarok/gsplus/releases/download/v${GSPLUS_VERSION}/GSplus-${GSPLUS_VERSION}-Linux-aarch64.tar.gz"
GSPLUS_DIR=~/gsplus
sudo apt-get install -y libsdl3-0
if [ -x "$GSPLUS_DIR/gsplus" ]; then
  skip "GSplus (found $GSPLUS_DIR/gsplus)"
else
  mkdir -p "$GSPLUS_DIR"
  TMP_TGZ="$(mktemp --suffix=.tar.gz)"
  curl -fL -o "$TMP_TGZ" "$GSPLUS_URL"
  if ! echo "$GSPLUS_SHA256  $TMP_TGZ" | sha256sum -c - >/dev/null 2>&1; then
    echo "error: the GSplus download does not match the pinned checksum; not installing it." >&2
    echo "       (expected $GSPLUS_SHA256 for v$GSPLUS_VERSION; see docs/software-setup.md section 7.5)" >&2
    rm -f "$TMP_TGZ"
    exit 1
  fi
  tar xzf "$TMP_TGZ" -C "$GSPLUS_DIR"
  rm -f "$TMP_TGZ"
fi
# Display settings only. The ROM and disk are passed from config.json, so the
# startup check can verify they exist. GSplus rewrites this file as you
# change settings in its F4 menu. Left alone if it already exists.
if [ -f "$GSPLUS_DIR/config.kegs" ]; then
  skip "GSplus config (found $GSPLUS_DIR/config.kegs)"
else
  printf '%s\n' "fullscreen = 1" "g_status_enable = 0" > "$GSPLUS_DIR/config.kegs"
fi
else
  step "7.5. GSplus (Apple IIgs emulator) - skipped (--skip-gs)"
fi

# ---------------------------------------------------------------------
step "8. The kiosk launcher itself"
# ---------------------------------------------------------------------
LAUNCHER_REPO=~/lisa-mini-pi
if [ -d "$LAUNCHER_REPO/.git" ]; then
  skip "launcher repo (found $LAUNCHER_REPO)"
else
  git clone https://github.com/wottle/lisa-mini-pi.git "$LAUNCHER_REPO"
fi
LAUNCHER_DIR="$LAUNCHER_REPO/software/lisa-pi-launcher"
# gen_icons.py is NOT run here (2026-09-27): it unconditionally
# overwrites icons/{lisa,macintosh,next,apple2}.png with basic
# procedurally-drawn placeholders, clobbering the real committed icon art
# every time it runs - confirmed destructive on a fresh clone. Its other
# output (the boot-diagnostic icons) is for a feature (boot_diag.py) the
# 2026-09-25 "CHOOSE YOUR ADVENTURE" redesign no longer uses at all. Only
# run it by hand if you're intentionally regenerating placeholder art.

# ---------------------------------------------------------------------
step "8.5. Emulator config templates (LisaEm, Basilisk II, Previous)"
# ---------------------------------------------------------------------
# Pre-seeds each emulator's own config file with the settings this kiosk
# needs (skinless fullscreen, correct boot device, no startup dialogs) -
# confirmed on real hardware (2026-09-27) that this replaces the old
# "launch once to create a default config - it'll show a ROM-missing
# warning or a first-run dialog - then edit it" dance entirely. Every
# path below is derived from $HOME, never a hardcoded username or
# hostname. Skipped per-file if it already exists, so re-running this
# script never clobbers settings you've since changed by hand. You still
# have to place your own ROM/disk files at the paths referenced below
# (step 1 of the final summary) - this only writes the *settings*, never
# ROM/disk content, which this project has never redistributed.
#
# Serial port B is set to FujiNet (the emulated network adapter that Lisa
# Store and the Lisa's web tools talk to). LisaEm's serialnumber is all
# zeros on purpose: many diskettes are stamped with a serial number and
# pop up "serialized for a different Lisa" on any other one (see
# docs/lisa-store-setup.md). The serialnumber/PRAM are otherwise left at
# LisaEm's own built-in defaults (a blank/never-used hardware identity)
# rather than any specific value - correct for a freshly-installed Lisa OS, but if you're
# instead reusing an *already-established* disk image (one that's booted
# successfully elsewhere before), it may reject this identity with
# "Error 10738" - see docs/software-setup.md §1 for the fix (copying the
# serialnumber/PRAM that disk already expects from wherever it last
# booted successfully).

if [ -f ~/.lisaem ]; then
  skip "LisaEm config (found ~/.lisaem)"
else
  cat > ~/.lisaem <<LISAEMPREFS
hidpi_scale=100
soundeffects=1
displayskins=0
displaymode=6
centerskinless=1
asciikeyboard=1
lisaconfigfile=$HOME/lisaem.conf
throttle=16
emutime=40
emutick=25
hostrefreshrate=0
forcerefresh=0
use_mouse_scale=0
hidehostmouse=1
disable_screen_dimming=1
mousetopmenufullscreen=0
[lisawin]
sizey=768
sizex=1024
[lisaframe]
sizey=768
sizex=1024
fullscreen=1
[lisaskin]
name=default
LISAEMPREFS
  cat > ~/lisaem.conf <<LISAEMCONF
keyboardid=bf2f
serialnumber=ff000000000000ff0000000000000000
cheatromtests=1
doublesided=0
4mbmacworks=1
ioromver=a8
MemoryKB=1536
no_warn_xl_rom=0
consoletermwindow=0
ROMFILE=$HOME/boot.ROM
DUALPARALLELROM=
[parallelport]
parallelport=ProFile
path=$HOME/lisaem-widget.dc42
[seriala]
connecta=
xon=1
parama=
[serialb]
connectb=FujiNet
xon=1
paramb=
[cardslot1]
slot1=
low=
high=
lowpath=
highpath=
[cardslot2]
slot2=
low=
high=
lowpath=
highpath=
[cardslot3]
slot3=
low=
high=
lowpath=
highpath=
LISAEMCONF
  echo "    wrote ~/.lisaem, ~/lisaem.conf"
fi

if [ -f ~/.config/BasiliskII/prefs ]; then
  skip "Basilisk II prefs (found ~/.config/BasiliskII/prefs)"
else
  mkdir -p ~/.config/BasiliskII
  cat > ~/.config/BasiliskII/prefs <<BASILISKPREFS
rom $HOME/mac-lciii.rom
disk $HOME/macos753.image
screen dga/1024/768
displaycolordepth 0
ramsize 33554432
cpu 3
fpu false
nogui true
jit false
frameskip 1
BASILISKPREFS
  echo "    wrote ~/.config/BasiliskII/prefs"
fi

if [ "$SKIP_NEXT" -eq 0 ]; then
  if [ -f ~/.config/previous/previous.cfg ]; then
    skip "Previous config (found ~/.config/previous/previous.cfg)"
  else
    mkdir -p ~/.config/previous
    cat > ~/.config/previous/previous.cfg <<PREVIOUSCFG
[ConfigDialog]
bShowConfigDialogAtStartup = FALSE

[Boot]
nBootDevice = 1
bEnableDRAMTest = FALSE
bEnablePot = TRUE
bEnableSoundTest = TRUE
bEnableSCSITest = FALSE
bLoopPot = FALSE
bVerbose = FALSE
bExtendedPot = FALSE
bVisible = FALSE

[HardDisk]
szImageName0 = $HOME/nextstep.dd
nDeviceType0 = 1
bDiskInserted0 = TRUE
bWriteProtected0 = FALSE

[System]
nMachineType = 2
bColor = FALSE
bTurbo = FALSE
bNBIC = FALSE
bADB = FALSE
nSCSI = TRUE
nRTC = FALSE
nCpuLevel = 4
nCpuFreq = 25
bCompatibleCpu = TRUE
bRealtime = FALSE
nDSPType = 2
bDSPMemoryExpansion = TRUE
n_FPUType = 68040
bCompatibleFPU = TRUE
bMMU = TRUE
PREVIOUSCFG
    echo "    wrote ~/.config/previous/previous.cfg (expects your NeXTSTEP"
    echo "    disk image at $HOME/nextstep.dd)"
  fi
fi

# ---------------------------------------------------------------------
step "9. Openbox kiosk session config"
# ---------------------------------------------------------------------
mkdir -p ~/.config/openbox
if [ -f ~/.config/openbox/rc.xml ] && grep -q 'class="\*"' ~/.config/openbox/rc.xml 2>/dev/null; then
  skip "openbox rc.xml (undecorated-window rule already present)"
else
  cp /etc/xdg/openbox/rc.xml ~/.config/openbox/rc.xml
  # Insert the "no titlebar on any window" rule just before </applications>,
  # matching SETUP.md §7 - matches this kiosk's no-window-manager look.
  python3 - <<'PYEOF'
import pathlib
path = pathlib.Path.home() / ".config/openbox/rc.xml"
text = path.read_text()
rule = '  <application class="*">\n    <decor>no</decor>\n  </application>\n'
text = text.replace("</applications>", rule + "</applications>")
path.write_text(text)
PYEOF
fi

# ---------------------------------------------------------------------
step "10. systemd units + polkit rule (sudo)"
# ---------------------------------------------------------------------
SYSTEM_DIR="$LAUNCHER_DIR/system"
# The committed unit/rule files name the author's account (user "wottle",
# /home/wottle). Install copies with this machine's user and home instead,
# so the kiosk works under any user name. The repo files are not modified.
ME="$(id -un)"
install_for_me() {  # install_for_me <src> <dest-dir>
  sed -e "s|/home/wottle|$HOME|g" \
      -e "s|^User=wottle\$|User=$ME|" \
      -e "s|subject.user === \"wottle\"|subject.user === \"$ME\"|g" \
      -e "s|user \"wottle\"|user \"$ME\"|" \
      "$1" | sudo tee "$2/$(basename "$1")" >/dev/null
}
for f in launcher.service launcher-watchdog.service launcher-watchdog.timer; do
  install_for_me "$SYSTEM_DIR/$f" /etc/systemd/system
done
install_for_me "$SYSTEM_DIR/10-lisa-launcher-power.rules" /etc/polkit-1/rules.d
install_for_me "$SYSTEM_DIR/11-lisa-launcher-wifi.rules" /etc/polkit-1/rules.d
sudo systemctl daemon-reload
sudo systemctl disable --now lightdm 2>/dev/null || true
sudo systemctl enable --now launcher.service launcher-watchdog.timer

# ---------------------------------------------------------------------
if [ "$SKIP_AUDIO" -eq 0 ]; then
step "10.5. Audio default: HDMI output via the LCD controller board"
# ---------------------------------------------------------------------
# Writes /etc/asound.conf so every program (the emulators, which run as the
# kiosk user) sends sound to the HDMI port the LCD controller board is on,
# mixed down to mono for the case's speaker. See docs/software-setup.md §10
# for why it has the route/chmap layer. Not touched if /etc/asound.conf
# already exists and differs (it may be yours); the script says so instead.
HDMI_CARD="${HDMI_AUDIO_CARD:-}"
if [ -z "$HDMI_CARD" ]; then
  # HDMI-A-1 is card vc4hdmi0 and HDMI-A-2 is vc4hdmi1.
  for st in /sys/class/drm/card*-HDMI-A-[12]/status; do
    [ -r "$st" ] && [ "$(cat "$st")" = "connected" ] || continue
    n="${st##*HDMI-A-}"; n="${n%%/*}"
    HDMI_CARD="vc4hdmi$((n - 1))"
    break
  done
  if [ -z "$HDMI_CARD" ]; then
    HDMI_CARD=vc4hdmi1
    echo "    no connected HDMI port found; assuming $HDMI_CARD (HDMI-A-2, as in the"
    echo "    project's build). Set HDMI_AUDIO_CARD=vc4hdmi0 to override."
  fi
fi
if [ ! -e "/proc/asound/$HDMI_CARD" ]; then
  echo "    sound card '$HDMI_CARD' not found (see 'aplay -l'); not writing /etc/asound.conf." >&2
  echo "    Re-run with HDMI_AUDIO_CARD=<card id>, or --skip-audio." >&2
else
  ASOUND_NEW="$(mktemp)"
  sed "s/@HDMI_CARD@/$HDMI_CARD/g" "$SYSTEM_DIR/asound.conf.in" > "$ASOUND_NEW"
  if [ ! -e /etc/asound.conf ]; then
    sudo install -m 644 "$ASOUND_NEW" /etc/asound.conf
    echo "    wrote /etc/asound.conf (default output: $HDMI_CARD)"
  elif cmp -s "$ASOUND_NEW" /etc/asound.conf; then
    skip "/etc/asound.conf (already the HDMI default for $HDMI_CARD)"
  else
    echo "    /etc/asound.conf already exists and differs; leaving it alone."
    echo "    The version this project uses is $SYSTEM_DIR/asound.conf.in"
    echo "    (replace @HDMI_CARD@ with $HDMI_CARD); compare with:"
    echo "      diff /etc/asound.conf <(sed 's/@HDMI_CARD@/$HDMI_CARD/g' $SYSTEM_DIR/asound.conf.in)"
  fi
  rm -f "$ASOUND_NEW"
fi
else
  step "10.5. Audio default - skipped (--skip-audio)"
fi

# ---------------------------------------------------------------------
if [ "$SKIP_BOOT_SPLASH" -eq 0 ]; then
step "11. Custom boot splash + disabling the rainbow firmware screen"
# ---------------------------------------------------------------------
# Raspberry Pi OS Lite ships no Plymouth at all; the desktop image has it.
# rpd-plym-splash provides the "pix" theme the splash replaces.
if [ ! -d /usr/share/plymouth/themes/pix ]; then
  sudo apt install -y plymouth rpd-plym-splash
fi
BOOT_SPLASH_DIR="$LAUNCHER_REPO/software/boot-splash"
if [ -x "$BOOT_SPLASH_DIR/install.sh" ]; then
  sudo "$BOOT_SPLASH_DIR/install.sh"
fi
CONFIG_TXT=/boot/firmware/config.txt
if [ -w "$CONFIG_TXT" ] || sudo test -w "$CONFIG_TXT"; then
  if grep -q '^disable_splash=1' "$CONFIG_TXT" 2>/dev/null; then
    skip "disable_splash=1 (already in $CONFIG_TXT)"
  else
    sudo sed -i '/^arm_boost=1$/a disable_splash=1' "$CONFIG_TXT"
  fi
fi
else
  step "11. Custom boot splash - skipped (--skip-boot-splash)"
fi

# ---------------------------------------------------------------------
if [ -n "$AURORA68_CARD" ]; then
step "11.5. Aurora68 (bare-metal Lisa), from $AURORA68_CARD"
# ---------------------------------------------------------------------
# Not an emulator on top of Linux: a whole kernel the firmware starts instead
# of Linux for ONE boot. aurora68-install.sh explains the layout and does it.
"$AURORA68_INSTALL" install "$AURORA68_CARD"
else
  step "11.5. Aurora68 - skipped (no --aurora68-card)"
fi

# ---------------------------------------------------------------------
step "Done - manual steps still needed"
# ---------------------------------------------------------------------
cat <<EOF

Everything installable without copyrighted assets is now in place, and
every emulator's config is already pre-seeded (step 8.5) - no more
"launch once to create a default config, then edit it" dance. You still
need to, at minimum:

  1. Place your own legally-obtained ROM/disk files at the paths the
     pre-seeded configs already point at:
       Basilisk II: ~/mac-lciii.rom, ~/macos753.image
EOF
if [ "$SKIP_LISAEM" -eq 0 ]; then
  echo "       Lisa:        ~/boot.ROM, ~/lisaem-widget.dc42"
fi
if [ "$SKIP_MINIVMAC" -eq 0 ]; then
  echo "       Mini vMac:   ~/minivmac-final/MacII.ROM, ~/minivmac-final/System6.image"
fi
if [ "$SKIP_NEXT" -eq 0 ]; then
cat <<EOF
       Previous:    ~/nextstep.dd (your own NeXTSTEP disk image)
EOF
fi
if [ "$SKIP_GS" -eq 0 ]; then
cat <<EOF
       Apple IIgs:  ~/ROM.01 (an Apple IIgs ROM 01, 128 KB) and ~/gsos.hdv
                    (your own bootable GS/OS hard-drive image)
EOF
fi
cat <<EOF
     If you'd rather place any of these somewhere else, edit both the
     relevant config file (see step 8.5 above for which one) and
     config.json in $LAUNCHER_DIR to match.

     If you're instead reusing an *already-established* Lisa disk image
     (one that's booted successfully elsewhere before, not a fresh
     install), it may reject LisaEm's default identity with
     "Error 10738" - see docs/software-setup.md §1 for the fix.

  2. Wire the physical GPIO power button/LED (see
     docs/software-setup.md §2): GPIO18 (pin 12) -> LED -> GND (e.g.
     pin 14); 3.3V (pin 1 or 17) -> resistor -> switch -> GPIO17 (pin 11).

  3. Reboot, and confirm it boots straight into the picker.

  4. Sound: the default output is the HDMI port the LCD controller is on
     (step 10.5); plug the speaker into the controller board's headphone
     port. Sound plays in LisaEm, Basilisk II, Previous, LinApple and
     GSplus. Mini vMac has none (its build has sound compiled out). The
     picker must not open audio: only one program can use the HDMI device
     at a time (docs/software-setup.md §10).

EOF
if [ -n "$AURORA68_CARD" ]; then
cat <<EOF
  5. Aurora68: it needs your own Lisa ROM files in /boot/firmware/ itself
     (the root of the boot partition): the four ROMs, found by part number
     in the file name - 341-0175, 341-0176, 341-0290 and 342-0172 - and
     either the Lisa disk images or the lisa-profile.dc42 and lisa-pm.bin
     that Aurora68's build-lisa-os.sh makes (its docs/31-lisa-build.md).
     Never run Aurora68's get-firmware.sh on this Pi: it would replace the
     firmware Linux boots with.

EOF
fi
