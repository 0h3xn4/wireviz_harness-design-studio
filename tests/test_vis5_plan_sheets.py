# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The 5.3 plan sheets print whole (visual audit 5, batch Z2: R-VISG-10 to R-VISG-12).

- VIS5-02: the *Name*, *Sheets* and *Description* cells of *Change_Register* wrap, their rows
  have the height of the wrapped text, and *Description* takes the free width of the A4
  landscape page, so that a long change text prints whole (the joint name at its end too).
- VIS5-09: the heading of the harness sheet names the latest Sub-Version of the change register
  next to the revision (`VERSION: A, SV002`), as the Cover and the PDF title frame do.
- VIS5-19: the Cover prints the unit of an own field once, in its label (`Mass measured [g]`,
  `96.5`), as the other plan tables print `Length [mm]` over a bare number.

The data is the flatsat example (`src/hds/examples/flatsat`, EXAMPLE values)."""

from __future__ import annotations

import io
import shutil
import zipfile
from pathlib import Path

from hds.adapter import HarnessView, load_harness
from hds.ods import verify_plan, write_plan
from hds.ods.fit import height_mm, lines
from hds.ods.layout53 import COVER, REGISTER
from hds.ods.odf import Cell, Sheet, Workbook, parse_address, write_ods
from hds.ods.plan import PAGE_WIDTH_MM, plan_workbook

FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"
NAME, SHEETS, DESCRIPTION = 4, 5, 6  # the columns E, F and G of Change_Register (0-based)


def flatsat(name: str) -> HarnessView:
    return load_harness(FLATSAT / f"{name}.yml", None, FLATSAT / "config")


def sheet(book: Workbook, name: str) -> Sheet:
    return next(s for s in book.sheets if s.name == name)


def at(sh: Sheet, address: str) -> Cell | None:
    r, c = parse_address(address)
    row = sh.rows[r] if r < len(sh.rows) else ()
    return row[c] if c < len(row) else None


def height(sh: Sheet, r: int) -> float:
    return sh.heights[r] if r < len(sh.heights) else 0


def _copy(tmp_path: Path, name: str) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder / f"{name}.yml"


def _register_wraps_with_heights(sh: Sheet) -> int:
    """Each text of Name, Sheets and Description wraps and its row has the height of its lines;
    the number of rows that take more than one line."""
    tall = 0
    for r, row in enumerate(sh.rows[4:], start=4):
        for c in (NAME, SHEETS, DESCRIPTION):
            cell = row[c] if c < len(row) else None
            if cell is None or not isinstance(cell.value, str) or not cell.value:
                continue
            assert cell.style.wrap, (r + 1, c + 1, cell.value)
            n = lines(cell.value, sh.widths[c], cell.style.bold)
            if n > 1:
                tall += 1
                assert height(sh, r) >= height_mm(n), (r + 1, cell.value)
    return tall


# ---- VIS5-02: the Change_Register ---------------------------------------------------------------


def test_the_change_register_of_w201_wraps_name_and_description() -> None:
    reg = sheet(plan_workbook(flatsat("W201")), REGISTER)
    name, text = at(reg, "E7"), at(reg, "G7")
    assert name is not None and name.value == "EXAMPLE AIT lead"
    assert text is not None
    assert text.value == "Remote sense line joined to +SA at the solder joint S1 (EXAMPLE)"
    _register_wraps_with_heights(reg)
    # the name of the example fits on one line now (it was cut by the Sheets cell)
    assert lines("EXAMPLE AIT lead", reg.widths[NAME]) == 1


def test_the_description_takes_the_free_width_of_the_page() -> None:
    reg = sheet(plan_workbook(flatsat("W201")), REGISTER)
    assert sum(reg.widths) == PAGE_WIDTH_MM  # A4 landscape, nothing left free
    assert reg.page.landscape and reg.page.scale == 100
    assert reg.widths[DESCRIPTION] >= 140  # it was 80 mm: about 70 % of the page was used
    # the W201 text fits on one line at that width
    text = "Remote sense line joined to +SA at the solder joint S1 (EXAMPLE)"
    assert lines(text, reg.widths[DESCRIPTION]) == 1


def test_a_long_name_and_change_text_wrap_with_the_height(tmp_path: Path) -> None:
    yml = _copy(tmp_path, "W201")
    meta = yml.with_name("W201.meta.yaml")
    long_text = (
        "Remote sense line rerouted from the solder joint S1 to the screw terminal of the solar "
        "array simulator, sleeve renewed (EXAMPLE)"
    )
    assert len(long_text) >= 120
    long_name = "EXAMPLE AIT lead of the bench B7"  # 30 characters and more
    src = meta.read_text(encoding="utf-8")
    assert "\nlayout:" in src
    row = f"- version: SV003\n  by: {long_name}\n  text: {long_text}\n  revision: A\n"
    meta.write_text(src.replace("\nlayout:", "\n" + row + "layout:", 1), encoding="utf-8")
    view = load_harness(yml, None, yml.parent / "config")
    assert view.meta.changes[-1].text == long_text, "the sidecar edit did not take"
    reg = sheet(plan_workbook(view), REGISTER)
    last = max(r for r, row in enumerate(reg.rows) if len(row) > DESCRIPTION and row[DESCRIPTION])
    assert at(reg, f"G{last + 1}").value == long_text  # type: ignore[union-attr]
    assert _register_wraps_with_heights(reg) >= 2  # the long name and the long text
    assert height(reg, last) >= height_mm(lines(long_name, reg.widths[NAME]))
    out = write_plan(view, tmp_path / "W201.ods")
    assert verify_plan(out, view) == []


def test_the_written_register_stores_wrap_and_row_heights() -> None:
    reg = sheet(plan_workbook(flatsat("W201")), REGISTER)
    content = zipfile.ZipFile(io.BytesIO(write_ods(Workbook("t", (reg,))))).read("content.xml")
    assert b'fo:wrap-option="wrap"' in content
    assert b'style:use-optimal-row-height="false"' in content or not any(reg.heights)


# ---- VIS5-09: the Sub-Version in the heading of the harness sheet --------------------------------


def test_the_harness_sheet_heading_names_the_latest_sub_version(tmp_path: Path) -> None:
    view = flatsat("W201")
    assert view.meta.latest_change is not None
    assert view.meta.latest_change.version == "SV002"
    heading = at(plan_workbook(view).sheets[2], "V6")
    assert heading is not None and heading.value == "VERSION: A, SV002"
    out = write_plan(view, tmp_path / "W201.ods")
    assert verify_plan(out, view) == []  # the plan check expects the same heading


def test_without_a_register_the_heading_is_the_revision_alone(tmp_path: Path) -> None:
    yml = _copy(tmp_path, "W201")
    meta = yml.with_name("W201.meta.yaml")
    src = meta.read_text(encoding="utf-8")
    start, end = src.index("\nchanges:\n"), src.index("\nlayout:")
    meta.write_text(src[:start] + src[end:], encoding="utf-8")
    view = load_harness(yml, None, yml.parent / "config")
    assert view.meta.latest_change is None
    heading = at(plan_workbook(view).sheets[2], "V6")
    assert heading is not None and heading.value == "VERSION: A"
    out = write_plan(view, tmp_path / "W201.ods")
    assert verify_plan(out, view) == []


# ---- VIS5-19: the unit of an own field on the Cover ---------------------------------------------


def test_the_cover_prints_the_unit_of_an_own_field_once(tmp_path: Path) -> None:
    view = flatsat("W201")
    cover = sheet(plan_workbook(view), COVER)
    got = {
        row[4].value: row[5].value
        for row in cover.rows
        if len(row) > 5 and row[4] is not None and row[5] is not None
    }
    assert got["Mass measured [g]"] == "96.5"
    assert got["Serial number"] == "FS-W201-001 (EXAMPLE)"
    assert not any(isinstance(v, str) and v.endswith(" g") for v in got.values())
    out = write_plan(view, tmp_path / "W201.ods")
    assert verify_plan(out, view) == []
