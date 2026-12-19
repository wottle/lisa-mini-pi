"""Basilisk II's LED wrapper and what the power button does while it runs (basilisk-run-with-led.sh, basilisk-power.sh,
x11-close-window.py, the watcher's dispatch), run for real against stand-ins: no display needed."""

import json
import os
import re
import stat
import subprocess
import sys
import time
from pathlib import Path

import pytest

LAUNCHER = Path(__file__).resolve().parent.parent
WRAPPER = LAUNCHER / "basilisk-run-with-led.sh"
POWER = LAUNCHER / "basilisk-power.sh"
CLOSER = LAUNCHER / "x11-close-window.py"
WATCHER = LAUNCHER / "lisa-power-button-watcher.sh"


def script(path, body):
    path.write_text("#!/bin/sh\n" + body)
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


# -- the LED wrapper ------------------------------------------------------------------

def wrapper_env(tmp_path, binary):
    bindir = tmp_path / "bin"
    bindir.mkdir(exist_ok=True)
    script(bindir / "pinctrl", f'echo "$@" >> "{tmp_path}/pinctrl.log"\n')
    return dict(os.environ, HOME=str(tmp_path), BASILISK_BIN=str(binary), PATH=f"{bindir}{os.pathsep}{os.environ['PATH']}")


def test_the_led_goes_on_before_basilisk_starts_and_off_after_it_exits(tmp_path):
    # Catches: a button that does something with no light to say so, or a light left on after the emulator ends.
    binary = script(tmp_path / "BasiliskII", f'echo started >> "{tmp_path}/order"\n')
    subprocess.run([str(WRAPPER)], env=wrapper_env(tmp_path, binary), check=True, timeout=10)
    pins = (tmp_path / "pinctrl.log").read_text().splitlines()
    assert pins[0] == "set 18 op dh" and pins[-1] == "set 18 dl"
    assert (tmp_path / "order").read_text() == "started\n"


def test_the_led_goes_off_when_basilisk_fails_too(tmp_path):
    binary = script(tmp_path / "BasiliskII", "exit 3\n")
    result = subprocess.run([str(WRAPPER)], env=wrapper_env(tmp_path, binary), timeout=10)
    assert result.returncode == 3, "the emulator's exit status must reach the launcher"
    assert (tmp_path / "pinctrl.log").read_text().splitlines()[-1] == "set 18 dl"


def test_the_launchers_arguments_reach_basilisk(tmp_path):
    binary = script(tmp_path / "BasiliskII", f'echo "$@" > "{tmp_path}/args"\n')
    subprocess.run([str(WRAPPER), "--disk", "/x.img"], env=wrapper_env(tmp_path, binary), check=True, timeout=10)
    assert (tmp_path / "args").read_text().split() == ["--disk", "/x.img"]


def test_the_launcher_config_starts_basilisk_through_the_wrapper():
    entries = json.loads((LAUNCHER / "config.json").read_text())
    systems = entries["systems"] if isinstance(entries, dict) else entries
    basilisk = next(s for s in systems if s["id"] == "macintosh")
    assert basilisk["command"][0].endswith("basilisk-run-with-led.sh")


# -- the button's action ----------------------------------------------------------------

def power_env(tmp_path, window="12345", pid="4242"):
    sent = tmp_path / "sent"
    closer = script(tmp_path / "close", f'echo "$1" >> "{sent}"\n')
    xdotool = script(tmp_path / "xdotool", f'[ -n "{window}" ] && echo "{window}"\nexit 0\n')
    pgrep = script(tmp_path / "fake-pgrep", f'[ -n "{pid}" ] && echo "{pid}"\n')
    env = dict(os.environ, HOME=str(tmp_path), X11_CLOSE=str(closer), XDOTOOL=str(xdotool), PGREP=str(pgrep), DISPLAY=":0",
               POWER_STAMP=str(tmp_path / "stamp"), POWER_LOG=str(tmp_path / "log"), POWER_GAP="3")
    return env, sent


def press(env):
    return subprocess.run([str(POWER)], env=env, capture_output=True, text=True, timeout=10)


def test_a_press_sends_one_close_request_to_the_basilisk_window(tmp_path):
    env, sent = power_env(tmp_path, window="12582922")
    assert press(env).returncode == 0
    assert sent.read_text().split() == ["12582922"]


def test_a_second_press_within_the_gap_is_ignored(tmp_path):
    # Catches: a double press sending the Mac a second Power key while its dialog is up.
    env, sent = power_env(tmp_path)
    press(env)
    press(env)
    assert len(sent.read_text().split()) == 1
    assert "ignored" in (tmp_path / "log").read_text()


def test_a_press_after_the_gap_sends_again(tmp_path):
    env, sent = power_env(tmp_path)
    env["POWER_GAP"] = "0"
    press(env)
    time.sleep(1.1)
    press(env)
    assert len(sent.read_text().split()) == 2


def test_no_visible_basilisk_window_means_nothing_is_sent(tmp_path):
    # Catches: sending a close request to some other window when Basilisk has none (yet).
    env, sent = power_env(tmp_path, window="")
    result = press(env)
    assert result.returncode == 1 and not sent.exists()
    assert "no visible window" in (tmp_path / "log").read_text()


def test_basilisk_not_running_means_nothing_is_sent(tmp_path):
    env, sent = power_env(tmp_path, pid="")
    result = press(env)
    assert result.returncode == 1 and not sent.exists()
    assert "not running" in (tmp_path / "log").read_text()


def test_the_window_is_found_by_process_id_and_never_by_title(tmp_path):
    # Catches: going back to a --name search: the packaged build's screen window has its title only in the UTF-8
    # property, which xdotool's --name cannot read, so three real button presses found no window (Pi, 2026-12-18).
    argv = tmp_path / "argv"
    xdotool = script(tmp_path / "recording-xdotool", f'echo "$@" > "{argv}"\necho 7\n')
    env, sent = power_env(tmp_path, pid="3282")
    env["XDOTOOL"] = str(xdotool)
    press(env)
    recorded = argv.read_text()
    assert "--pid 3282" in recorded and "--onlyvisible" in recorded and "--name" not in recorded
    assert sent.read_text().split() == ["7"]


def test_nothing_answers_the_guests_dialog(tmp_path):
    # Catches: the script pressing Return for the user. The dialog is the user's to confirm, and in the picker a
    # stray Return would start the highlighted system.
    text = POWER.read_text()
    code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    assert "key" not in code and "Return" not in code and "click" not in code


# -- the close-window helper and the watcher ------------------------------------------------

def test_the_helper_compiles_and_refuses_a_missing_argument():
    result = subprocess.run([sys.executable, str(CLOSER)], capture_output=True, text=True, timeout=10)
    assert result.returncode == 2 and "WM_DELETE_WINDOW" in result.stderr


def test_the_helper_sends_a_polite_close_not_a_destroy():
    # Catches: a swap to XDestroyWindow or XKillClient, which would end Basilisk II without the guest's say.
    text = CLOSER.read_text()
    assert "WM_DELETE_WINDOW" in text and "XDestroyWindow" not in text and "XKillClient" not in text


def test_the_watcher_calls_the_script_for_basilisk_and_still_ignores_mini_vmac():
    text = WATCHER.read_text()
    basilisk = re.search(r'pgrep -x BasiliskII[^\n]*\n(?:[^\n]*\n){1,3}?\s*"\$SCRIPT_DIR/basilisk-power\.sh"', text)
    assert basilisk, "the Basilisk II branch must run basilisk-power.sh"
    mini = text[text.index("pgrep -x minivmac"):]
    assert "ignoring" in mini.split("elif")[0].split("else")[0]
