# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The window File > Export project…: every harness of a project folder exported in one step
(`hds.project_export`, the same as `export --project`, roadmap R88). The list and the export run
in a worker thread."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Literal

from PySide6.QtCore import (
    QCoreApplication,
    QEvent,
    QObject,
    QRunnable,
    Qt,
    QThreadPool,
    QTimer,
    Signal,
)
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.commands import DocStore
from hds.gui.dialogs import Dialog, MessageBox, _button_row, _FolderRow, note_label
from hds.gui.icons import icon
from hds.gui.pdf_option import PdfOption
from hds.gui.theme import mark
from hds.project_export import (
    CURRENT,
    ItemDone,
    ProjectItem,
    ProjectListing,
    export_item,
    list_project,
)

Replace = Literal["replace", "others", "cancel"]
SUMMARY_LINES = 8  # the summary box grows to this many lines, then it scrolls
MIN_ROWS = 10  # the list shows at least this many rows


def _es(n: int) -> str:
    return "" if n == 1 else "es"


class _Relay(QObject):
    listed = Signal(object)  # ProjectListing, or the exception that stopped the list
    step = Signal(str, int, int)  # the file name, its number, the count
    done = Signal(object)  # list[ItemDone], or the exception that stopped the export


class _ListJob(QRunnable):
    """`hds.project_export.list_project` in a worker thread: it reads every harness."""

    def __init__(self, relay: _Relay, folder: Path) -> None:
        super().__init__()
        self.relay, self.folder = relay, folder

    def run(self) -> None:
        try:
            result: object = list_project(self.folder)
        except Exception as exc:  # shown in the window
            result = exc
        self.relay.listed.emit(result)


class _ExportJob(QRunnable):
    """`hds.project_export.export_item` for each chosen harness, one after another."""

    def __init__(
        self,
        relay: _Relay,
        listing: ProjectListing,
        items: Sequence[ProjectItem],
        force: bool,
        pdf: bool = False,
        paper: str = "A3",
    ) -> None:
        super().__init__()
        self.relay, self.listing, self.items, self.force = relay, listing, list(items), force
        self.pdf, self.paper = pdf, paper

    def run(self) -> None:
        done: list[ItemDone] = []
        try:
            for k, item in enumerate(self.items, start=1):
                self.relay.step.emit(item.file, k, len(self.items))
                done.append(
                    export_item(
                        item,
                        config=self.listing.config,
                        force=self.force,
                        every=True,  # the person ticked it
                        fresh=True,  # the files may have changed since the list was made
                        pdf=self.pdf,  # the tick PDF for print (R91)
                        paper=self.paper,
                    )
                )
            result: object = done
        except Exception as exc:  # pragma: no cover - export_item does not raise
            result = exc
        self.relay.done.emit(result)


class ProjectExportDialog(Dialog):
    """File > Export project…: the harnesses of a folder with the state of their outputs (from
    their provenance files, as `export --check`); the ones that are not current are ticked.
    Export writes each ticked harness through `hds.export.export_harness`, then one summary. A
    harness of the folder that is open with unsaved changes is not exported and is named. Outputs
    changed by hand and plans with written test results are replaced only after one question
    (a filled-in plan is kept as `<stem>.results-<date>.ods`, HF3-04, HF4-01). One window, no
    steps; it keeps no path."""

    COL_FILE, COL_STATE, COL_FOLDER, COL_WHY = range(4)
    finished = Signal(object)  # list[ItemDone], or None when nothing was exported

    def __init__(
        self,
        store: DocStore,
        project: Callable[[], Path | None] = lambda: None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(S.PEXP_TITLE, parent)
        self.store = store
        self.project = project
        self.listing: ProjectListing | None = None
        self.results: list[ItemDone] = []
        self._unsaved: str | None = None  # the open harness with unsaved changes, in the folder
        self._lines: list[str] = []
        self._summary = ""  # the summary line of the last export, shown above the list again
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._relay = _Relay(self)
        self._relay.listed.connect(self._listed, Qt.ConnectionType.QueuedConnection)
        self._relay.step.connect(self._step, Qt.ConnectionType.QueuedConnection)
        self._relay.done.connect(self._done, Qt.ConnectionType.QueuedConnection)
        self._timer = QTimer(self)  # read the folder when the typing stops
        self._timer.setSingleShot(True)
        self._timer.setInterval(400)
        self._timer.timeout.connect(lambda: self.refresh())
        self.box.addWidget(note_label(S.PEXP_TEXT))
        self.folder = _FolderRow(S.PEXP_FOLDER)
        self.box.addWidget(self.folder)
        self.folder.edit.textChanged.connect(lambda _t: self._folder_changed())
        self.table = QTableWidget(0, 4)
        self.table.setObjectName("project_export_table")
        self.table.setAccessibleName(S.PEXP_TITLE)
        self.table.setHorizontalHeaderLabels(list(S.PEXP_COLUMNS))
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        # Why takes only the room left (its text is the tooltip too): it was the widest column
        # and mostly empty (VIS3-17)
        header.setSectionResizeMode(self.COL_WHY, QHeaderView.ResizeMode.Stretch)
        self.table.setMinimumWidth(self.table.fontMetrics().averageCharWidth() * 90)
        self.table.setMinimumHeight(self._rows_height(MIN_ROWS))
        self.table.itemChanged.connect(lambda _item: self._count())
        self.box.addWidget(self.table, 1)
        self.pdf_option = PdfOption()  # the PDF for the cable maker (R91), as in Export
        self.box.addWidget(self.pdf_option)
        self.outcome = note_label()
        self.box.addWidget(self.outcome)
        # one line per harness of the last export: it scrolls at a large text size
        self.summary = QPlainTextEdit()
        self.summary.setReadOnly(True)
        self.summary.setAccessibleName(S.PEXP_SUMMARY)
        self.summary.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.summary.setFixedHeight(self._summary_height(1))
        self.summary.setVisible(False)
        self.box.addWidget(self.summary)
        self.export_button = QPushButton(S.PEXP_EXPORT.format(n=0, es=_es(0)))
        mark(self.export_button, "primary")
        self.export_button.setEnabled(False)
        self.export_button.clicked.connect(lambda _checked=False: self.export())
        close = QPushButton(S.CLOSE)
        close.clicked.connect(self.close)
        self.box.addLayout(_button_row(self.export_button, close))
        self._busy_now = False

    def _folder_changed(self) -> None:
        self._lines, self._summary = [], ""  # the summary of the last export was of that folder
        self._timer.start()

    # ---- state ----------------------------------------------------------------------------------
    @property
    def busy(self) -> bool:
        return self._busy_now

    def present(self) -> None:
        if not self.busy:
            folder = self.project()
            text = str(folder) if folder is not None else ""
            if self.folder.edit.text() != text and text:
                self.folder.edit.setText(text)  # the timer reads it
            elif self.folder.folder() is not None:
                self.refresh()  # the outputs may have changed since the window was last open
        super().present()

    def chosen(self) -> list[ProjectItem]:
        """The ticked harnesses, in the order of the list."""
        if self.listing is None:
            return []
        out = []
        for n, item in enumerate(self.listing.items):
            cell = self.table.item(n, self.COL_FILE)
            if cell is not None and cell.checkState() == Qt.CheckState.Checked:
                out.append(item)
        return out

    def set_ticked(self, files: Sequence[str]) -> None:
        """Tick exactly the harnesses `files` (that can be exported)."""
        for n in range(self.table.rowCount()):
            cell = self.table.item(n, self.COL_FILE)
            if cell is not None and cell.flags() & Qt.ItemFlag.ItemIsUserCheckable:
                on = cell.text() in files
                cell.setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)

    def _count(self) -> None:
        n = len(self.chosen())
        self.export_button.setText(S.PEXP_EXPORT.format(n=n, es=_es(n)))
        self.export_button.setEnabled(n > 0 and not self.busy)

    def _unsaved_in(self, folder: Path) -> str | None:
        path = self.store.path
        if path is None or self.store.is_saved:
            return None
        return path.name if path.parent.resolve() == folder.resolve() else None

    def recheck_unsaved(self) -> bool:
        """Look again whether the open harness has unsaved changes (it may have been edited
        since the list was read: the window is not modal, HF5-12). When that changed, show the
        rows again, keeping the ticks (an unsaved harness cannot be ticked). True: it changed."""
        if self.listing is None or self.busy:
            return False
        now = self._unsaved_in(self.listing.folder)
        if now == self._unsaved:
            return False
        ticked = [i.file for i in self.chosen()]
        was = self._unsaved
        self._unsaved = now
        self._fill(self.listing)
        if was is not None and was not in ticked:  # saved again: tick it when it needs one
            item = self.listing.item(was)
            if item is not None and item.needed:
                ticked.append(was)
        self.set_ticked([f for f in ticked if f != now])
        self._show(self._state_line(self.listing), self._lines)
        return True

    def event(self, event: QEvent) -> bool:
        if event.type() == QEvent.Type.WindowActivate:
            self.recheck_unsaved()  # back from the Workbench: an edit may have come in between
        return super().event(event)

    def _show(self, line: str, lines: Sequence[str] = ()) -> None:
        self.outcome.setText(line)
        self.outcome.setVisible(bool(line))
        self.summary.setPlainText("\n".join(lines))
        self.summary.setVisible(bool(lines))
        # as high as its lines, up to SUMMARY_LINES; then it scrolls (VIS3-04)
        self.summary.setFixedHeight(self._summary_height(len(lines)))
        self._fit_minimum()

    # ---- the size of the window (VIS3-03, VIS3-04) ----------------------------------------------
    def _rows_height(self, rows: int) -> int:
        """The height of the list with `rows` rows and its header."""
        t = self.table
        row = t.verticalHeader().defaultSectionSize()
        return t.horizontalHeader().sizeHint().height() + rows * row + 2 * t.frameWidth()

    def _summary_height(self, lines: int) -> int:
        box = self.summary
        n = max(1, min(lines, SUMMARY_LINES))
        margins = box.contentsMargins().top() + box.contentsMargins().bottom()
        return box.fontMetrics().lineSpacing() * n + 2 * box.frameWidth() + margins + 8

    def _fit_minimum(self) -> None:
        """The smallest height of the window for its width: the wrapped result line, the
        summary box and the button row always fit below the list (they lay over the list rows
        when the window was made lower: VIS3-03)."""
        layout = self.layout()
        if layout is None:
            return
        need = layout.totalMinimumHeightForWidth(self.width())
        if need > 0 and need != self.minimumHeight():
            self.setMinimumHeight(need)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():  # the result line wraps anew
            self._fit_minimum()

    def _fit_rows(self) -> None:
        """Open as high as all rows of the list need, up to two thirds of the screen: 5 of 14
        rows showed at first (VIS3-04)."""
        screen = self.screen()
        if screen is None or self.table.rowCount() == 0:
            return
        more = self._rows_height(self.table.rowCount()) - self.table.height()
        if more <= 0:
            return
        cap = screen.availableGeometry().height() * 2 // 3
        want = min(self.height() + more, max(cap, self.minimumHeight()))
        if want > self.height():
            self.resize(self.width(), want)

    def _set_busy(self, on: bool) -> None:
        self._busy_now = on
        self.folder.setEnabled(not on)
        self.table.setEnabled(not on)
        self.pdf_option.setEnabled(not on)
        if on:
            self.setCursor(Qt.CursorShape.BusyCursor)
        else:
            self.unsetCursor()
        self._count()

    # ---- the list -------------------------------------------------------------------------------
    def refresh(self, wait: bool = False) -> None:
        """Read the harnesses of the folder in a worker thread and show them (with `wait`, block
        until they are shown: tests)."""
        if self.busy:
            return
        folder = self.folder.folder()
        self.listing = None
        self.table.setRowCount(0)
        if folder is None:
            self._show(S.CHOOSE_A_FOLDER)
            self._count()
            return
        self._set_busy(True)
        self._show(S.PEXP_READING.format(folder=folder), self._lines)
        self._pool.start(_ListJob(self._relay, folder))
        if wait:
            self.wait()

    def _listed(self, result: object) -> None:
        self._set_busy(False)
        if not isinstance(result, ProjectListing):
            self._show(S.PEXP_NO_LIST.format(error=result), self._lines)
            return
        self.listing = result
        self._unsaved = self._unsaved_in(result.folder)
        self._fill(result)
        self._show(self._state_line(result), self._lines)
        self.adjustSize()
        self._fit_rows()

    def _state_line(self, listing: ProjectListing) -> str:
        """The line above the list: how many are ticked, or how many are current; the harnesses
        that cannot be read and the open one with unsaved changes are named, so that "all are
        current" is never said while one of them is left without current outputs (HF5-18)."""
        need, total = len(self.chosen()), len(listing.items)
        cannot = [i.file for i in listing.items if not i.readable]
        current = [
            i
            for i in listing.items
            if i.readable and i.state == CURRENT and i.file != self._unsaved
        ]
        if need and self._summary:  # read again after an export (VIS3-05)
            line = S.PEXP_NEED_AGAIN.format(n=need, need="needs" if need == 1 else "need")
        elif need:
            are = "is" if need == 1 else "are"
            line = S.PEXP_NEED.format(n=need, total=total, es=_es(total), are=are)
        elif len(current) == total:
            line = S.PEXP_ALL_CURRENT.format(total=total, es=_es(total))
        else:
            line = S.PEXP_SOME_CURRENT.format(n=len(current), total=total, es=_es(total))
        if cannot:
            line += " " + S.PEXP_CANNOT_READ.format(names=", ".join(cannot))
        if self._unsaved is not None:
            line += " " + S.PEXP_UNSAVED.format(name=self._unsaved)
        if self._summary:
            line = f"{self._summary} {line}"
        return line

    def _fill(self, listing: ProjectListing) -> None:
        self.table.blockSignals(True)
        self.table.setRowCount(len(listing.items))
        for n, item in enumerate(listing.items):
            unsaved = item.file == self._unsaved
            cell = QTableWidgetItem(item.file)
            if item.readable and not unsaved:
                cell.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
                tick = item.needed
                cell.setCheckState(Qt.CheckState.Checked if tick else Qt.CheckState.Unchecked)
            else:
                cell.setFlags(Qt.ItemFlag.NoItemFlags)  # cannot be exported now: no box to tick
            self.table.setItem(n, self.COL_FILE, cell)
            state = S.PEXP_STATE_UNSAVED if unsaved else item.state
            state_cell = self._text(state)
            if item.guarded and not unsaved:  # Export stops to ask about it (VIS3-17)
                state_cell.setIcon(icon("warning", "status.caution"))
                state_cell.setToolTip(f"{state}: {S.PEXP_GUARDED_TIP}")
            self.table.setItem(n, self.COL_STATE, state_cell)
            where = item.out_dir
            try:
                rel = where.resolve().relative_to(listing.folder.resolve()).as_posix()
                shown = rel if rel not in ("", ".") else S.PEXP_ROOT
            except ValueError:
                shown = str(where)
            self.table.setItem(n, self.COL_FOLDER, self._text(shown))
            why = list(item.notes)
            if item.filled:
                k = item.filled
                why.append(S.PEXP_FILLED.format(n=k, s="" if k == 1 else "s"))
            self.table.setItem(n, self.COL_WHY, self._text("; ".join(why)))
        self.table.blockSignals(False)
        self.table.resizeColumnsToContents()
        self._count()

    @staticmethod
    def _text(text: str) -> QTableWidgetItem:
        cell = QTableWidgetItem(text)
        cell.setFlags(Qt.ItemFlag.ItemIsEnabled)
        cell.setToolTip(text)
        return cell

    # ---- the export -----------------------------------------------------------------------------
    def ask_replace(self, items: Sequence[ProjectItem]) -> Replace:
        """One question before outputs changed by hand or filled-in plans are replaced: Replace
        (and keep the plans), Export the others, or Cancel (the default)."""
        lines = []
        for item in items:
            for name in item.changed:
                if name == f"{item.stem}.ods" and item.filled:
                    k = item.filled
                    lines.append(S.PEXP_HOLDS.format(name=name, n=k, s="" if k == 1 else "s"))
                else:
                    lines.append(S.PEXP_CHANGED.format(name=name))
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(S.PEXP_REPLACE_TITLE)
        box.setText(S.PEXP_REPLACE_TEXT.format(files="\n".join(lines)))
        yes = box.addButton(S.PEXP_REPLACE_GO, QMessageBox.ButtonRole.AcceptRole)
        others = box.addButton(S.PEXP_REPLACE_OTHERS, QMessageBox.ButtonRole.ActionRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        name_controls(box)
        box.exec()
        if box.clickedButton() is yes:
            return "replace"
        return "others" if box.clickedButton() is others else "cancel"

    def export(self, wait: bool = False) -> list[ItemDone] | None:
        """Export the ticked harnesses in a worker thread (after the question on changed
        outputs). With `wait`, block until done and return what was done (tests)."""
        if self.busy or self.listing is None:
            return None
        # a harness edited since the list was read is left out and named (HF5-12)
        self.recheck_unsaved()
        items = self.chosen()
        guarded = [i for i in items if i.guarded]
        force = False
        if guarded:
            answer = self.ask_replace(guarded)
            if answer == "cancel":
                self._show(S.PEXP_CANCELLED, self._lines)
                return None
            if answer == "others":
                items = [i for i in items if not i.guarded]
            force = answer == "replace"
        if not items:
            line = S.PEXP_CANCELLED
            if self._unsaved is not None:
                line += " " + S.PEXP_UNSAVED.format(name=self._unsaved)
            self._show(line, self._lines)
            return None
        self.results = []
        self._set_busy(True)
        opt = self.pdf_option
        self._pool.start(_ExportJob(self._relay, self.listing, items, force, opt.pdf, opt.paper))
        if wait:
            self.wait()
            return self.results
        return None

    def _step(self, name: str, k: int, n: int) -> None:
        self._show(S.PEXP_RUNNING.format(name=name, k=k, n=n), self._lines)

    def _done(self, result: object) -> None:
        self._set_busy(False)
        listing = self.listing
        if not isinstance(result, list) or listing is None:
            line = S.PEXP_STOPPED.format(error=result)
            self._show(line, self._lines)
            self.store.message.emit(line)
            self.finished.emit(None)
            return
        self.results = result
        chosen = {d.item.file for d in result}
        unsaved = [self._unsaved] if self._unsaved is not None else []
        others = []  # the unticked harnesses: current (skipped), or cannot be read
        for item in listing.items:
            if item.file in chosen or item.file in unsaved:
                continue
            if not item.readable:
                others.append(export_item(item))  # names the problem, writes nothing
            elif item.state == CURRENT:
                others.append(ItemDone(item, skipped=True))
        # what needs the person first: the failures, then what was written, then the skipped
        everything = sorted(
            [*result, *others],
            key=lambda d: (0 if d.failed else 2 if d.skipped else 1, d.item.file),
        )
        summary = listing.summary(everything, unsaved)
        # the counts only above the list; the names are in the summary box (VIS3-05)
        self._summary = listing.summary(everything, unsaved, names=False)
        self._lines = [d.line(listing.folder) for d in everything]
        if unsaved:
            self._lines.insert(0, S.PEXP_UNSAVED_LINE.format(name=unsaved[0]))
        self.store.message.emit(summary)
        self.finished.emit(result)
        self.refresh()  # the states after the export; the summary stays

    def wait(self) -> None:
        """Block until the running job is done and its result is shown."""
        while True:
            self._pool.waitForDone()
            QCoreApplication.sendPostedEvents(self._relay)
            QCoreApplication.processEvents()
            if not self.busy:
                return
