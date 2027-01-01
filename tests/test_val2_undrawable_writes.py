# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""VAL2-01: `rename-signal` and `wires --import` refuse a text that Graphviz cannot draw.

Validation part 2 found that both commands wrote `RTN & GND` into the `.yml` and exited 0, after
which upstream WireViz could no longer draw the harness ("not well-formed (invalid token)"). The
Workbench already refused the same text (`hds.gui.commands.refuse_undrawable`). Now the command
line refuses it too, with the same words, and writes nothing. All values are EXAMPLE data."""

from __future__ import annotations

from pathlib import Path

import pytest

from hds.cli import main
from hds.signal_rename import RenameError, plan_rename
from hds.wires_io import WireRow, apply_rows, parse_wire_text
from hds.yaml_writer import HarnessDoc
from wireviz import wireviz

FIX = Path(__file__).parent / "fixtures"

ONE = """\
connectors:
  X1:
    pincount: 2
    pinlabels: [RTN, SIG]
  X2:
    pincount: 2
    pinlabels: [RTN, SIG]
cables:
  W1:
    wirecount: 2
    wirelabels: [RTN, SIG]
connections:
  - [X1: [1, 2], W1: [1, 2], X2: [1, 2]]
"""


def _files(folder: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in folder.iterdir() if p.is_file()}


@pytest.mark.parametrize("new", ["RTN & GND", "A <B>", "keep > 5"])
def test_a_new_signal_name_that_graphviz_cannot_draw_is_refused(tmp_path: Path, new: str) -> None:
    (tmp_path / "H1.yml").write_text(ONE, encoding="utf-8")
    with pytest.raises(RenameError, match="WireViz cannot draw"):
        plan_rename(tmp_path, "RTN", new)


def test_rename_signal_with_an_ampersand_exits_with_a_usage_error_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "H1.yml").write_text(ONE, encoding="utf-8")
    before = _files(tmp_path)
    assert main(["rename-signal", "RTN", "RTN & GND", "--project", str(tmp_path)]) == 2
    err = capsys.readouterr().err
    assert "“&”" in err and "write “and” for “&”" in err
    assert _files(tmp_path) == before


def test_a_character_reference_still_renames_and_draws(tmp_path: Path) -> None:
    """`&amp;` is drawn as `&` by Graphviz: it is no problem (hds.drawn_texts)."""
    (tmp_path / "H1.yml").write_text(ONE, encoding="utf-8")
    assert main(["rename-signal", "RTN", "RTN &amp; GND", "--project", str(tmp_path)]) == 0
    wireviz.parse(tmp_path / "H1.yml", return_types="harness").png  # noqa: B018 (draws)


def test_a_wire_list_row_that_graphviz_cannot_draw_is_refused_with_its_row() -> None:
    d = HarnessDoc.load(FIX / "bench.yml")
    before = d.to_yaml(), d.to_meta()
    rows = parse_wire_text("From,To,Signal\nJ1:1,J2:1,OK\nJ1:2,J2:2,A & B\n")
    res = apply_rows(d, rows)
    assert not res.ok
    assert len(res.problems) == 1
    assert res.problems[0].startswith("Row 3: ")
    assert "“A & B”" in res.problems[0] and "WireViz cannot draw" in res.problems[0]
    assert (d.to_yaml(), d.to_meta()) == before  # all or nothing


def test_wires_import_of_an_ampersand_exits_1_and_leaves_the_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    yml = tmp_path / "H1.yml"
    yml.write_text(ONE, encoding="utf-8")
    rows = tmp_path / "rows.csv"
    rows.write_text("From,To,Cable,Signal\nX1:2,X2:2,W1,A & B\n", encoding="utf-8")
    before = yml.read_bytes()
    assert main(["wires", str(yml), "--import", str(rows)]) == 1
    assert "WireViz cannot draw" in capsys.readouterr().err
    assert yml.read_bytes() == before


def test_a_text_the_harness_held_already_does_not_stop_an_import() -> None:
    """A text written by hand stays the rule `text-not-drawable`'s to name (as in the
    Workbench): only a text that the rows add is refused."""
    d = HarnessDoc.load(FIX / "bench.yml")
    d.cables["W1"]["notes"] = "Smith & Sons"
    res = apply_rows(d, [WireRow("J1:1", "J2:1", colour="YE", line=2)])
    assert res.ok, res.problems
