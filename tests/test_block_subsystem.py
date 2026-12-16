# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""One subsystem with its partners (roadmap R29, `hds.block_outputs.subsystem_view`,
`blocks export --subsystem NAME`): the subsystem with all it holds, the blocks outside it that it
has interfaces with (pale, with their own subsystem above the name), its interfaces, and no
interface between two partners; laid out by `auto_layout`, so the same file gives the same bytes.
The whole drawing of `blocks export` stays byte for byte as in 6.16.0, but for the jumps where two
lines cross (6.23).

The golden pictures are in `tests/fixtures/blocks/`: `example.svg` (the whole example, as 6.16.0
drew it, with the jumps of 6.23) and `example.Power.svg`. A deliberate change of the drawing
refreshes them with `HDS_UPDATE_GOLDEN=1 pytest tests/test_block_subsystem.py`."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from hds.block_outputs import (
    PARTNER_LEGEND,
    Rect,
    Text,
    auto_layout,
    drawing,
    png,
    subsystem_stem,
    subsystem_view,
    svg,
)
from hds.blocks import FILE_NAME, BlocksError, Diagram, load_blocks
from hds.cli import main

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "src" / "hds" / "examples"
GOLDEN = ROOT / "tests" / "fixtures" / "blocks"
UPDATE = os.environ.get("HDS_UPDATE_GOLDEN") == "1"

SMALL = """\
format: 1
subsystems:
  Power: {}
  Avionics: {}
blocks:
  PCDU: {type: flight, models: [FM], subsystem: Power}
  OBC: {type: flight, models: [FM], subsystem: Avionics}
  Payload: {type: flight, models: [FM]}
  Radio: {type: flight, models: [FM], subsystem: Avionics}
interfaces:
- {id: IF-1, from: PCDU, to: OBC, name: 28 V power, type: power}
- {id: IF-2, from: OBC, to: Payload, name: RS422, type: data}
- {id: IF-3, from: OBC, to: Radio, name: UART, type: data}
- {id: IF-4, from: Payload, to: PCDU, name: 28 V power, type: power}
"""


def _example() -> Diagram:
    return load_blocks(EXAMPLES / FILE_NAME)


def _small(tmp_path: Path) -> Diagram:
    path = tmp_path / FILE_NAME
    path.write_text(SMALL, encoding="utf-8")
    return load_blocks(path)


def _golden(name: str, text: str) -> None:
    path = GOLDEN / name
    if UPDATE:
        path.write_text(text, encoding="utf-8", newline="\n")
    assert path.is_file(), f"{path} is missing: run HDS_UPDATE_GOLDEN=1 pytest {__file__}"
    assert text == path.read_text(encoding="utf-8"), (
        f"{name} differs from the golden picture; if the change is deliberate, refresh it with "
        "HDS_UPDATE_GOLDEN=1 (see the docstring of this test)"
    )


def test_the_view_holds_the_subsystem_its_partners_and_its_interfaces() -> None:
    view = subsystem_view(_example(), "Power")
    d = view.diagram
    assert d.title == "Small satellite with its TVAC setup (EXAMPLE): Power and its partners"
    assert [s.name for s in d.subsystems] == ["Power"]
    assert d.subsystem("Power").parent is None  # type: ignore[union-attr]
    inside = ["PCDU", "Battery", "Solar array"]
    partners = ["OBC", "Transceiver", "Payload", "Chamber feedthrough", "Battery charger"]
    assert [b.name for b in d.blocks] == inside + partners
    assert all(d.block(n).subsystem == "Power" for n in inside)  # type: ignore[union-attr]
    assert all(d.block(n).subsystem is None for n in partners)  # type: ignore[union-attr]
    assert dict(view.partners) == {
        "OBC": "Avionics",
        "Transceiver": "Avionics",
        "Payload": "Payload module",
        "Chamber feedthrough": "TVAC test setup",
        "Battery charger": "",
    }
    ids = [i.id for i in d.interfaces]
    assert ids == ["IF-3", "IF-4", "IF-5", "IF-7", "IF-9", "IF-10", "IF-11", "IF-13", "IF-16"]
    assert d.check() == [p for p in d.check() if p.severity != "error"]


def test_a_nested_subsystem_comes_with_all_it_holds() -> None:
    view = subsystem_view(_example(), "Spacecraft")
    d = view.diagram
    assert [s.name for s in d.subsystems] == ["Spacecraft", "Avionics", "Power", "Payload module"]
    assert d.subsystem("Avionics").parent == "Spacecraft"  # type: ignore[union-attr]
    assert dict(view.partners) == {"Chamber feedthrough": "TVAC test setup", "Battery charger": ""}


def test_an_interface_between_two_partners_is_left_out(tmp_path: Path) -> None:
    view = subsystem_view(_small(tmp_path), "Power")
    assert [b.name for b in view.diagram.blocks] == ["PCDU", "OBC", "Payload"]
    assert [i.id for i in view.diagram.interfaces] == ["IF-1", "IF-4"]  # not IF-2 OBC-Payload
    assert "Radio" not in view.diagram.names()  # a partner of a partner is not drawn


def test_an_unknown_subsystem_or_a_block_name_is_refused() -> None:
    for name in ("Thermal", "OBC"):
        with pytest.raises(BlocksError, match="has no subsystem of that name"):
            subsystem_view(_example(), name)


def test_the_places_of_the_file_do_not_change_the_view() -> None:
    plain = _example()
    placed = plain.with_boxes(auto_layout(plain))
    assert placed.has_layout()
    assert svg(placed, subsystem="Power") == svg(plain, subsystem="Power")
    assert all(b.box is None for b in subsystem_view(placed, "Power").diagram.blocks)


def test_partners_are_pale_with_their_own_subsystem_above_the_name() -> None:
    d = drawing(_example(), subsystem="Power")
    texts = [s for s in d.shapes if isinstance(s, Text)]
    rects = {s.key: s for s in d.shapes if isinstance(s, Rect) and s.key}
    obc = [t.text for t in texts if t.key == "block:OBC"]
    assert obc == ["Avionics", "OBC", "FM · EM · Flatsat"]
    assert [t.text for t in texts if t.key == "block:Battery charger"] == ["Battery charger", "GSE"]
    assert [t.text for t in texts if t.key == "block:PCDU"] == ["PCDU", "FM · EM · QM · Flatsat"]
    assert rects["block:OBC"].fill != rects["block:PCDU"].fill  # the same type, but pale
    assert PARTNER_LEGEND.format(subsystem="Power") in [t.text for t in texts]
    frame = [t for t in texts if t.key == "subsystem:Power"]
    assert frame and frame[0].back is not None  # over the lines that enter the frame


def test_the_whole_drawing_is_unchanged_and_the_view_matches_its_golden_picture() -> None:
    _golden("example.svg", svg(_example()))
    assert "partner" not in svg(_example())
    _golden("example.Power.svg", svg(_example(), subsystem="Power"))


def test_the_same_file_gives_the_same_bytes() -> None:
    assert svg(_example(), subsystem="Avionics") == svg(_example(), subsystem="Avionics")
    assert png(_example(), subsystem="Avionics") == png(_example(), subsystem="Avionics")
    assert png(_example(), subsystem="Avionics") != png(_example())


def test_the_file_name_of_a_subsystem_picture() -> None:
    assert subsystem_stem("Power") == "system.blocks.Power"
    assert subsystem_stem("TVAC test setup") == "system.blocks.TVAC_test_setup"
    assert subsystem_stem("A/B: Ä") == "system.blocks.A_B___"


def test_blocks_export_subsystem_writes_only_that_picture(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    args = ["blocks", "export", str(EXAMPLES), "-o", str(out)]
    assert main([*args, "--subsystem", "Power"]) == 0
    assert sorted(p.name for p in out.iterdir()) == [
        "system.blocks.Power.png",
        "system.blocks.Power.svg",
    ]
    assert (out / "system.blocks.Power.svg").read_text(encoding="utf-8") == svg(
        _example(), subsystem="Power"
    )
    assert (out / "system.blocks.Power.png").read_bytes() == png(_example(), subsystem="Power")
    assert main([*args, "--subsystem", "TVAC test setup", "--svg"]) == 0
    assert (out / "system.blocks.TVAC_test_setup.svg").is_file()
    assert not (out / "system.blocks.TVAC_test_setup.png").exists()
    assert not (out / "system.blocks.svg").exists()  # the whole drawing is not written
    assert main(args) == 0  # without the option: the whole drawing, as before
    assert (out / "system.blocks.svg").read_text(encoding="utf-8") == svg(_example())
    capsys.readouterr()
    assert main([*args, "--subsystem", "OBC"]) == 2
    err = capsys.readouterr().err
    assert "--subsystem OBC" in err and "its subsystems: Spacecraft, Avionics" in err


def test_blocks_export_subsystem_refuses_a_diagram_with_errors(tmp_path: Path) -> None:
    (tmp_path / FILE_NAME).write_text(SMALL.replace("to: Radio", "to: Nowhere"), encoding="utf-8")
    assert main(["blocks", "export", str(tmp_path), "--subsystem", "Power"]) == 1
    assert not list(tmp_path.glob("*.svg"))


def test_the_docs_show_the_option() -> None:
    cli = (ROOT / "docs" / "CLI.md").read_text(encoding="utf-8")
    fmt = (ROOT / "docs" / "BLOCKS_FORMAT.md").read_text(encoding="utf-8")
    assert "--subsystem" in cli and "--subsystem" in fmt
