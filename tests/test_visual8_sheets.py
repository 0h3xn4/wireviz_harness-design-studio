# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 8 (roadmap R192, fixes under R194): the printed sheets of the new lists. Each test
fails before its fix (decisions D1 to D4 of the audit). All values are EXAMPLE data.

- VIS8-05 (D1): the + and - of a retest change parted from their pin where a line wrapped.
- VIS8-06 (D2): sheet *Unchanged and gone* held the results written before the change under the
  headings that are the empty fields of sheet *Retest*, and its State column was 22 mm."""

from __future__ import annotations

from hds.ods.results import CHECKED_HEAD, RESULT_HEAD
from hds.ods.retest import (
    BEFORE_HEAD,
    OTHER_HEAD,
    OTHER_WIDTHS,
    RETEST_HEAD,
    STATE_HEAD,
    _pins_change,
)


# ---- VIS8-05 (D1) ------------------------------------------------------------------------------
def test_the_sign_of_a_pin_change_stays_with_its_pin() -> None:
    text = _pins_change(frozenset({"PCDU_J6.2"}), frozenset({"PCDU_J6.3"}))
    assert text == "+\u00a0PCDU_J6.3, -\u00a0PCDU_J6.2"
    assert "+ " not in text and "- " not in text  # no space a line can wrap at


# ---- VIS8-06 (D2) ------------------------------------------------------------------------------
def test_the_results_before_the_change_are_headed_so() -> None:
    assert RESULT_HEAD in RETEST_HEAD and CHECKED_HEAD in RETEST_HEAD  # the fields to fill in
    assert RESULT_HEAD not in OTHER_HEAD and CHECKED_HEAD not in OTHER_HEAD
    assert OTHER_HEAD[-2:] == (BEFORE_HEAD, "Checked by (before)")
    widths = dict(zip(OTHER_HEAD, OTHER_WIDTHS, strict=True))
    assert widths[STATE_HEAD] >= 45  # "renamed, same pins: signal GND to SIG_GND" on two lines
