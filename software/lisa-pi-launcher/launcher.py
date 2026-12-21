"""Entry point: fullscreen pygame kiosk showing a keyboard/mouse-driven
"CHOOSE YOUR ADVENTURE" system picker, launching the selected emulator as
a subprocess and returning to the picker when it exits."""

import os
import subprocess
import sys
import time

# Must be set before pygame.init() creates the display. SDL auto-minimizes
# an exclusive-fullscreen window when it loses input focus by default. That
# hint was never observed under the old no-window-manager kiosk session
# (focus loss was never reliably detected there), but now that openbox
# correctly hands focus to a newly-launched emulator's window, this
# launcher's own window legitimately loses focus - and without this,
# SDL would iconify/unmap it, leaving nothing on screen to return to once
# the emulator exits.
os.environ.setdefault("SDL_VIDEO_MINIMIZE_ON_FOCUS_LOSS", "0")

# SDL2 auto-captures the mouse on a button press by default (so a
# click-drag that leaves the window still tracks correctly), releasing
# that capture only once SDL itself processes the matching button-release
# event. Selecting a system with a mouse click goes straight from that
# MOUSEBUTTONDOWN into a blocking subprocess.run() for the whole emulator
# session - SDL never gets to pump the button-release, so its capture
# grab was suspected of outliving the click and silently swallowing all
# pointer events meant for the emulator's window (window-manager focus
# and an X pointer grab are independent - LisaEm correctly had real focus
# the whole time per an xdotool diagnostic, yet still never received a
# single mouse event). Disabling auto-capture removes that grab from the
# picture entirely rather than trying to race its release.
os.environ.setdefault("SDL_MOUSE_AUTO_CAPTURE", "0")

import pygame

_DIAG_EVENT_NAMES = {
    pygame.ACTIVEEVENT: "ACTIVEEVENT",
    pygame.WINDOWFOCUSGAINED: "WINDOWFOCUSGAINED",
    pygame.WINDOWFOCUSLOST: "WINDOWFOCUSLOST",
    pygame.WINDOWTAKEFOCUS: "WINDOWTAKEFOCUS",
    pygame.WINDOWSHOWN: "WINDOWSHOWN",
    pygame.KEYDOWN: "KEYDOWN",
}


_DIAG_LOG_PATH = os.path.expanduser("~/lisa-pi-launcher/focus_diag.log")


def _diag_log(msg: str) -> None:
    line = f"[FOCUS-DIAG {time.time():.3f}] {msg}"
    print(line, flush=True)
    try:
        with open(_DIAG_LOG_PATH, "a") as f:
            f.write(line + "\n")
    except OSError:
        pass

import cursor
import session
import theme
import x11focus
from bitmap_font import CHAR_WIDTH  # noqa: F401 (documents the font dependency)
from config import available, load_config
from rendering import (
    RESTART_PREFIX,
    ItemVisual,
    _row_count as _picker_row_count,
    confirmation_hit_test,
    draw_checkerboard_cached,
    draw_confirmation_dialog,
    footer_hit_test,
    hit_test,
    render_frame,
)
from autostart import AutoStart
from redraw import RedrawGate
from state import LauncherState, Phase
import wifi
from wifi_state import WifiScreen
from wifi_view import draw_wifi_icon, draw_wifi_screen, icon_hit_test, wifi_hit_test
from wifi_worker import WifiWorker

# The Lisa-style boot-diagnostic animation (CPU/MEM/I/O/EXPANSION test,
# see boot_diag.py) is disabled as of the 2026-09-25 "CHOOSE YOUR
# ADVENTURE" redesign - the picker now shows immediately on launch, no
# animated pre-phase. boot_diag.py itself is left in place (and its own
# tests still pass) in case it's ever wanted back; this file simply
# doesn't import or call it anymore.


# Window events after which the screen contents may be stale and must be
# repainted even though nothing in the launcher's own state changed.
_REPAINT_EVENTS = tuple(
    getattr(pygame, name) for name in (
        "VIDEOEXPOSE", "WINDOWEXPOSED", "WINDOWSHOWN", "WINDOWRESTORED",
        "WINDOWMAXIMIZED", "WINDOWFOCUSGAINED", "WINDOWENTER",
    ) if hasattr(pygame, name)
)


# pygame keys the Wi-Fi screen takes by name (everything else printable is typed text).
_WIFI_KEYS = {
    pygame.K_UP: "up", pygame.K_DOWN: "down", pygame.K_RETURN: "enter", pygame.K_KP_ENTER: "enter",
    pygame.K_ESCAPE: "escape", pygame.K_BACKSPACE: "backspace", pygame.K_TAB: "tab",
}

# How long the screen stays black after a restart command has been accepted.
_RESTART_GRACE_MS = 60_000


def _load_icon(path: str) -> pygame.Surface:
    icon = pygame.image.load(path).convert()
    # The icon PNGs are 128px. On a larger panel theme.apply_scale() has
    # already grown ICON_SIZE by a whole multiple, so enlarge to match with
    # nearest-neighbour (crisp pixel art, no blur). Must run after apply_scale().
    if icon.get_size() != (theme.ICON_SIZE, theme.ICON_SIZE):
        icon = pygame.transform.scale(icon, (theme.ICON_SIZE, theme.ICON_SIZE))
    return icon


def _system_items_visual(
    state: LauncherState, icons: dict[str, pygame.Surface], auto_id: str | None = None,
) -> list[ItemVisual]:
    items = []
    for index, system in enumerate(state.systems):
        items.append(ItemVisual(
            icon=icons[system.id],
            label=system.name,
            status_icon=None,
            selected=(index == state.selected_index),
            subtitle=system.subtitle,
            auto=(system.id == auto_id),
        ))
    return items


def _draw_frame(
    real_screen: pygame.Surface,
    header_text: str,
    items: list[ItemVisual],
    hovered_footer: str | None = None,
    wifi_status: "wifi.Status | None" = None,
    hovered_icon: bool = False,
) -> None:
    # The checkerboard is drawn directly onto real_screen at its own
    # native resolution (never scaled, so it never aliases/moires);
    # render_frame then draws the opaque panel directly on top of it, on
    # this same surface - see theme.py for why there's no separate
    # logical surface scaled up to this one anymore.
    draw_checkerboard_cached(real_screen, theme.CHECKER_CELL_SIZE)
    render_frame(real_screen, header_text, items, hovered_footer=hovered_footer)
    if wifi_status is not None:
        draw_wifi_icon(real_screen, wifi_status, hovered_icon, row_count=_picker_row_count(len(items)))
    pygame.display.flip()


def _draw_wifi(real_screen: pygame.Surface, screen: WifiScreen, hovered: tuple | None) -> None:
    draw_checkerboard_cached(real_screen, theme.CHECKER_CELL_SIZE)
    draw_wifi_screen(real_screen, screen, hovered)
    pygame.display.flip()


def _draw_confirmation(
    real_screen: pygame.Surface,
    header_text: str,
    items: list[ItemVisual],
    action: str,
    hovered: str | None,
    names: dict[str, str] | None = None,
    wifi_status: "wifi.Status | None" = None,
) -> None:
    # The picker stays visible underneath the dialog (matches how a modal
    # dialog normally sits over its parent window) rather than blanking
    # the screen.
    draw_checkerboard_cached(real_screen, theme.CHECKER_CELL_SIZE)
    render_frame(real_screen, header_text, items)
    if wifi_status is not None:
        draw_wifi_icon(real_screen, wifi_status, False, row_count=_picker_row_count(len(items)))
    draw_confirmation_dialog(real_screen, action, hovered=hovered, names=names)
    pygame.display.flip()


def _open_fullscreen() -> pygame.Surface:
    # (0, 0) tells SDL to use the current desktop resolution for fullscreen,
    # so the launcher fills whatever display it's actually running on.
    # The picker's layout is the 1024x768 design scaled by a whole number
    # and centred - main() calls theme.apply_scale() with the surface size.
    return pygame.display.set_mode((0, 0), pygame.FULLSCREEN)


def main(store: AutoStart | None = None, wifi_backend=None, wifi_poll_seconds: float = 10.0) -> None:
    """`wifi_backend` (default: the wifi module) and `wifi_poll_seconds` are for the tests."""
    if store is None:
        store = AutoStart.default()
    # Not pygame.init(): that also opens the sound device, and the picker
    # never plays anything. With ALSA pointed at the HDMI output (a device
    # with a single subdevice that cannot be shared), the picker held it open
    # for as long as it ran, so every emulator's own audio open failed with
    # "Device or resource busy" (seen with GSplus, 2026-11-29).
    pygame.display.init()
    pygame.font.init()
    pygame.mouse.set_visible(True)
    cursor.set_cursor()
    # With no window manager to broker input focus, X11's default focus
    # revert-to behavior after the emulator's window closes doesn't
    # reliably bring keyboard focus back to this window (mouse events
    # still worked, since those aren't focus-gated) - grabbing input
    # explicitly forces it back here regardless of what X would have done
    # on its own.
    pygame.event.set_grab(True)

    real_screen = _open_fullscreen()
    theme.apply_scale(*real_screen.get_size())
    clock = pygame.time.Clock()

    # Entries with an only_if path (e.g. the Aurora68 card) appear only on a Pi
    # where that file exists.
    systems = available(load_config("config.json"))
    names = {system.id: system.name for system in systems}
    # A system whose command restarts the Pi cannot be the power-on system:
    # every boot would restart into it. Only the others are eligible.
    startable_ids = [system.id for system in systems if not system.restarts]
    restart_ids = {system.id for system in systems if system.restarts}

    def marked_id() -> str | None:
        marked = store.get()
        return None if marked in restart_ids else marked

    icons: dict[str, pygame.Surface] = {}
    for system in systems:
        icons[system.id] = _load_icon(system.icon)

    state = LauncherState(systems)

    # Wi-Fi (optional: the picker works the same with none). The calls run on a worker thread, never this one.
    worker = WifiWorker(wifi_backend if wifi_backend is not None else wifi)
    wifi_status = wifi.Status("disconnected")
    wifi_screen = WifiScreen()
    hovered_wifi: tuple | None = None
    hovered_icon = False
    worker.request_status()
    next_status_at = time.monotonic() + wifi_poll_seconds

    def run_wifi_actions(actions) -> None:
        for action in actions:
            if action.kind == "scan":
                worker.request_scan()
            elif action.kind == "status":
                worker.request_status()
            elif action.kind == "connect":
                worker.request_connect(action.ssid, action.password)
            elif action.kind == "forget":
                worker.request_forget(action.ssid)
            elif action.kind == "close":
                state.close_wifi()
                wifi_screen.close()

    def open_wifi() -> None:
        state.open_wifi()
        if state.phase == Phase.WIFI:
            run_wifi_actions(wifi_screen.open())

    def launch(*args, **kwargs):
        """_launch_selected, then an immediate Wi-Fi status: the network may have changed while an emulator ran."""
        nonlocal next_status_at
        result = _launch_selected(*args, **kwargs)
        worker.request_status()
        next_status_at = time.monotonic() + wifi_poll_seconds
        return result

    def _perform_confirmed_action(action: str) -> bool:
        """Runs whatever S/Q used to do immediately - now only reached
        after the user has confirmed the dialog. Returns False if the
        main loop should stop running (the Q/quit-to-desktop case)."""
        nonlocal real_screen
        if action.startswith(RESTART_PREFIX):
            # A system whose command restarts the whole Pi (Aurora68). The
            # command is run like any other; if it returns (refused, or the
            # restart is still being queued) the picker shows again.
            ids = [system.id for system in systems]
            system_id = action[len(RESTART_PREFIX):]
            if system_id not in ids:
                return True
            state.select_index(ids.index(system_id))
            real_screen = launch(state, real_screen, icons, marked_id(),
                                           header=f"RESTARTING INTO {state.selected.name}...",
                                           restart=True)
            return True
        if action == "shutdown":
            subprocess.run(["systemctl", "poweroff"])
            return True
        # action == "quit": the desktop if this machine has one; otherwise
        # (Raspberry Pi OS Lite) a terminal inside this session. See session.py.
        if session.desktop_installed():
            session.quit_to_desktop()
            return False
        real_screen = launch(state, real_screen, icons, auto_id,
                                       command=session.terminal_command(),
                                       header="STARTING TERMINAL...")
        return True

    running = True
    hovered_footer: str | None = None
    hovered_confirm: str | None = None
    # Only repaint when something visible changed (see redraw.py) - drawing
    # the full frame 30x/s while idle kept a core near 50% busy.
    gate = RedrawGate(refresh_seconds=1.0)

    # The system marked to start automatically (press A on a highlighted system).
    auto_id = marked_id()
    # Power-on auto-start: once per boot only, so a restart of the launcher
    # later in the same boot shows the picker (see autostart.py).
    start_now = store.startup(startable_ids)
    if start_now is not None:
        state.select_index([system.id for system in systems].index(start_now))
        real_screen = launch(state, real_screen, icons, auto_id)
        gate.invalidate()

    while running:
        clock.tick(30)

        for wifi_event in worker.poll():
            if wifi_event.kind == "status":
                wifi_status = wifi_event.payload
                wifi_screen.set_status(wifi_status)
            elif wifi_event.kind == "scan":
                if isinstance(wifi_event.payload, wifi.Result):
                    wifi_screen.on_scan_failed(wifi_event.payload)
                else:
                    wifi_screen.set_networks(wifi_event.payload)
            elif wifi_event.kind == "connect":
                run_wifi_actions(wifi_screen.on_connect_result(wifi_event.payload))
                worker.request_status()
            elif wifi_event.kind == "forget":
                run_wifi_actions(wifi_screen.on_forget_result(wifi_event.payload))
                worker.request_status()
        if state.phase == Phase.SELECTING and time.monotonic() >= next_status_at:
            worker.request_status()
            next_status_at = time.monotonic() + wifi_poll_seconds

        for event in pygame.event.get():
            if event.type in _REPAINT_EVENTS:
                gate.invalidate()
            # never log a key typed on the Wi-Fi screen: it may be part of a password
            if event.type in _DIAG_EVENT_NAMES and not (state.phase == Phase.WIFI and event.type == pygame.KEYDOWN):
                grab_state = pygame.event.get_grab()
                active_state = pygame.display.get_active()
                _diag_log(f"{_DIAG_EVENT_NAMES[event.type]} grab={grab_state} active={active_state} raw={event}")

            if event.type == pygame.QUIT:
                running = False
            elif state.phase == Phase.CONFIRMING:
                # SHUT DOWN/QUIT are destructive/disruptive enough to need
                # an explicit confirmation step - see the
                # 2026-09-27 clickable-footer decision. While confirming,
                # only RETURN/ESCAPE and the dialog's own CONFIRM/CANCEL
                # buttons do anything; arrow keys, item clicks, etc. are
                # ignored so a stray keypress can't launch a system or
                # move the selection underneath the dialog.
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_RETURN:
                        action = state.confirm_pending()
                        hovered_confirm = None
                        if not _perform_confirmed_action(action):
                            running = False
                    elif event.key == pygame.K_ESCAPE:
                        state.cancel_pending()
                        hovered_confirm = None
                elif event.type == pygame.MOUSEMOTION:
                    hovered_confirm = confirmation_hit_test(event.pos)
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    choice = confirmation_hit_test(event.pos)
                    if choice == "confirm":
                        action = state.confirm_pending()
                        hovered_confirm = None
                        if not _perform_confirmed_action(action):
                            running = False
                    elif choice == "cancel":
                        state.cancel_pending()
                        hovered_confirm = None
            elif state.phase == Phase.WIFI:
                # The picker's own keys and clicks do nothing here: what is typed goes to the Wi-Fi screen (a
                # password may contain S, R, Q, A or W).
                if event.type == pygame.KEYDOWN:
                    name = _WIFI_KEYS.get(event.key)
                    if name is not None:
                        run_wifi_actions(wifi_screen.handle_key(name))
                    elif len(event.unicode) == 1 and event.unicode.isprintable():
                        run_wifi_actions(wifi_screen.handle_key("text", event.unicode))
                elif event.type == pygame.MOUSEMOTION:
                    hovered_wifi = wifi_hit_test(wifi_screen, event.pos)
                    if hovered_wifi is not None and hovered_wifi[0] == "row":
                        wifi_screen.selected = hovered_wifi[1]
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    hit = wifi_hit_test(wifi_screen, event.pos)
                    if hit is not None and hit[0] == "row":
                        wifi_screen.selected = hit[1]
                        run_wifi_actions(wifi_screen.handle_key("enter"))
                    elif hit is not None and hit[0] == "key":
                        run_wifi_actions(wifi_screen.handle_key_press(hit[1]))
                    elif hit is not None:
                        run_wifi_actions(wifi_screen.handle_button(hit[1]))
                    hovered_wifi = None
                if state.phase != Phase.WIFI:
                    hovered_wifi = None
                    gate.invalidate()
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_LEFT:
                    state.move_selection(-1)
                elif event.key == pygame.K_RIGHT:
                    state.move_selection(1)
                elif event.key == pygame.K_RETURN:
                    if state.selected.restarts:
                        state.request_confirmation(RESTART_PREFIX + state.selected.id)
                        hovered_footer = None
                    else:
                        real_screen = launch(state, real_screen, icons, auto_id)
                    gate.invalidate()
                elif event.key == pygame.K_s:
                    state.request_confirmation("shutdown")
                    hovered_footer = None
                elif event.key == pygame.K_r:
                    # Not shown in the footer hint (only S/Q are), and
                    # deliberately left out of the confirmation-dialog
                    # treatment added for S/Q - see the 2026-09-27
                    # decision to leave R exactly as it was.
                    subprocess.run(["systemctl", "reboot"])
                elif event.key == pygame.K_q:
                    state.request_confirmation("quit")
                    hovered_footer = None
                elif event.key == pygame.K_a:
                    store.toggle(state.selected.id, allowed=not state.selected.restarts)
                    auto_id = marked_id()
                elif event.key == pygame.K_w:
                    open_wifi()
                    gate.invalidate()
            elif event.type == pygame.MOUSEMOTION:
                # Hover selects, mirroring the arrow keys - so someone
                # without a keyboard can see what they're about to pick
                # before committing with a click. event.pos is already in
                # screen coordinates, matching item_layout()/hit_test()
                # directly now that there's no separate logical surface.
                index = hit_test(_system_items_visual(state, icons, auto_id), event.pos)
                if index is not None:
                    state.select_index(index)
                hovered_footer = footer_hit_test(_system_items_visual(state, icons, auto_id), event.pos)
                hovered_icon = icon_hit_test(wifi_status, event.pos, _picker_row_count(len(state.systems)))
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                footer_choice = footer_hit_test(_system_items_visual(state, icons, auto_id), event.pos)
                if icon_hit_test(wifi_status, event.pos, _picker_row_count(len(state.systems))):
                    open_wifi()
                    hovered_icon = False
                    gate.invalidate()
                elif footer_choice is not None:
                    state.request_confirmation(footer_choice)
                    hovered_footer = None
                else:
                    index = hit_test(_system_items_visual(state, icons, auto_id), event.pos)
                    if index is not None:
                        state.select_index(index)
                        if state.selected.restarts:
                            state.request_confirmation(RESTART_PREFIX + state.selected.id)
                            hovered_footer = None
                        else:
                            real_screen = launch(state, real_screen, icons, auto_id)
                        gate.invalidate()

        view_key = (
            state.phase, state.selected_index, state.header_text(),
            state.pending_action, hovered_footer, hovered_confirm, auto_id,
            # only what the corner icon shows: a change of signal strength alone does not repaint the picker
            (wifi_status.state, wifi_status.ssid), hovered_icon,
            wifi_screen.view_key() if state.phase == Phase.WIFI else None, hovered_wifi,
        )
        if gate.should_draw(view_key):
            items = _system_items_visual(state, icons, auto_id)
            if state.phase == Phase.WIFI:
                _draw_wifi(real_screen, wifi_screen, hovered_wifi)
            elif state.phase == Phase.CONFIRMING:
                _draw_confirmation(real_screen, state.header_text(), items, state.pending_action, hovered_confirm, names,
                                   wifi_status=wifi_status)
            else:
                _draw_frame(real_screen, state.header_text(), items, hovered_footer,
                            wifi_status=wifi_status, hovered_icon=hovered_icon)

    worker.close()
    pygame.quit()


def _launch_selected(
    state: LauncherState,
    real_screen: pygame.Surface,
    icons: dict[str, pygame.Surface],
    auto_id: str | None = None,
    command: list[str] | None = None,
    header: str | None = None,
    restart: bool = False,
) -> pygame.Surface:
    """Run the highlighted system, or `command` (with its own `header`) if
    given, with the picker stepping aside until it exits. With `restart`
    (the command restarts the Pi) a non-zero exit means it refused, and is
    shown as a failed launch; a zero exit just means the restart is queued."""
    state.start_selected()

    # Render and flip one STARTING-phase frame first, so the
    # "STARTING <NAME>..." header text is actually visible for a moment
    # rather than being set and discarded before the next flip.
    items = _system_items_visual(state, icons, auto_id)
    _draw_frame(real_screen, header or state.header_text(), items)

    # Cover the screen in solid black and leave this window mapped, rather
    # than tearing the display down and recreating it. There's no window
    # manager in this kiosk session to iconify/hide us any other way, and
    # destroying and recreating the display briefly exposes the bare X11
    # root window (the desktop background) in the gap. Left mapped and
    # black, this window just sits behind whatever the emulator maps on
    # top of it - X11 stacks a newly-mapped window above existing ones by
    # default with no window manager involved - and reappears exactly as
    # it was the instant the emulator's window is gone.
    real_screen.fill((0, 0, 0))
    pygame.display.flip()

    # Release input grab so the emulator's own window can actually receive
    # keyboard/mouse input - holding it while a second window is meant to
    # be focused would fight the emulator for input.
    pygame.event.set_grab(False)
    # pygame.event.set_grab(False) alone releases SDL's own bookkeeping
    # but was observed to leave the actual X11 pointer grab in place when
    # launching via a mouse click (not Enter) - see x11focus.py's
    # release_pointer_grab() docstring for the symptom this fixes.
    x11focus.release_pointer_grab()
    # The actual fix for LisaEm's mouse freezing when launched by click:
    # let the emulator's about-to-map window pick up real X input focus
    # itself instead of leaving it pinned on this (now backgrounded)
    # window - see release_focus_to_pointer_root()'s docstring.
    x11focus.release_focus_to_pointer_root()
    # Basilisk II and Mini vMac both take over the cursor themselves once
    # running, so the launcher's big custom pointer naturally disappears;
    # LisaEm never touches cursor state at all, so without this it just
    # keeps showing our last-defined cursor image on top of LisaEm's own
    # screen for the whole session. Hide it explicitly instead of
    # depending on each emulator's own behavior.
    pygame.mouse.set_visible(False)
    _diag_log(f"pre-launch grab={pygame.event.get_grab()} active={pygame.display.get_active()}")

    launch_failed = False
    try:
        # start_new_session detaches the emulator into its own process
        # group. Without it, the emulator shares this process's group by
        # default, and at least one emulator (Basilisk II) sends a signal
        # to its whole process group as part of its shutdown sequence -
        # which was killing this launcher process too, silently, with no
        # traceback, the instant the guest OS finished shutting down.
        result = subprocess.run(command or state.selected.command, start_new_session=True)
        if restart and result.returncode != 0:
            launch_failed = True
    except OSError:
        # Missing binary, permission denied, etc. Don't let a bad
        # `command` entry crash the whole kiosk process - under
        # Restart=always that would just silently respawn back to the
        # picker with no indication of what went wrong.
        launch_failed = True
    finally:
        state.finish_starting()
        _diag_log(f"post-subprocess.run() returned, launch_failed={launch_failed} "
                  f"grab-before-reclaim={pygame.event.get_grab()} active={pygame.display.get_active()}")
        # Reclaim input focus now that the emulator's window is gone (see
        # the comment in main() - X11 doesn't reliably hand it back on
        # its own with no window manager in this session).
        pygame.mouse.set_visible(True)
        pygame.event.set_grab(True)
        x11focus.reclaim_focus(real_screen)
        _diag_log(f"grab-after-reclaim={pygame.event.get_grab()} active={pygame.display.get_active()}")
        # Drain keystrokes queued while the emulator subprocess was
        # running, so e.g. a leftover Enter doesn't immediately relaunch
        # it once the picker's event loop resumes.
        pygame.event.clear()

    if launch_failed:
        _draw_frame(real_screen, "LAUNCH FAILED", _system_items_visual(state, icons, auto_id))
        pygame.time.wait(1000)
    elif restart:
        # The restart is queued and the Pi is about to go down. Leave the
        # screen black rather than flashing the picker back for the seconds
        # it takes; if nothing happens within a minute, show the picker.
        pygame.time.wait(_RESTART_GRACE_MS)
        pygame.event.clear()

    return real_screen


if __name__ == "__main__":
    sys.exit(main() or 0)
