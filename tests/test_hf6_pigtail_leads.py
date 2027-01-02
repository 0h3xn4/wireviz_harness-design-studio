# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Spliced pigtail leads on the bench sheets (HF6-01, R-HF-90 to R-HF-92): the colour of each
factory lead that the bench splices to a harness wire is on Production and Cut list (column
Pigtail lead after Colour name, only when a connector has spliced leads), on the PDF for print (a
table after the BOM), and the splices are a Workmanship process `pigtail_splice` with its
location `to fill in`. The independent check of the plan works the same cells out again. All
names are EXAMPLE names."""

from __future__ import annotations

import io
import json
import re
import zlib
from pathlib import Path

import pytest
from PIL import Image
from test_ods_verify import rewrite, sub
from test_pigtail_splice import HARNESS, NOT_SPLICED, SPLICED, TYPES
from test_plan53 import cells_of, text

from hds.adapter import load_harness
from hds.harness_pdf import LEADS_HEAD, sheet_pdf
from hds.ods import verify_plan, write_plan
from hds.ods.plan import lead_rows
from hds.print_sheet import TitleFrame

WORKMANSHIP = {
    "placeholder": False,
    "references": {"crimp": "WI-EX-01 (EXAMPLE)", "splice": "WI-EX-07 splicing (EXAMPLE)"},
}


@pytest.fixture
def harness(tmp_path: Path) -> Path:
    yml = tmp_path / "W9.yml"
    yml.write_text(HARNESS, encoding="utf-8")
    (tmp_path / "W9.meta.yaml").write_text(SPLICED, encoding="utf-8")
    cfg = tmp_path / "config"
    cfg.mkdir()
    (cfg / "types.json").write_text(json.dumps(TYPES), encoding="utf-8")
    (cfg / "workmanship.json").write_text(json.dumps(WORKMANSHIP), encoding="utf-8")
    return yml


def _plan(yml: Path, tmp_path: Path) -> tuple[Path, object]:
    view = load_harness(yml, None, yml.parent / "config")
    return write_plan(view, tmp_path / "W9.ods"), view


def _row(cells: dict[str, tuple[str, str]], first: str, col_text: str) -> int:
    """The row number whose column `first` reads `col_text`... (the first such row)."""
    rows = sorted({int(k.lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ")) for k in cells})
    return next(r for r in rows if text(cells, f"{first}{r}") == col_text)


# ---- R-HF-90: Production and Cut list ------------------------------------------------------------
def test_production_names_the_lead_colour_of_a_spliced_end(harness: Path, tmp_path: Path) -> None:
    out, view = _plan(harness, tmp_path)
    assert verify_plan(out, view) == []  # type: ignore[arg-type]
    c = cells_of(out.read_bytes(), "Production")
    head = _row(c, "A", "Pin")
    assert [text(c, f"{x}{head}") for x in "FGHI"] == [
        "Colour", "Colour name", "Pigtail lead", "Gauge",
    ]  # fmt: skip
    # J1 block: pin 2 has the red harness wire W1:2, the MIL-STD-681 lead of pin 2 is brown
    j1 = _row(c, "A", next(v for k, (v, _f) in c.items() if v.startswith("J1 ·")))
    pin2 = next(r for r in range(j1, j1 + 12) if text(c, f"A{r}") == "2")
    assert [text(c, f"{x}{pin2}") for x in "CFGH"] == ["W1:2", "RD", "red", "Brown (BN)"]
    # EX-REV gives J2 no pin 4: the lead reads to fill in
    j2 = _row(c, "A", next(v for k, (v, _f) in c.items() if v.startswith("J2 ·")))
    pin4 = next(r for r in range(j2, j2 + 12) if text(c, f"A{r}") == "4")
    assert text(c, f"H{pin4}") == "to fill in"
    # an end that is not spliced (P3) has an empty lead cell
    p3 = _row(c, "A", next(v for k, (v, _f) in c.items() if v.startswith("P3 ·")))
    pin_a = next(r for r in range(p3, p3 + 5) if text(c, f"A{r}") == "A")
    assert text(c, f"H{pin_a}") == ""
    # the search box of Label moved with its column
    label_col = next(k for k, (v, _f) in c.items() if v == "Label" and k.endswith(str(head)))
    assert text(c, label_col) == "Label"


def test_cut_list_names_the_leads_of_the_spliced_ends(harness: Path, tmp_path: Path) -> None:
    out, view = _plan(harness, tmp_path)
    c = cells_of(out.read_bytes(), "Cut list")
    head = _row(c, "A", "Wire")
    assert [text(c, f"{x}{head}") for x in "CDEF"] == [
        "Colour", "Colour name", "Pigtail lead", "Gauge",
    ]  # fmt: skip
    w12 = _row(c, "A", "W1:2")
    assert text(c, f"E{w12}") == "J1.2: Brown (BN); J2.2: Red (RD)"
    w21 = _row(c, "A", "W2:1")
    assert text(c, f"E{w21}") == "J1.9: Grey (GY)"


def test_without_a_spliced_lead_the_sheets_keep_their_columns(
    harness: Path, tmp_path: Path
) -> None:
    (harness.parent / "W9.meta.yaml").write_text(NOT_SPLICED, encoding="utf-8")
    out, view = _plan(harness, tmp_path)
    assert verify_plan(out, view) == []  # type: ignore[arg-type]
    for sheet in ("Production", "Cut list"):
        assert "Pigtail lead" not in {v for v, _f in cells_of(out.read_bytes(), sheet).values()}
    assert lead_rows(view) == []  # type: ignore[arg-type]


def test_the_check_of_the_plan_finds_a_wrong_lead_on_production(
    harness: Path, tmp_path: Path
) -> None:
    out, view = _plan(harness, tmp_path)
    rewrite(out, "content.xml", sub(r">J1\.2: Brown \(BN\)", ">J1.2: Red (RD)"))
    assert any(p.startswith("Cut list ") for p in verify_plan(out, view))  # type: ignore[arg-type]


# ---- R-HF-91: the PDF for print ------------------------------------------------------------------
def test_lead_rows_name_connector_pin_lead_and_harness_wire(harness: Path) -> None:
    view = load_harness(harness, None, harness.parent / "config")
    rows = lead_rows(view)
    assert ("J1", "2", "Brown (BN)", "W1:2", "Red (RD)") in rows
    assert ("J2", "4", "to fill in", "W1:4", "Yellow (YE)") in rows
    assert all(r[0] in {"J1", "J2"} for r in rows)  # P3 has no pigtail


def test_the_pdf_for_print_has_a_table_of_the_spliced_leads() -> None:
    img = Image.new("RGB", (400, 200), "white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    frame = TitleFrame(title="EXAMPLE", name="W9.yml", company="", cells=(), logo=None)
    leads = [("J1", "2", "Brown (BN)", "W1:2", "Red (RD)")]
    bom = [["Id", "Description"], ["1", "EXAMPLE wire"]]
    plain, _t, _m = sheet_pdf(buf.getvalue(), bom, frame)
    data, texts, _m = sheet_pdf(buf.getvalue(), bom, frame, leads=leads)
    assert len(texts) == 1  # the picture with its short BOM and the leads under it (VIS5-04)
    words = _pdf_words(data)
    assert LEADS_HEAD[0].split()[0] in words and "Brown (BN)" in words
    assert "Brown" not in _pdf_words(plain)


def _pdf_words(data: bytes) -> str:
    """The text of the content streams of a PDF (deflated or plain)."""
    out = []
    for part in data.split(b"stream")[1::2]:
        body = part.strip(b"\r\n").removesuffix(b"end")
        try:
            content = zlib.decompress(body).decode("latin-1")
        except zlib.error:
            content = body.decode("latin-1")
        # the text that `Tj` shows: code points in hex for the embedded fonts (VAL2-04)
        out += [
            bytes.fromhex(t).decode("utf-16-be") for t in re.findall(r"<([0-9A-F]*)> Tj", content)
        ]
    return " ".join(out)


# ---- R-HF-92: Workmanship ------------------------------------------------------------------------
def test_workmanship_lists_the_pigtail_splices_with_an_open_location(
    harness: Path, tmp_path: Path
) -> None:
    out, view = _plan(harness, tmp_path)
    assert verify_plan(out, view) == []  # type: ignore[arg-type]
    c = cells_of(out.read_bytes(), "Workmanship")
    row = _row(c, "B", "pigtail_splice")
    assert [text(c, f"{x}{row}") for x in "ABCD"] == [
        "J1, J2", "pigtail_splice", "WI-EX-07 splicing (EXAMPLE)", "to fill in",
    ]  # fmt: skip


def test_a_pigtail_splice_reference_of_its_own_comes_first(harness: Path, tmp_path: Path) -> None:
    refs = {**WORKMANSHIP["references"], "pigtail_splice": "WI-EX-09 leads (EXAMPLE)"}  # type: ignore[dict-item]
    (harness.parent / "config" / "workmanship.json").write_text(
        json.dumps({"placeholder": False, "references": refs}), encoding="utf-8"
    )
    out, view = _plan(harness, tmp_path)
    assert verify_plan(out, view) == []  # type: ignore[arg-type]
    c = cells_of(out.read_bytes(), "Workmanship")
    assert text(c, f"C{_row(c, 'B', 'pigtail_splice')}") == "WI-EX-09 leads (EXAMPLE)"
    (harness.parent / "W9.meta.yaml").write_text(NOT_SPLICED, encoding="utf-8")
    out, view = _plan(harness, tmp_path)
    c = cells_of(out.read_bytes(), "Workmanship")
    # the tool knows the process: without a spliced connector it has no row
    assert "pigtail_splice" not in {v for v, _f in c.values()}
