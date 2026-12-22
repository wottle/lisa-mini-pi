# Lisa Boot Launcher

A fullscreen Raspberry Pi kiosk app styled after the Apple Lisa's hardware
self-test/startup screen. Appears immediately after boot and lets you pick
which vintage computer environment to start (currently LisaEm; Basilisk II
planned).

See `docs/superpowers/specs/2026-09-16-lisa-boot-launcher-design.md` for
the full design rationale.

## Running it standalone (development)

```
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python3 gen_icons.py   # only needed once, or after changing an icon
python3 launcher.py
```

Press Escape... actually there is no Escape/quit binding by design (it's a
kiosk); use Ctrl+C in the terminal you launched it from during development,
or `S`/`R`/`Q` to shut down/reboot/switch to the full desktop on real
hardware. `Q` goes to the desktop (`lightdm`) if the machine has one, and
opens a full-screen terminal (`xterm`, inside the kiosk's own X session)
if it does not (Raspberry Pi OS Lite); see `session.py`. The desktop's way
back is `system/back-to-kiosk.desktop`; from the terminal, type `exit` and
the picker returns. For the desktop path the polkit rule in `system/` must
be installed (`provision.sh` does it) or the start is refused and the
kiosk just respawns via `Restart=always`.

## Wi-Fi (optional)

The picker works the same with no network. A small Wi-Fi icon sits in the panel's top-right corner: the network's
name beside it when connected, struck through when not. Press `W` or click the icon to open the Wi-Fi screen: the
networks in range (strongest first, a lock on secured ones), choose one with the arrow keys and Return or the
mouse, type its password (shown as stars; Tab or SHOW toggles), and it joins; FORGET (or `F`, then Return) removes
the connected network; Escape or BACK returns. Set the Wi-Fi country when preparing a card (Raspberry Pi Imager, or
`sudo raspi-config nonint do_wifi_country US`): Raspberry Pi OS keeps the radio off until it is set. NetworkManager keeps the network, so it is joined again after a reboot, and
Aurora68 gets it from the Pi (`aurora68-boot.sh`). The calls (`nmcli`) run on a background thread (`wifi.py`,
`wifi_worker.py`); the screen is `wifi_state.py` (what it holds) and `wifi_view.py` (how it looks). The kiosk's user
needs `system/11-lisa-launcher-wifi.rules` (polkit; `provision.sh` installs it). Design:
`docs/superpowers/specs/2026-12-21-wifi-picker-design.md`.

## Configuration

Edit `config.json` to add/remove systems. Each entry needs `id`, `name`,
`subtitle`, `icon` (path to a PNG), and `command` (an argv list, not a
shell string) that blocks until the emulator exits. Two optional fields:

- `only_if`: a path, or a list of paths; the entry is hidden unless all of them exist (`$HOME` and `~`
  expanded). Keeps `config.json` identical on every Pi while a card for
  something not installed on this one simply does not appear.
- `restarts`: `true` when the command restarts the whole Pi (the AURORA68
  card, `aurora68-boot.sh`). Return or a click then asks for confirmation
  first, and the entry cannot be marked for auto-start.

## Controls

- Left/Right arrow: change selection
- Enter: launch the selected system (a system that restarts the Pi asks
  for confirmation first)
- S: shut down the Pi
- R: reboot the Pi
- Q: switch to the full Raspberry Pi Desktop (see the caveat above); an
  "Emulator Launcher" desktop icon returns to the kiosk
- A: mark the highlighted system to start automatically at power-on, or
  clear the mark if it is already the marked one (see below)

## Auto-start at power-on

Press `A` on a highlighted system and it gets a small `AUTO` tag; the next
time the Pi powers on, the launcher goes straight into that system.
Pressing `A` on another system moves the mark, and pressing it on the marked
one clears it. With nothing marked the launcher shows the picker, as before.

- It happens **once per power-on**. If the launcher restarts later in the
  same boot (the watchdog restarting it after a hang, coming back from the
  desktop), it shows the picker and does not try the emulator again, so a
  broken install can't loop.
- Exiting the emulator returns to the picker.
- The setting is per machine, in `~/.config/lisa-launcher/autostart` (the
  system's `id` from `config.json`); `last-boot-id` in the same folder notes
  which boot already started. Deleting `autostart` clears the mark.
- A mark for a system that is no longer in `config.json`, an unreadable
  file, or a Pi where the boot id can't be read all mean "show the picker".

## Running the tests

```
python3 -m pytest
```

## Installing as the boot-time kiosk

See `system/launcher.service` and the "Display/session integration"
section of the design spec for the minimal-X11-session autostart setup.
