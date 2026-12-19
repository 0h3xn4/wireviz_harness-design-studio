# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R100 in the Workbench (R-CLBL-07, R-CLBL-08): the Harness tab shows the connector label of the
plan (`MPN [HARNESS:DEVICE:DEVICE CONNECTOR]` by default) as a second line of the block title,
with the whole label in the tooltip; the Config window names the label formats with an example
text each and offers them as you type. EXAMPLE data only."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from hds.config import LABEL_DEFAULT, LABEL_FORMATS
from hds.gui import strings as S
from hds.gui.commands import DocStore
from hds.gui.config_dialog import ConfigDialog
from hds.gui.harness_canvas import HarnessCanvas
from hds.gui.harness_canvas_items import LabelRule
from hds.gui.main_window import MainWindow
from hds.meta import ConnectorMeta
from hds.yaml_writer import HarnessDoc

PARTS = {"EX-CONN-25": {"part_number": "EX-MD25P-02"}}


def _set_up(store: DocStore) -> None:
    def build(d: HarnessDoc) -> None:
        d.add_connector("J1", "1-3", type="EX-MD25")
        d.add_connector("J2", "1-3", type="EX-MD25")
        d.add_splice("S1")
        d.set_connector("J1", mpn="EX-MD25S-01")
        d.meta.connectors["J1"] = ConnectorMeta(mates_device="CDH", mates_connector="J3")
        d.meta.connectors["J2"] = ConnectorMeta(
            mates_device="PCDU", mates_connector="J7", part_id="EX-CONN-25"
        )

    store.apply("Set up", build)


def _canvas(qtbot: Any, store: DocStore) -> HarnessCanvas:
    """A canvas that is not shown: the blocks and their items are there all the same (a shown
    bare canvas right after the golden tests in one worker crashed in PySide's paint)."""
    view = HarnessCanvas(store)
    qtbot.addWidget(view)
    view.resize(900, 600)
    return view


def test_the_block_title_shows_the_label_of_the_plan(qtbot: Any, store: DocStore) -> None:
    _set_up(store)
    view = _canvas(qtbot, store)
    assert all(b.label == "" for b in view.blocks.values())  # no rule: no label line
    plain = view.block("J1").rect().height()
    view.set_label_rule(LabelRule(LABEL_DEFAULT, PARTS, ()))
    j1, j2 = view.block("J1"), view.block("J2")
    assert j1.label == "EX-MD25S-01 [harness:CDH:J3]"  # the WireViz mpn
    assert j2.label == "EX-MD25P-02 [harness:PCDU:J7]"  # the part number of its part
    assert view.block("S1").label == ""  # a splice has no label, as on the plan
    assert j1.label_item is not None and j1.label_item.isVisible()
    assert j1.label_item.text() == j1.label  # the block grows for its label: all of it shows
    assert j1.toolTip() == S.BLOCK_LABEL_TIP.format(label=j1.label)
    assert j1.rect().height() > plain  # one line more: the pin rows move down, nothing overlaps
    assert j1.label_item.y() + j1.label_item.boundingRect().height() <= j1.head + 1
    # a typed label wins, and the block follows an edit of the sidecar (one sync)
    store.apply("label", lambda d: d.meta.connectors.update(
        J1=ConnectorMeta(mates_device="CDH", mates_connector="J3", label="J1 TO CDH (EXAMPLE)")
    ))  # fmt: skip
    assert view.block("J1").label == "J1 TO CDH (EXAMPLE)"


def test_a_long_label_is_shortened_in_the_middle(qtbot: Any, store: DocStore) -> None:
    _set_up(store)
    view = _canvas(qtbot, store)
    long_pattern = "{mpn} [{harness}:{device}:{connector}] " + "EXAMPLE " * 12 + "{id}"
    view.set_label_rule(LabelRule(long_pattern, PARTS, ()))
    block = view.block("J1")
    assert block.label_item is not None
    shown = block.label_item.text()
    assert shown != block.label and "…" in shown
    assert shown.startswith("EX-MD25S-01") and shown.endswith("J1")  # MPN and end stay
    assert block.label_item.boundingRect().width() <= block.rect().width() - 10


def test_the_window_labels_the_blocks_from_its_config(
    window: MainWindow, tmp_path: Path, bench_yml: Path
) -> None:
    folder = tmp_path / "config"
    folder.mkdir()
    (folder / "plan.json").write_text(
        json.dumps({"placeholder": False, "label_format": "harness_device_connector"}),
        encoding="utf-8",
    )
    window.set_config_dir(folder)
    assert window.canvas.label_rule is not None
    assert window.canvas.label_rule.fmt == "harness_device_connector"
    window.set_config_dir(None)  # no config: the default (typed label, else the MPN form)
    assert window.canvas.label_rule is not None
    assert window.canvas.label_rule.fmt == LABEL_DEFAULT


def test_the_config_window_names_the_label_formats(qtbot: Any, tmp_path: Path) -> None:
    d = ConfigDialog(tmp_path)
    qtbot.addWidget(d)
    d.present()
    d.key.setCurrentText("plan.label_format")
    hint = d.hint.text()
    assert "mpn_harness_device_connector (EX-MD25S-01 [H1:CDH:J3])" in hint
    assert "{mpn}" in hint and "{no}" in hint and "default" in hint
    assert d.choices.stringList() == list(LABEL_FORMATS)
    d.key.setCurrentText("plan.label_not_connected")
    assert '["SGND*"]' in d.hint.text() and d.choices.stringList() == []


def test_an_open_file_is_drawn_once_with_its_labels(qtbot: Any, store: DocStore) -> None:
    """While a file opens the canvas waits (`hold`), so that the blocks are made once, with the
    label rule of the new config folder, not twice (REQ-PERF-01: 20,000 wires open in time)."""
    view = _canvas(qtbot, store)
    view.hold()
    _set_up(store)
    view.set_label_rule(LabelRule(LABEL_DEFAULT, PARTS, ()))
    assert view.blocks == {}  # nothing drawn yet
    view.release()
    assert view.block("J1").label == "EX-MD25S-01 [harness:CDH:J3]"
    made = {cid: id(b) for cid, b in view.blocks.items()}
    view.release()  # a second release draws nothing again
    assert {cid: id(b) for cid, b in view.blocks.items()} == made


def test_the_block_label_names_an_open_signal_ground(qtbot: Any, store: DocStore) -> None:
    """R104 TPL-18: an open pin of role signal_ground reads `no SGND` on the default label and
    in {no}; the short name is the team's (plan.json label_not_connected_roles)."""
    from hds.meta import PinMeta

    _set_up(store)
    store.apply("role", lambda d: d.meta.pins.update(J1={"3": PinMeta(role="signal_ground")}))
    view = _canvas(qtbot, store)
    view.set_label_rule(LabelRule(LABEL_DEFAULT, PARTS, ()))
    assert view.block("J1").label == "EX-MD25S-01 [harness:CDH:J3] no SGND"
    view.set_label_rule(LabelRule("{connector} {no}", PARTS, (), {"signal_ground": "0V-S"}))
    assert view.block("J1").label == "J3 no 0V-S"
    assert view.block("J2").label == "J7"


class _CountedEnds(set):  # type: ignore[type-arg]
    """A set of wire ends that counts how often it is gone through."""

    walks = 0

    def __iter__(self) -> Any:
        type(self).walks += 1
        return super().__iter__()


def test_the_labels_go_through_the_wire_ends_once(qtbot: Any, store: DocStore) -> None:
    """R107 (R-BLD-40): the labels of all blocks go through the wire ends of the harness once,
    not once per connector (200 connectors x 40,000 wire ends made each edit of the harness of
    REQ-PERF-01 0.4 s slower, and its timed rename failed CI); the not-connected field is the
    same."""
    _set_up(store)
    store.apply("Wire", lambda d: d.add_wire(("J1", "1"), ("J2", "1")))
    view = _canvas(qtbot, store)
    rule = LabelRule("{id} {no}", PARTS, ("EX_*",))
    store.apply("Signals", lambda d: [d.set_signal(c, "2", "EX_SPARE") for c in ("J1", "J2")])
    ends = _CountedEnds({("J1", "1"), ("J2", "1")})
    view.set_label_rule(rule)
    _CountedEnds.walks = 0
    labels = view.labels(store.doc, ends)
    assert _CountedEnds.walks == 1
    assert labels["J1"] == "J1 no EX_SPARE" and labels["J2"] == "J2 no EX_SPARE"
    assert labels["S1"] == ""
