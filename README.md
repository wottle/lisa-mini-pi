# Lisa Mini Pi

![Lisa Mini Pi booting, sitting atop a real Apple Lisa](docs/images/hero.jpg)

A Raspberry Pi in a 3D-printed Apple Lisa-shaped case with a 1024x768 HDMI
LCD panel, booting straight into a "CHOOSE YOUR ADVENTURE" kiosk launcher
that lets you pick which vintage system to run:

- **Apple Lisa** — Office System 3.1, via a patched `LisaEm`
- **Classic Mac OS 6** — via Mini vMac
- **Classic Mac OS 7** — via Basilisk II
- **NeXTSTEP 3.3** — via Previous
- **Apple II** — via LinApple, boots straight into Total Replay (a
  ready-to-play library of Apple II games)
- **Apple IIgs** — via GSplus, booting your own GS/OS hard-drive image

A physical GPIO power button + LED are wired up for the systems that
support a clean button-triggered shutdown (Lisa, NeXT, Apple II; the
IIgs closes its window with `wmctrl`; the physical button is not yet tried
with it) — see
`docs/software-setup.md` §2.

## Screenshots

All on real hardware, 2026-09-27.

<table>
<tr>
<td align="center" width="33%">
<img src="docs/images/screenshots/1.launcher.jpg" width="100%"><br>
<sub>The "CHOOSE YOUR ADVENTURE" picker</sub>
</td>
<td align="center" width="33%">
<img src="docs/images/screenshots/2.booting_lisa_office_system.jpg" width="100%"><br>
<sub>Lisa Office System 3.1 booting</sub>
</td>
<td align="center" width="33%">
<img src="docs/images/screenshots/3.running_los.jpg" width="100%"><br>
<sub>Lisa Office System 3.1 running</sub>
</td>
</tr>
<tr>
<td align="center" width="33%">
<img src="docs/images/screenshots/4.running_mac_os_6.0.8.jpg" width="100%"><br>
<sub>Classic Mac OS 6.0.8, via Mini vMac</sub>
</td>
<td align="center" width="33%">
<img src="docs/images/screenshots/5.running_mac_os_7.5.3.jpg" width="100%"><br>
<sub>Classic Mac OS 7.5.3, via Basilisk II</sub>
</td>
<td align="center" width="33%">
<img src="docs/images/screenshots/6.booting_nextstep.jpg" width="100%"><br>
<sub>NeXTSTEP 3.3 booting, via Previous</sub>
</td>
</tr>
<tr>
<td align="center" width="33%">
<img src="docs/images/screenshots/7.running_nextstep.jpg" width="100%"><br>
<sub>NeXTSTEP 3.3 running, via Previous</sub>
</td>
<td align="center" width="33%">
<img src="docs/images/screenshots/8.running_apple_ii_total_replay.jpg" width="100%"><br>
<sub>Apple II Total Replay, via LinApple</sub>
</td>
<td width="33%"></td>
</tr>
</table>

## Controls

At the picker: arrow keys or mouse hover to select, Return or click to
launch. Once inside an emulator, shut it down from the guest OS itself
(or the physical power button, where wired) to return to the picker.

- **SHUT DOWN** (`S`, or click its footer text) and **QUIT** (`Q`, or
  click its footer text, which switches to the full Raspberry Pi Desktop,
  or, on Raspberry Pi OS Lite, which has no desktop, opens a full-screen
  terminal; see "Getting back from Quit" below) both open a confirmation
  dialog first — too disruptive to fire on a
  single accidental key/click. Confirm with Return or by clicking
  CONFIRM; cancel with Escape or by clicking CANCEL.
- **Getting back from Quit.** From the desktop, use its "Emulator
  Launcher" icon. From the Lite terminal, type `exit` and the picker
  returns.
- **Auto-start** (`A`): highlight a system and press `A` to make it start
  by itself at power-on; press `A` again on it to clear. The marked card
  shows an `AUTO` tag, and only one system can be marked. It applies once
  per power-on (a launcher restart later in the same boot shows the picker),
  and exiting the emulator returns to the picker. See
  `docs/software-setup.md` §3.
- **AURORA68** (only on a Pi where it is installed; see
  `docs/software-setup.md` §11): this card restarts the whole Pi into
  Aurora68's bare-metal Lisa, so choosing it asks for confirmation first.
  It cannot be the auto-start system. When Lisa OS turns itself off the Pi
  restarts back into Linux and the picker.
- **Reboot** (`R`) is a hidden shortcut — not shown in the footer, and
  runs immediately with no confirmation.
- Escape/Ctrl+C don't get you out of the kiosk — none exist by design.

## Project status: work in progress

**Verified so far** (this entry added 2026-12-17):

- **Aurora68 as a seventh card.** An "AURORA68" card that restarts a Pi into
  Aurora68's bare-metal Lisa (a one-shot `tryboot` restart), installed by
  `provision.sh --aurora68-card`. I have run it from the picker on my Pi 4B
  (2026-12-18) and, before that, my Pi 3B: it restarts into the Lisa, turning the
  Lisa off (Lisa OS, or the lit front-panel button) returns to the picker, and
  Aurora68 joins my Wi-Fi with the network the launcher hands it at each launch.
  The Pi 4B needs the kernel of Aurora68's `pi4` branch (USB, the card reader,
  Wi-Fi) and its monitor on HDMI0; not the Pi 400, the CM4 or the Pi 5. Not tried:
  Wi-Fi on a Pi 3, and the individual bench checks are not written down one by one.
  See `docs/software-setup.md` §11.

- **Fresh install on a Pi 4 (2 GB), 2026-11-23.** `provision.sh` run from a
  blank card (Raspberry Pi OS Lite 64-bit, user name `admin`), then my own
  ROM and disk images. All five systems launch from the picker and work. A
  Lisa disk image that was already installed elsewhere needs its hardware
  identity copied across (see `docs/software-setup.md` §1). I then wired
  an LED and a switch to its GPIO pins on the bench, and the lit power
  button works as expected. Not tested on that Pi: a closed case.
- **GSplus (Apple IIgs) on a Pi 5, 2026-11-25.** I ran the official arm64
  build with a ROM 01 and a 32 MB GS/OS hard-drive image on the Pi 5. GS/OS
  boots to the Finder fullscreen at 1024x768, the mouse and keyboard work,
  and closing its window (`wmctrl -x -c gsplus.gsplus`, as the power-button
  hook does) returns to the picker. I have not tried it on a Pi 4 (the speed
  there is unmeasured), with a ROM 03, with sound (no speaker is fitted), or
  with the physical power button itself. See `docs/software-setup.md` §7.5.
- **A second fresh install on a Pi 4 (2 GB), 2026-11-23, after the fixes
  above.** Raspberry Pi OS Lite 64-bit, user name `admin`, then
  `provision.sh` with no errors, then my own ROMs and disk images, with
  the Lisa's hardware identity copied over. After a reboot it came up in
  the picker, and I found everything working: all five systems, and Quit
  (which opens a terminal on Lite). I did not time the emulators, and I
  did not test it in a closed case.
- **Pi 5 with an iPad 3/4 LCD and its controller.** The same patched LisaEm
  branch (`pi4-lisa-fixes`) built and running there; I checked Fill mode and
  the front power button. I have not re-checked everything else there
  (for example the pointer at the picture edges or Fit to Window).

**Hardware support**: the full software stack (all five emulators, the
kiosk launcher, `provision.sh`) has been fully tested end-to-end on both
a Pi 3 and a Pi 5, in addition to the **Pi 4, which remains the
recommended target**. Where the other two currently fall short:

- **Pi 3**: works, but emulator performance is noticeably worse,
  especially Previous and LinApple - see
  `software/lisa-pi-launcher/CLAUDE.md` for specifics.
- **Pi 5**: the software side is fully working, but the current
  3D-printed case has no mounting for the dedicated power board a Pi 5
  needs to be powered reliably through the GPIO header (a plain
  12V→5V buck converter, fine for a Pi 4, isn't a reliable power source
  for a Pi 5) - full physical Pi 5 support is pending a case revision
  that adds that mounting.

The case, hardware choices, and software here all still reflect one
specific build (Pi 4, iPad 1/2 LCD panel, 1024x768) otherwise. Nothing
about that is locked in - expect breaking changes to the hardware and/or
software as these are explored:

- **An iPad 3/4 LCD panel + a Pi 5 dual-power board**, together (not
  separately) — specific parts already in hand as of 2026-09-27, not yet
  built. Higher resolution than the current iPad 1/2 panel, and since the
  new panel's driver board runs on 5V rather than 12V, this combination
  could also drop the current external 12V→5V buck converter entirely -
  a separate, nicer-to-have bonus on top of (not a substitute for) the
  Pi 5 power-board case mounting noted above, which a future case
  revision needs regardless of which LCD panel it ends up paired with.
  See `hardware/assembly/README.md`'s "Future revision being explored"
  section for the parts and reasoning.
  **Update 2026-11-21:** my Pi 5 build now uses an iPad 3/4
  panel (2048x1536 native), driven at 1024x768@60 with the panel's
  controller upscaling, so the launcher and emulators still see 1024x768
  (see `docs/software-setup.md` §9). Whether the case needed changes for
  it is not recorded here.
- **An 11.6" widescreen LCD front panel**, which would need real
  software changes (the launcher's whole layout is currently hardcoded
  for a fixed 1024x768 4:3 panel - see `theme.py`'s docstring) to fit
  the Pi's actual display area into a widescreen opening correctly,
  not just a case redesign.

If you're building from this repo today, assume the specific
combination it documents (case STLs, BOM, `provision.sh`, the 1024x768
picker layout) rather than the abstract idea of "a Lisa Mini Pi" - any
of it may shift under a future build.

## Setting up a new Pi

**Do this before any hardware assembly** — get the Pi fully set up and
all five systems confirmed working on the bare board first (see
`hardware/bill-of-materials.md` for the ROM/disk assets), *then* build
the case around it (`hardware/assembly/README.md`). Debugging a wiring
or software issue is far easier with everything exposed on a desk than
after it's screwed and glued into a closed case.

Start from a fresh **Raspberry Pi OS 64-bit** (Debian 13 "trixie") on a
card of at least 32 GB. The Lite image works: the script installs whatever
it needs that Lite leaves out. Lite has no desktop, so Quit opens a terminal
instead. In Raspberry Pi Imager's settings, set a
hostname, a user name and password (any user name works), and enable ssh,
then log in and run:

```
sudo apt install -y git
git clone https://github.com/wottle/lisa-mini-pi.git ~/lisa-mini-pi
~/lisa-mini-pi/scripts/provision.sh
```

Automates everything installable without copyrighted assets - every
emulator build/install, the kiosk launcher, GPIO/LED wiring setup,
systemd units, and the boot splash. **There's no pre-packaged SD card
image**: every emulator needs a ROM and/or OS disk image that this
project has never redistributed (see "not redistributed here"
throughout `docs/software-setup.md`) - baking those into a public image
would be a real copyright problem. `provision.sh` prints exactly which
files to place where once it's done; read it before running it, like
any script that calls `sudo`.

## Getting online

`provision.sh` needs internet access. An Ethernet cable is the easiest.
For Wi-Fi on Raspberry Pi OS Lite (no desktop), either enter your network
in Raspberry Pi Imager's settings when you flash the card, or add it
afterwards: on the Pi, press `Q` in the picker and confirm to open the
terminal, then run `sudo nmtui` and choose "Activate a connection" (or
`sudo nmcli device wifi connect "name" password "…"`). Set your Wi-Fi
country first (`sudo raspi-config`, Localisation Options) or the radio can
stay off.

## Layout

- `hardware/3d-models/` — case/enclosure STL files, print quantities, and
  the two back-piece variants (with/without a physical power button).
- `hardware/bill-of-materials.md` — everything else needed to build one:
  the Pi, LCD panel, power supply, switch, LED, wiring.
- `hardware/assembly/` — build/assembly instructions (placeholder, not yet populated).
- `scripts/provision.sh` — automates the software setup below on a fresh
  Pi; see "Setting up a new Pi" above. `scripts/aurora68-install.sh` is
  the part that installs Aurora68 (`--aurora68-card`).
- `software/lisa-pi-launcher/` — the kiosk launcher (Python), including the
  GPIO power-button/LED scripts and the systemd units that run it on boot.
- `docs/software-setup.md` — end-to-end setup guide: building the patched
  LisaEm, installing every emulator, wiring the physical power
  button/LED, the boot splash, and the boot-time systemd setup.
- `docs/lisa-store-setup.md` — setting up LisaEm (FujiNet on Serial B, serial number, disk cache) to browse
  the Lisa software catalog and mount disk images with Lisa Store.
- `software/lisa-pi-launcher/SETUP.md` — a second, older setup doc
  covering the launcher/LisaEm/Basilisk II/Mini vMac in more detail; it
  does not cover Previous or LinApple (see the note at its top).

## Related repos

- [`wottle/lisaem`](https://github.com/wottle/lisaem) (branch
  `pi-fuji-media`) — patched fork of `arcanebyte/lisaem` used for the
  Apple Lisa environment. See `docs/software-setup.md` for what's patched
  and why.
- [`farsonic/aurora68`](https://github.com/farsonic/aurora68) (branch `lisa`,
  and my fork [`wottle/aurora68`](https://github.com/wottle/aurora68)) —
  Aurora68's bare-metal Lisa for the Pi 3, which the AURORA68 card starts.
  See `docs/software-setup.md` §11.
