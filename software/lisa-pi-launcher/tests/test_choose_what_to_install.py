"""A Pi set up with only some of the emulators: provision.sh can leave each one
out, and the picker shows only what is installed."""

import re
import subprocess
from pathlib import Path

import pytest

from config import load_config

LAUNCHER_DIR = Path(__file__).resolve().parent.parent
PROVISION = LAUNCHER_DIR.parent.parent / "scripts" / "provision.sh"

# id -> the program whose absence means "not installed on this Pi"
PROGRAMS = {
    "lisa": "{home}/lisaem-fixes-src/bin/lisaem",
    "macintosh6": "{home}/minivmac-final/minivmac",
    "next": "/usr/bin/previous",
    "apple2": "/usr/bin/linapple",
}


@pytest.mark.parametrize("system_id", PROGRAMS)
def test_a_tile_is_hidden_when_its_emulator_is_not_installed(system_id, monkeypatch):
    # Catches: a Pi set up without this emulator showing a tile that can only
    # answer LAUNCH FAILED.
    monkeypatch.setenv("HOME", "/home/someone")
    entry = next(s for s in load_config(str(LAUNCHER_DIR / "config.json")) if s.id == system_id)
    assert entry.only_if == PROGRAMS[system_id].format(home="/home/someone")


def step_guard(title):
    """The 'if' line that opens the block holding this step."""
    before = PROVISION.read_text().split(f'step "{title}')[0]
    return before.rstrip().splitlines()[-1]


@pytest.mark.parametrize("title, variable", [
    ("3. wxWidgets", "SKIP_LISAEM"),
    ("4. LisaEm", "SKIP_LISAEM"),
    ("5. Mini vMac", "SKIP_MINIVMAC"),
])
def test_the_slow_builds_can_be_left_out(title, variable):
    # Catches: an hour of building wxWidgets on a Pi that will not run LisaEm.
    assert step_guard(title) == f'if [ "${variable}" -eq 0 ]; then'


@pytest.mark.parametrize("flag, variable", [
    ("--skip-lisaem", "SKIP_LISAEM"),
    ("--skip-minivmac", "SKIP_MINIVMAC"),
])
def test_the_flags_set_their_variables(flag, variable):
    # Catches: a documented flag refused as an unknown argument.
    text = PROVISION.read_text()
    assert re.search(rf"^{variable}=0$", text, re.M)
    assert re.search(rf"^\s*{flag}\) {variable}=1 ;;$", text, re.M)
    help_text = subprocess.run(["bash", str(PROVISION), "--help"], capture_output=True, text=True).stdout
    assert flag in help_text


def test_provision_is_valid_bash():
    # Catches: an unbalanced if/fi around a step.
    assert subprocess.run(["bash", "-n", str(PROVISION)]).returncode == 0
