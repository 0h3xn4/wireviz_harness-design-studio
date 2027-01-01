# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The window File > Export project…: every harness of a project folder exported in one step
(`hds.project_export`, the same as `export --project`, roadmap R88). The list and the export run
in a worker thread. The ticks *PDF for print* (R91) and *Connection overview (PDF)* (R121) with
their papers are those of the Export window; a current harness whose last export did not write a
ticked PDF is ticked too (`export --project --pdf`, `--overview-pdf` export it as well). The tick
*Label list (.csv)* (R142) is that of the Export window too, and ticks a current harness whose
last export wrote no label list the same way (`export --project --labels`)."""

from __future__ import annotations

import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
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
from PySide6.QtGui import QHideEvent, QResizeEvent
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
from hds.gui.a11y import field_help, name_controls, refill_rows, set_text, status_hushed
from hds.gui.commands import DocStore
from hds.gui.dialogs import Dialog, MessageBox, _button_row, _FolderRow, note_label
from hds.gui.icons import icon
from hds.gui.pdf_option import LabelsOption, OverviewOption, PdfOption, line_up
from hds.gui.theme import mark
from hds.project_export import (
    CURRENT,
    ItemDone,
    ProjectItem,
    ProjectListing,
    export_item,
    export_items,
    has_labels,
    has_overview,
    has_pdf,
    list_project,
)

Replace = Literal["replace", "others", "cancel"]
SUMMARY_LINES = 8  # the summary box grows to this many lines, then it scrolls
MIN_ROWS = 10  # the list shows at least this many rows
LEAST_ROWS = 4  # on a low screen the list gives way down to this many rows (VIS6-03)
FRAME_ROOM = 40  # px of the screen height kept for the title bar of the window (VIS6-03)


def _es(n: int) -> str:
    return "" if n == 1 else "es"


@dataclass(frozen=True)
class _Listed:
    """The list of the folder and the harnesses whose last export wrote the PDF for print and
    the connection overview, and the label list (read from their provenance files in the worker
    thread too)."""

    listing: ProjectListing
    pdf: frozenset[str]
    overview: frozenset[str]
    labels: frozenset[str] = frozenset()


def read_listing(folder: Path) -> _Listed:
    """`hds.project_export.list_project` and which PDFs the last export of each harness wrote."""
    listing = list_project(folder)
    ok = [i for i in listing.items if i.readable]
    return _Listed(
        listing,
        frozenset(i.file for i in ok if has_pdf(i)),
        frozenset(i.file for i in ok if has_overview(i)),
        frozenset(i.file for i in ok if has_labels(i)),
    )


class _Relay(QObject):
    listed = Signal(object)  # _Listed, or the exception that stopped the list
    step = Signal(str, int, int)  # the file name, its number, the count
    done = Signal(object)  # list[ItemDone], or the exception that stopped the export


class _ListJob(QRunnable):
    """`hds.project_export.list_project` in a worker thread: it reads every harness."""

    def __init__(self, relay: _Relay, folder: Path) -> None:
        super().__init__()
        self.relay, self.folder = relay, folder

    def run(self) -> None:
        try:
            result: object = read_listing(self.folder)
        except Exception as exc:  # shown in the window
            result = exc
        self.relay.listed.emit(result)


class _ExportJob(QRunnable):
    """`hds.project_export.export_item` for each chosen harness, a few at the same time
    (`export_items`, SPD-07)."""

    def __init__(
        self,
        relay: _Relay,
        listing: ProjectListing,
        items: Sequence[ProjectItem],
        force: bool,
        pdf: bool = False,
        paper: str = "A3",
        overview_pdf: bool = False,
        overview_paper: str = "A3",
        labels: bool = False,
    ) -> None:
        super().__init__()
        self.relay, self.listing, self.items, self.force = relay, listing, list(items), force
        self.labels = labels
        self.pdf, self.paper = pdf, paper
        self.overview_pdf, self.overview_paper = overview_pdf, overview_paper
        self.stop = threading.Event()  # Stop: no other harness starts (V645-S-06)

    def run(self) -> None:
        n = len(self.items)
        try:
            result: object = [
                one.done
                for one in export_items(
                    self.items,
                    export=export_item,
                    started=lambda k, item: self.relay.step.emit(item.file, k + 1, n),
                    config=self.listing.config,
                    force=self.force,
                    every=True,  # the person ticked it
                    fresh=True,  # the files may have changed since the list was made
                    pdf=self.pdf,  # the tick PDF for print (R91)
                    paper=self.paper,
                    overview_pdf=self.overview_pdf,  # the tick Connection overview (R121)
                    overview_paper=self.overview_paper,
                    labels=self.labels,  # the tick Label list (.csv), R142
                    stop=self.stop,
                )  # a stopped dot is tried once more, as `export` does (R226, CHKH-02)
            ]
        except Exception as exc:  # another export writes into the folder (V645-S-05)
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
        self._stopped: set[str] = set()  # their Graphviz dot was stopped in the last export (R200)
        self._made_pdf: frozenset[str] = frozenset()  # their last export wrote the PDF for print
        self._made_overview: frozenset[str] = frozenset()  # ... the connection overview
        self._made_labels: frozenset[str] = frozenset()  # ... the label list (R142)
        self._auto: set[str] = set()  # current harnesses ticked for a PDF they lack (R121)
        # ... of them, the ones the person unticked: they stay unticked when a PDF tick changes,
        # until the list is read again (HF8-23)
        self._unticked: set[str] = set()
        # the focus when the window went busy, and where Qt put it when the list was disabled:
        # it goes back when the list is read (HF8-20)
        self._focus_was: QWidget | None = None
        self._focus_moved: QWidget | None = None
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
        field_help(self.folder.edit, S.PEXP_FOLDER_HELP)  # the intro is one sentence (A11YWIN-03)
        self.box.addWidget(self.folder)
        self.folder.edit.textChanged.connect(lambda _t: self._folder_changed())
        self.table = QTableWidget(0, 4)
        self.table.setObjectName("project_export_table")
        self.table.setAccessibleName(S.PEXP_TITLE)
        field_help(self.table, S.PEXP_TABLE_HELP)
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
        # the connection overview PDF with its own paper (R121), as in Export: the paper is
        # remembered, the tick is off when the window opens
        self.overview_option = OverviewOption()
        self.box.addWidget(self.overview_option)
        line_up(self.pdf_option, self.overview_option)  # the paper boxes in one column (VIS5-14)
        # the label list for the label printer (R142), as in Export: remembered
        self.labels_option = LabelsOption()
        self.box.addWidget(self.labels_option)
        self.pdf_option.tick.toggled.connect(lambda _on: self._options_changed())
        self.overview_option.tick.toggled.connect(lambda _on: self._options_changed())
        self.labels_option.toggled.connect(lambda _on: self._options_changed())
        self.outcome = note_label()
        self.box.addWidget(self.outcome)
        # one line per harness of the last export: it scrolls at a large text size
        self.summary = QPlainTextEdit()
        self.summary.setReadOnly(True)
        self.summary.setAccessibleName(S.PEXP_SUMMARY)
        self.summary.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self._summary_want = self._summary_height(1)
        self.summary.setFixedHeight(self._summary_want)
        self.summary.setVisible(False)
        self.box.addWidget(self.summary)
        self.export_button = QPushButton(S.PEXP_EXPORT_NO_LIST)
        mark(self.export_button, "primary")
        self.export_button.setEnabled(False)
        self.export_button.clicked.connect(lambda _checked=False: self.export())
        # Stop, only while an export runs: the harnesses that are being exported are finished,
        # no other is started (V645-S-06). Closing the window does the same.
        self.stop_button = QPushButton(S.PEXP_STOP)
        field_help(self.stop_button, S.PEXP_STOP_HELP)
        self.stop_button.setVisible(False)
        self.stop_button.clicked.connect(lambda _checked=False: self.stop())
        close = self.close_button = QPushButton(S.CLOSE)
        close.clicked.connect(self.close)
        self.box.addLayout(_button_row(self.export_button, self.stop_button, close))
        self._busy_now = False
        self._job: _ExportJob | None = None  # the export that runs

    def _folder_changed(self) -> None:
        self._lines, self._summary = [], ""  # the summary of the last export was of that folder
        self._stopped = set()
        if not self.busy:
            # the list of the folder before is gone, and the line says at once that the new one
            # is read: an empty list with "Export 0 harnesses" looked like a folder without a
            # harness for the pause before the reading (VIS5-17)
            self.listing = None
            self._unticked = set()
            self.table.setRowCount(0)
            folder = self.folder.folder()
            self._show(S.PEXP_READING.format(folder=folder) if folder is not None else "")
            self._count()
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
        opening = not self.isVisible()
        super().present()
        if opening:
            # the focus in the list of harnesses, so a screen reader says where it is: the window
            # opened with no focus at all, and the first Tab went to the folder (HF7-25)
            self.table.setFocus(Qt.FocusReason.OtherFocusReason)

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
        """The count of the ticked harnesses on the Export button; no count while there is no
        list yet (it is read: VIS5-17)."""
        n = len(self.chosen())
        # the text and the accessible name together: the count and Try again are read (A11Y-110)
        if self.listing is None:
            set_text(self.export_button, S.PEXP_EXPORT_NO_LIST)
        else:  # after a stopped dot the same button tries those harnesses again (R200)
            text = S.PEXP_TRY_AGAIN if self._stopped else S.PEXP_EXPORT
            set_text(self.export_button, text.format(n=n, es=_es(n)))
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
        # as high as its lines, up to SUMMARY_LINES; then it scrolls (VIS3-04); on a low screen
        # less (`_fit_minimum`)
        self._summary_want = self._summary_height(len(lines))
        self.summary.setFixedHeight(self._summary_want)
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
        when the window was made lower: VIS3-03). It stays on the screen (VIS6-03): on a low
        screen the summary gives way first (down to one line, it scrolls), then the list (down to
        `LEAST_ROWS` rows). Before the first show the width is the width the window will have:
        a widget not shown yet is 100 px wide, and the least height for that width (1,283 px)
        became the height of the window."""
        layout = self.layout()
        if layout is None:
            return
        width = self.width() if self.isVisible() else max(self.width(), self.sizeHint().width())
        self.table.setMinimumHeight(self._rows_height(MIN_ROWS))
        if self.summary.isVisible():
            self.summary.setFixedHeight(self._summary_want)
        need = layout.totalMinimumHeightForWidth(width)
        room = self._room()
        if room is not None and need > room:
            over = need - room
            if self.summary.isVisible():
                least = self._summary_height(1)
                cut = min(over, max(self._summary_want - least, 0))
                self.summary.setFixedHeight(self._summary_want - cut)
                over -= cut
            if over > 0:
                rows = self._rows_height(MIN_ROWS)
                self.table.setMinimumHeight(max(self._rows_height(LEAST_ROWS), rows - over))
            need = layout.totalMinimumHeightForWidth(width)
        if need > 0 and need != self.minimumHeight():
            self.setMinimumHeight(need)

    def _room(self) -> int | None:
        """The height that the window may take on its screen (without its title bar)."""
        screen = self.screen()
        if screen is None:
            return None
        return screen.availableGeometry().height() - FRAME_ROOM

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
        if on and not self._busy_now:
            self._focus_was = self.focusWidget()
            parted = (
                self.folder,
                self.table,
                self.pdf_option,
                self.overview_option,
                self.labels_option,
            )
            focus = self._focus_was
            if focus is not None and any(w is focus or w.isAncestorOf(focus) for w in parted):
                # no focus while busy: Qt passed it on along the controls as each was greyed
                # out, and a screen reader read the PDF for print tick and its tooltip before
                # the list on opening (A11Y3-09); `_focus_back` puts it back
                focus.clearFocus()
        self._busy_now = on
        self.folder.setEnabled(not on)
        self.table.setEnabled(not on)
        self.pdf_option.setEnabled(not on)
        self.overview_option.setEnabled(not on)
        self.labels_option.setEnabled(not on)
        if on:
            self.setCursor(Qt.CursorShape.BusyCursor)
            self._focus_moved = self.focusWidget()
        else:
            self.unsetCursor()
        self._count()
        if not on:
            self._focus_back()

    def _focus_back(self) -> None:
        """When the reading or the export ends, the focus goes back to where it was before (the
        list when it was nowhere, or where it was can take it no more), unless the person put it
        in the summary meanwhile. The list and the fields are disabled while busy: Qt then put
        the focus on Close or nowhere, and the first Tab went to the folder field (HF7-25,
        HF8-20)."""
        now = self.focusWidget()
        moved = (self._focus_moved, self.close_button)  # where Qt put it, the only button left
        if now is not None and now.isEnabled() and all(now is not w for w in moved):
            return  # the person put it there while the window was busy
        was = self._focus_was
        target = was if was is not None and was.isEnabled() and was.isVisible() else self.table
        if not target.isEnabled():
            return
        target.setFocus(Qt.FocusReason.OtherFocusReason)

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

    def _listed(self, listed: object) -> None:
        self._set_busy(False)
        if not isinstance(listed, _Listed):
            self._show(S.PEXP_NO_LIST.format(error=listed), self._lines)
            return
        result = self.listing = listed.listing
        self._made_pdf, self._made_overview = listed.pdf, listed.overview
        self._made_labels = listed.labels
        self._unticked = set()  # a new list: the auto ticks are made again
        self._unsaved = self._unsaved_in(result.folder)
        self._fill(result)
        self._tick_stopped()
        self._show(self._state_line(result), self._lines)
        self.adjustSize()
        self._fit_rows()

    def _tick_stopped(self) -> None:
        """The harnesses whose Graphviz dot was stopped in the last export are ticked, and the
        Export button says Try again (R200); the other ticks stay as the list made them."""
        if not self._stopped:
            return
        for n in range(self.table.rowCount()):
            cell = self.table.item(n, self.COL_FILE)
            checkable = cell is not None and cell.flags() & Qt.ItemFlag.ItemIsUserCheckable
            if checkable and cell is not None and cell.text() in self._stopped:
                cell.setCheckState(Qt.CheckState.Checked)
        self._count()

    def _state_line(self, listing: ProjectListing) -> str:
        """The line above the list: how many are ticked, or how many are current; the harnesses
        that cannot be read and the open one with unsaved changes are named, so that "all are
        current" is never said while one of them is left without current outputs (HF5-18)."""
        chosen = self.chosen()
        extra = [i for i in chosen if not i.needed and self._lacks(i)]
        need, total = len(chosen) - len(extra), len(listing.items)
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
        if extra:
            line += " " + self._lacks_line(extra)
        if cannot:
            line += " " + S.PEXP_CANNOT_READ.format(names=", ".join(cannot))
        if self._unsaved is not None:
            line += " " + S.PEXP_UNSAVED.format(name=self._unsaved)
        if self._summary:
            line = f"{self._summary} {line}"
        return line

    # ---- the ticked PDFs (R121) -----------------------------------------------------------------
    def _lacks(self, item: ProjectItem) -> list[str]:
        """Why a current harness is exported for the ticked PDFs: its last export did not write
        the PDF for print, the connection overview or the label list (empty: it is not)."""
        if not item.readable or item.needed or item.file == self._unsaved:
            return []
        why = []
        if self.pdf_option.pdf and item.file not in self._made_pdf:
            why.append(S.PEXP_NO_PDF)
        if self.overview_option.pdf and item.file not in self._made_overview:
            why.append(S.PEXP_NO_OVERVIEW)
        if self.labels_option.labels and item.file not in self._made_labels:
            why.append(S.PEXP_NO_LABELS)
        return why

    def _kept_unnamed(self, item: ProjectItem) -> bool:
        """True when the overview is ticked and an export of the harness keeps its filled plan
        as it is (HF6-03), which does not name the overview (HF8-24): the plan is never written
        again for it, so that no bench work is lost; the window says so before the export."""
        if not self.overview_option.pdf or not item.readable or item.file == self._unsaved:
            return False
        return item.keeps and not item.plan_overview

    def _lacks_line(self, items: Sequence[ProjectItem]) -> str:
        lacking = {w for i in items for w in self._lacks(i)}
        whys = (S.PEXP_NO_PDF, S.PEXP_NO_OVERVIEW, S.PEXP_NO_LABELS)
        missing = [n for n, w in zip(S.PEXP_LACKS_NAMES, whys, strict=True) if w in lacking]
        # "PDF for print or connection overview", "PDF for print, ... or label list" (R142)
        what = " or ".join(missing[-2:])
        if len(missing) > 2:
            what = f"{missing[0]}, {what}"
        why = S.PEXP_LACKS_WHAT.format(what=what)
        n = len(items)
        return S.PEXP_LACKS.format(n=n, es=_es(n), are="is" if n == 1 else "are", why=why)

    def _options_changed(self) -> None:
        """A PDF tick was set or cleared: tick the current harnesses whose last export did not
        write a ticked PDF, and untick the ones ticked only for a PDF that is no longer asked;
        the other ticks stay as the person left them. A harness ticked for a PDF that the person
        unticked stays unticked (HF8-23: it was ticked again, and exported, when the other PDF
        tick changed), until the list is read again."""
        if self.listing is None or self.busy:
            return
        ticked = {i.file for i in self.chosen()}
        self._unticked = {f for f in self._unticked | self._auto if f not in ticked}
        keep = [f for f in ticked if f not in self._auto]
        self._fill(self.listing)  # the Why column and the new ticks for missing PDFs
        self.set_ticked([*keep, *(self._auto - self._unticked)])
        self._show(self._state_line(self.listing), self._lines)

    def _fill(self, listing: ProjectListing) -> None:
        self.table.blockSignals(True)
        refill_rows(self.table, len(listing.items))  # not read from the fill before (A11Y3-03)
        self._auto = set()
        for n, item in enumerate(listing.items):
            unsaved = item.file == self._unsaved
            cell = QTableWidgetItem(item.file)
            lacks = self._lacks(item)
            if item.readable and not unsaved:
                cell.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
                tick = item.needed or bool(lacks)
                if lacks:
                    self._auto.add(item.file)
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
            why.extend(lacks)
            if self._kept_unnamed(item):
                why.append(S.PEXP_KEPT_NO_OVERVIEW)
            self.table.setItem(n, self.COL_WHY, self._text("; ".join(why)))
        self.table.blockSignals(False)
        # no resizeColumnsToContents: the columns fit their text by their resize mode, and the
        # call left Why at its text, with a blank band right of it (VIS6-09)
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
        self._stopped = set()
        self._set_busy(True)
        opt, ovw = self.pdf_option, self.overview_option
        job = _ExportJob(
            self._relay,
            self.listing,
            items,
            force,
            opt.pdf,
            opt.paper,
            ovw.pdf,
            ovw.paper,
            self.labels_option.labels,
        )
        self._job = job
        set_text(self.stop_button, S.PEXP_STOP)
        self.stop_button.setEnabled(True)
        self.stop_button.setVisible(True)
        self._pool.start(job)
        if wait:
            self.wait()
            return self.results
        return None

    def stop(self) -> None:
        """Stop the export that runs: the harnesses that are being exported are finished, no
        other is started; the summary names the ones not exported (V645-S-06)."""
        job = self._job
        if job is None or job.stop.is_set():
            return
        job.stop.set()
        set_text(self.stop_button, S.PEXP_STOPPING_BUTTON)
        self.stop_button.setEnabled(False)
        self._show(S.PEXP_STOPPING, self._lines)

    def hideEvent(self, event: QHideEvent) -> None:
        """Closing the window (Close, Esc, the title bar) while an export runs stops it, as
        Stop does: the job went on unseen before (V645-S-06). Not when the window is only
        minimised (a hide of the window system)."""
        if not event.spontaneous():
            self.stop()
        super().hideEvent(event)

    def _step(self, name: str, k: int, n: int) -> None:
        job = self._job
        if job is not None and job.stop.is_set():
            return  # the line says that it stops
        self._show(S.PEXP_RUNNING.format(name=name, k=k, n=n), self._lines)

    def _done(self, result: object) -> None:
        self._job = None
        self.stop_button.setVisible(False)
        self._set_busy(False)
        listing = self.listing
        if not isinstance(result, list) or listing is None:
            line = S.PEXP_STOPPED.format(error=result)
            self._show(line, self._lines)
            with status_hushed():  # the window's line says it (A11Y3-04)
                self.store.message.emit(line)
            self.finished.emit(None)
            return
        self.results = result
        self._stopped = {
            d.item.file for d in result if d.result is not None and d.result.dot_stopped
        }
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
        # each harness line, then the warnings on its label list under it (HF9-02)
        self._lines = [
            text
            for d in everything
            for text in (d.line(listing.folder), *(f"  {n}" for n in d.label_lines()))
        ]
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
