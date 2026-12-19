# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R104 TPL-01 and TPL-09 in the Workbench (R-TPLFIX-04, R-TPLFIX-10).

The Inspector field **Plan side** of a connector (sidecar `plan_side`: near or far, one undo
step; not on a splice or a joint), which the connection overview follows; and the pin face of a
connector whose subtype names no insert: its title says so and the wire side cannot be chosen.
EXAMPLE data only."""

from __future__ import annotations

from typing import Any

from PySide6.QtGui import QStandardItemModel
from PySide6.QtWidgets import QComboBox

from hds.gui import strings as S
from hds.gui.commands import DocStore, conn_id
from hds.gui.inspector import Inspector, set_connector_meta
from hds.gui.overview_view import OverviewView
from hds.gui.pin_face_view import FacePanel
from hds.pin_face import SIDES
from hds.yaml_writer import HarnessDoc


def _harness(doc: HarnessDoc) -> None:
    for cid in ("EX_A", "EX_B", "EX_UNIT"):
        doc.add_connector(cid, "4")
    doc.add_solder_joint(2, 1, "SJ1")
    doc.add_wire(("EX_A", "1"), ("SJ1", "IN1"))
    doc.add_wire(("EX_B", "1"), ("SJ1", "IN2"))
    doc.add_wire(("SJ1", "OUT"), ("EX_UNIT", "1"))


def test_plan_side_is_a_choice_of_a_connector_and_moves_it(qtbot: Any, store: DocStore) -> None:
    store.apply("set-up", _harness)
    inspector = Inspector(store)
    overview = OverviewView(store)
    qtbot.addWidget(overview)
    overview.show()
    sides = {n.id: n.side for n in overview.ov.nodes}  # type: ignore[union-attr]
    assert sides["EX_A"] == sides["EX_B"] == "near" and sides["EX_UNIT"] == "far"
    store.select([conn_id("EX_B")])
    box = inspector.editors["plan_side"]
    assert isinstance(box, QComboBox)
    assert [box.itemText(i) for i in range(box.count())][-2:] == ["near", "far"]
    assert box.toolTip() == S.PLAN_SIDE_TIP
    assert inspector.set_value("plan_side", "far")
    assert store.doc.meta.connector("EX_B").plan_side == "far"
    overview.refresh()
    assert {n.id: n.side for n in overview.ov.nodes}["EX_B"] == "far"  # type: ignore[union-attr]
    store.undo_stack.undo()
    assert store.doc.meta.connector("EX_B").plan_side is None


def test_a_joint_has_no_plan_side(store: DocStore) -> None:
    store.apply("set-up", _harness)
    inspector = Inspector(store)
    store.select([conn_id("SJ1")])
    assert "plan_side" not in inspector.editors


def test_a_face_without_a_known_insert_says_so(qtbot: Any, store: DocStore) -> None:
    def setup(doc: HarnessDoc) -> None:
        doc.add_connector("J1", "4", subtype="EX-SERIES")
        set_connector_meta(doc, "J1", "rows", "1:2 / 3:4")

    store.apply("set-up", setup)
    panel = FacePanel(store, "J1", roles=dict, set_rows=lambda _c: None)
    qtbot.addWidget(panel)
    assert panel.insert is None
    assert panel.picture.title == S.FACE_TITLE_UNKNOWN.format(
        side=S.FACE_SIDES["pin_face"], cid="J1"
    )
    model = panel.side_box.model()
    assert isinstance(model, QStandardItemModel)
    wire = model.item(SIDES.index("wire_side"))
    assert wire is not None and not wire.isEnabled()
    panel.side_box.setCurrentIndex(SIDES.index("socket_face"))
    assert panel.side == "socket_face" and "insert not known" in panel.picture.title
    # a subtype in the team's words: the socket face and the wire side come back
    store.apply("subtype", lambda d: d.set_connector("J1", subtype="Receptacle"))
    panel.refresh()
    assert panel.insert == "socket" and wire.isEnabled()
