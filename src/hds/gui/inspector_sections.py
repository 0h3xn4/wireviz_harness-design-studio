# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The middle layer of the Inspector (`hds.gui.inspector`, roadmap R132): the fields, tables and
buttons it builds for a selection, on `hds.gui.inspector_base.InspectorBase`."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QModelIndex, Qt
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
    QSizePolicy,
    QWidget,
)

from hds.drawn_texts import bom_item_problems
from hds.gui import metadata
from hds.gui import strings as S
from hds.gui.cell_table import CellModel, CellTable
from hds.gui.commands import apply_pigtail_colours, cable_id, change_joint_pins, conn_id, pin_id
from hds.gui.dialogs import breakable, part_details
from hds.gui.harness_fields import HarnessFieldRows
from hds.gui.inspector_base import InspectorBase
from hds.gui.inspector_fields import (
    ACCESSORY_COLUMNS,
    ACCESSORY_ROWS,
    ADD_TYPE,
    CABLE_KEYS,
    FIELD_TIPS,
    PIN_ROWS,
    TYPE_SECTIONS,
    Field,
    _text,
    label_of,
)
from hds.gui.inspector_widgets import (
    ChoiceDelegate,
    ElidedButton,
    ElidedCombo,
    FitNote,
    _button_row,
    section_head,
)
from hds.gui.pin_face_view import FacePanel
from hds.gui.theme import current_theme, mark
from hds.yaml_writer import (
    ACCESSORY_COLUMN_KEYS,
    ACCESSORY_PART,
    BOM_ITEM_KEYS,
    QTY_MULTIPLIERS,
    DocError,
    HarnessDoc,
)

if TYPE_CHECKING:
    from hds.gui.pin_table import PinTablePanel


class InspectorSections(InspectorBase):
    """The fields, tables and buttons that the Inspector builds for a selection: the editor of a
    field, the pin table and pin face, the accessories, the tables of the harness, the logo,
    the check hash and the pigtail colours (roadmap R132), on `InspectorBase`."""

    def _add_field(self, form: QFormLayout, spec: Field) -> None:
        """The row of one field, with the heading, notes and panels that go with it."""
        if spec.key == metadata.TEXT_KEYS[0]:
            section = section_head(S.METADATA_HEADING)
            section.setToolTip(S.METADATA_TIP)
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
        if self._part_lists.get(spec.key):  # what the chosen part is
            note = FitNote()
            note.setObjectName(f"inspector_{spec.key.removesuffix('_id')}_note")
            mark(note, "muted")
            form.addRow("", note)
            self.part_notes[spec.key] = note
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
            self._add_check_hash(form)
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
        form.addRow(self.cable_button)  # a row of its own, as the check hash (VIS10-08)

    def _add_harness_tables(self, form: QFormLayout) -> None:
        """The tables of authors and revisions of the harness, and their hint."""
        for item in metadata.TABLES:  # headed as the Parts list lines, Face and Pins (V645-V-01)
            form.addRow(_table_head(S.AUTHORS if item == "authors" else S.REVISIONS))
            self.tables[item] = self._table(item)
            form.addRow(self.tables[item])
        hint = QLabel(S.METADATA_TABLE_HINT)
        hint.setWordWrap(True)
        mark(hint, "muted")
        form.addRow(hint)
        self._add_bom_items(form)

    def _add_bom_items(self, form: QFormLayout) -> None:
        """The parts list lines of the harness (WireViz `additional_bom_items`, REC-12): a table
        as wide as the panel, with its heading and a hint. Its columns are as wide as their
        headings and it scrolls sideways, with the scroll bar always shown: in nine columns
        squeezed into the panel the part number columns were cut and out of sight (V645-V-01)."""
        form.addRow(_table_head(S.BOM_ITEMS, S.BOM_ITEMS_TIP))
        model = CellModel(S.BOM_ITEM_COLUMNS, self, on_edit=self.set_bom_item_cell)
        model.tips[BOM_ITEM_KEYS.index("designators")] = S.BOM_ITEMS_DESIGNATORS_TIP
        table = CellTable(
            model, S.BOM_ITEMS_NAME, on_paste=self.paste_bom_items, fit_rows=ACCESSORY_ROWS
        )
        table.setObjectName("inspector_bom_items")
        table.setToolTip(S.BOM_ITEMS_TIP)
        table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        policy = table.sizePolicy()
        policy.setVerticalPolicy(QSizePolicy.Policy.Fixed)  # ACCESSORY_ROWS rows, then it scrolls
        policy.setHorizontalPolicy(QSizePolicy.Policy.Ignored)  # never wider than the panel
        table.setSizePolicy(policy)
        for signal in (model.modelReset, model.rowsInserted, model.rowsRemoved, model.dataChanged):
            signal.connect(lambda *_: fit_bom_table(table))  # after the widths kept are cleared
        form.addRow(table)
        hint = QLabel(S.BOM_ITEMS_HINT)
        hint.setWordWrap(True)
        mark(hint, "muted")
        form.addRow(hint)
        self.bom_items = table
        fit_bom_table(table)

    def set_bom_item_cell(self, row: int, column: int, text: str) -> bool:
        """Set one cell of the parts list lines (one undo step). True when the document
        changed."""
        key = BOM_ITEM_KEYS[column]
        items = self.store.doc.bom_items()
        if row >= len(items) and key == "description":
            what = S.UNDO_ADD_BOM_ITEM.format(description=text.strip())
        elif key == "description" and not text.strip():
            old = _text(items[row].get("description")) if row < len(items) else ""
            what = S.UNDO_REMOVE_BOM_ITEM.format(description=old)
        else:
            what = S.UNDO_SET_BOM_ITEM.format(column=S.BOM_ITEM_COLUMNS[column].lower())

        def edit(doc: HarnessDoc) -> bool:
            doc.set_bom_item(row, key, text)
            return True

        if self.store.apply(what, edit) is None:
            self._show_bom_items()
            return False
        self._note_bom_markup([text])
        return True

    def _note_bom_markup(self, typed: list[str]) -> None:
        """Say so when a parts list text that was just kept holds an `&`, `<` or `>` that the
        HTML page of the WireViz BOM reads as markup (V645-E-03): a warning, not a refusal."""
        texts = {t.strip() for t in typed}
        problems = [p for p in bom_item_problems(self.store.doc.data) if p.text.strip() in texts]
        if problems:
            self.store.message.emit(S.BOM_ITEM_MARKUP.format(problem=problems[0].message()))

    def paste_bom_items(self, row: int, column: int, cells: list[list[str]]) -> bool:
        """Paste a block of cells into the parts list lines from cell (`row`, `column`) (one
        undo step). True when the document changed."""

        def edit(doc: HarnessDoc) -> bool:
            doc.set_bom_item_cells(max(row, 0), max(column, 0), cells)
            return True

        if not cells or self.store.apply(S.UNDO_PASTE_BOM_ITEMS, edit) is None:
            self._show_bom_items()
            return False
        self._note_bom_markup([t for row in cells for t in row])
        return True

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
        # the logo file in words: the Company field shows the text only (VIS6-16)
        self.logo_note = QLabel(metadata.logo_note(self.store.doc))
        self.logo_note.setObjectName("inspector_logo_note")
        self.logo_note.setWordWrap(True)
        mark(self.logo_note, "muted")
        form.addRow("", self.logo_note)

    def _add_check_hash(self, form: QFormLayout) -> None:
        self.hash_button = ElidedButton(S.COPY_CHECK_HASH)  # cut, not clipped, when narrow
        self.hash_button.setObjectName("inspector_copy_check_hash")
        self.hash_button.setToolTip(S.COPY_CHECK_HASH_TIP)
        # the connector shown: a rename keeps the fields (LAG3-03)
        self.hash_button.clicked.connect(lambda: self.copy_check_hash(self._targets[0][1]))
        # a row of its own from the left edge: in the field column beside the labels it was cut
        # at 150 % once the Inspector is 400 px wide (VIS10-08)
        form.addRow(self.hash_button)

    def _add_pigtail_button(self, form: QFormLayout) -> None:
        self.pigtail_button = ElidedButton(S.APPLY_PIGTAIL)
        self.pigtail_button.setObjectName("inspector_apply_pigtail")
        self.pigtail_button.setToolTip(S.APPLY_PIGTAIL_TIP)
        self.pigtail_button.clicked.connect(lambda: self.apply_pigtail())
        form.addRow(self.pigtail_button)  # a row of its own, as the check hash (VIS10-08)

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

    def _add_face(self, form: QFormLayout, cid: str, only_rows: bool = False) -> None:
        """The pin face of connector `cid` (R101); with `only_rows`, only when it has rows."""
        if cid not in self.store.doc.connectors:
            return
        panel = FacePanel(self.store, cid, self.roles, self.go_to_rows)
        if only_rows and not panel.has_rows():
            panel.deleteLater()
            return
        panel.pin_entered.connect(lambda pin: self.face_pin_entered(panel.cid, pin))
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
        spare = self._spare_pins_of(cid, self.words or built_in_words)
        if spare is not None:
            form.addRow(spare)
            self.pin_panel = spare
            self._add_pin_buttons(form, cid)
            return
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
        self._add_pin_buttons(form, cid)

    def _spare_pins_of(self, cid: str, words: Callable[[], Any]) -> PinTablePanel | None:
        """The pin table of the fields before (`_spare_pins`) when it is the table of `cid`, as
        a new one shows it: no current cell, no selection, no outcome, the columns fitted (R232:
        a new table of 1,244 pins took 0.1 s at each Enter in the name of its connector)."""
        spare = self._spare_pins
        self._spare_pins = None
        if (
            spare is None
            or spare.cid != cid
            or spare.roles is not self.roles
            or spare.words is not words
            or spare.table.state() != QAbstractItemView.State.NoState  # a cell is edited
        ):
            return None
        table = spare.table
        table.setAccessibleName(S.PIN_PANEL_NAME.format(cid=cid))
        table.selectionModel().clear()
        table.setCurrentIndex(QModelIndex())
        table.horizontalScrollBar().setValue(0)
        spare.became = []
        spare.outcome.setText("")
        spare.fit_columns()
        return spare

    def _add_pin_buttons(self, form: QFormLayout, cid: str) -> None:
        """The button that opens the pin table of `cid` in a larger window, and the buttons of
        the pins of a solder joint."""
        self.pin_button = QPushButton(S.PIN_TABLE)
        self.pin_button.setObjectName("inspector_pin_table")
        self.pin_button.setToolTip(S.PIN_TABLE_TIP)
        # the connector shown: a rename keeps the fields (LAG3-03)
        self.pin_button.clicked.connect(lambda: self.pin_table_requested.emit(self._targets[0][1]))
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
                    lambda _on=False, k=side: change_joint_pins(
                        self.store, self._targets[0][1], k, True
                    )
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
        column = ACCESSORY_COLUMN_KEYS.index("qty_multiplier")
        words = QTY_MULTIPLIERS[part]
        model.tips[column] = S.ACCESSORY_MULTIPLIER_TIP.format(part=part, words=", ".join(words))
        model.tips[ACCESSORY_COLUMN_KEYS.index(ACCESSORY_PART)] = S.ACCESSORY_PART_TIP
        model.spoken[ACCESSORY_COLUMN_KEYS.index(ACCESSORY_PART)] = S.ACCESSORY_PART_SPOKEN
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

    def set_accessory_cell(self, row: int, column: int, text: str) -> bool:
        """Set one cell of the accessories table (one undo step). True when the document
        changed."""
        part, name = self._accessory_target
        key = ACCESSORY_COLUMN_KEYS[column]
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
            if spec.key in TYPE_SECTIONS:  # a way to the list of the project (REC-17)
                box.addItem(S.ADD_TYPE_ITEM, ADD_TYPE)
                box.setItemData(box.count() - 1, S.ADD_TYPE_TIP, Qt.ItemDataRole.ToolTipRole)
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
        if self._part_lists.get(spec.key):
            box = QComboBox()
            box.setEditable(True)
            box.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
            box.setSizeAdjustPolicy(
                QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
            )
            box.setMinimumContentsLength(8)
            box.setObjectName(f"inspector_{spec.key}")
            box.addItem("")
            for pid, rec in self._part_lists[spec.key].items():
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


def _table_head(text: str, tip: str = "") -> QLabel:
    """The heading of a table of the Inspector, in the weight of the Face, Pins and Accessories
    headings (V645-V-01: Authors and Revisions were plain, Parts list lines bold)."""
    head = QLabel(text)
    head.setFont(current_theme().font("base", weight=600))
    head.setToolTip(tip)
    return head


def fit_bom_table(table: CellTable) -> None:
    """Each column of the parts list lines as wide as its heading or its widest value, and the
    table as high as its rows (up to `ACCESSORY_ROWS`, then it scrolls): it kept the room of
    four rows when it had none (V645-V-01)."""
    header = table.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    header.setStretchLastSection(False)
    most = table.fontMetrics().averageCharWidth() * BOM_COLUMN_MOST
    for column in range(table.cells.columnCount()):
        need = max(header.sectionSizeHint(column), min(table.sizeHintForColumn(column), most))
        header.resizeSection(column, need)
    count = table.cells.rowCount()
    default = table.verticalHeader().defaultSectionSize()
    height = header.sizeHint().height() + 2 * table.frameWidth()
    rows = range(min(max(count, 1), ACCESSORY_ROWS))
    height += sum(table.rowHeight(r) if r < count else default for r in rows)
    height += table.horizontalScrollBar().sizeHint().height()
    table.setFixedHeight(height)


BOM_COLUMN_MOST = 40  # characters: the widest a value makes its column (it shows in its tooltip)
