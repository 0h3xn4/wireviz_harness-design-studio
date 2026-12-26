# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 3, VIS3-08 and VIS3-06: the first line of the Check of the System tab counts
every error and warning and names the first ones; the picture export dialog shows the file type
of the proposed name. The names are EXAMPLE data."""

from __future__ import annotations

from hds.gui import strings as S
from hds.gui.block_editor_actions import check_head
from hds.gui.block_file_commands import picture_filter


def test_nothing_found_says_so() -> None:
    assert check_head([]) == S.BLK_CHECK_NOTHING


def test_one_warning_is_named() -> None:
    head = check_head([("warning", "box-connector-shared PCDU J2")])
    assert head == "Found 1 warning: box-connector-shared PCDU J2. Read them below."


def test_errors_come_first_and_the_rest_is_counted() -> None:
    found = [
        ("warning", "w1 A"),
        ("error", "e1 B"),
        ("warning", "w2 C"),
        ("warning", "w3 D"),
        ("error", "e2 E"),
    ]
    head = check_head(found)
    assert head.startswith("Found 2 errors and 3 warnings: e1 B, e2 E, w1 A and 2 more.")


def test_the_file_type_fits_the_proposed_name() -> None:
    assert picture_filter("system.blocks.changes-since-v1.pdf") == S.BLK_EXPORT_PDF_A3
    assert picture_filter("system.blocks.svg") == S.BLK_EXPORT_SVG
    assert picture_filter("Power.PNG") == S.BLK_EXPORT_PNG
    assert picture_filter("noname") == S.BLK_EXPORT_SVG
