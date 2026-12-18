# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The System tab fields and the drawing after the human factors audit HF3 (batch G5), without
the Workbench:

- HF3-08: a change of the unit or the kind of a field names each value whose meaning changes
  (no value is converted), says which other types have a field of that name, and can act on all
  of them (`--all-types`); a rename can too.
- HF3-09: two right-angle lines never share a track (a shared run reads as one link with
  T-junctions, a link that the diagram does not have); `blocks export` gives a notice for lines
  drawn through bend points of the file that do.

Each test fails on 6.28.0. All names and values are EXAMPLE data."""

from __future__ import annotations

import itertools
import random
import shutil
from pathlib import Path

import pytest

from hds import types_edit
from hds.block_outputs import layout, shared_tracks
from hds.block_outputs.router import _lines
from hds.blocks import FILE_NAME, Diagram, blocks_from_text, load_blocks
from hds.cli import main
from hds.vocabulary import FieldDef, load_types

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


# ---- HF3-08: a field change names the values whose meaning changes ----------------------------
def test_a_unit_change_names_the_values_kept_as_typed_and_the_other_types(flatsat: Path) -> None:
    config = flatsat / "config"
    plan = types_edit.plan_field_change(
        flatsat, config, "block_types", "pcdu", FieldDef("Power", "kW", True, True)
    )
    assert "Unit of Power (pcdu): W -> kW. 1 block holds a value, kept as typed: PCDU 6.5" in (
        plan.lines
    )
    note = next(line for line in plan.lines if line.startswith("Note:"))
    assert "5 other block types have a field Power" in note and "obc" in note
    types_edit.apply(plan)
    power = {
        t.key: f for t in load_types(config).block_types for f in t.fields if f.name == "Power"
    }
    assert power["pcdu"] == FieldDef("Power", "kW", True, True)
    assert power["obc"].unit == "W"  # this type only
    pcdu = load_blocks(flatsat / FILE_NAME).block("PCDU")
    assert pcdu is not None and ("Power", 6.5) in pcdu.fields  # never converted


def test_a_number_that_becomes_a_text_says_it_is_no_longer_added_up(flatsat: Path) -> None:
    plan = types_edit.plan_field_change(
        flatsat, flatsat / "config", "block_types", "pcdu", FieldDef("Power", "W")
    )
    assert any(
        line.startswith("Power (pcdu) now holds a text.") and "no longer added up" in line
        for line in plan.lines
    )


def test_all_types_changes_the_field_of_every_type_that_has_it(flatsat: Path) -> None:
    config = flatsat / "config"
    plan = types_edit.plan_field_change(
        flatsat, config, "block_types", "pcdu", FieldDef("Power", "kW", True, True), True
    )
    assert not any(line.startswith("Note:") for line in plan.lines)
    assert "Unit of Power (obc): W -> kW. 1 block holds a value, kept as typed: OBC 5.5" in (
        plan.lines
    )
    types_edit.apply(plan)
    types = load_types(config)
    assert {
        t.key: f.unit for t in types.block_types for f in t.fields if f.name == "Power"
    } == dict.fromkeys(["pcdu", "obc", "adcs", "wheel", "radio", "camera"], "kW")


def test_a_rename_says_which_types_keep_the_old_name_or_renames_them_all(flatsat: Path) -> None:
    config = flatsat / "config"
    one = types_edit.plan_field_rename(flatsat, config, "block_types", "pcdu", "Part number", "PN")
    assert any(
        "5 other block types have a field Part number" in line and "column of each name" in line
        for line in one.lines
    )
    every = types_edit.plan_field_rename(
        flatsat, config, "block_types", "pcdu", "Part number", "PN", all_types=True
    )
    assert f"{FILE_NAME}: 6 values of Part number renamed" in every.lines
    types_edit.apply(every)
    d = load_blocks(flatsat / FILE_NAME)
    assert not any(k == "Part number" for b in d.blocks for k, _v in b.fields)


def test_the_command_line_names_the_values_and_takes_all_types(
    flatsat: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # the folder before the options: Python 3.12 does not take a positional after them
    args = ["types", "field", "block_types", "pcdu", "Power", str(flatsat), "--unit", "kW"]
    assert main([*args, "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "1 block holds a value, kept as typed: PCDU 6.5" in out and "Note: 5 other" in out
    assert main([*args, "--all-types"]) == 0
    assert "Unit of Power (camera): W -> kW. No block holds a value" in capsys.readouterr().out
    rename = ["types", "field-rename", "block_types", "pcdu", "Part number", "PN"]
    assert main([*rename, str(flatsat), "--all-types"]) == 0
    assert "6 values of Part number renamed" in capsys.readouterr().out


# ---- HF3-09: right-angle lines never share a track --------------------------------------------
NAMES = [f"A{i}" for i in range(1, 5)] + [f"B{i}" for i in range(1, 5)]


def _dense(links: list[tuple[str, str]]) -> Diagram:
    """Two rows of four blocks (as the audit's invented dense diagram) with `links`."""
    text = "format: 1\nlines: right-angle\nblocks:\n"
    for n, b in enumerate(NAMES):
        x, y = 40 + (n % 4) * 220, 40 + (n // 4) * 260
        text += f"  {b}: {{type: flight, x: {x}, y: {y}, width: 150, height: 60}}\n"
    text += "interfaces:\n"
    for k, (a, b) in enumerate(links, 1):
        text += f"- {{id: IF-{k}, from: {a}, to: {b}, name: L{k}, type: data}}\n"
    return blocks_from_text(Path(FILE_NAME), text)


def _shared(d: Diagram) -> list[tuple[str, str]]:
    """The pairs of links with a level or upright run on the same line, overlapping > 1 px."""
    found = _lines(d, layout(d))
    out = []
    for (i, p, _), (k, q, _) in itertools.combinations(found, 2):
        pairs = itertools.product(zip(p, p[1:], strict=False), zip(q, q[1:], strict=False))
        for (a, b), (c, e) in pairs:
            for ax in (0, 1):
                o = 1 - ax
                if max(abs(a[o] - b[o]), abs(c[o] - e[o]), abs(a[o] - c[o])) < 1.0:
                    lo = max(min(a[ax], b[ax]), min(c[ax], e[ax]))
                    hi = min(max(a[ax], b[ax]), max(c[ax], e[ax]))
                    if hi - lo > 1.0:
                        out.append((i.id, k.id))
    return out


SHARED_ON_628 = [  # links of the dense diagram whose lines shared a track on 6.28.0
    [("A4", "B1"), ("A2", "A3"), ("A1", "B4"), ("A1", "B2"), ("A1", "A4"),
     ("A4", "B4"), ("A1", "B1"), ("A4", "B3"), ("B4", "A4"), ("A4", "A3")],
    [("B1", "B3"), ("A4", "A3"), ("A3", "B1"), ("A4", "B1"), ("A1", "A2"),
     ("B4", "A3"), ("A3", "A4"), ("B2", "A4"), ("B4", "A1"), ("B1", "A1")],
]  # fmt: skip


@pytest.mark.parametrize("links", SHARED_ON_628)
def test_two_lines_of_a_dense_diagram_never_share_a_track(links: list[tuple[str, str]]) -> None:
    d = _dense(links)
    assert _shared(d) == [] and shared_tracks(d) == []


def test_no_shared_track_in_many_dense_diagrams() -> None:
    rng = random.Random(16)
    for _ in range(40):
        links = [(a, b) for a, b in (rng.sample(NAMES, 2) for _ in range(16))]
        assert _shared(_dense(links)) == [], links


def test_lines_through_bend_points_that_share_a_track_give_a_notice(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    text = """\
format: 1
lines: right-angle
blocks:
  A: {type: flight, x: 0, y: 0, width: 150, height: 60}
  B: {type: flight, x: 400, y: 0, width: 150, height: 60}
  C: {type: flight, x: 0, y: 300, width: 150, height: 60}
  D: {type: flight, x: 400, y: 300, width: 150, height: 60}
interfaces:
- {id: IF-1, from: A, to: D, name: L1, type: data, route: [[75, 180], [475, 180]]}
- {id: IF-2, from: C, to: B, name: L2, type: data, route: [[75, 180], [475, 180]]}
"""
    (tmp_path / FILE_NAME).write_text(text, encoding="utf-8")
    d = load_blocks(tmp_path / FILE_NAME)
    assert [(a, b) for a, b, _at in shared_tracks(d)] == [("IF-1", "IF-2")]
    assert main(["blocks", "export", str(tmp_path), "--svg"]) == 0
    out = capsys.readouterr().out
    assert "notice: IF-1 and IF-2 share a line at" in out and "Move a block or a bend point" in out
