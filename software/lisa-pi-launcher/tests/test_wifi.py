"""wifi.py against a fake nmcli: terse parsing, scanning, status, connecting, forgetting."""

import time

import pytest

import wifi
from tests.fakes import make_fake_nmcli, read_argv_log

DEVICES = "-t -f TYPE,STATE,CONNECTION device"
LIST_NO_RESCAN = "-t -f IN-USE,SSID,SIGNAL,SECURITY device wifi list --rescan no"
LIST_RESCAN = "-t -f IN-USE,SSID,SIGNAL,SECURITY device wifi list --rescan yes"


@pytest.fixture
def fake(tmp_path, monkeypatch):
    def make(responses):
        monkeypatch.setenv("NMCLI", str(make_fake_nmcli(tmp_path, responses)))
        return tmp_path
    return make


def connect_calls(folder):
    return [call for call in read_argv_log(folder) if call[0] == "--wait"]


def test_split_terse_unescapes_colons_and_backslashes():
    assert wifi.split_terse(r"*:Cafe\: West:77:WPA2") == ["*", "Cafe: West", "77", "WPA2"]
    assert wifi.split_terse(r":back\\slash:5:") == ["", "back\\slash", "5", ""]


def test_scan_keeps_the_strongest_access_point_per_name_sorted_strongest_first(fake):
    fake({LIST_RESCAN: {"out": "*:HomeNet:55:WPA2\n:HomeNet:78:WPA2\n:Cafe:60:WPA2\n:Far:10:WPA2\n"}})
    assert [(n.ssid, n.signal) for n in wifi.scan()] == [("HomeNet", 78), ("Cafe", 60), ("Far", 10)]


def test_scan_skips_empty_names(fake):
    fake({LIST_RESCAN: {"out": "::90:WPA2\n:Real:40:WPA2\n"}})
    assert [n.ssid for n in wifi.scan()] == ["Real"]


def test_scan_security_open_wpa_and_other(fake):
    fake({LIST_RESCAN: {"out": (
        ":a:90:\n:b:89:--\n:c:88:WPA2\n:d:87:WPA1 WPA2\n:e:86:WPA3\n:f:85:WPA2 802.1X\n:g:84:WEP\n")}})
    assert {n.ssid: n.security for n in wifi.scan()} == {
        "a": "open", "b": "open", "c": "wpa-psk", "d": "wpa-psk", "e": "wpa-psk", "f": "other", "g": "other"}


def test_scan_keeps_a_non_ascii_and_a_colon_name_whole(fake):
    fake({LIST_RESCAN: {"out": ":Café ☕:60:WPA3\n:Cafe\\: West:77:WPA2\n"}})
    assert [n.ssid for n in wifi.scan()] == ["Cafe: West", "Café ☕"]


def test_a_failed_scan_says_why(fake):
    fake({LIST_RESCAN: {"rc": 1, "err": "Error: NetworkManager is not running."}})
    assert wifi.scan() == wifi.Result(False, "unavailable")


ACTIVE = "-t -f UUID,TYPE connection show --active"
NETWORK_OF = "--escape no -g 802-11-wireless.ssid connection show uuid "


def test_status_connected_names_the_network_of_the_active_wifi_profile(fake):
    fake({
        DEVICES: {"out": "ethernet:connected:Wired\nwifi:connected:preconfigured\nloopback:unmanaged:\n"},
        ACTIVE: {"out": "u-eth:802-3-ethernet\nu-wifi:802-11-wireless\n"},
        NETWORK_OF + "u-wifi": {"out": "Home Net\n"},
    })
    assert wifi.status() == wifi.Status("connected", "Home Net")


def test_status_never_takes_the_name_from_what_is_in_the_air(fake):
    # a list of networks is whatever nearby access points say; it must not be able to name "the joined one"
    folder = fake({
        DEVICES: {"out": "wifi:connected:HomeNet\n"},
        ACTIVE: {"out": "u1:802-11-wireless\n"},
        NETWORK_OF + "u1": {"out": "HomeNet\n"},
        LIST_NO_RESCAN: {"out": "*:Somebody Elses:99:WPA2\n"},
    })
    assert wifi.status().ssid == "HomeNet"
    assert not any("list" in call for call in read_argv_log(folder))


def test_status_disconnected(fake):
    fake({DEVICES: {"out": "wifi:disconnected:\n"}})
    assert wifi.status() == wifi.Status("disconnected")


def test_status_without_a_wifi_device_is_no_adapter(fake):
    fake({DEVICES: {"out": "ethernet:connected:Wired\n"}})
    assert wifi.status() == wifi.Status("no-adapter")


def test_status_with_networkmanager_down_is_unavailable(fake):
    fake({DEVICES: {"rc": 1, "err": "Error: NetworkManager is not running."}})
    assert wifi.status().state == "unavailable"


def test_status_when_nmcli_is_missing_is_unavailable(tmp_path, monkeypatch):
    monkeypatch.setenv("NMCLI", str(tmp_path / "nowhere"))
    assert wifi.status().state == "unavailable"
    assert wifi.scan() == wifi.Result(False, "unavailable")
    assert wifi.connect("x", "password1") == wifi.Result(False, "unavailable")


def test_connect_passes_name_and_password_as_single_arguments(fake):
    folder = fake({"--wait": {}})
    result = wifi.connect("-weird ssid", ' pass "q" ', timeout=30.0)
    assert result == wifi.Result(True)
    assert connect_calls(folder) == [["--wait", "30", "device", "wifi", "connect", "-weird ssid", "password", ' pass "q" ']]


def test_connect_to_an_open_network_sends_no_password(fake):
    folder = fake({"--wait": {}})
    wifi.connect("Open Cafe", None)
    assert connect_calls(folder)[0][-2:] == ["connect", "Open Cafe"]


SHOW = "-t -f UUID,TYPE,NAME connection show"
BEFORE = "uuid-old:802-11-wireless:HomeNet\nuuid-eth:802-3-ethernet:Wired connection 1\n"
AFTER = BEFORE + "uuid-new:802-11-wireless:HomeNet 1\n"


def deleted(folder):
    return [call for call in read_argv_log(folder) if call[:2] == ["connection", "delete"]]


def test_connect_wrong_password_reports_it_and_deletes_only_the_profile_it_made(fake):
    folder = fake({
        SHOW: [{"out": BEFORE}, {"out": AFTER}],
        "--wait": {"rc": 4, "err": "Error: Connection activation failed: (7) Secrets were required, but not provided."},
        "connection delete": {},
    })
    assert wifi.connect("HomeNet", "badbadbad") == wifi.Result(False, "wrong password")
    assert deleted(folder) == [["connection", "delete", "uuid", "uuid-new"]]


def test_a_failed_connect_never_deletes_a_profile_by_a_name_that_came_from_the_air(fake):
    # an access point calling itself like the wired connection must not get that connection deleted
    folder = fake({
        SHOW: [{"out": BEFORE}, {"out": BEFORE}],
        "--wait": {"rc": 10, "err": "Error: No network with SSID 'Wired connection 1' found."},
        "connection delete": {},
    })
    assert wifi.connect("Wired connection 1", "password1") == wifi.Result(False, "not found")
    assert deleted(folder) == []


def test_connect_deletes_nothing_when_the_profile_list_cannot_be_read(fake):
    folder = fake({
        SHOW: {"rc": 1, "err": "boom"},
        "--wait": {"rc": 1, "err": "Error: something else"},
        "connection delete": {},
    })
    assert wifi.connect("HomeNet", "password1") == wifi.Result(False, "refused")
    assert deleted(folder) == []


def test_connect_not_found(fake):
    fake({SHOW: {"out": BEFORE}, "--wait": {"rc": 10, "err": "Error: No network with SSID 'Nope' found."}})
    assert wifi.connect("Nope", "password1") == wifi.Result(False, "not found")


def test_connect_other_failure_is_refused(fake):
    fake({SHOW: {"out": BEFORE}, "--wait": {"rc": 1, "err": "Error: something else"}})
    assert wifi.connect("HomeNet", "password1") == wifi.Result(False, "refused")


def test_connect_times_out_and_returns_and_removes_what_it_made(fake):
    folder = fake({
        SHOW: [{"out": BEFORE}, {"out": AFTER}],
        "--wait": {"sleep": 4},
        "connection delete": {},
    })
    start = time.monotonic()
    assert wifi.connect("HomeNet", "password1", timeout=0.5) == wifi.Result(False, "timed out")
    assert time.monotonic() - start < 3
    assert deleted(folder) == [["connection", "delete", "uuid", "uuid-new"]]


SSID_OF = "--escape no -g 802-11-wireless.ssid connection show uuid "


def test_forget_deletes_every_wifi_profile_for_that_network_whatever_it_is_called(fake):
    # Raspberry Pi Imager calls its profile "preconfigured"; NetworkManager numbers a second one "HomeNet 1"
    folder = fake({
        SHOW: {"out": "u1:802-11-wireless:preconfigured\nu2:802-11-wireless:HomeNet 1\n"
                      "u3:802-11-wireless:HomeNet\nu4:802-3-ethernet:HomeNet\n"},
        SSID_OF + "u1": {"out": "HomeNet\n"},
        SSID_OF + "u2": {"out": "HomeNet\n"},
        SSID_OF + "u3": {"out": "SomethingElse\n"},
        "connection delete": {},
    })
    assert wifi.forget("HomeNet") == wifi.Result(True)
    assert sorted(deleted(folder)) == [["connection", "delete", "uuid", "u1"], ["connection", "delete", "uuid", "u2"]]


def test_forget_with_no_wifi_profile_for_that_network_is_not_found_and_deletes_nothing(fake):
    folder = fake({SHOW: {"out": "uuid-eth:802-3-ethernet:HomeNet\n"}, "connection delete": {}})
    assert wifi.forget("HomeNet") == wifi.Result(False, "not found")
    assert deleted(folder) == []


def test_forget_when_nmcli_is_missing_is_unavailable(tmp_path, monkeypatch):
    monkeypatch.setenv("NMCLI", str(tmp_path / "nowhere"))
    assert wifi.forget("HomeNet") == wifi.Result(False, "unavailable")


def test_the_password_is_not_in_the_environment_or_any_log(fake, caplog, monkeypatch):
    import logging
    import os
    fake({SHOW: {"out": BEFORE}, "--wait": {"rc": 4, "err": "Secrets were required"}, "connection delete": {}})
    caplog.set_level(logging.DEBUG)
    wifi.connect("HomeNet", "hunter2hunter2")
    assert "hunter2hunter2" not in caplog.text
    assert all("hunter2hunter2" not in value for value in os.environ.values())


def test_status_falls_back_to_the_profile_name_when_the_active_profile_cannot_be_read(fake):
    fake({DEVICES: {"out": "wifi:connected:preconfigured\n"}, ACTIVE: {"rc": 1}})
    assert wifi.status() == wifi.Status("connected", "preconfigured")


def test_status_with_the_radio_off_says_off(fake):
    fake({DEVICES: {"out": "wifi:unavailable:\n"}})
    assert wifi.status() == wifi.Status("off")


@pytest.mark.parametrize("words", [
    "Error: Failed to add/activate new connection: Not authorized to control networking.",
    "Error: Connection activation failed: Insufficient privileges.",
])
def test_a_refusal_for_lack_of_permission_is_not_allowed(fake, words):
    fake({SHOW: {"out": ""}, "--wait": {"rc": 4, "err": words}, LIST_RESCAN: {"rc": 4, "err": words}})
    assert wifi.connect("HomeNet", "password1") == wifi.Result(False, "not allowed")
    assert wifi.scan() == wifi.Result(False, "not allowed")


def test_one_network_name_that_is_not_utf8_does_not_blank_the_scan(fake):
    fake({LIST_RESCAN: {"out_hex": b":Bad\xff:50:WPA2\n:Good:60:WPA2\n".hex()}})
    assert [n.ssid for n in wifi.scan()] == ["Good", "Bad\ufffd"]


def test_nmcli_is_run_in_an_english_utf8_locale(fake):
    folder = fake({LIST_RESCAN: {"out": ""}})
    wifi.scan()
    assert (folder / "env.log").read_text().split() == ["C.UTF-8"]


def test_a_network_name_cannot_forge_more_rows(fake):
    # splitlines() would have cut these at the odd character and read the rest as a row of its own
    text = (":Good:60:WPA2\n"
            ":Ev\u2028*:Forged:99:\n"
            ":Ve\x0b*:Forged:99:\n"
            ":Cr\r*:Forged:99:\n"
            ":Nel\x85*:Forged:99:\n")
    fake({LIST_RESCAN: {"out_hex": text.encode().hex()}})
    assert [n.ssid for n in wifi.scan()] == ["Good"]


def test_rows_with_the_wrong_number_of_fields_are_ignored(fake):
    fake({LIST_RESCAN: {"out": ":Short:50\n:Long:50:WPA2:extra\n:Right:40:WPA2\n"}})
    assert [n.ssid for n in wifi.scan()] == ["Right"]


def test_a_joined_emoji_name_is_still_listed(fake):
    name = "\U0001F468\u200D\U0001F469 home"
    fake({LIST_RESCAN: {"out_hex": f":{name}:70:WPA2\n".encode().hex()}})
    assert [n.ssid for n in wifi.scan()] == [name]
