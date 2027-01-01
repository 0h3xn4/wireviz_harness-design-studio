# SPDX-FileCopyrightText: 2027 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The core parts of speed batch C of the speed audit of 6.43.1 (SPD-01, SPD-02, SPD-06, SPD-13):
what the window thread asks again and again is worked out once, and gives what the old code gave
(kept here as the oracle):

- SPD-01: `ProjectPins.of` indexes the connection list by device once (Go to… asked every device
  of a 400-harness project through the whole list); Go to… reads a harness again only when its
  bytes or those of its sidecar changed, and makes the rows of the pins, signals and parts once
  per `ProjectPins` (`GoToCache`);
- SPD-02: the Check of the System tab takes the links of each harness from the `VerifyCache` of
  the status (`VerifyCache.parts`, `offer_ties(rows_of=...)`), the lines of the diagram that the
  canvas drew (`_lines` of the same diagram and boxes) and compares only the lines with runs on
  the same or the next track for a shared track;
- SPD-06, SPD-13: `Diagram.path`, `children` and `interfaces_of` are worked out once per
  diagram, and `block_ports` indexes the links and the built connectors by block.

All values are EXAMPLE data."""

from __future__ import annotations

import importlib
import random
import shutil
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import yaml

import hds.block_outputs.routes as routes
import hds.gui.go_to as go_to
from hds.block_harness import device_of, project_library
from hds.block_outputs.jumps import _shared_at, _upright_or_level, shared_tracks
from hds.block_outputs.placement import layout
from hds.block_outputs.router import _runs
from hds.block_outputs.routes import _route_lines
from hds.block_ports import Port, _built, block_ports
from hds.block_tie import offer_ties
from hds.block_verify import VerifyCache, view_parts
from hds.blocks import Block, Diagram, Interface, Subsystem, load_blocks
from hds.connection_list import load_views
from hds.device_pins import device_pins, read_project_pins
from hds.drc.diagram_rules import same_name
from hds.meta.base import interface_text

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


def _generator() -> Any:
    here = str(ROOT / "tests")
    if here not in sys.path:
        sys.path.insert(0, here)
    return importlib.import_module("project_generator")


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


@pytest.fixture(scope="module")
def generated(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A generated project of 30 harnesses (EXAMPLE), read only by the tests."""
    gen = _generator()
    folder = tmp_path_factory.mktemp("generated")
    gen.write(folder, gen.Size(blocks=20, subsystems=3, harnesses=30, pairs=2, open=3))
    return folder


def _near_case(folder: Path) -> Path:
    """The flatsat with one connector that names its device only by case (CHK-04) and one
    without a `mates_connector`: the rows that `device_pins` lists as not counted."""
    meta = folder / "W101.meta.yaml"
    text = meta.read_text(encoding="utf-8")
    assert "mates_device: OBC" in text
    meta.write_text(text.replace("mates_device: OBC", "mates_device: obc", 1), encoding="utf-8")
    return folder


# ---- SPD-01: the pins of each device -------------------------------------------------------------
@pytest.mark.parametrize("kind", ["flatsat", "near case", "generated"])
def test_the_pins_of_each_device_are_those_of_device_pins(
    kind: str, flatsat: Path, generated: Path
) -> None:
    folder = {"flatsat": flatsat, "near case": _near_case(flatsat), "generated": generated}[kind]
    pins = read_project_pins(folder)
    devices = pins.devices()
    assert devices
    asked = [*devices, *(d.lower() for d in devices), *(d.upper() for d in devices), "NOBODY"]
    for device in asked:
        want = device_pins(pins.connections, pins.free, pins.pins, device)
        assert pins.of(device) == want, device
        assert pins.of(device) == want, device  # the second time from the memo
    if kind == "near case":
        assert any("did you mean" in " ".join(r.notes) for d in devices for r in pins.of(d))


def test_the_pins_of_a_device_are_a_new_list_each_time(flatsat: Path) -> None:
    pins = read_project_pins(flatsat)
    rows = pins.of("OBC")
    n = len(rows)
    rows.clear()
    assert len(pins.of("OBC")) == n > 0


# ---- SPD-01: the rows of Go to… -----------------------------------------------------------------
def _rows(targets: list[go_to.Target]) -> list[tuple[object, ...]]:
    return [(t.kind, t.name, t.text, t.where, t.words, t.path, t.items, t.pin) for t in targets]


def _project_targets(folder: Path, cache: go_to.GoToCache | None) -> list[go_to.Target]:
    diagram = load_blocks(folder / "system.blocks.yaml")
    return go_to.project_targets(folder, diagram, None, {}, None, read_project_pins(folder), cache)


def test_go_to_reads_a_harness_again_only_when_it_changed(
    flatsat: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    read: list[str] = []
    original = go_to.read_harness

    def counted(path: Path) -> go_to.HarnessFile:
        read.append(path.name)
        return original(path)

    monkeypatch.setattr(go_to, "read_harness", counted)
    cache = go_to.GoToCache()
    fresh = _rows(_project_targets(flatsat, None))
    n = len(read)
    assert n == len(list(flatsat.glob("*.yml")))
    read.clear()
    assert _rows(_project_targets(flatsat, cache)) == fresh
    assert len(read) == n
    read.clear()
    assert _rows(_project_targets(flatsat, cache)) == fresh
    assert read == []  # nothing changed: nothing is read again
    # a changed sidecar (the same size would not hide it: its bytes are compared)
    meta = flatsat / "W102.meta.yaml"
    text = meta.read_text(encoding="utf-8")
    assert "kind: Flatsat" in text
    meta.write_text(text.replace("kind: Flatsat", "kind: EGSE   ", 1), encoding="utf-8")
    assert _rows(_project_targets(flatsat, cache)) == _rows(_project_targets(flatsat, None))
    read.clear()
    _project_targets(flatsat, cache)
    assert read == []
    # a harness that goes, and one that comes
    (flatsat / "W103.yml").rename(flatsat / "W999.yml")
    read.clear()
    got = _rows(_project_targets(flatsat, cache))
    assert read == ["W999.yml"]
    assert got == _rows(_project_targets(flatsat, None))


def test_go_to_makes_the_rows_of_the_pins_once_per_project_pins(generated: Path) -> None:
    cache = go_to.GoToCache()
    pins = read_project_pins(generated)
    first = cache.pin_rows(generated, pins)
    want = go_to.pin_targets(pins)
    want += go_to.signal_targets(pins.signals, generated)
    want += go_to.part_targets(pins.parts, generated)
    assert _rows(first) == _rows(want)
    again = cache.pin_rows(generated, pins)
    assert again == first and again is not first
    assert all(a is b for a, b in zip(again, first, strict=True))
    other = read_project_pins(generated)  # another object: made again
    assert not all(a is b for a, b in zip(cache.pin_rows(generated, other), first, strict=True))


def test_go_to_keeps_only_the_last_folder(flatsat: Path, generated: Path) -> None:
    cache = go_to.GoToCache()
    _project_targets(flatsat, cache)
    _project_targets(generated, cache)
    assert {p.parent for p in cache._known} == {generated}


# ---- SPD-02: the Check of the System tab --------------------------------------------------------
@pytest.mark.parametrize("kind", ["flatsat", "generated"])
def test_the_parts_of_the_verify_cache_are_those_of_view_parts(
    kind: str, flatsat: Path, generated: Path
) -> None:
    folder = flatsat if kind == "flatsat" else generated
    views = load_views(folder)
    cache = VerifyCache()
    diagram = load_blocks(folder / "system.blocks.yaml")
    cache.verify(diagram, views)
    parts = cache.parts(views)
    assert parts is cache.parts(list(views))  # the same views: not worked out again
    want = view_parts(views)
    assert parts.pins == want.pins
    assert parts.rows == want.rows
    assert parts.rows_of == want.rows_of


def test_tie_by_id_gives_the_same_offer_with_the_links_of_the_check(tmp_path: Path) -> None:
    """A project whose harnesses are tied by name only (Tie by id offers them): the offer with
    the links of the `VerifyCache` is the offer that reads them again."""
    gen = _generator()
    folder = tmp_path / "ties"
    gen.write(folder, gen.Size(blocks=12, subsystems=2, harnesses=16, pairs=1, open=2))
    for meta in sorted(folder.glob("*.meta.yaml"))[:6]:
        data = yaml.safe_load(meta.read_text(encoding="utf-8"))
        data["harness"].pop("implements", None)
        meta.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    views = load_views(folder)
    diagram = load_blocks(folder / "system.blocks.yaml")
    cache = VerifyCache()
    result = cache.verify(diagram, views)
    want = offer_ties(folder, diagram, views)
    got = offer_ties(folder, diagram, views, result, cache.parts(views).rows_of)
    assert want.ties  # Tie by id has something to offer
    assert got.lines == want.lines
    assert got.ties == want.ties
    assert [x.text() for x in got.left] == [x.text() for x in want.left]
    assert got.plan.writes == want.plan.writes


# ---- SPD-06, SPD-13: the structure of the diagram ------------------------------------------------
def _old_path(d: Diagram, name: str) -> tuple[str, ...]:
    if d.subsystem(name) is not None and d.in_loop(name):
        return ()
    out: list[str] = []
    here = d.parent_of(name)
    while here is not None and here not in out and d.subsystem(here) is not None:
        out.append(here)
        if d.in_loop(here):
            break
        here = d.parent_of(here)
    return tuple(reversed(out))


def _old_children(d: Diagram, subsystem: str | None) -> tuple[Block | Subsystem, ...]:
    def holder(name: str) -> str | None:
        p = _old_path(d, name)
        return p[-1] if p else None

    subs = tuple(s for s in d.subsystems if holder(s.name) == subsystem)
    blocks = tuple(b for b in d.blocks if holder(b.name) == subsystem)
    return (*subs, *blocks)


def _old_interfaces_of(d: Diagram, block: str) -> tuple[Interface, ...]:
    return tuple(i for i in d.interfaces if block in i.ends and i.from_block != i.to_block)


def _random_diagram(seed: int) -> Diagram:
    """Subsystems in a tree with a loop and an unknown parent, blocks in them, at the top and in
    an unknown subsystem, links between them, loops on one block and links to unknown blocks."""
    rnd = random.Random(seed)
    subs = {f"S{k}": {"x": 0, "y": 0, "width": 10, "height": 10} for k in range(8)}
    for k in range(1, 8):
        subs[f"S{k}"]["parent"] = f"S{rnd.randrange(k)}"
    subs["S6"]["parent"], subs["S7"]["parent"] = "S7", "S6"  # a loop
    subs["S5"]["parent"] = "GONE"  # an unknown subsystem
    blocks: dict[str, Any] = {}
    for k in range(30):
        b: dict[str, Any] = {"type": "obc", "x": 0, "y": 0, "width": 10, "height": 10}
        where = rnd.choice([None, "NOWHERE", *subs])
        if where is not None:
            b["subsystem"] = where
        blocks[f"B{k}"] = b
    names = [*blocks, "GHOST"]
    links = [
        {"id": f"IF-{k}", "from": rnd.choice(names), "to": rnd.choice(names), "type": "data"}
        for k in range(60)
    ]
    links.append({"id": "IF-L", "from": "B1", "to": "B1", "type": "data"})
    return Diagram.from_dict(
        {"format": 1, "subsystems": subs, "blocks": blocks, "interfaces": links}
    )


def _diagrams(flatsat: Path, generated: Path) -> list[Diagram]:
    return [
        load_blocks(flatsat / "system.blocks.yaml"),
        load_blocks(generated / "system.blocks.yaml"),
        Diagram(),
        *(_random_diagram(seed) for seed in range(5)),
    ]


def test_the_structure_of_a_diagram_is_the_walk_of_before(flatsat: Path, generated: Path) -> None:
    for d in _diagrams(flatsat, generated):
        names = [*(s.name for s in d.subsystems), *(b.name for b in d.blocks), "GHOST", ""]
        for name in names:
            assert d.path(name) == _old_path(d, name), name
            assert d.path(name) == _old_path(d, name), name  # from the memo
            assert d.interfaces_of(name) == _old_interfaces_of(d, name), name
        for sub in [None, *(s.name for s in d.subsystems), "GONE", "NOWHERE"]:
            assert d.children(sub) == _old_children(d, sub), sub
            assert d.children(sub) == _old_children(d, sub), sub


def test_a_changed_diagram_does_not_keep_the_structure_of_before(flatsat: Path) -> None:
    d = load_blocks(flatsat / "system.blocks.yaml")
    assert d.path("OBC") == ("Flatsat table", "Avionics")
    assert [b.name for b in d.children("Avionics") if isinstance(b, Block)] == ["TRX", "OBC"]
    obc = d.block("OBC")
    assert obc is not None
    moved = d.update_block(replace(obc, subsystem="Payload"))  # a new object, its own memos
    assert moved.path("OBC") == ("Flatsat table", "Payload")
    assert [b.name for b in moved.children("Avionics") if isinstance(b, Block)] == ["TRX"]
    assert d.path("OBC") == ("Flatsat table", "Avionics")
    assert moved.interfaces_of("OBC") == d.interfaces_of("OBC")


def _old_block_ports(
    diagram: Diagram, library: Any, verification: Any, model: str | None
) -> dict[str, tuple[Port, ...]]:
    """`block_ports` of 6.43.1 (the oracle)."""

    def end(i: Interface, block: str) -> int | None:
        if i.from_block == block:
            return 0
        if i.to_block == block:
            return 1
        return None

    built = _built(diagram, verification, model)
    out: dict[str, tuple[Port, ...]] = {}
    for b in diagram.blocks:
        names: list[tuple[str, str | None, bool]] = []
        device = device_of(diagram, b.name, library)
        if device is not None:
            names = [
                (e.connector, interface_text(e.connector_meta.interface), True)
                for e in device.entries
            ]
        known = {n for n, _, _ in names}
        names += sorted((c, None, False) for blk, c in built if blk == b.name and c not in known)
        if not names:
            continue
        mine = [i for i in diagram.interfaces if end(i, b.name) is not None]
        ports = []
        for connector, iface, on_device in names:
            ids, files = built.get((b.name, connector), ([], []))
            by_name = [i.id for i in mine if same_name(iface, i.name)]
            links = tuple(dict.fromkeys([*ids, *by_name]))
            ports.append(Port(b.name, connector, iface, links, tuple(ids), tuple(files), on_device))
        out[b.name] = tuple(ports)
    return out


@pytest.mark.parametrize("kind", ["flatsat", "generated"])
def test_the_ports_of_the_blocks_are_those_of_before(
    kind: str, flatsat: Path, generated: Path
) -> None:
    folder = flatsat if kind == "flatsat" else generated
    diagram = load_blocks(folder / "system.blocks.yaml")
    views = load_views(folder)
    result = VerifyCache().verify(diagram, views)
    library = project_library(folder, folder / "config")
    for lib in (library, None):
        for v in (result, None):
            for model in (None, "", "Flatsat"):
                want = _old_block_ports(diagram, lib, v, model)
                assert block_ports(diagram, lib, v, model) == want
    loop = Diagram.from_dict(
        {
            **diagram.to_dict(),
            "interfaces": [
                *diagram.to_dict().get("interfaces", []),
                {
                    "id": "IF-LOOP",
                    "from": diagram.blocks[0].name,
                    "to": diagram.blocks[0].name,
                    "type": "data",
                },
            ],
        }
    )
    assert block_ports(loop, library, None, None) == _old_block_ports(loop, library, None, None)


# ---- SPD-02: the lines that share a track --------------------------------------------------------
def _old_shared_tracks(diagram: Diagram) -> list[tuple[str, str, str]]:
    """`shared_tracks` of 6.43.1: every two lines compared (the oracle)."""
    found = _route_lines(diagram, layout(diagram))
    out: list[tuple[str, str, str]] = []
    for n, (i, p, _) in enumerate(found):
        mine = [r for r in _runs(p) if _upright_or_level(r, p)]
        for k, q, _ in found[n + 1 :]:
            hit = _shared_at(mine, [r for r in _runs(q) if _upright_or_level(r, q)])
            if hit is not None:
                out.append((i.id, k.id, f"{round(hit[0])}, {round(hit[1])}"))
    return out


def _tracks_diagram(seed: int, square: bool) -> Diagram:
    """Blocks on a grid and links through bend points on a few shared tracks: many lines share
    a track, some only nearly (EXAMPLE)."""
    rnd = random.Random(seed)
    blocks = {
        f"B{k}": {
            "type": "obc",
            "x": 200 * (k % 6),
            "y": 160 * (k // 6),
            "width": 120,
            "height": 60,
        }
        for k in range(24)
    }
    links = []
    for k in range(40):
        a, b = rnd.sample(sorted(blocks), 2)
        y = rnd.choice([130, 133, 290, 450, 455.5]) + rnd.choice([0, 0, 0.5, 7])
        x0, x1 = sorted(rnd.sample(range(0, 1100, 50), 2))
        route = [[x0, y], [x1, y]] if rnd.random() < 0.8 else []
        link = {"id": f"IF-{k}", "from": a, "to": b, "type": "data"}
        if route:
            link["route"] = route
        links.append(link)
    raw = {"format": 1, "blocks": blocks, "interfaces": links}
    if square:
        raw["lines"] = "right-angle"
    return Diagram.from_dict(raw)


def test_the_lines_that_share_a_track_are_those_of_every_two_lines(
    flatsat: Path, generated: Path
) -> None:
    diagrams = [
        load_blocks(flatsat / "system.blocks.yaml"),
        load_blocks(generated / "system.blocks.yaml"),
        *(_tracks_diagram(seed, square) for seed in range(6) for square in (False, True)),
    ]
    shared = 0
    for d in diagrams:
        want = _old_shared_tracks(d)
        assert shared_tracks(d) == want
        shared += len(want)
    assert shared > 20  # the diagrams have many lines that share a track


def test_the_lines_of_the_same_diagram_are_not_routed_again(
    generated: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw = load_blocks(generated / "system.blocks.yaml").to_dict()
    d = Diagram.from_dict({**raw, "lines": "right-angle"})
    first = routes._lines(d, layout(d))
    assert first == routes._route_lines(d, layout(d))
    routed: list[int] = []
    original = routes._route_lines
    monkeypatch.setattr(routes, "_route_lines", lambda *a: routed.append(1) or original(*a))
    again = routes._lines(Diagram.from_dict({**raw, "lines": "right-angle"}), layout(d))
    assert again == first and routed == []  # an equal diagram: the lines of before
    again[0][1].append((0.0, 0.0))  # a copy: what a caller does to it stays with the caller
    assert routes._lines(d, layout(d)) == first
    moved = d.move([d.blocks[0].name], 30, 20)
    assert routes._lines(moved, layout(moved)) == original(moved, layout(moved))
    assert routed == [1]
    other = replace(d, types=replace(d.types))  # other types: routed again
    routes._lines(other, layout(other))
    assert routed == [1, 1]
