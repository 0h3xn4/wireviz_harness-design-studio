# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The revision on the drawing (AUD-12, D11): the export and `render` put the last entry of the
WireViz `metadata.revisions` (with its date and the part number) at the bottom right of the
drawing (`.svg`, `.png` and the diagram of the `.html` page). WireViz draws it from its own
`tweak.append`; the `.yml` file, the output names and the `.bom.tsv` table stay as they were. A
harness without a revision gets a warning that names the template din-6771."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from hds import export as ex
from hds.cli import main
from wireviz import wireviz

needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")

BODY = """\
connectors:
  X1: {pinlabels: [A, B]}
  X2: {pinlabels: [A, B]}
cables:
  W1: {wirecount: 2, length: 1}
connections:
  - [X1: [1, 2], W1: [1, 2], X2: [1, 2]]
"""
WITH_REVISION = (
    """\
metadata:
  title: Lead
  pn: 123-456
  revisions:
    A: {name: ann, date: 2026-11-01, changelog: first issue}
    B: {name: ben, date: 2026-12-01, changelog: "pin 2 < pin 1 & more"}
"""
    + BODY
)
LINE = "Revision B (2026-12-01), P/N 123-456"


def _svg_text(path: Path) -> str:
    return path.read_text(encoding="utf-8").replace("&#45;", "-")


@needs_dot
def test_the_export_puts_the_revision_on_the_drawing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    yml = tmp_path / "lead.yml"
    yml.write_text(WITH_REVISION, encoding="utf-8")
    before = yml.read_bytes()
    out = tmp_path / "out"
    assert main(["export", str(yml), "-o", str(out)]) == 0
    assert LINE in _svg_text(out / "lead.svg")
    assert LINE in _svg_text(out / "lead.html")  # the diagram of the page
    assert "no revision" not in capsys.readouterr().err
    # the names stay; the .yml file is not changed (rule 3)
    assert sorted(p.name for p in out.iterdir()) == sorted(ex.output_names("lead"))
    assert yml.read_bytes() == before


@needs_dot
def test_the_bom_table_stays_the_table_of_wireviz(tmp_path: Path) -> None:
    yml = tmp_path / "lead.yml"
    yml.write_text(WITH_REVISION, encoding="utf-8")
    ex.render_files(yml, tmp_path / "hds", ["tsv"], [])
    (tmp_path / "plain").mkdir()
    wireviz.parse(yml, output_formats=("tsv",), output_dir=tmp_path / "plain")
    tsv = (tmp_path / "hds" / "lead.bom.tsv").read_text(encoding="utf-8")
    assert tsv == (tmp_path / "plain" / "lead.bom.tsv").read_text(encoding="utf-8")


@needs_dot
def test_a_harness_without_a_revision_gets_a_warning(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    yml = tmp_path / "bare.yml"
    yml.write_text(BODY, encoding="utf-8")
    assert main(["export", str(yml), "-o", str(tmp_path / "out")]) == 0
    err = capsys.readouterr().err
    assert "bare.yml: the WireViz metadata has no revision" in err
    assert "din-6771" in err
    assert "Revision" not in _svg_text(tmp_path / "out" / "bare.svg")
    result = ex.export_harness(yml, tmp_path / "again")
    assert result.revision is None
    assert ex.NO_REVISION.format(name="bare.yml") in result.warnings


@needs_dot
def test_render_puts_the_revision_on_the_drawing_too(tmp_path: Path) -> None:
    yml = tmp_path / "lead.yml"
    yml.write_text(WITH_REVISION, encoding="utf-8")
    assert main(["render", str(yml), "--format", "svg", "-o", str(tmp_path / "out")]) == 0
    assert LINE in _svg_text(tmp_path / "out" / "lead.svg")


@needs_dot
def test_a_tweak_of_the_harness_is_kept(tmp_path: Path) -> None:
    yml = tmp_path / "lead.yml"
    tweak = 'tweak:\n  append: "\\tW1 [fillcolor=\\"#ff0000\\"]\\n"\n'
    yml.write_text(WITH_REVISION + tweak, encoding="utf-8")
    ex.render_files(yml, tmp_path, ["gv"], [])
    gv = (tmp_path / "lead.gv").read_text(encoding="utf-8")
    assert 'W1 [fillcolor="#ff0000"]' in gv
    assert gv.index("labelloc=b") < gv.index('W1 [fillcolor="#ff0000"]')  # the harness wins


def test_the_revision_line() -> None:
    revs = {"A": {"date": "2026-11-01"}, "B": {"name": "ben"}}
    assert ex.drawing_revision({"revisions": revs}) == "Revision B"  # the last in the file
    assert ex.drawing_revision({"revisions": {2: {"date": "x"}}, "pn": " "}) == "Revision 2 (x)"
    assert ex.drawing_revision({"revisions": {"C": "a change"}, "pn": 7}) == "Revision C, P/N 7"
    assert ex.drawing_revision({"revisions": {"A\nB": None}}) == "Revision A B"  # one line
    for none in (None, {}, {"revisions": {}}, {"revisions": ["A"]}, {"pn": "1"}, "text"):
        assert ex.drawing_revision(none) is None


def test_the_label_is_escaped_and_the_data_is_not_changed() -> None:
    data = {"connectors": {}, "tweak": {"append": ["own\n"], "override": {"X": {}}}}
    got = ex.with_revision_label(data, "Revision <B> & C")
    assert got["tweak"]["append"][0] == (
        "\tgraph [label=<Revision &lt;B&gt; &amp; C> labelloc=b labeljust=r]\n"
    )
    assert got["tweak"]["append"][1:] == ["own\n"] and got["tweak"]["override"] == {"X": {}}
    assert data == {"connectors": {}, "tweak": {"append": ["own\n"], "override": {"X": {}}}}
    assert ex.with_revision_label({"tweak": "bad"}, "R") == {"tweak": "bad"}  # WireViz says it
    assert ex.with_revision_label({"tweak": {"append": 3}}, "R") == {"tweak": {"append": 3}}
