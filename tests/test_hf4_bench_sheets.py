# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""HF4 batch H1: a filled-in bench sheet (*Mate*, *Chain test*) is never replaced without a word
(HF4-01), and a `mates_device` that is no block of the diagram is named (HF4-20).

`wires --project --export` and `--mate --export` refuse (code 1) over a file whose bench sheets
hold written rows; `--force` keeps the old file as `<stem>.results-<date>`. The project report
does the same (`write_report(force=...)`)."""

from __future__ import annotations

import re
import shutil
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from hds.cli import main
from hds.connection_list import load_views
from hds.example_copy import EXAMPLES
from hds.mate_sheet import (
    BenchRecordsError,
    bench_records,
    keep_bench_records,
    unknown_mates,
)
from hds.project_report import read_report, write_report

FLATSAT = EXAMPLES / "flatsat"
INLINE = Path(__file__).parent / "fixtures" / "inline"


def _q(prefix: str, name: str) -> str:
    ns = {
        "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
        "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
        "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    }
    return f"{{{ns[prefix]}}}{name}"


def fill(path: Path, sheet: str, heading: str, text: str, row: int = 0) -> None:
    """Do what a person does in LibreOffice: write `text` in the column `heading` of body row
    `row` (0 = the first row under the headings) of `sheet`."""
    with zipfile.ZipFile(path) as z:
        items = [(i, z.read(i.filename)) for i in z.infolist()]
    xml = dict((i.filename, d) for i, d in items)["content.xml"].decode("utf-8")
    for prefix, uri in re.findall(r'xmlns:([\w-]+)="([^"]+)"', xml):
        ET.register_namespace(prefix, uri)
    root = ET.fromstring(xml)
    table = next(t for t in root.iter(_q("table", "table")) if t.get(_q("table", "name")) == sheet)
    rows = list(table.iter(_q("table", "table-row")))

    def cells(r: ET.Element) -> list[ET.Element]:
        for c in list(r):
            n = int(c.get(_q("table", "number-columns-repeated"), "1"))
            if c.tag == _q("table", "table-cell") and n > 1:  # split a repeated cell
                c.attrib.pop(_q("table", "number-columns-repeated"))
                at = list(r).index(c)
                for k in range(n - 1):
                    r.insert(at + 1 + k, ET.Element(c.tag, dict(c.attrib)))
        return [c for c in r if c.tag == _q("table", "table-cell")]

    texts = [["".join(c.itertext()) for c in cells(r)] for r in rows]
    head = next(k for k, t in enumerate(texts) if heading in t)
    col = texts[head].index(heading)
    body = rows[head + 1 + row]
    while len(cells(body)) <= col:  # empty cells at the end of a row may not be written
        ET.SubElement(body, _q("table", "table-cell"))
    cell = cells(body)[col]
    for child in list(cell):
        cell.remove(child)
    cell.set(_q("office", "value-type"), "string")
    ET.SubElement(cell, _q("text", "p")).text = text
    new = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    with zipfile.ZipFile(path, "w") as z:
        for info, data in items:
            z.writestr(info, new if info.filename == "content.xml" else data)


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    root = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, root)
    return root


# ---- HF4-01: the Mate sheet of one unit ---------------------------------------------------------
def test_mate_export_refuses_over_a_filled_in_mate_sheet(
    flatsat: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "pcdu_mate.ods"
    args = ["wires", "--project", str(flatsat), "--mate", "PCDU", "--export", str(out)]
    assert main(args) == 0
    assert bench_records(out) == 0
    fill(out, "Mate", "Measured", "27.9 V")
    assert bench_records(out) == 1
    before = out.read_bytes()
    capsys.readouterr()
    assert main(args) == 1
    err = capsys.readouterr().err
    assert "holds 1 filled-in bench row" in err and "nothing written" in err
    assert "--force" in err and "pcdu_mate.results-" in err
    assert out.read_bytes() == before
    assert not list(tmp_path.glob("pcdu_mate.results-*"))


def test_mate_export_force_keeps_a_dated_copy(
    flatsat: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "pcdu_mate.ods"
    args = ["wires", "--project", str(flatsat), "--mate", "PCDU", "--export", str(out)]
    assert main(args) == 0
    fill(out, "Mate", "Expected", "28 V +- 1 V")
    fill(out, "Mate", "Checked by", "AB", row=1)
    before = out.read_bytes()
    capsys.readouterr()
    assert main([*args, "--force"]) == 0
    copies = list(tmp_path.glob("pcdu_mate.results-*.ods"))
    assert len(copies) == 1 and copies[0].read_bytes() == before
    assert f"kept a copy of the old file as {copies[0]}" in capsys.readouterr().out
    assert bench_records(out) == 0


def test_mate_tsv_with_a_written_row_is_kept_too(flatsat: Path, tmp_path: Path) -> None:
    out = tmp_path / "pcdu.tsv"
    args = ["wires", "--project", str(flatsat), "--mate", "PCDU", "--export", str(out)]
    assert main(args) == 0
    lines = out.read_text(encoding="utf-8").splitlines()
    cells = lines[1].split("\t")
    cells[11] = "0.0 V"  # Measured
    lines[1] = "\t".join(cells)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert bench_records(out) == 1
    assert main(args) == 1
    assert main([*args, "--force"]) == 0
    assert len(list(tmp_path.glob("pcdu.results-*.tsv"))) == 1


# ---- HF4-01: the project .ods (Mate and Chain test) ---------------------------------------------
def test_project_export_refuses_over_a_filled_in_chain_test(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "inline"
    shutil.copytree(INLINE, folder)
    out = tmp_path / "project.ods"
    args = ["wires", "--project", str(folder), "--export", str(out)]
    assert main(args) == 0
    fill(out, "Chain test", "Result", "PASS 0.2 Ohm")
    assert bench_records(out) == 1
    before = out.read_bytes()
    capsys.readouterr()
    assert main(args) == 1
    assert "holds 1 filled-in bench row" in capsys.readouterr().err
    assert out.read_bytes() == before
    assert main([*args, "--force"]) == 0
    assert len(list(tmp_path.glob("project.results-*.ods"))) == 1


def test_project_tsv_is_the_connection_list_and_has_no_guard(flatsat: Path, tmp_path: Path) -> None:
    out = tmp_path / "list.tsv"
    args = ["wires", "--project", str(flatsat), "--export", str(out)]
    assert main(args) == 0
    assert main(args) == 0  # no bench cells in a connection list


# ---- HF4-01: the project report -----------------------------------------------------------------
def test_project_report_is_not_written_over_filled_in_bench_rows(
    flatsat: Path, tmp_path: Path
) -> None:
    out = tmp_path / "report.ods"
    report = read_report(flatsat)
    write_report(report, out)
    fill(out, "Mate", "Mated on", "2026-12-18")
    before = out.read_bytes()
    with pytest.raises(BenchRecordsError) as info:
        write_report(report, out)
    assert info.value.count == 1 and info.value.copy.name.startswith("report.results-")
    assert out.read_bytes() == before
    write_report(report, out, force=True)
    copies = list(tmp_path.glob("report.results-*.ods"))
    assert len(copies) == 1 and copies[0].read_bytes() == before


def test_keep_bench_records_keeps_an_unreadable_file(tmp_path: Path) -> None:
    out = tmp_path / "x.ods"
    out.write_bytes(b"not a zip")
    assert bench_records(out) is None
    kept = keep_bench_records(out)
    assert kept is not None and kept.read_bytes() == b"not a zip"
    assert keep_bench_records(tmp_path / "none.ods") is None


# ---- HF4-20: a mates_device that is no block ----------------------------------------------------
def _mistype(flatsat: Path) -> None:
    side = flatsat / "W103.meta.yaml"
    text = side.read_text(encoding="utf-8")
    assert "mates_device: PCDU" in text
    side.write_text(text.replace("mates_device: PCDU", "mates_device: PDCU", 1), encoding="utf-8")


def test_mate_names_a_connector_whose_device_is_no_block(
    flatsat: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert unknown_mates(flatsat, load_views(flatsat)) == []
    _mistype(flatsat)
    lines = unknown_mates(flatsat, load_views(flatsat))
    assert len(lines) == 1
    assert lines[0].startswith("not on a Mate sheet: W103.yml ")
    assert "mates PDCU, which is no block of the block diagram" in lines[0]
    capsys.readouterr()
    main(["wires", "--project", str(flatsat), "--mate", "PCDU"])
    assert "not on a Mate sheet: W103.yml" in capsys.readouterr().err


def test_project_report_names_the_mistyped_device(flatsat: Path) -> None:
    _mistype(flatsat)
    lines = read_report(flatsat).lines()
    assert any(part == "Mate" and "mates PDCU" in text for part, text in lines)


def test_no_diagram_no_line(tmp_path: Path) -> None:
    folder = tmp_path / "inline"
    shutil.copytree(INLINE, folder)
    (folder / "system.blocks.yaml").unlink()
    assert unknown_mates(folder, load_views(folder)) == []
