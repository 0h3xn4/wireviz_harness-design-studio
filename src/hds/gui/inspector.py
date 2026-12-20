# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The panel on the right: it edits what is selected.

- one connector: name, type, subtype, its notes (the WireViz `notes`, drawn below it), then its
  pin table at once (`hds.gui.pin_table.PinTablePanel`: pin, pin label, the sidecar pin fields
  and the pin notes; edit a cell or paste a block from a spreadsheet, one undo step each), then
  the sidecar fields (`ConnectorMeta`, with the interface name of a device connector); a splice
  also has its termination (crimp splice, solder joint, a termination of the project or not
  set: the sidecar `termination` of its pin 1), and a joint the termination of all its pins; a
  solder joint (pins IN… and OUT…) also has the buttons "Add input" and "Add output" under its
  pin table (`hds.gui.commands.change_joint_pins`, one undo step each);
- one pin: signal and the sidecar fields (`PinMeta`, with the description); the field `shared`
  is the check box "Shared by design" (ticked: `shared: true`; not ticked: no key);
- one or more wires: cable, signal, colour, gauge, length and the sidecar fields (`WireMeta`).
  With more than one wire, a value goes to all of them; a new cable name moves the wires into
  that cable. "Edit cable" selects the cable of the wires;
- one cable: the WireViz `shield` (yes or no) and the sidecar data of the shield ends
  (`wires.<cable>.s`);
- one connector (after its pins) or one cable (after its shield): its accessories (the
  WireViz `additional_components`: backshells, sleeving, heat shrink, labels), one row each:
  type, subtype, quantity, unit, multiplier (a choice of the words that WireViz knows for a
  connector or a cable) and the part fields. Type a type in the empty last row to add one;
  clear its type to remove it; paste a block from a spreadsheet. WireViz lists each one in its
  BOM (roadmap R6, REQ-ACC-01);
- nothing (and the harness is not empty): the label of the harness (sidecar `harness.label`,
  REQ-LABEL-01), its kind (sidecar `harness.kind`: FM, EM, QM, Flatsat, TVAC or not set), the
  interfaces of the block diagram that it implements (sidecar `harness.implements`, ids
  separated by commas, with what each one is: "IF-3: OBC ↔ Payload, RS422 data", and the button
  "Show in block diagram", signal `diagram_requested`; roadmap R26),
  the requirement IDs of the harness (sidecar `harness.reqs`), the own fields of the harness
  (sidecar `harness.fields`, roadmap R74: one row per field of `harness_fields` of
  `config/types.json` that its kind has, and a marked row for a value of a field it does not
  have; `hds.gui.harness_fields`), and
  the WireViz `metadata` of the `.yml` (`hds.gui.metadata`): title, part
  number, company, description, notes, the HTML template and its sheet size, and the tables
  Authors and Revisions. An empty field removes the key;
- a connector also has the button "Pin table…": it opens the same pin table in a larger window
  (`hds.gui.pin_table`, signal `pin_table_requested`);
- one connector (after its notes, not a splice or a joint) and the pins of one connector with
  rows (on top): the pin face (`hds.gui.pin_face_view.FacePanel`, roadmap R101): the picture of
  its face from the sidecar `rows`, always titled with the side it shows, or "No face rows
  given" and "Set rows…", which goes to the field Pin rows.

When the panel is narrower than a label and its field (a large text size), the field goes
below its label (`QFormLayout.WrapLongRows`), so the panel never needs more width than that.

The requirement IDs (`reqs`, roadmap R20) of the harness, a connector and a wire are one text
field each: the IDs with a comma between them (`REQ-PWR-010, REQ-EMC-020`), copied from the
requirement tool; nothing is looked up.

Every edit is one `store.apply` (one undo step). An empty field means "not given": the panel
never fills in a default. Two read-only helps:
- with a reviewed `parts.json` (`hds.config.reviewed_parts`), the Part field lists its parts and
  tells what the chosen one is (description, maker, approval, ratings); a part ID that is not
  in the list can still be typed;
- for a pin with no stated direction, the empty choice of Direction shows the direction that
  the rules read from the signal name, as `out (auto)`. It is not written to the sidecar: choose
  `out` to state it;
- for a pin with no stated role, the empty Role field shows the role that the reviewed
  `role_map` of `config/naming.json` gives its signal name, as `return (auto)`
  (`hds.config.role_map`, REQ-GUI-19). It is not written to the sidecar, and the rules and the
  outputs do not read it: type the role to state it."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, fields, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import (
    QAbstractItemModel,
    QEvent,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import QKeyEvent, QKeySequence, QPaintEvent, QResizeEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractScrollArea,
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionButton,
    QStyleOptionComboBox,
    QStyleOptionViewItem,
    QStylePainter,
    QVBoxLayout,
    QWidget,
)

from hds.blocks import Diagram
from hds.gui import metadata
from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.cell_table import CellModel, CellTable
from hds.gui.commands import (
    DocStore,
    apply_pigtail_colours,
    cable_field_message,
    cable_id,
    change_joint_pins,
    conn_id,
    length_entry,
    length_text,
    pin_id,
    split_id,
    wire_id,
)
from hds.gui.dialogs import breakable, part_details, parts_for
from hds.gui.harness_fields import HarnessFieldRows
from hds.gui.lookup import auto_direction, auto_role
from hds.gui.pin_face_view import FacePanel
from hds.gui.theme import current_theme, mark
from hds.meta import (
    DIRECTIONS,
    KIND_NAMES,
    KINDS,
    LENGTH_TO,
    PLAN_SIDES,
    TERMINATIONS,
    ConnectorMeta,
    FieldValue,
    HarnessMeta,
    MetaError,
    PinMeta,
    WireMeta,
    field_value,
    with_field_value,
)
from hds.vocabulary import SHIPPED, Types
from hds.yaml_writer import (
    ACCESSORY_KEYS,
    QTY_MULTIPLIERS,
    SHIELD_FIELDS,
    DocError,
    HarnessDoc,
)

if TYPE_CHECKING:
    from hds.gui.pin_table import PinTablePanel

CHOICES: dict[str, tuple[str, ...]] = {
    "direction": DIRECTIONS,
    "termination": TERMINATIONS,
    "length_to": LENGTH_TO,
    "plan_side": PLAN_SIDES,
}
LABELS = S.FIELD_LABELS
MIXED = S.MIXED
AUTO = S.AUTO
YES_NO = (S.YES, S.NO)
TRUE_WORDS = ("true", "yes")
FALSE_WORDS = ("false", "no")
#: The text of each harness kind in its choice box.
KIND_TEXTS = {k: S.KIND_ITEM.format(kind=k, name=KIND_NAMES[k]) for k in KINDS}


def label_of(key: str) -> str:
    return LABELS.get(key, key.replace("_", " ").capitalize())


@dataclass(frozen=True)
class Field:
    key: str
    choices: tuple[str, ...] | None = None
    number: type | None = None  # float or int: the text is read as a number
    texts: dict[str, str] | None = None  # the text shown for a choice (default: the choice)
    empty: str = S.NOT_GIVEN  # the text of the empty choice (AUD-61: never an empty box)
    boolean: bool = False  # true or false: a check box (the text "true" or "false" in a table)
    listed: bool = False  # a list of texts (the requirement IDs `reqs`), typed as "A, B"

    def value(self, text: str) -> Any:
        """The value of the text typed; None for an empty field."""
        text = text.strip()
        if not text:
            return None
        if self.listed:  # "REQ-1, REQ-2" -> ["REQ-1", "REQ-2"]
            return [t.strip() for t in text.split(",") if t.strip()] or None
        if self.boolean:
            word = text.casefold()
            if word in TRUE_WORDS or word in FALSE_WORDS:
                return word in TRUE_WORDS
            raise DocError(S.NOT_TRUE_FALSE.format(label=label_of(self.key), text=text))
        if self.number is not None:
            try:
                return self.number(text)
            except ValueError:
                kind = S.A_WHOLE_NUMBER if self.number is int else S.A_NUMBER
                raise DocError(
                    S.NOT_A_NUMBER.format(label=label_of(self.key), text=text, kind=kind)
                ) from None
        return text


def _meta_fields(cls: type) -> list[Field]:
    out = []
    for f in fields(cls):
        kind = str(f.type)
        number: type | None = (
            int if kind.startswith("int") else (float if kind.startswith("float") else None)
        )
        out.append(
            Field(
                f.name,
                CHOICES.get(f.name),
                number,
                boolean=kind.startswith("bool"),
                listed=kind.startswith("tuple"),
            )
        )
    return out


# `joint` is not a field: "Add solder joint…" and "Treat as solder joint" (the menu of a block)
# set it, and a joint shows the termination field of a splice
# The WireViz part fields of a connector and of a cable (the drawing and the BOM): field key ->
# WireViz key. The sidecar has its own `manufacturer` and `part_id` (G1: an example is made in
# the Workbench, every field of it).
PART_KEYS = {"bom_pn": "pn", "bom_manufacturer": "manufacturer", "bom_mpn": "mpn"}
CONNECTOR_FIELDS = [
    Field("id"),
    Field("type"),
    Field("subtype"),
    *(Field(k) for k in PART_KEYS),
    Field("connector_notes"),  # the WireViz `notes` of the connector
    *(f for f in _meta_fields(ConnectorMeta) if f.key != "joint"),
]
# the pin table in the panel shows all its rows: the panel scrolls, the table never scrolls inside
# it (a wheel over the table scrolled the table, not the panel, and showed one row: VIS4-26)
PIN_ROWS = 100_000
PIN_FIELDS = [Field("signal"), *_meta_fields(PinMeta)]
WIRE_FIELDS = [
    Field("cable"),
    Field("signal"),
    Field("colour"),
    Field("gauge"),
    Field("length"),
    *_meta_fields(WireMeta),
]
CABLE_FIELDS = [
    Field("cable_type"),
    *(Field(k, listed=True) for k in PART_KEYS),  # a bundle: one value for each wire, "A, B"
    Field("shield", YES_NO),
    *(Field(k) for k in SHIELD_FIELDS),
]
# The fields of a wire that belong to its whole cable (WireViz `gauge` and `length`).
CABLE_KEYS = ("gauge", "length")
# The fields of the harness itself: field key -> key of `HarnessMeta`.
HARNESS_KEYS = {
    "harness_label": "label",
    "harness_kind": "kind",
    "harness_implements": "implements",
    "harness_reqs": "reqs",
}
# The WireViz metadata of the harness: field key -> path in `metadata` (`hds.gui.metadata`).
METADATA_KEYS: dict[str, tuple[str, ...]] = {
    **{k: (k,) for k in metadata.TEXT_KEYS},
    "template_name": ("template", "name"),
    "template_sheetsize": ("template", "sheetsize"),
}
HARNESS_FIELDS = [
    Field("harness_label"),
    Field("harness_kind", KINDS, texts=KIND_TEXTS, empty=S.NOT_SET),
    Field("harness_implements"),
    Field("harness_reqs", listed=True),
    *(Field(k) for k in metadata.TEXT_KEYS),
    Field("template_name", metadata.templates()),
    Field("template_sheetsize", metadata.sheet_sizes()),
]
# The termination of a splice (the sidecar `termination` of its pin 1), after its subtype.
SPLICE_FIELD = Field(
    "splice_termination", TERMINATIONS, texts=dict(S.SPLICE_TERMINATIONS), empty=S.NOT_SET
)
# a splice or joint is no end of the harness: it has no Plan side
SPLICE_FIELDS = [
    *CONNECTOR_FIELDS[:3],
    SPLICE_FIELD,
    *(f for f in CONNECTOR_FIELDS[3:] if f.key != "plan_side"),
]
#: The columns of the accessories table: the headers of `ACCESSORY_KEYS`.
ACCESSORY_COLUMNS = S.ACCESSORY_COLUMNS
ACCESSORY_ROWS = 4  # the rows of the accessories table before it scrolls
FIELD_TIPS = {
    "template_name": S.TEMPLATE_TIP,
    "template_sheetsize": S.SHEETSIZE_TIP,
    "harness_kind": S.KIND_TIP,
    "harness_implements": S.IMPLEMENTS_TIP,
    "mates_harness": S.MATES_HARNESS_TIP,
    "splice_termination": S.SPLICE_TERMINATION_TIP,
    "shared": S.SHARED_TIP,
    "connector_notes": S.CONNECTOR_NOTES_TIP,
    **{k: S.BOM_PART_TIP for k in PART_KEYS},
    "cable_type": S.CABLE_TYPE_TIP,
    "reqs": S.REQS_TIP,
    "harness_reqs": S.REQS_TIP,
    "pigtail": S.PIGTAIL_TIP,
    "pigtail_splice": S.PIGTAIL_SPLICE_TIP,
    "pigtail_length": S.PIGTAIL_LENGTH_TIP,
    "plan_side": S.PLAN_SIDE_TIP,
    "icd_order": S.ICD_ORDER_TIP,
    "icd_note": S.ICD_NOTE_TIP,
    "box_name": S.BOX_NAME_TIP,
}


def _record(cls: Any, path: str, old: Any, key: str, value: Any) -> Any:
    raw = old.to_dict()
    if value is None:
        raw.pop(key, None)
    else:
        raw[key] = value
    return cls.read(path, raw)


# the place of a value in the sidecar file in front of a `MetaError` (`connectors.J1.rows: `,
# `wires.W1.2.strip_b_mm: `, `harness.kind: `): no word for people in the Inspector (HF7-18)
_META_PATH = re.compile(r"^(?:harness|connectors|pins|wires)(?:\.[^:]+)?: ")


def without_path(message: str) -> str:
    """`message` of a `MetaError` without the sidecar path in front (`connectors.J1.rows: give
    …` becomes `give …`); another message stays as it is."""
    return _META_PATH.sub("", message, count=1)


def set_connector_meta(doc: HarnessDoc, cid: str, key: str, value: Any) -> None:
    if cid not in doc.connectors:
        raise DocError(S.NO_CONNECTOR.format(cid=cid))
    rec = _record(ConnectorMeta, f"connectors.{cid}", doc.meta.connector(cid), key, value)
    missing = rec.rows.missing(doc.pins(cid)) if rec.rows is not None else []
    if missing:
        raise DocError(S.PIN_ROWS_NO_PIN.format(cid=cid, pin=missing[0]))
    unknown = [p for p in rec.icd_order or () if p not in doc.pins(cid)]
    if key == "icd_order" and unknown:  # R104 TPL-23: a typing error shows at once
        raise DocError(S.ICD_ORDER_NO_PIN.format(cid=cid, pin=unknown[0]))
    if rec.to_dict():
        doc.meta.connectors[cid] = rec
    else:
        doc.meta.connectors.pop(cid, None)


def set_harness_meta(doc: HarnessDoc, key: str, value: Any) -> None:
    """Set one sidecar field of the harness (`harness.<key>`); None removes it. `implements`
    also takes a text of ids separated by commas or spaces."""
    if key == "implements" and isinstance(value, str):
        value = [v for v in re.split(r"[,;\s]+", value) if v] or None
    doc.meta.harness = _record(HarnessMeta, "harness", doc.meta.harness, key, value)


def implements_text(ids: Any) -> str | None:
    """The ids of `harness.implements` as the field shows them: `IF-1, IF-3`."""
    return ", ".join(ids) if ids else None


def set_pin_meta(doc: HarnessDoc, cid: str, pin: str, key: str, value: Any) -> None:
    if cid not in doc.connectors or pin not in doc.pins(cid):
        raise DocError(S.NO_PIN.format(cid=cid, pin=pin))
    rec = _record(PinMeta, f"pins.{cid}.{pin}", doc.meta.pin(cid, pin), key, value)
    pins = doc.meta.pins.setdefault(cid, {})
    if rec.to_dict():
        pins[pin] = rec
    else:
        pins.pop(pin, None)
        if not pins:
            doc.meta.pins.pop(cid, None)


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list | tuple):  # the requirement IDs: "REQ-1, REQ-2"
        return ", ".join(str(v) for v in value)
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


class FitNote(QLabel):
    """A word-wrapped note that is as tall as its text at its width. A form row of a wrapped
    label got the height of the width the form had first; when the label column or the scroll
    bar then took room, the note kept that height and its first and last lines were cut: the
    part note under Part lost the line "Generic part" (visual audit 4 VIS4-10)."""

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setWordWrap(True)

    def _fit(self) -> None:
        need = self.heightForWidth(self.width()) if self.text() else 0
        if need != self.minimumHeight():
            self.setMinimumHeight(max(need, 0))

    def setText(self, text: str) -> None:  # noqa: N802 (Qt name)
        super().setText(text)
        self._fit()

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt name)
        super().resizeEvent(event)
        self._fit()


class ElidedButton(QPushButton):
    """A button whose text is shortened in the middle ("…") when the panel is narrower than
    the text (a long cable name at a large text size). `text()` and the accessible name are the
    whole text."""

    MIN_CHARS = 12

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        policy = self.sizePolicy()
        policy.setHorizontalPolicy(QSizePolicy.Policy.Preferred)  # it may be narrower than its text
        self.setSizePolicy(policy)

    def minimumSizeHint(self) -> QSize:
        hint = super().minimumSizeHint()
        short = self.fontMetrics().averageCharWidth() * self.MIN_CHARS
        return QSize(min(hint.width(), short), hint.height())

    def _option(self) -> QStyleOptionButton:
        option = QStyleOptionButton()
        self.initStyleOption(option)
        room = self.style().subElementRect(QStyle.SubElement.SE_PushButtonContents, option, self)
        if self.fontMetrics().horizontalAdvance(option.text) > room.width():
            option.text = self.fontMetrics().elidedText(
                option.text, Qt.TextElideMode.ElideMiddle, room.width()
            )
        return option

    def shown_text(self) -> str:
        """The text as the button paints it."""
        return self._option().text

    def paintEvent(self, event: QPaintEvent) -> None:
        QStylePainter(self).drawControl(QStyle.ControlElement.CE_PushButton, self._option())


class ElidedCombo(QComboBox):
    """A combo box whose current text is cut at the right ("…") when the panel is narrower
    than the text, instead of being clipped mid-letter (VIS2-22: "Flatsat: flatsat harnes")."""

    def _option(self) -> QStyleOptionComboBox:
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        room = self.style().subControlRect(
            QStyle.ComplexControl.CC_ComboBox, option, QStyle.SubControl.SC_ComboBoxEditField, self
        )
        if self.fontMetrics().horizontalAdvance(option.currentText) > room.width():
            option.currentText = self.fontMetrics().elidedText(
                option.currentText, Qt.TextElideMode.ElideRight, room.width()
            )
        return option

    def shown_text(self) -> str:
        """The text as the box paints it."""
        return self._option().currentText

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QStylePainter(self)
        option = self._option()
        painter.drawComplexControl(QStyle.ComplexControl.CC_ComboBox, option)
        painter.drawControl(QStyle.ControlElement.CE_ComboBoxLabel, option)


class ChoiceDelegate(QStyledItemDelegate):
    """The editor of a table cell that holds one of a few words: a choice box of an empty
    choice and `choices`. A choice is set at once."""

    def __init__(self, choices: tuple[str, ...], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.choices = choices

    def createEditor(
        self,
        parent: QWidget,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> QWidget:
        box = QComboBox(parent)
        box.addItems(["", *self.choices])
        box.activated.connect(lambda _i: self._choose(box))
        return box

    def _choose(self, box: QComboBox) -> None:
        self.commitData.emit(box)
        self.closeEditor.emit(box)

    def setEditorData(self, editor: QWidget, index: QModelIndex | QPersistentModelIndex) -> None:
        if isinstance(editor, QComboBox):
            text = str(index.data(Qt.ItemDataRole.EditRole) or "")
            found = editor.findText(text)
            if found < 0 and text:  # a value of the file that is not a choice
                editor.addItem(text)
                found = editor.count() - 1
            editor.setCurrentIndex(max(found, 0))

    def setModelData(
        self,
        editor: QWidget,
        model: QAbstractItemModel,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        if isinstance(editor, QComboBox):
            model.setData(index, editor.currentText(), Qt.ItemDataRole.EditRole)


LABEL_CHARS = 16  # a field label wraps at about this many characters


def _wrap_labels(form: QFormLayout) -> None:
    """Wrap the field labels at `LABEL_CHARS` characters: the longest label ("Checked on
    (YYYY-MM-DD)") set the width of the label column and left the fields 84 px (VIS-11)."""
    for row in range(form.rowCount()):
        item = form.itemAt(row, QFormLayout.ItemRole.LabelRole)
        label = item.widget() if item is not None else None
        if not isinstance(label, QLabel) or not label.text():
            continue
        metrics = label.fontMetrics()
        cap = metrics.averageCharWidth() * LABEL_CHARS
        if metrics.horizontalAdvance(label.text()) > cap:  # a short label stays on one line
            label.setWordWrap(True)
            label.setFixedWidth(cap)


def _button_row(form: QFormLayout, button: QPushButton) -> None:
    """A button on a row of its own, from the left edge: in the field column it needed the
    label column beside it, and at a large text size the panel had no room left (VIS-11)."""
    button.setSizePolicy(QSizePolicy.Policy.Maximum, button.sizePolicy().verticalPolicy())
    form.addRow(button)


_CLEAR_KEYS = (Qt.Key.Key_Delete, Qt.Key.Key_Backspace)


class _FieldKeys(QObject):
    """The keys of the fields of the Inspector that the window must not take:

    - Ctrl+Z (Ctrl+Y) in a text field undoes the typing of the field first; when the field has
      nothing of its own to undo (the value is taken), it is Edit > Undo (Redo) of the harness,
      not a key that does nothing (UX-CANVAS-05).
    - Delete or Backspace in a choice field clears the field ("not given"); in a check box it does
      nothing. It never deletes the selected connector, pin or wire (UX-CANVAS-06).
    - Esc goes back to the canvas (`canvas_requested`, R109); what was typed is kept, as with a
      click on the canvas."""

    def __init__(self, inspector: Inspector) -> None:
        super().__init__(inspector)
        self.inspector = inspector

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if not isinstance(event, QKeyEvent):
            return False
        choice = isinstance(watched, QCheckBox) or (
            isinstance(watched, QComboBox) and not watched.isEditable()
        )
        clear = event.key() in _CLEAR_KEYS and not event.modifiers()
        if event.type() == QEvent.Type.ShortcutOverride:
            if choice and clear:
                event.accept()  # a key of the field, not Edit > Delete
                return True
            if isinstance(watched, QLineEdit):
                undo = event.matches(QKeySequence.StandardKey.Undo)
                redo = event.matches(QKeySequence.StandardKey.Redo)
                if (undo and not watched.isUndoAvailable()) or (
                    redo and not watched.isRedoAvailable()
                ):
                    event.ignore()  # the shortcut of the window: undo of the harness
                    return True
            return False
        if (
            event.type() == QEvent.Type.KeyPress
            and event.key() == Qt.Key.Key_Escape
            and not event.modifiers()
        ):
            self.inspector.canvas_requested.emit()
            return True
        if event.type() == QEvent.Type.KeyPress and choice and clear:
            if isinstance(watched, QComboBox) and watched.currentIndex() > 0:
                watched.setCurrentIndex(0)
                self.inspector.clear_choice(watched)
            return True
        return False


class Inspector(QWidget):
    """Edits the selection of the store. See the module text."""

    pin_table_requested = Signal(str)  # the connector whose pin table to open
    diagram_requested = Signal(list)  # Show in block diagram: the interface ids to select
    connector_renamed = Signal(str, str)  # a connector got a new name: old, new (R43)
    canvas_requested = Signal()  # Esc in a field: back to the canvas (R109)

    def __init__(
        self,
        store: DocStore,
        parent: QWidget | None = None,
        parts: Callable[[], dict[str, dict[str, Any]]] = dict,
        roles: Callable[[], dict[str, str]] = dict,
        diagram: Callable[[], tuple[Diagram | None, str | None]] = lambda: (None, None),
        types: Callable[[], Types] = lambda: SHIPPED,
        words: Callable[[], Any] | None = None,
    ) -> None:
        super().__init__(parent)
        self.store = store
        # the direction words and pin table headings of naming.json (R104 TPL-05); None: built in
        self.words = words
        # the harness kinds of the config folder (shipped and config/types.json)
        self.types = types
        self.parts = parts
        self.roles = roles
        # the block diagram of the folder of the harness, or why there is none (R26)
        self.diagram = diagram
        self.implements_note: QLabel | None = None
        self.diagram_button: QPushButton | None = None
        self.logo_button: QPushButton | None = None
        self.no_logo_button: QPushButton | None = None
        self.hash_button: QPushButton | None = None
        self.pigtail_button: QPushButton | None = None  # Apply pigtail colours (R94)
        self._part_list: dict[str, dict[str, Any]] = {}
        self.part_note: QLabel | None = None
        self.cable_button: QPushButton | None = None
        self.pin_button: QPushButton | None = None
        # Add input and Add output of a solder joint (R96)
        self.joint_buttons: dict[str, QPushButton] = {}
        self.pin_panel: PinTablePanel | None = None  # the pin table of a connector
        self.face_panel: FacePanel | None = None  # the pin face of a connector (R101)
        self.harness_rows: HarnessFieldRows | None = None  # the own fields of the harness (R74)
        self.tables: dict[str, CellTable] = {}  # the metadata tables of the harness
        self.accessories: CellTable | None = None  # of the selected connector or cable
        self._accessory_target: tuple[str, str] = ("", "")  # (part, name)
        self.editors: dict[str, QLineEdit | QComboBox | QCheckBox] = {}
        self._fields: dict[str, Field] = {}
        self._kind = ""
        self._targets: list[tuple[str, ...]] = []
        self._keys = _FieldKeys(self)
        self.setObjectName("inspector")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        theme = current_theme()
        outer = QVBoxLayout(self)
        gap = theme.space(12)
        outer.setContentsMargins(gap, gap, gap, gap)
        outer.setSpacing(theme.space(8))
        self.title = QLabel()
        self.title.setWordWrap(True)
        outer.addWidget(self.title)
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QScrollArea.Shape.NoFrame)
        outer.addWidget(self.scroll_area, 1)
        store.selection_changed.connect(self.rebuild)
        store.changed.connect(self._changed)
        self.rebuild()

    def minimumSizeHint(self) -> QSize:
        """At least as wide as the fields need (the labels and the shortest fields), so that the
        panel never scrolls sideways; at a large text size the tabs give it the room."""
        hint = super().minimumSizeHint()
        host = self.scroll_area.widget()
        layout = self.layout()
        if host is None or layout is None:
            return hint
        m = layout.contentsMargins()
        bar = self.scroll_area.verticalScrollBar().sizeHint().width()
        need = host.minimumSizeHint().width() + m.left() + m.right() + bar
        return QSize(max(hint.width(), need + 2 * self.scroll_area.frameWidth()), hint.height())

    # ---- what is selected -------------------------------------------------------------------
    def _read_selection(self) -> tuple[str, list[tuple[str, ...]]]:
        parts = [split_id(s) for s in self.store.selection]
        kinds = {p[0] for p in parts}
        if not parts:  # nothing: the fields of the harness (none for an empty harness)
            return ("", []) if self.store.is_empty else ("harness", [("harness",)])
        if kinds == {"wire"}:
            return "wire", parts
        if len(parts) == 1 and kinds <= {"conn", "pin", "cable"}:
            return parts[0][0], parts
        # several pins, or several connectors of one form (all splices or joints, or none),
        # change together like wires (UX-CANVAS-04)
        if kinds == {"pin"}:
            return "pin", parts
        if kinds == {"conn"} and len({self._is_splice(p[1]) for p in parts}) == 1:
            return "conn", parts
        return "mixed", parts

    def _is_splice(self, cid: str) -> bool:
        doc = self.store.doc
        if cid not in doc.connectors:
            return False
        return doc.connectors[cid].get("style") == "simple" or doc.is_joint(cid)

    def _focused_key(self) -> str | None:
        """The key of the field that has the focus; "" for another place in the panel; None:
        the focus is not in the panel. The focus of the window, also while the window is not
        active: a field that loses the focus to another program (Alt+Tab) takes its value,
        rebuilds the panel and keeps its place for the return."""
        held = self.window().focusWidget()
        host = self.scroll_area.widget()
        if held is None or host is None or not host.isAncestorOf(held):
            return None
        for key, editor in self.editors.items():
            if editor is held or editor.isAncestorOf(held):
                return key
        return ""

    def _restore_focus(self, key: str | None) -> None:
        """After a rebuild: the focus in the field of `key` (else the first field), when it was
        in the panel before; it must not fall to the tab bar, where the next keys are lost or
        act on the canvas (UX-CANVAS-02)."""
        if key is None:
            return
        editor = self.editors.get(key) or next(iter(self.editors.values()), None)
        if editor is not None:
            editor.setFocus(Qt.FocusReason.TabFocusReason)  # a text field: its text selected

    def focus_first(self) -> bool:
        """Put the focus in the first field of the panel (Enter on the canvas, R109); a text
        field gets its text selected. False when the panel has no field."""
        editor = next(iter(self.editors.values()), None)
        if editor is None or not editor.isVisibleTo(self):
            return False
        editor.setFocus(Qt.FocusReason.TabFocusReason)
        return True

    def rebuild(self, *_: object) -> None:
        focus_key = self._focused_key()
        self._kind, self._targets = self._read_selection()
        self.editors = {}
        self.tables = {}
        self._fields = {}
        host = QWidget()
        form = QFormLayout(host)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        form.setContentsMargins(0, 0, 0, 0)
        form.setVerticalSpacing(current_theme().space(8))
        self.part_note = None
        self.implements_note = None
        self.diagram_button = None
        self.logo_button = None
        self.no_logo_button = None
        self.hash_button = None
        self.pigtail_button = None
        self.cable_button = None
        self.pin_button = None
        self.joint_buttons = {}
        self.pin_panel = None
        self.face_panel = None
        self.accessories = None
        self.harness_rows = None
        specs = self._title_and_fields()
        self.title.setText(breakable(self.title.text()))  # a long name wraps in the panel
        heading = bool(specs) and self._kind != "harness"  # the harness: the hint stays
        kind = {"conn": "connector", "wire": "wire"}.get(self._kind, "")
        self._part_list = parts_for(self.parts(), kind) if kind else {}
        mark(self.title, "muted", not heading)
        self.title.setFont(
            current_theme().font("section" if heading else "base", weight=600 if heading else 400)
        )
        if self._kind == "pin" and len({t[1] for t in self._targets}) == 1:
            self._add_face(form, self._targets[0][1], only_rows=True)
        for spec in specs:
            self._add_field(form, spec)
        if self._kind == "cable":
            self._add_accessories(form, "cable", self._targets[0][1])
        self._add_cable_button(form)
        if self._kind == "harness":
            self._add_harness_tables(form)
        _wrap_labels(form)
        old = self.scroll_area.takeWidget()
        if old is not None:
            old.deleteLater()
        self.scroll_area.setWidget(host)
        name_controls(host)  # each field has the name of its label
        self.updateGeometry()  # the splitter gives the panel the width of its fields
        self.refresh()
        for editor in self.editors.values():
            editor.installEventFilter(self._keys)
        self._restore_focus(focus_key)

    def _title_and_fields(self) -> list[Field]:
        """Set the title for the selection; return the fields that the panel shows for it."""
        n = len(self._targets)
        if self._kind == "harness":
            self.title.setText(S.INSPECTOR_EMPTY)
            return HARNESS_FIELDS
        if self._kind == "mixed":
            self.title.setText(S.INSPECTOR_MIXED.format(n=n))
            return []
        if self._kind == "conn":
            cid = self._targets[0][1]
            specs = SPLICE_FIELDS if self._splice_like() else CONNECTOR_FIELDS
            if n == 1:
                self.title.setText(S.INSPECTOR_CONNECTOR.format(cid=cid))
                return specs
            # one name cannot go to several connectors
            self.title.setText(S.INSPECTOR_CONNECTORS.format(n=n))
            return [f for f in specs if f.key != "id"]
        if self._kind == "pin":
            cid, pin = self._targets[0][1], self._targets[0][2]
            self.title.setText(
                S.INSPECTOR_PIN.format(cid=cid, pin=pin) if n == 1 else S.INSPECTOR_PINS.format(n=n)
            )
            return PIN_FIELDS
        if self._kind == "cable":
            self.title.setText(S.INSPECTOR_CABLE.format(cable=self._targets[0][1]))
            return CABLE_FIELDS
        if self._kind == "":
            self.title.setText(S.INSPECTOR_EMPTY)
            return []
        cable, wire = self._targets[0][1], self._targets[0][2]
        self.title.setText(
            S.INSPECTOR_WIRE.format(cable=cable, wire=wire)
            if n == 1
            else S.INSPECTOR_WIRES.format(n=n)
        )
        return WIRE_FIELDS

    def _add_field(self, form: QFormLayout, spec: Field) -> None:
        """The row of one field, with the heading, notes and panels that go with it."""
        if spec.key == metadata.TEXT_KEYS[0]:
            section = QLabel(S.METADATA_HEADING)
            section.setWordWrap(True)
            section.setToolTip(S.METADATA_TIP)
            mark(section, "muted")
            form.addRow(section)
        editor = self._editor(spec)
        if spec.key in FIELD_TIPS:
            editor.setToolTip(FIELD_TIPS[spec.key])
        self.editors[spec.key] = editor
        self._fields[spec.key] = spec
        if isinstance(editor, QCheckBox):  # its own text is its label: the whole row, so
            form.addRow(editor)  # that it needs no room beside the label column (VIS-11)
        elif self._kind == "wire" and spec.key in CABLE_KEYS:  # it names the cable
            label = QLabel(breakable(self._label(spec.key)))
            label.setWordWrap(True)  # a long cable name must not widen the panel
            editor.setAccessibleName(self._label(spec.key))  # without the break marks
            form.addRow(label, editor)
        else:
            form.addRow(self._label(spec.key), editor)
        if spec.key == "part_id" and self._part_list:
            self.part_note = FitNote()
            self.part_note.setObjectName("inspector_part_note")
            mark(self.part_note, "muted")
            form.addRow("", self.part_note)
        if spec.key == "harness_implements":  # what each interface is, and the diagram
            self._add_implements(form)
        if spec.key == "harness_reqs":  # the own fields of the harness (R74)
            self.harness_rows = HarnessFieldRows(
                form, editor, self._harness_field_edited, self.store.message.emit
            )
        if spec.key == "company":  # the logo in front of the company (G7)
            self._add_logo(form)
        if spec.key == "pigtail_splice" and self._kind == "conn":  # recolour its wires (R94)
            self._add_pigtail_button(form)
        if spec.key == "checked_sha256" and len(self._targets) == 1:  # the hash to record
            self._add_check_hash(form, self._targets[0][1])
        if spec.key == "connector_notes" and len(self._targets) == 1:  # face, pins, accessories
            if not self._splice_like():
                self._add_face(form, self._targets[0][1])
            self._add_pins(form, self._targets[0][1])
            self._add_accessories(form, "connector", self._targets[0][1])

    def _add_cable_button(self, form: QFormLayout) -> None:
        """ "Edit cable" under the fields of wires that are all in one cable."""
        cables = {t[1] for t in self._targets} if self._kind == "wire" else set()
        if len(cables) != 1:
            return
        cable = next(iter(cables))
        self.cable_button = ElidedButton(S.EDIT_CABLE.format(cable=cable))
        self.cable_button.setObjectName("inspector_edit_cable")
        self.cable_button.setToolTip(S.EDIT_CABLE_TIP)
        self.cable_button.clicked.connect(lambda: self.store.select([cable_id(cable)]))
        form.addRow("", self.cable_button)

    def _add_harness_tables(self, form: QFormLayout) -> None:
        """The tables of authors and revisions of the harness, and their hint."""
        for item in metadata.TABLES:
            form.addRow(QLabel(S.AUTHORS if item == "authors" else S.REVISIONS))
            self.tables[item] = self._table(item)
            form.addRow(self.tables[item])
        hint = QLabel(S.METADATA_TABLE_HINT)
        hint.setWordWrap(True)
        mark(hint, "muted")
        form.addRow(hint)

    def _add_logo(self, form: QFormLayout) -> None:
        self.logo_button = QPushButton(S.LOGO)
        self.logo_button.setObjectName("inspector_logo")
        self.logo_button.setToolTip(S.LOGO_TIP)
        self.logo_button.clicked.connect(lambda: self.choose_logo())
        self.no_logo_button = QPushButton(S.NO_LOGO)
        self.no_logo_button.setObjectName("inspector_no_logo")
        self.no_logo_button.clicked.connect(lambda: self.set_logo(None))
        row = QWidget()
        box = QHBoxLayout(row)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.logo_button)
        box.addWidget(self.no_logo_button)
        box.addStretch(1)
        form.addRow("", row)

    def _add_check_hash(self, form: QFormLayout, cid: str) -> None:
        self.hash_button = ElidedButton(S.COPY_CHECK_HASH)  # cut, not clipped, when narrow
        self.hash_button.setObjectName("inspector_copy_check_hash")
        self.hash_button.setToolTip(S.COPY_CHECK_HASH_TIP)
        self.hash_button.clicked.connect(lambda: self.copy_check_hash(cid))
        form.addRow("", self.hash_button)

    def _add_pigtail_button(self, form: QFormLayout) -> None:
        self.pigtail_button = ElidedButton(S.APPLY_PIGTAIL)
        self.pigtail_button.setObjectName("inspector_apply_pigtail")
        self.pigtail_button.setToolTip(S.APPLY_PIGTAIL_TIP)
        self.pigtail_button.clicked.connect(lambda: self.apply_pigtail())
        form.addRow("", self.pigtail_button)

    def apply_pigtail(self) -> int:
        """Apply pigtail colours on each selected connector (R94): its wires take the colours of
        its pigtail colour code, one undo step per connector. Returns the wires recoloured."""
        if not self.commit_pending():
            return 0
        n = 0
        for t in list(self._targets):
            if t[0] == "conn":
                done = apply_pigtail_colours(self.store, t[1])
                n += len(done.changed) if done is not None else 0
        return n

    def _pigtail_codes(self) -> tuple[str, ...]:
        """The pigtail colour codes to choose from: those of the project (`config/types.json`)
        and those the selected connectors name."""
        used = [str(v.get("pigtail") or "") for v in self._values()]
        return self.types().offered_colour_codes(used)

    def copy_check_hash(self, cid: str) -> str | None:
        """Copy the check hash of connector `cid` as the editor holds it to the clipboard (the
        hash that `drc --connector-hash` prints): a person records it after a check, the tool
        does not. Returns the hash; None when the harness cannot be read now."""
        from hds.adapter import HarnessError, view_of
        from hds.drc import connector_hash

        try:
            doc = self.store.doc
            digest = connector_hash(view_of(doc.wireviz_data(), doc.meta), cid)
        except (HarnessError, KeyError) as exc:
            self.store.message.emit(str(exc))
            return None
        QApplication.clipboard().setText(digest)
        self.store.message.emit(S.CHECK_HASH_COPIED.format(cid=cid, digest=digest))
        return digest

    def ask_logo_file(self) -> Path | None:
        """The picture the person chooses (None: cancelled). Tests replace this."""
        path, _ = QFileDialog.getOpenFileName(self, S.LOGO_TITLE, "", S.LOGO_FILTER)
        return Path(path) if path else None

    def choose_logo(self) -> bool:
        file = self.ask_logo_file()
        return file is not None and self.set_logo(file)

    def set_logo(self, file: Path | None) -> bool:
        """The logo of the harness (None: no logo), in one undo step."""
        text = S.UNDO_LOGO if file is not None else S.UNDO_NO_LOGO
        return self.store.apply(text, lambda doc: metadata.set_logo(doc, file) or True) is not None

    def _add_implements(self, form: QFormLayout) -> None:
        self.implements_note = QLabel()
        self.implements_note.setWordWrap(True)
        self.implements_note.setObjectName("inspector_implements_note")
        mark(self.implements_note, "muted")
        form.addRow("", self.implements_note)
        self.diagram_button = QPushButton(S.SHOW_IN_DIAGRAM)
        self.diagram_button.setObjectName("inspector_show_in_diagram")
        self.diagram_button.setToolTip(S.SHOW_IN_DIAGRAM_TIP)
        self.diagram_button.clicked.connect(
            lambda: self.diagram_requested.emit(list(self.store.doc.meta.harness.implements))
        )
        _button_row(form, self.diagram_button)

    def implements_lines(self) -> str:
        """What each interface of `harness.implements` is, from the block diagram of the folder."""
        ids = self.store.doc.meta.harness.implements
        diagram, problem = self.diagram()
        if diagram is None:
            return problem or ""
        if not ids:
            return S.IMPLEMENTS_NONE
        lines = []
        for iid in ids:
            i = diagram.interface(iid)
            lines.append(
                S.IMPLEMENTS_UNKNOWN.format(id=iid)
                if i is None
                else S.IMPLEMENTS_LINE.format(id=iid, a=i.from_block, b=i.to_block, name=i.label)
            )
        return "\n".join(lines)

    def _show_implements(self) -> None:
        if self.implements_note is None:
            return
        text = self.implements_lines()
        self.implements_note.setText(text)
        self.implements_note.setVisible(bool(text))
        if self.diagram_button is not None:
            self.diagram_button.setEnabled(self.diagram()[0] is not None)

    def _label(self, key: str) -> str:
        """The label of a field. A gauge or length of a wire is a value of its whole cable: the
        label names the cable (AUD-16)."""
        label = label_of(key)
        if self._kind == "wire" and key == "signal":  # the WireViz wire label (AUD-22)
            return S.WIRE_LABEL
        if self._kind != "wire" or key not in CABLE_KEYS:
            return label
        cables = sorted({t[1] for t in self._targets})
        if len(cables) == 1:
            return S.CABLE_FIELD_LABEL.format(label=label, cable=cables[0])
        return S.CABLES_FIELD_LABEL.format(label=label)

    def _add_face(self, form: QFormLayout, cid: str, only_rows: bool = False) -> None:
        """The pin face of connector `cid` (R101); with `only_rows`, only when it has rows."""
        if cid not in self.store.doc.connectors:
            return
        panel = FacePanel(self.store, cid, self.roles, self.go_to_rows)
        if only_rows and not panel.has_rows():
            panel.deleteLater()
            return
        panel.pin_entered.connect(lambda pin: self.face_pin_entered(cid, pin))
        heading = QLabel(S.FACE_HEADING)
        heading.setFont(current_theme().font("base", weight=600))
        form.addRow(heading)
        form.addRow(panel)
        self.face_panel = panel

    def face_pin_entered(self, cid: str, pin: str) -> None:
        """Enter on pin `pin` of the face (A11Y-07): its row in the Pins table, with the focus;
        where the Inspector shows no Pins table of the connector (it shows a pin), the pin is
        selected, as a click on it does."""
        panel = self.pin_panel
        if panel is None or panel.cid != cid:
            self.store.select([pin_id(cid, pin)])
            return
        table, model = panel.table, panel.model
        for row in range(model.rowCount()):
            if model.text(row, 0) == pin:
                table.setCurrentIndex(model.index(row, 0))
                table.selectRow(row)
                self.scroll_area.ensureWidgetVisible(table)
                table.setFocus(Qt.FocusReason.OtherFocusReason)
                return

    def go_to_rows(self, cid: str) -> None:
        """Set rows…: the field Pin rows of connector `cid`, with the focus (the connector is
        selected first when its pins are)."""
        if self._kind != "conn" or [t[1] for t in self._targets] != [cid]:
            self.store.select([conn_id(cid)])
        editor = self.editors.get("rows")
        if editor is None:
            return
        self.scroll_area.ensureWidgetVisible(editor)
        editor.setFocus(Qt.FocusReason.OtherFocusReason)

    def _add_pins(self, form: QFormLayout, cid: str) -> None:
        """The pin table of connector `cid` (as wide as the panel; it scrolls inside) and the
        button that opens it in a larger window."""
        from hds.gui.pin_table import (  # it imports this module: not at the top
            PinTablePanel,
            built_in_words,
        )

        heading = QLabel(S.PINS_HEADING)
        heading.setFont(current_theme().font("base", weight=600))
        form.addRow(heading)
        panel = PinTablePanel(
            self.store,
            cid,
            fit_rows=PIN_ROWS,
            name=S.PIN_PANEL_NAME.format(cid=cid),
            roles=self.roles,  # an empty Role cell shows the hint of the role_map
            words=self.words or built_in_words,  # the direction words of naming.json
        )
        panel.setObjectName("inspector_pins")
        table = panel.table
        table.setObjectName("inspector_pin_cells")
        table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        model = table.model()  # a pin more or less: the table asks for its new height
        for change in (model.modelReset, model.rowsInserted, model.rowsRemoved):
            change.connect(table.updateGeometry)
        policy = table.sizePolicy()
        policy.setVerticalPolicy(QSizePolicy.Policy.Fixed)  # all its rows
        policy.setHorizontalPolicy(QSizePolicy.Policy.Ignored)  # never wider than the panel
        table.setSizePolicy(policy)
        policy = panel.sizePolicy()
        policy.setHorizontalPolicy(QSizePolicy.Policy.Ignored)
        panel.setSizePolicy(policy)
        form.addRow(panel)
        self.pin_panel = panel
        self.pin_button = QPushButton(S.PIN_TABLE)
        self.pin_button.setObjectName("inspector_pin_table")
        self.pin_button.setToolTip(S.PIN_TABLE_TIP)
        self.pin_button.clicked.connect(lambda: self.pin_table_requested.emit(cid))
        _button_row(form, self.pin_button)
        if self.store.doc.joint_sides(cid) is not None:  # a solder joint: IN… and OUT… pins
            row = QWidget()
            box = QHBoxLayout(row)
            box.setContentsMargins(0, 0, 0, 0)
            for side in ("input", "output"):
                button = QPushButton(S.JOINT_PIN_ACTIONS[(side, True)])
                button.setObjectName(f"inspector_add_joint_{side}")
                button.setToolTip(S.JOINT_PIN_TIPS[(side, True)])
                button.clicked.connect(
                    lambda _on=False, k=side: change_joint_pins(self.store, cid, k, True)
                )
                box.addWidget(button)
                self.joint_buttons[side] = button
            box.addStretch(1)
            form.addRow(row)

    def _add_accessories(self, form: QFormLayout, part: str, name: str) -> None:
        """The accessories table of connector or cable `name` (`part`), as wide as the panel (it
        scrolls inside), with its heading and a hint."""
        heading = QLabel(S.ACCESSORIES)
        heading.setFont(current_theme().font("base", weight=600))
        heading.setToolTip(S.ACCESSORIES_TIP)
        form.addRow(heading)
        self._accessory_target = (part, name)
        model = CellModel(ACCESSORY_COLUMNS, self, on_edit=self.set_accessory_cell)
        column = ACCESSORY_KEYS.index("qty_multiplier")
        words = QTY_MULTIPLIERS[part]
        model.tips[column] = S.ACCESSORY_MULTIPLIER_TIP.format(part=part, words=", ".join(words))
        table = CellTable(
            model,
            S.ACCESSORIES_NAME.format(name=name),
            on_paste=self.paste_accessories,
            fit_rows=ACCESSORY_ROWS,
        )
        table.setObjectName("inspector_accessories")
        table.setToolTip(S.ACCESSORIES_TIP)
        table.setItemDelegateForColumn(column, ChoiceDelegate(words, table))
        table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        policy = table.sizePolicy()
        policy.setVerticalPolicy(QSizePolicy.Policy.Fixed)  # ACCESSORY_ROWS rows, then it scrolls
        policy.setHorizontalPolicy(QSizePolicy.Policy.Ignored)  # never wider than the panel
        table.setSizePolicy(policy)
        form.addRow(table)
        hint = QLabel(S.ACCESSORIES_HINT)
        hint.setWordWrap(True)
        mark(hint, "muted")
        form.addRow(hint)
        self.accessories = table

    def _show_accessories(self) -> None:
        if self.accessories is None:
            return
        part, name = self._accessory_target
        try:
            items = self.store.doc.accessories(part, name)
        except DocError:  # it is gone: the selection follows
            return
        rows = [[_text(a.get(k)) for k in ACCESSORY_KEYS] for a in items]
        self.accessories.cells.set_rows([*rows, []])
        self.accessories.updateGeometry()

    def set_accessory_cell(self, row: int, column: int, text: str) -> bool:
        """Set one cell of the accessories table (one undo step). True when the document
        changed."""
        part, name = self._accessory_target
        key = ACCESSORY_KEYS[column]
        try:
            items = self.store.doc.accessories(part, name)
        except DocError:
            return False
        if row >= len(items) and key == "type":
            what = S.UNDO_ADD_ACCESSORY.format(type=text, name=name)
        elif key == "type" and not text:
            what = S.UNDO_REMOVE_ACCESSORY.format(type=_text(items[row].get("type")), name=name)
        else:
            what = S.UNDO_SET_ACCESSORY.format(column=ACCESSORY_COLUMNS[column].lower(), name=name)

        def edit(doc: HarnessDoc) -> bool:
            doc.set_accessory(part, name, row, key, text)
            return True

        if self.store.apply(what, edit) is None:
            self._show_accessories()
            return False
        return True

    def paste_accessories(self, row: int, column: int, cells: list[list[str]]) -> bool:
        """Paste a block of cells into the accessories table from cell (`row`, `column`) (one
        undo step). True when the document changed."""
        part, name = self._accessory_target

        def edit(doc: HarnessDoc) -> bool:
            doc.set_accessory_cells(part, name, max(row, 0), max(column, 0), cells)
            return True

        if not cells or self.store.apply(S.UNDO_PASTE_ACCESSORIES.format(name=name), edit) is None:
            self._show_accessories()
            return False
        return True

    def _table(self, item: str) -> CellTable:
        """The table `item` of the metadata (authors, revisions): its rows, then an empty row to
        add one. The columns share the width of the panel; a long text shows in the tooltip."""

        def edit(row: int, column: int, text: str) -> bool:
            return self.set_table_cell(item, row, column, text)

        model = CellModel(metadata.TABLE_HEADERS[item], self, on_edit=edit)
        table = CellTable(model, S.AUTHORS if item == "authors" else S.REVISIONS)
        table.setObjectName(f"inspector_{item}")
        table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        table.setSizeAdjustPolicy(QAbstractScrollArea.SizeAdjustPolicy.AdjustToContents)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        table.horizontalHeader().setMinimumSectionSize(1)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        policy = table.sizePolicy()
        policy.setVerticalPolicy(QSizePolicy.Policy.Fixed)
        policy.setHorizontalPolicy(QSizePolicy.Policy.Ignored)  # never wider than the panel
        table.setSizePolicy(policy)
        return table

    def _show_tables(self) -> None:
        for item, table in self.tables.items():
            table.cells.set_rows([*metadata.table_rows(self.store.doc, item), []])
            table.updateGeometry()

    def set_table_cell(self, item: str, row: int, column: int, text: str) -> bool:
        """Set one cell of the metadata table `item` (one undo step). True when the document
        changed."""
        try:
            what = metadata.table_edit_text(self.store.doc, item, row, column, text)
        except DocError as exc:
            self.store.message.emit(S.EDIT_FAILED.format(what=label_of(item), error=exc))
            self._show_tables()
            return False

        def edit(doc: HarnessDoc) -> bool:
            metadata.set_table_cell(doc, item, row, column, text)
            return True

        if self.store.apply(what, edit) is None:
            self._show_tables()
            return False
        return True

    def _kinds(self) -> tuple[tuple[str, ...], dict[str, str]]:
        """The harness kinds to choose from: those of the project (`config/types.json`) and the
        kind the harness has, each with its text."""
        types = self.types()
        now = self.store.doc.meta.harness.kind
        kinds = types.offered_kinds([now] if now else [])
        return kinds, {k: S.KIND_ITEM.format(kind=k, name=types.kind_name(k) or k) for k in kinds}

    def _terminations(self, key: str) -> tuple[tuple[str, ...], dict[str, str]]:
        """The pin terminations to choose from (those of the project, `config/types.json`), each
        with its text: a splice reads `crimp splice` and `solder joint` for the shipped two."""
        types = self.types()
        keys = types.offered_terminations()
        texts: dict[str, str] = {}
        for k in keys:
            t = types.termination(k)
            name = t.name if t is not None else k
            if key == "splice_termination" and t is not None and t.shipped and t.name == k:
                texts[k] = S.SPLICE_TERMINATIONS.get(k, name)
            else:
                texts[k] = name if name == k else S.TERMINATION_ITEM.format(key=k, name=name)
        return keys, texts

    def _editor(self, spec: Field) -> QLineEdit | QComboBox | QCheckBox:
        if spec.boolean:
            check = QCheckBox(S.SHARED_BY_DESIGN if spec.key == "shared" else label_of(spec.key))
            check.setObjectName(f"inspector_{spec.key}")
            check.clicked.connect(lambda _c=False, k=spec.key: self._commit_check(k))
            return check
        if spec.choices is not None:
            choices, texts = spec.choices, spec.texts
            if spec.key == "harness_kind":  # the kinds of the project, and the one it has
                choices, texts = self._kinds()
            elif spec.key in ("termination", "splice_termination"):  # those of the project
                choices, texts = self._terminations(spec.key)
            box = ElidedCombo() if texts else QComboBox()
            box.addItem(spec.empty, "")  # the item data is the value; "" is "not given"
            for choice in choices:
                box.addItem((texts or {}).get(choice, choice), choice)
            if texts:  # a long text must not make the panel wider
                box.setSizeAdjustPolicy(
                    QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
                )
                box.setMinimumContentsLength(3)
            box.setObjectName(f"inspector_{spec.key}")
            box.activated.connect(lambda _i, k=spec.key: self._commit_choice(k))
            return box
        if spec.key == "pigtail":  # the codes of the project; a name may be typed (R94)
            box = QComboBox()
            box.setEditable(True)
            box.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
            box.setSizeAdjustPolicy(
                QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
            )
            box.setMinimumContentsLength(8)
            box.setObjectName(f"inspector_{spec.key}")
            box.addItem("")
            types = self.types()
            for key in self._pigtail_codes():
                box.addItem(key)
                code = types.colour_code(key)
                if code is not None:
                    box.setItemData(box.count() - 1, code.name, Qt.ItemDataRole.ToolTipRole)
            line = box.lineEdit()
            if line is not None:
                line.setPlaceholderText(S.NOT_GIVEN)
                line.editingFinished.connect(lambda k=spec.key: self._commit_part(k))
            box.activated.connect(lambda _i, k=spec.key: self._commit_part(k))
            return box
        if spec.key == "part_id" and self._part_list:
            box = QComboBox()
            box.setEditable(True)
            box.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
            box.setSizeAdjustPolicy(
                QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
            )
            box.setMinimumContentsLength(8)
            box.setObjectName(f"inspector_{spec.key}")
            box.addItem("")
            for pid, rec in self._part_list.items():
                box.addItem(pid)
                tip = part_details(pid, rec)
                box.setItemData(box.count() - 1, tip, Qt.ItemDataRole.ToolTipRole)
            line = box.lineEdit()
            if line is not None:
                line.setPlaceholderText(S.NOT_GIVEN)
                line.editingFinished.connect(lambda k=spec.key: self._commit_part(k))
            box.activated.connect(lambda _i, k=spec.key: self._commit_part(k))
            return box
        edit = QLineEdit()
        edit.setObjectName(f"inspector_{spec.key}")
        edit.setPlaceholderText(S.NOT_GIVEN)
        edit.editingFinished.connect(lambda k=spec.key: self._commit_text(k))
        return edit

    def _changed(self) -> None:
        """The document changed: show its values (and the fields of the harness when it became
        empty or not empty)."""
        if self._kind in ("", "harness") and self._read_selection()[0] != self._kind:
            self.rebuild()
        elif self._kind == "conn" and self._splice_like() != ("splice_termination" in self.editors):
            self.rebuild()  # it became a joint, or no longer is one
        else:
            self.refresh()

    def _splice_like(self) -> bool:
        """True when the one connector shown is a splice or a joint (it has a termination)."""
        doc = self.store.doc
        cid = self._targets[0][1] if self._targets else ""
        if cid not in doc.connectors:
            return "splice_termination" in self.editors  # the selection follows
        return doc.connectors[cid].get("style") == "simple" or doc.is_joint(cid)

    # ---- values -----------------------------------------------------------------------------
    def _values(self) -> list[dict[str, Any]]:
        """The current values of every target, one dict per target."""
        doc = self.store.doc
        out: list[dict[str, Any]] = []
        for t in self._targets:
            try:
                if t[0] == "conn":
                    c = doc.connectors[t[1]]
                    splice = (
                        {"splice_termination": doc.meta.pin(t[1], "1").termination}
                        if c.get("style") == "simple"
                        else {}
                    )
                    pins = doc.pins(t[1]) if doc.is_joint(t[1]) else []
                    if pins:  # a joint: the termination of its pins (all the same)
                        splice = {"splice_termination": doc.meta.pin(t[1], pins[0]).termination}
                    out.append(
                        {
                            "id": t[1],
                            "type": c.get("type"),
                            "subtype": c.get("subtype"),
                            "connector_notes": c.get("notes"),
                        }
                        | {k: c.get(w) for k, w in PART_KEYS.items()}
                        | doc.meta.connector(t[1]).to_dict()
                        | splice
                    )
                elif t[0] == "pin":
                    out.append(
                        {"signal": doc.signals(t[1]).get(t[2])} | doc.meta.pin(t[1], t[2]).to_dict()
                    )
                elif t[0] == "wire":
                    values = doc.wire_fields(t[1], int(t[2]))
                    values["length"] = length_text(doc.cables[t[1]]) or None  # with its unit
                    out.append({"cable": t[1]} | values)
                elif t[0] == "cable":
                    c = doc.cables[t[1]]
                    out.append(
                        {"cable_type": c.get("type"), "shield": S.YES if c.get("shield") else S.NO}
                        | {k: c.get(w) for k, w in PART_KEYS.items()}
                        | doc.meta.wire(t[1], "s").to_dict()
                    )
                elif t[0] == "harness":
                    values = doc.meta.harness.to_dict()
                    values["implements"] = implements_text(values.get("implements"))
                    out.append(
                        {k: values.get(m) for k, m in HARNESS_KEYS.items()}
                        | {k: metadata.value(doc, path) for k, path in METADATA_KEYS.items()}
                    )
            except (KeyError, ValueError):
                continue
        return out

    def refresh(self) -> None:
        values = self._values()
        for key, editor in self.editors.items():
            texts = {_text(v.get(key)) for v in values}
            mixed = len(texts) > 1
            text = "" if mixed or not texts else next(iter(texts))
            editor.blockSignals(True)
            if isinstance(editor, QCheckBox):
                editor.setChecked(not mixed and any(v.get(key) is True for v in values))
                editor.setToolTip(MIXED if mixed else FIELD_TIPS.get(key, ""))
            elif isinstance(editor, QComboBox) and editor.isEditable():
                line = editor.lineEdit()
                if line is None or not line.isModified():
                    index = editor.findText(text)
                    editor.setCurrentIndex(index)
                    editor.setEditText(text)
                editor.setToolTip(MIXED if mixed else "")
            elif isinstance(editor, QComboBox):
                index = editor.findData(text)
                if index < 0 and text and not mixed:  # a value of the file that is not a choice
                    editor.addItem(text, text)
                    index = editor.count() - 1
                editor.setCurrentIndex(max(index, 0))
                editor.setToolTip(MIXED if mixed else FIELD_TIPS.get(key, ""))
            elif not editor.isModified():
                editor.setText(text)
                editor.setCursorPosition(0)  # the start of a long value, not its end (VIS-11)
                editor.setPlaceholderText(MIXED if mixed else S.NOT_GIVEN)
            editor.blockSignals(False)
        self._show_auto()
        self._show_part(values)
        self._show_implements()
        if self.no_logo_button is not None:
            self.no_logo_button.setEnabled(metadata.logo_of(self.store.doc) is not None)
        self._show_tables()
        self._show_accessories()
        self._show_harness_fields()
        if self.face_panel is not None:
            self.face_panel.refresh()

    def _show_harness_fields(self) -> None:
        """The rows of the own fields of the harness: those of its kind, with their values."""
        if self.harness_rows is None:
            return
        harness = self.store.doc.meta.harness
        self.harness_rows.show(self.types().fields_of_kind(harness.kind), harness.fields)

    def _harness_field_edited(self, name: str, value: FieldValue | None) -> None:
        self.set_harness_field(name, value)

    def set_harness_field(self, name: str, value: FieldValue | None) -> bool:
        """Set the own field `name` of the harness (None: taken out), in one undo step."""
        if field_value(self.store.doc.meta.harness.fields, name) == value:
            return False

        def edit(doc: HarnessDoc) -> bool:
            h = doc.meta.harness
            doc.meta.harness = replace(h, fields=with_field_value(h.fields, name, value))
            return True

        what = S.UNDO_SET_FIELD.format(label=name)
        return self.store.apply(what, edit) is not None

    def auto_direction(self) -> str:
        """The direction read from the signal name of the selected pin ("" when the sidecar
        states one, or the name says none)."""
        if self._kind != "pin" or len(self._targets) != 1:
            return ""
        _, cid, pin = self._targets[0]
        try:
            return auto_direction(self.store.doc, cid, pin)
        except (KeyError, DocError):
            return ""

    def auto_role(self) -> str:
        """The role that the reviewed `role_map` gives the signal name of the selected pin (""
        when the sidecar states one, or no pattern gives one)."""
        if self._kind != "pin" or len(self._targets) != 1:
            return ""
        _, cid, pin = self._targets[0]
        try:
            return auto_role(self.store.doc, cid, pin, self.roles())
        except (KeyError, DocError):
            return ""

    def _show_auto(self) -> None:
        box = self.editors.get("direction")
        if isinstance(box, QComboBox):
            auto = self.auto_direction()
            box.setItemText(0, S.AUTO_VALUE.format(value=auto) if auto else "")
            box.setItemData(0, S.AUTO_DIRECTION_TIP if auto else None, Qt.ItemDataRole.ToolTipRole)
        line = self.editors.get("role")
        if isinstance(line, QLineEdit) and not line.text():
            role = self.auto_role()
            line.setPlaceholderText(S.AUTO_VALUE.format(value=role) if role else S.NOT_GIVEN)
            line.setToolTip(S.AUTO_ROLE_TIP if role else FIELD_TIPS.get("role", ""))

    def _show_part(self, values: list[dict[str, Any]]) -> None:
        if self.part_note is None:
            return
        ids = {str(v.get("part_id") or "") for v in values}
        pid = next(iter(ids)) if len(ids) == 1 else ""
        self.part_note.setText(part_details(pid, self._part_list.get(pid)) if pid else "")
        self.part_note.setVisible(bool(pid))

    # ---- edits ------------------------------------------------------------------------------
    def commit_pending(self) -> bool:
        """Set each field whose text is typed but not taken yet (no Enter, no Tab), as Save,
        Check and Export need it (AUD-15). False when a value is refused."""
        ok = True
        for key, editor in list(self.editors.items()):
            if self.editors.get(key) is not editor:  # an edit before rebuilt the fields
                continue
            line = editor.lineEdit() if isinstance(editor, QComboBox) else editor
            if isinstance(line, QLineEdit) and line.isModified():
                if isinstance(editor, QComboBox):
                    ok = self._commit_part(key) and ok
                else:
                    ok = self._commit_text(key) and ok
        return ok

    def _commit_text(self, key: str) -> bool:
        editor = self.editors.get(key)
        if not isinstance(editor, QLineEdit) or not editor.isModified():
            return True
        editor.setModified(False)
        return self.set_value(key, editor.text())

    def _commit_choice(self, key: str) -> None:
        editor = self.editors.get(key)
        if isinstance(editor, QComboBox):  # the first entry is "not given" (or an auto value)
            value = editor.currentData()
            self.set_value(key, "" if editor.currentIndex() <= 0 else str(value or ""))

    def clear_choice(self, box: QComboBox) -> None:
        """Delete in the choice field `box`: its value is "not given" (UX-CANVAS-06)."""
        for key, editor in self.editors.items():
            if editor is box:
                self._commit_choice(key)
                return

    def _commit_check(self, key: str) -> None:
        editor = self.editors.get(key)
        if isinstance(editor, QCheckBox):  # not ticked: the key goes
            self.set_value(key, TRUE_WORDS[0] if editor.isChecked() else "")

    def _commit_part(self, key: str) -> bool:
        editor = self.editors.get(key)
        if not isinstance(editor, QComboBox):
            return True
        line = editor.lineEdit()
        if line is not None:
            line.setModified(False)
        text = editor.currentText().strip()
        values = {str(v.get(key) or "") for v in self._values()}
        if values == {text}:
            return True
        return self.set_value(key, text)

    def set_value(self, key: str, text: str) -> bool:
        """Set field `key` of every selected item to `text` ("" = not given), in one undo
        step. Returns True when the document changed."""
        spec = self._fields.get(key)
        if spec is None or not self._targets:
            return False
        focus_key = self._focused_key()  # a rename rebuilds the panel more than once
        targets = list(self._targets)
        kind = self._kind

        def edit(doc: HarnessDoc) -> object:
            if kind == "wire" and key == "cable":  # the wires move: they get new ids
                new = text.strip() or None
                return [wire_id(*doc.move_wire(t[1], int(t[2]), new)) for t in targets]
            value = spec.value(text)
            for t in targets:
                try:
                    _EDITS[kind](doc, t, key, value)
                except MetaError as exc:  # the status line names the field already (HF7-18)
                    raise MetaError(without_path(str(exc))) from None
            return True

        cables = sorted({t[1] for t in targets}) if kind == "wire" else []
        if kind == "conn" and key == "id":
            what = S.UNDO_RENAME.format(old=targets[0][1], new=text.strip())
        elif kind == "wire" and key in CABLE_KEYS and len(cables) == 1:
            what = S.UNDO_SET_CABLE_FIELD.format(field=label_of(key).lower(), cable=cables[0])
        elif kind == "wire" and key == "cable":
            into = text.strip() or S.OWN_CABLES
            what = S.UNDO_MOVE_WIRES.format(n=len(targets), cable=into)
        else:
            what = S.UNDO_SET_FIELD.format(label=label_of(key).lower())
        result = self.store.apply(what, edit)
        ok = result is not None
        if not ok:
            self.refresh()
        elif kind == "conn" and key == "id":
            self.store.select([conn_id(text.strip())])
        elif kind == "wire" and key == "cable" and isinstance(result, list):
            self.store.select(result)
        elif kind == "wire" and key in CABLE_KEYS:  # say that the other wires changed too
            notes = [cable_field_message(self.store.doc, c, key) for c in cables]
            if any(notes):
                self.store.message.emit(" ".join(n for n in notes if n))
        if ok and self._focused_key() != focus_key:
            self._restore_focus(focus_key)
        self._report_rename(ok, kind, key, targets, text)
        return ok

    def _report_rename(
        self, ok: bool, kind: str, key: str, targets: list[tuple[str, ...]], text: str
    ) -> None:
        """Send `connector_renamed` after a rename of a connector (R43)."""
        if ok and kind == "conn" and key == "id" and text.strip() != targets[0][1]:
            self.connector_renamed.emit(targets[0][1], text.strip())


def _edit_conn(doc: HarnessDoc, t: tuple[str, ...], key: str, value: Any) -> None:
    cid = t[1]
    if key == "id":
        if value is None:
            raise DocError(S.NAME_THE_CONNECTOR)
        doc.rename_connector(cid, value)
    elif key in ("type", "subtype"):
        doc.set_connector(cid, **{key: value})
    elif key in PART_KEYS:
        doc.set_connector(cid, **{PART_KEYS[key]: value})
    elif key == "connector_notes":
        doc.set_connector_notes(cid, value)
    elif key == "splice_termination":
        doc.set_splice_termination(cid, value)
    else:
        set_connector_meta(doc, cid, key, value)


def _edit_pin(doc: HarnessDoc, t: tuple[str, ...], key: str, value: Any) -> None:
    _, cid, pin = t
    if key == "signal":
        doc.set_signal(cid, pin, value)
    else:
        set_pin_meta(doc, cid, pin, key, value)


def _edit_wire(doc: HarnessDoc, t: tuple[str, ...], key: str, value: Any) -> None:
    if key == "length":
        value = length_entry(doc, t[1], value)
    doc.set_wire(t[1], int(t[2]), **{key: value})


def _edit_cable(doc: HarnessDoc, t: tuple[str, ...], key: str, value: Any) -> None:
    if key == "shield":
        doc.set_shield(t[1], value == S.YES)
    elif key == "cable_type":
        doc.set_cable(t[1], type=value)
    elif key in PART_KEYS:  # one value, or one for each wire of a bundle
        if isinstance(value, list | tuple) and len(value) == 1:
            value = value[0]
        doc.set_cable(t[1], **{PART_KEYS[key]: value})
    else:
        doc.set_shield_meta(t[1], key, value)


def _edit_harness(doc: HarnessDoc, t: tuple[str, ...], key: str, value: Any) -> None:
    if key in METADATA_KEYS:
        metadata.set_value(doc, METADATA_KEYS[key], value)
    else:
        set_harness_meta(doc, HARNESS_KEYS[key], value)


_EDITS: dict[str, Callable[[HarnessDoc, tuple[str, ...], str, Any], None]] = {
    "harness": _edit_harness,
    "conn": _edit_conn,
    "pin": _edit_pin,
    "wire": _edit_wire,
    "cable": _edit_cable,
}
