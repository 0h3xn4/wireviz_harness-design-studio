# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""How many lines a wrapped text cell of an `.ods` sheet takes, and the row height for them.

A reader such as LibreOffice sizes a row to its wrapped cells itself, but only exactly for the
sheet it shows first: the other sheets of a file get rows one line high until the person looks at
them, and a print or a PDF of the whole file then draws a long cell over the rows below it
(VIS3-09). So `hds.ods.table` writes the height of each row that wraps.

The width of a text is worked out from the character widths of Liberation Sans, the default font
of a LibreOffice sheet (the same widths as Arial and Helvetica, in 1/1000 of the font size), at
10 pt or at the size given. A character outside the table counts as wide. The estimate errs on the
long side (`SLACK`), so a row is at most a little too tall, never too short. The line heights are
those LibreOffice gives a row of 10 pt text, in proportion for a larger font. The plan sheets use
the same widths for their columns (`word_mm`: a column as wide as the longest word of its heading,
VIS4-12)."""

from __future__ import annotations

import functools
import math
import re

SIZE_MM = 10 * 25.4 / 72  # 10 pt
FIRST_LINE_MM = 4.52  # the height of a row of one line of 10 pt text
NEXT_LINE_MM = 3.95  # each further line
PADDING_MM = 1.5  # the room a cell keeps from its borders, left and right together
# mm of room that the bordered cells of the plan and the reports keep, left and right each, on
# top of `PADDING_MM` (the text sat on the grid line: VIS7-16, CHK-C04)
CELL_PAD_MM = 1.0
SLACK = 1.06  # a text is taken as this much wider than its widths add up to
BOLD = 1.08  # bold characters are about this much wider
_WIDE = 1000

# Printable ASCII from the space (32) to the tilde (126), in 1/1000 of the font size.
_ASCII = (
    278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278,  # sp to /
    556, 556, 556, 556, 556, 556, 556, 556, 556, 556,  # 0 to 9
    278, 278, 584, 584, 584, 556, 1015,  # : to @
    667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833,  # A to M
    722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611,  # N to Z
    278, 278, 278, 469, 556, 333,  # [ to `
    556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833,  # a to m
    556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500,  # n to z
    334, 260, 334, 584,  # { to ~
)  # fmt: skip


def _char(c: str) -> int:
    n = ord(c)
    if 32 <= n <= 126:
        return _ASCII[n - 32]
    return 556 if n < 0x250 else _WIDE  # Latin letters as an average letter; arrows, signs wide


# The widths are worked out for each cell of a sheet, and a big report has a million cells, most of
# them a name that comes again (a connector, a signal, `to fill in`): the last texts are kept
# (R204). The functions give the same numbers with or without the cache.
_KEEP = 1 << 16


@functools.lru_cache(maxsize=_KEEP)
def _units(text: str) -> int:
    """The width of `text` in 1/1000 of the font size (whole numbers: the same sum in any
    order)."""
    return sum(map(_char, text))


def text_mm(text: str, bold: bool = False, size_pt: float = 10) -> float:
    """The printed width of `text` on one line, in mm, at `size_pt`."""
    units = _units(text)
    return units / 1000 * SIZE_MM * size_pt / 10 * SLACK * (BOLD if bold else 1.0)


@functools.lru_cache(maxsize=_KEEP)
def word_mm(text: str, bold: bool = False, size_pt: float = 10) -> float:
    """The width a cell needs so that no word of `text` breaks: its longest word (between
    spaces, so that `PWR-RET` stays on one line too) and the room the cell keeps from its
    borders, in mm."""
    words = text.split()
    return max((text_mm(w, bold, size_pt) for w in words), default=0.0) + PADDING_MM


@functools.lru_cache(maxsize=_KEEP)
def lines(text: str, width_mm: float, bold: bool = False, size_pt: float = 10) -> int:
    """The lines `text` takes in a wrapped cell `width_mm` wide: each line of the text breaks
    after a space or a hyphen, and a word longer than the cell breaks anywhere."""
    room = max(width_mm - PADDING_MM, SIZE_MM * size_pt / 10)
    total = 0
    for paragraph in text.split("\n"):
        count, used = 1, 0.0
        for word in re.findall(r"[^ -]*[ -]*|.+", paragraph):
            if not word:
                continue
            # a space at the end of a line takes no room
            w = text_mm(word.rstrip(" "), bold, size_pt)
            if used and used + w > room:
                count, used = count + 1, 0.0
            if w > room:  # a word longer than the cell breaks at the edge
                count += math.ceil(w / room) - 1
                used = w - (math.ceil(w / room) - 1) * room
            else:
                used += text_mm(word, bold, size_pt)
        total += count
    return total


def height_mm(n: int, size_pt: float = 10) -> float:
    """The height of a row of `n` lines of text at `size_pt` (10 pt by default), in mm."""
    scale = max(size_pt, 10) / 10
    return round((FIRST_LINE_MM + max(n - 1, 0) * NEXT_LINE_MM) * scale, 2)
