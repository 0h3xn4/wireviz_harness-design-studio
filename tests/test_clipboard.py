# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Copy and paste (`hds.clipboard`): `copy_items` writes the selected connectors, their wires
and the selected cables as a clipboard text (`CLIPBOARD_MARK`, then YAML); `paste_items` reads it
back, strictly, all or nothing, with new free names. Each `.yml` written here parses and renders
with upstream WireViz (rule 3).

All values are EXAMPLE values for the tests, not a real design."""

from __future__ import annotations

import io
import shutil
from contextlib import redirect_stdout
from pathlib import Path

import pytest
import yaml

from hds.adapter import load_harness
from hds.clipboard import (
    CLIPBOARD_LIMIT,
    CLIPBOARD_MARK,
    copy_items,
    paste_items,
    read_clipboard,
)
from hds.yaml_writer import DocError, HarnessDoc
from wireviz import wireviz

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture
def bench(tmp_path: Path) -> Path:
    for name in ("bench.yml", "bench.meta.yaml"):
        shutil.copy(FIX / name, tmp_path / name)
    return tmp_path / "bench.yml"


def state(doc: HarnessDoc) -> tuple[str, str | None]:
    return doc.to_yaml(), doc.to_meta()


def body(text: str) -> dict:  # type: ignore[type-arg]
    data = yaml.safe_load(text)
    assert isinstance(data, dict)
    return data


def test_the_clipboard_text_of_two_connectors(bench: Path) -> None:
    doc = HarnessDoc.load(bench)
    text = copy_items(doc, ["J1", "J2"])
    assert text.startswith(CLIPBOARD_MARK + "\n")
    data = body(text)
    assert list(data) == ["connectors", "cables", "connections", "meta"]
    assert list(data["connectors"]) == ["J1", "J2"]
    assert list(data["cables"]) == ["W1", "W2", "C1"]  # W3 goes to S1, which is not selected
    assert len(data["connections"]) == 4
    assert set(data["meta"]) == {"connectors", "pins", "wires"}  # no waivers, no layout
    assert data["meta"]["wires"]["W1"] == {"1": {"part_id": "WIRE-EX-01", "label": "W1-1"}}


def test_paste_into_the_same_harness_gives_new_names(bench: Path) -> None:
    doc = HarnessDoc.load(bench)
    text = copy_items(doc, ["J1", "J2"])
    new = paste_items(doc, text)
    assert new == ["J3", "J4", "W4", "W5", "C2"]
    w = doc.wire("W4", 1)
    assert (w.from_connector, w.from_pin, w.to_connector, w.to_pin) == ("J3", "1", "J4", "1")
    assert doc.connectors["J3"] == doc.connectors["J1"]
    assert doc.cables["C2"] == doc.cables["C1"]
    assert doc.meta.connector("J3") == doc.meta.connector("J1")
    assert doc.meta.pins["J3"] == doc.meta.pins["J1"]
    assert doc.meta.wire("C2", 1).twisted_group == "TP1"
    assert "J3" not in doc.meta.layout
    doc.save(bench)
    view = load_harness(bench)
    assert {c.id for c in view.connectors()} >= {"J3", "J4"}
    if shutil.which("dot"):
        with redirect_stdout(io.StringIO()):
            wireviz.parse(bench, output_formats=("svg",), output_dir=bench.parent)
        assert "J4" in bench.with_suffix(".svg").read_text(encoding="utf-8")


def test_paste_into_an_empty_harness_keeps_the_names(bench: Path) -> None:
    text = copy_items(HarnessDoc.load(bench), ["J2", "S1"])
    doc = HarnessDoc()
    assert paste_items(doc, text) == ["J2", "S1", "W3"]
    assert doc.connectors["S1"] == {"style": "simple", "type": "Splice"}
    doc.check()


def test_the_next_free_name_keeps_the_letters() -> None:
    doc = HarnessDoc()
    for n in range(1, 7):
        doc.add_connector(f"J{n}", "1")
    doc.add_connector("CON_A", "1")
    text = copy_items(doc, ["J3", "CON_A"])
    assert paste_items(doc, text) == ["J7", "CON_A1"]


def test_a_wire_with_an_open_end_and_a_cable_alone() -> None:
    doc = HarnessDoc()
    doc.add_connector("J1", "2")
    doc.add_connector("J2", "2")
    doc.add_wire(("J1", "1"), None)
    doc.add_wire(("J1", "2"), ("J2", "2"))
    doc.cables["C1"] = {"wirecount": 3, "colors": ["RD", "BK", "WH"]}
    data = body(copy_items(doc, ["J1"], ["C1"]))
    assert list(data["cables"]) == ["C1", "W1"]  # W2 goes to J2, which is not selected
    assert paste_items(doc, copy_items(doc, ["J1"], ["C1"])) == ["J3", "C2", "W3"]
    assert doc.cables["C2"] == doc.cables["C1"]
    doc.check()


def test_a_mate_of_two_selected_connectors_is_copied() -> None:
    doc = HarnessDoc.from_yaml(
        """
connectors:
  J1: {pins: [1]}
  P1: {pins: [1]}
connections:
  - [{J1: [1]}, "==>", {P1: [1]}]
"""
    )
    assert paste_items(doc, copy_items(doc, ["J1", "P1"])) == ["J2", "P2"]
    assert doc.data["connections"][-1] == [{"J2": [1]}, "==>", {"P2": [1]}]
    doc.check()


def test_copy_of_an_unknown_name_says_so(bench: Path) -> None:
    doc = HarnessDoc.load(bench)
    with pytest.raises(DocError, match="no connector X9"):
        copy_items(doc, ["J1", "X9"])
    with pytest.raises(DocError, match="no cable X9"):
        copy_items(doc, [], ["X9"])
    with pytest.raises(DocError, match="Select a connector or a cable"):
        copy_items(doc, [])


GOOD = f"{CLIPBOARD_MARK}\nconnectors:\n  J1: {{pins: [1]}}\n"


@pytest.mark.parametrize(
    "text, why",
    [
        ("connectors: {J1: {pins: [1]}}\n", "no connectors or cables of Harness"),
        (GOOD.replace(CLIPBOARD_MARK, CLIPBOARD_MARK + "2"), "no connectors or cables of Harness"),
        (GOOD + "extra: 1\n", "unknown key extra"),
        (GOOD + "  J2: &a {pins: [1]}\n  J3: *a\n", "alias"),
        (GOOD + "  J1: {pins: [2]}\n", "written twice"),
        (f"{CLIPBOARD_MARK}\n- 1\n", "holds no connectors or cables"),
        (f"{CLIPBOARD_MARK}\nconnectors: {{}}\n", "no connector and no cable"),
        (f"{CLIPBOARD_MARK}\nconnectors: {{J1: 5}}\n", "name with a mapping"),
        (f"{CLIPBOARD_MARK}\nconnectors: {{'a b': {{pins: [1]}}}}\n", "cannot be a name"),
        (GOOD + "connections:\n  - [{J1: [1]}, {W1: [1]}]\n", "names W1, which it does not hold"),
        (GOOD + "connections:\n  - [5]\n", "bad value"),
        (GOOD + "meta: {layout: {J1: {x: 0, y: 0}}}\n", "meta has the unknown key layout"),
        (GOOD + "meta: {pins: {J1: {'7': {level: 5V}}}}\n", "connector J1 has no pin 7"),
        (GOOD + "meta: {pins: {J1: {'1': {colour: RD}}}}\n", "unknown field 'colour'"),
        (f"{CLIPBOARD_MARK}\nconnectors: {{J1: {{pins: [1, 1]}}}}\n", "not a valid harness"),
        (f"{CLIPBOARD_MARK}\nconnectors: [\n", "not valid YAML"),
    ],
)
def test_bad_clipboard_text_says_why_and_changes_nothing(bench: Path, text: str, why: str) -> None:
    doc = HarnessDoc.load(bench)
    before = state(doc)
    with pytest.raises(DocError, match=why):
        paste_items(doc, text)
    assert state(doc) == before


def test_a_clipboard_text_above_the_limit_is_refused() -> None:
    doc = HarnessDoc()
    text = GOOD + "#" * CLIPBOARD_LIMIT
    with pytest.raises(DocError, match="larger than 5 MB"):
        paste_items(doc, text)
    assert doc.connectors == {}


def test_read_clipboard_gives_the_normal_form() -> None:
    clip, side = read_clipboard(f"{CLIPBOARD_MARK}\nconnectors: {{J1: {{pincount: 2}}}}\n")
    assert clip["connectors"] == {"J1": {"pins": [1, 2]}} and side.is_empty()


def test_paste_is_undo_friendly(bench: Path) -> None:
    doc = HarnessDoc.load(bench)
    copy = doc.copy()
    before = state(copy)
    paste_items(doc, copy_items(doc, ["J1"]))
    assert state(copy) == before != state(doc)


def test_a_pasted_joint_stays_a_joint() -> None:
    doc = HarnessDoc()
    doc.add_connector("J1", "2")
    sid = doc.add_solder_joint()
    doc.add_wire(("J1", "1"), (sid, "IN1"))
    assert paste_items(doc, copy_items(doc, ["J1", sid])) == ["J2", "S2", "W2"]
    assert doc.is_joint("S2") and doc.meta.pin("S2", "OUT").termination == "solder"
    doc.check()
