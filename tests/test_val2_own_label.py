# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""VAL2-05: a harness with a graph label of its own keeps it as upstream WireViz draws it.

HDS put the revision line on the drawing as `graph [label=<...> labelloc=b labeljust=r]`. A
harness with its own `tweak: append: graph [label=<OWN LABEL> labelloc=t]` kept its label (it
comes later), but inherited `labeljust=r`, so its label moved from the left to the right
(validation part 2, upstream WireViz 0.4.1 on the same file). Now no revision line is added to
such a drawing, and the export says so."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from hds import export as ex
from hds.print_sheet import own_graph_label
from wireviz import wireviz

needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")

OWN = """\
metadata:
  title: EXAMPLE own label
  pn: P-2
  revisions:
    A: {date: 2026-01-01}
tweak:
  append: "  graph [label=<OWN LABEL> labelloc=t]"
connectors:
  X1: {pinlabels: [A, B]}
  X2: {pinlabels: [A, B]}
cables:
  W1: {wirecount: 2, length: 1}
connections:
  - [X1: [1, 2], W1: [1, 2], X2: [1, 2]]
"""


@pytest.mark.parametrize(
    ("tweak", "own"),
    [
        ({"append": "graph [label=<OWN> labelloc=t]"}, True),
        ({"append": ["\tlabel = \"OWN\"\n"]}, True),
        ({"override": {"graph": {"label": "OWN"}}}, True),
        ({"append": '\tW1 [fillcolor="#ff0000"]\n'}, False),
        ({"append": "\tX1 [label=<x>]\n"}, False),  # a node label is no graph label
        ({"override": {"graph": {"rankdir": "TB"}}}, False),
    ],
)
def test_a_graph_label_of_the_harness_is_found(tweak: dict[str, object], own: bool) -> None:
    assert own_graph_label({"tweak": tweak}) is own


def test_no_revision_line_is_added_to_a_drawing_with_its_own_label() -> None:
    data = {"tweak": {"append": "graph [label=<OWN> labelloc=t]"}}
    assert ex.with_revision_label(data, "Revision A") is data


@needs_dot
def test_the_drawing_equals_upstream_wireviz_and_the_export_says_why(tmp_path: Path) -> None:
    yml = tmp_path / "own.yml"
    yml.write_text(OWN, encoding="utf-8")
    warnings: list[str] = []
    ex.render_files(yml, tmp_path / "hds", ["svg"], warnings)
    upstream = tmp_path / "up"
    upstream.mkdir()
    wireviz.parse(yml, output_formats=("svg",), output_dir=upstream, output_name="own")
    assert (tmp_path / "hds" / "own.svg").read_bytes() == (upstream / "own.svg").read_bytes()
    assert any("graph label of its own" in w for w in warnings)
