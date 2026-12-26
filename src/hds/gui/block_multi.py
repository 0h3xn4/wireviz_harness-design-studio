# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The page of the Properties (`hds.gui.block_properties`) when several items of the block
diagram are selected (roadmap R69): the values they share, and one change for all of them.

- **What is shown:** only what every selected item has. Blocks: type, models, subsystem,
  requirement IDs, the own fields of their type (when they all have the same fields), notes.
  Links: type, requirement IDs, own fields, notes. Blocks and links together: requirement IDs
  and notes; with a subsystem in the selection: notes only.
- **Several values:** a value that differs shows "several values" (an empty field, a first
  entry of a choice box, a square in a model tick) and stays as it is on each item until the
  person types or chooses a value: leaving a field never writes it.
- **One change for all:** each change is one undo step of the editor
  (`CanvasCommands.edit_selected`, `hds.block_edit.edit_many`), and the status bar names each
  item changed and each item that the change does not fit (a model on a GSE block)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from hds import block_edit
from hds.block_outputs import reqs_text
from hds.blocks import (
    Block,
    BlocksError,
    Diagram,
    FieldValue,
    Interface,
    field_value,
    reqs_from_text,
)
from hds.gui import strings as S
from hds.gui.block_canvas_items import kind_of, name_of
from hds.gui.block_fields import FieldRows, ReqCompleter, TypeBox, unknown_reqs_text
from hds.gui.dialogs import note_label
from hds.vocabulary import FieldDef

if TYPE_CHECKING:
    from hds.gui.block_editor import BlockEditor


def parent_text(d: Diagram, name: str) -> str:
    """The subsystem `name` as a choice of the Subsystem box: `AOCS (folded)` when it is folded
    or inside a folded one (HF4-13)."""
    return S.FOLDED_CHOICE.format(name=name) if block_edit.is_folded(d, name) else name


def unfolded_text(names: Sequence[str]) -> str:
    """The status words for the folded subsystems `names` that a move unfolded."""
    return S.MOVED_UNFOLDED.format(
        names=", ".join(names), verb="was" if len(names) == 1 else "were"
    )


SEVERAL = "\x00several"  # the data of the entry "(several values)"; no name holds a NUL


class MixedTick(QCheckBox):
    """The tick of a model: ticked (every selected block that can have models has it), a
    square (only some) or empty. A click ticks it (the model is added to each block) or, when
    ticked, clears it (the model is taken away); it never goes back to the square."""

    def __init__(self, text: str) -> None:
        super().__init__(text)
        self.setTristate(True)

    def nextCheckState(self) -> None:  # noqa: N802 (Qt)
        on = self.checkState() != Qt.CheckState.Checked
        self.setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)


def chain(changes: Sequence[block_edit.Change]) -> block_edit.Change:
    """The changes one after the other on each item (None as soon as one does not fit)."""

    def change(d: Diagram, item: block_edit.Item) -> block_edit.Item | None:
        out: block_edit.Item | None = item
        for c in changes:
            if out is None:
                return None
            out = c(d, out)
        return out

    return change


class SeveralPage(QWidget):
    """The Properties of several selected items (see the module)."""

    def __init__(self, editor: BlockEditor) -> None:
        super().__init__()
        self.editor = editor
        self._filling = False
        self._notes_several = False  # the Notes field shows "several values"
        self._defs: tuple[FieldDef, ...] = ()
        form = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.form = form
        self.counts = note_label()
        form.addRow(self.counts)
        self.hint = note_label(S.MULTI_HINT)
        form.addRow(self.hint)
        self.mixed = note_label(S.MULTI_ONLY_SHARED)
        form.addRow(self.mixed)
        self.type = TypeBox()
        self.type.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.type.setToolTip(S.BLK_TYPE_TIP)
        form.addRow(S.BLK_TYPE, self.type)
        self.models_box = QWidget()
        self.models_row = QHBoxLayout(self.models_box)
        self.models_row.setContentsMargins(0, 0, 0, 0)
        self.models: dict[str, MixedTick] = {}
        form.addRow(S.BLK_MODELS, self.models_box)
        self.subsystem = QComboBox()
        form.addRow(S.BLK_SUBSYSTEM, self.subsystem)
        self.reqs_now = note_label()
        form.addRow(S.BLK_REQS, self.reqs_now)
        # VIS2-13: the ID field takes the whole width of its row; the two buttons sit below it,
        # so that the field does not shrink to its placeholder's first words. VIS7-02: the
        # buttons have a row of the whole panel width of their own (under the field column
        # "Take from all" was cut to "ake from al" when the panel showed its scroll bar).
        self.req_box = QWidget()
        column = QVBoxLayout(self.req_box)
        column.setContentsMargins(0, 0, 0, 0)
        self.req_buttons = QWidget()
        row = QHBoxLayout(self.req_buttons)
        row.setContentsMargins(0, 0, 0, 0)
        self.req_id = QLineEdit()
        self.req_id.setPlaceholderText(S.MULTI_REQ_PLACEHOLDER)
        self.req_id.setToolTip(S.MULTI_REQ_TIP)
        self.req_id.setAccessibleName(S.MULTI_REQ_ID)
        ReqCompleter(self.req_id, editor.known_requirements)  # HF5-22
        self.req_add = QPushButton(S.MULTI_REQ_ADD)
        self.req_remove = QPushButton(S.MULTI_REQ_REMOVE)
        column.addWidget(self.req_id)
        row.addStretch(1)  # under the field, at its right end, as the buttons of a window
        for w in (self.req_add, self.req_remove):
            w.setMinimumWidth(w.sizeHint().width())
            row.addWidget(w)
        form.addRow(S.MULTI_REQ_ID, self.req_box)
        form.addRow(self.req_buttons)
        self.fields = FieldRows(form, self.req_buttons, self._field, self._refused, only_typed=True)
        self.notes = QLineEdit()
        self.notes.setAccessibleName(S.BLK_NOTES)
        self.notes.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.notes.customContextMenuRequested.connect(self._notes_menu)
        form.addRow(S.BLK_NOTES, self.notes)

        self.type.activated.connect(self._type)
        self.subsystem.activated.connect(self._subsystem)
        self.req_add.clicked.connect(lambda: self._req(True))
        self.req_remove.clicked.connect(lambda: self._req(False))
        # Enter only says what the buttons do: a name typed into the field by mistake (focus
        # moved by Tab) was added to every selected item at once (WALK-03)
        self.req_id.returnPressed.connect(self._req_enter)
        self.notes.editingFinished.connect(self._notes)

    # ---- filling in ------------------------------------------------------------------------
    def fill(self, diagram: Diagram, keys: Sequence[str]) -> None:
        """Show what the items of `keys` (canvas keys) share."""
        self._filling = True
        try:
            self._fill(diagram, keys)
        finally:
            self._filling = False

    def _fill(self, d: Diagram, keys: Sequence[str]) -> None:
        kinds = [kind_of(k) for k in keys]
        found = [
            {"block": d.block, "interface": d.interface, "subsystem": d.subsystem}[kind](name_of(k))
            for k, kind in zip(keys, kinds, strict=True)
        ]
        items = [x for x in found if x is not None]
        blocks = [x for x in items if isinstance(x, Block)]
        links = [x for x in items if isinstance(x, Interface)]
        counted = {kind: kinds.count(kind) for kind in S.MULTI_KINDS if kind in kinds}
        self.counts.setText(
            S.MULTI_COUNTS.format(
                n=len(keys),
                kinds=", ".join(
                    f"{n} {S.MULTI_KINDS[kind][0 if n == 1 else 1]}" for kind, n in counted.items()
                ),
            )
        )
        only_blocks = len(blocks) == len(items)
        only_links = len(links) == len(items)
        typed: list[Block | Interface] = [*blocks, *links]
        all_typed = len(typed) == len(items)
        self.form.setRowVisible(self.mixed, len(counted) > 1)
        self.form.setRowVisible(self.type, only_blocks or only_links)
        self.form.setRowVisible(self.models_box, only_blocks)
        self.form.setRowVisible(self.subsystem, only_blocks)
        self.form.setRowVisible(self.reqs_now, all_typed)
        self.form.setRowVisible(self.req_box, all_typed)
        self.form.setRowVisible(self.req_buttons, all_typed)
        if only_blocks:
            self._fill_blocks(d, blocks)
        elif only_links:
            from hds.gui.block_properties import type_text

            offered_i = d.types.offered_interface_types([i.type for i in links])
            self._choose(
                self.type, [(type_text(t), t.key) for t in offered_i], [i.type for i in links]
            )
        if all_typed:
            self._fill_reqs(typed)
        self._fill_fields(d, typed if (only_blocks or only_links) else [])
        notes = {x.notes or "" for x in items}
        self._notes_several = len(notes) > 1
        self.notes.setText(next(iter(notes)) if len(notes) == 1 else "")
        self.notes.setPlaceholderText(S.MULTI_SEVERAL if len(notes) > 1 else "")

    def _fill_blocks(self, d: Diagram, blocks: list[Block]) -> None:
        from hds.gui.block_properties import type_icon, type_text

        offered = d.types.offered_block_types([b.type for b in blocks])
        self._choose(self.type, [(type_text(t), t.key) for t in offered], [b.type for b in blocks])
        first = 1 if self.type.itemData(0) == SEVERAL else 0
        for n, t in enumerate(offered):
            self.type.setItemIcon(n + first, type_icon(d.types, t))
        self._fill_models(d, blocks)
        parents: list[tuple[str, str | None]] = [(S.BLK_TOP, None)]
        parents += [(parent_text(d, s.name), s.name) for s in d.subsystems]
        self._choose(self.subsystem, parents, [b.subsystem for b in blocks])

    def _fill_reqs(self, typed: list[Block | Interface]) -> None:
        """The IDs that every item has and those that only some have."""
        every = list(dict.fromkeys(r for x in typed for r in x.reqs))
        common = [r for r in every if all(r in x.reqs for x in typed)]
        some = [r for r in every if r not in common]
        lines = []
        if common:
            lines.append(S.MULTI_REQS_ALL.format(ids=reqs_text(tuple(common))))
        if some:
            lines.append(S.MULTI_REQS_SOME.format(ids=reqs_text(tuple(some))))
        self.reqs_now.setText("\n".join(lines) if lines else S.MULTI_REQS_NONE)

    @staticmethod
    def _choose(
        combo: QComboBox, choices: list[tuple[str, str | None]], values: list[str | None]
    ) -> None:
        """Fill `combo` with the choices; the value that every item has is chosen, else the
        first entry "(several values)", which changes nothing."""
        combo.clear()
        shared = set(values)
        if len(shared) != 1:
            combo.addItem(S.MULTI_SEVERAL_CHOICE, SEVERAL)
        for text, value in choices:
            combo.addItem(text, value)
        combo.setCurrentIndex(0 if len(shared) != 1 else max(0, combo.findData(values[0])))

    def _fill_models(self, d: Diagram, blocks: list[Block]) -> None:
        used = [m for b in blocks for m in b.models]
        offered = d.types.offered_models(used)
        if tuple(self.models) != offered:
            while self.models_row.count():
                item = self.models_row.takeAt(0)
                widget = item.widget() if item is not None else None
                if widget is not None:
                    widget.deleteLater()
            self.models = {}
            for m in offered:
                tick = MixedTick(m)
                tick.setAccessibleName(f"{S.BLK_MODELS} {m}")
                tick.setToolTip(S.MULTI_MODEL_TIP)
                tick.clicked.connect(lambda _on, m=m: self._model(m))
                self.models[m] = tick
                self.models_row.addWidget(tick)
            self.models_row.addStretch(1)
        for m, tick in self.models.items():
            # the blocks that can have the model: a block whose type has no models (an EGSE)
            # does not count, so that the tick is ticked when every other block has it
            fit = [
                b
                for b in blocks
                if m in b.models or d.has_models(b) or not d.types.is_block_type(b.type)
            ]
            have = sum(m in b.models for b in fit)
            state = (
                Qt.CheckState.Checked
                if fit and have == len(fit)
                else Qt.CheckState.PartiallyChecked
                if have
                else Qt.CheckState.Unchecked
            )
            tick.setCheckState(state)
            tick.setEnabled(bool(fit))

    def _fill_fields(self, d: Diagram, items: list[Block | Interface]) -> None:
        defs = d.fields_of(items[0]) if items else ()
        if any(d.fields_of(x) != defs for x in items):
            defs = ()
        self._defs = defs
        shared = []
        several = set()
        for f in defs:
            values = {repr(field_value(x.fields, f.name)) for x in items}
            if len(values) > 1:
                several.add(f.name)
                continue
            value = field_value(items[0].fields, f.name)
            if value is not None:
                shared.append((f.name, value))
        self.fields.show(defs, tuple(shared), several=several)

    # ---- edits -----------------------------------------------------------------------------
    def _edit(self, change: block_edit.Change, what: str, value: str = "") -> None:
        if not self._filling:
            self.editor.edit_selected(change, what, value)

    def _type(self, index: int) -> None:
        key = self.type.itemData(index)
        if key == SEVERAL or key is None:
            return
        self._edit(block_edit.set_type(key), "type", self.type.itemText(index))

    def _model(self, model: str) -> None:
        on = self.models[model].checkState() == Qt.CheckState.Checked
        self._edit(block_edit.set_model(model, on), "model_on" if on else "model_off", model)

    def _subsystem(self, index: int) -> None:
        parent = self.subsystem.itemData(index)
        if parent == SEVERAL:
            return
        # into a folded frame: it unfolds in the same undo step, so that nothing vanishes (HF4-13)
        name = parent if isinstance(parent, str) else None
        if not self._filling:
            self.editor.edit_selected(
                block_edit.set_subsystem(name),
                "subsystem",
                name or self.subsystem.itemText(index),
                after=lambda d: block_edit.unfold_into(d, name),
            )

    def _req_enter(self) -> None:
        text = self.req_id.text().strip()
        if not text:
            self.editor.show_message(S.MULTI_REQ_EMPTY)
            return
        n = len(self.editor.canvas.selected)
        self.editor.show_message(S.MULTI_REQ_ENTER.format(ids=text, n=n))

    def _req(self, on: bool) -> None:
        if self._filling:
            return
        text = self.req_id.text()
        if not text.strip():
            self.editor.show_message(S.MULTI_REQ_EMPTY)
            return
        try:
            ids = reqs_from_text("reqs", text)
        except BlocksError as exc:
            self.editor.show_message(S.BLK_REFUSED.format(error=exc))
            return
        change = chain([block_edit.set_req(r, on) for r in ids])
        if self.editor.edit_selected(change, "req_on" if on else "req_off", reqs_text(ids)):
            self.req_id.clear()
            note = unknown_reqs_text(ids, self.editor.known_requirements()) if on else None
            if note is not None:  # at once, not only in the Check (HF5-22)
                self.editor.show_message(f"{self.editor.last_message} {note}")

    def _field(self, name: str, value: FieldValue | None) -> None:
        label = next((f.label for f in self._defs if f.name == name), name)
        what = "field" if value is not None else "field_off"
        self._edit(block_edit.set_field(name, value), what, label)

    def _notes(self) -> None:
        if self._filling or not self.notes.isModified():
            return
        notes = self.notes.text().strip() or None
        if notes is None and self._notes_several:
            # typed and erased again: nothing changes (HF4-10)
            self.notes.setModified(False)
            self.editor.show_message(S.MULTI_LEFT_EMPTY.format(name=S.BLK_NOTES))
            self.editor.properties.fill()
            return
        self._edit(block_edit.set_notes(notes), "notes" if notes else "notes_off")

    def _notes_menu(self, pos: QPoint) -> None:
        menu = self.notes.createStandardContextMenu()
        menu.addSeparator()
        menu.addAction(S.MULTI_CLEAR_ALL, self.clear_notes)
        menu.exec(self.notes.mapToGlobal(pos))
        menu.deleteLater()

    def clear_notes(self) -> None:
        """Take the notes away from each selected item (the explicit way, HF4-10)."""
        self._edit(block_edit.set_notes(None), "notes_off")

    def _refused(self, reason: str) -> None:
        self.editor.show_message(reason)
        self.editor.properties.fill()
