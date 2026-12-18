"""scripts/aurora68-install.sh (what provision.sh --aurora68-card runs), run for
real against a fake Raspberry Pi OS boot partition in a temporary folder."""

import hashlib
import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "aurora68-install.sh"
PI3 = "Raspberry Pi 3 Model B Plus Rev 1.3"
CARD_FILES = {
    "kernel8.img": b"KERNEL-1",
    "cmdline.txt": b"enable_cache debug mac.board=solo mac.cpu=lisa lisa.speed=4 bt=off wifi=off\n",
    "config.txt": b"[all]\nkernel=kernel8.img\narm_64bit=1\ninitramfs aurora68.cpio 0x10000000\n[pi3]\ngpu_mem=64\n",
    "aurora68.cpio": b"CPIO",
    "lisa-profile.dc42": b"EMPTY-PROFILE",
    "READ-ME-FIRST.txt": b"read me",
    # the files a card folder carries that must NEVER reach the Linux boot partition
    "get-firmware.sh": b"#!/bin/sh\necho would replace the firmware\n",
}
LINUX_CONFIG = b"# Raspberry Pi OS\narm_boost=1\ndtparam=audio=on\n"
LINUX_CMDLINE = b"console=tty1 root=PARTUUID=abcd-02 rootfstype=ext4 quiet\n"


def make(tmp_path, model=PI3):
    card = tmp_path / "card"
    (card / "LICENSES").mkdir(parents=True)
    for name, data in CARD_FILES.items():
        (card / name).write_bytes(data)
    (card / "LICENSES" / "MIT.txt").write_text("licence")
    boot = tmp_path / "boot"
    boot.mkdir()
    (boot / "config.txt").write_bytes(LINUX_CONFIG)
    (boot / "cmdline.txt").write_bytes(LINUX_CMDLINE)
    (boot / "start4.elf").write_bytes(b"LINUX-FIRMWARE")
    (boot / "bcm2710-rpi-3-b-plus.dtb").write_bytes(b"DTB-3B+")
    (boot / "bcm2711-rpi-4-b.dtb").write_bytes(b"DTB-4B")
    model_file = tmp_path / "model"
    model_file.write_bytes(model.encode() + b"\0")
    # a no-op sync: the real one flushes every disk on the machine and is slow
    bindir = tmp_path / "bin"
    bindir.mkdir()
    (bindir / "sync").write_text("#!/bin/sh\n")
    (bindir / "sync").chmod(0o755)
    env = dict(os.environ, PATH=f"{bindir}{os.pathsep}{os.environ['PATH']}",
               AURORA68_BOOT=str(boot), AURORA68_MODEL_FILE=str(model_file), SUDO="",
               # the installer also puts a helper in /usr/local/sbin and a file in /etc/sudoers.d: never the real ones in a test
               AURORA68_SBIN=str(tmp_path / "sbin"), AURORA68_SUDOERS_DIR=str(tmp_path / "sudoers.d"), AURORA68_USER="kiosk",
               AURORA68_FIRMWARE_DIR=str(tmp_path / "lib-firmware"), AURORA68_SKIP_VISUDO="1")
    return card, boot, env


def run(env, mode, card):
    return subprocess.run([str(SCRIPT), mode, str(card)], env=env, capture_output=True, text=True, timeout=20)


def snapshot(root):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(Path(root).rglob("*")) if p.is_file()}


def test_the_script_is_executable():
    # Catches: provision.sh failing at "Permission denied" when it calls this.
    assert os.access(SCRIPT, os.X_OK)


@pytest.mark.parametrize("model", [
    "Raspberry Pi 5 Model B Rev 1.0",
    "Raspberry Pi 400 Rev 1.0",              # the Pi 4's chips, never tried
    "Raspberry Pi Compute Module 4 Rev 1.0",
    "Raspberry Pi Zero 2 W Rev 1.0",
])
@pytest.mark.parametrize("mode", ["check", "install"])
def test_an_unsupported_board_is_refused_and_nothing_is_written(tmp_path, model, mode):
    # Catches: installing Aurora68 on a Pi it has not been tried on (the 400 and
    # the CM4) or that has no support at all (Pi 5).
    card, boot, env = make(tmp_path, model)
    before = snapshot(boot)
    result = run(env, mode, card)
    assert result.returncode == 1
    assert "not supported" in result.stderr and "Raspberry Pi 3" in result.stderr
    assert snapshot(boot) == before


def test_check_passes_on_a_pi_3_and_writes_nothing(tmp_path):
    # Catches: the early check changing the system before the run has started.
    card, boot, env = make(tmp_path)
    before = snapshot(boot)
    assert run(env, "check", card).returncode == 0
    assert snapshot(boot) == before


@pytest.mark.parametrize("missing", ["kernel8.img", "cmdline.txt", "config.txt", "aurora68.cpio"])
def test_a_folder_without_a_core_file_is_refused(tmp_path, missing):
    # Catches: installing half a card, or the wrong folder (such as the repo root).
    card, boot, env = make(tmp_path)
    (card / missing).unlink()
    result = run(env, "install", card)
    assert result.returncode == 1 and missing in result.stderr
    assert not (boot / "aurora68").exists()


def test_install_lays_out_aurora68_and_leaves_linux_alone(tmp_path):
    # Catches: Aurora68's files in the wrong place, Linux's own config.txt,
    # cmdline.txt or firmware being changed, and the card folder's firmware
    # script or files reaching the Linux boot partition.
    card, boot, env = make(tmp_path)
    result = run(env, "install", card)
    assert result.returncode == 0, result.stderr
    a = boot / "aurora68"
    assert (a / "kernel8.img").read_bytes() == b"KERNEL-1"
    assert (a / "aurora68.cpio").read_bytes() == b"CPIO"
    assert (a / "bcm2710-rpi-3-b-plus.dtb").read_bytes() == b"DTB-3B+"
    assert (a / "READ-ME-FIRST.txt").exists() and (a / "LICENSES" / "MIT.txt").exists()
    assert (boot / "lisa-profile.dc42").read_bytes() == b"EMPTY-PROFILE"
    # Linux's own boot files are exactly as they were, and backed up
    assert (boot / "config.txt").read_bytes() == LINUX_CONFIG
    assert (boot / "cmdline.txt").read_bytes() == LINUX_CMDLINE
    assert (boot / "start4.elf").read_bytes() == b"LINUX-FIRMWARE"
    assert (a / "backup" / "config.txt").read_bytes() == LINUX_CONFIG
    assert (a / "backup" / "cmdline.txt").read_bytes() == LINUX_CMDLINE
    # nothing from the card folder's firmware side, and no kernel in the root
    assert not (boot / "get-firmware.sh").exists() and not (a / "get-firmware.sh").exists()
    assert not (boot / "kernel8.img").exists()


def test_tryboot_is_the_card_config_with_the_os_prefix_first(tmp_path):
    # Catches: a tryboot.txt that does not point the firmware at aurora68/, or
    # one that drops Aurora68's own settings.
    card, boot, env = make(tmp_path)
    run(env, "install", card)
    lines = (boot / "tryboot.txt").read_text().splitlines()
    assert lines[0].startswith("# written by aurora68-install.sh")
    assert lines[1] == "os_prefix=aurora68/"
    assert lines[2:] == CARD_FILES["config.txt"].decode().splitlines()


def test_aurora68s_cmdline_gets_the_restart_option_exactly_once(tmp_path):
    # Catches: no way back to Linux when Lisa OS turns itself off, or the word
    # added again on every re-run.
    card, boot, env = make(tmp_path)
    run(env, "install", card)
    run(env, "install", card)
    text = (boot / "aurora68" / "cmdline.txt").read_text()
    assert text.count("lisa.off=restart") == 1
    assert text.startswith("enable_cache debug mac.board=solo mac.cpu=lisa")
    assert text.count("\n") == 1  # still one line


def test_rerunning_changes_nothing(tmp_path):
    # Catches: a second run duplicating or rewriting work.
    card, boot, env = make(tmp_path)
    run(env, "install", card)
    first = snapshot(boot)
    result = run(env, "install", card)
    assert result.returncode == 0
    assert snapshot(boot) == first


def test_a_rerun_updates_the_kernel_but_keeps_edits_to_the_cmdline(tmp_path):
    # Catches: a new Aurora68 kernel not reaching the Pi, or the owner's
    # changes to Aurora68's cmdline.txt (such as lisa.speed) being overwritten.
    card, boot, env = make(tmp_path)
    run(env, "install", card)
    cmd = boot / "aurora68" / "cmdline.txt"
    cmd.write_text(cmd.read_text().replace("lisa.speed=4", "lisa.speed=8"))
    (card / "kernel8.img").write_bytes(b"KERNEL-2")
    run(env, "install", card)
    assert (boot / "aurora68" / "kernel8.img").read_bytes() == b"KERNEL-2"
    assert "lisa.speed=8" in cmd.read_text()


def test_an_existing_profile_is_not_replaced_by_the_empty_one(tmp_path):
    # Catches: wiping the owner's Lisa ProFile (their Lisa's disk).
    card, boot, env = make(tmp_path)
    (boot / "lisa-profile.dc42").write_bytes(b"THE OWNERS 40 MB PROFILE")
    run(env, "install", card)
    assert (boot / "lisa-profile.dc42").read_bytes() == b"THE OWNERS 40 MB PROFILE"


def test_a_tryboot_txt_we_did_not_write_is_left_alone(tmp_path):
    # Catches: overwriting a tryboot.txt someone else set up (an A/B boot).
    card, boot, env = make(tmp_path)
    (boot / "tryboot.txt").write_text("# my own A/B setup\nkernel=other.img\n")
    result = run(env, "install", card)
    assert result.returncode == 0
    assert (boot / "tryboot.txt").read_text() == "# my own A/B setup\nkernel=other.img\n"
    assert "leaving it alone" in result.stderr


def test_the_original_backups_are_not_overwritten_on_a_later_run(tmp_path):
    # Catches: the backup of config.txt being replaced by a later, possibly
    # damaged, copy - which is the whole point of taking it once.
    card, boot, env = make(tmp_path)
    run(env, "install", card)
    (boot / "config.txt").write_bytes(b"DAMAGED")
    run(env, "install", card)
    assert (boot / "aurora68" / "backup" / "config.txt").read_bytes() == LINUX_CONFIG


def test_a_card_folder_with_an_empty_licenses_folder_still_installs(tmp_path):
    # Catches: the unexpanded LICENSES/* being copied as a file name.
    card, boot, env = make(tmp_path)
    for f in (card / "LICENSES").iterdir():
        f.unlink()
    result = run(env, "install", card)
    assert result.returncode == 0, result.stderr


def test_a_pi_4b_is_supported_and_gets_its_own_device_tree(tmp_path):
    # Catches: the Pi 4 refused (it runs Aurora68's Lisa with the pi4 kernel), or given a Pi 3's device tree.
    card, boot, env = make(tmp_path, "Raspberry Pi 4 Model B Rev 1.1")
    assert run(env, "check", card).returncode == 0
    result = run(env, "install", card)
    assert result.returncode == 0, result.stderr
    assert (boot / "aurora68" / "bcm2711-rpi-4-b.dtb").read_bytes() == b"DTB-4B"
    assert not list((boot / "aurora68").glob("bcm2710*"))
