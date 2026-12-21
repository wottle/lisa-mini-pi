import os
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame
from bitmap_font import render_text, text_size, CHAR_WIDTH, CHAR_HEIGHT, CHAR_DESCENT, FONT


def test_text_size_scales_with_character_count_and_scale():
    assert text_size("AB", scale=1) == (CHAR_WIDTH * 2 + 1, CHAR_HEIGHT)
    assert text_size("AB", scale=2) == ((CHAR_WIDTH * 2 + 1) * 2, CHAR_HEIGHT * 2)


def test_text_size_empty_string_is_zero():
    assert text_size("", scale=1) == (0, CHAR_HEIGHT)


def test_render_text_draws_black_pixels_on_white_surface():
    surface = pygame.Surface((64, 16))
    surface.fill((255, 255, 255))

    rect = render_text(surface, "A", 0, 0, scale=1, color=(0, 0, 0))

    assert rect.width == CHAR_WIDTH
    assert rect.height == CHAR_HEIGHT
    black_pixels = sum(
        1
        for px in range(rect.width)
        for py in range(rect.height)
        if surface.get_at((px, py))[:3] == (0, 0, 0)
    )
    assert black_pixels > 0


def test_render_text_unknown_character_renders_as_blank_cell():
    surface = pygame.Surface((64, 16))
    surface.fill((255, 255, 255))

    # '@' is not in the font table - should not raise, should occupy a
    # blank cell the width of one character.
    rect = render_text(surface, "@", 0, 0, scale=1, color=(0, 0, 0))

    assert rect.width == CHAR_WIDTH


def _pixels(surface):
    return [[surface.get_at((x, y))[:3] for x in range(surface.get_width())] for y in range(surface.get_height())]


def _white(width=64, height=16):
    surface = pygame.Surface((width, height))
    surface.fill((255, 255, 255))
    return surface


def test_every_printable_ascii_character_has_a_glyph():
    for code in range(32, 127):
        assert chr(code) in FONT, repr(chr(code))


def test_glyphs_stay_inside_the_cell():
    for ch, glyph in FONT.items():
        assert len(glyph) in (7, 7 + CHAR_DESCENT), repr(ch)
        assert all(0 <= row < (1 << CHAR_WIDTH) for row in glyph), repr(ch)


def test_distinct_characters_have_distinct_glyphs():
    seen = {}
    for ch, glyph in FONT.items():
        if ch == " ":
            continue
        padded = tuple(glyph) + (0,) * (7 + CHAR_DESCENT - len(glyph))
        assert padded not in seen, f"{ch!r} looks like {seen[padded]!r}"
        seen[padded] = ch


def test_default_rendering_still_upper_cases():
    lower, upper = _white(), _white()
    render_text(lower, "a", 0, 0)
    render_text(upper, "A", 0, 0)
    assert _pixels(lower) == _pixels(upper)


def test_exact_rendering_keeps_case():
    lower, upper = _white(), _white()
    render_text(lower, "a", 0, 0, exact=True)
    render_text(upper, "A", 0, 0, exact=True)
    assert _pixels(lower) != _pixels(upper)


def test_descenders_draw_below_the_box():
    tail, plain = _white(), _white()
    render_text(tail, "g", 0, 0, exact=True)
    render_text(plain, "A", 0, 0, exact=True)

    def ink_below_box(surface):
        return sum(
            1
            for y in range(CHAR_HEIGHT, CHAR_HEIGHT + CHAR_DESCENT)
            for x in range(CHAR_WIDTH)
            if surface.get_at((x, y))[:3] == (0, 0, 0)
        )

    assert ink_below_box(tail) > 0
    assert ink_below_box(plain) == 0


def test_characters_the_old_font_did_not_have_stay_blank_by_default():
    # Catches: an existing screen changing, e.g. "QUIT TO DESKTOP?" growing a question mark.
    for ch in "?()'&#+@=;*%$\"[]{}_":
        drawn, blank = _white(), _white()
        render_text(drawn, ch, 0, 0)
        render_text(blank, " ", 0, 0)
        assert _pixels(drawn) == _pixels(blank), ch
        exact = _white()
        render_text(exact, ch, 0, 0, exact=True)
        assert _pixels(exact) != _pixels(blank), ch


def test_existing_glyphs_are_unchanged():
    for ch, glyph in ORIGINAL_GLYPHS.items():
        assert FONT[ch] == glyph, repr(ch)


# The 45 glyphs the font had before it grew, kept as they were: no existing screen may change.
ORIGINAL_GLYPHS = {
    'A': (14, 17, 17, 31, 17, 17, 17),
    'B': (30, 17, 17, 30, 17, 17, 30),
    'C': (15, 16, 16, 16, 16, 16, 15),
    'D': (28, 18, 17, 17, 17, 18, 28),
    'E': (31, 16, 16, 30, 16, 16, 31),
    'F': (31, 16, 16, 30, 16, 16, 16),
    'G': (15, 16, 16, 19, 17, 17, 15),
    'H': (17, 17, 17, 31, 17, 17, 17),
    'I': (14, 4, 4, 4, 4, 4, 14),
    'J': (1, 1, 1, 1, 17, 17, 14),
    'K': (17, 18, 20, 24, 20, 18, 17),
    'L': (16, 16, 16, 16, 16, 16, 31),
    'M': (17, 27, 21, 21, 17, 17, 17),
    'N': (17, 25, 21, 21, 19, 17, 17),
    'O': (14, 17, 17, 17, 17, 17, 14),
    'P': (30, 17, 17, 30, 16, 16, 16),
    'Q': (14, 17, 17, 17, 21, 18, 13),
    'R': (30, 17, 17, 30, 20, 18, 17),
    'S': (15, 16, 16, 14, 1, 1, 30),
    'T': (31, 4, 4, 4, 4, 4, 4),
    'U': (17, 17, 17, 17, 17, 17, 14),
    'V': (17, 17, 17, 17, 17, 10, 4),
    'W': (17, 17, 17, 21, 21, 21, 10),
    'X': (17, 17, 10, 4, 10, 17, 17),
    'Y': (17, 17, 10, 4, 4, 4, 4),
    'Z': (31, 1, 2, 4, 8, 16, 31),
    '0': (14, 17, 19, 21, 25, 17, 14),
    '1': (4, 12, 4, 4, 4, 4, 14),
    '2': (14, 17, 1, 2, 4, 8, 31),
    '3': (31, 2, 4, 2, 1, 17, 14),
    '4': (2, 6, 10, 18, 31, 2, 2),
    '5': (31, 16, 30, 1, 1, 17, 14),
    '6': (6, 8, 16, 30, 17, 17, 14),
    '7': (31, 1, 2, 4, 8, 8, 8),
    '8': (14, 17, 17, 14, 17, 17, 14),
    '9': (14, 17, 17, 15, 1, 2, 12),
    ' ': (0, 0, 0, 0, 0, 0, 0),
    '.': (0, 0, 0, 0, 0, 12, 12),
    ',': (0, 0, 0, 0, 0, 4, 8),
    '/': (1, 2, 2, 4, 8, 8, 16),
    ':': (0, 12, 12, 0, 12, 12, 0),
    '-': (0, 0, 0, 31, 0, 0, 0),
    '!': (4, 4, 4, 4, 4, 0, 4),
    '<': (1, 2, 4, 8, 4, 2, 1),
    '>': (16, 8, 4, 2, 4, 8, 16),
}
