"""Stage 2: the on-screen keyboard on the Wi-Fi password step. It types into the same TextInput the keyboard does."""

import contextlib
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame
import pytest

import theme
from wifi import Network, Status
from wifi_state import WifiAction, WifiPhase, WifiScreen
from wifi_view import draw_wifi_screen, keyboard_layout, wifi_hit_test, wifi_layout

HOME = Network("HomeNet", 80, "wpa-psk")


@contextlib.contextmanager
def scaled(width, height):
    try:
        yield theme.apply_scale(width, height)
    finally:
        theme.apply_scale(1024, 768)


def password_screen(keyboard=True):
    s = WifiScreen()
    s.set_networks([HOME])
    s.set_status(Status("disconnected"))
    s.handle_key("enter")
    assert s.phase == WifiPhase.PASSWORD
    if keyboard:
        s.handle_button("keyboard")
    return s


def press(s, *labels):
    for label in labels:
        s.handle_key_press(label)


def test_keyboard_only_shows_on_the_password_step_and_on_demand():
    s = WifiScreen()
    s.set_networks([HOME])
    assert s.handle_button("keyboard") == [] and not s.keyboard_shown  # not on the list
    s.handle_key("enter")
    assert not s.keyboard_shown and keyboard_layout(s) == {}  # asked for, not shown by itself
    s.handle_button("keyboard")
    assert s.keyboard_shown and keyboard_layout(s)
    s.handle_button("keyboard")
    assert not s.keyboard_shown
    s.handle_button("keyboard")
    s.handle_key("escape")  # back to the list
    assert not s.keyboard_shown and not s.shift and not s.symbols


def test_clicking_keys_types_into_the_same_password_field():
    s = password_screen()
    press(s, "SHIFT", "a", "b", "1", "123", "!")
    assert s.password.text == "Ab1!"
    s.handle_key("text", "x")  # a physical key still works, into the same text
    assert s.password.text == "Ab1!x"
    press(s, "DEL")
    assert s.password.text == "Ab1!"


def test_shift_applies_to_one_key_only():
    s = password_screen()
    press(s, "SHIFT", "a", "b")
    assert s.password.text == "Ab"
    assert not s.shift


def test_space_enter_and_the_mode_toggles():
    s = password_screen()
    press(s, "p", "a", "s", "s", "SPACE", "w", "o", "r", "d")
    assert s.password.text == "pass word"
    assert s.symbols is False
    press(s, "123")
    assert s.symbols is True
    press(s, "ABC")
    assert s.symbols is False
    assert s.handle_key_press("ENTER") == [WifiAction("connect", "HomeNet", "pass word")]  # nine characters: enough
    assert s.phase == WifiPhase.CONNECTING


def test_enter_on_the_keyboard_follows_the_8_character_rule():
    s = password_screen()
    press(s, "a", "b")
    assert s.handle_key_press("ENTER") == []
    assert s.message == "8 TO 63 CHARACTERS"
    assert s.phase == WifiPhase.PASSWORD


def labels(s):
    return {label for label in keyboard_layout(s)}


def reachable_characters():
    """Every character some sequence of key labels can type, built from the layout of each mode."""
    s = password_screen()
    typed = {}
    for symbols in (False, True):
        for shift in (False, True):
            s.symbols, s.shift = symbols, shift
            for label in labels(s):
                if len(label) == 1:
                    typed[label.upper() if shift and label.isalpha() else label] = (symbols, shift, label)
    if "SPACE" in labels(s):
        typed[" "] = (False, False, "SPACE")
    return typed


def test_every_printable_ascii_character_is_reachable_by_clicks():
    typed = reachable_characters()
    missing = [chr(c) for c in range(32, 127) if chr(c) not in typed]
    assert missing == []
    # and pressing the labels really types them
    for ch, (symbols, shift, label) in typed.items():
        s = password_screen()
        s.symbols, s.shift = symbols, shift
        s.handle_key_press(label)
        assert s.password.text == ch, (ch, label)


def test_hit_test_returns_the_key_under_the_pointer():
    s = password_screen()
    for label, rect in keyboard_layout(s).items():
        assert wifi_hit_test(s, rect.center) == ("key", label)


@pytest.mark.parametrize("size", [(1024, 768), (2048, 1536)])
def test_the_keyboard_fits_between_the_message_and_the_footer_at_1x_and_2x(size):
    with scaled(*size):
        for symbols in (False, True):
            s = password_screen()
            s.symbols = symbols
            layout = wifi_layout(s)
            keys = keyboard_layout(s)
            bounds = pygame.Rect(0, 0, theme.SCREEN_WIDTH, theme.SCREEN_HEIGHT)
            rects = list(keys.values())
            for rect in rects:
                assert bounds.contains(rect)
                assert rect.top >= layout["message"].bottom
                assert rect.bottom <= layout["rule2"].top
            for i, a in enumerate(rects):
                for b in rects[i + 1:]:
                    assert not a.colliderect(b)
            surface = pygame.Surface((theme.SCREEN_WIDTH, theme.SCREEN_HEIGHT))
            surface.fill((255, 255, 255))
            draw_wifi_screen(surface, s, ("key", "a"))


def test_view_key_changes_when_the_keyboard_is_shown_or_shift_or_symbols_change():
    s = password_screen(keyboard=False)
    base = s.view_key()
    s.handle_button("keyboard")
    shown = s.view_key()
    assert shown != base
    s.handle_key_press("SHIFT")
    assert s.view_key() != shown
    shifted = s.view_key()
    s.handle_key_press("123")
    assert s.view_key() != shifted


def test_the_keyboard_button_is_listed_on_the_password_step_only():
    s = password_screen(keyboard=False)
    assert "keyboard" in wifi_layout(s)["buttons"]
    s.phase = WifiPhase.LIST
    assert "keyboard" not in wifi_layout(s)["buttons"]


def test_the_delete_key_is_called_del_so_it_is_not_taken_for_the_footers_back():
    s = password_screen()
    for symbols in (False, True):
        s.symbols = symbols
        assert "DEL" in keyboard_layout(s) and "BACK" not in keyboard_layout(s)
