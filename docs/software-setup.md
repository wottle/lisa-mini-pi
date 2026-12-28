# Software Setup

End-to-end setup for the software side of the Lisa Mini Pi: the patched
LisaEm build, the kiosk launcher, the physical power-button/LED wiring, and
the boot-time systemd configuration that ties it all together. Five
emulators are covered: LisaEm (§1), Basilisk II (§4), Mini vMac (§5),
Previous/NeXT (§6), and LinApple/Apple II (§7). GSplus/Apple IIgs (§7.5)
is the sixth. Aurora68 (§11), a bare-metal Lisa that restarts the whole
Pi instead of running on Linux, is an optional extra on a Pi 3.

**`../scripts/provision.sh` automates every step below** except placing
your own ROM/disk images (never redistributed here - see each section)
and the physical GPIO wiring. This file remains the reference for what
that script does and why; read a section here if a step needs more
context than the script's own comments give, or if you're doing
something by hand instead.

**Fresh-install test (2026-11-23).** I ran `provision.sh` start to finish
on a new 2 GB Raspberry Pi 4 with Raspberry Pi OS Lite 64-bit (Debian 13
"trixie"), under the user name `admin` rather than `wottle`. That run found
and fixed six problems: the install assumed a user named `wottle`; the
Lite image has no Plymouth (needed for the boot splash); `xdotool` was
never installed (the power-button watcher needs it); the low-RAM warning
fired on a 2 GB Pi 4; `git` has to be installed before the clone; and
Quit ("Q") only worked on a machine with the desktop (it started
`lightdm`, which Lite does not have, so the launcher just restarted). On Lite, Quit now opens a full-screen `xterm` inside the kiosk's X session
(type `exit` to return to the picker) when there is no `lightdm`. My first
version dropped to a text console on the real screen instead: the console
was running, but the panel stayed black after X exited on the Pi 4, the
same display hand-off problem described in `system/back-to-kiosk.sh`, and
neither unblanking the framebuffer nor switching virtual terminals brought
it back. The terminal version is unit-tested; I have not yet tried it at
the panel. After
placing my own ROM and disk images, all five systems launched from the
picker and worked. LisaEm needed the identity fix above, because I used a
disk image that had already been installed. I did not try the GPIO
power button until afterwards, when I connected an LED and a switch to
the GPIO pins on the bench; it worked as expected. I did not test it in
a closed case.

**Second run (2026-11-23).** After those fixes I did a second fresh install
on another 2 GB Pi 4 (Raspberry Pi OS Lite, user `admin`): `provision.sh`
finished with no errors, and with my ROMs and disk images and the Lisa
identity in place everything worked after a reboot, including Quit. This
is my report ("it all seems to be working"), not a timed test.

**Pi 3B note (as of 2026-09-25):** only LisaEm, Basilisk II, and Mini
vMac are installed on the project's Pi 3B - it doesn't have the
power/performance headroom for Previous and LinApple as well. `config.json`
is shared/identical across both Pis (every path in it is now uniform), so
this is purely about which `.deb`s got installed where, not a config
difference. `next` and `apple2` are not
installed on a Pi 3B set up this way - that's expected, not a bug to fix.

**Installing only some of the emulators (2026-12-28).** `provision.sh` also takes
`--skip-lisaem` (which leaves out the long wxWidgets build too) and
`--skip-minivmac`, and the picker now hides the tile of any emulator that is not
installed, so `check_deps.py` reports those as `[SKIP]`. For a Pi 3B with Mac OS 7,
Apple II, Apple IIgs and Aurora68 as its Lisa:
`provision.sh --skip-lisaem --skip-minivmac --skip-next --aurora68-card ~/aurora68-card`.
Answer `y` to its low-memory question. LinApple and GSplus have not been tried on
a Pi 3B yet, and neither has this set of options.

## 1. Apple Lisa emulation: building the patched LisaEm

The stock `arcanebyte/lisaem` has a couple of Linux/ARM-specific bugs.
`wottle/lisaem` (branch `pi-fuji-media`, which builds on `pi4-lisa-fixes` and adds the FujiNet serial
port with its `M:` media device) carries the fixes on top of `arcanebyte/lisaem`'s `master`, including:

> **One branch for every build (2026-11-21).** The Pi 5 originally ran the
> `lisa-fixes-1024x768` branch and the Lisa Mini ran a separate
> `pi4-all-enhancements` line (Fit to Window mode, real Apple-key shortcuts, a
> `-M`/`--no-topmenu` preference, and 68k/floppy/video-latch fixes). I merged
> them into `pi4-lisa-fixes`: that line plus my Fill-mode pointer-clamp fix
> and the F12 power-key handler. `lisa-fixes-1024x768` is left in the fork as
> history. The list below was written for the older branch; `pi4-lisa-fixes`
> has its own versions of the Fill mode and signed-char fixes. On 2026-11-21 I
> also merged `arcanebyte/lisaem` `master` (27 commits) into it; the fork's
> `master` is now a plain mirror of upstream, so updating is a
> `git merge upstream/master` into `pi4-lisa-fixes`. **Built and run on the
> Lisa Mini (Pi 4) and rebuilt on the Pi 5; on the Pi 5 I checked Fill mode and
> the power button only. I have not run a fresh `provision.sh` against it.** I did not check whether the older branch's HQX
> 3.5x display fix is covered. On the Pi 4, changing the emulated CPU speed
> from the menu can stall the window for a while before it recovers (also seen
> before the merge; I did not measure how long or find the cause), so I set a
> speed once and leave it.

- The Power Button menu item never had a working keyboard shortcut, on any
  platform — menu labels alone don't create working accelerators in this
  app, because its keyboard-capture code (`LisaWin::OnChar`/`OnKeyDown`)
  steals all keyboard input for Lisa emulation before wx's own
  menu-accelerator dispatch ever sees it. F12 and Ctrl+Alt+P are now wired
  up the same way the existing F11/zoom shortcuts already were: as
  hardcoded key checks in `OnChar`. This is what the GPIO power button
  (see below) actually presses.

### Build prerequisites

```bash
sudo apt install -y xserver-xorg xinit x11-xserver-utils openbox
```

wxWidgets 3.2.1 needs to be built from source into `/usr/local/wx3.2.1-gtk`
(the stock Raspberry Pi OS package is too old). See the upstream LisaEm
build docs for the wxWidgets build steps; once it's in place:

```bash
export PATH=/usr/local/wx3.2.1-gtk/bin:$PATH
```

### Building

```bash
git clone --branch pi-fuji-media https://github.com/wottle/lisaem.git ~/lisaem-fixes-src
cd ~/lisaem-fixes-src
export PATH=/usr/local/wx3.2.1-gtk/bin:$PATH
./build.sh clean build
```

A full `clean build` takes roughly 10-12 minutes on a Raspberry Pi 3B.
Incremental `./build.sh build` after touching a single `.cpp` file is much
faster (a few minutes).

**Memory warning (Pi 3B, 1GB RAM):** running a full desktop session and a
build at the same time can lock the Pi up hard enough to need a physical
power cycle. Before a `clean build`, drop to a text console first:

```bash
sudo systemctl isolate multi-user.target
# ... build ...
sudo systemctl isolate graphical.target
```

An incremental single-file rebuild is light enough to usually be fine
without dropping to console, but watch `free -h` if in doubt.

The resulting binary is `~/lisaem-fixes-src/bin/lisaem`.

### Lisa Store (catalog and disk mounting)

To browse the Lisa software catalog and mount disk images from inside the Lisa, LisaEm needs the FujiNet
on Serial B, an all-zero serial number and a build with the `M:` media device. See `lisa-store-setup.md`.

### Required launch environment

LisaEm must be launched with `GDK_BACKEND=x11` explicitly set. Without it,
GTK prefers native Wayland whenever `WAYLAND_DISPLAY` is set (even with
`DISPLAY` also set), which makes LisaEm's window invisible to X11 tools
like `xdotool` — which the power-button watcher depends on to send it the
F12 keypress.

### Reusing an existing Lisa disk image (Error 10738)

`provision.sh` seeds `~/lisaem.conf` with LisaEm's blank hardware identity
(`serialnumber=ff000000...`, an all-zero `[pram]` block). That is right for
a Lisa Office System installed fresh from floppies, which sets up its own
identity on first boot. A disk image that has already booted on another
LisaEm remembers *that* identity and refuses a different one with
**Error 10738** ("Checksum failure or too many hardware config changes").

**Seen on a fresh install (2026-11-23).** I set up a Pi 4 from scratch with
`provision.sh` and dropped in the `lisaem-widget.dc42` from my Pi 5. LisaEm
showed Error 10738 on the first launch. The other four systems worked.

**The fix that worked:** take `~/lisaem.conf` from the machine the disk
already boots on, change its paths to this Pi's home directory, and use it
in place of the seeded one:

```
scp otherpi:lisaem.conf /tmp/lisaem.conf
sed -i "s|/home/otheruser|$HOME|g" /tmp/lisaem.conf
cp ~/lisaem.conf ~/lisaem.conf.provisioned      # keep the seeded one
cp /tmp/lisaem.conf ~/lisaem.conf
```

That brought over the serial number, the `[pram]` and `[clock]` blocks and
a few model settings (`ioromver`, `hle`, `4mbmacworks`) in one go. I did
not try copying only `serialnumber` and `[pram]` (which
`software/lisa-pi-launcher/SETUP.md` suggests is enough), so I can't say
whether that alone would have worked. Make the change while LisaEm is not
running. It rewrites its config files when it exits, so a change made
while it is open can be overwritten.

## 2. GPIO power button and LED

Full pinout diagram: `hardware/pi-wiring-diagram.svg` (also covers the
buck-converter power wiring below).

Hardware wiring:

- **Pi power**: the 12V→5V buck converter's output feeds the Pi directly
  through the GPIO header — 5V into **Pin 2**, ground into **Pin 6** —
  not through the USB-C/micro-USB port. This bypasses the Pi's USB input
  protection, so the supply must be a clean, regulated 5V/3A+ source, and
  **USB power must never be connected at the same time** as GPIO power.
- **LED** (status/power indicator): 3.3V logic from GPIO18 (**Pin 12**) →
  resistor (330Ω) → LED → GND (**Pin 14**), GPIO18 driven directly as an
  output (high = on). 330Ω limits LED current to roughly 4mA at 3.3V for
  a typical LED — recalculate if using a different LED's forward voltage/
  current rating.
- **Power button switch**: 3.3V (**Pin 1**) → resistor (330Ω) → switch →
  GPIO17 (**Pin 11**), configured as an input with the internal
  pull-down enabled, so it reads a clean low when open and high when the
  switch closes (pressed).

```bash
pinctrl set 18 op dl      # LED off by default
pinctrl set 17 ip pd      # button input, pull-down
```

GPIO tooling used: `pinctrl` (state changes) and `gpiomon`/`gpiodetect`
(from `gpiod`/`libgpiod`, edge detection) — both ship with current
Raspberry Pi OS.

### `lisa-run-with-led.sh`

Launches LisaEm, turning the LED on for as long as it's running:

```bash
software/lisa-pi-launcher/lisa-run-with-led.sh -k -d
```

(`-k`: kiosk mode - power on immediately, fullscreen, quit the process
once the Lisa powers off; `-d`: boot from the ProFile/Widget drive. This
is also exactly what `config.json`'s `lisa` entry passes, so the button
and the launcher menu behave identically.)

**`-k` on the older `lisa-fixes-1024x768` branch used to unconditionally force
mouse-to-top-reveals-menu off** - fine for a picker with no other UI, but
on a kiosk with no titlebar/window-manager chrome, that's the *only* way
to reach the Special/Shut Down menu without a keyboard, so it's been
patched to leave that setting at its saved default (on) instead. There's
no `-M`/`-M-` flag on that branch to fix it via the command line (the
`pi4-lisa-fixes` branch has one, but the launcher still passes plain `-k -d`,
which works on the Lisa Mini) - see the patch note in
`software/lisa-pi-launcher/SETUP.md`'s Known Gaps if rebuilding from a
clean checkout of this branch.

### `lisa-power-button-watcher.sh`

A **persistent** watcher — meant to run for the entire time the Pi is on,
independent of whether the launcher menu or an emulator is currently
showing (started once, alongside `openbox`, in
`system/xsession-launcher.sh`; see below). On each GPIO17 press, it
dispatches to whichever emulator (if any) is currently running:

- **LisaEm**: sends F12 (its power-button hotkey), via `lisa-run-with-led.sh`.
- **GSplus** (§7.5): runs `wmctrl -x -c gsplus.gsplus`, which asks the window
  manager to close GSplus's window; GSplus has no quit key of its own and
  treats a window close as a clean quit. Confirmed 2026-11-25 by running that
  command from ssh while GSplus was started by the real launcher: it was gone
  within a second and the picker returned. The physical button and `gpiomon`
  path has not been tried with GSplus.
- **Previous**: sends F10, its documented clean-shutdown key (§6), via
  `previous-run-with-led.sh`.
- **LinApple**: sends F12, its quit hotkey, via `linapple-run-with-led.sh`.
  User-confirmed on real hardware (2026-09-24) that this cleanly quits
  LinApple, unlike the other two below - not source-reviewed the way
  Basilisk II/Mini vMac were, since Apple II has no ADB/soft-power
  concept for F12 to map onto; it's simply LinApple's own quit binding.
- **Basilisk II**: `basilisk-power.sh` asks its window to close (a
  `WM_DELETE_WINDOW` message, sent by `x11-close-window.py`; not `xdotool
  windowclose`, which destroys the window). Basilisk II turns that into the
  Mac's Power key (upstream `video_x.cpp`: `ADBKeyDown(0x7f)`), and Mac OS 7.5.3
  shows its own dialog, "Are you sure you want to shut down your computer
  now?" (Restart, Cancel, Shut Down). **Nothing answers it: I click it (or
  press Return on a keyboard).** That is deliberate, so a stray press cannot
  lose work, and an application with unsaved changes asks about them as on a
  real Mac. A second press within three seconds is ignored. Confirmed on
  2026-12-18 on my Pi, with Basilisk II started by the real launcher: the close
  request, run from ssh, brought up the dialog, and Return then shut the guest
  down, Basilisk II exited and the picker came back. The packaged build there is
  `0.9.20240402`, which links SDL2 for its video. The script finds the window by the
  emulator's process ID, never by its title: the screen window's title ("Basilisk II") is in
  the UTF-8 property only, which this xdotool (3.20160805) cannot match with `--name`, so
  my first version found no window on three real button presses (they were logged
  "no Basilisk II window found"); `xdotool search --onlyvisible --pid` finds it. There is
  also a 10x10 helper window that ignores the request. My earlier note (2026-09-24) that a
  window close did nothing did not hold for that build; I do not know why it did not work
  then (a title search that found nothing would look the same). **Not yet tried with the fixed
  script: the physical button
  and `gpiomon` with this script.**
- **Mini vMac**: deliberately *not* handled: the button is ignored while it
  runs. This fork has no safe host-triggerable shutdown (no signal handler,
  buffered disk writes only flushed on a clean exit, and its own force-quit,
  Control Mode `Q`, is documented by the emulator itself as a
  disk-corruption risk) and no Power key (its keymap has none, and System 6
  has no Power-key shutdown). I tried clicking the Finder's Special > Shut Down
  from outside on 2026-12-18: it does not work in this build's full-screen
  mode, where it tracks pointer *differences* and re-centres the real pointer
  after events, so the guest pointer landed in the same wrong place whatever I
  sent (nothing was selected or changed). Shut it down from inside the guest.
- **Nothing running** (the launcher menu is showing): launches LisaEm
  via `lisa-run-with-led.sh` — the button "powers on" the Lisa.

The LED wrapper scripts (`lisa-run-with-led.sh`, `previous-run-with-led.sh`,
`linapple-run-with-led.sh`, `gsplus-run-with-led.sh` and `basilisk-run-with-led.sh`)
follow the same pattern: light GPIO18 on start, turn it off on exit (however it
exits), so the LED doubles as a visual "the power button will do something for
this emulator" indicator - deliberately not wired up for Mini vMac, matching the
button itself.

**A bare `SIGTERM`/kill to any of these processes was deliberately never
considered as a shutdown mechanism** — for Mini vMac specifically it's
actively unsafe (unflushed buffered disk writes); for Basilisk II it's a
lower-risk fallback if you want it (no signal handler, but disk writes
are raw unbuffered syscalls, so the actual risk is closer to unplugging
a real un-shutdown Mac than to real data loss) but isn't wired up here by
choice; for all of them it skips the guest OS's own clean-shutdown
sequence, which is the whole
point of a power button in the first place.

Key detail: it sends the keypress via a plain, untargeted `xdotool key`
(XTEST-based), relying on LisaEm already having input focus by default as
the only real window in the kiosk session. Earlier attempts to explicitly
focus/activate the window first (`xdotool windowfocus`, `xdotool
windowactivate`) both failed with X protocol errors in this openbox-managed
session — the untargeted approach is what actually works reliably here.

## 3. The kiosk launcher

See `software/lisa-pi-launcher/README.md` and `SETUP.md` for the launcher
app itself (configuration format, controls, running it standalone for
development).

### Boot-time integration

The launcher runs as `launcher.service` (see `system/launcher.service`),
which:

- Takes over `/dev/tty1` directly (`PAMName=login`, `TTYPath=/dev/tty1`,
  `Conflicts=getty@tty1.service`) so it can start its own X session without
  needing a normal login session.
- Starts `openbox` and this project's power-button watcher, then runs
  `launcher.py` (see `system/xsession-launcher.sh`). The same script sets
  the connected HDMI output to 1024x768@60 first (see §9).
- `Restart=always` respawns the kiosk if it or an emulator it launched
  ever crashes out to a shell.

**Important:** this conflicts with the normal desktop (`lightdm`) for
control of `tty1` — both will crash-loop if left enabled together. The
kiosk launcher is meant to fully replace the desktop on boot:

```bash
sudo systemctl disable --now lightdm
sudo systemctl enable --now launcher.service launcher-watchdog.timer
```

`system/10-lisa-launcher-power.rules` is a polkit rule allowing the
launcher's own shutdown/reboot keys (`S`/`R`) to work without
authentication, including while a second session (e.g. an SSH login used
to administer the Pi) is also active.

### Entries that appear only when installed, or that restart the Pi

`config.json` is shared and identical on every Pi, so two optional fields
on an entry let one Pi differ from another without editing it:

- `"only_if": "<path>"` hides the entry unless that path exists (`$HOME` and
  `~` are expanded). The AURORA68 card uses
  `/boot/firmware/aurora68/kernel8.img`, so it shows only on a Pi where
  `provision.sh --aurora68-card` has installed Aurora68 (§11). The startup
  dependency check logs such an entry as skipped, not failed.
- `"restarts": true` marks a command that restarts the whole Pi. Choosing
  it (Return or a click) opens the same confirmation dialog as `S` and `Q`
  ("RESTART INTO AURORA68?") before anything runs, because a restart drops
  the session and must not happen on a stray key. A restart entry also
  cannot be the auto-start system (below): every boot would restart into it
  and every return would do it again.

### Auto-start at power-on

Highlight a system in the picker and press `A` to mark it as the one that
starts by itself at power-on (an `AUTO` tag appears in its card's top-right
corner; `A` again on it clears the mark; only one system can be marked).
On the next power-on the launcher goes straight into it, with no countdown.

It is deliberately **once per power-on**: the launcher notes Linux's
per-boot id (`/proc/sys/kernel/random/boot_id`) in
`~/.config/lisa-launcher/last-boot-id` the first time it starts in each
boot, *before* launching anything. A later start in the same boot - the
watchdog restarting the launcher after an emulator hangs, coming back from
the desktop, a `systemctl restart launcher` - therefore shows the picker
and never retries the emulator, which could be a corrupt install. A reboot
(`R`) or power cycle is a new boot, so it auto-starts again. Exiting the
emulator returns to the picker as usual.

The mark is per machine, in `~/.config/lisa-launcher/autostart` (the
system's `id`), not in `config.json`, which is shared and committed. If the
file is unreadable, names a system that is no longer in `config.json`, or
the boot id can't be read or noted, the launcher shows the picker. Delete
the file to clear the mark by hand. `A` on a card that restarts the Pi
(Aurora68, §11) does nothing and writes nothing, and a mark that somehow
names such a card is ignored. The logic is in `autostart.py`; its
tests, and the tests that drive the real launcher loop, are
`tests/test_autostart.py`, `tests/test_autostart_ui.py` and
`tests/test_launcher_autostart.py`.

## 4. Basilisk II (classic Mac OS, System 7.5.3)

Full install/build steps are in
`software/lisa-pi-launcher/SETUP.md` §4, not duplicated here. Installed
at `/usr/bin/BasiliskII` via `apt install basilisk2`, launched by the
launcher with no extra flags — see `config.json`.

**Set `frameskip 1` in `~/.config/BasiliskII/prefs`** (`provision.sh`
writes it for a new Pi). The default gives only ~11 screen updates per
second on a Pi 5, which makes the pointer and drawing jerky; `frameskip 1`
gives ~61/s. Details and what made no difference: §9.

**GPIO power button**: the button asks Basilisk II to show Mac OS's shut-down
dialog, which you answer (§2 above); the LED is lit while Basilisk II runs
(`basilisk-run-with-led.sh`, which `config.json` now launches). The
physical button has not been tried with it yet.

## 5. Mini vMac (classic Mac OS, System 6.0.8)

Full install/build steps (including the `-cpu x64`/`-ndp 1` flags and
why they're required) are in `software/lisa-pi-launcher/SETUP.md` §5,
not duplicated here. Installed at `~/minivmac-final/`, launched by the
launcher with a specific ROM and System 6 disk image — see
`config.json`.

**GPIO power button**: not wired up (§2 above): there is no safe way to ask
this fork to shut down from outside, and clicking its menu from outside does
not work in its full-screen mode. Shut it down from inside the guest.

## 6. Previous (NeXT Computer, NeXTSTEP 3.3)

Installed from a pre-built `.deb`, not built from source - the project's
GitHub/SourceForge source build needs SDL3 built from source on top of
CMake, and a pre-built package already exists for arm64:

```
curl -LO http://previous.nextcommunity.net/release/previous_4.4-0wmlive1_arm64.deb
sudo apt-get install -y ./previous_4.4-0wmlive1_arm64.deb
```

This pulls in `libsdl3-0` and the rest of its dependencies from Debian's
own repos automatically - no manual SDL3 build needed. The package also
**bundles NeXT ROM images** (`/usr/share/previous/Rev_3.3_v74.BIN`,
etc.) - no separate ROM sourcing required, unlike LisaEm/Basilisk
II/Mini vMac.

Previous has **no command-line flags at all** - `previous.1`'s man page
says so explicitly. Everything (machine type, ROM selection, boot
options, disk images, fullscreen) is configured interactively via an
in-app settings GUI (press **F12** while it's running), saved to
`~/.config/previous/previous.cfg`, and reloaded automatically on every
subsequent launch.

`config.json`'s `next` entry runs `previous-run-with-led.sh` (no
arguments) rather than `/usr/bin/previous` directly - it's the same
LED-on/LED-off wrapper pattern as `lisa-run-with-led.sh` for LisaEm,
lighting GPIO18 for as long as Previous is running so the LED signals
"the power button will do something" (the watcher sends Previous F10 -
see §2's `lisa-power-button-watcher.sh` section). The one-time
interactive setup below has to happen at the physical Pi (keyboard
required for a couple of steps) regardless of which of the two you
launch it with.

You'll need a NeXTSTEP disk image - not redistributed here. One-time
setup, at the Pi, with a keyboard attached:

1. Launch Previous from the picker (or run `/usr/bin/previous` directly
   for this first-run setup - the LED wrapper isn't required for setup,
   just for the LED). The settings GUI opens automatically on first
   launch.
2. Uncheck **Show at startup** - see the gotcha below, this alone isn't
   enough.
3. **System settings → Machine Type**: `NeXTstation` (not Turbo, not
   color) gave the best performance on a Pi 4.
4. **Boot Options**: set Boot device to `SCSI disk`; uncheck both
   `SCSI tests` and `Verbose test mode`.
5. **SCSI Disks**: add your NeXTSTEP disk image as `SCSI Disk 0`.
6. Click **Save config** (not just OK) to persist these to
   `~/.config/previous/previous.cfg`.
7. NeXTSTEP will pause waiting for a network config server (Ethernet
   isn't emulated) - press **Ctrl-C** to continue booting past that.
8. To shut down cleanly from inside NeXTSTEP, press **F10** (not a
   guest-OS shutdown menu item).

**Gotcha confirmed on real hardware (2026-09-23):** unchecking "Show at
startup" in the GUI and clicking Save config does *not* reliably persist
that one setting - the config dialog kept reopening on every launch
regardless. Previous has no command-line flag to suppress it either (the
man page is explicit: no CLI flags at all). Fix it directly in the saved
config file instead:

```
sed -i 's/^bShowConfigDialogAtStartup = TRUE/bShowConfigDialogAtStartup = FALSE/' ~/.config/previous/previous.cfg
```

After that, `previous.cfg` remembers everything (machine type, boot
options, disk path) and later launches from the picker boot straight
into NeXTSTEP with no dialog and no F12 needed - only the disk path
changes if you move the `.dd`/image file.

A separate, unexplained wrinkle also showed up during initial setup on a
Pi 4: launching `/usr/bin/previous` directly from the picker (via
`subprocess.run`, no wrapper) reliably exited after almost exactly 3
seconds *before* `previous.cfg` existed at all, with no crash/error in
its output - reproducible standalone via SSH too regardless of
`start_new_session`/env vars, but never once it had a saved config to
load. Once `previous.cfg` exists (from the one-time setup above),
launching it directly is stable. If this ever recurs on a fresh Pi,
deleting `~/.config/previous/` and redoing the one-time setup is the
known trigger to watch for, not something to chase as a launcher bug
first.

## 7. LinApple (Apple II / II+ / //e)

Installed from a pre-built `.deb` (github.com/linappleii/linapple
releases, an actively-maintained project - not the older abandoned
"linapple-pie" fork, whose changes have been merged upstream here):

```
curl -LO https://github.com/linappleii/linapple/releases/download/v3.0-beta-3/linapple-v3.0-beta-3-linux-arm64.deb
sudo apt-get install -y ./linapple-v3.0-beta-3-linux-arm64.deb
```

**Bundles its own Apple II ROMs** (built in, not separate files) - no
ROM sourcing needed at all, unlike every other emulator in this project.

### Two packaging gotchas on arm64/trixie (both confirmed 2026-09-23)

This is a beta release and its arm64 `.deb` has real packaging bugs on
current Debian trixie - both needed a manual fix after `apt-get install`
otherwise succeeded:

1. **`libSDL3_image.so.0` isn't even declared as a dependency**, despite
   the binary needing it. Install it separately:
   ```
   sudo apt-get install -y libsdl3-image0
   ```
2. **The binary is linked against `libzip.so.4`, which doesn't exist on
   trixie** (renamed to `libzip.so.5` - the `.deb`'s declared
   `libzip4 | libzip-dev` dependency lets `apt` install `libzip-dev`
   instead, which satisfies the *packaging* dependency check but not the
   actual *runtime* linker, since `libzip-dev` doesn't ship the old
   soname either). A compatibility symlink fixes it - libzip's C API
   (`zip_open`/`zip_fopen`/`zip_fread`/etc.) has stayed stable across its
   soname bumps for years, so this is low-risk despite looking hacky:
   ```
   sudo ln -sf /usr/lib/aarch64-linux-gnu/libzip.so.5.5 /usr/lib/aarch64-linux-gnu/libzip.so.4
   sudo ldconfig
   ```

Verify both are fixed with `ldd /usr/bin/linapple | grep "not found"` -
it should print nothing.

### Total Replay (a ready-to-boot game library)

[Total Replay](https://archive.org/details/TotalReplay) is a single
ProDOS hard-disk image (`.hdv`) bundling hundreds of native Apple II
games behind a menu - much more convenient for a kiosk than sourcing
individual floppy images:

```
curl -L -o ~/TotalReplay_v6.1.hdv "https://archive.org/download/TotalReplay/Total%20Replay%20v6.1.hdv"
```

`config.json`'s `apple2` entry launches straight into it via
`linapple-run-with-led.sh` (§2's LED wrapper), forwarding all arguments
to the real binary:
```
["/home/wottle/lisa-mini-pi/software/lisa-pi-launcher/linapple-run-with-led.sh", "--hd1", "/home/wottle/TotalReplay_v6.1.hdv", "--autoboot", "--fullscreen"]
```

`linapple --help` lists the full flag set if you want a different boot
disk/hard disk instead - `-1`/`-2` for floppy drives 1/2, `--hd1`/`--hd2`
for hard disks (Slot 7), `-a`/`--autoboot`, `-f`/`--fullscreen`.

## 7.5. GSplus (Apple IIgs, GS/OS)

GSplus is a KEGS-based Apple IIgs emulator with an SDL3 front end
([github.com/digarok/gsplus](https://github.com/digarok/gsplus),
GPL-3.0). `provision.sh` installs it (skip with `--skip-gs`).

**Install.** The project publishes an official Linux arm64 build, and it
needs only the system SDL3 (`libsdl3-0`, in Debian 13). `provision.sh`
downloads release v1.38.0, checks it against a pinned SHA-256 and unpacks it
into `~/gsplus`. I ran that build as it comes, with no compiling. I did not
build it from source.

**Files you supply** (never redistributed here; see the ROM check under
"Sound" below if the screen shows only `@` characters), at the paths
`config.json` passes to it:

- `~/ROM.01`: an Apple IIgs ROM 01 (128 KB). GSplus also accepts a 256 KB
  ROM 03; I could not test one.
- `~/gsos.hdv`: a bootable GS/OS hard-drive image, mounted as slot 7.

GSplus can also pick these in its own F4 menu.

**How it is launched.** `gsplus-run-with-led.sh` lights the LED, runs
GSplus with `-rom` and `-s7d1` from `config.json`, and **discards GSplus's
output**. That matters: when the emulated machine touches hardware GSplus
does not implement, it prints one line per access, which came to about 400 MB
of log in a minute. `~/gsplus/config.kegs` holds only `fullscreen = 1` and
`g_status_enable = 0` (the status line at the bottom of the screen is off).

**Keys.** F4 opens the config menu, F5 shows or hides the status line, F6
cycles the speed, F11 toggles fullscreen and Ctrl+F12 resets the IIgs.
Plain F12 does nothing in GSplus itself, so `gsplus-run-with-led.sh` adds an
F12 quit, as LisaEm and LinApple have: while GSplus runs it also runs
`xbindkeys` with F12 bound to the window close below (installed by
`provision.sh`; without `xbindkeys` GSplus still runs, just without the F12
quit). That key grab lives only as long as the GSplus session, so it cannot
swallow the F12 that LisaEm and LinApple use.

Closing its window is how GSplus quits: `wmctrl -x -c gsplus.gsplus`
(confirmed under the real launcher), which is also what the front power
button runs (the physical button itself is not yet tried). Alt+F4 closes it
too (my report, under the launcher, 2026-11-25).

**What I tested (Pi 5, 4 GB, 2026-11-25; my reports and screen captures).**
ROM 01 and a 32 MB GS/OS 6 hard-drive image boot to the Finder at
1024x768. At the idle Finder the status line showed about 300 MHz of
emulation capacity against its 16 MHz limit (the real IIgs runs at 2.8 MHz).
The mouse and keyboard work.

**Sound (Pi 4, 2026-11-29):** GSplus plays through the HDMI audio path in
§10; the author confirmed it has audio. A first run showed only a screen
of `@` characters until the ROM was replaced: one ROM 01 dump had its last
12 bytes (the CPU vector table, including the reset vector) zeroed, so the
emulated CPU jumped to address 0 and never drew anything. GSplus printed no
error about it. A good ROM 01 ends with `62 fa 74 c0` (reset vector $FA62 and
IRQ vector $C074); `tail -c 16 ~/ROM.01 | od -An -tx1` shows it. With a good
128 KB ROM 01 and a 32 MB `/GSHARDDRIVE` ProDOS-order image (`.hdv`, 65,535
blocks), it boots to the GS/OS Finder. A `.po` image also loads; the
`Live.Install.po` from the System 6.0.4 download is the installer, not a
ready desktop.

**What I did not test:** a ROM 03 on the Pi, joysticks, and the physical
power button.

**Standard input.** GSplus has a debugger console whose thread reads standard
input, and `launcher.service` gives its children a terminal as standard
input. With that attached, closing GSplus's window closed it on screen but the
process never finished shutting down, so the picker never came back; the
wrapper now starts it with `</dev/null`. (I first suspected the close request
was reaching the picker's window; the evidence did not support that.)

**One disk image hung GS/OS at the watch cursor.** The debugger showed a
driver on it waiting forever for a card in slot 4, which GSplus does not
emulate; it was not a fault in GSplus or the Pi. A plain GS/OS hard-drive
image booted normally.

**The picker.** A sixth system wraps the picker onto a second row. The panel
is now centred for however many rows there are; before that, a sixth card
pushed the footer off the bottom of the screen. Five systems look exactly as
before.

## 8. Custom boot splash

Raspberry Pi OS's boot splash (the image shown between the rainbow-square
firmware screen and the kiosk actually starting) is Plymouth, using the
stock `pix` theme. That theme's script
(`/usr/share/plymouth/themes/pix/pix.script`) auto-scales and centers
whatever `splash.png` it finds in its own theme directory to fit the
actual connected display — so `software/boot-splash/splash.png` doesn't
need to exactly match any particular panel's resolution, just its
approximate aspect ratio (it's 1448x1086, 4:3, matching the 1024x768
target panel).

```
sudo software/boot-splash/install.sh
sudo reboot
```

The script backs up the stock image to
`/usr/share/plymouth/themes/pix/splash.png.orig` (once — it won't
overwrite an existing backup) before installing the custom one, and runs
`update-initramfs -u` afterward, which is required on current Raspberry
Pi OS (`auto_initramfs=1` in `/boot/firmware/config.txt`) — Plymouth
reads its theme files out of the initramfs image at early boot, not
directly off the live root filesystem, so a plain file copy alone
doesn't take effect until the initramfs is rebuilt.

It also idempotently adds `splash`, `quiet`, and
`plymouth.ignore-serial-consoles` to `/boot/firmware/cmdline.txt` if
they're missing — confirmed on real hardware (2026-09-27) that without
`splash`/`quiet`, Plymouth never engages at all and boot just shows raw
kernel/systemd text instead of this image, and separately that Plymouth
disables its graphical splash whenever it detects a serial console
(`console=serial0,115200`, part of this cmdline by default), which is a
sensible default for a headless Pi but wrong for this kiosk.

To revert to the stock Raspberry Pi splash:

```
sudo cp /usr/share/plymouth/themes/pix/splash.png.orig /usr/share/plymouth/themes/pix/splash.png
sudo update-initramfs -u
```

### Disabling the rainbow firmware splash

Before Plymouth (or even Linux) starts, the Pi's GPU firmware briefly
shows a rainbow-square diagnostic test pattern. That screen is rendered
directly by the firmware, not from an image file, so there's no supported
way to replace it with custom art — only to skip it. Add this to
`/boot/firmware/config.txt`, in the global section above the
`[cm4]`/`[cm5]`/`[pi5]` platform-specific sections (e.g. right after
`arm_boost=1`):

```
disable_splash=1
```

With it set, boot goes straight from a brief black screen into the
Plymouth splash above instead of showing the rainbow test pattern first.

## 9. Display mode and performance (Pi 5 + iPad 3/4 panel)

Findings from a diagnosis session on 2026-11-21: a Raspberry Pi 5 (4 GB,
Debian 13, kernel 6.18) driving an iPad 3/4 panel (2048x1536 native)
through an HDMI controller board (make/model not recorded). Everything
below was measured on that one build unless marked otherwise.

**Display mode.** The Pi is driven at **1024x768@60**, not the panel's
native 2048x1536, and the controller board upscales it (the panel's EDID
lists 1024x768 at 60 and 75 Hz). `system/xsession-launcher.sh` does this
with `xrandr` before the launcher starts. Reasons: every emulator here is
set up for 1024x768 (so they render 1:1, with no software scaling) and the
Pi pushes a quarter of the pixels. I judged the picture good by
eye; edge cropping and sharpness against native were not recorded
separately. The console and boot splash still appear at the native mode.
To use native instead, run `scripts/display-mode.sh native` and restart
the kiosk (`display-mode.sh 1024` goes back; `status` shows what is set).

**Ruled out as the cause of slowness:** throttling or undervoltage
(`get_throttled` = `0x0` throughout, 47-57 °C), the CPU clock (1.9 GHz idle,
2.4 GHz within seconds of load under `ondemand`), the HDMI mode, GPU
acceleration (glamor on V3D; Basilisk II uses the OpenGL renderer) and the
SD card (93 MB/s sequential, 0.3 ms random 4 KB reads).

**Fixed:**

| Problem | Cause | Fix |
|---|---|---|
| Launcher didn't fill the 2048x1536 screen | fixed 1024x768 layout | `theme.apply_scale()` (whole-number scale, centred); a no-op at 1024x768 |
| Launcher ~48.5% of a core when idle | full-frame redraw 30x/s | `redraw.py`: repaint only on change (~2-3% idle) |
| Basilisk II mouse and drawing jerky | `frameskip` default 0 = ~11 updates/s | `frameskip 1` = ~61/s (0, 1 and 6 tried) |
| LisaEm showed 1/4 of the screen | `hidpi_scale=200` in `~/.lisaem` | `hidpi_scale=100` at a 1024x768 output |
| LisaEm picture pushed down 43 px and clipped, pointer "escapes" at the edges (intermittent, ~half of launches) | centred from the frame rectangle (sometimes 815 px tall); mouse released in the margins | local patch to `lisaem_wx.cpp`: centre from the client area, clamp the pointer in Fill mode (see SETUP.md Known gaps) |

The Basilisk II rate was measured with an `LD_PRELOAD` shim counting
`SDL_RenderPresent` calls per second while injected mouse motion circled
on the guest, on a scratch copy of the disk image. The software renderer,
`sdl_vsync false`, `idlewait true` and `screen win/1024/768` all stayed at
~11/s.

**My impressions after the changes:** Basilisk II "looked great",
Mini vMac "seems better", Previous "working well", LisaEm "looks great".
LinApple was not checked. These are impressions, not benchmark scores.

**Not verified:** the controller board's scaling quality; sustained load
or temperature with the case closed; the 5 V supply under heavy load; a
Pi 4 at this mode; the Apple II emulator; the kernel `video=` route; and
Speedometer scores (one run under synthetic mouse input left the guest
unresponsive for over a minute, cause unknown - possibly the harness).

**Native-resolution trial (2026-11-21).** Basilisk II with `frameskip 1`
at the panel's native 2048x1536 held ~60 screen updates/s (measured, same
method as above) in all three of: the default 2x upscale, `scale_nearest
true` + `scale_integer true` (crisp pixel doubling; looks like the 1024x768
layout at twice the size) and a guest running at native size
(`screen dga/2048/1536`; very small UI, lots of workspace, some 33 ms
gaps). The default upscale looked slightly soft. So the slowness was never
the resolution. `display-mode.sh native` sets up the crisp variant. **Outcome:
I tried native on the panel and went back to 1024x768** - the UI
is too small at native resolution. Also seen: Mini vMac (a fixed 1024x684
build) showed as a small centred window; and LisaEm's "Fill 1024x768" mode
(`vidmod_fill1024`) draws a 1024x728 bitmap scaled by `hidpi_scale`, i.e.
2048x1456 on the 1536-tall screen - measured 40 px margins above and below,
and the pointer stops controlling the Lisa while it is in them (the source
only delivers the mouse while it is over the picture, `mouse_in_crt`). The
same code leaves 20 px margins at 1024x768 (the mouse there was not
tested). Previous and LinApple were not checked at native. Making native
usable would need a Mini vMac rebuild with `-mf 4` (not done). A LisaEm
patch that clamps the pointer to the picture edge and centres from the
client area was made for the 1024x768 case (see the table above); it was
not tested at native.

## 10. Audio (HDMI audio through the LCD controller board)

Findings from 2026-11-29 on the Pi 4 build (hostname `pilisa2`, Raspberry Pi
OS / Debian 13, kernel 6.18). The Pi runs plain ALSA: no PulseAudio, no
PipeWire. Its sound cards are two HDMI outputs (`vc4hdmi0`, `vc4hdmi1`) and the
3.5 mm headphone jack (`Headphones`, card 2). The LCD controller board is on
`HDMI-A-2`, which is `vc4hdmi1`; its EDID advertises stereo LPCM at 32, 44.1 and
48 kHz (`/proc/asound/card1/eld#0`). A mono speaker is plugged into the
board's headphone port. The author judged the HDMI path "good" after first
trying the Pi's own headphone jack (a PWM output, right channel only).

**Default output.** `/etc/asound.conf` makes HDMI audio on `vc4hdmi1` the
system default and mixes both source channels into both outputs, because the
speaker is mono:

```
pcm.hdmi_hw {
    type plug
    slave.pcm "hw:vc4hdmi1,0"
}
pcm.hdmi_mono_chmap {
    type route
    slave {
        pcm "hdmi_hw"
        format S16_LE
        channels 2
    }
    ttable.0.0 0.5
    ttable.0.1 0.5
    ttable.1.0 0.5
    ttable.1.1 0.5
    chmap [ "FL FR" ]
}
pcm.!default {
    type plug
    slave.pcm "hdmi_mono_chmap"
}
ctl.!default {
    type hw
    card vc4hdmi1
}
```

It is system-wide on purpose, so the kiosk session and anything else started
at boot get the same default. ALSA reads the file each time a program opens a
sound device, so only programs already running need relaunching. Check it with
`speaker-test -D default -c 2 -t sine -l 1` (it should name the channels Front
Left and Front Right). HDMI has no volume control on the Pi side, so volume is
set on the panel board or inside the guest.

`provision.sh` installs this file (step 10.5) from
`software/lisa-pi-launcher/system/asound.conf.in`, choosing `vc4hdmi0` or
`vc4hdmi1` from whichever HDMI port has a display connected (it falls back to
`vc4hdmi1`, `HDMI_AUDIO_CARD=` overrides it). It will not replace an existing
`/etc/asound.conf` that differs: it prints how to compare instead. Use
`--skip-audio` if your sound is not the LCD controller board's HDMI output. The
script's audio step has been syntax-checked and its card detection tried
against a fake sysfs tree, but I have not yet run `provision.sh` end to end
with it on a fresh Pi.

Three properties of the HDMI device shaped that file:

- **One program at a time.** The device has a single subdevice, and `dmix`
  cannot be used on it (it only accepts the format `IEC958_SUBFRAME_LE`, which
  `dmix` does not support; opening it that way fails with "Invalid argument").
  The first program to open it locks everyone else out ("Device or resource
  busy"). The launcher picker did exactly that, because `pygame.init()` also
  opens the sound device, so it held HDMI audio for as long as it ran and
  every emulator's own open failed. `launcher.py` now calls
  `pygame.display.init()` and `pygame.font.init()` instead. This was hidden
  while the headphone jack was the default (that card has 8 subdevices and
  shares), and only appeared when the picker was restarted under the HDMI
  default. Anything new that opens audio in the picker would bring it back.
- **The channel map.** The device reports its channel map as `FL FL`. SDL3
  programs (GSplus) reject a map with a duplicate position and then fail to
  open audio ("Couldn't configure targetting any SDL supported channel
  number"); SDL2 programs never check it. The `route` layer with `chmap`
  reports `FL FR` instead. The map has to be written as a quoted string
  (`[ "FL FR" ]`): `[ FL FR ]` was read as two one-channel maps and
  `[ [ FL FR ] ]` failed to open.
- **Format.** A `plug` in front of the hardware converts to
  `IEC958_SUBFRAME_LE`; `route` itself needs a linear format, hence the
  `format S16_LE` slave.

**Results (author's report, 2026-11-29):** sound works in Basilisk II (Mac OS 7),
LinApple (Apple II), Previous (NeXTSTEP), LisaEm and GSplus, all through that
default. Basilisk II, LinApple and LisaEm were re-checked after the
route-based config above; Previous was confirmed earlier, under the
headphone-jack default, and has not been re-tested since. Mini vMac (Mac
OS 6) has none (below).

**LisaEm.** The audio it has is the floppy and power-switch click sounds,
played with `wxSound` (it does not emulate Lisa speaker audio). The wxWidgets
3.2.1 built earlier was configured without SDL (`wxUSE_LIBSDL 0`), so `wxSound`
fell back to its OSS backend and opened `/dev/dsp`, which does not exist on
this Pi (no OSS emulation; `alsa-oss` is not in the repository). The fix is to
build wxWidgets with its SDL backend. `provision.sh` now does this (it installs
`libsdl1.2-dev`, passes `--with-sdl`, and rebuilds an existing wx or LisaEm that
was built without SDL); by hand, on the Pi where I did it:

```
sudo apt install -y libsdl1.2-dev     # on Debian 13 this wraps SDL2 (sdl12-compat)
cd ~/wx-build/wxWidgets-3.2.1 && mkdir build-gtk-sdl && cd build-gtk-sdl
../configure --with-gtk --enable-unicode --disable-debug --disable-shared \
  --without-expat --disable-richtext --with-libpng=builtin \
  --with-libjpeg=builtin --with-libtiff=builtin --with-libxpm=builtin \
  --with-sdl --prefix=/usr/local/wx3.2.1-gtk-sdl
make -j4                               # same flags as the earlier build, plus --with-sdl
```

Then relink LisaEm against it with that build's own `wx-config` first on the
`PATH` (nothing is installed into `/usr/local`):
`PATH=<dir holding build-gtk-sdl/wx-config>:$PATH ./build.sh clean build`
(225 s). The new binary links `libSDL2` and `libasound`; the old one linked
neither. Check `wx-config --libs` shows `-lSDL2`. The previous binary was kept
at `~/lisaem-backup-20261129-presound/lisaem`.

**Mini vMac.** No sound: this build was compiled with sound off
(`MySoundEnabled 0` in `~/minivmac-erich/cfg`), and the binary has no audio code
in it (it links only X11). A rebuild with sound enabled would be needed; I have
not tried it. Not a priority.

## 11. Aurora68 (bare-metal Lisa, optional)

[Aurora68](https://github.com/farsonic/aurora68) (branch `lisa`; my fork is
[`wottle/aurora68`](https://github.com/wottle/aurora68)) runs a Lisa on the
Pi with **no Linux underneath**: the Pi's firmware starts Aurora68's own
kernel instead of Linux, and it emulates the Lisa directly. That is different
from LisaEm (§1), which runs as a program on Linux. The whole Pi restarts to
get into Aurora68 and restarts again to get back, so it has its own card in
the picker, "AURORA68", and its own ProFile; the two do not share a disk.

**Status (2026-12-18): unit-tested, and run on my Pi 3B and my Pi 4B, where it works.**
The launcher, the scripts and `provision.sh` have tests that run against a fake
boot partition. On the Pi 4B I have run it from the picker: the card restarts the
Pi into Aurora68, the Lisa Office System runs, turning the Lisa off (from Lisa OS,
or with the front-panel button) returns to the picker, and Aurora68 joins my
Wi-Fi with the network the launcher handed it. I did not write down the
individual bench checks one by one, so everything below marked *to confirm*
stays marked until I do.

### Which boards

- **Pi 3 (B, B+ and A+):** Aurora68's Lisa mode runs on a Pi 3 (its author
  tested a 3A+; the 3B and 3B+ are listed there as not yet tried).
- **Pi 4B:** supported from 2026-12-18, with the kernel of Aurora68's `pi4` branch (its USB keyboard and
  mouse through the VL805, and its card reader; an older kernel starts on a Pi 4 and can read neither, and
  the picker cannot tell which kernel is on the card). On my Pi 4B that kernel reached the Lisa Office
  System desktop with the card read and written, a mouse and a keyboard, and 1024x768. The monitor has to
  be on **HDMI0**, the port next to the USB-C power connector: the far port shows only the firmware's
  rainbow square. Not tried from the picker yet, only by hand with `tryboot`; the return to Linux
  (`lisa.off=restart`) and the Wi-Fi are not tried on it either.
- **Pi 400 and CM4:** the same chips as a Pi 4B, never tried; the card stays hidden and `provision.sh`
  refuses.
- **Pi 5:** no support. A Pi 5 port is a much larger job.

### Setting it up

1. On a computer, build the card folder from Aurora68's source with
   `tools/lisa/mkcard.sh` (its `docs/31-lisa-build.md` goes through the build,
   the ROMs and the disk). I do not commit Aurora68's kernel here.
2. **Before copying it, run `sh get-firmware.sh` inside that folder** (on that
   computer, never on the Pi's `/boot/firmware`). It fetches the Wi-Fi firmware
   Aurora68 needs, the pinned version with its SHA-256 checked (see "Wi-Fi"
   below); the installer copies from that folder's `wifi-firmware/` only the
   set for the Pi it runs on, and none of the Raspberry Pi boot files the script
   also fetches. Skipping this step leaves the Wi-Fi unable to join.
   Copy that folder to the Pi and run
   `~/lisa-mini-pi/scripts/provision.sh --aurora68-card ~/lisa-card`
   (the rest of `provision.sh` is as usual; without the flag nothing about
   Aurora68 is touched). It refuses on an unsupported board before it
   installs anything. Or run `scripts/aurora68-install.sh install ~/lisa-card`
   on its own.
3. Put your own Lisa ROMs (found by part number in the file name: 341-0175,
   341-0176, 341-0290, 342-0172) and your disk (the Office System images, or
   the `lisa-profile.dc42` and `lisa-pm.bin` from `build-lisa-os.sh`) in
   **`/boot/firmware/` itself**.
4. Restart the launcher (or the Pi). The AURORA68 card appears.

Where things go, and why: Aurora68's card code looks only in the **root of
the first FAT partition**, and on Raspberry Pi OS that is `/boot/firmware`,
the partition Linux boots from. So its data (ROMs, ProFile, clock files, its
log) sits in that root; none of those names clash with Raspberry Pi OS's.
Its boot files go in `/boot/firmware/aurora68/` (kernel, `cmdline.txt`,
`aurora68.cpio`, a copy of the board's DTB), and `/boot/firmware/tryboot.txt`
is Aurora68's `config.txt` plus `os_prefix=aurora68/`. Two costs: Aurora68
writes to the partition Linux boots from (a bad write could damage
`config.txt`, so `provision.sh` keeps copies of `config.txt` and
`cmdline.txt` in `/boot/firmware/aurora68/backup/` once), and that partition
is about 512 MB, so a very large ProFile may not fit.

**Never run Aurora68's `get-firmware.sh` on this Pi.** It downloads firmware
into the card's root and would replace the firmware Linux boots with. The
installer copies none of the card folder's firmware files.

### Getting in, and getting back

- **In:** choose the AURORA68 card and confirm the dialog. The launcher runs
  `aurora68-boot.sh`, which checks the board and that every file is in place
  (it refuses, and the picker shows LAUNCH FAILED, rather than restarting into
  something that will not boot), then restarts with
  `systemctl reboot --reboot-argument="0 tryboot"`. That is a *one-shot*
  restart: the firmware reads `tryboot.txt` for that one boot only.
- **Back:** when Lisa OS turns itself off, Aurora68 restarts the Pi (its
  `lisa.off=restart` option, which the installer adds to Aurora68's
  `cmdline.txt`) and Linux boots to the picker. A power cut or a plain power
  cycle also comes back to Linux, because tryboot lasts one boot. This needs
  a kernel with that option (my branch `lisa-linux-return` in the Aurora68
  fork; not yet merged or tested). Without it, a Lisa that has turned itself
  off just waits, and a power cycle brings you back.
- It can never be the auto-start system (§3).

### Wi-Fi

Linux is not running while Aurora68 is, so it cannot lend its connection; Aurora68 joins the network
itself, with its own driver. What the setup does is hand it the Pi's network so I do not type it twice:

- **The network, before every restart.** `aurora68-boot.sh` runs `aurora68-wifi-sync` (root's; the
  installer puts it in `/usr/local/sbin` with a sudoers entry for that one command, for the user who runs
  the picker, as is `aurora68-restart`). It reads the Wi-Fi connection NetworkManager has up (else the first saved one) and writes
  `wifi.ssid="NAME" wifi.psk="PASSWORD" wifi.country=XX` into Aurora68's `cmdline.txt`, replacing what was
  there and removing `wifi=off`. Every other word and its spacing is kept; the first version of the file is
  saved once as `aurora68/backup/cmdline-before-wifi.txt`; Linux's own `cmdline.txt` is never touched. A
  change of network on the Linux side follows at the next launch.
- **The chip's firmware, once, and only the exact files Aurora68 pins.** Aurora68 joins a WPA2 network with the
  chip firmware's own WPA handler, which is in Cypress 7.45.241 (what its `tools/get-firmware.sh` pins by
  SHA-256) and not in the 7.45.265 that Raspberry Pi OS trixie ships: with that one the chip starts, scans and
  picks my network and never joins (`[WIFI] this firmware has no WPA supplicant` in `aurora68.log`; I lost an
  afternoon to it on the Pi 4). So the installer copies a Wi-Fi file into `/boot/firmware/wifi-firmware/` only if
  its SHA-256 matches, from the card folder's own `wifi-firmware/` first, then from Linux's `/lib/firmware` (an
  older Raspberry Pi OS has the pinned version), and says which file did not match. **To get the right files,
  run `sh get-firmware.sh` inside the card folder on the computer that made it, before copying the folder to
  the Pi: never on the Pi's `/boot/firmware`.** That script also fetches Raspberry Pi boot files, which would
  replace the firmware Linux boots with; the installer copies none of those, only the Wi-Fi set for this board
  (Pi 3B: 43430; 3B+, 3A+ and 4B: 43455).
- **What it leaves alone, and says so in `~/aurora68-boot.log`:** a network that is not WPA2-PSK or open
  (a WPA-Enterprise login cannot be one word), a name over 32 bytes, a password not 8 to 63 characters, a
  double quote or control character in either (one cmdline word cannot hold it), and a Pi with no saved
  Wi-Fi. A failure never stops the restart. To keep my own `wifi.*` words, I create an empty
  `/boot/firmware/aurora68/wifi-sync.off`.
- **The password is in plain text** on the boot partition, readable by anyone who has the card (it is in
  the Pi's NetworkManager files too). The helper never prints it.

Status (2026-12-18): the scripts have unit tests against a fake NetworkManager and a fake boot
partition. On my Pi 4B, from the picker, the network was handed over and Aurora68's Wi-Fi joined it (the
launcher's log says what was handed over, never the password). Not tried: a Pi 3 with Wi-Fi on, and a
network that is open, or not WPA2-PSK.

**If the Wi-Fi joins and everything is still slow, look at the DNS.** The FujiNet's fetches (Lisa Store) took
about 20 seconds each on my network, with the Pi nearly idle. The first DNS server my router hands out
answered from a different address than the one it was asked on, so a resolver that connects its UDP socket
(Aurora68's, and Linux's: the same Pi, in Linux, took a flat 5 seconds for every lookup) drops the reply and
waits out a timeout. Neither is a fault of the Pi: put a server that answers from its own address first in the
router's DHCP list, or fix that server. To see it, add `lisa.logtime=on` to Aurora68's `cmdline.txt`: each
line the FujiNet's card logs then starts with the time, and a fetch's `OPEN` to its `HTTP done` is its
length. Aurora68's docs/08 item 199 has the measurements.

### The front-panel button and its LED

The wiring in section 2 (the button on GPIO17, the LED on GPIO18) also works inside Aurora68. Add
`lisa.button=17,18` to `/boot/firmware/aurora68/cmdline.txt` (the installer does not add it: a Pi without
that wiring would be driving two pins for nothing). A press then does what F10 does: Lisa OS puts everything
away and turns itself off, and with `lisa.off=restart` the Pi returns to Linux and the picker; pressed while the
Lisa is off, the Lisa starts. The LED is lit while the Lisa is on. On my Pi 4B the button was lit while the Lisa
ran and pressing it shut the Lisa down. Not tried: a Pi 3, or a press while the Lisa is off. Aurora68's
docs/08 item 198 has the rest (a button to ground and an LED to 3.3 V are `lisa.button=27l,22l`).

### To confirm on the bench

That a Pi 3's firmware honours `0 tryboot` (Raspberry Pi's documentation
describes it for the Pi 4 and 5 bootloader and does not say; it has since worked
on my Pi 3B and on my Pi 4B); that `os_prefix` also applies to `cmdline.txt`, the
initramfs and the DTB (it did, on both); and that Aurora68 runs under Raspberry
Pi OS's newer firmware (it did on both).

**The restart from the kiosk, found on the Pi 4 on 2026-12-18:** systemd 257's
`systemctl reboot --reboot-argument=...` writes `/run/systemd/reboot-param`
itself, as whoever runs it, and an ordinary user is refused ("Failed to write
reboot parameter file: Permission denied"), whatever polkit allows. So the
picker runs a small root helper, `aurora68-restart`, through a sudoers entry
for that one command (installed by `aurora68-install.sh`, with the Wi-Fi helper
in the same sudoers file). The polkit rule's `set-reboot-parameter` line is not
what makes it work and can stay; `aurora68-boot.sh` falls back to plain
`systemctl` where the helper is not installed. The log, `~/aurora68-boot.log`,
now says why a restart failed.

And the Wi-Fi's: that `sudo -n aurora68-wifi-sync` works from the kiosk's session, and that
Aurora68 joins with the firmware copied from Linux.

### If it does not come back

Power-cycle the Pi: tryboot lasts one boot, so Linux returns. If
`/boot/firmware` looks damaged, `fsck.vfat -n` it from another computer and
restore `config.txt` and `cmdline.txt` from `aurora68/backup/`. Aurora68's own
log is `aurora68.log` in the root, and its kernel log is on the serial pins
(115200 8N1).

### Licences

Aurora68's kernel is Emu68-based (MPL-2.0). Once Aurora68's Pi 4 USB work builds the
GPL-2.0-only `frf_xhci.c` into it, any kernel binary you hand to someone
carries GPL source obligations. This repo ships no Aurora68 binary.
