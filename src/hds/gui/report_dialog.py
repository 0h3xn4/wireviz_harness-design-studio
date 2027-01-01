# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The window File > Project report…: the project report of a folder, written in a worker
thread."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QWidget,
)

from hds.gui import strings as S
from hds.gui.a11y import field_help, name_controls, set_text, status_hushed
from hds.gui.commands import DocStore
from hds.gui.dialogs import Dialog, MessageBox, NoteLabel, _button_row, _FolderRow, note_label
from hds.gui.theme import mark


# ---- File > Project report… ---------------------------------------------------------------------
class _ReportRelay(QObject):
    done = Signal(object)  # the Path written, or the exception that stopped the report
    step = Signal(str, int, int)  # the part read now, harness k of n (PERF-01)


class _ReportJob(QRunnable):
    """`hds.project_report` in a worker thread: a folder of many harnesses takes a while, and the
    window stays responsive."""

    def __init__(self, relay: _ReportRelay, folder: Path, path: Path, force: bool = False) -> None:
        super().__init__()
        self.relay = relay
        self.folder = folder
        self.path = path
        self.force = force  # the person agreed to replace filled-in bench rows (HF4-01)

    def run(self) -> None:
        from hds.project_report import read_report, write_report

        step = self.relay.step.emit
        try:
            report = read_report(self.folder, step)
            step("write", 0, 0)
            result: object = (write_report(report, self.path, self.force), report.lines())
        except Exception as exc:  # shown in the window, as the export does
            result = exc
        self.relay.done.emit(result)


class ProjectReportDialog(Dialog):
    """File > Project report…: choose the folder of the harnesses of a project and where to save,
    and write one `.ods` file (`hds.project_report`): the status table of `drc --project`, the
    interfaces, box pins and connection list of `wires --project`, the trace matrix of
    `--trace` and the check of `blocks verify`. One window, no steps; it keeps no path. The
    report reads the saved files: a harness of the folder that is open with unsaved changes is
    named, not saved."""

    finished = Signal(object)  # the Path written, or None

    def __init__(
        self,
        store: DocStore,
        parent: QWidget | None = None,
        project: Callable[[], Path | None] | None = None,
    ) -> None:
        super().__init__(S.REPORT_TITLE, parent)
        self.store = store
        # the project folder that the window starts in (the Workbench: the System tab while it
        # shows, else the folder of the open harness: one rule with Go to and Export project,
        # HF5-26); without it, the folder of the open harness
        self.project = project
        self.written: Path | None = None
        self._kept: Path | None = None  # where the old filled-in report is kept (HF4-01)
        self._filled_for: Path | None = None
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._relay = _ReportRelay(self)
        self._relay.done.connect(self._done, Qt.ConnectionType.QueuedConnection)
        self._relay.step.connect(self._step, Qt.ConnectionType.QueuedConnection)
        self.box.addWidget(note_label(S.REPORT_TEXT))
        self.folder = _FolderRow(S.REPORT_FOLDER)
        field_help(self.folder.edit, S.REPORT_FOLDER_HELP)  # the intro is short (A11YWIN-08)
        self.box.addWidget(self.folder)
        self.unsaved = note_label()
        self.box.addWidget(self.unsaved)
        self.folder.edit.textChanged.connect(self.check_folder)
        self.folder.edit.returnPressed.connect(lambda: self.write())  # Enter writes (UX-FILES-01)
        self.outcome = note_label()
        self.box.addWidget(self.outcome)
        # what the running report reads now (PERF-01): a line of its own that is not said
        # aloud, so that a screen reader does not read every harness of a big project
        self.progress = NoteLabel()
        self.progress.say = False
        self.box.addWidget(self.progress)
        # the summary of the written report, one line per part: it scrolls at a large text size
        self.summary = QPlainTextEdit()
        self.summary.setReadOnly(True)
        self.summary.setAccessibleName(S.REPORT_SUMMARY)
        self.summary.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.summary.setMinimumWidth(self.summary.fontMetrics().averageCharWidth() * 70)
        self.summary.setFixedHeight(self.summary.fontMetrics().lineSpacing() * 10)
        self.summary.setVisible(False)
        self.box.addWidget(self.summary)
        self.write_button = QPushButton(S.REPORT_WRITE)
        field_help(self.write_button, S.REPORT_WRITE_HELP)
        mark(self.write_button, "primary")
        # the path of the written report on the clipboard (UX-FILES-04, rule 6)
        self.copy_button = QPushButton(S.COPY_PATH)
        self.copy_button.setVisible(False)
        self.copy_button.clicked.connect(self.copy_path)
        close = QPushButton(S.CLOSE)
        self.write_button.clicked.connect(lambda _checked=False: self.write())
        close.clicked.connect(self.close)
        self.box.addLayout(_button_row(self.copy_button, self.write_button, close))

    @property
    def busy(self) -> bool:
        return not self.write_button.isEnabled()

    def present(self) -> None:
        # the project folder: a folder filled in for another project is replaced
        if self.project is not None:
            folder = self.project()
        else:
            folder = self.store.path.parent if self.store.path is not None else None
        if folder != self._filled_for and not self.busy:
            self.folder.edit.setText(str(folder) if folder is not None else "")
            self.written = None
            self._show("")
            self._filled_for = folder
        self.check_folder()
        super().present()

    def check_folder(self) -> str:
        """Name the open harness when it is in the folder and has unsaved changes."""
        folder = self.folder.folder()
        path = self.store.path
        text = ""
        if (
            folder is not None
            and path is not None
            and not self.store.is_saved
            and path.parent.resolve() == folder.resolve()
        ):
            text = S.REPORT_UNSAVED.format(name=path.name)
        self.unsaved.setText(text)
        self.unsaved.setVisible(bool(text))
        return text

    def copy_path(self) -> str | None:
        """Put the path of the last written report on the clipboard. Returns it."""
        if self.written is None:
            return None
        text = str(self.written)
        QGuiApplication.clipboard().setText(text)
        self.store.message.emit(S.PATH_COPIED.format(path=text))
        return text

    def _show(self, line: str, summary: list[str] | None = None) -> None:
        self.copy_button.setVisible(self.written is not None)
        self.outcome.setText(line)
        self.summary.setPlainText("\n".join(summary or []))
        self.summary.setVisible(bool(summary))
        self.adjustSize()

    def confirm(self, title: str, text: str, go: str) -> bool:
        """Ask one question; True when the person chooses `go` (Cancel is the default)."""
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(title)
        box.setText(text)
        yes = box.addButton(go, QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        name_controls(box)
        box.exec()
        return box.clickedButton() is yes

    def ask_path(self, folder: Path) -> Path | None:
        """Where to save: a file dialog that starts with `<folder name>-project-report.ods` in
        the folder. No path is remembered."""
        from hds.project_report import SUFFIX, default_name

        chosen, _ = QFileDialog.getSaveFileName(
            self, S.REPORT_SAVE_TITLE, str(folder / default_name(folder)), S.REPORT_FILTER
        )
        if not chosen:
            return None
        path = Path(chosen)
        return path if path.suffix.lower() == SUFFIX else path.with_name(path.name + SUFFIX)

    def write(self, path: str | Path | None = None, wait: bool = False) -> Path | None:
        """Ask where to save (`path` skips the question) and write the report in a worker
        thread. With `wait`, block until it is written and return the path (tests); else the
        result comes with `finished`."""
        if self.busy:
            return None
        folder = self.folder.folder()
        if folder is None:
            self._show(S.CHOOSE_A_FOLDER)
            return None
        if not folder.is_dir():
            self._show(S.REPORT_NO_FOLDER.format(folder=folder))
            return None
        target = Path(path) if path is not None else self.ask_path(folder)
        if target is None:
            self._show(S.REPORT_CANCELLED)
            return None
        from hds.mate_sheet import bench_records
        from hds.ods import copy_name

        filled = bench_records(target)
        self._kept = copy_name(target) if filled != 0 else None
        if filled and not self.confirm(
            S.REPORT_BENCH_TITLE,
            S.REPORT_BENCH_TEXT.format(name=target.name, n=filled, copy=copy_name(target).name),
            S.REPORT_BENCH_GO,
        ):  # the bench rows of the old report are never replaced without a word (HF4-01)
            self._show(S.REPORT_CANCELLED)
            return None
        self.written = None
        self._busy(True, folder)
        self._pool.start(_ReportJob(self._relay, folder, target, force=True))
        if wait:
            self.wait()
        return self.written

    def wait(self) -> None:
        """Block until the running report is written and its result is shown."""
        self._pool.waitForDone()
        QCoreApplication.sendPostedEvents(self._relay)
        QCoreApplication.processEvents()

    def _busy(self, on: bool, folder: Path | None = None) -> None:
        self.write_button.setEnabled(not on)
        set_text(self.write_button, S.REPORT_BUSY if on else S.REPORT_WRITE)  # VAL3-11
        self.folder.setEnabled(not on)
        if on:
            self.setCursor(Qt.CursorShape.BusyCursor)
            self._show(S.REPORT_RUNNING.format(folder=folder))
        else:
            self.unsetCursor()
            # Qt moved the focus to Close when the button was greyed out: back on the button,
            # so that Space or Enter after the result does not close the window (A11Y3-08)
            focus = QApplication.focusWidget()
            if focus is None or focus.window() is self:
                self.write_button.setFocus()

    def _step(self, part: str, k: int, n: int) -> None:
        """What the running report reads now, under the line of the report: harness k of n
        (PERF-01). Not said aloud nor to the status bar: a screen reader would read every
        harness."""
        if self.busy:
            self.progress.setText(S.REPORT_STEPS[part].format(k=k, n=n))
            if k <= 1:  # a new part: its line may wrap otherwise
                self.adjustSize()

    def _done(self, result: object) -> None:
        self._busy(False)
        self.progress.setText("")
        if not isinstance(result, tuple):
            line = S.REPORT_STOPPED.format(error=result)
            self._show(line)
            with status_hushed():  # the window's line says it (A11Y3-04)
                self.store.message.emit(line)
            self.finished.emit(None)
            return
        path, lines = result
        self.written = path
        wrote = S.REPORT_WROTE.format(path=path)
        if self._kept is not None and self._kept.is_file():
            wrote += " " + S.REPORT_KEPT.format(copy=self._kept.name)
        self._show(wrote, [S.REPORT_LINE.format(part=p, result=r) for p, r in lines])
        with status_hushed():
            self.store.message.emit(wrote)
        self.finished.emit(path)
