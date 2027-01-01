# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The window File > Changes in the project since… (roadmap R181): one list of what changed in
the project folder since a Git tag, branch or commit (`hds.project_diff`), made in a worker
thread (PERF-02), and Export… for the review board or the delivery note."""

from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import QCoreApplication, QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QPlainTextEdit,
    QPushButton,
    QWidget,
)

from hds.gui import strings as S
from hds.gui.a11y import field_help, tab_readable
from hds.gui.commands import DocStore
from hds.gui.dialogs import Dialog, OutcomeLabel, _button_row, _FolderRow, note_label
from hds.gui.theme import mark

LIST_LINES = 18  # the height of the list, in lines; it scrolls past them
LIST_CHARS = 100  # its width, in characters


class _DiffRelay(QObject):
    done = Signal(object)  # the ProjectDiff, or the exception that stopped it
    step = Signal(str, int, int)  # the part read now, harness k of n


class _DiffJob(QRunnable):
    """`read_project_diff` in a worker thread: on a big project Git and the harnesses take
    seconds, and the Workbench stays responsive (Windows marks a window that does not answer
    for 5 s "Not responding", PERF-02)."""

    def __init__(self, relay: _DiffRelay, folder: Path, rev: str) -> None:
        super().__init__()
        self.relay, self.folder, self.rev = relay, folder, rev

    def run(self) -> None:
        from hds.project_diff import read_project_diff

        try:
            result: object = read_project_diff(self.folder, self.rev, self.relay.step.emit)
        except Exception as exc:  # shown in the window, as the project report does
            result = exc
        self.relay.done.emit(result)


class ProjectDiffDialog(Dialog):
    """File > Changes in the project since…: the project folder (the one of Go to and Export
    project, HF5-26), the revision (the tags offered, the newest first; any revision can be
    typed), **List changes**, the list, and **Export…** (`.ods`, `.csv` or `.txt`). One window,
    no steps. It reads the saved files and Git, and writes only the export (rule 7: no baseline,
    no sign-off)."""

    def __init__(
        self,
        store: DocStore,
        project: Callable[[], Path | None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(S.PDIFF_TITLE, parent)
        self.store = store
        self.project = project
        self.found: Any = None  # the last `hds.project_diff.ProjectDiff`
        self.written: Path | None = None
        self._filled_for: Path | None = None
        self._tags_for: Path | None = None
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._relay = _DiffRelay(self)
        self._relay.done.connect(self._done, Qt.ConnectionType.QueuedConnection)
        self._relay.step.connect(self._step, Qt.ConnectionType.QueuedConnection)
        self.box.addWidget(note_label(S.PDIFF_TEXT))  # one sentence; the rest is on List changes
        # the fields in a box of their own (no frame): NVDA reads every line of a dialog that is
        # no field label as its dialog text, again on some Tab moves, but leaves out a line right
        # after such a box, so the outcome is not read again and again (A11Y-91, as A11YWIN-09);
        # it is a Tab stop of its own instead
        fields = QWidget()
        form = QFormLayout(fields)
        form.setContentsMargins(0, 0, 0, 0)
        self.folder = _FolderRow(S.PDIFF_FOLDER)
        self.folder.edit.editingFinished.connect(self.fill_tags)
        self.folder.edit.textChanged.connect(lambda _text: self._target_changed())
        form.addRow(S.PDIFF_FOLDER, self.folder)
        self.rev = QComboBox()
        self.rev.setEditable(True)
        self.rev.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.rev.setAccessibleName(S.PDIFF_REV)
        field_help(self.rev, S.PDIFF_REV_HELP)
        line = self.rev.lineEdit()
        if line is not None:
            line.setPlaceholderText(S.PDIFF_REV_HELP)
            line.returnPressed.connect(lambda: self.list_changes(wait=False))  # Enter lists
        self.rev.editTextChanged.connect(lambda _text: self._target_changed())
        form.addRow(S.PDIFF_REV, self.rev)
        self.box.addWidget(fields)
        # the outcome and the progress keep no room while empty: the window held 80 px of empty
        # space between Since and the buttons (VIS10-17); the list comes below them anyway
        self.outcome = tab_readable(OutcomeLabel())
        self.box.addWidget(self.outcome)
        # what the running list reads now (PERF-02): not said aloud, as in the project report
        self.progress = OutcomeLabel()
        self.progress.say = False
        self.box.addWidget(self.progress)
        self.unsaved = note_label()
        self.unsaved.setVisible(False)
        self.box.addWidget(self.unsaved)
        self.summary = QPlainTextEdit()
        self.summary.setReadOnly(True)
        self.summary.setAccessibleName(S.PDIFF_SUMMARY)
        self.summary.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        metrics = self.summary.fontMetrics()
        self.summary.setMinimumWidth(metrics.averageCharWidth() * LIST_CHARS)
        self.summary.setFixedHeight(metrics.lineSpacing() * LIST_LINES)
        self.summary.setVisible(False)
        # an empty frameless box right before the list: NVDA left the list out of the dialog
        # text it reads again when Tab wraps to the folder only after such a box (A11Y-93)
        gap = QWidget()
        gap.setObjectName("pdiff_list_gap")
        self.box.addWidget(gap)
        self.box.addWidget(self.summary)
        self.list_button = QPushButton(S.PDIFF_LIST)
        field_help(self.list_button, S.PDIFF_LIST_HELP)
        mark(self.list_button, "primary")
        self.list_button.clicked.connect(lambda _checked=False: self.list_changes(wait=False))
        self.export_button = QPushButton(S.PDIFF_EXPORT)
        self.export_button.setEnabled(False)
        self.export_button.clicked.connect(lambda _checked=False: self.export())
        self.copy_button = QPushButton(S.COPY_PATH)  # rule 6: a path goes on the clipboard
        self.copy_button.setVisible(False)
        self.copy_button.clicked.connect(self.copy_path)
        close = QPushButton(S.CLOSE)
        close.clicked.connect(self.close)
        self.box.addLayout(
            _button_row(self.copy_button, self.export_button, self.list_button, close)
        )

    def present(self) -> None:
        """Fill in the project folder (a folder filled in for another project is replaced) and
        its tags, name an open harness with unsaved changes, and show. The list is made only
        when asked (List changes), as Git is read for every harness."""
        folder = self.project() if self.project is not None else None
        if folder is None and self.store.path is not None:
            folder = self.store.path.parent
        if folder != self._filled_for:
            self.folder.edit.setText(str(folder) if folder is not None else "")
            self._filled_for = folder
            self.found = None
            self.written = None
            self._show("")
        elif self.found is None and not self.busy:
            # the refusal of the last open ("Git is not installed", "not in a Git repository")
            # is not kept under tags that Git offers now (WALKWIN-03): List changes says again
            self._show("")
        self._tags_for = None  # a Git installed or a tag made since: read the tags again
        self.fill_tags()
        self.check_unsaved()
        super().present()

    def fill_tags(self) -> list[str]:
        """Offer the tags of the repository of the folder, the newest first; the typed text
        stays. Returns the tags."""
        from hds.git_show import git_tags

        folder = self.folder.folder()
        if folder == self._tags_for and self.rev.count():
            return [self.rev.itemText(i) for i in range(self.rev.count())]
        typed = self.rev.currentText()
        tags = git_tags(folder) if folder is not None else []
        self.rev.clear()
        self.rev.addItems(tags)
        self.rev.setEditText(typed or (tags[0] if tags else ""))
        self._tags_for = folder
        return tags

    def check_unsaved(self) -> str:
        """Name the open harness when it is in the folder and has unsaved changes: the list holds
        the saved file."""
        folder = self.folder.folder()
        path = self.store.path
        text = ""
        if (
            folder is not None
            and path is not None
            and not self.store.is_saved
            and path.parent.resolve() == folder.resolve()
        ):
            text = S.PDIFF_UNSAVED.format(name=path.name)
        self.unsaved.setText(text)
        self.unsaved.setVisible(bool(text))
        return text

    @property
    def busy(self) -> bool:
        return not self.list_button.isEnabled()

    def list_changes(self, wait: bool = True) -> object:
        """List what changed in the folder since the revision of the field, in a worker thread.
        With `wait` (Export…, tests), block until it is made and return the `ProjectDiff`, or
        None when it cannot be made (the reason is shown); else the list comes when it is made
        (List changes, Enter) and None is returned."""
        from hds.git_show import git_work_tree

        if self.busy:
            return None
        self.found = None
        self.written = None
        self.check_unsaved()
        self.fill_tags()  # a folder chosen with Choose… offers its own tags
        folder = self.folder.folder()
        rev = self.rev.currentText().strip()
        if folder is None:
            self._show(S.CHOOSE_A_FOLDER)
            return None
        if shutil.which("git") is None:
            self._show(S.PDIFF_NO_GIT)
            return None
        if not git_work_tree(folder):  # not the raw "fatal: not a git repository" (VIS5-11)
            self._show(S.PDIFF_NOT_IN_GIT.format(folder=folder))
            return None
        if not rev:
            self._show(S.PDIFF_NO_REV)
            return None
        self._busy(True, rev)
        self._pool.start(_DiffJob(self._relay, folder, rev))
        if not wait:
            return None
        self._pool.waitForDone()
        QCoreApplication.sendPostedEvents(self._relay)
        QCoreApplication.processEvents()
        return self.found

    def _busy(self, on: bool, rev: str = "") -> None:
        """Grey out the fields and List changes while the list is made."""
        self.list_button.setEnabled(not on)
        self.folder.setEnabled(not on)
        self.rev.setEnabled(not on)
        if on:
            self.setCursor(Qt.CursorShape.BusyCursor)
            self._show(S.PDIFF_BUSY.format(rev=rev))
            return
        self.unsetCursor()
        self.progress.setText("")
        # Qt moved the focus off the greyed button: back on it, so that Space or Enter after
        # the list does not close the window (as the project report, A11Y3-08)
        focus = QApplication.focusWidget()
        if focus is None or focus.window() is self:
            self.list_button.setFocus()

    def _step(self, part: str, k: int, n: int) -> None:
        """The part of the list read now (PERF-02); not said aloud nor to the status bar."""
        if self.busy:
            what = S.PDIFF_STEPS[part].format(k=k, n=n, rev=self.rev.currentText().strip())
            self.progress.setText(what)

    def _done(self, result: object) -> None:
        self._busy(False)
        if isinstance(result, Exception):  # GitError, ProjectDiffError, an unreadable file
            self._show(S.PDIFF_CANNOT.format(error=" ".join(str(result).split())))
            return
        found: Any = result
        folder, rev = found.folder, found.rev
        self.found = found
        if found.changed:
            line = S.PDIFF_COUNTS.format(rev=rev, counts=found.counts_text())
            if found.without_register_row:  # first, not at the end of a long list
                line += " " + S.PDIFF_NO_ROW.format(names=", ".join(found.without_register_row))
        else:
            line = S.PDIFF_NONE.format(folder=folder.resolve().name, rev=rev)
        self._show(line, [S.PDIFF_LIST_HEAD.format(rev=rev), *found.text().splitlines()[1:]])

    def _target_changed(self) -> None:
        """The folder or the revision typed differs from those of the list: the list is no
        longer the one to export, so Export… is greyed until it is made again (CHKG-10)."""
        found = self.found
        if found is None:
            return
        folder = self.folder.folder()
        same_folder = folder is not None and folder.resolve() == found.folder.resolve()
        if same_folder and self.rev.currentText().strip() == found.rev:
            return
        self.found = None
        self.written = None
        self._show(S.PDIFF_RELIST, self.summary.toPlainText().splitlines())
        self.summary.setEnabled(False)  # grey: not the list of the fields any more (VIS8-11)

    def ask_path(self) -> Path | None:
        """Where to export: a file dialog that starts with `<folder>-changes-since-<rev>.ods` in
        the folder. No path is remembered."""
        from hds.project_diff import default_name

        found = self.found
        start = found.folder / default_name(found.folder, found.rev)
        chosen, kind = QFileDialog.getSaveFileName(self, S.PDIFF_EXPORT, str(start), S.PDIFF_FILTER)
        if not chosen:
            return None
        path = Path(chosen)
        if path.suffix.lower() in (".ods", ".csv", ".txt"):
            return path
        suffix = ".csv" if "csv" in kind else ".txt" if "txt" in kind else ".ods"
        return path.with_name(path.name + suffix)

    def export(self, path: str | Path | None = None) -> Path | None:
        """Write the list (`path` skips the question; else ask where). Returns the path."""
        from hds.project_diff import write_project_diff

        if self.found is None and self.list_changes() is None:
            return None
        found = self.found
        target = Path(path) if path is not None else self.ask_path()
        if target is None:
            return None
        try:
            write_project_diff(found, target)
        except (OSError, ValueError) as exc:
            self.outcome.setText(S.PDIFF_CANNOT.format(error=" ".join(str(exc).split())))
            return None
        self.written = target
        self.copy_button.setVisible(True)
        self.outcome.setText(S.PDIFF_WROTE.format(name=target.name, folder=target.parent))
        return target

    def copy_path(self) -> str | None:
        """Put the path of the export on the clipboard. Returns it."""
        if self.written is None:
            return None
        text = str(self.written)
        QGuiApplication.clipboard().setText(text)
        self.store.message.emit(S.PATH_COPIED.format(path=text))
        return text

    def _show(self, line: str, lines: list[str] | None = None) -> None:
        self.export_button.setEnabled(self.found is not None)
        self.copy_button.setVisible(self.written is not None)
        self.outcome.setText(line)
        self.summary.setPlainText("\n".join(lines or []))
        self.summary.setVisible(bool(lines))
        self.summary.setEnabled(True)
        self.adjustSize()
