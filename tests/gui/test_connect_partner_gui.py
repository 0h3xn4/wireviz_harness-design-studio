# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Connect by signal names in the Workbench proposes the pins that match by the partner's name
(roadmap R40, 5.3 REQ-PIN-09), says so in the Match column of each row, and adds only the rows
that the person keeps ticked, in one undo step. The names are EXAMPLE data."""

from __future__ import annotations

from PySide6.QtCore import Qt

from hds.gui import strings as S
from hds.gui.commands import conn_id
from hds.gui.edit_dialogs import ConnectDialog
from hds.gui.main_window import MainWindow
from hds.meta import ConnectorMeta
from hds.yaml_writer import HarnessDoc


def test_the_dialog_shows_the_partner_name_matches(window: MainWindow) -> None:
    def edit(doc: HarnessDoc) -> None:
        doc.add_connector("J1", "1, 2, 3")
        doc.add_connector("J2", "1, 2, 3")
        for cid, names in (("J1", ["PL_TX", "GND", "PL_SYNC"]), ("J2", ["TX", "GND", "CLK"])):
            for pin, name in zip(["1", "2", "3"], names, strict=True):
                doc.set_signal(cid, pin, name)
        doc.meta.connectors["J1"] = ConnectorMeta(mates_device="OBC")
        doc.meta.connectors["J2"] = ConnectorMeta(mates_device="PL")

    window.store.apply("set-up", edit)
    window.store.select([conn_id("J1"), conn_id("J2")])
    dialog = window.connect_by_signals()
    assert isinstance(dialog, ConnectDialog)
    rows = [
        [dialog.tree.topLevelItem(i).text(c) for c in range(5)]  # type: ignore[union-attr]
        for i in range(dialog.tree.topLevelItemCount())
    ]
    assert rows == [
        ["1", "PL_TX", "1", "TX", S.MATCH_WORDS["partner"]],
        ["2", "GND", "2", "GND", S.MATCH_WORDS["equal"]],
    ]
    assert rows[0][4] == "partner name"
    # nothing is added by itself: the person keeps or clears each row, then Add wires
    assert window.store.doc.wires() == []
    dialog.tree.topLevelItem(1).setCheckState(0, Qt.CheckState.Unchecked)  # type: ignore[union-attr]
    steps = window.store.undo_stack.count()
    made = dialog.add()
    assert len(made) == 1 and window.store.undo_stack.count() == steps + 1
    w = window.store.doc.wire(*made[0])
    assert (w.from_connector, w.from_pin, w.to_connector, w.to_pin) == ("J1", "1", "J2", "1")
