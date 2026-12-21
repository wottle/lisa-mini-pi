"""Draws and hit-tests the Wi-Fi corner icon and the Wi-Fi screen, in the launcher's own style.

Layout math lives in functions shared by drawing and hit-testing (wifi_icon_rect, wifi_layout), as rendering.py does
for the picker, so what is drawn and what is clickable cannot drift apart. Text is drawn with the bitmap font in
exact case (network names and passwords are case-sensitive), leaving theme.TEXT_DESCENT below each line for tails.
The caller draws the checkerboard first and flips the display after.
"""

import math

import pygame

import theme
from bitmap_font import render_text, text_size
from rendering import draw_panel, panel_interior_rect
from wifi import Status
from wifi_state import WifiPhase, WifiScreen

_BLACK = (0, 0, 0)
_WHITE = (255, 255, 255)
_TEXT_HEIGHT_ROWS = 7


def _text_h() -> int:
    return _TEXT_HEIGHT_ROWS * theme.FONT_SCALE


def _text(surface, text, x, y, color=_BLACK):
    render_text(surface, text, x, y, scale=theme.FONT_SCALE, color=color, exact=True)


def _width(text: str) -> int:
    return text_size(text, scale=theme.FONT_SCALE)[0]


# --- the corner icon ----------------------------------------------------------------------------------------------

def icon_label(status: Status) -> str:
    """The name shown beside the icon: the connected network's, cut with dots after WIFI_NAME_MAX_CHARS; nothing
    when not connected."""
    if status.state != "connected":
        return ""
    limit = theme.WIFI_NAME_MAX_CHARS
    return status.ssid if len(status.ssid) <= limit else status.ssid[:limit - 3] + "..."


def wifi_icon_rect(status: Status, row_count: int = 1) -> pygame.Rect:
    """The icon (and the name beside it), right-aligned at the picker panel's top-right, on the title's line."""
    interior = panel_interior_rect(row_count)
    label = icon_label(status)
    width = theme.WIFI_ICON_WIDTH + ((theme.WIFI_NAME_GAP + _width(label)) if label else 0)
    top = interior.top + _text_h() // 2 - theme.WIFI_ICON_HEIGHT // 2
    return pygame.Rect(interior.right - width, top, width, theme.WIFI_ICON_HEIGHT)


def icon_hit_test(status: Status, point: tuple[int, int], row_count: int = 1) -> bool:
    pad = theme.FOOTER_BUTTON_PADDING
    return wifi_icon_rect(status, row_count).inflate(2 * pad, 2 * pad).collidepoint(point)


def _draw_signal_symbol(surface, left: int, top: int, color) -> None:
    """Three arcs and a dot, in a WIFI_ICON_WIDTH x WIFI_ICON_HEIGHT box."""
    unit = theme.WIFI_ICON_WIDTH / 36
    cx = left + theme.WIFI_ICON_WIDTH / 2
    base = top + theme.WIFI_ICON_HEIGHT - 3 * unit
    pygame.draw.circle(surface, color, (round(cx), round(base)), max(1, round(3 * unit)))
    for radius in (9, 16, 23):
        r = round(radius * unit)
        pygame.draw.arc(surface, color, pygame.Rect(round(cx) - r, round(base) - r, 2 * r, 2 * r),
                        math.radians(45), math.radians(135), max(2, round(2.5 * unit)))


def draw_wifi_icon(surface: pygame.Surface, status: Status, hovered: bool = False, row_count: int = 1) -> None:
    rect = wifi_icon_rect(status, row_count)
    fg, bg = (_WHITE, _BLACK) if hovered else (_BLACK, _WHITE)
    surface.fill(bg, rect)
    label = icon_label(status)
    if label:
        _text(surface, label, rect.left, rect.top + (rect.height - _text_h()) // 2, fg)
    left = rect.right - theme.WIFI_ICON_WIDTH
    _draw_signal_symbol(surface, left, rect.top, fg)
    if status.state != "connected":
        unit = theme.WIFI_ICON_WIDTH / 36
        start = (left + round(3 * unit), rect.bottom - round(3 * unit))
        end = (rect.right - round(3 * unit), rect.top + round(3 * unit))
        pygame.draw.line(surface, bg, start, end, max(3, round(6 * unit)))
        pygame.draw.line(surface, fg, start, end, max(2, round(2.5 * unit)))


# --- the screen ----------------------------------------------------------------------------------------------------

def visible_rows(screen: WifiScreen) -> range:
    """The indexes of the networks shown: WIFI_VISIBLE_ROWS of them, scrolled so the selected one is among them."""
    count, window = len(screen.networks), theme.WIFI_VISIBLE_ROWS
    if count <= window:
        return range(count)
    first = 0 if screen.selected < window else min(screen.selected - window + 1, count - window)
    return range(first, first + window)


def _button_labels(screen: WifiScreen) -> list[tuple[str, str]]:
    if screen.phase == WifiPhase.CONNECTING:
        return []
    if screen.forget_pending is not None:
        # FORGET IT sits well left of where FORGET was, so a double click cannot answer the question
        return [("back", "CANCEL"), ("confirm", "FORGET IT")]
    buttons = [("back", "BACK"), ("connect", "CONNECT")]
    if screen.phase == WifiPhase.PASSWORD:
        buttons.append(("show", "SHOW" if screen.password.masked else "HIDE"))
        buttons.append(("keyboard", "KEYBOARD"))
    elif screen.status.state == "connected":
        buttons.append(("forget", "FORGET"))
    return buttons


def wifi_layout(screen: WifiScreen) -> dict:
    """Every rect of the Wi-Fi screen, in screen coordinates: "title", "rule1", "current", "rows" (a list of
    (network index, rect)), "label" and "field" (the password step), "message", "rule2", "buttons" ({name: rect})."""
    interior = panel_interior_rect(2)
    pad, gap, line = theme.CONFIRM_BUTTON_PADDING, theme.WIFI_SECTION_GAP, _text_h() + theme.TEXT_DESCENT
    y = interior.top
    title = pygame.Rect(interior.left, y, _width("WI-FI"), _text_h())
    rule1 = pygame.Rect(interior.left, y + _text_h() + theme.HEADER_RULE_GAP, interior.width, theme.RULE_THICKNESS)
    current = pygame.Rect(interior.left, rule1.bottom + gap, interior.width, line)
    top = current.bottom + gap
    layout = {"title": title, "rule1": rule1, "current": current, "rows": [], "label": None, "field": None}
    if screen.phase == WifiPhase.LIST:
        for k, index in enumerate(visible_rows(screen) if screen.forget_pending is None else ()):
            layout["rows"].append((index, pygame.Rect(interior.left, top + k * theme.WIFI_ROW_HEIGHT,
                                                      interior.width, theme.WIFI_ROW_HEIGHT)))
        message_top = top + theme.WIFI_VISIBLE_ROWS * theme.WIFI_ROW_HEIGHT + gap
    elif screen.phase == WifiPhase.PASSWORD:
        layout["label"] = pygame.Rect(interior.left, top, interior.width, line)
        layout["field"] = pygame.Rect(interior.left, layout["label"].bottom + gap, interior.width, theme.WIFI_FIELD_HEIGHT)
        message_top = layout["field"].bottom + gap
    else:
        message_top = top
    layout["message"] = pygame.Rect(interior.left, message_top, interior.width, line)
    button_height = _text_h() + 2 * pad
    button_top = interior.bottom - button_height
    layout["rule2"] = pygame.Rect(interior.left, button_top - gap - theme.RULE_THICKNESS, interior.width, theme.RULE_THICKNESS)
    buttons, left = {}, interior.left
    for name, label in _button_labels(screen):
        rect = pygame.Rect(left, button_top, _width(label) + 2 * pad, button_height)
        buttons[name] = rect
        left = rect.right + theme.FOOTER_BUTTON_GAP
    layout["buttons"] = buttons
    return layout


_KEYS_LETTERS = (
    [(c, 1) for c in "1234567890"],
    [(c, 1) for c in "qwertyuiop"],
    [(c, 1) for c in "asdfghjkl"],
    [("SHIFT", 1.5)] + [(c, 1) for c in "zxcvbnm"] + [("BACK", 1.5)],
    [("123", 1.5), ("SPACE", 5), (".", 1), ("ENTER", 2)],
)
_KEYS_SYMBOLS = (
    [(c, 1) for c in "!@#$%^&*()"],
    [(c, 1) for c in "`~-_=+[]{}"],
    [(c, 1) for c in "\\|;:'\",<>"],
    [("?", 1), ("/", 1), (".", 1), ("BACK", 1.5)],
    [("ABC", 1.5), ("SPACE", 5), ("ENTER", 2)],
)


def keyboard_layout(screen: WifiScreen) -> dict[str, pygame.Rect]:
    """The on-screen keyboard's keys by label, in screen coordinates; empty unless it is shown (password step, on
    demand). Rows are centred; a key of weight w is w units wide (a unit is a tenth of the row, less the gaps)."""
    if screen.phase != WifiPhase.PASSWORD or not screen.keyboard_shown:
        return {}
    layout = wifi_layout(screen)
    interior = panel_interior_rect(2)
    gap = theme.WIFI_KEY_GAP
    unit = (interior.width - 9 * gap) / 10
    top = layout["message"].bottom + theme.WIFI_SECTION_GAP
    keys: dict[str, pygame.Rect] = {}
    for row_index, row in enumerate(_KEYS_SYMBOLS if screen.symbols else _KEYS_LETTERS):
        widths = [round(weight * unit + (weight - 1) * gap) for _, weight in row]
        left = interior.left + (interior.width - (sum(widths) + (len(row) - 1) * gap)) // 2
        y = top + row_index * (theme.WIFI_KEY_HEIGHT + gap)
        for (label, _), width in zip(row, widths):
            keys[label] = pygame.Rect(left, y, width, theme.WIFI_KEY_HEIGHT)
            left += width + gap
    return keys


def wifi_hit_test(screen: WifiScreen, point: tuple[int, int]) -> tuple[str, int | str] | None:
    layout = wifi_layout(screen)
    for index, rect in layout["rows"]:
        if rect.collidepoint(point):
            return ("row", index)
    for label, rect in keyboard_layout(screen).items():
        if rect.collidepoint(point):
            return ("key", label)
    for name, rect in layout["buttons"].items():
        if rect.collidepoint(point):
            return ("button", name)
    return None


def empty_list_text(screen: WifiScreen) -> str:
    return "LOOKING FOR NETWORKS..." if screen.scanning else "NO NETWORKS FOUND"


def current_line(screen: WifiScreen) -> str:
    status = screen.status
    if status.state == "connected":
        return f"CONNECTED TO {status.ssid}"
    return {
        "no-adapter": "NO WI-FI ADAPTER",
        "unavailable": "WI-FI UNAVAILABLE",
        "off": "WI-FI IS OFF (IS THE WI-FI COUNTRY SET?)",
    }.get(status.state, "NOT CONNECTED")


def _fit(text: str, max_width: int) -> str:
    if _width(text) <= max_width:
        return text
    while len(text) > 3 and _width(text + "...") > max_width:
        text = text[:-1]
    return text + "..."


def _draw_signal_bars(surface, right: int, centery: int, signal: int, color) -> int:
    """Four bars, filled by signal strength; returns the bars' left edge."""
    unit = theme.FONT_SCALE
    widths, gap = 3 * unit, unit
    left = right - (4 * widths + 3 * gap)
    for i in range(4):
        height = (3 + 2 * i) * unit
        rect = pygame.Rect(left + i * (widths + gap), centery + 5 * unit - height, widths, height)
        if signal >= (1, 25, 50, 75)[i]:
            surface.fill(color, rect)
        else:
            pygame.draw.rect(surface, color, rect, width=1)
    return left


def _draw_lock(surface, right: int, centery: int, color) -> int:
    unit = theme.FONT_SCALE
    width, body_h = 7 * unit, 5 * unit
    left = right - width
    surface.fill(color, pygame.Rect(left, centery - body_h // 2 + unit, width, body_h))
    pygame.draw.arc(surface, color, pygame.Rect(left + unit, centery - 5 * unit, width - 2 * unit, 6 * unit),
                    0, math.pi, max(1, unit))
    return left


def draw_wifi_screen(surface: pygame.Surface, screen: WifiScreen, hovered: tuple | None) -> None:
    """Draws the whole Wi-Fi screen over what is there (the checkerboard); `hovered` is wifi_hit_test()'s answer
    for the pointer, used for the buttons."""
    interior = draw_panel(surface, row_count=2)
    layout = wifi_layout(screen)
    _text(surface, "WI-FI", layout["title"].left, layout["title"].top)
    surface.fill(_BLACK, layout["rule1"])
    _text(surface, _fit(current_line(screen), interior.width), layout["current"].left, layout["current"].top)

    if screen.phase == WifiPhase.LIST:
        if not screen.networks:
            _text(surface, empty_list_text(screen), interior.left, layout["current"].bottom + theme.WIFI_SECTION_GAP)
        for index, rect in layout["rows"]:
            network = screen.networks[index]
            selected = index == screen.selected
            fg = _WHITE if selected else _BLACK
            if selected:
                surface.fill(_BLACK, rect)
            right = rect.right - theme.WIFI_SECTION_GAP
            right = _draw_signal_bars(surface, right, rect.centery, network.signal, fg) - theme.WIFI_SECTION_GAP
            if network.security != "open":
                right = _draw_lock(surface, right, rect.centery, fg) - theme.WIFI_SECTION_GAP
            name = _fit(network.ssid, right - rect.left - 2 * theme.WIFI_SECTION_GAP)
            _text(surface, name, rect.left + theme.WIFI_SECTION_GAP, rect.centery - _text_h() // 2, fg)
    elif screen.phase == WifiPhase.PASSWORD:
        _text(surface, _fit(f"PASSWORD FOR {screen.pending_ssid}", interior.width), layout["label"].left, layout["label"].top)
        field = layout["field"]
        pygame.draw.rect(surface, _BLACK, field, width=theme.BORDER_WIDTH)
        shown = screen.password.shown() + "_"
        shown = shown[-((field.width - 2 * theme.WIFI_SECTION_GAP) // (6 * theme.FONT_SCALE)):]
        _text(surface, shown, field.left + theme.WIFI_SECTION_GAP, field.centery - _text_h() // 2)
    else:
        _text(surface, _fit(f"CONNECTING TO {screen.pending_ssid}...", interior.width),
              layout["message"].left, layout["message"].top)

    if screen.message and screen.phase != WifiPhase.CONNECTING:
        _text(surface, _fit(screen.message, interior.width), layout["message"].left, layout["message"].top)

    for label, rect in keyboard_layout(screen).items():
        typed = label.upper() if screen.shift and label.isalpha() else label
        hot = hovered == ("key", label) or (label == "SHIFT" and screen.shift)
        if hot:
            surface.fill(_BLACK, rect)
        pygame.draw.rect(surface, _BLACK, rect, width=theme.BORDER_WIDTH)
        _text(surface, typed, rect.left + (rect.width - _width(typed)) // 2, rect.top + (rect.height - _text_h()) // 2,
              _WHITE if hot else _BLACK)

    surface.fill(_BLACK, layout["rule2"])
    labels = dict(_button_labels(screen))
    for name, rect in layout["buttons"].items():
        hot = hovered == ("button", name) or (name == "keyboard" and screen.keyboard_shown)
        if hot:
            surface.fill(_BLACK, rect)
        pygame.draw.rect(surface, _BLACK, rect, width=theme.BORDER_WIDTH)
        label = labels[name]
        _text(surface, label, rect.left + (rect.width - _width(label)) // 2, rect.top + (rect.height - _text_h()) // 2,
              _WHITE if hot else _BLACK)
