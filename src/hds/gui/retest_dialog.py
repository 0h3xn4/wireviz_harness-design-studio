# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The window File > Retest list… (roadmap R168): which tests to repeat after a change, from the
filled-in plan of the harness against the harness in the editor (`hds.ods.retest`)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtGui import QGuiApplication, QTextBlockFormat, QTextCursor
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QTextEdit,
    QWidget,
)

from hds.gui import strings as S
from hds.gui.a11y import field_help, tab_readable
from hds.gui.commands import DocStore
from hds.gui.dialogs import Dialog, _button_row, note_label
from hds.gui.icons import icon
from hds.gui.theme import mark

SUMMARY_LINES = 12  # the height of the list, in lines; it scrolls past them
SUMMARY_CHARS = 90  # its width, in characters
HANG_CHARS = 4  # the indent of the wrapped lines of a test in the list (VIS8-05)


def _summary(found: Any) -> list[str]:
    """The lines of the list under the counts: each new, changed and gone test, then the notes."""
    return [line.strip() for line in found.lines()[1:]]


class RetestDialog(Dialog):
    """File > Retest list…: the plan that people filled in (by default the plan of the last
    export, or the copy that an export kept when it replaced it), the new, changed, gone and
    unchanged tests of the harness against it, and **Write retest list** for the `.ods` file
    `<stem>.retest-<date>.ods` next to the plan. One window, no steps. It reads the plan and the
    harness in the editor (with its unsaved changes) and writes only the new list: nothing is
    carried over (decision D2)."""

    def __init__(
        self, store: DocStore, view: Callable[[], Any], parent: QWidget | None = None
    ) -> None:
        super().__init__(S.RETEST_TITLE, parent)
        self.store = store
        self.view = view  # the view of the harness in the editor (`document_view`)
        self.found: Any = None  # the last `hds.ods.Retest`
        self.written: Path | None = None
        self._filled_for: Path | None = None
        self.box.addWidget(note_label(S.RETEST_TEXT))  # one sentence; the rest is on the field
        # the field and Choose in a box of their own (no frame): NVDA reads every line of a
        # dialog that is no field label as its dialog text, again on some Tab moves, but leaves
        # out a line right after such a box, so the outcome line is not read again and again
        # (A11Y-84, as A11YWIN-09); it is a Tab stop of its own instead
        plan_row = QWidget()
        row = QHBoxLayout(plan_row)
        row.setContentsMargins(0, 0, 0, 0)
        self.plan = QLineEdit()
        self.plan.setPlaceholderText(S.RETEST_PLAN_HINT)
        self.plan.setAccessibleName(S.RETEST_PLAN)
        self.plan.setMinimumWidth(self.plan.fontMetrics().averageCharWidth() * 50)
        field_help(self.plan, S.RETEST_PLAN_HELP)
        self.plan.editingFinished.connect(self.compare)
        self.choose = QPushButton(icon("open"), S.CHOOSE)
        self.choose.setAccessibleDescription(S.RETEST_PLAN)
        self.choose.setAutoDefault(False)
        self.choose.clicked.connect(self.choose_plan)
        row.addWidget(self.plan, 1)
        row.addWidget(self.choose)
        self.box.addWidget(plan_row)
        self.outcome = tab_readable(note_label())
        self.box.addWidget(self.outcome)
        # a QTextEdit, not a plain one: a wrapped line of a test hangs under its text, not
        # under its state word (VIS8-05)
        self.summary = QTextEdit()
        self.summary.setReadOnly(True)
        self.summary.setAcceptRichText(False)
        self.summary.setAccessibleName(S.RETEST_SUMMARY)
        self.summary.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        metrics = self.summary.fontMetrics()
        self.summary.setMinimumWidth(metrics.averageCharWidth() * SUMMARY_CHARS)
        self.summary.setFixedHeight(metrics.lineSpacing() * SUMMARY_LINES)
        self.summary.setVisible(False)
        self.box.addWidget(self.summary)
        self.write_button = QPushButton(S.RETEST_WRITE)
        mark(self.write_button, "primary")
        self.write_button.clicked.connect(lambda _checked=False: self.write())
        self.copy_button = QPushButton(S.COPY_PATH)  # rule 6: a path goes on the clipboard
        self.copy_button.setVisible(False)
        self.copy_button.clicked.connect(self.copy_path)
        close = QPushButton(S.CLOSE)
        close.clicked.connect(self.close)
        self.box.addLayout(_button_row(self.copy_button, self.write_button, close))

    def present(self) -> None:
        """Fill in the default plan of the open harness (a plan typed for another harness is
        replaced), compare, and show."""
        path = self.store.path
        if path != self._filled_for:
            self.plan.setText(str(self._default_plan() or ""))
            self._filled_for = path
        self.compare()
        super().present()

    def _default_plan(self) -> Path | None:
        from hds.ods import default_plan

        path = self.store.path
        if path is None:
            return None
        try:
            plan, _ = default_plan(self.view(), path.parent)
        except Exception:  # the harness cannot be read: compare() says why
            return None
        return plan

    def choose_plan(self) -> None:
        start = self.plan.text().strip() or (
            str(self.store.path.parent) if self.store.path is not None else ""
        )
        name, _ = QFileDialog.getOpenFileName(self, S.RETEST_PLAN, start, S.RETEST_FILTER)
        if name:
            self.plan.setText(name)
            self.compare()

    def compare(self) -> object:
        """Compare the harness in the editor with the plan of the field; show the counts and the
        tests. Returns the `Retest`, or None when it cannot be made (the reason is shown)."""
        from hds.ods import outputs_folder, read_retest

        self.found = None
        self.written = None
        text = self.plan.text().strip()
        if self.store.path is None:
            self._show(S.RETEST_NO_FILE)
            return None
        if not text:
            self._show(S.RETEST_NO_PLAN)
            return None
        plan = Path(text)
        try:
            view = self.view()
            found = read_retest(view, plan, outputs_folder(self.store.path.parent, view.name))
        except Exception as exc:  # the plan (OSError, OdsError) or the harness cannot be read
            self._show(S.RETEST_CANNOT.format(error=" ".join(str(exc).split())))
            return None
        self.found = found
        line = S.RETEST_COUNTS.format(plan=plan.name, counts=found.counts_text())
        if not found.to_repeat:
            line += " " + S.RETEST_NONE
        self._show(line, _summary(found))
        return found

    def write(self) -> Path | None:
        """Write the retest list next to the plan (a new file each time). Returns its path."""
        from hds.ods import retest_name, write_retest

        if self.found is None and self.compare() is None:
            return None
        found = self.found
        out = retest_name(found.plan, found.harness)
        try:
            write_retest(found, out)
        except (OSError, ValueError) as exc:
            self._show(S.RETEST_CANNOT.format(error=" ".join(str(exc).split())), _summary(found))
            return None
        self.written = out
        self._show(
            S.RETEST_WROTE.format(name=out.name, folder=out.parent, counts=found.counts_text()),
            _summary(found),
        )
        return out

    def copy_path(self) -> str | None:
        """Put the path of the written list on the clipboard. Returns it."""
        if self.written is None:
            return None
        text = str(self.written)
        QGuiApplication.clipboard().setText(text)
        self.store.message.emit(S.PATH_COPIED.format(path=text))
        return text

    def _show(self, line: str, lines: list[str] | None = None) -> None:
        self.write_button.setEnabled(self.found is not None)
        self.copy_button.setVisible(self.written is not None)
        self.outcome.setText(line)
        self.summary.setPlainText("\n".join(lines or []))
        hang = self.summary.fontMetrics().averageCharWidth() * HANG_CHARS
        hanging = QTextBlockFormat()
        hanging.setLeftMargin(hang)
        hanging.setTextIndent(-hang)
        cursor = QTextCursor(self.summary.document())
        cursor.select(QTextCursor.SelectionType.Document)
        cursor.mergeBlockFormat(hanging)
        self.summary.setVisible(bool(lines))
        self.adjustSize()
