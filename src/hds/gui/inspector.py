# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The panel on the right: it edits what is selected.

- one connector: name, type, subtype and the sidecar fields (`ConnectorMeta`);
- one pin: signal and the sidecar fields (`PinMeta`);
- one or more wires: cable, signal, colour, gauge, length and the sidecar fields (`WireMeta`).
  With more than one wire, a value goes to all of them; a new cable name moves the wires into
  that cable. "Edit cable" selects the cable of the wires;
- one cable: the WireViz `shield` (yes or no) and the sidecar data of the shield ends
  (`wires.<cable>.s`).

Every edit is one `store.apply` (one undo step). An empty field means "not given": the panel
never fills in a default. Two read-only helps:
- with a reviewed `parts.json` (`hds.config.reviewed_parts`), the Part field lists its parts and
  tells what the chosen one is (description, maker, approval, ratings); a part ID that is not
  in the list can still be typed;
- for a pin with no stated direction, the empty choice of Direction shows the direction that
  the rules read from the signal name, as `out (auto)`. It is not written to the sidecar: choose
  `out` to state it."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, fields
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from hds.gui.commands import DocStore, cable_id, conn_id, split_id, wire_id
from hds.gui.dialogs import part_details, parts_for
from hds.gui.lookup import auto_direction
from hds.gui.theme import current_theme, mark
from hds.meta import (
    DIRECTIONS,
    LENGTH_TO,
    TERMINATIONS,
    ConnectorMeta,
    PinMeta,
    WireMeta,
)
from hds.yaml_writer import SHIELD_FIELDS, DocError, HarnessDoc

CHOICES: dict[str, tuple[str, ...]] = {
    "direction": DIRECTIONS,
    "termination": TERMINATIONS,
    "length_to": LENGTH_TO,
}
LABELS = {
    "id": "Name",
    "icd_doc": "ICD document",
    "icd_version": "ICD version",
    "icd_link": "ICD link",
    "depth_mm": "Depth (mm)",
    "part_id": "Part",
    "max_mating_cycles": "Max mating cycles",
    "current_a": "Current (A)",
    "strip_a_mm": "Strip A (mm)",
    "strip_b_mm": "Strip B (mm)",
    "length": "Length (m)",
    "rows": "Pin rows",
    "checked_on": "Checked on (YYYY-MM-DD)",
    "emc_class": "EMC class",
    "checked_sha256": "Check hash (SHA-256)",
}
MIXED = "(several values)"
AUTO = "(auto)"
YES_NO = ("yes", "no")


def label_of(key: str) -> str:
    return LABELS.get(key, key.replace("_", " ").capitalize())


@dataclass(frozen=True)
class Field:
    key: str
    choices: tuple[str, ...] | None = None
    number: type | None = None  # float or int: the text is read as a number

    def value(self, text: str) -> Any:
        """The value of the text typed; None for an empty field."""
        text = text.strip()
        if not text:
            return None
        if self.number is not None:
            try:
                return self.number(text)
            except ValueError:
                kind = "a whole number" if self.number is int else "a number"
                raise DocError(f"{label_of(self.key)}: '{text}' is not {kind}.") from None
        return text


def _meta_fields(cls: type) -> list[Field]:
    out = []
    for f in fields(cls):
        kind = str(f.type)
        number: type | None = (
            int if kind.startswith("int") else (float if kind.startswith("float") else None)
        )
        out.append(Field(f.name, CHOICES.get(f.name), number))
    return out


CONNECTOR_FIELDS = [Field("id"), Field("type"), Field("subtype"), *_meta_fields(ConnectorMeta)]
PIN_FIELDS = [Field("signal"), *_meta_fields(PinMeta)]
WIRE_FIELDS = [
    Field("cable"),
    Field("signal"),
    Field("colour"),
    Field("gauge"),
    Field("length"),
    *_meta_fields(WireMeta),
]
CABLE_FIELDS = [Field("shield", YES_NO), *(Field(k) for k in SHIELD_FIELDS)]


def _record(cls: Any, path: str, old: Any, key: str, value: Any) -> Any:
    raw = old.to_dict()
    if value is None:
        raw.pop(key, None)
    else:
        raw[key] = value
    return cls.read(path, raw)


def set_connector_meta(doc: HarnessDoc, cid: str, key: str, value: Any) -> None:
    if cid not in doc.connectors:
        raise DocError(f"There is no connector {cid}.")
    rec = _record(ConnectorMeta, f"connectors.{cid}", doc.meta.connector(cid), key, value)
    missing = rec.rows.missing(doc.pins(cid)) if rec.rows is not None else []
    if missing:
        raise DocError(f"Pin rows: {cid} has no pin {missing[0]}.")
    if rec.to_dict():
        doc.meta.connectors[cid] = rec
    else:
        doc.meta.connectors.pop(cid, None)


def set_pin_meta(doc: HarnessDoc, cid: str, pin: str, key: str, value: Any) -> None:
    if cid not in doc.connectors or pin not in doc.pins(cid):
        raise DocError(f"There is no pin {cid}:{pin}.")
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
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


class Inspector(QWidget):
    """Edits the selection of the store. See the module text."""

    def __init__(
        self,
        store: DocStore,
        parent: QWidget | None = None,
        parts: Callable[[], dict[str, dict[str, Any]]] = dict,
    ) -> None:
        super().__init__(parent)
        self.store = store
        self.parts = parts
        self._part_list: dict[str, dict[str, Any]] = {}
        self.part_note: QLabel | None = None
        self.cable_button: QPushButton | None = None
        self.editors: dict[str, QLineEdit | QComboBox] = {}
        self._fields: dict[str, Field] = {}
        self._kind = ""
        self._targets: list[tuple[str, ...]] = []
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
        self._form_host: QWidget | None = None
        store.selection_changed.connect(self.rebuild)
        store.changed.connect(self.refresh)
        self.rebuild()

    # ---- what is selected -------------------------------------------------------------------
    def _read_selection(self) -> tuple[str, list[tuple[str, ...]]]:
        parts = [split_id(s) for s in self.store.selection]
        kinds = {p[0] for p in parts}
        if not parts:
            return "", []
        if kinds == {"wire"}:
            return "wire", parts
        if len(parts) == 1 and kinds <= {"conn", "pin", "cable"}:
            return parts[0][0], parts
        return "mixed", parts

    def rebuild(self, *_: object) -> None:
        self._kind, self._targets = self._read_selection()
        self.editors = {}
        self._fields = {}
        host = QWidget()
        form = QFormLayout(host)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setContentsMargins(0, 0, 0, 0)
        form.setVerticalSpacing(current_theme().space(8))
        specs: list[Field] = []
        self.part_note = None
        if self._kind == "":
            self.title.setText("Select a connector, a pin or wires to change their values.")
        elif self._kind == "mixed":
            self.title.setText(
                f"{len(self._targets)} items are selected. Select only wires to change "
                "them together."
            )
        elif self._kind == "conn":
            self.title.setText(f"Connector {self._targets[0][1]}")
            specs = CONNECTOR_FIELDS
        elif self._kind == "pin":
            cid, pin = self._targets[0][1], self._targets[0][2]
            self.title.setText(f"Pin {cid}:{pin}")
            specs = PIN_FIELDS
        elif self._kind == "cable":
            self.title.setText(f"Cable {self._targets[0][1]}")
            specs = CABLE_FIELDS
        else:
            n = len(self._targets)
            self.title.setText(
                f"Wire {self._targets[0][1]}:{self._targets[0][2]}" if n == 1 else f"{n} wires"
            )
            specs = WIRE_FIELDS
        heading = bool(specs)
        kind = {"conn": "connector", "wire": "wire"}.get(self._kind, "")
        self._part_list = parts_for(self.parts(), kind) if kind else {}
        mark(self.title, "muted", not heading)
        self.title.setFont(
            current_theme().font("section" if heading else "base", weight=600 if heading else 400)
        )
        for spec in specs:
            editor = self._editor(spec)
            self.editors[spec.key] = editor
            self._fields[spec.key] = spec
            form.addRow(label_of(spec.key), editor)
            if spec.key == "part_id" and self._part_list:
                self.part_note = QLabel()
                self.part_note.setWordWrap(True)
                self.part_note.setObjectName("inspector_part_note")
                mark(self.part_note, "muted")
                form.addRow("", self.part_note)
        self.cable_button = None
        cables = {t[1] for t in self._targets} if self._kind == "wire" else set()
        if len(cables) == 1:
            cable = next(iter(cables))
            self.cable_button = QPushButton(f"Edit cable {cable}")
            self.cable_button.setObjectName("inspector_edit_cable")
            self.cable_button.setToolTip("Select the cable: its shield and shield ends")
            self.cable_button.clicked.connect(lambda: self.store.select([cable_id(cable)]))
            form.addRow("", self.cable_button)
        old = self.scroll_area.takeWidget()
        if old is not None:
            old.deleteLater()
        self.scroll_area.setWidget(host)
        self._form_host = host
        self.refresh()

    def _editor(self, spec: Field) -> QLineEdit | QComboBox:
        if spec.choices is not None:
            box = QComboBox()
            box.addItems(["", *spec.choices])
            box.setObjectName(f"inspector_{spec.key}")
            box.activated.connect(lambda _i, k=spec.key: self._commit_choice(k))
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
                line.setPlaceholderText("not given")
                line.editingFinished.connect(lambda k=spec.key: self._commit_part(k))
            box.activated.connect(lambda _i, k=spec.key: self._commit_part(k))
            return box
        edit = QLineEdit()
        edit.setObjectName(f"inspector_{spec.key}")
        edit.setPlaceholderText("not given")
        edit.editingFinished.connect(lambda k=spec.key: self._commit_text(k))
        return edit

    # ---- values -----------------------------------------------------------------------------
    def _values(self) -> list[dict[str, Any]]:
        """The current values of every target, one dict per target."""
        doc = self.store.doc
        out: list[dict[str, Any]] = []
        for t in self._targets:
            try:
                if t[0] == "conn":
                    c = doc.connectors[t[1]]
                    out.append(
                        {"id": t[1], "type": c.get("type"), "subtype": c.get("subtype")}
                        | doc.meta.connector(t[1]).to_dict()
                    )
                elif t[0] == "pin":
                    out.append(
                        {"signal": doc.signals(t[1]).get(t[2])} | doc.meta.pin(t[1], t[2]).to_dict()
                    )
                elif t[0] == "wire":
                    out.append({"cable": t[1]} | doc.wire_fields(t[1], int(t[2])))
                elif t[0] == "cable":
                    c = doc.cables[t[1]]
                    out.append(
                        {"shield": "yes" if c.get("shield") else "no"}
                        | doc.meta.wire(t[1], "s").to_dict()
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
            if isinstance(editor, QComboBox) and editor.isEditable():
                line = editor.lineEdit()
                if line is None or not line.isModified():
                    index = editor.findText(text)
                    editor.setCurrentIndex(index)
                    editor.setEditText(text)
                editor.setToolTip(MIXED if mixed else "")
            elif isinstance(editor, QComboBox):
                index = editor.findText(text)
                editor.setCurrentIndex(max(index, 0))
                editor.setToolTip(MIXED if mixed else "")
            elif not editor.isModified():
                editor.setText(text)
                editor.setPlaceholderText(MIXED if mixed else "not given")
            editor.blockSignals(False)
        self._show_auto()
        self._show_part(values)

    def auto_direction(self) -> str:
        """The direction read from the signal name of the selected pin ("" when the sidecar
        states one, or the name says none)."""
        if self._kind != "pin" or not self._targets:
            return ""
        _, cid, pin = self._targets[0]
        try:
            return auto_direction(self.store.doc, cid, pin)
        except (KeyError, DocError):
            return ""

    def _show_auto(self) -> None:
        box = self.editors.get("direction")
        if not isinstance(box, QComboBox):
            return
        auto = self.auto_direction()
        box.setItemText(0, f"{auto} {AUTO}" if auto else "")
        box.setItemData(
            0,
            "Read from the signal name; not written. Choose a direction to state it."
            if auto
            else None,
            Qt.ItemDataRole.ToolTipRole,
        )

    def _show_part(self, values: list[dict[str, Any]]) -> None:
        if self.part_note is None:
            return
        ids = {str(v.get("part_id") or "") for v in values}
        pid = next(iter(ids)) if len(ids) == 1 else ""
        self.part_note.setText(part_details(pid, self._part_list.get(pid)) if pid else "")
        self.part_note.setVisible(bool(pid))

    # ---- edits ------------------------------------------------------------------------------
    def _commit_text(self, key: str) -> None:
        editor = self.editors.get(key)
        if not isinstance(editor, QLineEdit) or not editor.isModified():
            return
        editor.setModified(False)
        self.set_value(key, editor.text())

    def _commit_choice(self, key: str) -> None:
        editor = self.editors.get(key)
        if isinstance(editor, QComboBox):  # the first entry is "not given" (or an auto value)
            self.set_value(key, "" if editor.currentIndex() <= 0 else editor.currentText())

    def _commit_part(self, key: str) -> None:
        editor = self.editors.get(key)
        if not isinstance(editor, QComboBox):
            return
        line = editor.lineEdit()
        if line is not None:
            line.setModified(False)
        text = editor.currentText().strip()
        values = {str(v.get(key) or "") for v in self._values()}
        if values == {text}:
            return
        self.set_value(key, text)

    def set_value(self, key: str, text: str) -> bool:
        """Set field `key` of every selected item to `text` ("" = not given), in one undo
        step. Returns True when the document changed."""
        spec = self._fields.get(key)
        if spec is None or not self._targets:
            return False
        targets = list(self._targets)
        kind = self._kind

        def edit(doc: HarnessDoc) -> object:
            if kind == "wire" and key == "cable":  # the wires move: they get new ids
                new = text.strip() or None
                return [wire_id(*doc.move_wire(t[1], int(t[2]), new)) for t in targets]
            value = spec.value(text)
            for t in targets:
                _EDITS[kind](doc, t, key, value)
            return True

        if kind == "conn" and key == "id":
            what = f"Rename {targets[0][1]} to {text.strip()}"
        elif kind == "wire" and key == "cable":
            what = f"Move {len(targets)} wires into {text.strip() or 'cables of their own'}"
        else:
            what = f"Set {label_of(key).lower()}"
        result = self.store.apply(what, edit)
        ok = result is not None
        if not ok:
            self.refresh()
        elif kind == "conn" and key == "id":
            self.store.select([conn_id(text.strip())])
        elif kind == "wire" and key == "cable" and isinstance(result, list):
            self.store.select(result)
        return ok


def _edit_conn(doc: HarnessDoc, t: tuple[str, ...], key: str, value: Any) -> None:
    cid = t[1]
    if key == "id":
        if value is None:
            raise DocError("Give the connector a name.")
        doc.rename_connector(cid, value)
    elif key in ("type", "subtype"):
        doc.set_connector(cid, **{key: value})
    else:
        set_connector_meta(doc, cid, key, value)


def _edit_pin(doc: HarnessDoc, t: tuple[str, ...], key: str, value: Any) -> None:
    _, cid, pin = t
    if key == "signal":
        doc.set_signal(cid, pin, value)
    else:
        set_pin_meta(doc, cid, pin, key, value)


def _edit_wire(doc: HarnessDoc, t: tuple[str, ...], key: str, value: Any) -> None:
    doc.set_wire(t[1], int(t[2]), **{key: value})


def _edit_cable(doc: HarnessDoc, t: tuple[str, ...], key: str, value: Any) -> None:
    if key == "shield":
        doc.set_shield(t[1], value == "yes")
    else:
        doc.set_shield_meta(t[1], key, value)


_EDITS: dict[str, Callable[[HarnessDoc, tuple[str, ...], str, Any], None]] = {
    "conn": _edit_conn,
    "pin": _edit_pin,
    "wire": _edit_wire,
    "cable": _edit_cable,
}
