"""The polkit rule that lets the kiosk's user use NetworkManager, and its install step."""

import re
from pathlib import Path

LAUNCHER = Path(__file__).resolve().parent.parent
REPO = LAUNCHER.parents[1]
RULE = LAUNCHER / "system" / "11-lisa-launcher-wifi.rules"
PROVISION = REPO / "scripts" / "provision.sh"


def rule_text():
    return RULE.read_text()


def test_the_rules_file_names_each_networkmanager_action_once():
    text = rule_text()
    ids = re.findall(r'"(org\.freedesktop\.NetworkManager\.[a-z.\-]+)"', text)
    assert ids, "no actions listed"
    assert len(ids) == len(set(ids))
    for needed in ("network-control", "wifi.scan", "settings.modify.system", "settings.modify.own"):
        assert f"org.freedesktop.NetworkManager.{needed}" in ids


def test_every_rule_returns_yes_for_the_kiosk_user_only():
    text = rule_text()
    # exactly the form provision.sh's install_for_me rewrites for another account name
    assert text.count('subject.user === "wottle"') >= 1
    assert text.count("polkit.Result.YES") == text.count('subject.user === "wottle"')
    assert "polkit.Result.AUTH" not in text
    assert 'subject.user ==' not in text.replace('subject.user === "wottle"', "")
    # nothing outside NetworkManager is granted
    for action_id in re.findall(r'"(org\.freedesktop\.[A-Za-z0-9.\-]+)"', text):
        assert action_id.startswith("org.freedesktop.NetworkManager."), action_id


def test_provision_installs_the_wifi_rule_beside_the_power_rule():
    lines = PROVISION.read_text().splitlines()
    power = next(i for i, l in enumerate(lines) if "10-lisa-launcher-power.rules" in l and "install_for_me" in l)
    wifi = next(i for i, l in enumerate(lines) if "11-lisa-launcher-wifi.rules" in l and "install_for_me" in l)
    assert wifi == power + 1
    assert lines[wifi].endswith("/etc/polkit-1/rules.d")


def test_the_launcher_docs_mention_the_wifi_key():
    for name in ("README.md", "CLAUDE.md"):
        text = (LAUNCHER / name).read_text()
        assert "Wi-Fi" in text and "`W`" in text, name
