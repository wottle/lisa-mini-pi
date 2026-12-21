# Wi-Fi from the launcher — design

## Intent

The owner builds one SD card image with everything installed except the Wi-Fi of the place the machine will be
used in. At that place he powers it on, joins the local network from the launcher, and carries on. Most of the
emulators run fine with no network, so this is a convenience, never a gate: the picker must work exactly as
today with no Wi-Fi, no adapter, or a failed connection.

What he asked for, in his words: a `W` key, or "a small wifi icon in the corner that would show the current wifi
network with the option to connect to another"; "a cross through it if no wifi is connected"; **no banner**. A
keyboard will normally be attached; running the machine with the mouse only, "an optional on-demand on-screen
keyboard", is a nice extra.

## Goals

- A small Wi-Fi icon in the picker's top-right corner (title row of the panel). Connected: the icon with the
  network's name beside it. Not connected (or no adapter, or NetworkManager not running): the icon struck through,
  no name. Clicking the icon, or pressing `W`, opens the Wi-Fi screen.
- The Wi-Fi screen: the current network at the top; below it the networks in range, strongest first, each with
  signal bars and a lock mark if secured; choose one with the arrow keys and Enter, or by clicking it. A secured
  network asks for its password (typed, shown as `*`, with a SHOW toggle). A progress line while it connects,
  then success or a plain reason for failure. FORGET removes the saved network. BACK / Escape returns to the
  picker.
- Everything on that screen works with the keyboard alone and with the mouse alone (the on-screen keyboard
  below makes "mouse alone" complete).
- The network it joins is saved by NetworkManager, so it comes back after a reboot. Aurora68 needs nothing: the
  existing `aurora68-boot.sh` already hands the Pi's current network to it before every restart.

## Non-goals

- No banner, no pop-up, no automatic opening of the Wi-Fi screen at boot or at launch. The icon is the only sign.
- No hidden-network entry, WPA-Enterprise, captive-portal sign-in, static addresses, Ethernet settings, VPN. (A
  hidden network is the first thing to add later: an "OTHER NETWORK..." row that asks for the name.)
- The launcher keeps no passwords of its own and writes none into a config file, the repo or a log.

## Anti-goals (a failure even if it works)

- Anything that delays the picker's start-up or makes it stutter: no Wi-Fi call on the main thread, every call
  has a time limit, and a scan or connect that hangs must leave the picker usable.
- A password visible on screen (outside SHOW), in the launcher's log, or in the picker's diagnostics.
- A half-saved network: a failed connection must not leave a dead profile in NetworkManager (delete it).
- Changing how any existing screen looks.

## Constraints

- The launcher is a pygame kiosk, 30 frames a second, redrawing only when its view key changes (`RedrawGate`),
  its layout from `theme.py` (no magic numbers elsewhere), its state in `state.py`, its drawing in `rendering.py`.
- Its font is a 5x7 bitmap font of 45 characters (`A-Z 0-9 space . , / : - ! < >`). A Wi-Fi name or password
  needs the whole printable ASCII set.
- The kiosk's X session has no login session behind it (`launcher.service` runs without `PAMName`), so
  NetworkManager's polkit checks refuse its commands unless a rule allows them, as `system/10-lisa-launcher-power.rules`
  does for power-off.
- NetworkManager only (Raspberry Pi OS trixie); Pi 3B, 4B and 5. The Pi may have no Wi-Fi at all, or no network at
  start-up. The picker is stopped while an emulator runs, so the icon is not updated then; it refreshes when the
  picker comes back.
- Tests run on a Mac with no NetworkManager: all Wi-Fi code goes through one `nmcli` command that tests replace
  with a fake (as `tests/test_aurora68_wifi.py` already does through `NMCLI`).

## Approaches considered

1. **`nmcli` driven from a background worker (chosen).** What `aurora68-wifi-sync` already uses; no new
   dependency; testable with a fake `nmcli`.
2. **D-Bus through a Python library.** Live signal updates, but a new dependency and hard to test off the Pi.
   Not chosen.
3. **Hand the user to `nmtui` in the terminal.** Quickest, but not the Lisa look and not mouse-friendly. Rejected.

Typing and names: **extend the bitmap font** to the printable ASCII set (chosen: it keeps the Lisa look, needs no
system font) rather than showing the Wi-Fi screen in a TrueType font (looks out of place beside the chunky text).

## The design

### 1. `wifi.py` — the one place that talks to NetworkManager

A small module, no pygame, run by `nmcli` (the command from the environment variable `NMCLI`, default `nmcli`):

- `status()` → state (`connected`, `disconnected`, `no-adapter`, `unavailable`), network name, signal.
- `scan()` → a list of `Network(ssid, signal, security)` in terse mode (`-t`, whose fields escape `:` and `\`),
  one entry per name (the strongest of several access points), skipping empty names, strongest first; `security`
  is `open`, `wpa-psk` or `other` (WPA-Enterprise and the rest: shown, marked, not connectable).
- `connect(ssid, password)` → ok or a plain reason (`wrong password`, `not found`, `timed out`, `refused`); on a
  failure it deletes the profile NetworkManager made.
- `forget(ssid)`.
- Every call has a time limit (scan 12 s, connect 30 s, status 4 s); a process that does not end is killed.
- The password must not reach a log. If `nmcli` accepts it only on its command line, it is visible to `ps` for the
  length of the call; that is acceptable on this one-user kiosk but is to be said in a comment, and a way through
  standard input or the environment is preferred if `nmcli` has one that works without a terminal.

A **worker** (one thread, a queue of requests) runs these calls and hands each result back to the main loop,
which picks them up once a frame. `status()` runs at start-up, every 10 s while the picker is showing, after every
connect or forget, and when the picker returns from an emulator. A request while one runs is queued, not run
alongside.

### 2. State: `WifiState`, and one new `Phase`

`Phase` gets one new value, `WIFI`. While it is set the picker's keys (S, R, Q, A, left, right) and clicks do
nothing, as in `CONFIRMING`. A separate `WifiState` class (in `wifi_state.py`, no pygame) holds what the screen
shows: `LIST`, `PASSWORD`, `CONNECTING`, `RESULT`; the networks and the selected row; a `TextInput` for the
password; the message. It is tested without a display.

`TextInput` is one small object (a buffer, a maximum of 63 characters, masked or shown, backspace, clear) that
the keyboard feeds. The on-screen keyboard below feeds the same object, so it adds no second path.

### 3. Drawing

- **Corner icon**: 1-bit bitmap, drawn as the item icons are (the launcher's own style), three arcs and a dot;
  struck through by a diagonal when not connected. The name beside it, in the extended font, cut with `...` after
  about 16 characters. Placed by `theme.py` constants; hover inverts it like the footer buttons. It is part of
  the view key (state, name, hover).
- **Wi-Fi screen**: the same checkerboard and cream panel, a title `WI-FI`, a rule, the current network, a rule,
  the list in rows (selected row in reverse video, as the picker's selected card is), the password row when one is
  needed, and a footer of buttons in the existing footer-button style: `BACK`, `CONNECT`, `FORGET`, `SHOW`,
  `KEYBOARD` (stage 2).
- Drawn only when its view key changes, through the existing `RedrawGate`.

### 4. The font

`bitmap_font.py` gets the printable ASCII characters (lowercase `a-z` and the symbols), drawn in the same 5-wide
cell. Lowercase letters with tails (`g j p q y`, and `, ; ( ) [ ] { } | _`) need rows below the baseline: the
glyph gets two descender rows (the line is taller only for text that uses them, or by a fixed small amount: the
builder's choice, provided **every existing screen is pixel-for-pixel unchanged**, which a test checks).
Unknown characters still render as the blank glyph, as now.

### 5. Keys and mouse

`W` or a click on the icon opens the screen. In it: up and down choose a row; Enter connects (or asks for the
password); Escape goes back one step (password → list → picker); Tab toggles SHOW; typing and Backspace edit the
password; `F` on a saved network asks to forget it. Mouse: click a row, click a footer button, click outside
nothing. Quitting, shutting down and the other picker keys stay with the picker.

### 6. Permission

A new `system/11-lisa-launcher-wifi.rules` (polkit), installed by `provision.sh` beside the power rule, allows the
launcher's user the NetworkManager actions the calls need (scan, connect, modify system connections, network
control). Which actions exactly is found on a Pi with `pkaction` and with the kiosk's own session (`nmcli` run
as the kiosk user from the kiosk's environment); the design does not guess the list. Without the rule the Wi-Fi
screen shows `NOT ALLOWED` and the icon stays struck through: the picker is unaffected.

### 7. The on-screen keyboard (stage 2, built after stage 1 works)

A `KEYBOARD` button on the password screen draws a clickable keyboard (three letter rows, a number row, SHIFT,
symbols, SPACE, BACKSPACE, ENTER) under the password field in the same style as the other buttons. A click on a
key feeds the `TextInput`; a physical keyboard keeps working. It is shown only when asked for.

### 8. Aurora68

No change. After a network is joined, `aurora68-boot.sh` copies it into Aurora68's `cmdline.txt` on the next restart
into it, as it does for a network set up by hand. That helper refuses open networks, WPA-Enterprise and passwords
outside 8–63 characters; it logs why. The Wi-Fi screen does not duplicate those checks.

## Tests

- `wifi.py` against a fake `nmcli`: terse parsing with `\:` in names, the strongest of several access points,
  empty names, open / WPA2 / WPA3 / enterprise, wrong password, timeout, a connect that leaves a profile (deleted),
  no adapter, NetworkManager not running.
- `WifiState` and `TextInput`: every key path above, the maximum length, SHOW, the phases.
- The font: every printable ASCII character has a glyph; the existing screens render byte for byte as before.
- Rendering: a smoke test of each Wi-Fi screen and icon state on the dummy video driver, as the existing UI tests
  do (`tests/test_autostart_ui.py` is the pattern).
- The worker: a call that hangs does not block the main loop; results arrive in order.
- On a Pi 4 (by hand): a card with no saved network shows the struck icon; `W`, a WPA2 network with its password:
  the icon shows the name; a reboot keeps it; a wrong password reports it and leaves nothing saved; FORGET returns
  the struck icon; launching Aurora68 afterwards joins the same network; with the Wi-Fi switched off or no adapter
  the picker is unchanged.

## Left to the builder

The icon's pixels and the screen's exact layout; the wording of messages; the polling interval within what is
said; the polkit action list; how the password reaches `nmcli`; handling of the regulatory country (if no country
is set, 5 GHz networks do not appear: say so on the screen rather than fail quietly).

## My calls, for the owner to check

- The network's name is shown beside the icon when connected (he asked for the icon to "show the current wifi
  network"); I did not make the icon a button that opens a menu on hover.
- Status is read every 10 s, not continuously.
- Hidden networks are left out of the first version.
- A failed connection deletes its profile.
- The on-screen keyboard is its own stage after the keyboard version works.

## Pi 4 findings (2026-12-21, read-only checks over SSH, nmcli 1.52.1)

- `nmcli -t -f TYPE,STATE,CONNECTION device` lists the adapter as `wifi:connected:<name>` and also a `wifi-p2p`
  device, which `wifi.py` ignores (it matches `wifi` exactly).
- `nmcli -t -f UUID,TYPE,NAME connection show` prints `802-11-wireless` for Wi-Fi profiles and, on this Pi, a wired
  one named `Wired connection 1`: the kind of name an access point could copy, which is why `wifi.py` only ever deletes
  Wi-Fi profiles by UUID.
- `nmcli -t -f IN-USE,SSID,SIGNAL,SECURITY device wifi list` has a space, not an empty field, in IN-USE for networks
  not joined and `*` for the joined one; several access points of one network appear as several rows. `wifi.py`
  handles both.
- A network name that starts with `-` reaches `nmcli device wifi connect` as data: `No network with SSID '-weird
  ssid' found` (exit 10), no profile made.
- polkit defaults (`pkaction --verbose`): `network-control` and `wifi.scan` are allowed for an inactive or active
  session but need an administrator for a process with no session (the kiosk's case); `settings.modify.system` needs
  an administrator in every case. The rule `system/11-lisa-launcher-wifi.rules` grants those two and
  `settings.modify.own` to the kiosk user.
- Checked by the owner at the Pi 4 (2026-12-21), with the rule installed: FORGET on the joined network, joining it
  again from the launcher, and the on-screen keyboard. All worked, so the rule's four actions are enough for these.
- Not reported yet: a wrong password, the network coming back after a reboot, Aurora68 picking it up, and a Pi with
  the radio off or no adapter.
