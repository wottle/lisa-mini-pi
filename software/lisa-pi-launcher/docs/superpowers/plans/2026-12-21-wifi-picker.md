# Wi-Fi from the Launcher Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Wi-Fi icon in the picker's corner and a `W` key that open a Wi-Fi screen to see the current network, pick another, type its password, and connect, all optional, with an on-demand on-screen keyboard as a second stage.

**Architecture:** One pygame-free module (`wifi.py`) talks to NetworkManager through `nmcli`; a worker thread (`wifi_worker.py`) runs its calls off the main loop; a display-free state class (`wifi_state.py`) holds what the Wi-Fi screen shows; `wifi_view.py` draws and hit-tests it in the launcher's existing style; `launcher.py` wires the keys, the clicks and the periodic status. The bitmap font grows to the printable ASCII set.

**Tech Stack:** Python 3, pygame 2.6, pytest, NetworkManager `nmcli` (terse mode), polkit rules. Tests run in `software/lisa-pi-launcher` with `venv/bin/python -m pytest -q` (baseline: 266 passed, 1 skipped).

**Spec:** `docs/superpowers/specs/2026-12-21-wifi-picker-design.md` (read it first).

## Global Constraints

- No banner, no pop-up, no automatic opening of the Wi-Fi screen. The picker works unchanged with no Wi-Fi, no adapter, or a failed connection.
- No Wi-Fi call on the main thread. Time limits: status 4 s, scan 12 s, connect 30 s; a process that does not end is killed.
- The password is never shown (outside SHOW), never logged, never written to a file or the repo.
- A failed connection leaves no profile in NetworkManager (delete it).
- Every existing screen renders pixel-for-pixel as before the change (tests/test_rendering.py, test_autostart_ui.py stay green untouched).
- Layout numbers come from `theme.py` (no magic numbers elsewhere); sizes are added to `_SCALED_NAMES`.
- NetworkManager only; Pi 3B, 4B, 5; tests run on a Mac with a fake `nmcli` named by the `NMCLI` environment variable (default `nmcli`).
- Not in scope: hidden networks, WPA-Enterprise, captive portals, static addresses, Ethernet, saved-network lists.
- Password length 8 to 63 characters (`TextInput` maximum 63); the connect button needs at least 8.

## Review Focus

1. A letter typed in the password field that is a picker key (`s r q a w`, also `f`) goes into the field and triggers nothing else (shutdown, reboot, quit, auto-start, reopen).
2. A network name with `:`, `\`, a space, non-ASCII characters or 32 bytes: parsed whole from `nmcli` terse output, listed (unknown glyphs blank), and passed to `nmcli` unchanged when connecting.
3. A name or password that starts with `-`, contains quotes or leading/trailing spaces: reaches `nmcli` as one argument of data, not as an option and not through a shell.
4. `nmcli` missing, hanging or exiting with an error in the middle of a scan or connect: the picker stays responsive, the icon is struck through, and the next request still works.
5. Returning from an emulator, or NetworkManager appearing or disappearing while the picker is up: the icon is refreshed at once (not up to 10 s later) and shows the true state.

---

## File structure

| File | Responsibility |
|---|---|
| `bitmap_font.py` (modify) | printable ASCII glyphs; `exact` rendering; descender rows |
| `wifi.py` (new) | `nmcli` access: `status`, `scan`, `connect`, `forget`, terse parsing |
| `wifi_worker.py` (new) | one background thread, a request queue, results polled by the main loop |
| `wifi_state.py` (new) | `TextInput`, `WifiScreen` (phases, selection, key handling), `WifiAction` |
| `wifi_view.py` (new) | corner icon, Wi-Fi screen drawing, hit tests, the stage-2 keyboard layout |
| `state.py` (modify) | `Phase.WIFI` |
| `theme.py` (modify) | Wi-Fi layout constants |
| `launcher.py` (modify) | `W` key, icon click, WIFI phase events, periodic status, drawing |
| `system/11-lisa-launcher-wifi.rules` (new), `../../scripts/provision.sh` (modify) | polkit permission and its install |
| `tests/fakes.py` (new) | a fake `nmcli` and a fake Wi-Fi backend |

---

### Task 1: The font: printable ASCII and exact rendering

**Files:**
- Modify: `bitmap_font.py`
- Test: `tests/test_bitmap_font.py`

**Interfaces:**
- Produces: `FONT` has an entry for every character `chr(32)..chr(126)`; `CHAR_DESCENT = 2`; `render_text(surface, text, x, y, scale=1, color=(0,0,0), exact=False) -> pygame.Rect` (with `exact=True` the text is drawn as given, with case; the default still upper-cases, as now); `text_size` is unchanged (descenders draw below the 7-row box and are not part of it).

- [ ] **Step 1: Write the failing tests** in `tests/test_bitmap_font.py`: `test_every_printable_ascii_character_has_a_glyph` (loop `range(32, 127)`, assert `chr(c) in FONT`); `test_glyphs_stay_inside_the_cell` (each row is `< 1 << CHAR_WIDTH`, each glyph has 7 rows, or 9 rows when it has descenders; no other lengths); `test_distinct_characters_have_distinct_glyphs` (all 95 glyphs except space pairwise different, which catches copy-paste); `test_default_rendering_still_upper_cases` (render `"a"` and `"A"` on white surfaces: identical pixels); `test_exact_rendering_keeps_case` (render `"a"` with `exact=True`: differs from `"A"`); `test_descenders_draw_below_the_box` (`exact=True` `"g"` has black pixels in rows 7 and 8, `"A"` none); `test_existing_glyphs_are_unchanged` (the 45 original characters' tuples equal a literal copy of them taken from the file before editing, kept in the test).
- [ ] **Step 2: Run:** `venv/bin/python -m pytest tests/test_bitmap_font.py -q`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement** the glyphs in `FONT` and `render_text(..., exact=False)`: with `exact` false behave exactly as before (`text.upper()`), with `exact` true look each character up as given and fall back to the blank glyph. Draw glyph rows 0..len-1 (so 9-row glyphs reach below the box). Draw the new glyphs in the style of the existing uppercase 5x7 ones (the standard 5x7 dot-matrix shapes; tails for `g j p q y , ; ( ) [ ] { } | _ /` use rows 7 and 8).
- [ ] **Step 4: Run the whole suite:** `venv/bin/python -m pytest -q`. Expected: all pass (266 + new), nothing existing changed.
- [ ] **Step 5: Commit** `git add bitmap_font.py tests/test_bitmap_font.py && git commit -m "Font: printable ASCII, exact-case rendering"`.

### Task 2: `wifi.py`, the NetworkManager access

**Files:**
- Create: `wifi.py`, `tests/fakes.py`
- Test: `tests/test_wifi.py`

**Interfaces:**
- Produces (all in `wifi.py`, no pygame):
  - `@dataclass(frozen=True) class Network: ssid: str; signal: int; security: str` (`security` is `"open"`, `"wpa-psk"` or `"other"`).
  - `@dataclass(frozen=True) class Status: state: str; ssid: str = ""; signal: int = 0` (`state` is `"connected"`, `"disconnected"`, `"no-adapter"` or `"unavailable"`).
  - `@dataclass(frozen=True) class Result: ok: bool; reason: str = ""` (reasons: `"wrong password"`, `"not found"`, `"timed out"`, `"refused"`, `"unavailable"`).
  - `split_terse(line: str) -> list[str]`: split an `nmcli -t` line on unescaped `:`, unescaping `\:` and `\\`.
  - `status(timeout: float = 4.0) -> Status`, `scan(timeout: float = 12.0) -> list[Network]`, `connect(ssid: str, password: str | None, timeout: float = 30.0) -> Result`, `forget(ssid: str, timeout: float = 8.0) -> Result`.
- `tests/fakes.py` produces `make_fake_nmcli(tmp_path, responses: dict[str, dict]) -> pathlib.Path`: an executable Python script that appends its argv as one JSON line to `<tmp_path>/argv.log`, and answers by the first key of `responses` that is a prefix of the space-joined arguments with `{"out": str, "err": str, "rc": int, "sleep": float}` (defaults `""`, `""`, 0, 0); no match: rc 1, stderr `unmatched`. `read_argv_log(tmp_path) -> list[list[str]]`.

- [ ] **Step 1: Write the failing tests** in `tests/test_wifi.py` (set `NMCLI` to the fake with `monkeypatch.setenv`): `test_split_terse_unescapes_colons_and_backslashes` (`r"*:Cafe\: West:77:WPA2"` → `["*", "Cafe: West", "77", "WPA2"]`); `test_scan_keeps_the_strongest_access_point_per_name_sorted_strongest_first`; `test_scan_skips_empty_names`; `test_scan_security_open_wpa_and_other` (`""` and `"--"` → open; `"WPA2"`, `"WPA1 WPA2"`, `"WPA3"` → wpa-psk; `"WPA2 802.1X"`, `"WEP"` → other); `test_scan_keeps_a_non_ascii_name_whole`; `test_status_connected_gives_the_name_and_signal`; `test_status_without_a_wifi_device_is_no_adapter`; `test_status_with_networkmanager_down_is_unavailable` (rc 1, stderr "NetworkManager is not running"); `test_status_when_nmcli_is_missing_is_unavailable` (`NMCLI` points nowhere); `test_connect_passes_name_and_password_as_single_arguments` (name `"-weird ssid"` and password `' pass "q" '`: the argv log shows each as exactly one element, and the call uses an end-of-options form so neither can be read as an option); `test_connect_wrong_password_reports_it_and_deletes_the_profile` (stderr containing "Secrets were required"; a `connection delete` call follows); `test_connect_not_found`; `test_connect_times_out_and_kills` (fake sleeps longer than `timeout=0.5`: returns `Result(False, "timed out")` within 2 s; the child process is gone); `test_forget_deletes_the_connection`; `test_the_password_is_not_in_the_environment_or_any_log` (assert the password string does not appear in `caplog` text).
- [ ] **Step 2: Run:** `venv/bin/python -m pytest tests/test_wifi.py -q`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement** `wifi.py`. Commands: status `nmcli -t -f TYPE,STATE,CONNECTION device` then, if connected, `nmcli -t -f IN-USE,SSID,SIGNAL,SECURITY device wifi list --rescan no` (the `*` row gives the signal); scan `nmcli -t -f IN-USE,SSID,SIGNAL,SECURITY device wifi list --rescan yes`; connect `nmcli --wait <seconds> device wifi connect <ssid> [password <pw>]` using whatever end-of-options form `nmcli` accepts (check `man nmcli` on the Pi; the argv test pins what you choose); forget `nmcli connection delete id <ssid>`. Run with `subprocess.run([...], capture_output=True, text=True, timeout=timeout)` (it kills the child on timeout); never `shell=True`. `NMCLI` env var read at call time. Map stderr to the `reason` values in the interface. Where `nmcli` can only take the password on its command line say so in a comment (visible to `ps` for the call's length on this one-user kiosk); prefer standard input or the environment if `nmcli` offers one that works without a terminal.
- [ ] **Step 4: Run** `venv/bin/python -m pytest tests/test_wifi.py -q`. Expected: PASS.
- [ ] **Step 5: Commit** `git add wifi.py tests/fakes.py tests/test_wifi.py && git commit -m "wifi.py: NetworkManager access through nmcli"`.

### Task 3: `wifi_worker.py`, calls off the main thread

**Files:**
- Create: `wifi_worker.py`
- Test: `tests/test_wifi_worker.py`; extend `tests/fakes.py` with `FakeBackend`.

**Interfaces:**
- Consumes: the `wifi` module's four functions and dataclasses (Task 2).
- Produces: `@dataclass(frozen=True) class WifiEvent: kind: str; payload: object` (`kind` is `"status"`, `"scan"`, `"connect"`, `"forget"`; payload a `Status`, `list[Network]`, or `Result`). `class WifiWorker: __init__(self, backend=wifi)`, `request_status()`, `request_scan()`, `request_connect(ssid: str, password: str | None)`, `request_forget(ssid: str)`, `poll() -> list[WifiEvent]` (non-blocking, results in request order), `close()` (stops the thread). A request made while one runs is queued; duplicate pending `status`/`scan` requests are collapsed into one.
- `tests/fakes.py` `FakeBackend(statuses=..., networks=..., delay=0.0)`: the same four functions as `wifi`, recording calls, able to sleep or raise.

- [ ] **Step 1: Write the failing tests:** `test_poll_never_blocks_while_a_call_runs` (backend sleeps 1 s; `request_scan()` then `poll()` returns `[]` in under 50 ms); `test_results_arrive_in_request_order`; `test_duplicate_status_requests_collapse`; `test_a_backend_that_raises_gives_an_unavailable_event_and_the_worker_keeps_working` (status → `Status("unavailable")`, connect → `Result(False, "unavailable")`; a later request still answers); `test_close_stops_the_thread`.
- [ ] **Step 2: Run** `venv/bin/python -m pytest tests/test_wifi_worker.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** `WifiWorker` with `threading.Thread(daemon=True)`, `queue.Queue` in and a lock-guarded list out. The thread catches every exception from the backend.
- [ ] **Step 4: Run** the file. Expected: PASS.
- [ ] **Step 5: Commit** `git add wifi_worker.py tests/ && git commit -m "WifiWorker: Wi-Fi calls on a background thread"`.

### Task 4: `wifi_state.py` and `Phase.WIFI`

**Files:**
- Create: `wifi_state.py`
- Modify: `state.py` (`Phase.WIFI`; `LauncherState.open_wifi()` sets it from SELECTING only; `close_wifi()` returns to SELECTING)
- Test: `tests/test_wifi_state.py`, `tests/test_state.py`

**Interfaces:**
- Consumes: `wifi.Network`, `wifi.Status`, `wifi.Result`.
- Produces: `class TextInput: __init__(self, max_length: int = 63, masked: bool = True)`; `.text: str`; `.masked: bool`; `type_text(s: str) -> None` (ignores characters outside printable ASCII, stops at `max_length`); `backspace()`; `clear()`; `toggle_mask()`; `shown() -> str` (`"*" * len(text)` while masked).
  `class WifiPhase(Enum): LIST, PASSWORD, CONNECTING`.
  `@dataclass(frozen=True) class WifiAction: kind: str; ssid: str = ""; password: str | None = None` (`kind`: `"scan"`, `"status"`, `"connect"`, `"forget"`, `"close"`).
  `class WifiScreen`: attributes `phase`, `networks: list[Network]`, `selected: int`, `status: Status`, `message: str`, `password: TextInput`, `pending_ssid: str`; `open() -> list[WifiAction]` (phase LIST; returns scan and status requests); `close()`; `set_status(Status)`; `set_networks(list[Network])` (keeps the selection on the same name if it is still there); `on_connect_result(Result) -> list[WifiAction]` (ok: LIST, message `CONNECTED TO <name>`, a status request; failure `wrong password`: back to PASSWORD with the text kept and the reason as message; other failures: LIST with the reason); `handle_key(name: str, char: str = "") -> list[WifiAction]` where `name` is one of `"up" "down" "enter" "escape" "backspace" "tab" "text"` (for `"text"`, `char` is the typed character); `handle_button(name: str) -> list[WifiAction]` for `"back" "connect" "forget" "show" "keyboard"`; `view_key() -> tuple` (everything the picture depends on, hashable, excluding the password text but including its length and mask state and the keyboard's shown state).
- Behaviour: in LIST, up/down move; Enter on an open network connects with no password; on a `wpa-psk` network goes to PASSWORD with an empty input; on `other` sets message `NOT SUPPORTED HERE`; on the connected network does nothing; a `"text"` key `f` or `F` in LIST forgets the connected network (as the FORGET button does), any other `"text"` key in LIST does nothing (so `w` does not reopen the screen). In PASSWORD, `"text"` goes to the input (**including `s r q a w f`**), Enter connects only with 8 or more characters (else message `8 TO 63 CHARACTERS`), Tab or the SHOW button toggles the mask, Escape returns to LIST keeping nothing. Escape in LIST returns `WifiAction("close")`. FORGET acts on the connected network only (`WifiAction("forget", ssid)`); it does nothing when not connected. While CONNECTING every key is ignored except Escape, which does nothing (the call cannot be cancelled; it ends within its time limit).

- [ ] **Step 1: Write the failing tests** covering each behaviour above by name: `test_typed_picker_letters_go_into_the_password` (type `"sarqwf"`: `password.text == "sarqwf"` and no `close`/other action); `test_password_stops_at_63_and_ignores_non_ascii`; `test_enter_needs_8_characters`; `test_wrong_password_returns_to_the_field_with_the_text_kept`; `test_open_network_connects_without_a_password`; `test_other_security_is_refused_with_a_message`; `test_selection_follows_the_name_when_the_list_is_refreshed`; `test_escape_steps_back_password_then_list_then_close`; `test_forget_only_when_connected` (button and the `f` key); `test_other_letters_in_the_list_do_nothing`; `test_view_key_never_contains_the_password` (change the text, same length: same key); in `tests/test_state.py`: `test_open_wifi_only_from_selecting` and `test_close_wifi_returns_to_selecting`.
- [ ] **Step 2: Run** `venv/bin/python -m pytest tests/test_wifi_state.py tests/test_state.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** both. `wifi_state.py` imports no pygame.
- [ ] **Step 4: Run** the two files. Expected: PASS.
- [ ] **Step 5: Commit** `git add wifi_state.py state.py tests/ && git commit -m "WifiScreen state, TextInput, Phase.WIFI"`.

### Task 5: `wifi_view.py` and the theme constants

**Files:**
- Create: `wifi_view.py`
- Modify: `theme.py` (new constants and their names in `_SCALED_NAMES`)
- Test: `tests/test_wifi_view.py`

**Interfaces:**
- Consumes: `WifiScreen`, `WifiPhase`, `wifi.Status`, `bitmap_font.render_text(..., exact=True)`, `rendering.draw_panel`, `rendering.draw_checkerboard_cached` and the drawing helpers it already has.
- Produces (theme): `WIFI_ICON_WIDTH`, `WIFI_ICON_HEIGHT`, `WIFI_ICON_INSET`, `WIFI_NAME_GAP`, `WIFI_NAME_MAX_CHARS = 16` (a count: not scaled), `WIFI_ROW_HEIGHT`, `WIFI_VISIBLE_ROWS = 8` (a count), `TEXT_DESCENT` (2 design pixels). Produces (`wifi_view`): `wifi_icon_rect(status: Status) -> pygame.Rect` (top-right of the picker panel's title row; wider when a name is shown); `draw_wifi_icon(surface, status: Status, hovered: bool = False) -> None` (three arcs and a dot; a diagonal strike when `status.state != "connected"`; the name, cut to `WIFI_NAME_MAX_CHARS` with `...`, only when connected); `draw_wifi_screen(surface, screen: WifiScreen, hovered: str | None) -> None`; `wifi_hit_test(screen: WifiScreen, point: tuple[int, int]) -> tuple[str, int] | None` returning `("row", i)`, `("button", "back"|"connect"|"forget"|"show"|"keyboard")` or `None`; `icon_hit_test(status, point) -> bool`.

- [ ] **Step 1: Write the failing tests:** `test_connected_icon_differs_from_struck_icon` (render both on white, compare pixels; the struck one has black on the icon's diagonal that the other lacks); `test_name_is_cut_with_dots_after_the_limit`; `test_the_icon_name_uses_lowercase_as_typed` (exact case: a name `"Home"` draws differently from `"HOME"`); `test_hit_tests_agree_with_drawing` (every row rect and button rect returned by the layout is the one hit-tested; points outside return `None`); `test_the_list_scrolls_so_the_selected_row_is_visible` (20 networks, selection 15: it is within the visible rows); `test_the_password_is_drawn_masked_and_shown_on_demand` (the drawn text region differs between masked and shown for the same text); `test_screen_draws_at_1x_and_2x` (use the `scaled(...)` pattern from `tests/test_autostart_ui.py`); `test_the_picker_frame_is_unchanged_without_the_icon` (render the existing frame as before: equal to a reference render made in the same test without calling the new code).
- [ ] **Step 2: Run** `venv/bin/python -m pytest tests/test_wifi_view.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** the constants and `wifi_view.py`. Reuse the panel, rules, footer-button style (padded, border, reverse video on hover) and reverse-video selected row that `rendering.py` uses; keep layout math in functions shared by drawing and hit-testing, as `rendering.py` does. Rows and text use `exact=True`; leave `TEXT_DESCENT` below each text line.
- [ ] **Step 4: Run** the file and then the whole suite. Expected: PASS.
- [ ] **Step 5: Commit** `git add wifi_view.py theme.py tests/test_wifi_view.py && git commit -m "Wi-Fi icon and screen: drawing and hit tests"`.

### Task 6: Wiring into `launcher.py`

**Files:**
- Modify: `launcher.py` (`main(store=None, wifi_backend=None)`, `_draw_frame(..., wifi_status=None)`, the event loop, the view key)
- Test: `tests/test_launcher_wifi.py` (drives `launcher.main()` under the dummy video driver exactly as `tests/test_launcher_autostart.py` does: reuse its `env`, `press`, `press_until`, `wait_until`, `launcher_is_up`)

**Interfaces:**
- Consumes: `WifiWorker`, `WifiScreen`, `wifi_view.*`, `tests/fakes.FakeBackend`.
- Produces: pygame key → `WifiScreen.handle_key` mapping (`K_UP`/`K_DOWN`/`K_RETURN`/`K_ESCAPE`/`K_BACKSPACE`/`K_TAB`; any other key with a printable `event.unicode` → `("text", ch)`); `K_w` in SELECTING and a click on the icon call `LauncherState.open_wifi()` and run `WifiScreen.open()`'s actions; `WifiAction`s are sent to the worker (`"close"` calls `close_wifi()`); worker events feed `set_status` / `set_networks` / `on_connect_result`; status is requested at start, every 10 s while Phase is SELECTING (a `clock` for tests), after every connect/forget, and **immediately after `_launch_selected` returns**; the picture's view key includes `wifi_status` and `WifiScreen.view_key()`; in Phase.WIFI the picker's keys and clicks do nothing; the worker is closed when `main` returns.

- [ ] **Step 1: Write the failing tests** (with a `FakeBackend`): `test_the_icon_is_struck_through_with_no_wifi_and_the_picker_still_works` (backend status `unavailable`; press Right: the selection moves); `test_w_opens_the_wifi_screen_and_escape_returns` ; `test_clicking_the_icon_opens_it`; `test_typing_s_r_q_in_the_password_field_does_not_shut_down_or_quit` (open, choose a `wpa-psk` network, Enter, type `"sqra"`: the field holds it, `systemctl` and quit were never called (monkeypatch `subprocess.run` and `session`)); `test_connecting_sends_the_exact_name_and_password_to_the_backend`; `test_a_wrong_password_returns_to_the_field`; `test_status_is_refreshed_every_ten_seconds_and_at_once_after_an_emulator_returns`; `test_a_hanging_backend_does_not_stall_the_picker` (backend status sleeps 2 s: keys still move the selection within 200 ms); `test_picker_keys_do_nothing_while_the_wifi_screen_is_open` (Right, `a`, `s` in LIST phase leave selection, auto-start and shutdown untouched).
- [ ] **Step 2: Run** `venv/bin/python -m pytest tests/test_launcher_wifi.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** the wiring. Add a WIFI branch to the event loop beside the CONFIRMING branch and a drawing branch beside `_draw_confirmation`; `_draw_frame` draws the icon after `render_frame` when `wifi_status` is given. Keep the existing keys and behaviours byte-for-byte for every other phase.
- [ ] **Step 4: Run** the new file, then `venv/bin/python -m pytest -q`. Expected: all pass.
- [ ] **Step 5: Commit** `git add launcher.py tests/test_launcher_wifi.py && git commit -m "Launcher: W key, Wi-Fi icon and screen"`.

### Task 7: The polkit permission and its install

**Files:**
- Create: `system/11-lisa-launcher-wifi.rules`
- Modify: `../../scripts/provision.sh` (install it next to the power rule, line near `10-lisa-launcher-power.rules`, step 10); `README.md` and `CLAUDE.md` of the launcher (the `W` key, the corner icon, the rule)
- Test: `tests/test_wifi_polkit.py`

**Interfaces:**
- Produces: a polkit rules file in the style of `10-lisa-launcher-power.rules` (user `wottle`, rule per action id, return `polkit.Result.YES`) for the NetworkManager actions the calls need. Start from `org.freedesktop.NetworkManager.network-control`, `org.freedesktop.NetworkManager.wifi.scan`, `org.freedesktop.NetworkManager.settings.modify.system`, `org.freedesktop.NetworkManager.settings.modify.own`; the final list is settled in Task 9 on a Pi with `pkaction`.

- [ ] **Step 1: Write the failing tests:** `test_the_rules_file_names_the_user_and_each_action_once`; `test_every_rule_returns_yes_for_that_user_only` (parse the file's action list and user); `test_provision_installs_the_wifi_rule_beside_the_power_rule` (grep `provision.sh` for both `install_for_me` lines in the same step).
- [ ] **Step 2: Run** `venv/bin/python -m pytest tests/test_wifi_polkit.py -q`. Expected: FAIL.
- [ ] **Step 3: Write** the rules file (comment why each action is there) and the one `install_for_me` line; update the two docs.
- [ ] **Step 4: Run** the file. Expected: PASS.
- [ ] **Step 5: Commit** `git add system/11-lisa-launcher-wifi.rules ../../scripts/provision.sh README.md CLAUDE.md tests/test_wifi_polkit.py && git commit -m "polkit rule so the kiosk can use NetworkManager"`.

### Task 8: Stage 2, the on-screen keyboard

**Files:**
- Modify: `wifi_state.py`, `wifi_view.py`, `theme.py`, `launcher.py`
- Test: `tests/test_wifi_keyboard.py`

**Interfaces:**
- Consumes: `TextInput.type_text`, `.backspace`, `WifiScreen.handle_button("keyboard")`.
- Produces: `WifiScreen.keyboard_shown: bool` (toggled by the `KEYBOARD` button, only in PASSWORD, reset on leaving it) and `WifiScreen.shift: bool`, `WifiScreen.symbols: bool`; `WifiScreen.handle_key_press(label: str) -> list[WifiAction]` for the keyboard's keys: any single printable character types it (shifted when `shift`), `"SHIFT"` toggles case (one key press, then back), `"123"` swaps letters and symbols, `"SPACE"`, `"BACK"` (backspace), `"ENTER"` (as Enter); `wifi_view.keyboard_layout(screen) -> dict[str, pygame.Rect]` (rows: digits, `q`–`p`, `a`–`l`, `z`–`m` with SHIFT and BACK, then `123`, SPACE, `.`, ENTER) and `wifi_hit_test` returns `("key", label)`; keys are padded click targets in the footer-button style with hover reverse video.

- [ ] **Step 1: Write the failing tests:** `test_keyboard_only_shows_on_the_password_step_and_on_demand`; `test_clicking_keys_types_into_the_same_password_field` (type `"Ab1!"` through clicks with shift and symbols; a physical key typed afterwards appends to the same text); `test_shift_applies_to_one_key_only`; `test_every_printable_ascii_character_is_reachable_by_clicks` (for `chr(32)..chr(126)`, some sequence of key labels produces it: build the table from the layout); `test_the_keyboard_fits_in_the_panel_at_1x_and_2x` (all key rects inside the screen); `test_hit_test_returns_the_key_under_the_pointer`; `test_view_key_changes_when_the_keyboard_is_shown_or_shift_changes`.
- [ ] **Step 2: Run** `venv/bin/python -m pytest tests/test_wifi_keyboard.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** the state, layout, drawing and the launcher's mouse handling (a click on a key calls `handle_key_press`; the keyboard is drawn under the password row; the screen's `KEYBOARD` button appears only in PASSWORD).
- [ ] **Step 4: Run** the file and the whole suite. Expected: PASS.
- [ ] **Step 5: Commit** `git add wifi_state.py wifi_view.py theme.py launcher.py tests/test_wifi_keyboard.py && git commit -m "Wi-Fi screen: on-screen keyboard"`.

### Task 9: Acceptance on the Pi 4 (by hand) and wrap-up

**Files:**
- Modify: `system/11-lisa-launcher-wifi.rules` (final action list), `docs/superpowers/specs/2026-12-21-wifi-picker-design.md` (record what was found), `../../docs/software-setup.md` (a short section)

- [ ] **Step 1: On the Lisa Mini Pi 4** (SSH `wottle@192.168.0.28`, the launcher's own session): find the NetworkManager actions the kiosk is refused (`pkaction --verbose` for the NetworkManager ones, and `nmcli` run as the kiosk user with `DISPLAY`/`XDG_RUNTIME_DIR` as `launcher.service` has them); update the rules file; install with `provision.sh`'s `install_for_me` step (the user runs the `sudo` command); `sudo systemctl restart launcher`.
- [ ] **Step 2: Run the spec's acceptance list** and write each result in the spec's file: a card with no saved network shows the struck icon; `W`, a WPA2 network and its password: the icon shows the name; a reboot keeps it; a wrong password reports it and `nmcli connection show` lists no leftover; FORGET returns the struck icon; launching Aurora68 afterwards joins the same network; with the Wi-Fi switched off the picker is unchanged; mouse-only: the on-screen keyboard joins a network.
- [ ] **Step 3: Run** `venv/bin/python -m pytest -q` on the Pi's launcher folder as well. Expected: pass (skipped tests named).
- [ ] **Step 4: Commit** `git add -A system docs ../../docs && git commit -m "Wi-Fi from the launcher: Pi 4 findings, final polkit list, docs"`.
