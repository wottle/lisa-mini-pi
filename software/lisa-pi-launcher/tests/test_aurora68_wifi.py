"""The Wi-Fi hand-over to Aurora68: system/aurora68-wifi-sync (the root helper), aurora68-boot.sh's call to it, and
what scripts/aurora68-install.sh installs for it (the helper, its sudoers entry, the chip's firmware). All three
run for real, against a fake NetworkManager and a fake boot partition in a temporary folder."""

import hashlib
import os
import stat
import subprocess
from pathlib import Path

import pytest

LAUNCHER = Path(__file__).resolve().parent.parent
REPO = LAUNCHER.parents[1]
HELPER = LAUNCHER / "system" / "aurora68-wifi-sync"
BOOT_SCRIPT = LAUNCHER / "aurora68-boot.sh"
RESTART = LAUNCHER / "system" / "aurora68-restart"
INSTALL = REPO / "scripts" / "aurora68-install.sh"

CMDLINE = "enable_cache debug mac.board=solo mac.cpu=lisa lisa.speed=4 bt=off wifi=off lisa.ram=128\n"

# A stand-in for nmcli: the connections and fields come from the environment, in the forms the real one prints.
FAKE_NMCLI = r'''#!/bin/sh
case "$*" in
  "-t -f UUID,TYPE connection show --active") [ -n "$FAKE_ACTIVE" ] && echo "$FAKE_ACTIVE:802-11-wireless"; echo "00000000-0000-0000-0000-00000000eth0:802-3-ethernet"; exit 0 ;;
  "-t -f UUID,TYPE connection show") [ -n "$FAKE_SAVED" ] && echo "$FAKE_SAVED:802-11-wireless"; exit 0 ;;
esac
case "$*" in
  *"802-11-wireless.ssid"*) printf '%s\n' "$FAKE_SSID" ;;
  *"802-11-wireless-security.key-mgmt"*) printf '%s\n' "$FAKE_KEYMGMT" ;;
  *"802-11-wireless-security.psk"*) printf '%s\n' "$FAKE_PSK" ;;
esac
'''
FAKE_IW = '#!/bin/sh\necho "global"\necho "country ${FAKE_COUNTRY:-00}: DFS-UNSET"\n'


def make_env(tmp_path, ssid="Home Net", psk="correct horse", keymgmt="wpa-psk", country="US", active=True, cmdline=CMDLINE):
    boot = tmp_path / "boot"
    (boot / "aurora68").mkdir(parents=True)
    if cmdline is not None:
        (boot / "aurora68" / "cmdline.txt").write_text(cmdline)
    bindir = tmp_path / "bin"
    bindir.mkdir()
    for name, body in (("nmcli", FAKE_NMCLI), ("iw", FAKE_IW)):
        (bindir / name).write_text(body)
        (bindir / name).chmod(0o755)
    (bindir / "sync").write_text("#!/bin/sh\n")
    (bindir / "sync").chmod(0o755)
    env = dict(os.environ, PATH=f"{bindir}{os.pathsep}{os.environ['PATH']}", AURORA68_BOOT=str(boot),
               NMCLI=str(bindir / "nmcli"), IW=str(bindir / "iw"),
               FAKE_ACTIVE="uuid-1" if active else "", FAKE_SAVED="uuid-2",
               FAKE_SSID=ssid, FAKE_PSK=psk, FAKE_KEYMGMT=keymgmt, FAKE_COUNTRY=country)
    return boot, env


def sync(env):
    return subprocess.run([str(HELPER)], env=env, capture_output=True, text=True, timeout=20)


def cmdline_of(boot):
    return (boot / "aurora68" / "cmdline.txt").read_text()


def test_the_helper_is_executable():
    assert os.access(HELPER, os.X_OK)


def test_the_network_goes_into_cmdline_and_wifi_off_goes_out(tmp_path):
    # Catches: Aurora68 starting with the Wi-Fi chip off, or with no network.
    boot, env = make_env(tmp_path)
    result = sync(env)
    assert result.returncode == 0, result.stderr
    assert cmdline_of(boot) == ('enable_cache debug mac.board=solo mac.cpu=lisa lisa.speed=4 bt=off lisa.ram=128 '
                                'wifi.ssid="Home Net" wifi.psk="correct horse" wifi.country=US\n')


def test_it_warns_when_the_password_lands_in_a_file_every_user_can_read(tmp_path):
    # The boot partition is mounted world-readable; the log says so rather than leaving it unsaid.
    boot, env = make_env(tmp_path)
    (boot / "aurora68" / "cmdline.txt").chmod(0o644)
    result = sync(env)
    assert "WARNING" in result.stdout and "every user" in result.stdout
    assert "correct horse" not in result.stdout
    again = sync(env)                                  # unchanged: still said
    assert "unchanged" in again.stdout and "WARNING" in again.stdout


def test_it_is_quiet_when_only_the_owner_can_read_the_file(tmp_path):
    boot, env = make_env(tmp_path)
    (boot / "aurora68" / "cmdline.txt").chmod(0o600)
    assert "WARNING" not in sync(env).stdout


def test_an_open_network_has_no_password_to_warn_about(tmp_path):
    boot, env = make_env(tmp_path, keymgmt="", psk="")
    (boot / "aurora68" / "cmdline.txt").chmod(0o644)
    assert "WARNING" not in sync(env).stdout


def test_the_password_is_never_printed(tmp_path):
    # Catches: the password in the launcher's log, which is a file in the user's home.
    boot, env = make_env(tmp_path, psk="s3cret-pass-phrase")
    result = sync(env)
    assert "s3cret-pass-phrase" not in result.stdout + result.stderr
    assert "Home Net" in result.stdout


def test_an_old_network_is_replaced_and_other_words_and_spacing_are_kept(tmp_path):
    # Catches: a second wifi.ssid word, or the user's other options rewritten.
    old = 'enable_cache  wifi.ssid="Old Place" lisa.ram=128\twifi.psk=oldpass  wifi.country=GB debug\n'
    boot, env = make_env(tmp_path, cmdline=old)
    assert sync(env).returncode == 0
    new = cmdline_of(boot)
    assert new.count("wifi.ssid") == 1 and new.count("wifi.psk") == 1 and new.count("wifi.country") == 1
    assert 'wifi.ssid="Home Net"' in new and "Old Place" not in new and "oldpass" not in new
    assert new.startswith("enable_cache  lisa.ram=128\t") or new.startswith("enable_cache lisa.ram=128")
    assert "debug" in new.split() and "lisa.ram=128" in new.split()


def test_running_it_again_changes_nothing(tmp_path):
    # Catches: a write to the card on every launch.
    boot, env = make_env(tmp_path)
    sync(env)
    first = cmdline_of(boot)
    mtime = (boot / "aurora68" / "cmdline.txt").stat().st_mtime_ns
    result = sync(env)
    assert result.returncode == 0 and "unchanged" in result.stdout
    assert cmdline_of(boot) == first
    assert (boot / "aurora68" / "cmdline.txt").stat().st_mtime_ns == mtime


def test_a_changed_network_on_the_linux_side_follows(tmp_path):
    # Catches: the hand-over done once and never again.
    boot, env = make_env(tmp_path)
    sync(env)
    env["FAKE_SSID"], env["FAKE_PSK"] = "Other", "another-pass"
    sync(env)
    assert 'wifi.ssid="Other"' in cmdline_of(boot) and "Home Net" not in cmdline_of(boot)


def test_the_original_is_kept_once(tmp_path):
    boot, env = make_env(tmp_path)
    sync(env)
    env["FAKE_SSID"] = "Other"
    sync(env)
    assert (boot / "aurora68" / "backup" / "cmdline-before-wifi.txt").read_text() == CMDLINE


def test_a_64_hex_digit_key_is_handed_over_as_it_is(tmp_path):
    # Catches: refusing the form Raspberry Pi Imager saves, which Aurora68's Wi-Fi takes as the key itself.
    key = "0123456789abcdef" * 4
    boot, env = make_env(tmp_path, psk=key)
    result = sync(env)
    assert result.returncode == 0 and f'wifi.psk="{key}"' in cmdline_of(boot)
    assert key not in result.stdout


def test_a_refusal_says_the_length_but_never_the_password(tmp_path):
    boot, env = make_env(tmp_path, psk="x" * 70)
    result = sync(env)
    assert "70 characters" in result.stdout and "x" * 10 not in result.stdout


def test_an_open_network_gets_no_password_word(tmp_path):
    boot, env = make_env(tmp_path, keymgmt="", psk="")
    assert sync(env).returncode == 0
    assert 'wifi.ssid="Home Net"' in cmdline_of(boot) and "wifi.psk" not in cmdline_of(boot)


def test_the_regulatory_country_is_left_out_when_unset(tmp_path):
    boot, env = make_env(tmp_path, country="00")
    sync(env)
    assert "wifi.country" not in cmdline_of(boot)


def test_a_saved_but_not_active_network_is_used(tmp_path):
    boot, env = make_env(tmp_path, active=False)
    sync(env)
    assert 'wifi.ssid="Home Net"' in cmdline_of(boot)


@pytest.mark.parametrize("kwargs, why", [
    (dict(keymgmt="wpa-eap"), "wpa-eap"),
    (dict(psk='has"quote'), "double quote"),
    (dict(ssid='na"me'), "double quote"),
    (dict(psk="short"), "5 characters"),
    (dict(psk="a" * 65), "65 characters"),
    (dict(psk="g" * 64), "64 characters and not 64 hex"),
    (dict(ssid="x" * 33), "32 bytes"),
])
def test_what_cannot_be_one_word_is_not_handed_over_and_the_file_is_untouched(tmp_path, kwargs, why):
    # Catches: a broken cmdline.txt, which could stop Aurora68 starting.
    boot, env = make_env(tmp_path, **kwargs)
    result = sync(env)
    assert result.returncode == 0 and why in result.stdout
    assert cmdline_of(boot) == CMDLINE


def test_the_off_switch_leaves_the_users_own_words_alone(tmp_path):
    boot, env = make_env(tmp_path)
    (boot / "aurora68" / "wifi-sync.off").write_text("")
    result = sync(env)
    assert result.returncode == 0 and "off" in result.stdout
    assert cmdline_of(boot) == CMDLINE


def test_without_aurora68_or_networkmanager_it_does_nothing_and_succeeds(tmp_path):
    boot, env = make_env(tmp_path, cmdline=None)
    assert sync(env).returncode == 0
    boot2, env2 = make_env(tmp_path / "b")
    env2["NMCLI"] = "no-such-nmcli"
    assert sync(env2).returncode == 0 and cmdline_of(boot2) == CMDLINE


def test_no_wifi_connection_saved_changes_nothing(tmp_path):
    boot, env = make_env(tmp_path, active=False)
    env["FAKE_SAVED"] = ""
    result = sync(env)
    assert result.returncode == 0 and "nothing to hand over" in result.stdout
    assert cmdline_of(boot) == CMDLINE


# -- aurora68-boot.sh calls it --------------------------------------------------------

def boot_script_env(tmp_path, helper_body):
    boot = tmp_path / "boot"
    (boot / "aurora68").mkdir(parents=True)
    for name in ("kernel8.img", "cmdline.txt", "aurora68.cpio", "bcm2710-rpi-3-b.dtb"):
        (boot / "aurora68" / name).write_text("x")
    (boot / "tryboot.txt").write_text("os_prefix=aurora68/\n")
    model = tmp_path / "model"
    model.write_bytes(b"Raspberry Pi 3 Model B Plus Rev 1.3\0")
    restarts = tmp_path / "restarts"
    fake = tmp_path / "fake-reboot"
    fake.write_text(f'#!/bin/sh\necho "$@" >> "{restarts}"\n')
    fake.chmod(0o755)
    bindir = tmp_path / "bin"
    bindir.mkdir()
    (bindir / "sync").write_text("#!/bin/sh\n")
    (bindir / "sync").chmod(0o755)
    env = dict(os.environ, PATH=f"{bindir}{os.pathsep}{os.environ['PATH']}", HOME=str(tmp_path), AURORA68_BOOT=str(boot),
               AURORA68_MODEL_FILE=str(model), AURORA68_REBOOT_CMD=f"{fake} reboot", AURORA68_LOG=str(tmp_path / "log"),
               AURORA68_SUDO="")
    if helper_body is not None:
        helper = tmp_path / "helper"
        helper.write_text(helper_body)
        helper.chmod(0o755)
        env["AURORA68_WIFI_SYNC"] = str(helper)
    else:
        env["AURORA68_WIFI_SYNC"] = str(tmp_path / "not-installed")
    return env, restarts, tmp_path / "log"


def test_the_launcher_script_runs_the_helper_before_it_restarts(tmp_path):
    env, restarts, log = boot_script_env(tmp_path, f'#!/bin/sh\necho ran >> "{tmp_path}/helper.ran"\necho "handed over Home"\n')
    result = subprocess.run([str(BOOT_SCRIPT)], env=env, capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "helper.ran").read_text() == "ran\n"
    assert restarts.read_text().split() == ["reboot"]
    assert "wifi: handed over Home" in log.read_text()


def test_a_failing_helper_does_not_stop_the_restart(tmp_path):
    # Catches: the card refusing to start Aurora68 because of the Wi-Fi.
    env, restarts, log = boot_script_env(tmp_path, '#!/bin/sh\necho "could not write"\nexit 1\n')
    result = subprocess.run([str(BOOT_SCRIPT)], env=env, capture_output=True, text=True, timeout=20)
    assert result.returncode == 0 and restarts.exists()
    assert "could not write" in log.read_text()


def test_without_the_helper_installed_it_restarts_and_says_so(tmp_path):
    env, restarts, log = boot_script_env(tmp_path, None)
    result = subprocess.run([str(BOOT_SCRIPT)], env=env, capture_output=True, text=True, timeout=20)
    assert result.returncode == 0 and restarts.exists()
    assert "not installed" in log.read_text()


# -- what the installer puts in place ------------------------------------------------------

PI3_PLUS = "Raspberry Pi 3 Model B Plus Rev 1.3"
PI3_B = "Raspberry Pi 3 Model B Rev 1.2"
PI4_B = "Raspberry Pi 4 Model B Rev 1.1"


def install_env(tmp_path, model=PI3_PLUS, firmware=True):
    card = tmp_path / "card"
    (card / "LICENSES").mkdir(parents=True)
    for name, data in {"kernel8.img": "K", "cmdline.txt": "enable_cache debug\n", "config.txt": "[all]\nkernel=kernel8.img\n",
                       "aurora68.cpio": "C", "get-firmware.sh": "#!/bin/sh\necho NO\n"}.items():
        (card / name).write_text(data)
    (card / "LICENSES" / "MIT.txt").write_text("licence")
    (card / "wifi-firmware").mkdir()
    (card / "wifi-firmware" / "from-the-card.bin").write_text("never copied")
    boot = tmp_path / "boot"
    boot.mkdir()
    (boot / "config.txt").write_text("# linux\n")
    (boot / "cmdline.txt").write_text("console=tty1\n")
    (boot / "bcm2710-rpi-3-b-plus.dtb").write_text("D")
    (boot / "bcm2710-rpi-3-b.dtb").write_text("D")
    (boot / "bcm2711-rpi-4-b.dtb").write_text("D")
    fw = tmp_path / "lib-firmware"
    if firmware:
        (fw / "cypress").mkdir(parents=True)
        (fw / "brcm").mkdir()
        (fw / "cypress" / "cyfmac43455-sdio-standard.bin").write_text("FW455")
        (fw / "cypress" / "cyfmac43455-sdio.clm_blob").write_text("CLM455")
        (fw / "brcm" / "brcmfmac43455-sdio.raspberrypi,3-model-b-plus.txt").write_text("NVRAM455")
        (fw / "brcm" / "brcmfmac43455-sdio.raspberrypi,4-model-b.txt").write_text("NVRAM455-PI4")
        (fw / "cypress" / "cyfmac43430-sdio.bin").write_text("FW430")
        (fw / "cypress" / "cyfmac43430-sdio.clm_blob").write_text("CLM430")
        (fw / "brcm" / "brcmfmac43430-sdio.raspberrypi,3-model-b.txt").write_text("NVRAM430")
        # Raspberry Pi OS links the generic names to the board ones; a link must be followed, not copied
        os.symlink("brcmfmac43455-sdio.raspberrypi,3-model-b-plus.txt", fw / "brcm" / "brcmfmac43455-sdio.txt")
    model_file = tmp_path / "model"
    model_file.write_bytes(model.encode() + b"\0")
    bindir = tmp_path / "bin"
    bindir.mkdir()
    (bindir / "sync").write_text("#!/bin/sh\n")
    (bindir / "sync").chmod(0o755)
    # the checksums that stand for Aurora68's pinned ones: the right content of each fake file
    nvram455 = "NVRAM455-PI4" if model == PI4_B else "NVRAM455"
    good = {"cyfmac43455-sdio-standard.bin": "FW455", "cyfmac43455-sdio.clm_blob": "CLM455", "brcmfmac43455-sdio.txt": nvram455,
            "cyfmac43430-sdio.bin": "FW430", "cyfmac43430-sdio.clm_blob": "CLM430", "brcmfmac43430-sdio.txt": "NVRAM430"}
    sums = tmp_path / "sums"
    sums.write_text("".join(f"{hashlib.sha256(v.encode()).hexdigest()} {k}\n" for k, v in good.items()))
    env = dict(os.environ, PATH=f"{bindir}{os.pathsep}{os.environ['PATH']}", AURORA68_BOOT=str(boot),
               AURORA68_MODEL_FILE=str(model_file), SUDO="", AURORA68_SBIN=str(tmp_path / "sbin"),
               AURORA68_SUDOERS_DIR=str(tmp_path / "sudoers.d"), AURORA68_USER="kiosk",
               AURORA68_FIRMWARE_DIR=str(fw), AURORA68_SKIP_VISUDO="1", AURORA68_FW_SUMS=str(sums))
    return card, boot, env


def install(env, card):
    return subprocess.run([str(INSTALL), "install", str(card)], env=env, capture_output=True, text=True, timeout=30)


def test_the_chips_firmware_is_copied_from_linux_under_the_names_the_kernel_reads(tmp_path):
    card, boot, env = install_env(tmp_path)
    result = install(env, card)
    assert result.returncode == 0, result.stderr
    wf = boot / "wifi-firmware"
    assert (wf / "cyfmac43455-sdio-standard.bin").read_text() == "FW455"
    assert (wf / "cyfmac43455-sdio.clm_blob").read_text() == "CLM455"
    assert (wf / "brcmfmac43455-sdio.txt").read_text() == "NVRAM455"
    assert not (wf / "brcmfmac43455-sdio.txt").is_symlink()
    assert not (wf / "from-the-card.bin").exists(), "the card folder's own firmware must never be copied"
    assert not (boot / "get-firmware.sh").exists() and not (boot / "aurora68" / "get-firmware.sh").exists()


def test_a_pi_4b_gets_the_43455_set_with_its_own_nvram_file(tmp_path):
    card, boot, env = install_env(tmp_path, model=PI4_B)
    assert install(env, card).returncode == 0
    wf = boot / "wifi-firmware"
    assert (wf / "cyfmac43455-sdio-standard.bin").read_text() == "FW455"
    assert (wf / "brcmfmac43455-sdio.txt").read_text() == "NVRAM455-PI4"


def test_a_pi_3b_gets_the_43430_set(tmp_path):
    card, boot, env = install_env(tmp_path, model=PI3_B)
    assert install(env, card).returncode == 0
    wf = boot / "wifi-firmware"
    assert (wf / "cyfmac43430-sdio.bin").read_text() == "FW430"
    assert (wf / "brcmfmac43430-sdio.txt").read_text() == "NVRAM430"
    assert not (wf / "cyfmac43455-sdio-standard.bin").exists()


def test_missing_firmware_is_said_and_the_rest_installs(tmp_path):
    # Catches: the whole install failing on a Pi OS without the firmware package.
    card, boot, env = install_env(tmp_path, firmware=False)
    result = install(env, card)
    assert result.returncode == 0
    assert "not found" in result.stderr and "get-firmware.sh" in result.stderr
    assert (boot / "aurora68" / "kernel8.img").exists()


def test_firmware_that_is_not_the_pinned_version_is_not_copied(tmp_path):
    # Catches: the newer Raspberry Pi OS firmware (7.45.265), which has no WPA handler: the chip scans and never joins.
    card, boot, env = install_env(tmp_path)
    (tmp_path / "lib-firmware" / "cypress" / "cyfmac43455-sdio-standard.bin").write_text("NEWER-7.45.265")
    result = install(env, card)
    assert result.returncode == 0
    wf = boot / "wifi-firmware"
    assert not (wf / "cyfmac43455-sdio-standard.bin").exists()
    assert "checksum differs" in result.stderr and "get-firmware.sh" in result.stderr
    assert (wf / "cyfmac43455-sdio.clm_blob").read_text() == "CLM455"           # the files that do match still go
    assert (boot / "aurora68" / "kernel8.img").exists()                         # and so does everything else


def test_the_card_folders_verified_firmware_is_preferred_over_linuxs(tmp_path):
    card, boot, env = install_env(tmp_path)
    (card / "wifi-firmware" / "cyfmac43455-sdio-standard.bin").write_text("FW455")      # the pinned content
    (tmp_path / "lib-firmware" / "cypress" / "cyfmac43455-sdio-standard.bin").write_text("NEWER-7.45.265")
    assert install(env, card).returncode == 0
    assert (boot / "wifi-firmware" / "cyfmac43455-sdio-standard.bin").read_text() == "FW455"


def test_a_wrong_firmware_already_on_the_partition_is_replaced_by_a_verified_one(tmp_path):
    # Catches: leaving the Linux copy an earlier install made, which is exactly the failure that was seen.
    card, boot, env = install_env(tmp_path)
    (boot / "wifi-firmware").mkdir()
    (boot / "wifi-firmware" / "cyfmac43455-sdio-standard.bin").write_text("NEWER-7.45.265")
    (card / "wifi-firmware" / "cyfmac43455-sdio-standard.bin").write_text("FW455")
    assert install(env, card).returncode == 0
    assert (boot / "wifi-firmware" / "cyfmac43455-sdio-standard.bin").read_text() == "FW455"


def test_a_wrong_card_folder_file_is_not_trusted_either(tmp_path):
    card, boot, env = install_env(tmp_path)
    (card / "wifi-firmware" / "cyfmac43455-sdio-standard.bin").write_text("CORRUPT")
    assert install(env, card).returncode == 0
    assert (boot / "wifi-firmware" / "cyfmac43455-sdio-standard.bin").read_text() == "FW455"   # Linux's matching one is used


def test_the_built_in_checksums_cover_both_chips_and_look_like_sha256():
    text = INSTALL.read_text()
    block = text[text.index("FW_SUMS_DEFAULT='") : text.index("if [ -n \"${AURORA68_FW_SUMS")]
    lines = [ln.strip("FW_SUMS_DEFAULT='").strip("'") for ln in block.splitlines() if ln.strip()]
    pairs = [ln.split() for ln in lines]
    names = sorted(n for _, n in pairs)
    assert names == sorted(["cyfmac43430-sdio.bin", "cyfmac43430-sdio.clm_blob", "brcmfmac43430-sdio.txt",
                            "cyfmac43455-sdio-standard.bin", "cyfmac43455-sdio.clm_blob", "brcmfmac43455-sdio.txt"])
    assert all(len(h) == 64 and all(c in "0123456789abcdef" for c in h) for h, _ in pairs)


def test_the_helper_and_its_one_command_sudoers_entry_are_installed(tmp_path):
    card, boot, env = install_env(tmp_path)
    assert install(env, card).returncode == 0
    helper = tmp_path / "sbin" / "aurora68-wifi-sync"
    assert helper.read_bytes() == HELPER.read_bytes()
    assert helper.stat().st_mode & 0o111
    entry = (tmp_path / "sudoers.d" / "lisa-aurora68-wifi").read_text()
    assert f"kiosk ALL=(root) NOPASSWD: {tmp_path / 'sbin'}/aurora68-wifi-sync" in entry
    assert stat.S_IMODE((tmp_path / "sudoers.d" / "lisa-aurora68-wifi").stat().st_mode) == 0o440
    assert f"kiosk ALL=(root) NOPASSWD: {tmp_path / 'sbin'}/aurora68-restart" in entry
    restart = tmp_path / "sbin" / "aurora68-restart"
    assert restart.read_bytes() == RESTART.read_bytes() and restart.stat().st_mode & 0o111
    # two named commands and nothing else: no wildcard, no ALL commands, no arguments
    assert entry.count("NOPASSWD") == 2 and "NOPASSWD: ALL" not in entry and "*" not in entry


def test_installing_again_changes_nothing(tmp_path):
    card, boot, env = install_env(tmp_path)
    install(env, card)
    stamp = {p: p.stat().st_mtime_ns for p in list(boot.rglob("*")) + list((tmp_path / "sbin").rglob("*")) + list((tmp_path / "sudoers.d").rglob("*")) if p.is_file()}
    result = install(env, card)
    assert result.returncode == 0
    after = {p: p.stat().st_mtime_ns for p in stamp}
    changed = [str(p.name) for p in stamp if stamp[p] != after[p]]
    assert changed == [], changed


# -- the root restart helper ---------------------------------------------------------------------

def restart_env(tmp_path, files=True):
    boot = tmp_path / "boot"
    (boot / "aurora68").mkdir(parents=True)
    if files:
        (boot / "tryboot.txt").write_text("os_prefix=aurora68/\n")
        (boot / "aurora68" / "kernel8.img").write_text("K")
    ran = tmp_path / "ran"
    fake = tmp_path / "fake-reboot"
    fake.write_text(f'#!/bin/sh\necho "$@" >> "{ran}"\n')
    fake.chmod(0o755)
    bindir = tmp_path / "bin"
    bindir.mkdir()
    (bindir / "sync").write_text("#!/bin/sh\n")
    (bindir / "sync").chmod(0o755)
    env = dict(os.environ, PATH=f"{bindir}{os.pathsep}{os.environ['PATH']}", AURORA68_BOOT=str(boot),
               AURORA68_REBOOT_CMD=f"{fake} reboot-now")
    return env, ran


def test_the_restart_helper_is_executable():
    assert os.access(RESTART, os.X_OK)


def test_the_restart_helper_restarts_when_aurora68_is_in_place(tmp_path):
    env, ran = restart_env(tmp_path)
    result = subprocess.run([str(RESTART)], env=env, capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr
    assert ran.read_text().split() == ["reboot-now"]


def test_the_restart_helper_ignores_what_it_is_called_with(tmp_path):
    # Catches: a way to run something else as root through the sudoers entry.
    env, ran = restart_env(tmp_path)
    subprocess.run([str(RESTART), "poweroff", "--force"], env=env, capture_output=True, text=True, timeout=20)
    assert ran.read_text().split() == ["reboot-now"]


@pytest.mark.parametrize("missing", ["tryboot.txt", "aurora68/kernel8.img"])
def test_the_restart_helper_refuses_without_aurora68_and_restarts_nothing(tmp_path, missing):
    # Catches: restarting into a boot that will not find its files.
    env, ran = restart_env(tmp_path)
    (Path(env["AURORA68_BOOT"]) / missing).unlink()
    result = subprocess.run([str(RESTART)], env=env, capture_output=True, text=True, timeout=20)
    assert result.returncode == 1 and missing in result.stderr
    assert not ran.exists()


def test_the_default_restart_is_the_one_shot_tryboot_with_a_fixed_argument():
    text = RESTART.read_text()
    assert 'systemctl reboot --reboot-argument="0 tryboot"' in text


def test_the_launcher_script_restarts_through_the_helper_when_it_is_installed(tmp_path):
    env, restarts, log = boot_script_env(tmp_path, None)
    env.pop("AURORA68_REBOOT_CMD")
    helper = tmp_path / "restart-helper"
    helper.write_text(f'#!/bin/sh\necho "helper ran" >> "{tmp_path}/helper.ran"\n')
    helper.chmod(0o755)
    env["AURORA68_RESTART_HELPER"] = str(helper)
    result = subprocess.run([str(BOOT_SCRIPT)], env=env, capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "helper.ran").read_text() == "helper ran\n"


def test_a_failed_restart_logs_the_reason_it_gave(tmp_path):
    # Catches: "the restart command failed" with nothing else, which hid a permission error on a Pi 4.
    env, restarts, log = boot_script_env(tmp_path, None)
    env.pop("AURORA68_REBOOT_CMD")
    helper = tmp_path / "restart-helper"
    helper.write_text('#!/bin/sh\necho "Failed to write reboot parameter file: Permission denied" >&2\nexit 1\n')
    helper.chmod(0o755)
    env["AURORA68_RESTART_HELPER"] = str(helper)
    result = subprocess.run([str(BOOT_SCRIPT)], env=env, capture_output=True, text=True, timeout=20)
    assert result.returncode == 1
    assert "Permission denied" in result.stderr and "Permission denied" in log.read_text()


def test_a_saved_network_without_a_password_says_why(tmp_path):
    # nmcli gives no password for a connection kept only for the user who set it up (psk-flags 1)
    boot, env = make_env(tmp_path, psk="")
    result = sync(env)
    assert result.returncode == 0 and "gave no password" in result.stdout and "psk-flags" in result.stdout
    assert cmdline_of(boot) == CMDLINE
