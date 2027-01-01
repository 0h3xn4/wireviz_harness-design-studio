# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Design > Parts of the project…: the BOM step of roadmap R99.

The window lists the part numbers that the harnesses of the project folder use, added up from
their WireViz bills of materials (`hds.project_parts`, the sheet *Parts* of the project report),
the generic parts of the materials list (R98) first: part number, kind, description, count,
where it is used and *Generic*. The open harness counts as it is in the Workbench, unsaved
changes too.

To replace a part number in all harnesses, the person chooses its row, picks the actual part
from the parts list of the project (`parts.json`: its part number, manufacturer and part ID are
written) or types a manufacturer part number, and presses *Replace…*. The list of changes per
harness comes first (`hds.part_replace.plan_replace`); nothing is written before the person says
yes. Then each harness file is written once, with its `.bak` (`write_replace`); the open harness
changes in the Workbench in one undo step (saved when it was saved before, else left unsaved);
a file that cannot be written is not touched and is named.

Human factors: swapping 40 generic micro-D connectors by hand in 12 files misses some, and a typed
part number with a typing error orders the wrong part. The list of changes first, the pick from
the team's list and one undo step per harness make the swap safe."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFormLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from hds.adapter import config_for, view_of
from hds.config import ConfigError, reviewed_parts
from hds.connection_list import ProjectError, load_views
from hds.drc.parts import is_generic
from hds.gui import strings as S
from hds.gui.a11y import name_controls, refill_rows
from hds.gui.commands import DocStore
from hds.gui.dialogs import (
    Dialog,
    MessageBox,
    _button_row,
    ask_typed,
    note_label,
    part_details,
    parts_for,
    widen,
)
from hds.gui.theme import mark
from hds.meta import Meta
from hds.part_replace import (
    ReplaceError,
    Replacement,
    ReplacePlan,
    apply_replace,
    doc_parts,
    plan_replace,
    write_replace,
)
from hds.project_parts import PartRow, ProjectParts, parts_of, project_config_dir

MAX_LINES = 20  # more lines of the change list are summed up in one
DETAIL_LINES = 3  # the lines kept for the details of the chosen part
KIND_OF_ROW = {"Connector": "connector", "Cable": "wire", "Wire": "wire"}


def change_text(plan: ReplacePlan) -> str:
    """The change list of the question: per harness its lines, at most MAX_LINES in all."""
    lines: list[str] = []
    for change in plan.changes:
        if not change.writable:
            lines.append(S.PPARTS_HARNESS_LEFT.format(name=change.harness))
            continue
        lines.append(S.PPARTS_HARNESS.format(name=change.harness))
        lines += [f"    {ln}" for ln in change.lines]
        lines += [f"    {S.PPARTS_KEPT.format(line=ln)}" for ln in change.refused]
    shown = lines[:MAX_LINES]
    if len(lines) > MAX_LINES:
        shown.append(S.PPARTS_MORE.format(n=len(lines) - MAX_LINES))
    return "\n".join(shown)


class ProjectPartsDialog(Dialog):
    """The part numbers in use in the project folder `folder()`, and their replacement."""

    replaced = Signal()  # harness files of the project were written

    def __init__(
        self,
        store: DocStore,
        folder: Callable[[], Path | None],
        parent: QWidget | None = None,
        save: Callable[[], object] | None = None,
    ) -> None:
        super().__init__(S.PPARTS_TITLE, parent)
        self.store = store
        self.folder = folder
        self.save = save or store.save
        self.parts: ProjectParts | None = None
        self.catalogue: dict[str, dict[str, Any]] = {}
        # the one header (VIS10-04): one sentence, the rest behind How this works (F1)
        head = self.add_header(S.PPARTS_TEXT, S.PPARTS_HOW)
        head.setMinimumWidth(head.line.fontMetrics().averageCharWidth() * 70)
        self.file_label = note_label()
        self.box.addWidget(self.file_label)
        self.table = QTableWidget(0, len(S.PPARTS_COLUMNS))
        self.table.setHorizontalHeaderLabels(list(S.PPARTS_COLUMNS))
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setMinimumHeight(self.fontMetrics().height() * 10)
        self.table.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self.table.setAccessibleName(S.PPARTS_TABLE)
        self.table.itemSelectionChanged.connect(self.row_chosen)
        self.box.addWidget(self.table, 1)
        form = QFormLayout()
        self.new = QComboBox()
        self.new.setEditable(True)
        self.new.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.new.setToolTip(S.PPARTS_NEW_TIP)
        self.new.currentTextChanged.connect(self.show_part)
        form.addRow(S.PPARTS_NEW, self.new)
        self.manufacturer = QLineEdit()
        self.manufacturer.setToolTip(S.PPARTS_MANUFACTURER_TIP)
        form.addRow(S.PPARTS_MANUFACTURER, self.manufacturer)
        self.box.addLayout(form)
        self.details = note_label()
        # the room of the part details is kept while no part is chosen, so that the table does
        # not lose rows when the details appear (VIS4-27)
        self.details.setMinimumHeight(self.details.fontMetrics().lineSpacing() * DETAIL_LINES)
        self.details.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.box.addWidget(self.details)
        self.show_part("")
        self.outcome = note_label()
        self.box.addWidget(self.outcome)
        self.replace_button = QPushButton(S.PPARTS_REPLACE)
        self.replace_button.clicked.connect(self.replace)
        reload = QPushButton(S.PPARTS_RELOAD)
        reload.clicked.connect(self.reload)
        close = QPushButton(S.CLOSE)
        close.clicked.connect(self.close)
        self.box.addLayout(_button_row(reload, self.replace_button, close))
        name_controls(self)
        self._seen = ("", "")  # the part and manufacturer that Replace… last took (HF6-17)
        self.reload()
        widen(self, 120)

    # ---- the list ---------------------------------------------------------------------------
    def _open_name(self, folder: Path) -> str | None:
        """The harness of the folder that is open in the Workbench (name without `.yml`)."""
        path = self.store.path
        if path is None or path.parent.resolve() != folder.resolve():
            return None
        return path.name.removesuffix(".yml")

    def reload(self) -> None:
        """Read the harnesses of the project folder again (the open one as it is now)."""
        self.table.setRowCount(0)
        self.parts = None
        folder = self.folder()
        if folder is None:
            self.file_label.setText(S.PPARTS_NO_FOLDER)
            return
        folder = Path(folder)
        try:
            views = load_views(folder)
            open_name = self._open_name(folder)
            if open_name is not None:
                doc = self.store.doc
                live = view_of(doc.wireviz_data(), doc.meta, path=self.store.path)
                views = [(f, live if f == f"{open_name}.yml" else v) for f, v in views]
            self.parts = parts_of(folder, views)
        except (ProjectError, ValueError, OSError) as exc:
            self.file_label.setText(S.PPARTS_UNREADABLE.format(error=exc))
            return
        try:
            base = config_for(project_config_dir(folder), Meta())
            self.catalogue = {k: v for k, v in reviewed_parts(base).items() if not is_generic(v)}
        except (ConfigError, OSError):
            self.catalogue = {}
        self.file_label.setText(S.PPARTS_FOLDER.format(folder=folder, summary=self.parts.summary()))
        refill_rows(self.table, len(self.parts.rows))  # not read from the fill before (A11Y3-03)
        for n, row in enumerate(self.parts.rows):
            cells = (
                row.part,
                row.kind,
                row.description,
                f"{row.qty_text()} {row.unit}".strip(),
                ", ".join(row.by_harness),
                S.YES if row.generic else S.NO,  # a blank read as "not known" (VIS4-27)
            )
            for c, value in enumerate(cells):
                self.table.setItem(n, c, QTableWidgetItem(value))
        self.table.resizeColumnsToContents()
        self.fill_parts(None)

    def chosen(self) -> PartRow | None:
        rows = self.table.selectionModel().selectedRows()
        if not rows or self.parts is None:
            return None
        return self.parts.rows[rows[0].row()]

    def select_part(self, part: str) -> bool:
        """Choose the row of `part` (the tests, Go to)."""
        for n, row in enumerate(self.parts.rows if self.parts else []):
            if part in (row.part, row.pn, row.mpn):
                self.table.selectRow(n)
                return True
        return False

    def fill_parts(self, row: PartRow | None) -> None:
        """The parts of the parts list that can take the place of the row (its kind)."""
        typed = self.new.currentText()
        kind = KIND_OF_ROW.get(row.kind, "") if row is not None else ""
        parts = parts_for(self.catalogue, kind) if kind else dict(sorted(self.catalogue.items()))
        self.new.blockSignals(True)
        self.new.clear()
        for pid, rec in parts.items():
            self.new.addItem(pid, pid)
            if rec.get("description"):
                self.new.setItemData(
                    self.new.count() - 1, rec["description"], Qt.ItemDataRole.ToolTipRole
                )
        self.new.setCurrentIndex(-1)
        self.new.setEditText(typed)
        self.new.blockSignals(False)
        self.show_part(typed)

    def row_chosen(self) -> None:
        self.outcome.setText("")
        self.fill_parts(self.chosen())

    def show_part(self, text: str) -> None:
        pid = text.strip()
        # the room of the details says what comes there, in muted text: an empty area of three
        # lines looked like a gap (VIS10-17)
        mark(self.details, "muted", not pid)
        if not pid:
            self.details.setText(S.PPARTS_DETAILS_NONE)
        elif pid in self.catalogue:
            self.details.setText(part_details(pid, self.catalogue[pid]))
        else:
            self.details.setText(S.PPARTS_NOT_A_PART.format(new=pid))

    # ---- the replacement --------------------------------------------------------------------
    def ask(self, text: str) -> bool:
        """True when the person writes the changes (the tests answer here)."""
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(S.PPARTS_ASK_TITLE)
        box.setText(text)
        go = box.addButton(S.PPARTS_GO, QMessageBox.ButtonRole.AcceptRole)
        cancel = box.addButton(S.CANCEL, QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(cancel)
        box.setEscapeButton(cancel)
        name_controls(box)
        box.exec()
        return box.clickedButton() is go

    def replacement(self) -> Replacement | None:
        row = self.chosen()
        if row is None:
            self.outcome.setText(S.PPARTS_CHOOSE)
            return None
        old = row.mpn or row.pn
        if not old:
            self.outcome.setText(S.PPARTS_NO_NUMBER)
            return None
        try:
            return Replacement(
                old, self.new.currentText().strip(), self.manufacturer.text().strip() or None
            )
        except ReplaceError as exc:
            self.outcome.setText(str(exc))
            return None

    def _typed(self) -> tuple[str, str]:
        return self.new.currentText().strip(), self.manufacturer.text().strip()

    @property
    def typed(self) -> bool:
        """A row is chosen and an actual part typed that Replace… has not taken yet."""
        new, _maker = self._typed()
        return bool(new) and self.chosen() is not None and self._typed() != self._seen

    def ask_typed(self, new: str, old: str) -> str:
        """`new` is typed to replace `old` and not done: "set" (Replace…), "discard" or
        "cancel" (the tests answer here)."""
        text = S.PPARTS_TYPED_TEXT.format(new=new, old=old)
        return ask_typed(self, S.PPARTS_TYPED_TITLE, text, S.PPARTS_REPLACE)

    def may_close(self) -> bool:
        """True when the window can go: no replacement typed and not done, or the person
        replaces or drops it (Esc, Close, the window's X, closing the Workbench), as the Config
        window asks for a typed value (HF6-17)."""
        row = self.chosen()
        if self.asked or not self.isVisible() or not self.typed or row is None:
            return True
        self.present()
        answer = self.ask_typed(self._typed()[0], row.mpn or row.pn or row.part)
        if answer == "discard":
            self.new.setEditText("")
            self.manufacturer.clear()
            return True
        return answer == "set" and self.replace()

    def reject(self) -> None:
        if self.may_close():
            super().reject()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 (Qt name)
        if not self.may_close():
            event.ignore()
            return
        super().closeEvent(event)

    def replace(self) -> bool:
        """Replace…: the change list, then (yes) the writes. True when files were written.
        What was typed is taken as seen, whatever the outcome: closing does not ask again."""
        self._seen = self._typed()
        folder = self.folder()
        rep = self.replacement()
        if folder is None or rep is None:
            return False
        folder = Path(folder)
        open_name = self._open_name(folder)
        docs = {open_name: self.store.doc} if open_name is not None else {}
        plan = plan_replace(folder, rep, docs)
        if not plan.changes:
            self.outcome.setText(S.PPARTS_NOT_USED.format(summary=plan.summary()))
            return False
        if not any(c.lines for c in plan.changes):  # every item is left, with its reason
            self.outcome.setText(f"{plan.summary()}.\n{change_text(plan)}")
            return False
        lines = change_text(plan)
        if plan.new_unlisted:  # HF9-04: the rule will warn for a part in no record
            names = ", ".join(plan.new_unlisted)
            lines += "\n\n" + S.PPARTS_UNLISTED.format(new=rep.new, harnesses=names)
        if not self.ask(S.PPARTS_ASK.format(summary=plan.summary(), lines=lines)):
            return False
        messages = self._write(plan, open_name)
        self.reload()
        self.outcome.setText(" ".join(messages))
        return True

    def _write(self, plan: ReplacePlan, open_name: str | None) -> list[str]:
        """Write the plan: the open harness through the store (one undo step), the others to
        their files. Returns the lines of the outcome."""
        rep = plan.replacement
        done: list[str] = []
        left: list[str] = []
        messages: list[str] = []
        others = [c.harness for c in plan.changes if c.harness != open_name]
        result = write_replace(plan, pick=others)
        done += [name for name, _lines in result.written]
        left += [f"{name} ({why})" for name, why in result.left]
        if open_name is not None and any(c.harness == open_name for c in plan.changes):
            folder = plan.folder
            if self.store.read_only:
                left.append(f"{open_name} ({S.PPARTS_READ_ONLY})")
            else:
                was_saved = self.store.is_saved
                parts = doc_parts(self.store.doc, folder)
                text = S.PPARTS_UNDO.format(old=rep.old, new=rep.new)
                if self.store.apply(text, lambda d: apply_replace(d, rep, parts)) is not None:
                    done.append(open_name)
                    if was_saved:
                        self.save()
                        messages.append(S.PPARTS_OPEN_SAVED.format(name=open_name))
                    else:
                        messages.append(S.PPARTS_OPEN_UNSAVED.format(name=open_name))
        if done:
            names = ", ".join(sorted(done))
            messages.insert(0, S.PPARTS_DONE.format(old=rep.old, new=rep.new, names=names))
            self.replaced.emit()
        else:
            messages.insert(0, S.PPARTS_DONE_NONE)
        if left:
            messages.append(S.PPARTS_LEFT.format(items="; ".join(left)))
        return messages
