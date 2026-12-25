# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Highlight of one harness kind (roadmap R156): the links that the harnesses of a kind build
(the bench or EGSE set-up of a flatsat) stay as they are with their blocks, the rest is faint,
on the System tab and in `blocks export --highlight kind:KIND`. The kinds are the team's own
(`config/types.json`); a kind that builds no link says so; nothing is stored in
`system.blocks.yaml`. The devices and harnesses are EXAMPLE data.

The golden picture is `tests/fixtures/blocks/flatsat.highlight-kind-Bench.svg` (the flatsat
example, kind Bench); refresh it with `HDS_UPDATE_GOLDEN=1 pytest tests/test_highlight_kind.py`
when the drawing changes on purpose."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

from hds import cli
from hds.block_highlight import (
    FROM_HARNESSES,
    HARNESS_KIND,
    LINK_KINDS,
    Highlight,
    faint_of,
    highlight_choices,
    highlight_name,
    highlight_slug,
    kind_links,
    kinds_used,
    lit,
    page_line,
    parse_highlight,
    state_line,
    subsystem_lit,
)
from hds.block_outputs import FAINT_LEGEND, item_key, svg
from hds.block_verify import Verification, verify
from hds.blocks import FILE_NAME, Diagram, load_blocks
from hds.connection_list import load_views

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
GOLDEN = ROOT / "tests" / "fixtures" / "blocks"
UPDATE = os.environ.get("HDS_UPDATE_GOLDEN") == "1"
BENCH = {"IF-11", "IF-12", "IF-13", "IF-14", "IF-15", "IF-16"}  # W201 to W207 (W204, W205: IF-15)


@pytest.fixture(scope="module")
def flatsat() -> tuple[Diagram, Verification]:
    d = load_blocks(FLATSAT / FILE_NAME)
    return d, verify(d, load_views(FLATSAT))


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


def _bench(d: Diagram, v: Verification) -> Highlight:
    hl = Highlight(HARNESS_KIND, harness_kind="Bench")
    assert hl.kind in LINK_KINDS and hl.kind in FROM_HARNESSES
    return hl


# ---- R-VIEW-24: the links of a kind, tied as blocks verify ties them ----------------------------
def test_the_links_of_a_kind_are_those_its_harnesses_build(
    flatsat: tuple[Diagram, Verification],
) -> None:
    d, v = flatsat
    assert v.kinds["W201.yml"] == "Bench" and v.kinds["W101.yml"] == "Flatsat"
    assert kinds_used(v) == ("Flatsat", "Bench")
    assert kind_links(v, "Bench") == BENCH
    assert kind_links(v, "Flatsat") == {f"IF-{n}" for n in range(1, 11)}
    assert kind_links(v, "TVAC") == set()
    got = lit(d, _bench(d, v), kind_links(v, "Bench"))
    assert (got.links, got.all_links) == (6, 16)
    for iid in BENCH:  # each link and the blocks at its ends stay as they are
        i = d.interface(iid)
        assert i is not None
        assert item_key("interface", iid) in got.keys
        assert {item_key("block", i.from_block), item_key("block", i.to_block)} <= got.keys
    assert item_key("interface", "IF-1") not in got.keys  # a flatsat harness: faint
    assert item_key("block", "CAMERA") not in got.keys


def test_a_link_tied_by_name_counts_too(tmp_path: Path) -> None:
    """A harness without `implements` builds the links that its interface names tie (as
    `blocks verify`): the kind lights them as well."""
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    meta = folder / "W206.meta.yaml"
    text = meta.read_text(encoding="utf-8")
    assert "implements: [IF-16]" in text
    meta.write_text(text.replace("  implements: [IF-16]\n", ""), encoding="utf-8")
    d = load_blocks(folder / FILE_NAME)
    v = verify(d, load_views(folder))
    assert v.covers["W206.yml"] == ("IF-16",)  # tied by name now
    assert kind_links(v, "Bench") == BENCH


def test_not_known_keeps_every_item(flatsat: tuple[Diagram, Verification]) -> None:
    d, v = flatsat
    got = lit(d, _bench(d, v), None)  # the harnesses cannot be read: nothing is faint
    assert got.links == got.all_links == 16


# ---- R-VIEW-25: the word kind:KIND --------------------------------------------------------------
def test_kind_word_takes_key_name_or_a_kind_of_the_harnesses(
    flatsat: tuple[Diagram, Verification],
) -> None:
    d, _v = flatsat
    types = d.types
    want = Highlight(HARNESS_KIND, harness_kind="Bench")
    assert parse_highlight("kind:Bench", types) == want
    assert parse_highlight(" KIND: bench ", types) == want  # the case of letters does not matter
    assert parse_highlight("kind:EGSE bench cable", types) == want  # its name in types.json
    assert parse_highlight("kind:TVAC", types).harness_kind == "TVAC"  # hidden, still a kind
    assert parse_highlight("kind:FM", types).harness_kind == "FM"  # every model is a kind
    with pytest.raises(ValueError, match=r"kind:Vibe: give a harness kind after kind: \(.*Bench"):
        parse_highlight("kind:Vibe", types)
    assert parse_highlight("kind:Vibe", types, ("Vibe",)).harness_kind == "Vibe"
    with pytest.raises(ValueError, match="give a harness kind"):
        parse_highlight("kind:", types)
    assert "kind:KIND (" in highlight_choices(types) and "Bench" in highlight_choices(types)


# ---- R-VIEW-26: names, state line, file name part -----------------------------------------------
def test_names_state_line_and_file_name(flatsat: tuple[Diagram, Verification]) -> None:
    d, v = flatsat
    hl = _bench(d, v)
    what = highlight_name(hl, d.types)
    assert what == "harness kind Bench"
    assert highlight_slug(hl) == "highlight-kind-Bench"
    assert highlight_slug(Highlight(HARNESS_KIND, harness_kind="EGSE rack")) == (
        "highlight-kind-EGSE-rack"
    )
    got = lit(d, hl, kind_links(v, "Bench"))
    line = state_line(hl, what, got)
    assert line == "Highlight: harness kind Bench, 6 of 16 links"
    faint = faint_of(got, line, what, hl)
    assert faint.name == what and faint.harnesses  # the PDF title line names the Git state


def test_a_kind_that_builds_no_link_says_so(flatsat: tuple[Diagram, Verification]) -> None:
    d, v = flatsat
    hl = Highlight(HARNESS_KIND, harness_kind="TVAC")
    got = lit(d, hl, kind_links(v, "TVAC"))
    assert state_line(hl, highlight_name(hl, d.types), got) == (
        "Highlight: harness kind TVAC, 0 of 16 links (no harness of this kind builds a link)"
    )
    bench = _bench(d, v)
    page = subsystem_lit(d, bench, "AOCS", kind_links(v, "Bench"))
    whole = lit(d, bench, kind_links(v, "Bench"))
    assert page_line(bench, "harness kind Bench", page, whole) == (
        "Highlight: harness kind Bench, 0 of 4 links on this page (6 of 16 in the diagram)"
    )


def test_the_golden_picture_of_the_bench(flatsat: tuple[Diagram, Verification]) -> None:
    d, v = flatsat
    hl = _bench(d, v)
    got = lit(d, hl, kind_links(v, "Bench"))
    what = highlight_name(hl, d.types)
    text = svg(d, faint=faint_of(got, state_line(hl, what, got), what, hl))
    path = GOLDEN / "flatsat.highlight-kind-Bench.svg"
    if UPDATE:
        path.write_text(text, encoding="utf-8", newline="\n")
    assert path.is_file(), f"{path} is missing: run HDS_UPDATE_GOLDEN=1 pytest {__file__}"
    assert path.read_text(encoding="utf-8") == text, (
        "flatsat.highlight-kind-Bench.svg differs from the golden picture; if the change is "
        "deliberate, refresh it with HDS_UPDATE_GOLDEN=1 (see the docstring of this test)"
    )


# ---- R-VIEW-27: blocks export --highlight kind:KIND ---------------------------------------------
def test_blocks_export_highlight_kind(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = project / "out"
    before = (project / FILE_NAME).read_bytes()
    code = cli.main(["blocks", "export", str(project), "-o", str(out), "--highlight", "kind:Bench"])
    assert code == 0
    said = capsys.readouterr().out
    assert "Highlight: harness kind Bench, 6 of 16 links" in said
    text = (out / "system.blocks.highlight-kind-Bench.svg").read_text(encoding="utf-8")
    assert "Highlight: harness kind Bench, 6 of 16 links" in text and FAINT_LEGEND in text
    assert (out / "system.blocks.highlight-kind-Bench.png").read_bytes().startswith(b"\x89PNG")
    assert not (out / "system.blocks.svg").exists()  # the plain picture is not replaced
    code = cli.main(
        ["blocks", "export", str(project), "-o", str(out), "--pdf", "--subsystem", "Power"]
        + ["--highlight", "kind:bench"]
    )
    assert code == 0
    assert (out / "system.blocks.Power.highlight-kind-Bench.pdf").read_bytes().startswith(b"%PDF")
    code = cli.main(
        ["blocks", "export", str(project), "-o", str(out), "--svg", "--highlight", "kind:TVAC"]
    )
    assert code == 0
    said = capsys.readouterr().out
    assert "no harness of this kind builds a link" in said
    assert "no item is in the highlight" in said
    assert (out / "system.blocks.highlight-kind-TVAC.svg").is_file()
    assert (project / FILE_NAME).read_bytes() == before  # nothing is stored


# ---- R-VIEW-28: a wrong kind or an unreadable harness writes nothing ----------------------------
def test_a_wrong_kind_or_an_unreadable_harness_writes_nothing(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = project / "none"
    code = cli.main(["blocks", "export", str(project), "-o", str(out), "--highlight", "kind:Vibe"])
    assert code == 2
    err = capsys.readouterr().err
    assert "--highlight kind:Vibe" in err and "Bench" in err
    code = cli.main(
        ["blocks", "export", str(project), "-o", str(out), "--highlight", "kind:Bench"]
        + ["--model", "Flatsat"]
    )
    assert code == 2
    assert "--model is the model of --highlight not-built" in capsys.readouterr().err
    (project / "W999.yml").write_text("connectors: [this is not a harness\n", encoding="utf-8")
    code = cli.main(["blocks", "export", str(project), "-o", str(out), "--highlight", "kind:Bench"])
    assert code == 1
    err = capsys.readouterr().err
    assert "--highlight" in err and "Nothing was written" in err
    assert not out.exists()
