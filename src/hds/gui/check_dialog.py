# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The Check window (the design rules of the harness) and the window that waives a finding."""

from __future__ import annotations

import getpass
import time
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

from PySide6.QtCore import QCoreApplication, QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QFormLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
)
from shiboken6 import isValid

from hds.drc import FIRST_TARGETS, finding_groups, release_check, run_drc, waits_for_drawing
from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.commands import DocStore
from hds.gui.dialogs import (
    _KEY,
    Dialog,
    MessageBox,
    _button_row,
    _check_size,
    _fade,
    _keep_place,
    _Recheck,
    config_line,
    document_view,
    note_label,
    undo_keys,
)
from hds.gui.icons import icon
from hds.gui.theme import current_theme, mark
from hds.meta import Waiver
from hds.yaml_writer import HarnessDoc

# severity of a finding -> (icon, colour token); the word is in the row too, so colour is not the
# only carrier of the meaning
SEVERITY_ICONS = {
    "error": ("error", "status.critical"),
    "warning": ("warning", "status.caution"),
    "info": ("info", "status.standby"),
}


#: The least width of the Waive window, in average characters.
WAIVE_CHARS = 56


# ---- the rule check -----------------------------------------------------------------------------
class WaiveDialog(Dialog):
    """Asks the written reason for a waiver and who accepts it (both required). "Waive" adds it
    in one undo step, with the text of the finding and the day (`hds.drc.report.waiver_for`), so
    that the rule report shows "changed since waived" when the finding changes (D13)."""

    waived = Signal()

    def __init__(self, store: DocStore, finding: Any, parent: QWidget | None = None) -> None:
        super().__init__(S.WAIVE_TITLE, parent)
        self.store = store
        self.finding = finding
        self._done = False  # waived, or the typed reason was discarded on purpose
        self.rule_id = str(finding.rule_id)
        self.target = str(finding.target)
        # A target such as CONNECTOR:PIN is one long word; let the label break it after ":".
        shown = self.target.replace(":", ":\u200b")
        self.box.addWidget(note_label(S.WAIVE_TEXT.format(rule=self.rule_id, target=shown)))
        self.reason = QLineEdit()
        self.reason.setPlaceholderText(S.REASON_PLACEHOLDER)
        self.reason.setAccessibleName(S.REASON)
        self.box.addWidget(self.reason)
        self.by = QLineEdit(_login())
        self.by.setPlaceholderText(S.WAIVED_BY_PLACEHOLDER)
        self.by.setAccessibleName(S.WAIVED_BY)
        form = QFormLayout()
        form.addRow(S.WAIVED_BY, self.by)
        self.box.addLayout(form)
        self.error = note_label()
        self.box.addWidget(self.error)
        self.ok_button = QPushButton(S.WAIVE)
        mark(self.ok_button, "primary")
        cancel = QPushButton(S.CANCEL)
        self.ok_button.clicked.connect(self.submit)
        cancel.clicked.connect(self.reject)
        self.reason.returnPressed.connect(self.submit)
        self.by.returnPressed.connect(self.submit)
        self.box.addLayout(_button_row(self.ok_button, cancel))
        # wide enough for "Rule box-connector-shared on PCDU_J3." on one line and a reason a
        # person can read back (it was 282 px wide: VIS3-26)
        self.setMinimumWidth(self.fontMetrics().averageCharWidth() * WAIVE_CHARS)

    def present(self) -> None:
        super().present()
        self.reason.setFocus()  # type the reason at once; Enter waives

    @property
    def typed(self) -> bool:
        """A reason is typed and not yet waived (HF5-29)."""
        return bool(self.reason.text().strip()) and not self._done

    def ask_typed(self) -> str:
        """The reason is typed but not waived: "waive", "discard" or "cancel" (the default is
        Waive)."""
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(S.WAIVE_TYPED_TITLE)
        box.setText(S.WAIVE_TYPED_TEXT.format(rule=self.rule_id, target=self.target))
        waive = box.addButton(S.WAIVE, QMessageBox.ButtonRole.AcceptRole)
        discard = box.addButton(S.WAIVE_DISCARD, QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(waive)
        name_controls(box)
        box.exec()
        clicked = box.clickedButton()
        return "waive" if clicked is waive else "discard" if clicked is discard else "cancel"

    def may_close(self) -> bool:
        """True when the window can go: no reason is typed, it was waived now, or the person
        discards it (HF5-29: Esc, Cancel, Waive of another finding, closing the Workbench). The
        window shows itself for the question."""
        if not self.typed:
            return True
        self.present()
        answer = self.ask_typed()
        if answer == "waive":
            return self.submit()
        if answer == "discard":
            self._done = True  # the window closes without asking again
            return True
        return False

    def reject(self) -> None:
        """Esc and Cancel: ask first when a reason is typed (HF5-29)."""
        if not self.may_close():
            return
        super().reject()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 (Qt name)
        """The window's X: ask first when a reason is typed (HF5-29)."""
        if not self.may_close():
            event.ignore()
            return
        super().closeEvent(event)

    def submit(self) -> bool:
        reason = self.reason.text().strip()
        by = self.by.text().strip()
        if not reason:
            self.error.setText(S.REASON_MISSING)
            return False
        if not by:
            self.error.setText(S.BY_MISSING)
            return False
        # the record of `hds.drc.report.waiver_for` (that module is internal to hds.drc)
        f = self.finding
        waiver = Waiver(f.rule_id, f.target, reason, f.message, by, date.today().isoformat())
        # A waiver of the same rule and target that no longer applies (its finding changed) is
        # replaced: else it stays in "Waivers that no longer apply" for ever (UX-CHECK-07).
        old = [w for w in self.store.doc.meta.waivers if self.replaces(w)]

        def edit(doc: HarnessDoc) -> bool:
            doc.meta.waivers[:] = [w for w in doc.meta.waivers if w not in old]
            doc.meta.waivers.append(waiver)
            return True

        what = S.UNDO_WAIVE.format(rule=self.rule_id, target=self.target)
        if self.store.apply(what, edit) is None:
            return False
        done = S.WAIVED_REPLACED if old else S.WAIVED_DONE
        self.store.message.emit(done.format(rule=self.rule_id, target=self.target))
        self._done = True
        self.waived.emit()
        self.close()
        return True

    def replaces(self, w: Waiver) -> bool:
        """`w` is an older waiver of this finding whose text is not the one waived now."""
        target = self.target.removeprefix("config/")
        return (
            w.rule_id == self.rule_id
            and w.target.removeprefix("config/") == target
            and w.finding is not None
            and w.finding != self.finding.message
        )


def _login() -> str:
    """The login name of the person, as a first value of "Waived by" (they can change it)."""
    try:
        return getpass.getuser()
    except (OSError, KeyError, ImportError):
        return ""


def _fix_text(fix: str) -> str:
    return S.HOW_TO_FIX.format(fix=fix) if fix else ""


_TARGET = Qt.ItemDataRole.UserRole + 2  # the target that Show selects on the canvas
_WAIVERS = Qt.ItemDataRole.UserRole + 3  # index of the waivers that "Remove waiver" removes
# the keys of the groups of the Check window (not shown)
_G_FINDINGS, _G_WAIVED, _G_IGNORED, _G_CONFIG, _G_NOT_CHECKED, _G_NOTES = (
    "findings",
    "waived",
    "ignored",
    "config",
    "not_checked",
    "notes",
)


class _DrawRelay(QObject):
    done = Signal(object, object)  # the view, and the DotStopped of its drawing or None


class _DrawJob(QRunnable):
    """The drawing that the rule `pdf-text-size` needs (`hds.print_sheet.drawing_size`, Graphviz
    `dot`), in a worker thread: on a large harness, or with a `dot` that does not answer, it
    takes up to the time limit of `dot`, and Windows marks a window that does not answer for 5 s
    "Not responding" (CHKH-03). The drawing is kept in the process, so the rules that run after
    it in the window thread do not wait."""

    def __init__(self, relay: _DrawRelay, view: Any) -> None:
        super().__init__()
        self.relay, self.view = relay, view

    def run(self) -> None:
        from hds.adapter import RenderStopped
        from hds.print_sheet import drawing_size

        stopped = None
        try:
            try:
                drawing_size(self.view)
            except RenderStopped:  # once more by itself, as the command line does (R226)
                drawing_size(self.view)
        except RenderStopped as exc:
            stopped = exc.stopped
        except Exception:  # noqa: S110 - the rule says why when it runs in the window thread
            pass
        self.relay.done.emit(self.view, stopped)


class CheckDialog(Dialog):
    """Runs the ECSS rules (`hds.drc.run_drc`) on the document and lists the findings, the
    waived findings with their reason, the config files that block a release and the rules that
    are not checked. "Show" (or a double-click, or Enter) selects the target of the selected item
    on the canvas (`show_items`). After an edit the window checks again by itself and keeps the
    selected item (UX-CHECK-01). "Remove waiver" takes the waiver of a waived item away in one
    undo step (UX-CHECK-03)."""

    show_items = Signal(list)  # list[str] of selection ids

    def __init__(
        self,
        store: DocStore,
        config_dir: Callable[[], Path | None] = lambda: None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(S.CHECK_TITLE, parent)
        self.store = store
        self.config_dir = config_dir
        self.report: Any = None
        self.stale = False  # the harness changed after the check: the list is old
        self.checked = False  # the window has checked once (an edit then checks again)
        self.recheck = _Recheck(self, self.run)
        # the drawing for the rule on the printed text size, in a worker (CHKH-03)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._relay = _DrawRelay(self)
        self._relay.done.connect(self._drawn, Qt.ConnectionType.QueuedConnection)
        self.drawing = False  # the worker draws; the rules run when it is done
        self._again = False  # a check was asked for while it drew
        self._started = 0.0
        self._restore: Callable[[], None] = lambda: None
        self.config_line = note_label()
        self.box.addWidget(self.config_line)
        self.summary = note_label()
        self.box.addWidget(self.summary)
        self.release_line = note_label()  # the release check (`hds.drc.release`): stores nothing
        self.box.addWidget(self.release_line)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(list(S.CHECK_COLUMNS))
        self.tree.setAccessibleName(S.FINDINGS)
        self.tree.setRootIsDecorated(True)
        self.tree.setWordWrap(True)
        self.tree.itemSelectionChanged.connect(self._update_buttons)
        self.tree.itemActivated.connect(lambda *_: self.show_selected())  # double-click, Enter
        self._fade = _fade(self.tree)
        self.box.addWidget(self.tree, 1)
        self.resize(*_check_size(self))
        # the whole text of the selected item: the column cuts a long one before its point
        # (VIS3-21), and a tooltip is easy to miss
        self.detail = note_label()
        self.detail.setObjectName("check_detail")
        self.detail.setVisible(False)
        self.box.addWidget(self.detail)
        self.fix = note_label()  # how to fix the selected finding (the tool changes nothing)
        self.box.addWidget(self.fix)
        # the one main action of the window, its icon in the text colour of the blue button
        # (VIS10-05)
        self.run_button = QPushButton(icon("check", "accent.text"), S.CHECK_AGAIN)
        mark(self.run_button, "primary")
        self.show_button = QPushButton(S.SHOW)
        self.show_button.setToolTip(S.SHOW_FINDING_TIP)
        self.waive_button = QPushButton(S.WAIVE_MORE)
        self.unwaive_button = QPushButton(S.REMOVE_WAIVER)
        self.unwaive_button.setToolTip(S.REMOVE_WAIVER_TIP)
        close = QPushButton(S.CLOSE)
        self.run_button.clicked.connect(lambda _checked=False: self.run())
        self.show_button.clicked.connect(self.show_selected)
        self.waive_button.clicked.connect(self.waive_selected)
        self.unwaive_button.clicked.connect(self.remove_waiver)
        close.clicked.connect(self.close)
        buttons = (self.run_button, self.show_button, self.waive_button, self.unwaive_button)
        for b in (*buttons, close):
            b.setAutoDefault(False)  # Enter in the list shows the item; it presses no button
        self.box.addLayout(_button_row(*buttons, close))
        # Undo and Redo of the harness work here too: a waiver taken back, an edit of the canvas
        undo_keys(self, store.undo_stack.undo, store.undo_stack.redo)
        self.waive_dialog: WaiveDialog | None = None
        self._findings: list[Any] = []  # the items that can be waived: findings, config blockers
        self._waivers: list[list[Waiver]] = []
        store.changed.connect(self._stale)
        self._update_buttons()

    def present(self) -> None:
        self.run()
        super().present()
        self.tree.setFocus()  # the arrow keys move in the list, Enter shows the item

    def config_changed(self) -> None:
        """The types, a team standard or a config file that the rules read changed (CHK-A01):
        the findings are old as after an edit; grey them and check again."""
        self._stale()

    def _stale(self) -> None:
        """The harness changed: the findings are old. Grey them; Show and Waive are off until
        the next check, which runs by itself soon unless the last one was slow."""
        if self.checked:
            self._release(None)
            self.stale = True
            self.tree.setEnabled(False)
            self._fade.setEnabled(True)  # grey: the theme sets the text colour of the items
            self._update_buttons()
            soon = self.recheck.start()
            self.summary.setText(S.CHECK_RUNNING if soon else self.recheck.stale_text())

    def run(self) -> Any:
        """Run the rules. Returns the report, or None when the check cannot run or goes on in the
        background: when the rule on the printed text size needs a drawing that is not made
        yet, a worker draws it first and the list comes when it is done (CHKH-03; `wait` blocks
        until then). The selected item and the scroll position stay."""
        if self.drawing:  # once the drawing is done, the check runs again on the harness now
            self._again = True
            return None
        self._restore = _keep_place(self.tree)
        report = self.recheck.timed(self._run)
        if not self.drawing:
            self._restore()
        return report

    def wait(self) -> None:
        """Block until a drawing of the worker is done and the list is shown (tests)."""
        while True:
            self._pool.waitForDone()
            QCoreApplication.sendPostedEvents(self._relay)
            QCoreApplication.processEvents()
            if not self.drawing:
                return

    def _draw(self, view: Any) -> None:
        """Draw the harness for the rule on the printed text size in the worker (CHKH-03)."""
        self.drawing = True
        self._again = False
        self._started = time.perf_counter()
        # Check again stays on: greyed, it would hand the focus to Close, and a second Space
        # would close the window (A11Y3-08); pressed now, it checks again after the drawing
        self.summary.setText(S.CHECK_DRAWING)
        self._pool.start(_DrawJob(self._relay, view))

    def _drawn(self, view: Any, stopped: Any) -> None:
        """The drawing is done (or `stopped`): run the rules in the window thread, which now
        draw nothing, unless the harness changed meanwhile."""
        from hds.adapter import HarnessError
        from hds.config import ConfigError
        from hds.print_sheet import drawing_stopped, one_wait_per_drawing

        self.drawing = False
        if self._again:  # asked again while it drew: check the harness as it is now
            self._again = False
            self.run()
            return
        if self.stale:  # changed and not checked again by itself (a slow check): stays old
            return
        try:
            with one_wait_per_drawing():  # a stopped drawing is not waited for again
                if stopped is not None:
                    drawing_stopped(view, stopped)
                report = run_drc(view)
        except (HarnessError, ConfigError, OSError) as exc:
            self.summary.setText(S.CHECK_CANNOT_RUN.format(error=exc))
            return
        self.recheck.seconds = time.perf_counter() - self._started
        self._show_report(view, report)
        self._restore()

    def _run(self) -> Any:
        from hds.adapter import HarnessError
        from hds.config import ConfigError

        self.checked = True
        self.tree.clear()
        self.tree.setEnabled(True)
        self._fade.setEnabled(False)
        self.stale = False
        self._findings = []
        self._waivers = []
        self.report = None
        self._release(None)
        self._update_buttons()
        doc = self.store.doc
        saved = self.store.path is not None
        line = config_line(self.config_dir(), doc.meta.harness.kind, saved, self.store.path)
        self.config_line.setText(line)
        try:
            view = document_view(self.store, self.config_dir())
            if waits_for_drawing(view):  # Graphviz in the worker, not here (CHKH-03)
                self._draw(view)
                return None
            report = run_drc(view)
        except (HarnessError, ConfigError, OSError) as exc:
            self.summary.setText(S.CHECK_CANNOT_RUN.format(error=exc))
            return None
        return self._show_report(view, report)

    def _show_report(self, view: Any, report: Any) -> Any:
        """Show the `report` of `view` and its release check."""
        self.report = report
        rc = release_check(view, report)
        self._fill(report, rc)
        self._release(rc)
        return report

    def _release(self, rc: Any) -> None:
        """The line of the release check: the blockers by kind; its tooltip lists each one.
        Empty without a check (none yet, an old one, or one that cannot run)."""
        if rc is None:
            self.release_line.setText("")
            self.release_line.setToolTip("")
            return
        warned = list(getattr(rc, "warnings", []))  # block nothing (review entry 1, 6.38.0)
        if rc.ready:
            self.release_line.setText(S.RELEASE_NONE)
            self.release_line.setToolTip("\n".join([S.RELEASE_TIP, *warned]))
            return
        counts: dict[str, int] = {}
        for b in rc.blockers:
            kind = "error" if b.severity == "error" else b.rule_id
            counts[kind] = counts.get(kind, 0) + 1
        kinds = ", ".join(
            S.RELEASE_KIND.format(kind=S.RELEASE_KINDS.get(k, k), n=n) for k, n in counts.items()
        )
        self.release_line.setText(S.RELEASE_NOT_READY.format(kinds=kinds))
        self.release_line.setToolTip(
            "\n".join([S.RELEASE_TIP, *(b.line() for b in rc.blockers), *warned])
        )

    def _group(self, text: str, key: str) -> QTreeWidgetItem:
        item = QTreeWidgetItem(self.tree, [text])
        item.setFirstColumnSpanned(True)
        item.setExpanded(True)
        item.setFont(0, current_theme().font(weight=600))
        item.setData(0, _KEY, key)
        return item

    def _item(
        self, group: QTreeWidgetItem, texts: list[str], target: str, waivers: list[Waiver]
    ) -> QTreeWidgetItem:
        item = QTreeWidgetItem(group, texts)
        # one sentence for a screen reader instead of three loose cells (A11Y-19)
        rule, where, text = (texts + ["", "", ""])[:3]
        what = (rule + (S.CHECK_ROW_ON.format(target=where) if where else "")).strip()
        spoken = S.CHECK_ROW_SPOKEN.format(group=group.text(0), what=what, text=text)
        item.setData(0, Qt.ItemDataRole.AccessibleTextRole, spoken)
        item.setData(0, _KEY, (group.data(0, _KEY), texts[0], texts[1]))
        item.setData(0, _TARGET, target)
        if waivers:
            item.setData(0, _WAIVERS, len(self._waivers))
            self._waivers.append(waivers)
        return item

    def _fill(self, report: Any, rc: Any = None) -> None:
        findings = list(report.findings)
        waived = list(report.waived)
        not_checked = list(report.not_checked)
        errors = sum(1 for f in findings if f.severity == "error")
        self.summary.setText(
            S.CHECK_SUMMARY.format(
                errors=errors,
                warnings=len(findings) - errors,
                waived=len(waived),
                not_checked=len(not_checked),
            )
        )
        self._fill_findings(report)
        self._fill_waived(waived, list(rc.cleared) if rc is not None else [])
        ignored = list(getattr(report, "ignored_waivers", []))
        ignored += list(rc.ignored_waivers) if rc is not None else []
        self._fill_ignored(ignored)
        config = [b for b in rc.blockers if b.severity == "config"] if rc is not None else []
        self._fill_config(config)
        self._fill_not_checked(not_checked)
        self._fill_notes(list(getattr(report, "notes", [])))
        self._fit_columns()
        self._update_buttons()

    def _fill_findings(self, report: Any) -> None:
        """The group of open findings; each one can be waived (a warning). The errors come
        first, then the design rules, then the review of the plan data; the warnings of one rule
        and part or connector that the text report folds into one line are one row here, closed,
        that opens to each finding (R104 TPL-06)."""
        findings = list(report.findings)
        group = self._group(S.GROUP_FINDINGS.format(n=len(findings)), _G_FINDINGS)
        # a report of the rules has its groups; any other list of findings gets them here
        for g in finding_groups(findings, tuple(getattr(report, "review_rules", ()))):
            parent = self._rule_group(group, g) if g.folded else group
            for f in g.findings:
                self._finding_item(parent, f, folded=g.folded)

    def _rule_group(self, group: QTreeWidgetItem, g: Any) -> QTreeWidgetItem:
        """The row of a folded group: the rule, the part or connector, the count and the first
        targets. Show selects all its targets on the canvas; it cannot be waived (each waiver
        records the one finding a person read)."""
        from hds.drc import rule

        rule_text = S.FINDING_RULE.format(severity=g.severity, rule=g.rule_id)
        shown = g.targets[:FIRST_TARGETS]
        more = len(g.targets) - len(shown)
        targets = ", ".join(shown) + (S.RULE_GROUP_MORE.format(n=more) if more else "")
        text = S.RULE_GROUP_TEXT.format(
            n=len(g.findings), title=rule(g.rule_id).title, targets=targets
        )
        key = "+".join(g.targets)
        item = QTreeWidgetItem(group, [rule_text, g.group, text])
        spoken = S.CHECK_ROW_SPOKEN.format(group=group.text(0), what=rule_text, text=text)
        item.setData(0, Qt.ItemDataRole.AccessibleTextRole, spoken)  # A11Y-19
        item.setData(0, _KEY, (_G_FINDINGS, g.severity, g.rule_id, g.group))
        item.setData(0, _TARGET, key)
        item.setIcon(0, icon(*SEVERITY_ICONS.get(g.severity, SEVERITY_ICONS["info"])))
        item.setToolTip(2, "\n".join((text, S.RULE_GROUP_TIP)))
        item.setExpanded(False)
        return item

    def _finding_item(self, parent: QTreeWidgetItem, f: Any, folded: bool = False) -> None:
        """One open finding. In a folded group the row shows only its target and text: the
        rule is in the group row (the indented rule names were cut to "warning: part-…":
        VIS4-21); it stays in the tooltip of the row."""
        rule = S.FINDING_RULE.format(severity=f.severity, rule=f.rule_id)
        item = self._item(parent, ["" if folded else rule, f.target, f.message], f.target, [])
        if folded:
            item.setToolTip(0, rule)
        item.setIcon(0, icon(*SEVERITY_ICONS.get(f.severity, SEVERITY_ICONS["info"])))
        tip = (f.message, f.requirement, _fix_text(getattr(f, "fix", "")))
        item.setToolTip(2, "\n".join(x for x in tip if x))
        item.setData(0, Qt.ItemDataRole.UserRole, len(self._findings))
        self._findings.append(f)

    def _fill_waived(self, waived: list[Any], cleared: list[Any]) -> None:
        """The group of waived findings and of config blockers that a waiver cleared."""
        waivers = list(self.store.doc.meta.waivers)
        config_cleared = [b for b in cleared if b.severity == "config"]
        group = self._group(S.GROUP_WAIVED.format(n=len(waived) + len(config_cleared)), _G_WAIVED)
        for f in waived:
            mine = [
                w
                for w in waivers
                if (w.rule_id, w.target) == (f.rule_id, f.target)
                and (w.finding is None or w.finding == f.message)
            ]
            text = _waived_text(f, mine[0] if mine else None)
            item = self._item(group, [f.rule_id, f.target, text], f.target, mine)
            item.setIcon(0, icon("pass", "status.normal"))
            item.setToolTip(2, "\n".join(x for x in (f.message, text) if x))
        for b in config_cleared:
            short = b.target.removeprefix("config/")
            mine = [
                w
                for w in waivers
                if w.rule_id == b.rule_id
                and w.target in (b.target, short)
                and (w.finding is None or w.finding == b.message)
            ]
            text = S.WAIVED_REASON.format(reason=b.reason or "")
            item = self._item(group, [b.rule_id, b.target, text], "", mine)
            item.setIcon(0, icon("pass", "status.normal"))
            item.setToolTip(2, f"{b.message}\n{text}")

    def _fill_ignored(self, ignored: list[Any]) -> None:
        """The group of waivers that no longer apply (they match nothing, are on an error, or
        their finding changed); none without such a waiver."""
        if not ignored:
            return
        group = self._group(S.GROUP_NO_LONGER.format(n=len(ignored)), _G_IGNORED)
        for iw in ignored:
            w = iw.waiver
            item = self._item(group, [w.rule_id, w.target, iw.why], w.target, [w])
            item.setIcon(0, icon("warning", "status.caution"))
            item.setToolTip(2, f"{iw.why}\n{S.WAIVED_REASON.format(reason=w.reason)}")

    def _fill_config(self, config: list[Any]) -> None:
        """The group of config blockers (a placeholder or missing config file); they are waived
        here, as `drc --release` reads them. None without such a blocker."""
        if not config:
            return
        group = self._group(S.GROUP_CONFIG_BLOCKERS.format(n=len(config)), _G_CONFIG)
        for b in config:
            item = self._item(group, [b.rule_id, b.target, b.message], "", [])
            item.setIcon(0, icon("warning", "status.caution"))
            item.setToolTip(2, f"{b.message}\n{S.CONFIG_BLOCKER_TIP}")
            item.setData(0, Qt.ItemDataRole.UserRole, len(self._findings))
            self._findings.append(b)

    def _fill_not_checked(self, not_checked: list[Any]) -> None:
        group = self._group(S.GROUP_NOT_CHECKED.format(n=len(not_checked)), _G_NOT_CHECKED)
        for n in not_checked:
            item = self._item(group, [n.rule_id, "", n.reason], "", [])
            item.setIcon(0, icon("not-checked", "state.notchecked"))
            item.setToolTip(2, f"{n.reason}\n{n.requirement}")

    def _fill_notes(self, notes: list[Any]) -> None:
        """The group of notes on how a rule judged (VAL1-04: the drop over the return wire is
        not added); none without such a note. A note is no finding and no value that is
        missing: nothing to waive or fill in."""
        if not notes:
            return
        group = self._group(S.GROUP_NOTES.format(n=len(notes)), _G_NOTES)
        for note in notes:
            item = self._item(group, [note.rule_id, "", note.text], "", [])
            item.setToolTip(2, f"{note.text}\n{note.requirement}".strip())

    def _fit_columns(self) -> None:
        """The Rule and Target columns as wide as their texts (up to a half and a quarter of
        the window); the Text column takes the rest."""
        width = max(self.width(), self.tree.viewport().width())
        for column, share in ((0, 2), (1, 4)):
            self.tree.resizeColumnToContents(column)
            most = max(120, width // share)
            if self.tree.columnWidth(column) > most:
                self.tree.setColumnWidth(column, most)

    def _selected_item(self) -> QTreeWidgetItem | None:
        items = [] if self.stale else self.tree.selectedItems()
        return items[0] if len(items) == 1 else None

    def selected_finding(self) -> Any:
        """The selected open finding or config blocker (the items that can be waived)."""
        item = self._selected_item()
        index = item.data(0, Qt.ItemDataRole.UserRole) if item is not None else None
        return self._findings[index] if isinstance(index, int) else None

    def selected_waivers(self) -> list[Waiver]:
        """The waivers of the selected waived item (or of a waiver that no longer applies)."""
        item = self._selected_item()
        index = item.data(0, _WAIVERS) if item is not None else None
        return list(self._waivers[index]) if isinstance(index, int) else []

    def _selected_target(self) -> str:
        item = self._selected_item()
        target = item.data(0, _TARGET) if item is not None else None
        return str(target) if target else ""

    def _update_buttons(self) -> None:
        f = self.selected_finding()
        self.waive_button.setEnabled(f is not None and f.severity in ("warning", "config"))
        self.show_button.setEnabled(bool(self._target_ids(self._selected_target())))
        self.unwaive_button.setEnabled(bool(self.selected_waivers()))
        fix = getattr(f, "fix", "") if f is not None else ""
        self.fix.setText(_fix_text(fix) if fix else S.SELECT_A_FINDING)
        item = self._selected_item()
        whole = item.text(2) if item is not None else ""
        self.detail.setText(whole)
        self.detail.setVisible(bool(whole))

    def _target_ids(self, target: str) -> list[str]:
        from hds.gui.lookup import target_items

        return target_items(self.store.doc, target) if target else []

    def targets_of(self, finding: Any) -> list[str]:
        return self._target_ids(str(getattr(finding, "target", "")))

    def show_selected(self) -> list[str]:
        """Select the target of the selected item on the canvas. Returns the selection ids."""
        ids = self._target_ids(self._selected_target())
        if not ids:
            if self._selected_item() is not None:
                self.fix.setText(S.TARGET_NOT_ON_CANVAS)
            return []
        self.show_items.emit(ids)
        return ids

    def waive_selected(self) -> WaiveDialog | None:
        """Waive the selected warning (or config blocker). One at a time on purpose: each waiver
        records the text of the one finding that a person read and accepted (UX-CHECK-05)."""
        f = self.selected_finding()
        if f is None or f.severity not in ("warning", "config"):
            return None
        if self.waive_dialog is not None:
            if not self.waive_dialog.may_close():  # its typed reason stays (HF5-29)
                return self.waive_dialog
            self.waive_dialog.close()
            self.waive_dialog.deleteLater()
        self.waive_dialog = WaiveDialog(self.store, f, self)
        self.waive_dialog.waived.connect(self.run)
        self.waive_dialog.finished.connect(self._back)  # Waive or Cancel: back to the list
        self.waive_dialog.present()
        return self.waive_dialog

    def confirm_waiver(self) -> bool:
        """True when the Workbench can close: the waive window has no typed reason, it was
        waived now, or the person discards it (HF5-29)."""
        w = self.waive_dialog
        return w is None or not isValid(w) or not w.isVisible() or w.may_close()

    def _back(self, *_: object) -> None:
        self.activateWindow()
        self.tree.setFocus()

    def remove_waiver(self) -> bool:
        """Remove the waiver(s) of the selected item from the sidecar in one undo step; the
        finding is open again. Edit > Undo (or Ctrl+Z here) brings the waiver back."""
        gone = self.selected_waivers()
        if not gone:
            return False
        rule, target = gone[0].rule_id, gone[0].target

        def edit(doc: HarnessDoc) -> bool:
            doc.meta.waivers[:] = [w for w in doc.meta.waivers if w not in gone]
            return True

        if self.store.apply(S.UNDO_REMOVE_WAIVER.format(rule=rule, target=target), edit) is None:
            return False
        self.store.message.emit(S.REMOVED_WAIVER.format(rule=rule, target=target))
        self.run()
        return True


def _waived_text(f: Any, w0: Waiver | None) -> str:
    """The text of a waived finding: its reason, who waived it and when (from the finding, else
    from its first waiver in the sidecar)."""
    reason = getattr(f, "waiver_reason", None) or (w0.reason if w0 else "")
    by = getattr(f, "waived_by", None) or (w0.waived_by if w0 else None)
    on = getattr(f, "waived_on", None) or (w0.waived_on if w0 else None)
    if by or on:
        return S.WAIVED_RECORD.format(reason=reason, by=by or "?", on=on or "?")
    return S.WAIVED_REASON.format(reason=reason)
