# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The adapter: WireViz harness plus sidecar plus config, read only."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hds.adapter import HarnessError, SnapshotView, load_harness, snapshot, view_of
from hds.config import ConfigError, load_config
from hds.meta import Meta, MetaError, load_meta
from wireviz.Harness import Harness

FIX = Path(__file__).parent / "fixtures"


def test_load_gives_the_real_wireviz_harness_and_the_sidecar() -> None:
    v = load_harness(FIX / "bench.yml")
    assert isinstance(v.harness, Harness)
    assert [c.id for c in v.connectors()] == ["J1", "J2", "S1"]
    j1 = v.connector("J1")
    assert j1 is not None and j1.signals["1"] == "+28V" and j1.meta.mates_device == "OBC (EXAMPLE)"
    assert j1.pin("1").direction == "out" and j1.pin(1).current_a == 1.0
    s1 = v.connector("S1")
    assert s1 is not None and s1.is_splice
    wires = {w.id: w for w in v.wires()}
    assert set(wires) == {"W1:1", "W2:1", "C1:1", "C1:2", "W3:1"}
    w = wires["C1:2"]
    assert (w.from_connector, w.from_pin, w.to_connector, w.to_pin) == ("J1", "4", "J2", "4")
    assert w.colour == "GN" and w.gauge == "0.25" and w.gauge_unit == "mm²" and w.length == 1.2
    assert w.meta.twisted_group == "TP1"
    assert v.meta.waivers[0].rule_id == "wire-direction"
    assert v.signal_of("J2", "5") == "SHLD"


def test_no_sidecar_is_an_empty_sidecar(tmp_path: Path) -> None:
    (tmp_path / "h.yml").write_text((FIX / "bench.yml").read_text())
    v = load_harness(tmp_path / "h.yml")
    assert v.meta.is_empty() and v.connector("J1").pin("1").direction is None  # type: ignore[union-attr]


def test_wireviz_errors_come_back_as_harness_errors() -> None:
    with pytest.raises(HarnessError, match="not found"):
        view_of(
            {
                "connectors": {"X": {"pincount": 2}},
                "cables": {"W": {"wirecount": 1}},
                "connections": [[{"X": [3]}, {"W": [1]}, {"X": [1]}]],
            }
        )


@pytest.mark.parametrize(
    "raw, message",
    [
        ({"connectors": {"J1": {"depth": 3}}}, "unknown field 'depth'"),
        ({"pins": {"J1": {"1": {"direction": "up"}}}}, "give one of in, out, bidir"),
        ({"wires": {"W1": {"1": {"strip_a_mm": "five"}}}}, "give a number"),
        ({"waivers": [{"rule_id": "x", "target": "W1:1", "reason": "  "}]}, "written reason"),
        ({"layout": {"J1": {"x": 1}}}, "give x and y"),
        ({"colour": 1}, "unknown key 'colour'"),
    ],
)
def test_the_sidecar_schema_is_strict(raw: object, message: str) -> None:
    with pytest.raises(MetaError, match=message):
        Meta.from_dict(raw)


def test_the_sidecar_round_trips(tmp_path: Path) -> None:
    m = load_meta(FIX / "bench.meta.yaml")
    assert Meta.from_dict(m.to_dict()).to_dict() == m.to_dict()


def test_config_files_and_the_placeholder_flag(tmp_path: Path) -> None:
    (tmp_path / "derating.json").write_text(
        json.dumps({"placeholder": True, "contact_current_factor": 0.5})
    )
    (tmp_path / "parts.json").write_text(json.dumps({"parts": []}))
    c = load_config(tmp_path)
    assert c.file("derating").present and not c.file("derating").usable
    assert c.file("parts").usable and c.file("parts").values() == {"parts": []}
    assert not c.file("emc").present and not c.file("emc").usable
    (tmp_path / "emc.json").write_text("[1]")
    with pytest.raises(ConfigError, match="emc.json"):
        load_config(tmp_path)


def test_a_snapshot_gives_the_same_view_as_the_harness() -> None:
    """The snapshot of the plan and its check (REQ-PERF-01) keeps each list; it must give what
    the view gives."""
    view = load_harness(FIX / "bench.yml")
    snap = snapshot(view)
    assert isinstance(snap, SnapshotView) and snapshot(snap) is snap
    assert snap.connectors() == view.connectors()
    assert snap.wires() == view.wires() and snap.cables() == view.cables()
    assert snap.connector("J2") == view.connector("J2") and snap.connector("X9") is None
    for cid, pin in [*view.ends(), ("J1", "9"), ("X9", "1"), (None, None)]:
        assert snap.signal_of(cid, pin) == view.signal_of(cid, pin)
    assert snap.name == view.name and snap.meta is view.meta
