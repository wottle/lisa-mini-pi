"""The Aurora68 card: an entry that is hidden unless installed (only_if) and
whose command restarts the whole Pi (restarts), plus aurora68-boot.sh itself.

The launcher tests drive the real launcher.main() under the dummy video driver
(see test_launcher_autostart.py); the script tests run aurora68-boot.sh for
real with a stand-in for the restart command."""

import json
import os
import stat
import subprocess
import sys
import time
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

import cursor
import launcher
import theme
from autostart import AutoStart
from bitmap_font import text_size
from config import SystemEntry, available, load_config
from rendering import confirmation_message
from tests.test_launcher_autostart import (  # noqa: F401
    Env,
    ICON,
    launcher_is_up,
    press,
    press_until,
    wait_until,
)

SCRIPT = Path(__file__).resolve().parent.parent / "aurora68-boot.sh"
LAUNCHER_DIR = SCRIPT.parent


# -- config ------------------------------------------------------------------

def write_config(tmp_path, entry_extra):
    entry = {"id": "x", "name": "X", "subtitle": "S", "icon": "i.png", "command": ["/bin/true"]}
    entry.update(entry_extra)
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"systems": [entry]}))
    return str(path)


def test_only_if_and_restarts_default_to_nothing_special(tmp_path):
    # Catches: the two new fields changing how every existing entry loads.
    (system,) = load_config(write_config(tmp_path, {}))
    assert system.only_if is None
    assert system.restarts is False


def test_only_if_and_restarts_are_read_and_home_is_expanded(tmp_path, monkeypatch):
    # Catches: only_if naming one user's home folder, or the flag being lost.
    monkeypatch.setenv("HOME", "/home/someone")
    (system,) = load_config(write_config(tmp_path, {"only_if": "$HOME/flag", "restarts": True}))
    assert system.only_if == "/home/someone/flag"
    assert system.restarts is True


@pytest.mark.parametrize("extra", [
    {"restarts": "yes"}, {"restarts": 1}, {"only_if": 5}, {"only_if": ""}, {"only_if": []}, {"only_if": ["/a", ""]}, {"only_if": ["/a", 5]},
])
def test_wrong_types_for_the_new_fields_are_rejected(tmp_path, extra):
    # Catches: a typo like "restarts": "false" (a truthy string) silently
    # turning on a restart-the-Pi confirmation, or an unusable only_if
    # silently showing or hiding a card.
    with pytest.raises(ValueError):
        load_config(write_config(tmp_path, extra))


def test_available_hides_an_entry_whose_only_if_path_is_missing(tmp_path):
    # Catches: the card showing on a Pi where Aurora68 is not installed.
    present = tmp_path / "kernel8.img"
    present.write_text("x")

    def entry(id_, only_if):
        return SystemEntry(id=id_, name=id_, subtitle="", icon="i", command=["c"], only_if=only_if)

    systems = [entry("always", None), entry("there", str(present)), entry("gone", str(tmp_path / "nope"))]
    assert [s.id for s in available(systems)] == ["always", "there"]


# -- the confirmation dialog ---------------------------------------------------

def test_the_restart_confirmation_names_the_system():
    # Catches: a restart asking the generic question, or crashing on an id
    # it has no name for.
    assert confirmation_message("restart:lisa-aurora68", {"lisa-aurora68": "AURORA68"}) == "RESTART INTO AURORA68?"
    assert confirmation_message("restart:unknown") == "RESTART INTO THE OTHER SYSTEM?"
    assert confirmation_message("shutdown") == "SHUT DOWN THE PI?"


def test_the_restart_question_and_the_card_text_fit_their_boxes():
    # Catches: the new wording or card text running past the dialog's or the
    # card's edge (the card is 160 px wide at 1x, the dialog 480 px).
    entry = next(s for s in load_config(str(LAUNCHER_DIR / "config.json")) if s.id == "lisa-aurora68")
    question = confirmation_message("restart:" + entry.id, {entry.id: entry.name})
    assert text_size(question, scale=theme.FONT_SCALE)[0] <= theme.CONFIRM_DIALOG_WIDTH - 40
    assert text_size(entry.name, scale=theme.FONT_SCALE)[0] <= theme.ITEM_BOX_WIDTH - 8
    assert text_size(entry.subtitle, scale=theme.SUBTITLE_FONT_SCALE)[0] <= theme.ITEM_BOX_WIDTH - 8


# -- auto-start -----------------------------------------------------------------

def test_a_restart_system_cannot_be_marked_for_auto_start(tmp_path):
    # Catches: marking it, which would restart the Pi into Aurora68 at every
    # Linux boot and again at every return, forever.
    store = AutoStart(tmp_path / "cfg", boot_id_path=tmp_path / "boot")
    assert store.toggle("lisa-aurora68", allowed=False) is None
    assert not (tmp_path / "cfg" / "autostart").exists()
    # and it leaves an existing mark alone
    store.toggle("lisa")
    assert store.toggle("lisa-aurora68", allowed=False) == "lisa"


# -- the launcher itself -----------------------------------------------------------

def make_env(tmp_path, monkeypatch, only_if_exists):
    marker = tmp_path / "kernel8.img"
    if only_if_exists:
        marker.write_text("x")

    def entry(sid, **extra):
        e = {"id": sid, "name": sid.upper(), "subtitle": "TEST", "icon": ICON,
             "command": [sys.executable, "-c",
                         f"open({str(tmp_path / 'launched.log')!r}, 'a').write({sid!r} + '\\n')"]}
        e.update(extra)
        return e

    systems = [entry("sys1"), entry("aur", only_if=str(marker), restarts=True)]
    (tmp_path / "config.json").write_text(json.dumps({"systems": systems}))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cursor, "set_cursor", lambda *a, **k: None)
    monkeypatch.setattr(launcher, "_RESTART_GRACE_MS", 0)
    return Env(tmp_path)


@pytest.fixture
def aur_env(tmp_path, monkeypatch):
    yield make_env(tmp_path, monkeypatch, only_if_exists=True)
    theme.apply_scale(1024, 768)


@pytest.fixture
def hidden_env(tmp_path, monkeypatch):
    yield make_env(tmp_path, monkeypatch, only_if_exists=False)
    theme.apply_scale(1024, 768)


def test_enter_on_the_restart_card_asks_first_and_cancel_runs_nothing(aur_env):
    # Catches: a stray Enter restarting the Pi, and Escape not cancelling.
    def script():
        launcher_is_up()
        press(pygame.K_RIGHT)
        time.sleep(0.2)
        press(pygame.K_RETURN)
        time.sleep(0.6)
        assert aur_env.launched() == []  # nothing ran: it is waiting for confirmation
        press(pygame.K_ESCAPE)
        time.sleep(0.3)
        assert aur_env.launched() == []
        # the picker is alive and unchanged: A marks the (non-restart) first card
        press(pygame.K_LEFT)
        time.sleep(0.2)
        assert press_until(pygame.K_a, lambda: aur_env.store.get() == "sys1")

    aur_env.run(script)


def test_confirming_runs_the_restart_command(aur_env):
    # Catches: confirm not reaching the command, or running a different card's.
    seen = []

    def script():
        launcher_is_up()
        press(pygame.K_RIGHT)
        time.sleep(0.2)
        press(pygame.K_RETURN)
        time.sleep(0.4)
        press(pygame.K_RETURN)
        seen.append(wait_until(lambda: aur_env.launched() == ["aur"]))

    aur_env.run(script)
    assert seen == [True]


def test_A_on_the_restart_card_writes_nothing(aur_env):
    # Catches: the AUTO mark being accepted for a card that restarts the Pi.
    def script():
        launcher_is_up()
        press(pygame.K_RIGHT)
        time.sleep(0.2)
        press(pygame.K_a)
        time.sleep(0.5)
        assert aur_env.store.get() is None
        assert not (aur_env.store._dir / "autostart").exists()
        # control: the same key on the first card does mark it
        press(pygame.K_LEFT)
        time.sleep(0.2)
        assert press_until(pygame.K_a, lambda: aur_env.store.get() == "sys1")

    aur_env.run(script)


def test_a_marker_naming_the_restart_card_does_not_start_it(aur_env):
    # Catches: a hand-edited or stale autostart file restarting the Pi at boot.
    aur_env.store._dir.mkdir(parents=True, exist_ok=True)
    (aur_env.store._dir / "autostart").write_text("aur\n")

    def script():
        launcher_is_up()
        time.sleep(0.8)

    aur_env.run(script)
    assert aur_env.launched() == []


def test_the_card_is_not_in_the_picker_when_the_file_is_missing(hidden_env):
    # Catches: the card appearing on a Pi without Aurora68. With it hidden
    # there is one card, so Right then Enter still launches the first one.
    def script():
        launcher_is_up()
        press(pygame.K_RIGHT)
        time.sleep(0.2)
        press_until(pygame.K_RETURN, lambda: hidden_env.launched() == ["sys1"])

    hidden_env.run(script)
    assert hidden_env.launched() == ["sys1"]


# -- aurora68-boot.sh ----------------------------------------------------------------

def boot_env(tmp_path, model, files=True):
    boot = tmp_path / "boot"
    (boot / "aurora68").mkdir(parents=True)
    if files:
        for name in ("kernel8.img", "cmdline.txt", "aurora68.cpio", "bcm2710-rpi-3-b.dtb"):
            (boot / "aurora68" / name).write_text("x")
        (boot / "tryboot.txt").write_text("os_prefix=aurora68/\n")
    model_file = tmp_path / "model"
    model_file.write_bytes(model.encode() + b"\0")  # the device tree's string ends in a NUL
    restart_log = tmp_path / "restart.log"
    stand_in = tmp_path / "fake-reboot"
    stand_in.write_text(f'#!/bin/sh\necho "$@" >> "{restart_log}"\n')
    stand_in.chmod(stand_in.stat().st_mode | stat.S_IXUSR)
    # A no-op sync: the real one flushes the whole machine's disks, which can
    # take long enough on a busy test machine to time the script out.
    bindir = tmp_path / "bin"
    bindir.mkdir()
    (bindir / "sync").write_text("#!/bin/sh\n")
    (bindir / "sync").chmod(0o755)
    env = dict(os.environ, PATH=f"{bindir}{os.pathsep}{os.environ['PATH']}", HOME=str(tmp_path), AURORA68_BOOT=str(boot), AURORA68_MODEL_FILE=str(model_file),
               AURORA68_REBOOT_CMD=f"{stand_in} reboot 0-tryboot", AURORA68_LOG=str(tmp_path / "log"),
               AURORA68_WIFI_SYNC=str(tmp_path / "no-such-helper"))  # never the real helper of the machine the tests run on
    return env, restart_log


def run_script(env):
    return subprocess.run([str(SCRIPT)], env=env, capture_output=True, text=True, timeout=10)


def test_the_script_is_executable():
    # Catches: a config entry that fails only when someone chooses it.
    assert os.access(SCRIPT, os.X_OK)


@pytest.mark.parametrize("model", ["Raspberry Pi 3 Model B Plus Rev 1.3", "Raspberry Pi 3 Model A Plus Rev 1.0",
                                   "Raspberry Pi 3 Model B Rev 1.2", "Raspberry Pi 4 Model B Rev 1.1"])
def test_every_supported_board_restarts(tmp_path, model):
    # Catches: a supported board refused (the Pi 4B joined on 2026-12-18).
    env, restart_log = boot_env(tmp_path, model)
    result = run_script(env)
    assert result.returncode == 0, result.stderr
    assert restart_log.read_text().split() == ["reboot", "0-tryboot"]


def test_on_a_supported_board_with_everything_in_place_it_restarts_once(tmp_path):
    # Catches: the one-shot restart not being asked for, or asked for twice.
    env, restart_log = boot_env(tmp_path, "Raspberry Pi 3 Model B Plus Rev 1.3")
    result = run_script(env)
    assert result.returncode == 0, result.stderr
    assert restart_log.read_text().split() == ["reboot", "0-tryboot"]


@pytest.mark.parametrize("model", [
    "Raspberry Pi 5 Model B Rev 1.0",
    "Raspberry Pi 400 Rev 1.0",  # the Pi 4's chips, never tried
    "Raspberry Pi Compute Module 4 Rev 1.0",
    "Raspberry Pi Zero 2 W Rev 1.0",
])
def test_it_refuses_a_board_aurora68_does_not_support_and_restarts_nothing(tmp_path, model):
    # Catches: restarting a Pi 400, a CM4 or a Pi 5 into something that has not been
    # tried there or has no support at all.
    env, restart_log = boot_env(tmp_path, model)
    result = run_script(env)
    assert result.returncode == 1
    assert "not supported" in result.stderr and model in result.stderr
    assert not restart_log.exists()


def test_it_refuses_when_the_model_cannot_be_read(tmp_path):
    # Catches: guessing the board when /proc/device-tree/model is missing.
    env, restart_log = boot_env(tmp_path, "Raspberry Pi 3 Model B")
    env["AURORA68_MODEL_FILE"] = str(tmp_path / "no-such-file")
    result = run_script(env)
    assert result.returncode == 1 and not restart_log.exists()


@pytest.mark.parametrize("missing", ["aurora68/kernel8.img", "aurora68/cmdline.txt", "aurora68/aurora68.cpio",
                                     "tryboot.txt", "aurora68/bcm2710-rpi-3-b.dtb"])
def test_it_refuses_when_any_boot_file_is_missing(tmp_path, missing):
    # Catches: restarting into a one-shot boot that cannot start (a black
    # screen until the next power cycle).
    env, restart_log = boot_env(tmp_path, "Raspberry Pi 3 Model B Rev 1.2")
    (Path(env["AURORA68_BOOT"]) / missing).unlink()
    result = run_script(env)
    assert result.returncode == 1
    assert (".dtb" if missing.endswith(".dtb") else missing) in result.stderr
    assert not restart_log.exists()


def test_it_fails_visibly_if_the_restart_command_fails(tmp_path):
    # Catches: the picker thinking the restart is under way when it is not.
    env, _ = boot_env(tmp_path, "Raspberry Pi 3 Model B Rev 1.2")
    env["AURORA68_REBOOT_CMD"] = "false"
    result = run_script(env)
    assert result.returncode == 1
    assert "failed" in result.stderr


def test_it_logs_what_it_did(tmp_path):
    # Catches: no record of why a restart was or was not done.
    env, _ = boot_env(tmp_path, "Raspberry Pi 3 Model B Rev 1.2")
    run_script(env)
    log = Path(env["AURORA68_LOG"]).read_text()
    assert "restarting into Aurora68" in log and "restart queued" in log


def test_only_if_may_name_several_files_and_each_is_expanded(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", "/home/someone")
    (system,) = load_config(write_config(tmp_path, {"only_if": ["$HOME/bin", "~/rom"]}))
    assert system.only_if == ["/home/someone/bin", "/home/someone/rom"]


def test_an_entry_with_several_files_is_hidden_unless_all_of_them_exist(tmp_path):
    # Catches: a tile shown for a half-installed system (the program without its ROM or disk).
    program, rom = tmp_path / "program", tmp_path / "rom"
    entry = SystemEntry(id="x", name="x", subtitle="", icon="i", command=["c"], only_if=[str(program), str(rom)])
    assert available([entry]) == []
    program.write_text("")
    assert available([entry]) == []
    rom.write_text("")
    assert available([entry]) == [entry]


def test_the_iigs_card_needs_its_program_rom_and_disk():
    from pathlib import Path
    data = json.loads((Path(__file__).resolve().parent.parent / "config.json").read_text())
    (gs,) = [s for s in data["systems"] if s["id"] == "apple2gs"]
    assert gs["only_if"] == ["$HOME/gsplus/gsplus", "$HOME/ROM.01", "$HOME/gsos.hdv"]


def test_the_dependency_check_skips_a_half_installed_hidden_entry(tmp_path):
    import check_deps
    config_path = tmp_path / "config.json"
    present = tmp_path / "present"
    present.write_text("")
    config_path.write_text(json.dumps({"systems": [{
        "id": "gs", "name": "GS", "subtitle": "", "icon": "icons/lisa.png",
        "command": [str(tmp_path / "missing-program")], "only_if": [str(present), str(tmp_path / "missing-rom")]}]}))
    results = check_deps._check_config_json_paths(str(config_path))
    assert len(results) == 1 and results[0].startswith("[SKIP] gs:")
