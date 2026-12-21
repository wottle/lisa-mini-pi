"""wifi_view.py: the corner icon, the Wi-Fi screen, and what a click on them means."""

import contextlib
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame
import pytest

import theme
from wifi import Network, Status
from wifi_state import WifiPhase, WifiScreen
from wifi_view import (
    draw_wifi_icon,
    current_line,
    draw_wifi_screen,
    empty_list_text,
    icon_hit_test,
    icon_label,
    visible_rows,
    wifi_icon_rect,
    wifi_layout,
    wifi_hit_test,
)

BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
CONNECTED = Status("connected", "HomeNet", 70)
DOWN = Status("disconnected")


@contextlib.contextmanager
def scaled(width, height):
    try:
        yield theme.apply_scale(width, height)
    finally:
        theme.apply_scale(1024, 768)


def blank():
    surface = pygame.Surface((theme.SCREEN_WIDTH, theme.SCREEN_HEIGHT))
    surface.fill(WHITE)
    return surface


def pixels(surface, rect):
    return [[surface.get_at((x, y))[:3] for x in range(rect.left, rect.right)] for y in range(rect.top, rect.bottom)]


def screen_with(count=3, phase=None):
    s = WifiScreen()
    s.set_networks([Network(f"Net{i}", 90 - i, "wpa-psk") for i in range(count)])
    s.set_status(DOWN)
    if phase is not None:
        s.phase = phase
    return s


# --- the corner icon ----------------------------------------------------------------------------------------------

def test_connected_icon_differs_from_struck_icon():
    connected, struck = blank(), blank()
    draw_wifi_icon(connected, CONNECTED)
    draw_wifi_icon(struck, DOWN)
    icon_only = pygame.Rect(wifi_icon_rect(DOWN).left, wifi_icon_rect(DOWN).top, theme.WIFI_ICON_WIDTH, theme.WIFI_ICON_HEIGHT)
    right = pygame.Rect(wifi_icon_rect(CONNECTED).right - theme.WIFI_ICON_WIDTH, wifi_icon_rect(CONNECTED).top,
                        theme.WIFI_ICON_WIDTH, theme.WIFI_ICON_HEIGHT)
    assert pixels(connected, right) != pixels(struck, icon_only)


def test_the_icon_label_is_the_name_cut_with_dots_after_the_limit():
    assert icon_label(DOWN) == ""
    assert icon_label(CONNECTED) == "HomeNet"
    long_name = Status("connected", "A" * 30, 50)
    assert len(icon_label(long_name)) == theme.WIFI_NAME_MAX_CHARS
    assert icon_label(long_name).endswith("...")
    assert wifi_icon_rect(long_name).width == wifi_icon_rect(Status("connected", "B" * 16, 50)).width


def test_the_icon_name_keeps_its_case():
    mixed, upper = blank(), blank()
    draw_wifi_icon(mixed, Status("connected", "Home", 70))
    draw_wifi_icon(upper, Status("connected", "HOME", 70))
    assert pixels(mixed, wifi_icon_rect(CONNECTED)) != pixels(upper, wifi_icon_rect(CONNECTED))


def test_drawing_the_icon_touches_nothing_outside_its_rect():
    surface = blank()
    surface.fill((200, 100, 50))
    draw_wifi_icon(surface, CONNECTED, hovered=True)
    rect = wifi_icon_rect(CONNECTED)
    for y in range(0, theme.SCREEN_HEIGHT, 7):
        for x in range(0, theme.SCREEN_WIDTH, 7):
            if not rect.collidepoint(x, y):
                assert surface.get_at((x, y))[:3] == (200, 100, 50)


def test_the_icon_sits_in_the_panels_top_right_corner():
    from rendering import panel_interior_rect
    interior = panel_interior_rect(1)
    rect = wifi_icon_rect(DOWN)
    assert rect.right <= interior.right and rect.right > interior.right - theme.WIFI_ICON_WIDTH - 4
    assert interior.top - theme.WIFI_ICON_HEIGHT <= rect.top <= interior.top + 4


def test_the_icon_hit_test_matches_its_rect():
    rect = wifi_icon_rect(CONNECTED)
    assert icon_hit_test(CONNECTED, rect.center)
    assert not icon_hit_test(CONNECTED, (rect.left - 40, rect.centery))
    assert not icon_hit_test(CONNECTED, (0, 0))


# --- the screen ----------------------------------------------------------------------------------------------------

def test_hit_tests_agree_with_the_layout():
    s = screen_with(3)
    layout = wifi_layout(s)
    row = layout["rows"][1]
    assert wifi_hit_test(s, row[1].center) == ("row", row[0])
    for name, rect in layout["buttons"].items():
        assert wifi_hit_test(s, rect.center) == ("button", name)
    assert wifi_hit_test(s, (0, 0)) is None


def test_the_list_scrolls_so_the_selected_row_is_visible():
    s = screen_with(20)
    s.selected = 15
    assert 15 in visible_rows(s)
    assert len(visible_rows(s)) == theme.WIFI_VISIBLE_ROWS
    s.selected = 0
    assert visible_rows(s) == range(0, theme.WIFI_VISIBLE_ROWS)
    assert all(index in visible_rows(s) for index, _ in wifi_layout(s)["rows"])


def test_buttons_follow_the_phase():
    s = screen_with(3)
    assert set(wifi_layout(s)["buttons"]) == {"back", "connect"}
    s.set_status(CONNECTED)
    assert set(wifi_layout(s)["buttons"]) == {"back", "connect", "forget"}
    s.phase = WifiPhase.PASSWORD
    assert set(wifi_layout(s)["buttons"]) == {"back", "connect", "show", "keyboard"}
    s.phase = WifiPhase.CONNECTING
    assert wifi_layout(s)["buttons"] == {}


def test_the_password_is_drawn_masked_and_shown_on_demand():
    s = screen_with(3, WifiPhase.PASSWORD)
    s.pending_ssid = "Net0"
    s.password.type_text("abcdefgh")
    masked, shown = blank(), blank()
    draw_wifi_screen(masked, s, None)
    s.password.toggle_mask()
    draw_wifi_screen(shown, s, None)
    field = wifi_layout(s)["field"]
    assert pixels(masked, field) != pixels(shown, field)


@pytest.mark.parametrize("size", [(1024, 768), (2048, 1536)])
def test_every_screen_draws_inside_the_display_at_1x_and_2x(size):
    with scaled(*size):
        for phase in (WifiPhase.LIST, WifiPhase.PASSWORD, WifiPhase.CONNECTING):
            s = screen_with(12, phase)
            s.set_status(CONNECTED)
            s.pending_ssid = "Net0"
            s.message = "WRONG PASSWORD"
            surface = pygame.Surface((theme.SCREEN_WIDTH, theme.SCREEN_HEIGHT))
            surface.fill(WHITE)
            draw_wifi_screen(surface, s, ("button", "back"))
            assert any(surface.get_at((x, y))[:3] == BLACK for x in range(0, theme.SCREEN_WIDTH, 5)
                       for y in range(0, theme.SCREEN_HEIGHT, 5))
            bounds = surface.get_rect()
            for rect in wifi_layout(s)["buttons"].values():
                assert bounds.contains(rect)
            for _, rect in wifi_layout(s)["rows"]:
                assert bounds.contains(rect)


def test_the_selected_row_is_in_reverse_video():
    s = screen_with(3)
    s.selected = 1
    surface = blank()
    draw_wifi_screen(surface, s, None)
    rows = dict(wifi_layout(s)["rows"])
    selected, other = rows[1], rows[2]
    assert surface.get_at((selected.left + 2, selected.top + 2))[:3] == BLACK
    assert surface.get_at((other.left + 2, other.top + 2))[:3] == WHITE


def test_while_forgetting_is_asked_only_cancel_and_confirm_can_be_clicked():
    s = screen_with(3)
    s.set_status(Status("connected", "Net0", 90))
    s.handle_button("forget")
    layout = wifi_layout(s)
    assert set(layout["buttons"]) == {"back", "confirm"}
    assert layout["rows"] == []
    before = screen_with(3)
    before.set_status(Status("connected", "Net0", 90))
    forget_button = wifi_layout(before)["buttons"]["forget"]
    assert wifi_hit_test(s, forget_button.center) is None  # a double click on FORGET must not confirm it


def test_the_list_says_looking_off_or_nothing_found():
    s = WifiScreen()
    s.open()
    assert empty_list_text(s) == "LOOKING FOR NETWORKS..."
    s.set_networks([])
    assert empty_list_text(s) == "NO NETWORKS FOUND"
    s.set_status(Status("off"))
    assert current_line(s) == "WI-FI IS OFF (IS THE WI-FI COUNTRY SET?)"
