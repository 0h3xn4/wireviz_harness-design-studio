# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The offer to remove a cable that an edit left without wires (REC-11).

When the wires of a cable move into another cable (the wire field Cable of the Inspector, the
Cable column of the Wires tab), the old cable stays in the file with its wire count and no
connection: it is still listed in the BOM and the plan. The Workbench asks once whether to
remove it (Remove, the default, or Keep); it never removes it without a word. The removal is an
undo step of its own, after the move. A cable that had no wires before the edit (a cable of
the library made for wires to come) is not asked about."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtWidgets import QMessageBox, QWidget

from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.commands import DocStore
from hds.gui.dialogs import MessageBox
from hds.yaml_writer import HarnessDoc


def ask_remove(parent: QWidget | None, cables: Sequence[str]) -> bool:
    """True when the person removes the cables `cables`, which have no wires left."""
    box = MessageBox(parent)
    box.setIcon(QMessageBox.Icon.Question)
    box.setWindowTitle(S.EMPTY_CABLES_TITLE)
    if len(cables) == 1:
        box.setText(S.EMPTY_CABLE_TEXT.format(cable=cables[0]))
    else:
        box.setText(S.EMPTY_CABLES_TEXT.format(cables=", ".join(cables)))
    go = box.addButton(S.EMPTY_CABLES_REMOVE, QMessageBox.ButtonRole.AcceptRole)
    keep = box.addButton(S.EMPTY_CABLES_KEEP, QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(go)
    box.setEscapeButton(keep)
    name_controls(box)
    box.exec()
    return box.clickedButton() is go


def left_empty(doc: HarnessDoc, cables: Sequence[str]) -> list[str]:
    """Those of `cables` (the cables that wires left) that the document still holds and that
    have no wire and no shield end now."""
    empty = set(doc.empty_cables())
    return [c for c in dict.fromkeys(cables) if c in doc.cables and c in empty]


def offer_removal(store: DocStore, parent: QWidget | None, cables: Sequence[str]) -> bool:
    """Ask whether to remove those of `cables` that are left without wires, and remove them in
    one undo step when the person says so. True when cables were removed."""
    empty = left_empty(store.doc, cables)
    if not empty:
        return False
    names = ", ".join(empty)
    if not ask_remove(parent, empty):
        store.message.emit(S.EMPTY_CABLES_KEPT.format(cables=names))
        return False

    def edit(doc: HarnessDoc) -> bool:
        for cable in empty:
            doc.remove_cable(cable)
        return True

    if store.apply(S.UNDO_REMOVE_EMPTY_CABLES.format(cables=names), edit) is None:
        return False
    store.message.emit(S.EMPTY_CABLES_REMOVED.format(cables=names))
    return True
