# SPDX-FileCopyrightText: 2027 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""V645-S-01: the long loops over the harnesses of a project give way at each harness, device or
row (`hds.give_way`), so that the Go to… warm-up of the Workbench lets the drawing and the count
go first; the lists they make are the same with a hook and without one, and a hook that raises
stops them. V645-S-03: the rows of a project are kept in less memory, with the same values.

The projects are copies of the flatsat example: EXAMPLE data."""

from __future__ import annotations

import dataclasses
import shutil
from pathlib import Path
from typing import Any

import pytest

from hds.connection_list import BoxPinRow, load_views
from hds.device_pins import DevicePin, block_names, project_pins
from hds.give_way import give_way, giving_way
from hds.signal_rows import SignalRow

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


class _Stop(Exception):
    pass


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


def _all(pins: Any) -> list[object]:
    def fields(o: object) -> tuple[object, ...]:
        return tuple(getattr(o, f.name) for f in dataclasses.fields(o))  # type: ignore[arg-type]

    return [
        [fields(r) for r in pins.connections.rows],
        pins.connections.claims,
        pins.free,
        [fields(r) for r in pins.signals],
        pins.parts,
        [[fields(p) for p in pins.of(d)] for d in pins.devices()],
    ]


def test_give_way_does_nothing_without_a_hook() -> None:
    give_way()  # no hook: nothing happens


def test_the_project_lists_give_way_at_each_harness_and_are_the_same(flatsat: Path) -> None:
    views = load_views(flatsat)
    blocks = block_names(flatsat)
    plain = _all(project_pins(flatsat, views, blocks))
    calls: list[int] = []
    with giving_way(lambda: calls.append(1)):
        hooked = _all(project_pins(flatsat, views, blocks))
    assert hooked == plain
    # the nets, the box pin rows, the signals and the parts: at least once per harness each
    assert len(calls) >= 4 * len(views)
    give_way()  # the hook went with the block
    assert len(calls) >= 4 * len(views)


def test_a_hook_that_raises_stops_the_lists(flatsat: Path) -> None:
    views = load_views(flatsat)

    def stop() -> None:
        raise _Stop

    with pytest.raises(_Stop), giving_way(stop):
        project_pins(flatsat, views, block_names(flatsat))


@pytest.mark.parametrize("row", [BoxPinRow, SignalRow, DevicePin])
def test_the_rows_of_a_project_have_no_dict_each(row: type) -> None:
    """V645-S-03: tens of thousands of them live while a big project is open."""
    assert "__slots__" in vars(row)


def test_a_claimed_pin_keeps_every_value_of_its_row() -> None:
    """The box pin rows are copied with `replace` now (a row has no `__dict__`)."""
    from hds.connection_list import _claims

    a = BoxPinRow("OBC", "J1", "1", "W1.yml", "P1", ("1",), ("X",), "S", kind="FM")
    b = dataclasses.replace(a, harness="W2.yml")
    rows, claims = _claims([a, b])
    assert [dataclasses.replace(r, claimed_by=()) for r in rows] == [a, b]
    assert rows[0].claimed_by == ("W2.yml P1",)
    assert rows[1].claimed_by == ("W1.yml P1",)
    assert len(claims) == 1
