# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 7, batch L6.

HF7-09: the own rows of a harness in the trace matrix take the worst state of the planned links
the harness builds, so a harness that lacks a line of its interface is not *done* (decision D10).

HF7-26: a block renamed between the baseline and now is one change "renamed: TRX → TRX-A", not one
removed and one added block (decision D12).

HF7-27: the command line `blocks import-list --carry-renames` names the `.bak` files as the way
back, not an Undo that it has not.

HF7-28: the block diagram review PDF holds the visible labels as text (decision D13).

Follow-up of PR 739: `export --project --check` takes the same decision as `export` for a filled
plan whose only change is in the change register. EXAMPLE data only."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from hds.cli import main
from hds.trace import read_trace

FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    out = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, out)
    return out


def _drop_gnd(folder: Path) -> None:
    """W105 without its GND wire (pin 5 of both connectors, wire 5 of C1)."""
    path = folder / "W105.yml"
    text = path.read_text(encoding="utf-8")
    for old, new in (
        ("OBC_J3: [1, 2, 3, 4, 5]", "OBC_J3: [1, 2, 3, 4]"),
        ("C1: [1, 2, 3, 4, 5]", "C1: [1, 2, 3, 4]"),
        ("TRX_J2: [3, 4, 1, 2, 5]", "TRX_J2: [3, 4, 1, 2]"),
    ):
        assert old in text
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8")


# ---- HF7-09 -------------------------------------------------------------------------------------
def test_the_harness_row_says_lines_missing(flatsat: Path) -> None:
    """Fails before the fix: the W105 harness row read plain "W105 Flatsat" (done)."""
    _drop_gnd(flatsat)
    trace = read_trace(flatsat)
    [row] = [r for r in trace.rows if r.requirement == "REQ-FS-030" and r.harness == "W105.yml"]
    assert row.item == "harness"
    assert row.built_text() == "W105 Flatsat (lines missing: GND)"
    [builder] = row.data()["built_by"]
    assert builder["state"] == "lines-missing" and builder["missing"] == ["GND"]
    # the interface row says the same
    [iface] = [r for r in trace.rows if r.requirement == "REQ-FS-030" and r.harness != "W105.yml"]
    assert iface.built_text() == row.built_text()


def test_a_complete_harness_row_stays_done(flatsat: Path) -> None:
    trace = read_trace(flatsat)
    [row] = [r for r in trace.rows if r.requirement == "REQ-FS-030" and r.harness == "W105.yml"]
    assert row.built_text() == "W105 Flatsat"
    data = json.loads(trace.json())
    harness = next(
        r for r in data["rows"] if r["requirement"] == "REQ-FS-030" and r["item"] == "harness"
    )
    assert harness["built_by"][0]["state"] == "done" and "missing" not in harness["built_by"][0]


def _renamed_list(folder: Path, old: str, new: str) -> Path:
    """The list of the diagram (Export list) with block `old` named `new`."""
    import csv
    import io

    from hds.block_outputs import LIST_COLUMNS, list_rows
    from hds.blocks import FILE_NAME, load_blocks

    rows = [list(r) for r in list_rows(load_blocks(folder / FILE_NAME))]
    head = list(LIST_COLUMNS)
    for r in rows:
        for col in ("From", "To"):
            if r[head.index(col)] == old:
                r[head.index(col)] = new
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(head)
    w.writerows(rows)
    path = folder.parent / "renamed.csv"
    path.write_text(buf.getvalue(), encoding="utf-8")
    return path


# ---- HF7-27 -------------------------------------------------------------------------------------
def test_the_command_line_names_the_bak_files(
    flatsat: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Fails before the fix: the command line said "(Undo writes them back)"."""
    path = _renamed_list(flatsat, "TRX", "TRX-A")
    assert main(["blocks", "import-list", str(path), str(flatsat), "--carry-renames"]) == 0
    out = capsys.readouterr().out
    assert "and in the sidecars (the old files are kept as .bak):" in out
    assert "Undo" not in out
    assert (flatsat / "W101.meta.yaml.bak").is_file()


def test_the_workbench_list_keeps_the_undo_words(flatsat: Path) -> None:
    from hds.block_import import import_list
    from hds.blocks import FILE_NAME, load_blocks

    path = _renamed_list(flatsat, "TRX", "TRX-A")
    done = import_list(load_blocks(flatsat / FILE_NAME), path, flatsat, carry=True)
    assert "  and in the sidecars (Undo writes them back):" in done.lines()


# ---- HF7-26 -------------------------------------------------------------------------------------
needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="Git is not installed")


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=EXAMPLE", "-c", "user.email=example@example.invalid", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def baseline(flatsat: Path) -> Path:
    """The flatsat copy committed and tagged `v1`."""
    _git(flatsat, "init", "-q")
    _git(flatsat, "add", ".")
    _git(flatsat, "commit", "-q", "-m", "baseline")
    _git(flatsat, "tag", "v1")
    return flatsat


@needs_git
def test_blocks_diff_reports_a_rename(baseline: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Fails before the fix: "removed: TRX" and "added: TRX-A"."""
    assert main(["blocks", "rename", "TRX", "TRX-A", str(baseline)]) == 0
    capsys.readouterr()
    assert main(["blocks", "diff", str(baseline), "--since", "v1"]) == 1
    out = capsys.readouterr().out
    assert "Blocks: 0 added, 0 removed, 0 changed, 1 renamed\n  renamed: TRX -> TRX-A\n" in out
    assert "removed: TRX" not in out and "added: TRX-A" not in out
    assert "  changed: IF-8 (OBC - TRX-A: RS422 TM/TC)\n      to: TRX -> TRX-A" in out


@needs_git
def test_the_marked_picture_names_the_rename(
    baseline: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Fails before the fix: "4 items added or changed, 1 removed" and "removed: block TRX"."""
    assert main(["blocks", "rename", "TRX", "TRX-A", str(baseline)]) == 0
    capsys.readouterr()
    out_dir = tmp_path / "out"
    args = ["blocks", "export", str(baseline), "--svg", "--mark-changes", "v1", "-o", str(out_dir)]
    assert main(args) == 0
    out = capsys.readouterr().out
    assert "3 items added or changed, 1 renamed, 0 removed" in out
    svg = (out_dir / "system.blocks.changes-since-v1.svg").read_text(encoding="utf-8")
    assert "renamed: TRX -&gt; TRX-A" in svg or "renamed: TRX -> TRX-A" in svg
    assert "removed: block TRX" not in svg


def test_the_highlight_marks_the_renamed_block_as_changed() -> None:
    from hds.block_changes import change_marks, compare, removed_words
    from hds.blocks import FILE_NAME, load_blocks

    old = load_blocks(FLATSAT / FILE_NAME)
    new = old.rename("TRX", "TRX-A")
    changes = compare(FLATSAT, "v1", old, new)
    assert removed_words(changes) == ()
    marks = change_marks(changes)
    assert marks.renamed == ("TRX -> TRX-A",)
    assert "block:TRX-A" in marks.keys


def test_a_renumbered_interface_is_one_rename() -> None:
    from hds.block_changes import INTERFACE, RENAMED, compare
    from hds.blocks import FILE_NAME, Diagram, load_blocks

    old = load_blocks(FLATSAT / FILE_NAME)
    data = old.to_dict()
    for i in data["interfaces"]:
        if i["id"] == "IF-9":
            i["id"] = "IF-99"
    changes = compare(FLATSAT, "v1", old, Diagram.from_dict(data))
    [item] = changes.items
    assert (item.change, item.kind, item.name, item.old_name) == (
        RENAMED,
        INTERFACE,
        "IF-99",
        "IF-9",
    )
    assert item.text() == "renamed: IF-9 -> IF-99 (ADCS - RW1: RS422 wheel data)"


def test_twins_stay_removed_and_added() -> None:
    """Two new blocks that would both fit the one that went away: nothing is guessed."""
    from hds.block_changes import ADDED, BLOCK, REMOVED, compare
    from hds.blocks import Diagram

    old = Diagram.from_dict({"format": 1, "blocks": {"A": {"type": "flight"}}})
    new = Diagram.from_dict(
        {"format": 1, "blocks": {"B": {"type": "flight"}, "C": {"type": "flight"}}}
    )
    changes = {(c.change, c.name) for c in compare(FLATSAT, "v1", old, new).of(BLOCK)}
    assert changes == {(REMOVED, "A"), (ADDED, "B"), (ADDED, "C")}


# ---- follow-up of PR 739: export --project --check after a register-only change -----------------
needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")
SV003 = "- version: SV003\n  date: '2026-12-20'\n  by: EXAMPLE\n  text: W1 longer (EXAMPLE)\n"


@pytest.fixture
def w201(flatsat: Path) -> Path:
    """The flatsat copy with W201 alone, exported to `out/`, two results written in its plan and
    a new row in its change register."""
    from test_plan_results import edit_test_sheet

    from hds.export import export_harness

    for path in flatsat.glob("W*.yml"):
        if path.stem != "W201":
            path.unlink()
            (flatsat / f"{path.stem}.meta.yaml").unlink()
    export_harness(flatsat / "W201.yml", flatsat / "out", config_dir=flatsat / "config")
    edit_test_sheet(flatsat / "out" / "W201.ods", ["PASS", "PASS 0.1 Ohm"])
    side = flatsat / "W201.meta.yaml"
    text = side.read_text(encoding="utf-8")
    side.write_text(text.replace("layout:\n", f"{SV003}layout:\n", 1), encoding="utf-8")
    return flatsat


@needs_dot
def test_the_project_check_takes_the_decision_of_the_export(
    w201: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Fails before the fix: the check said "needs --force", the Export project window asked to
    replace, while a plain export carries the results over (HF7-04)."""
    from hds.project_export import list_project

    [item] = list_project(w201).items
    assert item.needed and item.filled == 2
    assert item.carried == 2 and not item.guarded
    assert main(["export", "--project", str(w201), "--check"]) == 1
    out = capsys.readouterr().out
    assert "needs --force" not in out
    assert "plan holds 2 written test results: the export carries them over into the new plan" in (
        out
    )
    # and the export does so without --force
    assert main(["export", "--project", str(w201)]) == 0
    out = capsys.readouterr().out
    assert "W201.yml: wrote" in out


@needs_dot
def test_a_design_change_still_needs_force(w201: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from hds.project_export import list_project

    yml = w201 / "W201.yml"
    text = yml.read_text(encoding="utf-8")
    assert "    length: 2.5\n" in text
    yml.write_text(text.replace("    length: 2.5\n", "    length: 3.5\n", 1), encoding="utf-8")
    [item] = list_project(w201).items
    assert item.carried is None and item.guarded
    assert main(["export", "--project", str(w201), "--check"]) == 1
    assert "plan holds 2 written test results: needs --force" in capsys.readouterr().out


# ---- HF7-28 -------------------------------------------------------------------------------------
needs_poppler = pytest.mark.skipif(
    shutil.which("pdftotext") is None or shutil.which("pdffonts") is None,
    reason="poppler (pdftotext, pdffonts) is missing",
)


def _contents(data: bytes) -> bytes:
    """The decompressed content streams of a PDF (the image streams left out)."""
    import re
    import zlib

    out = []
    for m in re.finditer(rb"<< /Length (\d+) /Filter /FlateDecode >>\nstream\n", data):
        start = m.end()
        out.append(zlib.decompress(data[start : start + int(m[1])]))
    return b"\n".join(out)


def test_the_review_page_has_an_invisible_text_layer() -> None:
    """Fails before the fix: the page was one picture with no text."""
    import zlib

    from hds.block_outputs import TEXT_LAYER, pdf, pdf_page, pdf_string
    from hds.blocks import FILE_NAME, load_blocks

    diagram = load_blocks(FLATSAT / FILE_NAME)
    data = pdf(diagram, heading="Project flatsat")
    content = _contents(data)
    assert b"BT 3 Tr" in content  # render mode 3: neither filled nor stroked
    for name in ("OBC", "TRX", "RS422 TM/TC"):
        assert pdf_string(name) + b" Tj" in content
    assert pdf_string("Project flatsat")[:-1] in content  # the start of the title line
    # the font of the text layer is embedded (VAL2-04; Helvetica, not embedded, before)
    assert b"/Subtype /Type0" in data and b"/FontFile2" in data and b"/Type1" not in data
    # the picture is the same, pixel for pixel, as the page that is painted
    page, _ = pdf_page(diagram, heading="Project flatsat  \u00b7  folded: AOCS")
    rest = data.split(b"/Filter /FlateDecode /Length ", 1)[1]
    length = int(rest.split(b" ", 1)[0])
    assert zlib.decompress(rest.split(b"stream\n", 1)[1][:length]) == page.tobytes()
    assert page.info[TEXT_LAYER][0].text.startswith("Project flatsat")


@needs_poppler
def test_pdftotext_finds_the_names_of_the_review_pdf(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out_dir = tmp_path / "out"
    assert main(["blocks", "export", str(FLATSAT), "--pdf", "-o", str(out_dir)]) == 0
    path = out_dir / "system.blocks.pdf"
    text = subprocess.run(
        ["pdftotext", str(path), "-"], capture_output=True, text=True, check=True
    ).stdout
    for name in ("OBC", "TRX", "CAMERA", "RS422 TM/TC", "Project flatsat"):
        assert name in text
    fonts = subprocess.run(["pdffonts", str(path)], capture_output=True, text=True, check=True)
    assert "Inter-Regular" in fonts.stdout and "Helvetica" not in fonts.stdout
    if shutil.which("pdfinfo"):
        info = subprocess.run(["pdfinfo", str(path)], capture_output=True, text=True, check=True)
        assert "Pages:           1" in info.stdout and not info.stderr


def test_the_overview_pdf_has_the_text_layer_too() -> None:
    from hds.block_outputs import pdf_string
    from hds.connection_list import load_views
    from hds.overview_pdf import overview_pages

    views = [v for name, v in load_views(FLATSAT) if name == "W105.yml"]
    data, _, _ = overview_pages(views, revision=None)
    content = _contents(data)
    assert b"BT 3 Tr" in content
    assert pdf_string("EX-DS09P-BS [W105:OBC:J3]") + b" Tj" in content
    assert pdf_string("TRX_J2") + b" Tj" in content
