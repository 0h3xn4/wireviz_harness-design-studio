# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 8 (roadmap R192, fixes under R194): the printed sheets of the new lists. Each test
fails before its fix (decisions D1 to D4 of the audit). All values are EXAMPLE data.

- VIS8-05 (D1): the + and - of a retest change parted from their pin where a line wrapped.
- VIS8-06 (D2): sheet *Unchanged and gone* held the results written before the change under the
  headings that are the empty fields of sheet *Retest*, and its State column was 22 mm.
- VIS8-07 (D3): the *To fill in* sheet broke "(wires --project)" after "--"; Missing took 90 mm.
- VIS8-08 (D3): the *Boundary NAME* sheets printed at 51 to 57 % (about 5 pt) on A4.
- VIS8-09 (D4): an empty sheet of the changes export printed a bare heading row; the ends of a
  connection printed as list text `["PCDU_J6:2 -> ADCS_J2:2"]`."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from hds.block_boundary import folder_sheets
from hds.blocks import FILE_NAME, load_blocks
from hds.odf_read import ods_rows
from hds.ods.results import CHECKED_HEAD, RESULT_HEAD
from hds.ods.retest import (
    BEFORE_HEAD,
    OTHER_HEAD,
    OTHER_WIDTHS,
    RETEST_HEAD,
    STATE_HEAD,
    _pins_change,
)
from hds.open_values import COLUMNS, MATE_WHERE, WIDTHS
from hds.project_diff import read_project_diff, write_project_diff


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


FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"


# ---- VIS8-07 (D3) ------------------------------------------------------------------------------
def test_the_command_of_the_mate_row_can_be_copied_and_the_long_columns_got_room() -> None:
    # plain hyphens: a command copied from the sheet runs (REVIEW-6.38.0 entry 8)
    assert "wires --project" in MATE_WHERE and "\u2011" not in MATE_WHERE
    widths = dict(zip(COLUMNS, WIDTHS, strict=True))
    assert widths["Missing"] < 90 and widths["Fill in at"] > 90 and widths["Waits on"] > 50
    assert sum(WIDTHS) <= 386  # the page scale is not smaller than before


# ---- VIS8-08 (D3) ------------------------------------------------------------------------------
def test_the_boundary_sheets_print_large_enough_on_a4() -> None:
    diagram = load_blocks(FLATSAT / FILE_NAME)
    sheets = {s.name: s for s in folder_sheets(FLATSAT, diagram)[0]}
    payload = sheets["Boundary Payload"]
    assert payload.page is not None and payload.page.scale >= 80
    head = [c.value for c in payload.rows[0] if c is not None]  # type: ignore[union-attr]
    assert "Data rate [Mbit/s]" in head  # the field that a link of the sheet has
    assert "Power [W]" not in head and "Bit rate [kbit/s]" not in head  # empty: no column
    assert all(s.page is not None and s.page.scale >= 70 for s in sheets.values())


# ---- VIS8-09 (D4) ------------------------------------------------------------------------------
def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=EXAMPLE", "-c", "user.email=example@example.invalid", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


@pytest.mark.skipif(shutil.which("git") is None, reason="Git is not installed")
def test_the_changes_export_says_an_empty_sheet_and_writes_ends_with_an_arrow(
    tmp_path: Path,
) -> None:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    _git(folder, "init", "-q")
    _git(folder, "add", ".")
    _git(folder, "commit", "-q", "-m", "CDR")
    _git(folder, "tag", "CDR")
    yml = folder / "W104.yml"
    data = yaml.safe_load(yml.read_text(encoding="utf-8"))
    text = yml.read_text(encoding="utf-8")
    assert "- ADCS_J2: [7, 2, 3]" in text, data
    yml.write_text(text.replace("- ADCS_J2: [7, 2, 3]", "- ADCS_J2: [7, 3, 2]"), "utf-8")
    out = write_project_diff(read_project_diff(folder, "CDR"), tmp_path / "changes.ods")
    blocks = [c for _, c in ods_rows(out, "Block diagram changes")]
    assert blocks[1:] == [["No subsystem, block or interface changed since CDR."]]
    register = [c for _, c in ods_rows(out, "Change register")]
    assert register[1:] == [["No change register row added since CDR."]]
    details = [c for _, c in ods_rows(out, "Harness changes")]
    ends = [r for r in details[1:] if r[4] == "ends"]
    assert ends and all("[" not in r[5] and "->" not in r[5] for r in ends), ends
    assert "PCDU_J6:2 \u2192 ADCS_J2:2" in {r[5] for r in ends}
