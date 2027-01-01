# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""What the device windows share (`hds.gui.device_window`): the columns of a connector and a
pin (`CONNECTOR_KEYS`, `PIN_KEYS`), whether a device exists and the question before it is
replaced (`ask_replace`), the check of a device name (`valid_name`), the tree of connectors
with a tick box each and the text of a box connector (`box_text`).

The base of the device windows (roadmap R137): it imports none of them."""

from __future__ import annotations

import os
import re
from collections.abc import Sequence
from pathlib import Path

from PySide6.QtCore import QModelIndex, QPersistentModelIndex, QSize, Qt
from PySide6.QtWidgets import (
    QMessageBox,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
)

from hds.file_names import windows_device
from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.dialogs import MessageBox
from hds.library import ENTRY_SUFFIXES, LibraryError, check_name

ITEM = Qt.ItemDataRole.UserRole
# The columns of the connector table and of the pin table of `NewDeviceDialog`: the fields of
# `hds.library.DeviceConnector` (`id`, `interface`, the WireViz part, `DEVICE_FIELDS`) and of
# `hds.library.DevicePin`.
CONNECTOR_KEYS = (
    "id", "interface", "type", "subtype", "box_type", "box_gender", "pn", "manufacturer", "mpn",
    "part_id", "icd_doc", "icd_version", "icd_link", "depth_mm", "length_to",
    "max_mating_cycles", "rows", "pigtail",
)  # fmt: skip
# The connector columns that are sidecar fields of the device beyond `DEVICE_FIELDS` (the
# columns of a device table): the pigtail colour code (REC-16), a part field of the connector.
WINDOW_ONLY_KEYS = ("pigtail",)
PIN_KEYS = (
    "pin", "signal", "function", "direction", "level", "role", "current_a", "description",
    "contact_part", "colour", "notes",
)  # fmt: skip
CONNECTOR_WIDTH = len(CONNECTOR_KEYS)
PIN_WIDTH = len(PIN_KEYS)
_PART_KEYS = ("type", "subtype", "pn", "mpn")  # WireViz; manufacturer is WireViz and sidecar

NETLIST_SUFFIXES = (".net",)  # a KiCad netlist; any other file is a device table
_NOT_IN_NAME = re.compile(r"[^A-Za-z0-9_.+-]+")


def device_exists(folder: Path, name: str) -> bool:
    """True when the library folder has an entry file `name` (`.yml` or `.yaml`)."""
    return any((folder / f"{name.strip()}{s}").exists() for s in ENTRY_SUFFIXES)


def ask_replace(parent: QWidget, name: str) -> bool:
    """True when the person replaces the device `name` of the library."""
    box = MessageBox(parent)
    box.setIcon(QMessageBox.Icon.Warning)
    box.setWindowTitle(S.REPLACE_TITLE)
    box.setText(S.REPLACE_TEXT.format(name=name))
    go = box.addButton(S.REPLACE, QMessageBox.ButtonRole.DestructiveRole)
    box.addButton(QMessageBox.StandardButton.Cancel)
    name_controls(box)
    box.exec()
    return box.clickedButton() is go


def valid_name(*texts: str | None) -> str:
    """The first of `texts` that makes a valid device name when each run of other characters
    becomes `_` (a board title "OBC board" gives `OBC_board`). Empty when none does."""
    for text in texts:
        name = _NOT_IN_NAME.sub("_", (text or "").strip()).strip("._")
        if windows_device(name) is not None:  # a board titled "AUX" is not offered as AUX.yml
            continue
        try:
            return check_name(name)
        except LibraryError:
            continue
    return ""


def plain_folder(folder: Path) -> Path:
    """`folder` as a person reads it: `config/../library` of a relative `folder` in
    `config/library.json` shows as `library` beside `config` (VIS7-07). The same folder: when a
    link makes the short form another place, the real path is shown."""
    short = Path(os.path.normpath(folder))
    if short == folder or not folder.exists():  # a folder not made yet: nothing to compare
        return short
    try:
        if short.exists() and os.path.samefile(short, folder):
            return short
    except OSError:
        pass
    return folder.resolve()


class _TableRows(QStyledItemDelegate):
    """Rows of a list as high as the rows of a table of the same style (the New device and
    Edit device tables): the tick boxes of the KiCad import and the Devices lists touched the
    next row at 16 px, so a click ticked the neighbour (VIS7-06)."""

    def sizeHint(
        self, option: QStyleOptionViewItem, index: QModelIndex | QPersistentModelIndex
    ) -> QSize:
        hint = super().sizeHint(option, index)
        widget = option.widget
        style = widget.style() if widget is not None else None
        if style is not None:
            row = style.pixelMetric(QStyle.PixelMetric.PM_HeaderDefaultSectionSizeVertical)
            hint.setHeight(max(hint.height(), row))
        return hint


def _tree(headers: Sequence[str], name: str) -> QTreeWidget:
    tree = QTreeWidget()
    tree.setHeaderLabels(list(headers))
    tree.setRootIsDecorated(False)
    tree.setAccessibleName(name)
    tree.setItemDelegate(_TableRows(tree))
    # each column at least as wide as its header, also before a row fills it: "Box connector"
    # was cut in the 100 px of a default column while no device was chosen (VIS10-18)
    header = tree.header()
    header.ensurePolished()
    for i in range(len(headers) - 1):  # the last column stretches
        header.resizeSection(i, max(header.sectionSize(i), header.sectionSizeHint(i)))
    return tree


def _item(tree: QTreeWidget, key: str) -> QTreeWidgetItem | None:
    """The row of `tree` whose key (the data of column 0) is `key`."""
    for i in range(tree.topLevelItemCount()):
        item = tree.topLevelItem(i)
        if item is not None and item.data(0, ITEM) == key:
            return item
    return None


def _tick(tree: QTreeWidget, key: str, on: bool) -> bool:
    item = _item(tree, key)
    if item is None:
        return False
    item.setCheckState(0, Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
    return True


def _ticked(tree: QTreeWidget) -> list[str]:
    """The keys of the ticked rows of `tree`, in their order."""
    out = []
    for i in range(tree.topLevelItemCount()):
        item = tree.topLevelItem(i)
        if item is not None and item.checkState(0) == Qt.CheckState.Checked:
            out.append(str(item.data(0, ITEM)))
    return out


def _number_text(value: object) -> str:
    """A value of a table cell: `9.5`, `500`, `1.5`; a whole float without `.0`."""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def box_text(meta: object) -> str:
    """The box connector of a device connector: its type and gender (`D-sub 9 male`)."""
    words = [getattr(meta, "box_type", None), getattr(meta, "box_gender", None)]
    return " ".join(str(w) for w in words if w)


def _fit(tree: QTreeWidget) -> None:
    for i in range(tree.columnCount()):
        tree.resizeColumnToContents(i)
