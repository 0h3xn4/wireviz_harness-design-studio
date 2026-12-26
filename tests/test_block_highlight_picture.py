# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A picture of a highlighted part of the block diagram for a review board (`blocks export
--highlight WHAT`, roadmap R140): what the Highlight menu of the System tab would leave out is
drawn faint, a legend row under the title names the highlight with its counts and says that faint
is not removed, the PDF title line names it and the file names say which highlight they show.
Off by default; nothing is stored in system.blocks.yaml. The devices, requirement IDs and values
are EXAMPLE data.

The golden picture is `tests/fixtures/blocks/example.highlight-power.svg` (the example project,
interface type power); refresh it with `HDS_UPDATE_GOLDEN=1 pytest
tests/test_block_highlight_picture.py` when the drawing changes on purpose."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

from hds import cli
from hds.block_highlight import (
    EMPTY_FIELD,
    NOT_BUILT,
    REDUNDANT,
    REQUIREMENT,
    TYPES,
    Highlight,
    faint_of,
    highlight_name,
    highlight_slug,
    lit,
    open_links,
    parse_highlight,
    state_line,
)
from hds.block_outputs import (
    FAINT_LEGEND,
    FAINT_PALE,
    Faint,
    Rect,
    Text,
    drawing,
    item_key,
    page_heading,
    pdf_page,
    png,
    svg,
    with_highlight,
)
from hds.block_outputs.base import _pale
from hds.block_verify import verify
from hds.blocks import FILE_NAME, Diagram, load_blocks
from hds.connection_list import load_views

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "src" / "hds" / "examples"
FLATSAT = EXAMPLES / "flatsat"
PROJECT = ROOT / "tests" / "fixtures" / "project"
GOLDEN = ROOT / "tests" / "fixtures" / "blocks"
UPDATE = os.environ.get("HDS_UPDATE_GOLDEN") == "1"

PLAN = """\
format: 1
title: Highlight picture test (EXAMPLE)
subsystems:
  Avionics: {}
  Power: {}
blocks:
  OBC: {type: flight, models: [FM, EM], subsystem: Avionics, reqs: [REQ-OBC-1]}
  PCDU: {type: flight, models: [FM, EM], subsystem: Power}
  Payload: {type: flight, models: [FM]}
  EGSE: {type: egse}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}
- {id: IF-2, from: OBC, to: PCDU, name: CAN bus, type: data, reqs: [REQ-CAN-7]}
- {id: IF-3, from: OBC, to: Payload, name: RS422 data, type: data}
- {id: IF-4, from: Payload, to: PCDU, name: 28V power, type: power}
- {id: IF-5, from: EGSE, to: OBC, name: Test UART, type: data}
"""


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    meta = folder / "W003.meta.yaml"  # W003 builds IF-3 and IF-4 for FM
    meta.write_text(
        "harness: {kind: FM, implements: [IF-3, IF-4]}\n" + meta.read_text(encoding="utf-8"),
        "utf-8",
    )
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    return folder


def _diagram(folder: Path) -> Diagram:
    return load_blocks(folder / FILE_NAME)


def _power(d: Diagram) -> Faint:
    hl = Highlight(TYPES, ("power",))
    got = lit(d, hl)
    what = highlight_name(hl, d.types)
    return faint_of(got, state_line(hl, what, got), what)


# ---- R-VIEW-16: the choices of --highlight ----------------------------------------------------
def test_the_choices_are_those_of_the_highlight_menu(project: Path) -> None:
    types = _diagram(project).types
    assert parse_highlight("not-built", types) == Highlight(NOT_BUILT)
    assert parse_highlight("Field-Empty", types) == Highlight(EMPTY_FIELD)
    assert parse_highlight(" redundant ", types) == Highlight(REDUNDANT)
    req = Highlight(REQUIREMENT, requirement="REQ-OBC-1")
    assert parse_highlight("req:REQ-OBC-1", types) == req
    assert parse_highlight("power", types) == Highlight(TYPES, ("power",))
    assert parse_highlight("power, data,power", types) == Highlight(TYPES, ("power", "data"))
    assert parse_highlight("type:power", types) == Highlight(TYPES, ("power",))
    assert parse_highlight("POWER", types) == Highlight(TYPES, ("power",))  # case of letters
    choices = r"not-built, field-empty, redundant, req:ID, changed:REV, kind:KIND \(.*\) or "
    choices += "boundary:SUBSYSTEM"  # R170
    with pytest.raises(ValueError, match=choices):
        parse_highlight("nonsense", types)
    with pytest.raises(ValueError, match="requirement ID"):
        parse_highlight("req:", types)


def test_a_team_type_is_found_by_key_or_name_and_type_prefix(tmp_path: Path) -> None:
    folder = tmp_path / "team"
    (folder / "config").mkdir(parents=True)
    (folder / "config" / "types.json").write_text(
        '{"interface_types": {"redundant": {"name": "Cold redundant feed", "colour": "#0b7285"},'
        ' "optical": {"name": "optical fibre", "colour": "#5c940d"}}}',
        encoding="utf-8",
    )
    (folder / FILE_NAME).write_text(
        "format: 1\nblocks:\n  A: {type: flight, models: [FM]}\n  B: {type: flight, models: [FM]}\n"
        "interfaces:\n- {id: IF-1, from: A, to: B, name: fibre, type: optical}\n"
        "- {id: IF-2, from: A, to: B, name: feed, type: redundant}\n",
        encoding="utf-8",
    )
    types = _diagram(folder).types
    assert parse_highlight("Optical Fibre", types) == Highlight(TYPES, ("optical",))
    # the word wins; type:KEY reaches the team type whose key is the word
    assert parse_highlight("redundant", types) == Highlight(REDUNDANT)
    assert parse_highlight("type:redundant", types) == Highlight(TYPES, ("redundant",))
    with pytest.raises(ValueError, match="optical"):
        parse_highlight("copper", types)


def test_names_and_file_name_parts() -> None:
    d = load_blocks(FLATSAT / FILE_NAME)
    assert highlight_slug(Highlight(TYPES, ("power",))) == "highlight-power"
    assert highlight_slug(Highlight(TYPES, ("power", "data"))) == "highlight-power-data"
    assert highlight_slug(Highlight(NOT_BUILT)) == "highlight-not-built"
    assert highlight_slug(Highlight(NOT_BUILT), "FM") == "highlight-not-built-FM"
    assert highlight_slug(Highlight(EMPTY_FIELD)) == "highlight-field-empty"
    assert highlight_slug(Highlight(REDUNDANT)) == "highlight-redundant"
    req = Highlight(REQUIREMENT, requirement="REQ FS/010")
    assert highlight_slug(req) == "highlight-req-REQ-FS-010"  # a safe file name
    assert highlight_name(Highlight(NOT_BUILT), d.types, "FM") == "not built yet for FM"
    assert highlight_name(req, d.types) == "REQ FS/010"


# ---- R-VIEW-17: the rest faint, a legend row, as before without it ------------------------------
def test_what_the_highlight_leaves_out_is_faint(project: Path) -> None:
    d = _diagram(project)
    faint = _power(d)
    plain, lit_one = drawing(d), drawing(d, faint=faint)
    kept = {item_key("interface", "IF-1"), item_key("interface", "IF-4")}
    assert kept <= faint.keys and item_key("interface", "IF-2") not in faint.keys
    plain_by_key = {}
    for s in plain.shapes:
        if s.key is not None:
            plain_by_key.setdefault(s.key, []).append(s)
    seen_faint = seen_kept = False
    for s in lit_one.shapes:
        if s.key is None or s.key not in plain_by_key:
            continue
        before = plain_by_key[s.key][0]
        if type(before) is not type(s):
            continue
        colour = s.stroke if isinstance(s, Rect) else s.colour
        was = before.stroke if isinstance(before, Rect) else before.colour
        if s.key in faint.keys:
            seen_kept = seen_kept or colour == was
        elif s.key == item_key("interface", "IF-2"):
            seen_faint = seen_faint or colour == _pale(was, FAINT_PALE)
    assert seen_kept and seen_faint
    texts = [s.text for s in lit_one.shapes if isinstance(s, Text)]
    row = next(t for t in texts if t.startswith("Highlight: power"))
    assert row == "Highlight: power, 2 of 5 links  ·  " + FAINT_LEGEND
    assert "faint: not in the highlight (nothing is removed)" in row
    assert lit_one.height > plain.height  # the legend row has its own room under the title
    # without it the pictures are as before
    assert svg(d) == svg(d, faint=None)
    assert png(d) == png(d, faint=None)
    assert "Highlight:" not in svg(d)
    assert "Highlight: power, 2 of 5 links" in svg(d, faint=faint)


def test_with_marks_both_rows_show_and_a_subsystem_picture_fades_too(project: Path) -> None:
    from hds.block_outputs import ChangeMarks

    d = _diagram(project)
    faint = _power(d)
    marks = ChangeMarks("v1", frozenset({item_key("interface", "IF-2")}))
    both = drawing(d, marks=marks, faint=faint)
    texts = [s.text for s in both.shapes if isinstance(s, Text)]
    assert any(t.startswith("Outlined: added or changed since v1") for t in texts)
    assert any(t.startswith("Highlight: power") for t in texts)
    part = svg(d, subsystem="Avionics", faint=faint)
    assert "Highlight: power" in part and FAINT_LEGEND in part


def test_the_golden_picture_of_a_highlight() -> None:
    d = load_blocks(EXAMPLES / "project" / FILE_NAME)
    text = svg(d, faint=_power(d))
    path = GOLDEN / "example.highlight-power.svg"
    if UPDATE:
        path.write_text(text, encoding="utf-8", newline="\n")
    assert path.is_file(), f"{path} is missing: run HDS_UPDATE_GOLDEN=1 pytest {__file__}"
    assert path.read_text(encoding="utf-8") == text, (
        "example.highlight-power.svg differs from the golden picture; if the change is "
        "deliberate, refresh it with HDS_UPDATE_GOLDEN=1 (see the docstring of this test)"
    )


# ---- R-VIEW-18: the PDF title line names the highlight --------------------------------------
def test_the_pdf_title_line_names_the_highlight(project: Path) -> None:
    d = _diagram(project)
    faint = _power(d)
    heading = page_heading(project, today=None, revision=None)
    assert with_highlight(heading, faint) == heading + "  ·  highlight: power"
    assert with_highlight(heading, None) == heading
    page, _ = pdf_page(d, heading=heading, faint=faint)
    plain, _ = pdf_page(d, heading=heading)
    assert page.tobytes() != plain.tobytes()


# ---- R-VIEW-19: not built yet, as the System tab finds it ----------------------------------------
def test_open_links_follow_the_harnesses_and_the_model(project: Path) -> None:
    d = _diagram(project)
    v = verify(d, load_views(project))
    every = open_links(d, v, None)
    assert "IF-3" not in every and "IF-4" not in every  # W003 builds them for FM
    assert {"IF-1", "IF-2"} <= every
    assert open_links(d, v, "FM") <= every
    # IF-3 and IF-4 are built for FM only: for EM, IF-4's Payload is FM only (not needed)
    assert "IF-4" not in open_links(d, v, "EM")
    flatsat = load_blocks(FLATSAT / FILE_NAME)
    assert open_links(flatsat, verify(flatsat, load_views(FLATSAT)), None) == set()


# ---- R-VIEW-20: blocks export --highlight --------------------------------------------------------
def test_blocks_export_highlight(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = project / "out"
    code = cli.main(["blocks", "export", str(project), "-o", str(out), "--highlight", "power"])
    assert code == 0
    said = capsys.readouterr().out
    assert "Highlight: power, 2 of 5 links" in said
    text = (out / "system.blocks.highlight-power.svg").read_text(encoding="utf-8")
    assert "Highlight: power, 2 of 5 links" in text and FAINT_LEGEND in text
    assert (out / "system.blocks.highlight-power.png").read_bytes().startswith(b"\x89PNG")
    assert not (out / "system.blocks.svg").exists()  # the plain picture is not replaced
    code = cli.main(
        ["blocks", "export", str(project), "-o", str(out), "--pdf", "--highlight", "req:REQ-CAN-7"]
    )
    assert code == 0
    assert (out / "system.blocks.highlight-req-REQ-CAN-7.pdf").read_bytes().startswith(b"%PDF")
    code = cli.main(
        ["blocks", "export", str(project), "-o", str(out), "--svg", "--subsystem", "Avionics"]
        + ["--highlight", "data"]
    )
    assert code == 0 and (out / "system.blocks.Avionics.highlight-data.svg").is_file()
    # not built yet, for one model
    code = cli.main(
        ["blocks", "export", str(project), "-o", str(out), "--svg", "--highlight", "not-built"]
        + ["--model", "FM"]
    )
    assert code == 0
    said = capsys.readouterr().out
    assert "Highlight: not built yet for FM" in said
    assert (out / "system.blocks.highlight-not-built-FM.svg").is_file()
    # off by default; system.blocks.yaml is not touched
    before = (project / FILE_NAME).read_bytes()
    plain = project / "plain"
    assert cli.main(["blocks", "export", str(project), "-o", str(plain), "--svg"]) == 0
    assert (plain / "system.blocks.svg").read_text(encoding="utf-8") == svg(_diagram(project))
    assert (project / FILE_NAME).read_bytes() == before


def test_a_wrong_choice_writes_nothing(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = project / "none"
    code = cli.main(["blocks", "export", str(project), "-o", str(out), "--highlight", "copper"])
    assert code == 2
    err = capsys.readouterr().err
    assert "--highlight copper" in err and "power" in err and "req:ID" in err
    code = cli.main(["blocks", "export", str(project), "-o", str(out), "--model", "FM"])
    assert code == 2
    assert "--model is the model of --highlight not-built" in capsys.readouterr().err
    code = cli.main(
        ["blocks", "export", str(project), "-o", str(out), "--highlight", "not-built"]
        + ["--model", "XM"]
    )
    assert code == 2
    assert not out.exists()


def test_an_unreadable_harness_writes_nothing_for_not_built(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (project / "W009.yml").write_text("connectors: [this is not a harness\n", encoding="utf-8")
    out = project / "none"
    code = cli.main(["blocks", "export", str(project), "-o", str(out), "--highlight", "not-built"])
    assert code == 1
    err = capsys.readouterr().err
    assert "--highlight" in err and "Nothing was written" in err
    assert not out.exists()


def test_nothing_in_the_highlight_says_so(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = project / "out"
    code = cli.main(
        ["blocks", "export", str(project), "-o", str(out), "--svg", "--highlight", "req:REQ-NONE"]
    )
    assert code == 0
    assert "no item is in the highlight" in capsys.readouterr().out
    text = (out / "system.blocks.highlight-req-REQ-NONE.svg").read_text(encoding="utf-8")
    assert "Highlight: REQ-NONE, 0 of 4 blocks, 0 of 5 links" in text
