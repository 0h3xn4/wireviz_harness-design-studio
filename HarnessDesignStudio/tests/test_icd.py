# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
# mypy: disable-error-code="no-untyped-def"
"""The interface control document (`core/outputs/icd.py`, 5.3.0): its sections, its open items, that
it invents no value, the command `icd`, `export --icd` with `verify --outputs`, and the scripting
interface."""

import json
import shutil
from pathlib import Path

import pytest

from harness_design_studio import api
from harness_design_studio.cli.jsonout import SHAPES
from harness_design_studio.cli.main import main
from harness_design_studio.core.io.loader import load_project
from harness_design_studio.core.model import Project, evolve
from harness_design_studio.core.outputs import icd
from harness_design_studio.core.outputs import verify_icd as vi
from harness_design_studio.core.outputs.build import build_outputs, icd_exported
from harness_design_studio.core.outputs.icd import (
    TBD,
    IcdOptions,
    icd_document,
    icd_pdf,
    pin_ranges,
)
from harness_design_studio.core.outputs.stamp import stamp_of
from harness_design_studio.core.outputs.tables import data_num
from harness_design_studio.core.outputs.verify import read_folder, verify_outputs
from harness_design_studio.core.outputs.verify_icd import check_icd as icd_check
from harness_design_studio.core.outputs.verify_icd import pdf_problems
from harness_design_studio.resources import examples_path
from tests.pdf_support import outline_titles, page_texts

_ROOT = examples_path()
assert _ROOT is not None
EXAMPLES: Path = _ROOT


def example(name: str) -> Project:
    return load_project(EXAMPLES / "projects" / name).project


def copy(name: str, tmp: Path) -> Path:
    folder = tmp / name
    shutil.copytree(EXAMPLES / "projects" / name, folder)
    return folder


@pytest.fixture(scope="module")
def full() -> tuple[Project, bytes]:
    project = example("full-connectors")
    return project, icd_pdf(project)


def test_the_document_has_every_section(full) -> None:
    project, data = full
    assert pdf_problems(data) == []
    whole = " ".join(page_texts(data))
    for words in (
        "INTERFACE CONTROL DOCUMENT", "Approval", "Prepared", "Checked", "Approved",
        "Document control", "Issue record", "How this document was made", "Contents",
        "Introduction", "Purpose", "Applicable and reference documents", "Terms and abbreviations",
        "Conventions", "System overview", "Block diagram", "Interface summary", "Device interfaces",
        "Interfaces and connections", "Harnesses", "Open items", "Findings of the checks",
        "Annex A", "Interface types", "EXAMPLE data",
    ):  # fmt: skip
        assert words in whole, words
    for uid in project.units:
        assert uid in whole
    for cid in project.connectors:
        assert f"Connector {cid}" in whole, cid
    for iid in project.interfaces:
        assert iid in whole
    assert stamp_of(project).short in whole
    titles = outline_titles(data)
    assert (
        "1  Introduction" in titles
        and "6  Open items" in titles
        and "Annex A  Interface types" in titles
    )


def test_equal_model_and_options_give_equal_bytes(full) -> None:
    project, data = full
    assert icd_pdf(project) == data
    other = icd_pdf(project, options=IcdOptions(number="ICD-EX-001"))
    assert other != data and icd_pdf(project, options=IcdOptions(number="ICD-EX-001")) == other


def test_a_value_the_design_does_not_hold_is_tbd_and_an_open_item() -> None:
    project = example("full-connectors")
    _doc, items = icd_document(project)
    texts = [f"{i.where}: {i.what}" for i in items]
    assert any(t.startswith("Document: The document number is not set") for t in texts)
    # six connectors without levels: one item names them all
    assert any(t.startswith("Device connectors: 54 pins with a signal on 6 connectors have no level") for t in texts), texts  # fmt: skip
    assert [i.number for i in items] == [f"OI-{k:02d}" for k in range(1, len(items) + 1)]
    for item in items:
        assert item.action  # each one says what to do
    # the levels of five connectors given: one item for the sixth
    for cid in ("OBC1-J02", "PCDU1-J01", "PCDU1-J02", "TTC1-J01", "TTC1-J02"):
        con = project.connectors[cid]
        project.connectors[cid] = evolve(con, pins=[evolve(p, level="RS422") for p in con.pins])
    _doc, items = icd_document(project)
    texts = [f"{i.where}: {i.what}" for i in items]
    assert "Connector OBC1-J01: No level on 9 pins with a signal: pins 1 to 9." in texts, texts
    # and the sixth: no level item, and the cells show the levels
    con = project.connectors["OBC1-J01"]
    pins = [evolve(p, level="LVTTL-3V3") for p in con.pins]
    project.connectors["OBC1-J01"] = evolve(
        con, pins=pins, source_doc="ICD-OBC", source_version="Issue 2"
    )
    options = IcdOptions(number="N-1", issue="1", date="2026-11-30")
    _doc, after = icd_document(project, options=options)
    later = [f"{i.where}: {i.what}" for i in after]
    assert not any("No level" in t or "have no level" in t for t in later), later
    assert not any(t.startswith("Document:") for t in later)
    whole = " ".join(page_texts(icd_pdf(project, options=options)))
    assert "LVTTL-3V3" in whole and "ICD-OBC Issue 2" in whole and "RD-1" in whole


def test_no_value_is_invented() -> None:
    """Every level and current of a pin row is the model's, else TBD or a dash."""
    for name in ("full-connectors", "imports-from-files"):
        project = example(name)
        builder = icd._Icd(project, stamp_of(project), IcdOptions())
        for c in project.connectors.values():
            if not c.unit_id:
                continue
            for pin in c.pins:
                row = builder._pin_row(c, pin)
                level, current = row[4], row[5]
                assert level in (pin.level, TBD, icd.NOT_STATED), (c.id, pin.id, level)
                expected = data_num(pin.current_a) if pin.current_a is not None else None
                assert current in (expected, TBD, icd.NOT_STATED), (c.id, pin.id, current)
                if pin.level:
                    assert level == pin.level


def test_the_far_end_follows_the_nets_and_the_connections() -> None:
    project = example("full-connectors")
    builder = icd._Icd(project, stamp_of(project), IcdOptions())
    ends = builder.far[("OBC1-J01", "1")]
    assert [(e.connector, e.pin, e.harness) for e in ends] == [("PCDU1-J01", "1", "W001")]
    linked = example("splice-from-connection")
    data = icd_pdf(linked)
    whole = " ".join(page_texts(data))
    for link in linked.links.values():
        assert f"{link.id}:" in whole and link.a_connector in whole and link.b_connector in whole


def test_many_objects_with_one_gap_make_one_item() -> None:
    project = example("flatsat")
    _doc, items = icd_document(project)
    devices = [i for i in items if i.where == "Devices"]
    assert len(devices) == 1 and "devices are not checked" in devices[0].what
    assert not any(i.where.startswith("Device ") for i in items if "not checked" in i.what)


def test_pin_ranges() -> None:
    assert (
        pin_ranges(["1", "2", "3", "5", "6", "A1", "8", "9", "10"]) == "1 to 3, 5, 6, A1, 8 to 10"
    )


# ---- the command line, the export and the check -------------------------------------------


def test_the_command_writes_the_document(tmp_path: Path, capsys) -> None:
    folder = copy("full-connectors", tmp_path)
    assert main(["icd", str(folder)]) == 0
    assert (folder / "icd.pdf").is_file()
    assert "open item(s)" in capsys.readouterr().out
    out = tmp_path / "given.pdf"
    args = ["icd", str(folder), "-o", str(out), "--number", "ICD-EX-001", "--issue", "2", "--date", "2026-11-30", "--json"]  # fmt: skip
    assert main(args) == 0
    doc = json.loads(capsys.readouterr().out)
    assert tuple(doc) == SHAPES["icd"] and doc["file"] == "given.pdf" and doc["pages"] > 5
    whole = " ".join(page_texts(out.read_bytes()))
    assert "ICD-EX-001" in whole and "Issue 2" in whole and "2026-11-30" in whole
    assert main(["icd", str(folder), "--date", "30.11.2026"]) == 2
    assert main(["icd", str(folder), "-o", str(tmp_path / "x.txt")]) == 2
    assert main(["icd", str(folder), "-o", str(tmp_path / "no" / "x.pdf")]) == 2


def test_export_icd_writes_it_and_verify_checks_it(tmp_path: Path, capsys) -> None:
    folder = copy("full-connectors", tmp_path)
    assert main(["export", str(folder)]) == 0
    assert not (folder / "outputs" / "system" / "icd.pdf").exists()
    assert main(["export", str(folder), "--icd"]) == 0
    written = folder / "outputs" / "system" / "icd.pdf"
    assert written.is_file() and icd_exported(folder / "outputs")
    assert written.read_bytes() == icd_pdf(load_project(folder).project)
    assert main(["verify", str(folder), "--outputs"]) == 0
    capsys.readouterr()
    # a changed file: the structure and the content are checked
    project = load_project(folder).project
    files = read_folder(folder / "outputs")
    files["system/icd.pdf"] = files["system/icd.pdf"].replace(b"/Title (", b"/Title (X", 1)
    codes = {i.code for i in verify_outputs(project, files).issues}
    assert "out_icd" in codes
    files["system/icd.pdf"] = b"%PDF-1.7\nnot a document"
    assert "out_icd" in {i.code for i in verify_outputs(project, files).issues}
    # an export without the option takes it out again
    assert main(["export", str(folder)]) == 0
    assert not written.exists() and not icd_exported(folder / "outputs")


def test_the_default_set_has_no_icd() -> None:
    project = example("first-steps")
    assert "system/icd.pdf" not in build_outputs(project, drawings=False).files
    assert "system/icd.pdf" in build_outputs(project, drawings=False, icd_pdf=True).files


def test_the_scripting_interface(tmp_path: Path) -> None:
    folder = copy("full-connectors", tmp_path)
    result = api.write_icd(folder, tmp_path / "doc.pdf", number="ICD-1", issue="1")
    assert result.file == "doc.pdf" and result.pages > 5 and result.open_items > 0
    assert result.to_dict()["model_hash"] == result.model_hash
    done = api.export(folder, icd=True)
    assert done.written and any(f.path == "system/icd.pdf" for f in done.files)


def test_a_design_without_harnesses_and_one_with_connections() -> None:
    project = example("first-steps")
    _doc, items = icd_document(project)
    assert any("in no harness" in i.what or "No harness carries" in i.what for i in items)
    whole = " ".join(page_texts(icd_pdf(project)))
    assert "Not in a harness" in whole or "none yet" in whole
    linked = example("splice-from-connection")
    whole = " ".join(page_texts(icd_pdf(linked)))
    assert "Connections" in whole and "Interface type" in whole


def test_another_zlib_is_no_change_and_another_text_is() -> None:
    """The check compares what a reader sees: the same streams compressed by another zlib pass,
    a changed word does not."""
    import re
    import zlib

    project = example("full-connectors")
    data = icd_pdf(project)

    def recompress(m: re.Match[bytes]) -> bytes:
        head, raw = m.group(1), m.group(2)
        if b"/FlateDecode" in head and b"/Subtype /Image" not in head:
            raw = zlib.compress(zlib.decompress(raw), 1)
            head = re.sub(rb"/Length \d+", b"/Length %d" % len(raw), head)
        return b"<<" + head + b">>\nstream\n" + raw + b"\nendstream"

    other = re.sub(rb"<<(.*?)>>\nstream\n(.*?)\nendstream", recompress, data, flags=re.S)
    assert other != data

    def codes(pdf: bytes) -> set[str]:
        found: list[str] = []
        icd_check(project, {"system/icd.pdf": pdf}, lambda code, _m, _o: found.append(code))
        return set(found)

    # the offsets moved with the shorter streams: only the content check is asked here
    assert codes(data) == set()
    assert vi._content(other) == vi._content(data)
    assert vi._content(data.replace(b"/Title (", b"/Title (X", 1)) != vi._content(data)
