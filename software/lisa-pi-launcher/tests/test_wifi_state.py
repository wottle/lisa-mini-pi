"""wifi_state.py: the Wi-Fi screen's state, with no display."""

import pytest

from wifi import Network, Result, Status
from wifi_state import TextInput, WifiAction, WifiPhase, WifiScreen

HOME = Network("HomeNet", 80, "wpa-psk")
CAFE = Network("Open Cafe", 60, "open")
CORP = Network("Corp", 50, "other")
FAR = Network("Far", 20, "wpa-psk")


def screen(networks=(HOME, CAFE, CORP, FAR), status=None):
    s = WifiScreen()
    s.open()
    s.set_status(status or Status("disconnected"))
    s.set_networks(list(networks))
    return s


def type_into(s, text):
    for ch in text:
        s.handle_key("text", ch)


def to_password(s, index=0):
    s.selected = index
    s.handle_key("enter")
    assert s.phase == WifiPhase.PASSWORD


# --- TextInput ---------------------------------------------------------------------------------------------

def test_text_input_stops_at_63_and_ignores_non_ascii_and_control_characters():
    field = TextInput()
    field.type_text("a" * 70)
    assert len(field.text) == 63
    field.clear()
    field.type_text("café\t\n\x7f!")
    assert field.text == "caf!"


def test_text_input_is_masked_until_toggled_and_backspace_removes_one():
    field = TextInput()
    field.type_text("abc")
    assert field.shown() == "***"
    field.toggle_mask()
    assert field.shown() == "abc"
    field.backspace()
    assert field.text == "ab"


# --- opening and the list ------------------------------------------------------------------------------------

def test_open_asks_for_a_scan_and_the_status():
    s = WifiScreen()
    assert s.open() == [WifiAction("scan"), WifiAction("status")]
    assert s.phase == WifiPhase.LIST


def test_selection_follows_the_name_when_the_list_is_refreshed():
    s = screen()
    s.selected = 2  # Corp
    s.set_networks([FAR, CORP, HOME])
    assert s.networks[s.selected].ssid == "Corp"


def test_up_and_down_stay_inside_the_list():
    s = screen()
    s.handle_key("up")
    assert s.selected == 0
    for _ in range(10):
        s.handle_key("down")
    assert s.selected == 3


def test_other_letters_in_the_list_do_nothing():
    s = screen()
    for ch in "swqraW":
        assert s.handle_key("text", ch) == []
    assert s.phase == WifiPhase.LIST


# --- choosing a network ---------------------------------------------------------------------------------------

def test_open_network_connects_without_a_password():
    s = screen()
    actions = []
    s.selected = 1
    actions = s.handle_key("enter")
    assert actions == [WifiAction("connect", "Open Cafe", None)]
    assert s.phase == WifiPhase.CONNECTING


def test_a_secured_network_asks_for_its_password_with_an_empty_masked_field():
    s = screen()
    to_password(s, 0)
    assert s.password.text == "" and s.password.masked
    assert s.pending_ssid == "HomeNet"


def test_other_security_is_refused_with_a_message():
    s = screen()
    s.selected = 2
    assert s.handle_key("enter") == []
    assert s.phase == WifiPhase.LIST
    assert s.message == "NOT SUPPORTED HERE"


def test_choosing_the_connected_network_says_it_is_already_connected():
    s = screen(status=Status("connected", "HomeNet", 80))
    assert s.handle_key("enter") == []
    assert s.phase == WifiPhase.LIST
    assert s.message == "ALREADY CONNECTED"


# --- the password ---------------------------------------------------------------------------------------------

def test_typed_picker_letters_go_into_the_password():
    s = screen()
    to_password(s)
    actions = []
    for ch in "sarqwfSARQWF":
        actions += s.handle_key("text", ch)
    assert actions == []
    assert s.password.text == "sarqwfSARQWF"
    assert s.phase == WifiPhase.PASSWORD


def test_enter_needs_8_characters():
    s = screen()
    to_password(s)
    type_into(s, "short77")
    assert s.handle_key("enter") == []
    assert s.message == "8 TO 63 CHARACTERS"
    type_into(s, "7")
    assert s.handle_key("enter") == [WifiAction("connect", "HomeNet", "short777")]
    assert s.phase == WifiPhase.CONNECTING


def test_tab_and_the_show_button_toggle_the_mask():
    s = screen()
    to_password(s)
    s.handle_key("tab")
    assert not s.password.masked
    s.handle_button("show")
    assert s.password.masked


def test_backspace_edits_the_password():
    s = screen()
    to_password(s)
    type_into(s, "abc")
    s.handle_key("backspace")
    assert s.password.text == "ab"


def test_escape_steps_back_password_then_list_then_close():
    s = screen()
    to_password(s)
    type_into(s, "secret")
    assert s.handle_key("escape") == []
    assert s.phase == WifiPhase.LIST and s.password.text == ""
    assert s.handle_key("escape") == [WifiAction("close")]


def test_the_back_button_does_what_escape_does():
    s = screen()
    to_password(s)
    assert s.handle_button("back") == []
    assert s.phase == WifiPhase.LIST
    assert s.handle_button("back") == [WifiAction("close")]


def test_the_connect_button_does_what_enter_does():
    s = screen()
    to_password(s)
    type_into(s, "password1")
    assert s.handle_button("connect") == [WifiAction("connect", "HomeNet", "password1")]


# --- results -----------------------------------------------------------------------------------------------------

def test_wrong_password_returns_to_the_field_with_the_text_kept():
    s = screen()
    to_password(s)
    type_into(s, "password1")
    s.handle_key("enter")
    assert s.on_connect_result(Result(False, "wrong password")) == []
    assert s.phase == WifiPhase.PASSWORD
    assert s.password.text == "password1"
    assert s.message == "WRONG PASSWORD"


def test_success_returns_to_the_list_clears_the_password_and_asks_for_the_status():
    s = screen()
    to_password(s)
    type_into(s, "password1")
    s.handle_key("enter")
    assert s.on_connect_result(Result(True)) == [WifiAction("status")]
    assert s.phase == WifiPhase.LIST
    assert s.password.text == ""
    assert s.message == "CONNECTED TO HOMENET"


def test_other_failures_show_the_reason_on_the_list():
    s = screen()
    s.selected = 1
    s.handle_key("enter")
    s.on_connect_result(Result(False, "timed out"))
    assert s.phase == WifiPhase.LIST
    assert s.message == "TIMED OUT"


def test_a_result_that_arrives_when_nothing_is_connecting_is_ignored():
    s = screen()
    assert s.on_connect_result(Result(True)) == []
    assert s.message == ""


def test_keys_are_ignored_while_connecting():
    s = screen()
    s.selected = 1
    s.handle_key("enter")
    for key in ("up", "down", "enter", "escape", "tab", "backspace"):
        assert s.handle_key(key) == []
    assert s.handle_key("text", "f") == []
    assert s.phase == WifiPhase.CONNECTING


# --- forgetting -------------------------------------------------------------------------------------------------

def test_forget_only_when_connected_with_the_button_and_the_f_key():
    s = screen()
    assert s.handle_button("forget") == [] and s.forget_pending is None
    assert s.handle_key("text", "f") == [] and s.forget_pending is None


@pytest.mark.parametrize("ask", [("key", "f"), ("key", "F"), ("button", "forget")])
@pytest.mark.parametrize("answer", ["enter", "button"])
def test_forget_asks_first_and_acts_only_on_the_answer(ask, answer):
    s = screen(status=Status("connected", "HomeNet", 80))
    asked = s.handle_key("text", ask[1]) if ask[0] == "key" else s.handle_button(ask[1])
    assert asked == []
    assert s.forget_pending == "HomeNet"
    assert s.message == "FORGET HomeNet? PRESS ENTER"
    done = s.handle_key("enter") if answer == "enter" else s.handle_button("confirm")
    assert done == [WifiAction("forget", "HomeNet")]
    assert s.forget_pending is None


@pytest.mark.parametrize("cancel", ["escape", "back"])
def test_forget_can_be_cancelled_and_other_keys_do_nothing_meanwhile(cancel):
    s = screen(status=Status("connected", "HomeNet", 80))
    s.handle_button("forget")
    for name, char in (("text", "f"), ("down", ""), ("tab", ""), ("backspace", "")):
        assert s.handle_key(name, char) == []
    assert s.selected == 0 and s.forget_pending == "HomeNet"
    assert (s.handle_key("escape") if cancel == "escape" else s.handle_button("back")) == []
    assert s.forget_pending is None and s.message == "" and s.phase == WifiPhase.LIST


def test_a_failed_scan_is_said_and_looking_stops():
    s = WifiScreen()
    s.open()
    assert s.scanning
    s.on_scan_failed(Result(False, "not allowed"))
    assert not s.scanning and s.message == "NOT ALLOWED"
    s.open()
    s.set_networks([])
    assert not s.scanning


def test_forget_result_updates_the_message_and_asks_for_the_status():
    s = screen(status=Status("connected", "HomeNet", 80))
    assert s.on_forget_result(Result(True)) == [WifiAction("status")]
    assert s.message == "FORGOTTEN"
    assert s.on_forget_result(Result(False, "not found")) == []
    assert s.message == "NOT FOUND"


# --- the picture's key --------------------------------------------------------------------------------------------

def test_view_key_never_contains_the_password():
    s = screen()
    to_password(s)
    type_into(s, "aaaa")
    first = s.view_key()
    s.password.clear()
    type_into(s, "bbbb")
    assert s.view_key() == first
    assert "aaaa" not in repr(first) and "bbbb" not in repr(first)
    type_into(s, "b")
    assert s.view_key() != first
