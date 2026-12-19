# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The sheets of the 5.3 layout at the start of the harness plan: Cover, Change_Register, the
harness sheet, Notes and one CON_ sheet per box connector (R-PLAN-20 to R-PLAN-29)."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import defusedxml.ElementTree as SafeET
import pytest
from test_ods_plan import sheets_of, to_fill_count
from test_ods_verify import rewrite, sub

from hds.adapter import HarnessView, load_harness, view_of
from hds.ods import TO_FILL, verify_plan, write_plan
from hds.ods.layout53 import NO_REVISION, harness_sheet_name
from hds.ods.plan import SHEETS, plan_bytes

FIX = Path(__file__).parent / "fixtures" / "plan53"
LINK = FIX / "link.yml"
SPLICES = FIX / "splices.yml"
NS = {
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
}


def _q(prefix: str, name: str) -> str:
    return f"{{{NS[prefix]}}}{name}"


def _a1(r: int, c: int) -> str:
    letters, n = "", c + 1
    while n:
        n, rest = divmod(n - 1, 26)
        letters = chr(65 + rest) + letters
    return f"{letters}{r + 1}"


def cells_of(data: bytes, sheet: str) -> dict[str, tuple[str, str]]:
    """The cells of one sheet by their A1 address: (text, formula without `of:=`)."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        root = SafeET.fromstring(z.read("content.xml"))
    for table in root.iter(_q("table", "table")):
        if table.get(_q("table", "name")) != sheet:
            continue
        out: dict[str, tuple[str, str]] = {}
        for r, row in enumerate(table.iter(_q("table", "table-row"))):
            c = 0
            for cell in row:
                text = "\n".join("".join(p.itertext()) for p in cell.findall("text:p", NS))
                formula = cell.get(_q("table", "formula"), "").removeprefix("of:=")
                if text or formula:
                    out[_a1(r, c)] = (text, formula)
                c += int(cell.get(_q("table", "number-columns-repeated"), "1"))
        return out
    raise KeyError(sheet)


@pytest.fixture(scope="module")
def link() -> HarnessView:
    return load_harness(LINK)


@pytest.fixture(scope="module")
def link_plan(link: HarnessView) -> bytes:
    return plan_bytes(link)


@pytest.fixture(scope="module")
def splices() -> HarnessView:
    return load_harness(SPLICES)


@pytest.fixture(scope="module")
def splices_plan(splices: HarnessView) -> bytes:
    return plan_bytes(splices)


def text(cells: dict[str, tuple[str, str]], at: str) -> str:
    return cells.get(at, ("", ""))[0]


def formula(cells: dict[str, tuple[str, str]], at: str) -> str:
    return cells.get(at, ("", ""))[1]


# ---- the sheets and their order ---------------------------------------------------------------


def test_the_5_3_sheets_come_first_then_the_work_sheets(link_plan: bytes) -> None:
    names = list(sheets_of(link_plan))
    assert names == [
        "Cover",
        "Change_Register",
        "link",
        "Notes",
        "CON_OBC (EXAMPLE)-J3",
        "CON_PCDU (EXAMPLE)-J1",
        *SHEETS,
    ]


def test_a_harness_without_box_connectors_has_no_con_sheet() -> None:
    view = view_of(
        {
            "connectors": {"A": {"pincount": 2}, "B": {"pincount": 2}},
            "cables": {"W": {"wirecount": 2}},
            "connections": [[{"A": [1, 2]}, {"W": [1, 2]}, {"B": [1, 2]}]],
        }
    )
    names = list(sheets_of(plan_bytes(view)))
    assert names[:4] == ["Cover", "Change_Register", view.name, "Notes"]
    assert names[4:] == list(SHEETS)


@pytest.mark.parametrize("name", ["notes", "Pin matrix", "CON_X", "Cover"])
def test_the_harness_sheet_does_not_take_the_name_of_another_sheet(
    name: str, tmp_path: Path
) -> None:
    yml = tmp_path / f"{name}.yml"
    yml.write_text("connectors:\n  A: {pincount: 1}\n", encoding="utf-8")
    view = load_harness(yml)
    assert harness_sheet_name(view).startswith("Harness_")
    assert len(set(sheets_of(plan_bytes(view)))) == 4 + len(SHEETS)


@pytest.mark.parametrize(
    "text", ["connectors:\n  A: {pincount: 1}\n", "connectors: {}\n"], ids=["no-wire", "empty"]
)
def test_a_harness_without_wires_has_a_plan_that_passes_the_check(
    text: str, tmp_path: Path
) -> None:
    yml = tmp_path / "bare.yml"
    yml.write_text(text, encoding="utf-8")
    view = load_harness(yml)
    assert verify_plan(write_plan(view, tmp_path / "bare.ods"), view) == []


def test_the_plan_is_the_same_each_time(link: HarnessView, link_plan: bytes) -> None:
    assert plan_bytes(link) == link_plan


# ---- Cover and Change_Register ----------------------------------------------------------------


def test_the_cover_holds_the_metadata_and_marks_the_rest_to_fill_in(link_plan: bytes) -> None:
    c = cells_of(link_plan, "Cover")
    assert (text(c, "E2"), text(c, "F2")) == ("Doc.-No.", TO_FILL)
    assert (text(c, "E3"), text(c, "F3")) == ("Version", "B")  # the latest revision
    assert (text(c, "E4"), text(c, "F4")) == ("Release", TO_FILL)
    assert (text(c, "E5"), text(c, "F5")) == ("Part No.", "HAR-EX-0001")
    assert (text(c, "E6"), text(c, "F6")) == ("Harness label", "W101 EXAMPLE")
    assert text(c, "F7").startswith("EM (")
    assert text(c, "A17") == "Power and data link (EXAMPLE)"
    assert text(c, "A20") == "Link from the power unit to the computer (EXAMPLE)"
    assert text(c, "A21") == TO_FILL  # the company: not held
    assert (text(c, "C36"), text(c, "D37")) == ("Contact Information", TO_FILL)


def test_the_change_register_lists_the_revisions(link_plan: bytes, splices_plan: bytes) -> None:
    c = cells_of(link_plan, "Change_Register")
    heads = [text(c, f"{col}4") for col in "BCDEFG"]
    assert heads == ["Version", "Sub-Version", "Date", "Name", "Sheets", "Description"]
    assert [text(c, f"{col}5") for col in "BCDEFG"] == [
        "A",
        "",
        "2026-01-15",
        "Designer (EXAMPLE)",
        "link",
        "First issue (EXAMPLE)",
    ]
    assert text(c, "B6") == "B"
    assert text(c, "G6") == "Shield added to the data pair (EXAMPLE)"
    assert text(cells_of(splices_plan, "Change_Register"), "B5") == NO_REVISION


# ---- the harness sheet ------------------------------------------------------------------------


def test_the_harness_sheet_has_the_header_of_5_3(link_plan: bytes) -> None:
    c = cells_of(link_plan, "link")
    assert text(c, "H6") == "Power and data link (EXAMPLE)"
    assert text(c, "N6") == "link"
    assert text(c, "V6") == "VERSION: B"
    assert text(c, "Y6") == "[no SGND*]"  # X1 pin 5 is a signal ground with no wire
    # the blocks by their connector names in the harness (R104 TPL-27; block_names device
    # names the devices: tests/test_r104_plan_template_details.py)
    assert text(c, "H8") == "Harness Power and data link (EXAMPLE)-link: X1 <–> X2"
    assert formula(c, "H8") == ""  # a text in the heading rows (VIS4-02)
    assert [text(c, a) for a in ("I2", "M2", "I3", "M3")] == [
        "Column Search String",
        "Column Search String",
        "#",
        "#",
    ]


def test_the_part_tables_list_the_parts_in_use(link_plan: bytes) -> None:
    c = cells_of(link_plan, "link")
    assert text(c, "H10") == "used Connectors"
    # TPL-16: the connector IDs in their own column; the Remark is the part description
    assert text(c, "Q11") == "Connectors"
    assert [text(c, a) for a in ("I12", "O12", "Q12")] == ["CONN-EX-09F", "1", "X2"]
    assert [text(c, a) for a in ("I13", "O13", "Q13")] == ["CONN-EX-09M", "1", "X1"]
    assert text(c, "H15") == "used Cable Types"
    assert [text(c, a) for a in ("I17", "M17", "P17", "R17")] == [
        "CABLE-EX-24S",
        "0.25 mm²",
        "Blue (BU), White (WH)",  # TPL-25: words, the code in brackets
        "2",
    ]
    assert (text(c, "T17"), formula(c, "T17")) == ("1478", "[.N39]")
    assert (text(c, "H20"), text(c, "I22")) == ("used Backshells", "No backshells.")


def test_the_near_block_copies_the_con_sheet_and_its_direction(
    link_plan: bytes,
) -> None:
    c = cells_of(link_plan, "link")
    con = "$'CON_PCDU (EXAMPLE)-J1'"
    assert (text(c, "F27"), text(c, "H27")) == ("Device Side", "Harness Side")
    assert (text(c, "B30"), formula(c, "B30")) == ("1", f"[{con}.A19]")
    assert (text(c, "C30"), formula(c, "C30")) == ("Main power", f"[{con}.B19]")
    assert (text(c, "D32"), text(c, "J32")) == ("OUT", "OUT")  # as the device sees its pin
    assert formula(c, "J32") == "[.D32]"
    # the wire: colour, cable type number, shielding and grouping, length rear to rear
    assert [text(c, a) for a in ("K32", "L32", "M32", "N32")] == [
        "White (WH)",
        "1",
        "C1 shield, twisted TP1",
        "1478",  # 1500 mm less the depths 10 mm and 12 mm (both measured to the face)
    ]
    # the far side: the pin and the data of the far CON sheet
    assert (text(c, "Y32"), text(c, "X32")) == ("3", "RX")
    assert text(c, "W32") == "IN"  # the far device pin RX, as its device sees it
    # a pin with no wire: a yellow row, with the note on the first one
    assert text(c, "I34") == "Not connected pins will be marked yellow"
    assert text(c, "H34") == ""


def test_the_sums_and_the_used_in_row_are_formulas(link_plan: bytes) -> None:
    c = cells_of(link_plan, "link")
    assert text(c, "H37") == "Total length of each cable type"
    assert (text(c, "N39"), formula(c, "N39")) == (
        "1478",
        "(SUMIF([.L30:.L35];[.H39];[.N30:.N35])+SUMIF([.Q30:.Q35];[.H39];[.R30:.R35]))/[.R17]",
    )
    # the reference pinout under the line of the team template (R111), one row lower
    assert text(c, "AA39").endswith(
        "Reference Pinout Sorted from Source: the pin order of "
        "the harness (no ICD pin order given, sidecar icd_order)"
    )
    assert text(c, "AF41") == "Used in Row"
    assert text(c, "AF42") == "30"
    assert text(c, "AF46") == ""  # pin 5 of the far box is used in no row
    assert formula(c, "AF46").startswith("IF(ISNA(MATCH([.AA46];[.AA30:.AA35];0))")


def test_the_harness_sheet_has_the_search_and_power_formats(link_plan: bytes) -> None:
    with zipfile.ZipFile(io.BytesIO(link_plan)) as z:
        content = z.read("content.xml").decode("utf-8")
    assert "ISNUMBER(SEARCH([.$I$3];[.I30]))" in content
    assert "ISNUMBER(SEARCH([.$M$3];[.M30]))" in content
    # GND on one side and PWR (PWR-IN, PWR-OUT) on the other: the row shows red
    assert "OR(AND([.J30]=&quot;GND&quot;;OR([.W30]=&quot;PWR&quot;;" in content
    assert "[.W30]=&quot;PWR-IN&quot;;[.W30]=&quot;PWR-OUT&quot;)" in content


def test_splices_join_the_wires_of_one_node(splices_plan: bytes) -> None:
    c = cells_of(splices_plan, "splices")
    # PCDU on one side, OBC and RIU on the other: the larger side is near
    assert text(c, "H8").endswith(": P2 + P3 <–> P1")  # the connector names (TPL-27)
    # its three cables have no part number: three rows of used Cable Types ask for one
    assert [text(c, f"I{r}") for r in (16, 17, 18)] == ["to fill in"] * 3
    assert text(c, "B24") == "P2"  # the connector names (TPL-27)
    assert text(c, "B33") == "P3"
    # each near pin of OBC reaches the far pin through a splice: the splice is named, the wire
    # after it (from the splice to the far box) is on the row (R103)
    assert [text(c, a) for a in ("H30", "O30", "P30", "Y30", "V30")] == [
        "1", "S1", "Red (RD)", "1", "Red (RD)",
    ]  # fmt: skip
    assert [text(c, a) for a in ("H31", "O31", "P31", "Y31", "V31")] == [
        "2", "S2", "Black (BK)", "2", "Black (BK)",
    ]  # fmt: skip
    # RIU meets the same splices, and no wire after them is left: the splice, no far end
    assert [text(c, a) for a in ("H39", "O39", "Y39")] == ["1", "S1", ""]
    assert [text(c, a) for a in ("H40", "O40", "Y40")] == ["2", "S2", ""]
    rows = sheets_of(splices_plan)["splices"]
    assert not any(len(r) > 7 and r[7] == "Further wires" for r in rows)


# ---- Notes and the CON sheets -----------------------------------------------------------------


def test_the_notes_explain_the_sheet(link_plan: bytes) -> None:
    rows = sheets_of(link_plan)["Notes"]
    lines = [r[1] for r in rows if len(r) > 1]
    assert lines[0] == "Notes"
    assert any(line.startswith("Direction: PWR-IN power input") for line in lines)
    assert any("nothing is invented" in line for line in lines)


def test_a_con_sheet_holds_the_box_connector(link_plan: bytes) -> None:
    c = cells_of(link_plan, "CON_PCDU (EXAMPLE)-J1")
    assert [text(c, f"A{r}") for r in (1, 2, 3, 6, 7, 8)] == [
        "Device",
        "Connector ID",
        "Interface Name",
        "Connector Type",
        "Number of Pins",
        "Gender",
    ]
    assert [text(c, f"B{r}") for r in (1, 2, 3, 6, 7, 8)] == [
        "PCDU (EXAMPLE)",
        "J1",
        "Power and data",
        TO_FILL,  # the type of the device connector is not held
        "6",
        TO_FILL,
    ]
    assert formula(c, "B9") == '[.B6]&" "&[.B7]&" "&[.B8]'
    assert formula(c, "B11") == '[.B1]&" ["&[.B2]&"]: "&[.B3]&"; "&[.B9]'
    assert (text(c, "B13"), text(c, "B14")) == ("ICD-EX-0001", "3")
    heads = [text(c, f"{col}18") for col in "ABCDEFG"]
    assert heads == [
        "Pinout",
        "Function",
        "Direction",
        "Level",
        "Description",
        "Pin row",
        "Current [A]",
    ]
    assert [text(c, f"{col}19") for col in "ABCDFG"] == [
        "1",
        "Main power",
        "PWR-OUT",
        "28V",
        "1",
        "2",
    ]
    assert [text(c, f"{col}23") for col in "ABC"] == ["5", "Signal ground", "SGND"]
    assert text(c, "B24") == "SPARE"  # the pin label where the sidecar has no function


def test_start_here_counts_the_open_values_of_the_new_sheets(link_plan: bytes) -> None:
    rows = sheets_of(link_plan)["Start here"]
    making = next(r for r in rows if r and r[0] == "Values to fill in for manufacture")
    other = next(r for r in rows if r and r[0] == "Other values to fill in")
    assert making[1] + other[1] == to_fill_count(link_plan, skip=("Start here",))
    # the harness sheet holds no open value here, so it is not listed; the 5.3 sheets first
    assert str(other[2]).startswith(
        "Cover 4, CON_OBC (EXAMPLE)-J3 5, CON_PCDU (EXAMPLE)-J1 4, Budget "
    )


# ---- the independent check --------------------------------------------------------------------


@pytest.mark.parametrize("yml", [LINK, SPLICES], ids=lambda p: p.stem)
def test_the_check_passes_a_plan_as_written(yml: Path, tmp_path: Path) -> None:
    view = load_harness(yml)
    assert verify_plan(write_plan(view, tmp_path / "plan.ods"), view) == []


@pytest.mark.parametrize(
    ("change", "found"),
    [
        (sub(r">HAR-EX-0001<", ">HAR-EX-0002<"), "Cover F5"),
        (sub(r">Designer \(EXAMPLE\)<", ">Someone (EXAMPLE)<"), "Change_Register E5"),
        (sub(r"\[\.R17\]", "[.R18]"), "link N39"),
        (sub(r'office:value="1478"', 'office:value="1500"'), "link T17"),
        (sub(r">Power and data<", ">Data<"), "CON_PCDU (EXAMPLE)-J1 B3"),
        (sub(r"ISNUMBER\(SEARCH\(\[\.\$I\$3\]", "ISNUMBER(FIND([.$I$3]"), "link I"),
    ],
    ids=["cover", "register", "formula", "value", "con-sheet", "format"],
)
def test_the_check_finds_a_change_on_a_new_sheet(
    link: HarnessView, tmp_path: Path, change: object, found: str
) -> None:
    path = write_plan(link, tmp_path / "plan.ods")
    rewrite(path, "content.xml", change)  # type: ignore[arg-type]
    problems = verify_plan(path, link)
    assert any(p.startswith(found) for p in problems), problems


# ---- the writer: formulas, cells that span columns, runs of empty cells -----------------------


def test_a_formula_cell_keeps_its_value_and_spans() -> None:
    from hds.ods.odf import Cell, Sheet, Workbook, write_ods

    sheet = Sheet(
        "S",
        rows=(
            (Cell(2), Cell(3), Cell(5, formula="[.A1]+[.B1]")),
            (Cell("wide", span=3), None, None, None, None, None, Cell("x")),
            (Cell("", formula='IF(1;"";"")'),),
        ),
    )
    data = write_ods(Workbook("t", (sheet,)))
    c = cells_of(data, "S")
    assert c["C1"] == ("5", "[.A1]+[.B1]")
    assert c["A2"] == ("wide", "")
    assert c["G2"] == ("x", "")  # after the covered cells and a run of empty cells
    assert c["A3"] == ("", 'IF(1;"";"")')
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        content = z.read("content.xml").decode("utf-8")
    assert 'table:formula="of:=[.A1]+[.B1]" office:value-type="float" office:value="5"' in content
    assert 'table:number-columns-spanned="3"' in content
    assert content.count("<table:covered-table-cell/>") == 2
    assert 'table:number-columns-repeated="3"' in content
    assert sheets_of(data)["S"][1] == ["wide", "", "", "", "", "", "x"]


def test_the_writer_refuses_a_cell_under_a_span() -> None:
    from hds.ods.odf import Cell, Sheet, Workbook, write_ods

    sheet = Sheet("S", rows=((Cell("wide", span=2), Cell("hidden")),))
    with pytest.raises(ValueError):
        write_ods(Workbook("t", (sheet,)))


def test_a_solder_joint_is_one_node_as_a_splice(tmp_path: Path) -> None:
    yml = tmp_path / "joint.yml"
    yml.write_text(
        "connectors:\n"
        "  P1: {pins: [1], pinlabels: [+28V]}\n"
        "  P2: {pins: [1], pinlabels: [+28V]}\n"
        "  P3: {pins: [1], pinlabels: [+28V]}\n"
        "  JT1: {pins: [1, 2, 3]}\n"
        "cables:\n"
        "  W1: {wirecount: 1, colors: [RD]}\n"
        "  W2: {wirecount: 1, colors: [RD]}\n"
        "  W3: {wirecount: 1, colors: [RD]}\n"
        "connections:\n"
        "  - [{P1: [1]}, {W1: [1]}, {JT1: [1]}]\n"
        "  - [{JT1: [2]}, {W2: [1]}, {P2: [1]}]\n"
        "  - [{JT1: [3]}, {W3: [1]}, {P3: [1]}]\n",
        encoding="utf-8",
    )
    (tmp_path / "joint.meta.yaml").write_text(
        "connectors:\n"
        "  JT1: {joint: true}\n"
        "  P1: {mates_device: PCDU (EXAMPLE), mates_connector: J1}\n"
        "  P2: {mates_device: OBC (EXAMPLE), mates_connector: J2}\n"
        "  P3: {mates_device: RIU (EXAMPLE), mates_connector: J3}\n",
        encoding="utf-8",
    )
    view = load_harness(yml)
    assert next(c for c in view.connectors() if c.id == "JT1").is_splice
    data = plan_bytes(view)
    names = list(sheets_of(data))
    assert names[2] == "joint"
    assert [n for n in names if n.startswith("CON_")] == [
        "CON_OBC (EXAMPLE)-J2",
        "CON_PCDU (EXAMPLE)-J1",
        "CON_RIU (EXAMPLE)-J3",
    ]  # no CON_ sheet for the joint
    c = cells_of(data, "joint")
    assert text(c, "H8").endswith(": P2 + P3 <–> P1")  # the connector names (TPL-27)
    assert verify_plan(write_plan(view, tmp_path / "joint.ods"), view) == []
