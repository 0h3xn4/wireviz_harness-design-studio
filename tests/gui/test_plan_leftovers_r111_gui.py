# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The plan leftovers of R111 in the Workbench (R-PLAN-58, R-PLAN-59): the Inspector field
Pigtail lead length of a connector (a number with its unit; a bare number is refused), and the
Types window row New splices start with, whose prefix Insert > Add splice and Split wire at a
splice then use. All names and values are invented EXAMPLE values."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtWidgets import QGroupBox, QWidget

from hds.gui.commands import DocStore, conn_id, wire_id
from hds.gui.inspector import Inspector
from hds.gui.inspector_fields import CONNECTOR_FIELDS, FIELD_TIPS
from hds.gui.main_window import MainWindow
from hds.gui.strings import FIELD_LABELS
from hds.gui.types_dialog import TypesDialog
from hds.meta import ConnectorMeta
from hds.vocabulary import load_types


def test_the_inspector_sets_the_pigtail_lead_length(store: DocStore) -> None:
    """Fails before R111: the length the leads are cut to had no field."""
    keys = [f.key for f in CONNECTOR_FIELDS]
    assert keys.index("pigtail_length") == keys.index("pigtail_splice") + 1
    assert FIELD_LABELS["pigtail_length"] == "Pigtail lead length"
    assert "150 mm or 18 in" in FIELD_TIPS["pigtail_length"]
    ins = Inspector(store)
    store.apply("set-up", lambda d: d.add_connector("J1", "1-9"))
    store.apply(
        "pigtail",
        lambda d: d.meta.connectors.__setitem__(
            "J1", ConnectorMeta(pigtail="MIL-STD-681", pigtail_splice=True)
        ),
    )
    store.select([conn_id("J1")])
    assert ins.set_value("pigtail_length", "150mm")
    assert store.doc.meta.connector("J1").pigtail_length == "150 mm"
    try:  # a bare number: mm or inch cannot be told
        ok = ins.set_value("pigtail_length", "150")
    except Exception as exc:  # noqa: BLE001 - the panel may raise the reason
        assert "150 mm or 18 in" in str(exc)
        ok = False
    assert not ok
    assert store.doc.meta.connector("J1").pigtail_length == "150 mm"  # unchanged
    assert ins.set_value("pigtail_length", "")  # empty removes it
    assert store.doc.meta.connector("J1").pigtail_length is None


def test_the_types_window_sets_the_splice_prefix_and_new_splices_take_it(
    window: MainWindow, qtbot: Any, tmp_path: Path
) -> None:
    """Fails before R111: a new splice was always S<n>."""
    cfg = tmp_path / "config"
    cfg.mkdir()
    dialog = TypesDialog(tmp_path, cfg)
    qtbot.addWidget(dialog)
    asked: list[list[str]] = []
    dialog.confirm = lambda lines: asked.append(lines) or True  # type: ignore[method-assign]
    assert dialog.splice_prefix.text() == "S"  # the shipped one
    box: QWidget | None = dialog.splice_prefix.parentWidget()
    while box is not None and not isinstance(box, QGroupBox):
        box = box.parentWidget()
    assert isinstance(box, QGroupBox) and box is dialog.harness_box  # beside the joint prefix
    assert dialog.splice_prefix_button.accessibleName() == "Set prefix: New splices start with"
    assert not dialog.set_splice_prefix("SP9")  # a digit at the end is refused
    assert "Not changed" in dialog.outcome.text() and not (cfg / "types.json").exists()
    dialog.splice_prefix.setText("SP")
    assert dialog.set_splice_prefix()
    assert any("SP1, SP2" in line for line in asked[-1])
    assert load_types(cfg).splice_prefix == "SP" and dialog.splice_prefix.text() == "SP"
    assert load_types(cfg).joint_prefix == "S"  # the joint prefix stays
    window.set_config_dir(cfg)
    first = window.add_splice()
    assert first == "SP1"
    window.store.apply("set-up", lambda d: d.add_connector("J1", "1"))
    window.store.apply("set-up", lambda d: d.add_connector("J2", "1"))
    window.store.apply("wire", lambda d: d.add_wire(("J1", "1"), ("J2", "1")))
    cable, wire = window.store.doc.wires()[0].cable, window.store.doc.wires()[0].wire
    window.store.select([wire_id(cable, int(wire))])
    assert window.split_wire() == "SP2"  # Split wire at a splice takes it too
