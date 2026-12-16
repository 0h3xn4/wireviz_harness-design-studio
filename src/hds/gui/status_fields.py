# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The permanent fields at the right of the status bar (POL-06): the mode while one is on (Wire
mode, Link mode), what is selected ("2 connectors, 3 wires selected") and the zoom ("100 %").

They only show the state; they hold none and do nothing when clicked. An empty field is hidden,
so that an idle window stays quiet. The numbers use tabular figures, so the fields do not jitter
while the zoom or the selection changes. The texts are in `hds.gui.strings`.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable

from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from hds.gui import strings as S
from hds.gui.commands import split_id
from hds.gui.theme import current_theme, mark

#: the kinds of a selection of the harness and of the block diagram, in the order they are named,
#: with the singular and the plural text
_KINDS: dict[str, tuple[str, str]] = {
    "conn": (S.N_CONNECTOR, S.N_CONNECTORS),
    "cable": (S.N_CABLE, S.N_CABLES),
    "wire": (S.N_WIRE, S.N_WIRES),
    "pin": (S.N_PIN, S.N_PINS),
    "block": (S.N_BLOCK, S.N_BLOCKS),
    "subsystem": (S.N_SUBSYSTEM, S.N_SUBSYSTEMS),
    "interface": (S.N_INTERFACE, S.N_INTERFACES),
}


def selection_text(keys: Iterable[str]) -> str:
    """ "2 connectors, 3 wires selected" for the selection ids of the harness (`conn:J1`,
    `wire:W1:2` …) or the keys of the diagram (`block:OBC` …); "" when nothing is selected."""
    counts = Counter(split_id(k)[0] for k in keys)
    parts = []
    for kind, (one, many) in _KINDS.items():
        n = counts.pop(kind, 0)
        if n:
            parts.append(one if n == 1 else many.format(n=n))
    rest = sum(counts.values())  # a kind not named above: counted as items
    if rest:
        parts.append(S.N_ITEM if rest == 1 else S.N_ITEMS.format(n=rest))
    return S.SELECTED_TEXT.format(what=", ".join(parts)) if parts else ""


def zoom_text(scale: float) -> str:
    """The zoom of a view as a percentage of its drawing size ("100 %")."""
    return S.ZOOM_TEXT.format(n=round(scale * 100))


class StatusFields(QWidget):
    """Mode, selection and zoom: three muted labels at the right of the status bar."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        theme = current_theme()
        box = QHBoxLayout(self)
        box.setContentsMargins(0, 0, theme.space(8), 0)
        box.setSpacing(theme.space(16))
        self.mode = QLabel()
        self.mode.setObjectName("status_mode")
        mark(self.mode, "heading")  # a mode is the one thing that changes what a click does
        self.selection = QLabel()
        self.selection.setObjectName("status_selection")
        self.zoom = QLabel()
        self.zoom.setObjectName("status_zoom")
        for label in (self.selection, self.zoom):
            mark(label, "muted")
            label.setFont(theme.font(numbers=True))
        for label in (self.mode, self.selection, self.zoom):
            label.hide()
            box.addWidget(label)
        self._scale: float | None = None

    @staticmethod
    def _set(label: QLabel, text: str) -> None:
        if label.text() != text:
            label.setText(text)
            label.setAccessibleName(text)
        label.setVisible(bool(text))

    def set_mode(self, text: str) -> None:
        """The mode that is on ("" when none)."""
        self._set(self.mode, text)

    def set_selection(self, keys: Iterable[str]) -> None:
        self._set(self.selection, selection_text(keys))

    def set_zoom(self, scale: float | None) -> None:
        """The zoom of the view of the tab (None: the tab has no zoom)."""
        if scale is not None and self._scale is not None and abs(scale - self._scale) < 1e-6:
            return
        self._scale = scale
        self._set(self.zoom, "" if scale is None else zoom_text(scale))
