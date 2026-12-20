# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The widths of text in the two standard fonts of a PDF (Helvetica, Helvetica-Bold), from their
font metrics. Standard library only: the PDF of the block diagram (`hds.block_outputs`) and the
title frame of the PDF for print (`hds.print_sheet`, `hds.harness_pdf`) measure with it.

    text_width_pt("W201", 9.0)   # the width in points
"""

from __future__ import annotations

# The advance widths of the printable ASCII characters (32 to 126) in Helvetica and
# Helvetica-Bold, in 1/1000 of the font size: the font metrics (AFM) of the two standard fonts.
_HELVETICA = (
    "278 278 355 556 556 889 667 191 333 333 389 584 278 333 278 278 556 556 556 556 556 556 556 "
    "556 556 556 278 278 584 584 584 556 1015 667 667 722 722 667 611 778 722 278 500 667 556 833 "
    "722 778 667 778 722 667 611 722 667 944 667 667 611 278 278 278 469 556 333 556 556 500 556 "
    "556 278 556 556 222 222 500 222 833 556 556 556 556 333 500 278 556 500 722 500 500 500 334 "
    "260 334 584"
)
_HELVETICA_BOLD = (
    "278 333 474 556 556 889 722 238 333 333 389 584 278 333 278 278 556 556 556 556 556 556 556 "
    "556 556 556 333 333 584 584 584 611 975 722 722 722 722 667 611 778 722 278 556 722 611 833 "
    "722 778 667 778 722 667 611 722 667 944 667 667 611 333 278 333 584 556 333 556 611 556 611 "
    "556 333 611 611 278 278 556 278 889 611 611 611 611 389 556 333 611 556 778 556 556 500 389 "
    "280 389 584"
)
_WIDTHS = {
    False: [int(w) for w in _HELVETICA.split()],
    True: [int(w) for w in _HELVETICA_BOLD.split()],
}
_OTHER_WIDTH = {False: 556, True: 611}  # a character beyond ASCII: about the width of a digit


def text_width_pt(text: str, size_pt: float, bold: bool = False) -> float:
    """The width of `text` in points, set in Helvetica (or Helvetica-Bold) at `size_pt`."""
    widths = _WIDTHS[bold]
    units = sum(widths[ord(c) - 32] if 32 <= ord(c) <= 126 else _OTHER_WIDTH[bold] for c in text)
    return units * size_pt / 1000


__all__ = ["text_width_pt"]
