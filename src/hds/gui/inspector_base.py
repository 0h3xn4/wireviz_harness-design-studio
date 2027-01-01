# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The lowest layer of the Inspector (`hds.gui.inspector`, roadmap R132): its state, the
selection it reads, the keyboard focus it keeps over a rebuild, the values it shows
(`refresh`) and the edits it takes (`set_value`, one undo step each), and the keys of its fields
that the window must not take (`_FieldKeys`)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QEvent, QObject, QSize, Qt, Signal
from PySide6.QtGui import QKeyEvent, QKeySequence
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from hds.blocks import Diagram
from hds.gui import empty_cables, metadata
from hds.gui import strings as S
from hds.gui.a11y import text_changed
from hds.gui.cell_table import CellTable
from hds.gui.commands import (
    DocStore,
    cable_field_message,
    cable_id,
    conn_id,
    length_text,
    split_id,
    wire_id,
)
from hds.gui.dialogs import part_details
from hds.gui.harness_fields import HarnessFieldRows
from hds.gui.icons import icon
from hds.gui.inspector_fields import (
    _EDITS,
    ADD_TYPE,
    BODY_KEYS,
    CABLE_KEYS,
    CABLE_TEXT_KEYS,
    FIELD_TIPS,
    HARNESS_KEYS,
    METADATA_KEYS,
    MIXED,
    PART_KEYS,
    TRUE_WORDS,
    TYPE_SECTIONS,
    Field,
    _text,
    became_list,
    implements_text,
    label_of,
    split_name_note,
    without_path,
)
from hds.gui.inspector_widgets import _CLEAR_KEYS, CutValueTip
from hds.gui.lookup import auto_direction, auto_role
from hds.gui.pin_face_view import FacePanel
from hds.gui.theme import current_theme
from hds.meta import FieldValue, MetaError, field_value, interface_value, with_field_value
from hds.vocabulary import SHIPPED, Types
from hds.yaml_writer import ACCESSORY_KEYS, BOM_ITEM_KEYS, DocError, HarnessDoc

if TYPE_CHECKING:
    from hds.gui.pin_table import PinTablePanel


#: The object name of the warning sign in a field that holds a refused text (HF8-30).
_REFUSED_SIGN = "inspector_refused_sign"


def _is_ctrl_e(event: QKeyEvent) -> bool:
    """Ctrl+E (File > Export…), which a text field on X11 takes as the end of the line."""
    mods = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
    return event.key() == Qt.Key.Key_E and mods == Qt.KeyboardModifier.ControlModifier


class _FieldKeys(QObject):
    """The keys of the fields of the Inspector that the window must not take:

    - Ctrl+Z (Ctrl+Y) in a text field undoes the typing of the field first; when the field has
      nothing of its own to undo (the value is taken), it is Edit > Undo (Redo) of the harness,
      not a key that does nothing (UX-CANVAS-05).
    - Delete or Backspace in a choice field clears the field ("not given"); in a check box it does
      nothing. It never deletes the selected connector, pin or wire (UX-CANVAS-06).
    - Esc goes back to the canvas (`canvas_requested`, R109); what was typed is kept, as with a
      click on the canvas.
    - Ctrl+E is File > Export… also in a text field (HF10-06): on Linux a text field took it as
      "go to the end of the line" and the key did nothing until a click on the canvas; End
      still goes there."""

    def __init__(self, inspector: InspectorBase) -> None:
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
            typed = isinstance(watched, QLineEdit) or (
                isinstance(watched, QComboBox) and watched.isEditable()
            )
            if typed and _is_ctrl_e(event):
                event.ignore()  # the shortcut of the window: Export… (HF10-06)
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


class InspectorBase(QWidget):
    """The state of the Inspector, the selection it reads, the values it shows and the edits it
    takes (roadmap R132): the lowest layer of `Inspector`."""

    pin_table_requested = Signal(str)  # the connector whose pin table to open
    diagram_requested = Signal(list)  # Show in block diagram: the interface ids to select
    connector_renamed = Signal(str, str)  # a connector got a new name: old, new (R43)
    canvas_requested = Signal()  # Esc in a field: back to the canvas (R109)
    # "Add… (Types of the project)" in Termination or Harness kind: the section of the Types
    # window to open (REC-17)
    types_requested = Signal(str)
    # a field began or stopped holding a refused text: the window title marks it unsaved (R158)
    refusals_changed = Signal()
    # True while a connector is renamed: the document first drops the old name from the
    # selection, which rebuilt the whole panel for nothing before the new name was selected and
    # it was rebuilt again (LAG2-03)
    _renaming = False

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
        self.logo_note: QLabel | None = None  # the logo file beside the buttons (VIS6-16)
        self.hash_button: QPushButton | None = None
        self.pigtail_button: QPushButton | None = None  # Apply pigtail colours (R94)
        # the parts that each part picker lists (field key -> parts: Part, Shield part), and the
        # note under each picker that says what the chosen part is
        self._part_lists: dict[str, dict[str, dict[str, Any]]] = {}
        self.part_notes: dict[str, QLabel] = {}
        self.cable_button: QPushButton | None = None
        self.pin_button: QPushButton | None = None
        # Add input and Add output of a solder joint (R96)
        self.joint_buttons: dict[str, QPushButton] = {}
        self.pin_panel: PinTablePanel | None = None  # the pin table of a connector
        # the pin table of the fields before, while `rebuild` makes the new fields (R232)
        self._spare_pins: PinTablePanel | None = None
        self.face_panel: FacePanel | None = None  # the pin face of a connector (R101)
        self.harness_rows: HarnessFieldRows | None = None  # the own fields of the harness (R74)
        self.tables: dict[str, CellTable] = {}  # the metadata tables of the harness
        self.accessories: CellTable | None = None  # of the selected connector or cable
        self.bom_items: CellTable | None = None  # the parts list lines of the harness (REC-12)
        self._accessory_target: tuple[str, str] = ("", "")  # (part, name)
        self.editors: dict[str, QLineEdit | QComboBox | QCheckBox] = {}
        self._fields: dict[str, Field] = {}
        self._kind = ""
        self._targets: list[tuple[str, ...]] = []
        # field key -> (the refused text, why): kept in its field, framed red, while the same
        # items are shown, as the System tab keeps a refused value (HF8-30, D6)
        self.refused: dict[str, tuple[str, str]] = {}
        self._refused_owner: tuple[str, tuple[tuple[str, ...], ...]] = ("", ())
        self._said_refusals: frozenset[str] = frozenset()  # as `refusals_changed` last said
        self._keys = _FieldKeys(self)
        self._cut_tip = CutValueTip(self)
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

    @property
    def part_note(self) -> QLabel | None:
        """The note under the Part field: what the chosen part of parts.json is."""
        return self.part_notes.get("part_id")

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

    def _pigtail_codes(self) -> tuple[str, ...]:
        """The pigtail colour codes to choose from: those of the project (`config/types.json`)
        and those the selected connectors name."""
        used = [str(v.get("pigtail") or "") for v in self._values()]
        return self.types().offered_colour_codes(used)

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

    def _show_accessories(self) -> None:
        if self.accessories is None:
            return
        part, name = self._accessory_target
        try:
            items = self.store.doc.accessories(part, name)
        except DocError:  # it is gone: the selection follows
            return
        doc = self.store.doc
        rows = [
            [*(_text(a.get(k)) for k in ACCESSORY_KEYS), doc.accessory_part(part, name, i) or ""]
            for i, a in enumerate(items)
        ]  # the WireViz fields, then the sidecar part (R146)
        self.accessories.cells.set_rows([*rows, []])
        self.accessories.updateGeometry()

    def _show_bom_items(self) -> None:
        if self.bom_items is None:
            return
        rows = [[_text(a.get(k)) for k in BOM_ITEM_KEYS] for a in self.store.doc.bom_items()]
        self.bom_items.cells.set_rows([*rows, []])
        self.bom_items.updateGeometry()

    def _show_tables(self) -> None:
        for item, table in self.tables.items():
            table.cells.set_rows([*metadata.table_rows(self.store.doc, item), []])
            table.updateGeometry()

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
                            "pins": len(doc.pins(t[1])),
                            "connector_notes": c.get("notes"),
                        }
                        | {k: c.get(w) for k, w in BODY_KEYS.items()}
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
                    shield = doc.meta.wire(t[1], "s")
                    out.append(
                        {
                            "cable_id": t[1],
                            "cable_type": c.get("type"),
                            "shield": S.YES if c.get("shield") else S.NO,
                            "shield_part_id": shield.part_id,
                        }
                        | {k: c.get(w) for k, w in (PART_KEYS | BODY_KEYS).items()}
                        | {k: c.get(w) for k, w in CABLE_TEXT_KEYS.items()}
                        | {k: v for k, v in shield.to_dict().items() if k != "part_id"}
                    )
                elif t[0] == "harness":
                    values = doc.meta.harness.to_dict()
                    values["implements"] = implements_text(values.get("implements"))
                    out.append(
                        {k: values.get(m) for k, m in HARNESS_KEYS.items()}
                        | {k: metadata.value(doc, path) for k, path in METADATA_KEYS.items()}
                        | {"company": metadata.company_shown(doc)}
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
                if key in self.refused:  # the refused text stays in its field (HF8-30)
                    if line is not None and not line.isModified():
                        editor.setEditText(self.refused[key][0])
                elif line is None or not line.isModified():
                    index = editor.findText(text)
                    editor.setCurrentIndex(index)
                    editor.setEditText(text)
                editor.setToolTip(MIXED if mixed else "")
            elif isinstance(editor, QComboBox):
                _show_choice(editor, text, mixed)
                editor.setToolTip(MIXED if mixed else FIELD_TIPS.get(key, ""))
            elif key in self.refused:  # the refused text stays in its field (HF8-30)
                kept = self.refused[key][0]
                if not editor.isModified() and editor.text() != kept:
                    editor.setText(kept)
                    editor.setCursorPosition(0)
            elif not editor.isModified():
                editor.setText(text)
                editor.setCursorPosition(0)  # the start of a long value, not its end (VIS-11)
                editor.setPlaceholderText(MIXED if mixed else S.NOT_GIVEN)
            editor.blockSignals(False)
            self._mark(key, editor)
        self._show_auto()
        self._show_part(values)
        self._show_implements()
        if self.no_logo_button is not None:
            self.no_logo_button.setEnabled(metadata.logo_of(self.store.doc) is not None)
        if self.logo_note is not None:
            self.logo_note.setText(metadata.logo_note(self.store.doc))
        self._show_tables()
        self._show_bom_items()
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
            line.setPlaceholderText(S.AUTO_ROLE_VALUE.format(value=role) if role else S.NOT_GIVEN)
            line.setToolTip(S.AUTO_ROLE_TIP if role else FIELD_TIPS.get("role", ""))

    def _show_part(self, values: list[dict[str, Any]]) -> None:
        for key, note in self.part_notes.items():
            ids = {str(v.get(key) or "") for v in values}
            pid = next(iter(ids)) if len(ids) == 1 else ""
            listed = self._part_lists.get(key, {})
            note.setText(part_details(pid, listed.get(pid)) if pid else "")
            note.setVisible(bool(pid))

    # ---- refused values (HF8-30) -------------------------------------------------------------
    def _keep_refusals(self) -> None:
        """A refused text stays while the same items are shown; another selection drops it, and
        its field shows the value of the file (as the System tab does, HF8-30)."""
        owner = (self._kind, tuple(self._targets))
        if owner != self._refused_owner:
            self.refused = {}
        self._refused_owner = owner
        self._say_refusals()

    def _say_refusals(self) -> None:
        """Send `refusals_changed` when the fields that hold a refused text changed, so that the
        window title shows the `*` of unsaved work while one is held (R158, HF9-13 rest)."""
        keys = frozenset(self.refused)
        if keys != self._said_refusals:
            self._said_refusals = keys
            self.refusals_changed.emit()

    def _mark(self, key: str, editor: QLineEdit | QComboBox | QCheckBox) -> None:
        """Frame the text field of `key` red, with a warning sign and the reason in its tooltip
        and accessible description, while it holds a refused text; else take the mark off (the
        same cues as a refused value on the System tab, `hds.gui.block_fields`)."""
        line = editor.lineEdit() if isinstance(editor, QComboBox) else editor
        if not isinstance(line, QLineEdit):
            return
        held = self.refused.get(key)
        tip = S.INSPECTOR_REFUSED_TIP.format(reason=held[1]) if held is not None else ""
        sign = next((a for a in line.actions() if a.objectName() == _REFUSED_SIGN), None)
        if held is None and sign is None and not line.property("refused"):
            return  # never marked: nothing to take off (the tooltip is the field's own)
        if held is not None and sign is not None and line.toolTip() == tip:
            return
        line.setProperty("refused", held is not None)  # the theme frames it (status.critical)
        line.style().unpolish(line)
        line.style().polish(line)
        if held is not None and sign is None:  # a second cue besides the frame (A11Y-14)
            sign = line.addAction(
                icon("warning", "status.critical"), QLineEdit.ActionPosition.TrailingPosition
            )
            sign.setObjectName(_REFUSED_SIGN)
            sign.setToolTip(S.FIELD_REFUSED_SIGN)
        elif held is None and sign is not None:
            line.removeAction(sign)
        line.setToolTip(tip or FIELD_TIPS.get(key, ""))
        if line.accessibleDescription() != tip:
            line.setAccessibleDescription(tip)
            text_changed(line, description=True)

    def held_refusals(self) -> list[str]:
        """One sentence per field that holds a refused text: the field, the value that the file
        keeps and the text that was not taken (HF9-13). Each Save says them, and a close asks,
        so that a "Saved" is never read as "the typed value is saved"."""
        if not self.refused:
            return []
        values = self._values()
        lines: list[str] = []
        for key, (typed, _why) in self.refused.items():
            if key not in self.editors:
                continue
            texts = {_text(v.get(key)) for v in values}
            if len(texts) > 1:
                kept = S.REFUSED_KEPT_MIXED
            else:
                kept = next(iter(texts), "") or S.NOT_GIVEN
            lines.append(S.REFUSED_KEPT.format(label=self._label(key), kept=kept, typed=typed))
        return lines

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
                    ok = self._commit_text(key, hold=False) and ok
        return ok

    def _commit_text(self, key: str, hold: bool = True) -> bool:
        """Set the text typed in the field of `key` (Enter, Tab, or `commit_pending`). A refused
        text stays in the field (HF8-30). After Enter or Tab it stays typed (`hold`), so that the
        next Save or close says why once more and stays, as on the System tab; after that one
        (`commit_pending`) the next Save or close goes on, and the file keeps its value."""
        editor = self.editors.get(key)
        if not isinstance(editor, QLineEdit) or not editor.isModified():
            return True
        editor.setModified(False)
        ok = self.set_value(key, editor.text())
        if not ok and hold and key in self.refused and self.editors.get(key) is editor:
            editor.setModified(True)
        return ok

    def _commit_choice(self, key: str) -> None:
        editor = self.editors.get(key)
        if isinstance(editor, QComboBox) and editor.currentData() == ADD_TYPE:
            self.refresh()  # no value: the field shows its value again (REC-17)
            section = TYPE_SECTIONS[key]
            self.store.message.emit(S.ADD_TYPE_OPENED.format(what=S.ADD_TYPE_WHAT[section]))
            self.types_requested.emit(section)
            return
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
            if self.refused.pop(key, None) is not None:  # the value of the file again
                self._mark(key, editor)
                self._say_refusals()
            return True
        return self.set_value(key, text)

    def rebuild(self, *_: object) -> None:
        """Build the panel for the selection (`Inspector`)."""

    def _renamed_in_place(self, cid: str) -> bool:
        """Select the renamed connector `cid` and show it in the fields of its old name; False
        when the panel must be built again for it (`Inspector`)."""
        return False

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
            grown: dict[str, int] = {}  # connector -> the pins added (V645-B-02)
            for t in targets:
                before = len(doc.pins(t[1])) if kind == "conn" and key == "pins" else 0
                try:
                    _EDITS[kind](doc, t, key, value)
                except MetaError as exc:  # the status line names the field already (HF7-18)
                    raise MetaError(without_path(str(exc))) from None
                if kind == "conn" and key == "pins":
                    grown[t[1]] = len(doc.pins(t[1])) - before
            if grown:  # the blocks below make room for the new pin rows
                self.store.room_for_pins(doc, grown)
            return True

        cables = sorted({t[1] for t in targets}) if kind == "wire" else []
        names_before = self._names_before(kind, key)
        renaming = kind == "conn" and key == "id"
        # a cable rename selects the cable under its new name next (REC-11)
        self._renaming = renaming or (kind == "cable" and key == "cable_id")
        # the pin table follows the new name at once: it shows the same rows, and the fields of
        # the new name show it again (R232: made again, 0.1 s for a connector of 1,244 pins)
        pins = self.pin_panel if renaming else None
        if pins is not None and pins.cid == targets[0][1]:
            pins.cid = text.strip()
        else:
            pins = None
        result: object = None
        try:
            result = self._apply_value(key, text, _undo_text(kind, key, targets, text), edit)
        finally:
            self._renaming = False
            if pins is not None and result is None:
                pins.cid = targets[0][1]  # refused: the old name stays
                pins.refresh()
        ok = result is not None  # refused: `_apply_value` said why and showed the values again
        if ok:
            self._after_value(kind, key, text, result, cables)
        if ok and self._focused_key() != focus_key:
            self._restore_focus(focus_key)
        self._report_rename(ok, kind, key, targets, text)
        if ok:
            self._say_split(names_before, text)
        return ok

    def _after_value(
        self, kind: str, key: str, text: str, result: object, cables: list[str]
    ) -> None:
        """What follows a value that was taken: a renamed connector or cable is selected under
        its new name, moved wires are selected (and a cable they left empty is offered for
        removal, REC-11), and a gauge or length of a cable says which other wires changed."""
        if kind == "conn" and key == "id" and not self._renamed_in_place(text.strip()):
            self._select_renamed(conn_id(text.strip()))
        elif kind == "cable" and key == "cable_id":
            self._select_renamed(cable_id(text.strip()))
        elif kind == "wire" and key == "cable" and isinstance(result, list):
            self.store.select(result)
            empty_cables.offer_removal(self.store, self, cables)
        elif kind == "wire" and key in CABLE_KEYS:  # say that the other wires changed too
            notes = [cable_field_message(self.store.doc, c, key) for c in cables]
            if any(notes):
                self.store.message.emit(" ".join(n for n in notes if n))

    def _select_renamed(self, new_id: str) -> None:
        if self.store.selection == [new_id]:
            self.rebuild()  # the selection did not change: show the new values
        else:
            self.store.select([new_id])

    def _names_before(self, kind: str, key: str) -> list[Any]:
        """The interface names of the connectors before an edit of their Interface field."""
        if kind == "conn" and key == "interface":
            return [v.get("interface") for v in self._values()]
        return []

    def _say_split(self, names_before: list[Any], text: str) -> None:
        """A name with a comma that the text typed splits into several names (decision D4):
        the status line says so (PRW-15)."""
        typed = interface_value(text)
        split = next((n for n in (split_name_note(b, typed) for b in names_before) if n), "")
        # the first list on a connector: a colleague on 6.40 can no longer open it (UPG-11/13)
        older = S.INTERFACE_LIST_OLDER if any(became_list(b, typed) for b in names_before) else ""
        if split or older:
            self.store.message.emit(" ".join(t for t in (split, older) if t))

    def _apply_value(
        self, key: str, text: str, what: str, edit: Callable[[HarnessDoc], object]
    ) -> object:
        """Run `edit` as the undo step `what`; None when refused. A text that is no value of the
        field (`abc` in a number field) is refused with the message of the field, which names it
        once (HF8-30: not `Set depth (mm): Depth (mm): 'abc' is not a number.`). A refused text
        stays in its field, framed, with the reason (D6); the values are shown again."""
        held = self.refused.pop(key, None)  # a new text: the refusal before ends
        spec = self._fields[key]
        refusal = None
        if key in TYPE_CHOICE_KEYS and text.strip():
            # the choices come from config/types.json: with it unreadable they are the shipped
            # ones, and a kind or termination outside the team's would be written (UPG-09)
            refusal = self.store.types_problem()
        if refusal is None and not (self._kind == "wire" and key == "cable"):
            try:
                spec.value(text)
            except DocError as exc:
                refusal = str(exc)
        reasons: list[str] = []
        self.store.failed.connect(reasons.append)
        try:
            if refusal is None:
                result = self.store.apply(what, edit)
            else:
                result = None
                self.store.message.emit(refusal)
                self.store.failed.emit(refusal)
        finally:
            self.store.failed.disconnect(reasons.append)
        if result is None:
            editor = self.editors.get(key)
            typed = isinstance(editor, QLineEdit) or (
                isinstance(editor, QComboBox) and editor.isEditable()
            )
            if typed and reasons:
                self.refused[key] = (text, reasons[0])
            elif held is not None:
                self.refused[key] = held
            self.refresh()
        self._say_refusals()
        return result

    def _report_rename(
        self, ok: bool, kind: str, key: str, targets: list[tuple[str, ...]], text: str
    ) -> None:
        """Send `connector_renamed` after a rename of a connector (R43)."""
        if ok and kind == "conn" and key == "id" and text.strip() != targets[0][1]:
            self.connector_renamed.emit(targets[0][1], text.strip())


def _show_choice(box: QComboBox, text: str, mixed: bool) -> None:
    """Show the value `text` in the choice box `box` (the first entry when mixed or empty). A
    value of the file that is not a choice is added, before "Add…", which stays last (REC-17)."""
    index = box.findData(text)
    if index < 0 and text and not mixed:
        at = box.findData(ADD_TYPE)
        index = at if at >= 0 else box.count()
        box.insertItem(index, text, text)
    box.setCurrentIndex(max(index, 0))


#: the fields whose choices come from config/types.json (UPG-09)
TYPE_CHOICE_KEYS = frozenset({"harness_kind", "termination", "splice_termination", "pigtail"})


def _undo_text(kind: str, key: str, targets: list[tuple[str, ...]], text: str) -> str:
    """The text of the undo step that sets field `key` of `targets` (of kind `kind`)."""
    cables = sorted({t[1] for t in targets}) if kind == "wire" else []
    if kind in ("conn", "cable") and key in ("id", "cable_id"):
        return S.UNDO_RENAME.format(old=targets[0][1], new=text.strip())
    if kind == "wire" and key in CABLE_KEYS and len(cables) == 1:
        return S.UNDO_SET_CABLE_FIELD.format(field=label_of(key).lower(), cable=cables[0])
    if kind == "wire" and key == "cable":
        into = text.strip() or S.OWN_CABLES
        return S.UNDO_MOVE_WIRES.format(n=len(targets), cable=into)
    return S.UNDO_SET_FIELD.format(label=label_of(key).lower())
