"""The Wi-Fi icon and screen wired into the real launcher loop (see test_launcher_autostart.py for how these drive
launcher.main() under the dummy video driver). The Wi-Fi calls go to a FakeBackend."""

import functools
import subprocess
import time

import pygame
import pytest

import launcher
import wifi
import wifi_view
from rendering import _row_count
from tests.fakes import FakeBackend
from tests.test_launcher_autostart import (  # noqa: F401 (env is a fixture)
    Env,
    env,
    launcher_is_up,
    press,
    press_until,
    wait_until,
)

HOME = wifi.Network("HomeNet", 80, "wpa-psk")
CAFE = wifi.Network("Cafe: West", 60, "wpa-psk")
OPEN = wifi.Network("Open Net", 40, "open")


def type_text(text):
    for ch in text:
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=ord(ch.lower()), mod=0, unicode=ch, scancode=0))
        time.sleep(0.02)


def click(pos):
    pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(0, 0, 0)))
    time.sleep(0.05)
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1))


def calls(backend, name):
    return [c for c in backend.calls if c[0] == name]


@pytest.fixture
def wifi_env(env, monkeypatch):
    """The launcher run against a fake backend; the backend is made by the test through `use(backend, seconds)`."""
    def use(backend, poll_seconds=60.0):
        monkeypatch.setattr(launcher, "main", functools.partial(launcher.main, wifi_backend=backend,
                                                                wifi_poll_seconds=poll_seconds))
        return backend
    env.use = use
    return env


def systemctl_spy(monkeypatch):
    seen = []
    real = subprocess.run

    def run(command, *args, **kwargs):
        if isinstance(command, list) and command[:1] == ["systemctl"]:
            seen.append(command)
            return subprocess.CompletedProcess(command, 0)
        return real(command, *args, **kwargs)

    monkeypatch.setattr(launcher.subprocess, "run", run)
    return seen


def test_the_picker_works_with_no_wifi_at_all(wifi_env):
    # Catches: the Wi-Fi code getting in the way of the picker when there is no network.
    backend = wifi_env.use(FakeBackend(status=wifi.Status("unavailable")))
    seen = []

    def script():
        launcher_is_up()
        press(pygame.K_RIGHT)
        time.sleep(0.2)
        press(pygame.K_a)
        seen.append(wait_until(lambda: wifi_env.store.get() == "sys2"))

    wifi_env.run(script)
    assert seen == [True]
    assert calls(backend, "status")


def test_w_opens_the_wifi_screen_and_escape_returns(wifi_env):
    backend = wifi_env.use(FakeBackend(networks=[HOME]))
    seen = []

    def script():
        launcher_is_up()
        press(pygame.K_w)
        seen.append(wait_until(lambda: calls(backend, "scan")))
        press(pygame.K_ESCAPE)
        time.sleep(0.3)
        seen.append(press_until(pygame.K_a, lambda: wifi_env.store.get() == "sys1"))

    wifi_env.run(script)
    assert seen == [True, True]


def test_clicking_the_icon_opens_it(wifi_env):
    backend = wifi_env.use(FakeBackend(networks=[HOME]))
    seen = []

    def script():
        launcher_is_up()
        time.sleep(0.3)
        rect = wifi_view.wifi_icon_rect(wifi.Status("disconnected"), _row_count(3))
        click(rect.center)
        seen.append(wait_until(lambda: calls(backend, "scan")))

    wifi_env.run(script)
    assert seen == [True]


def test_typing_picker_letters_in_the_password_field_does_not_shut_down_or_quit(wifi_env, monkeypatch):
    # Catches: S, R, Q or A typed into a password being taken as the picker's shut down, reboot, quit or auto-start.
    spied = systemctl_spy(monkeypatch)
    backend = wifi_env.use(FakeBackend(networks=[HOME]))
    seen = []

    def script():
        launcher_is_up()
        press(pygame.K_w)
        wait_until(lambda: calls(backend, "scan"))
        time.sleep(0.3)
        press(pygame.K_RETURN)  # the secured network: the password step
        time.sleep(0.3)
        type_text("sqra1234")
        time.sleep(0.2)
        press(pygame.K_RETURN)
        seen.append(wait_until(lambda: calls(backend, "connect")))

    wifi_env.run(script)
    assert seen == [True]
    assert calls(backend, "connect") == [("connect", "HomeNet", "sqra1234")]
    assert spied == []
    assert wifi_env.store.get() is None


def test_connecting_sends_the_exact_name_and_password(wifi_env):
    backend = wifi_env.use(FakeBackend(networks=[CAFE]))

    def script():
        launcher_is_up()
        press(pygame.K_w)
        wait_until(lambda: calls(backend, "scan"))
        time.sleep(0.3)
        press(pygame.K_RETURN)
        time.sleep(0.3)
        type_text(' pass "q" ')
        time.sleep(0.2)
        press(pygame.K_RETURN)
        wait_until(lambda: calls(backend, "connect"))

    wifi_env.run(script)
    assert calls(backend, "connect") == [("connect", "Cafe: West", ' pass "q" ')]


def test_a_wrong_password_returns_to_the_field_with_the_text_kept(wifi_env):
    backend = wifi_env.use(FakeBackend(networks=[HOME], connect_result=wifi.Result(False, "wrong password")))

    def script():
        launcher_is_up()
        press(pygame.K_w)
        wait_until(lambda: calls(backend, "scan"))
        time.sleep(0.3)
        press(pygame.K_RETURN)
        time.sleep(0.3)
        type_text("password1")
        time.sleep(0.2)
        press(pygame.K_RETURN)
        wait_until(lambda: len(calls(backend, "connect")) == 1)
        time.sleep(0.5)  # back at the field, the text kept
        type_text("2")
        time.sleep(0.2)
        press(pygame.K_RETURN)
        wait_until(lambda: len(calls(backend, "connect")) == 2)

    wifi_env.run(script)
    assert [c[2] for c in calls(backend, "connect")] == ["password1", "password12"]


def test_status_is_refreshed_on_a_timer(wifi_env):
    backend = wifi_env.use(FakeBackend(), poll_seconds=0.3)
    seen = []

    def script():
        launcher_is_up()
        seen.append(wait_until(lambda: len(calls(backend, "status")) >= 3, timeout=4))

    wifi_env.run(script)
    assert seen == [True]


def test_status_is_refreshed_at_once_when_an_emulator_returns(wifi_env):
    # Catches: an icon that stays stale for up to a full interval after an emulator exits.
    backend = wifi_env.use(FakeBackend(), poll_seconds=60.0)
    seen = {}

    def script():
        launcher_is_up()
        time.sleep(0.5)
        seen["before"] = len(calls(backend, "status"))
        press(pygame.K_RETURN)  # starts sys1; the test "emulator" exits at once
        seen["after"] = wait_until(lambda: len(calls(backend, "status")) > seen["before"], timeout=5)

    wifi_env.run(script)
    assert seen["before"] == 1
    assert seen["after"] is True


def test_a_hanging_backend_does_not_stall_the_picker(wifi_env):
    # Catches: a Wi-Fi call made on the main thread.
    wifi_env.use(FakeBackend(delay=3.0))
    seen = []

    def script():
        launcher_is_up()
        press(pygame.K_RIGHT)
        time.sleep(0.2)
        start = time.monotonic()
        press(pygame.K_a)
        seen.append(wait_until(lambda: wifi_env.store.get() == "sys2", timeout=1.0))
        seen.append(time.monotonic() - start < 1.0)

    wifi_env.run(script)
    assert seen == [True, True]


def test_picker_keys_do_nothing_while_the_wifi_screen_is_open(wifi_env, monkeypatch):
    spied = systemctl_spy(monkeypatch)
    backend = wifi_env.use(FakeBackend(networks=[HOME]))
    seen = []

    def script():
        launcher_is_up()
        press(pygame.K_w)
        wait_until(lambda: calls(backend, "scan"))
        time.sleep(0.3)
        for key in (pygame.K_RIGHT, pygame.K_a, pygame.K_s, pygame.K_q, pygame.K_r):
            press(key)
            time.sleep(0.1)
        time.sleep(0.3)
        seen.append(wifi_env.store.get() is None)
        press(pygame.K_ESCAPE)
        time.sleep(0.3)
        seen.append(press_until(pygame.K_a, lambda: wifi_env.store.get() == "sys1"))

    wifi_env.run(script)
    assert seen == [True, True]  # nothing marked while open; after Escape A marks the first system, so RIGHT did nothing
    assert spied == []


def test_a_network_can_be_joined_with_the_mouse_alone_using_the_on_screen_keyboard(wifi_env):
    # Stage 2: no keyboard at all. The test mirrors the launcher's Wi-Fi screen to find where to click.
    from wifi_state import WifiPhase, WifiScreen
    backend = wifi_env.use(FakeBackend(networks=[HOME]))
    mirror = WifiScreen()
    mirror.set_networks([HOME])
    mirror.set_status(wifi.Status("disconnected"))

    def script():
        launcher_is_up()
        icon = wifi_view.wifi_icon_rect(wifi.Status("disconnected"), _row_count(3))
        click(icon.center)
        wait_until(lambda: calls(backend, "scan"))
        time.sleep(0.4)
        click(wifi_view.wifi_layout(mirror)["rows"][0][1].center)  # the secured network: the password step
        time.sleep(0.4)
        mirror.phase = WifiPhase.PASSWORD
        click(wifi_view.wifi_layout(mirror)["buttons"]["keyboard"].center)
        time.sleep(0.4)
        mirror.keyboard_shown = True
        keys = wifi_view.keyboard_layout(mirror)
        for label in ("p", "a", "s", "s", "1", "2", "3", "4"):
            click(keys[label].center)
            time.sleep(0.1)
        time.sleep(0.3)
        click(wifi_view.wifi_layout(mirror)["buttons"]["connect"].center)
        wait_until(lambda: calls(backend, "connect"))

    wifi_env.run(script)
    assert calls(backend, "connect") == [("connect", "HomeNet", "pass1234")]


def test_the_password_never_reaches_the_launchers_log(wifi_env, monkeypatch, tmp_path, capsys):
    # Catches: the key diagnostics printing each typed character to the journal and focus_diag.log.
    log = tmp_path / "focus_diag.log"
    monkeypatch.setattr(launcher, "_DIAG_LOG_PATH", str(log))
    backend = wifi_env.use(FakeBackend(networks=[HOME]))

    def script():
        launcher_is_up()
        press(pygame.K_w)
        wait_until(lambda: calls(backend, "scan"))
        time.sleep(0.3)
        press(pygame.K_RETURN)
        time.sleep(0.3)
        type_text("zq#jx!kv9")
        time.sleep(0.2)
        press(pygame.K_RETURN)
        wait_until(lambda: calls(backend, "connect"))

    wifi_env.run(script)
    assert calls(backend, "connect") == [("connect", "HomeNet", "zq#jx!kv9")]
    seen = capsys.readouterr().out + (log.read_text() if log.exists() else "")
    for ch in "zq#jx!kv9":
        assert f"'unicode': '{ch}'" not in seen, ch


def test_f_alone_does_not_forget_but_f_then_return_does(wifi_env):
    backend = wifi_env.use(FakeBackend(status=wifi.Status("connected", "HomeNet", 80), networks=[HOME]))
    seen = []

    def script():
        launcher_is_up()
        press(pygame.K_w)
        wait_until(lambda: calls(backend, "scan"))
        time.sleep(0.4)
        type_text("f")
        time.sleep(0.4)
        seen.append(not calls(backend, "forget"))
        press(pygame.K_RETURN)
        seen.append(wait_until(lambda: calls(backend, "forget")))

    wifi_env.run(script)
    assert seen == [True, True]
    assert calls(backend, "forget") == [("forget", "HomeNet")]


def test_a_failed_scan_leaves_the_launcher_running(wifi_env):
    backend = FakeBackend()
    backend.scan_failure = wifi.Result(False, "not allowed")
    wifi_env.use(backend)
    seen = []

    def script():
        launcher_is_up()
        press(pygame.K_w)
        wait_until(lambda: calls(backend, "scan"))
        time.sleep(0.4)
        press(pygame.K_ESCAPE)
        time.sleep(0.3)
        seen.append(press_until(pygame.K_a, lambda: wifi_env.store.get() == "sys1"))

    wifi_env.run(script)
    assert seen == [True]


def test_a_change_of_signal_strength_alone_does_not_change_the_picker(wifi_env, monkeypatch):
    # The main screen shows only whether the Pi is connected (and to what); strength belongs to the Wi-Fi screen.
    keys = []

    class Recording(launcher.RedrawGate):
        def should_draw(self, key):
            keys.append(key)
            return super().should_draw(key)

    monkeypatch.setattr(launcher, "RedrawGate", Recording)
    backend = wifi_env.use(FakeBackend(status=wifi.Status("connected", "HomeNet", 80)), poll_seconds=0.2)
    seen = []

    def script():
        launcher_is_up()
        time.sleep(0.5)
        before = keys[-1]
        for signal in (20, 55, 90):
            backend.set_status(wifi.Status("connected", "HomeNet", signal))
            time.sleep(0.45)
            seen.append(keys[-1] == before)
        backend.set_status(wifi.Status("disconnected"))
        seen.append(wait_until(lambda: keys[-1] != before))

    wifi_env.run(script)
    assert seen == [True, True, True, True]
