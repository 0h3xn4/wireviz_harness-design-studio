# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The harness plan writer (`hds.ods.plan` on `hds.ods.odf`): package, sheets, values, print
set-up and search boxes, on the bench fixture and on WireViz examples."""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

import pytest
from defusedxml import ElementTree as SafeET

from hds.adapter import HarnessView, load_harness, view_of
from hds.meta import Meta
from hds.ods import TO_FILL, write_plan
from hds.ods.odf import (
    MIMETYPE,
    Cell,
    Page,
    Sheet,
    Workbook,
    column,
    number,
    parse_range,
    write_ods,
)
from hds.ods.plan import BUDGET_NOTE, CUT_NOTE, LENGTH_NOTE, plan_bytes, print_scale
from wireviz.wv_bom import bom_list

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures"
BENCH = FIX / "bench.yml"
EXAMPLES = [
    BENCH,
    ROOT / "examples" / "ex01.yml",  # a shield with an open end
    ROOT / "examples" / "demo02.yml",
    ROOT / "examples" / "ex13.yml",  # templates, no gauge, no length
    ROOT / "tutorial" / "tutorial08.yml",  # part numbers in the BOM
]
NS = {
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
    "style": "urn:oasis:names:tc:opendocument:xmlns:style:1.0",
    "fo": "urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0",
}
Row = list[str | float]


def _q(p: str, n: str) -> str:
    return f"{{{NS[p]}}}{n}"


def sheets_of(data: bytes) -> dict[str, list[Row]]:
    """The cells of each sheet as the test reads them: text, or a float for a number (a run of
    empty cells written once with a repeat count is read as that many cells)."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        root = SafeET.fromstring(z.read("content.xml"))
    out: dict[str, list[Row]] = {}
    for table in root.iter(_q("table", "table")):
        rows: list[Row] = []
        for row in table.iter(_q("table", "table-row")):
            cells: Row = []
            for cell in row:
                repeat = int(cell.get(_q("table", "number-columns-repeated"), "1"))
                if cell.get(_q("office", "value-type")) == "float":
                    value: str | float = float(cell.get(_q("office", "value")))
                else:
                    value = "\n".join("".join(p.itertext()) for p in cell.findall("text:p", NS))
                cells += [value] * repeat
            while cells and cells[-1] == "":
                cells.pop()
            rows.append(cells)
        out[table.get(_q("table", "name"))] = rows
    return out


def to_fill_count(data: bytes, skip: tuple[str, ...] = ()) -> int:
    """The cells that read `to fill in` and are not formulas (a formula cell copies another
    cell), on each sheet but those of `skip`."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        root = SafeET.fromstring(z.read("content.xml"))
    n = 0
    for table in root.iter(_q("table", "table")):
        if table.get(_q("table", "name")) in skip:
            continue
        for cell in table.iter(_q("table", "table-cell")):
            text = "\n".join("".join(p.itertext()) for p in cell.findall("text:p", NS))
            if text == TO_FILL and not cell.get(_q("table", "formula")):
                n += int(cell.get(_q("table", "number-columns-repeated"), "1"))
    return n


def entry(data: bytes, name: str) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return z.read(name).decode("utf-8")


def row_of(rows: list[Row], *first: str | float) -> Row:
    return next(r for r in rows if r[: len(first)] == list(first))


def rows_of_block(rows: list[Row], cid: str) -> list[Row]:
    """The rows of the block of connector `cid` (after its heading, up to the next heading)."""
    start = next(i for i, r in enumerate(rows) if r and str(r[0]).startswith(cid + " · "))
    out = []
    for r in rows[start + 1 :]:
        if len(r) == 1 and " · " in str(r[0]):
            break
        out.append(r)
    return out


@pytest.fixture(scope="module")
def bench() -> HarnessView:
    return load_harness(BENCH)


@pytest.fixture(scope="module")
def bench_sheets(bench: HarnessView) -> dict[str, list[Row]]:
    return sheets_of(plan_bytes(bench))


# ---- the package ------------------------------------------------------------------------------


@pytest.mark.parametrize("yml", EXAMPLES, ids=lambda p: p.stem)
def test_two_writes_are_byte_identical(yml: Path, tmp_path: Path) -> None:
    a = write_plan(load_harness(yml), tmp_path / "a" / "plan.ods")
    b = write_plan(load_harness(yml), tmp_path / "b.ods")
    assert a == tmp_path / "a" / "plan.ods" and a.is_file()
    assert a.read_bytes() == b.read_bytes()
    assert not list(tmp_path.rglob("*.tmp"))


def test_the_package_starts_with_the_stored_mimetype(bench: HarnessView) -> None:
    data = plan_bytes(bench)
    assert data[30:38] == b"mimetype" and data[38 : 38 + len(MIMETYPE)] == MIMETYPE.encode()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        infos = z.infolist()
    assert [i.filename for i in infos] == [
        "mimetype",
        "META-INF/manifest.xml",
        "meta.xml",
        "styles.xml",
        "content.xml",
    ]
    assert all(i.compress_type == zipfile.ZIP_STORED for i in infos)
    assert all(i.date_time == (1980, 1, 1, 0, 0, 0) for i in infos)
    meta = entry(data, "meta.xml")
    assert "<dc:title>bench harness plan</dc:title>" in meta and "date" not in meta


def test_the_sheets_in_their_order(bench_sheets: dict[str, list[Row]]) -> None:
    assert list(bench_sheets) == [
        "Cover", "Change_Register", "bench", "Notes", "CON_OBC (EXAMPLE)-J5",
        "Start here", "Production", "Pin matrix", "Cut list", "BOM", "Budget", "Pinout", "Labels",
        "Test", "Review", "Provenance",
    ]  # fmt: skip
    for name, rows in list(bench_sheets.items())[5:]:
        noted = name in ("Production", "Pin matrix", "Cut list", "Budget")
        assert rows[0] == [f"bench · {name}"]
        assert rows[2 if noted else 1] == ([] if name == "Start here" else ["Search:"])
        if name == "Budget":
            assert rows[1] == [BUDGET_NOTE] and "Mass [g]" in rows[3]
        elif noted:
            note = CUT_NOTE if name == "Cut list" else LENGTH_NOTE
            assert rows[1] == [note] and "Length [mm] (end to end)" in rows[3]


# ---- Production -------------------------------------------------------------------------------


def test_production_lists_both_ends_of_every_wire(
    bench: HarnessView, bench_sheets: dict[str, list[Row]]
) -> None:
    rows = bench_sheets["Production"]
    assert rows[3][:4] == ["Pin", "Signal", "Wire", "Goes to"] and rows[3][-1] == "Done"
    wire_cells = [r[2] for r in rows[4:] if len(r) > 2]
    for w in bench.wires():
        assert wire_cells.count(w.id) == 2, w.id
    heads = [str(r[0]) for r in rows[4:] if len(r) == 1]
    assert [h.split(" · ")[0] for h in heads] == ["J1", "J2", "S1"]  # the splice last


def test_production_values_and_to_fill_in(bench_sheets: dict[str, list[Row]]) -> None:
    j1 = rows_of_block(bench_sheets["Production"], "J1")
    assert j1[0] == [
        "1", "+28V", "W1:1", "J2.1", "WIRE-EX-01", "RD", "red", "0.5 mm²", 1200.0, "rear",
        TO_FILL, "W1-1", "no shield", "no shield", TO_FILL,
    ]  # fmt: skip  # the strip length: to fill in; Done: empty
    c1 = row_of(j1, "3")
    assert c1[4] == TO_FILL and c1[11] == TO_FILL  # no part, no label in the sidecar
    assert c1[12:14] == [TO_FILL, TO_FILL]  # a shielded cable without shield ends
    j2 = rows_of_block(bench_sheets["Production"], "J2")
    assert row_of(j2, "1")[9:11] == [TO_FILL, "rear"]  # the length reference of each end
    assert row_of(j2, "5")[3] == "S1.1 (splice)"
    head = next(str(r[0]) for r in bench_sheets["Production"] if str(r[0]).startswith("J2 · "))
    assert "part: to fill in" in head and "length to: to fill in" in head


def test_spare_runs_no_wire_and_shield_ends_from_the_sidecar() -> None:
    data = {
        "connectors": {
            "X1": {"pins": [1, 2, 3, 4, 5, 6], "pinlabels": ["A", "", "", "", "E", "SH"]},
            "X2": {"pincount": 2},
        },
        "cables": {"C1": {"wirecount": 1, "colors": ["RD"], "shield": True, "length": 2}},
        "connections": [
            [{"X1": [1]}, {"C1": [1]}, {"X2": [1]}],
            [{"X1": [6]}, {"C1": ["s"]}],
        ],
    }
    meta = Meta.from_dict(
        {"wires": {"C1": {"s": {"shield_end_a": "grounded", "shield_pin_a": "6"}}}}
    )
    rows = rows_of_block(sheets_of(plan_bytes(view_of(data, meta)))["Production"], "X1")
    assert [r[:3] for r in rows] == [
        ["1", "A", "C1:1"],
        ["2 to 4", "", "not connected"],
        ["5", "E", "not connected"],
        ["6", "SH", "C1:s"],
    ]
    assert rows[0][12:14] == ["grounded (pin 6)", TO_FILL]
    shield = rows[3]
    assert shield[3] == "open end" and shield[10] == "open end"
    assert shield[5] == TO_FILL and shield[6] == "" and shield[7] == TO_FILL  # no colour, gauge


def test_a_missing_length_and_gauge_read_to_fill_in() -> None:
    rows = sheets_of(plan_bytes(load_harness(ROOT / "examples" / "ex13.yml")))["Production"]
    wire = next(r for r in rows if len(r) > 2 and r[2] == "C1:1")
    assert wire[7:10] == [TO_FILL, TO_FILL, TO_FILL]


# ---- BOM, Pinout, Test --------------------------------------------------------------------------


def test_bom_is_the_wireviz_bom() -> None:
    view = load_harness(ROOT / "tutorial" / "tutorial08.yml")
    rows = sheets_of(plan_bytes(view))["BOM"]
    table = bom_list(view.harness.bom())
    assert rows[2] == table[0]
    assert len(rows) == 3 + len(table) - 1
    for got, want, e in zip(rows[3:], table[1:], view.harness.bom(), strict=True):
        assert got[0] == float(e["id"]) and got[2] == float(e["qty"])
        assert got[1] == want[1] and got[3:5] == want[3:5]
        assert got[5:] == [w or TO_FILL for w in want[5:]]
    assert any(TO_FILL in r for r in rows[3:])  # an empty part column


def test_pinout_rows_from_the_sidecar(bench_sheets: dict[str, list[Row]]) -> None:
    rows = bench_sheets["Pinout"]
    assert rows[2] == [
        "Pin", "Signal", "Direction", "Level", "Current [A]", "Role", "Termination",
        "Contact part", "Crimp tool", "Function", "Wires",
    ]  # fmt: skip
    j1 = rows_of_block(rows, "J1")
    assert j1[0] == [
        "1", "+28V", "out", "28V", 1.0, "power", "crimp", TO_FILL, TO_FILL, TO_FILL, "W1:1",
    ]  # fmt: skip
    assert j1[2][2:10] == [TO_FILL] * 8
    assert not any(str(r[0]).startswith("S1 · ") for r in rows)  # no splice on the Pinout


def test_the_test_sheet_tests_each_net_and_names_an_open_end() -> None:
    view = load_harness(ROOT / "examples" / "ex01.yml")
    rows = sheets_of(plan_bytes(view))["Test"][3:]
    assert len(rows) == 4 + 1 + 4  # a continuity test per net, the open shield, isolation
    shield = row_of(rows, 2.0, "N1", "W1:s")
    assert shield[3:] == ["X1.1", "open end", "GND", "no continuity test (open end)"]
    assert row_of(rows, 1.0)[6] == "continuity"
    assert [r[6] for r in rows[5:]] == ["isolation"] * 4


# ---- print set-up and search boxes --------------------------------------------------------------


def test_print_set_up_a4_landscape_fixed_scale_repeated_headings(bench: HarnessView) -> None:
    data = plan_bytes(bench)
    styles = entry(data, "styles.xml")
    layouts = re.findall(r"<style:page-layout-properties [^>]*/>", styles)
    portrait = 'fo:page-width="210mm" fo:page-height="297mm" style:print-orientation="portrait"'
    landscape = 'fo:page-width="297mm" fo:page-height="210mm" style:print-orientation="landscape"'
    # the harness sheet on A3 landscape (VIS10-20: on A4 it printed at about 5 pt)
    a3 = 'fo:page-width="420mm" fo:page-height="297mm" style:print-orientation="landscape"'
    assert layouts and all(
        (landscape in x or portrait in x or a3 in x)
        and re.search(r'style:scale-to="\d+%"', x)
        and "scale-to-pages" not in x
        for x in layouts
    )
    content = entry(data, "content.xml")
    # Cover, Notes and the CON_ sheets print portrait; Change_Register and the others landscape
    tables = re.findall(r'<table:table table:name="([^"]+)" table:style-name="(ta\d+)"', content)
    masters = dict(
        re.findall(
            r'style:name="(ta\d+)" style:family="table" style:master-page-name="(mp\d+)"', content
        )
    )
    pages = dict(
        re.findall(
            r'style:master-page style:name="(mp\d+)" style:page-layout-name="(pm\d+)"', styles
        )
    )
    props = dict(
        re.findall(
            r'style:page-layout style:name="(pm\d+)"><style:page-layout-properties ([^>]*)/>',
            styles,
        )
    )
    upright = {n for n, ta in tables if portrait in props[pages[masters[ta]]]}
    assert upright == {"Cover", "Notes", "CON_OBC (EXAMPLE)-J5"}
    large = {n for n, ta in tables if a3 in props[pages[masters[ta]]]}
    assert large == {bench.name}
    assert content.count("<table:table-header-rows>") == 12  # the work sheets and the harness
    assert 'table:print-ranges="Production.A1:Production.P' in content


def test_the_scale_fits_the_columns_on_one_page() -> None:
    assert print_scale([100, 100]) == 100
    assert print_scale([276, 276]) == 50
    assert print_scale([10_000]) == 10
    data = plan_bytes(load_harness(ROOT / "tutorial" / "tutorial08.yml"))  # a wide BOM
    # its columns grow to their longest word, so that none breaks on paper (CHK-C01)
    # the sheet Review is the widest: 82 % since the rule ID part-number-unapproved (entry 3)
    assert 'style:scale-to="82%"' in entry(data, "styles.xml")


def test_search_boxes_and_calculation_settings(bench: HarnessView) -> None:
    content = entry(plan_bytes(bench), "content.xml")
    assert (
        '<table:calculation-settings table:use-regular-expressions="false" '
        'table:use-wildcards="false"/>'
    ) in content
    formula = "is-true-formula(AND([.$B$2]&lt;&gt;&quot;&quot;;ISNUMBER(SEARCH([.$B$2];[.B4]))))"
    assert formula in content and 'style:base-cell-address="Pinout.B4"' in content
    noted = "is-true-formula(AND([.$B$3]&lt;&gt;&quot;&quot;;ISNUMBER(SEARCH([.$B$3];[.B5]))))"
    assert noted in content  # below the length note, one row lower
    assert 'style:base-cell-address="Production.B5"' in content
    assert content.count("ISNUMBER(SEARCH(") >= 4 + 2 + 3 + 2  # one per searched column


# ---- the ODF writer -------------------------------------------------------------------------


def test_numbers_columns_and_ranges() -> None:
    assert [number(v) for v in (12, 12.5, 1e-4, 1e16, -0.0)] == [
        "12", "12.5", "0.0001", "10000000000000000", "0",
    ]  # fmt: skip
    assert [column(c) for c in (0, 25, 26, 701)] == ["A", "Z", "AA", "ZZ"]
    assert parse_range("B4:C9") == ((3, 1), (8, 2))
    for bad in (float("nan"), True):
        with pytest.raises(ValueError):
            number(bad)
    with pytest.raises(ValueError):
        parse_range("C9:B4")


@pytest.mark.parametrize(
    "book",
    [
        Workbook("t", ()),
        Workbook("t", (Sheet("a/b"),)),
        Workbook("t", (Sheet("A"), Sheet("A"))),
        Workbook("t", (Sheet("A", page=Page(scale=5)),)),
        Workbook("t", (Sheet("A", page=Page(paper="Letter")),)),
        Workbook("t", (Sheet("A", rows=((Cell(1),),), repeat_rows=(0, 3)),)),
    ],
)
def test_the_writer_refuses_a_bad_model(book: Workbook) -> None:
    with pytest.raises(ValueError):
        write_ods(book)


def test_text_keeps_its_spaces_and_drops_illegal_characters() -> None:
    data = write_ods(Workbook("t", (Sheet("A", rows=((Cell("  a  b\x01<&>"),),)),)))
    assert '<text:p><text:s text:c="2"/>a <text:s/>b&lt;&amp;&gt;</text:p>' in entry(
        data, "content.xml"
    )
