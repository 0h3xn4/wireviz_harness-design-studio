# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Edit > Rename signal… (roadmap R179): rename a signal in every harness of the project folder.

The person types (or takes from the selected pin or wire) the old name and the new one, and
**List places** (or Enter in a field) lists every pin label and wire label of the project that is
the old name, case and all, per harness (`hds.signal_rename.plan_rename`); the case twins, which
are not changed; and what else names the signal (config files, library entries, sidecar
functions), which a person changes there. Nothing is written before **Rename**, and Rename is
greyed while the names typed are not those of the list, or while the rename cannot go ahead (the
new name is a signal already of a harness that holds the old one, a file cannot be written).

Rename reads the project again: when the list would differ, it shows the new list and writes
nothing. Else every other harness that changes is written as one step (`write_rename`: all files
or none, each with its `.bak`), then the open harness changes in the Workbench in one undo step
(saved when it was saved before, else left unsaved).

Human factors: one harness of a chain missed, or a case twin (`Vbat`) taken by a
search-and-replace, leaves a chain with two names, and the bench probes the wrong pin list. The
list first, the twins shown and not changed, and a stop at a name clash keep one name per
signal. A new name that is already a signal of another harness is named in the outcome and the
list (CHKG-01). Ctrl+Z takes back only the open harness: the outcome and the undo step say so,
and how to take the whole rename back (CHKG-02).

A big project (R-PERF-31 to R-PERF-33): the list and the rename read every harness, about 11 s
on 150 harnesses of which 30 change. Both run in a worker thread, as the project diff does
(PERF-02), with a progress line ("Reading harness 12 of 150…") that is not said aloud; the
window stays responsive, and List places and Rename are greyed while one runs. The open harness
changes in the window's thread, at the end. Human factors: a window that does not answer for
seconds is taken for hung and closed, and the rename is half seen; a closed window still ends
the rename, and the status bar says the outcome. When the open harness is closed, or another
one opened, while the rename runs (CHKH-01), the harness that was open at the start is renamed
in its file at the end (read again, with its `.bak`), or named as keeping the old name when its
file changed meanwhile: else a chain keeps two names while the outcome says one.

Screen readers (A11Y-90, A11Y-92): the intro is one sentence, the rest is on the fields. The
folder line, the outcome and the list each come right after a frameless box, so NVDA leaves
them out of the dialog text it reads again on some Tab moves (P-W5); each is a Tab stop of its
own, in the order of the screen."""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtWidgets import (
    QApplication,
    QFormLayout,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from hds.files import PairError, autosave_paths, files_message
from hds.gui import strings as S
from hds.gui.a11y import field_help, has_focus_in, tab_readable
from hds.gui.commands import DocStore
from hds.gui.dialogs import Dialog, NoteLabel, _button_row, note_label
from hds.gui.theme import mark
from hds.meta import meta_path_for
from hds.ods import with_filled_plan
from hds.signal_rename import (
    RenameError,
    RenamePlan,
    apply_rename,
    labels,
    plan_rename,
    write_rename,
)
from hds.yaml_writer import HarnessDoc

PLACES_LINES = 14  # the height of the list, in lines; it scrolls past them
PLACES_CHARS = 90  # its width, in characters
NAMES_SHOWN = 4  # the other harnesses named in the undo step; then "…"
# the parts of a run, the keys of S.SIGREN_STEPS: the harnesses read, the plans, the write
STEP_READ, STEP_PLANS, STEP_WRITE = "read", "plans", "write"


def _box(*widgets: QWidget) -> QWidget:
    """A frameless box around `widgets` (none: an empty gap): NVDA leaves out of the dialog
    text the line right after such a box (P-W5, A11Y-90)."""
    box = QWidget()
    layout = QVBoxLayout(box)
    layout.setContentsMargins(0, 0, 0, 0)
    for w in widgets:
        layout.addWidget(w)
    return box


def plan_lines(plan: RenamePlan) -> list[str]:
    """The list of the window: per harness its places, then the case twins, the harnesses with a
    filled-in plan (CHKG-03), what else names the signal, and the harnesses that cannot be
    read."""
    lines: list[str] = []
    for change in plan.changes:
        head = S.SIGREN_HARNESS if change.writable else S.SIGREN_HARNESS_LEFT
        if change.writable and not change.in_place:
            head = S.SIGREN_HARNESS_LAYOUT
        lines.append(head.format(name=change.harness))
        lines += [f"    {p.change(plan.new)}" for p in change.places]
        if change.refused:
            lines.append(f"    {change.refused}")
    for title, places in (
        (S.SIGREN_JOINED, plan.joined),
        (S.SIGREN_TWINS_BESIDE, plan.twins_beside()),
        (S.SIGREN_TWINS, plan.twins_apart()),
    ):
        if places:
            lines.append(title)
            lines += [f"    {p.full()}" for p in places]
    planned = with_filled_plan(plan.folder, [c.path.stem for c in plan.changes])
    if planned:  # their retest lists these tests as renamed, not to repeat (CHKG-03)
        lines.append(S.SIGREN_PLANS.format(names=", ".join(planned)))
    if plan.also:
        lines.append(S.SIGREN_ALSO)
        lines += [f"    {line}" for line in plan.also]
    if plan.problems:
        lines.append(S.SIGREN_UNREAD)
        lines += [f"    {path.name}: {why}" for path, why in plan.problems]
    return lines


@dataclass
class _Outcome:
    """What a worker made: the plan and its list, whether the files were written, and what
    stopped it (`stage` "plan" or "write"). `skip`: the harnesses it left to the window thread
    (the one open at the start, CHKH-01)."""

    plan: RenamePlan | None = None
    lines: list[str] | None = None
    written: bool = False
    error: Exception | None = None
    stage: str = "plan"
    skip: Collection[str] = ()


class _RenameRelay(QObject):
    done = Signal(object)  # the _Outcome
    step = Signal(str, int, int)  # the part read now (SIGREN_STEPS), harness k of n


@dataclass
class _Ask:
    """One run of the worker: the names and the folder, the open harness as a copy (`docs`),
    and for a rename the list shown and its folder (`shown` None: list only)."""

    folder: Path
    old: str
    new: str
    docs: Mapping[str, HarnessDoc]
    writable: Mapping[str, bool]
    shown: list[str] | None = None
    listed: Path | None = None
    skip: Collection[str] = ()


class _RenameJob(QRunnable):
    """`plan_rename` and its list, and for a rename `write_rename` when the list is still the
    one shown, in a worker thread (R-PERF-31): the window answers while the harnesses are read."""

    def __init__(self, relay: _RenameRelay, ask: _Ask) -> None:
        super().__init__()
        self.relay, self.ask = relay, ask

    def run(self) -> None:
        ask, out = self.ask, _Outcome(skip=self.ask.skip)
        try:
            out.plan = plan_rename(
                ask.folder,
                ask.old,
                ask.new,
                ask.docs,
                ask.writable,
                lambda k, n: self.relay.step.emit(STEP_READ, k, n),
            )
            self.relay.step.emit(STEP_PLANS, 0, 0)
            out.lines = plan_lines(out.plan)
            plan = out.plan
            same = out.lines == ask.shown and plan.folder == ask.listed
            if ask.shown is not None and same and not plan.blocked():
                out.stage = "write"
                write_rename(plan, ask.skip, lambda k, n: self.relay.step.emit(STEP_WRITE, k, n))
                out.written = True
        except Exception as exc:  # shown in the window, as the project diff does
            out.error = exc
        self.relay.done.emit(out)


class SignalRenameDialog(Dialog):
    """Edit > Rename signal…: the old and the new name, the list of places, and Rename."""

    renamed = Signal()  # harness files of the project were written
    told = Signal(str)  # the outcome of a rename that ended after the window was closed

    def __init__(
        self,
        store: DocStore,
        folder: Callable[[], Path | None],
        parent: QWidget | None = None,
        save: Callable[[], object] | None = None,
    ) -> None:
        super().__init__(S.SIGREN_TITLE, parent)
        self.store = store
        self.folder = folder
        self.save = save or store.save
        self.plan: RenamePlan | None = None
        self._result: object = None  # what the last run gave: the plan, or True when renamed
        self._mode = ""  # "list" or "rename" while a worker runs
        self._back: QWidget | None = None  # the greyed button the run was started from
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._relay = _RenameRelay(self)
        self._relay.done.connect(self._done, Qt.ConnectionType.QueuedConnection)
        self._relay.step.connect(self._step, Qt.ConnectionType.QueuedConnection)
        # the one header (VIS10-04), a box of its own: one sentence (A11Y-90)
        self.add_header(S.SIGREN_TEXT)
        self.folder_label = tab_readable(note_label())  # after a box: not read again (A11Y-90)
        self.box.addWidget(self.folder_label)
        fields = QWidget()  # the outcome comes right after this box (A11Y-90)
        form = QFormLayout(fields)
        form.setContentsMargins(0, 0, 0, 0)
        self.old = QLineEdit()
        self.old.setAccessibleName(S.SIGREN_OLD)
        field_help(self.old, S.SIGREN_OLD_HELP)
        self.new = QLineEdit()
        self.new.setAccessibleName(S.SIGREN_NEW)
        field_help(self.new, S.SIGREN_NEW_HELP)
        width = self.old.fontMetrics().averageCharWidth() * 40
        for edit, label in ((self.old, S.SIGREN_OLD), (self.new, S.SIGREN_NEW)):
            edit.setMinimumWidth(width)
            edit.returnPressed.connect(lambda: self.list_places(wait=False))
            edit.textEdited.connect(lambda _text: self._names_changed())
            form.addRow(label, edit)
        self.box.addWidget(fields)
        self.outcome = tab_readable(note_label())
        self.box.addWidget(self.outcome)
        # what the running list or rename reads now (R-PERF-32): not said aloud (PR 829's rule),
        # in the box that the list comes right after (A11Y-90)
        self.progress = NoteLabel()
        self.progress.say = False
        self.progress.setObjectName("sigren_progress")
        self.box.addWidget(_box(self.progress))
        self.places = QPlainTextEdit()
        self.places.setReadOnly(True)
        self.places.setAccessibleName(S.SIGREN_PLACES)
        self.places.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        metrics = self.places.fontMetrics()
        self.places.setMinimumWidth(metrics.averageCharWidth() * PLACES_CHARS)
        self.places.setFixedHeight(metrics.lineSpacing() * PLACES_LINES)
        self.places.setVisible(False)
        self.box.addWidget(self.places)
        self.list_button = QPushButton(S.SIGREN_LIST)
        self.list_button.setAutoDefault(False)
        self.list_button.clicked.connect(lambda _checked=False: self.list_places(wait=False))
        self.rename_button = QPushButton(S.SIGREN_GO)
        self.rename_button.setAutoDefault(False)  # no default button that writes (A11Y-09)
        mark(self.rename_button, "primary")
        self.rename_button.clicked.connect(lambda _checked=False: self.rename(wait=False))
        close = QPushButton(S.CLOSE)
        close.setAutoDefault(False)
        close.clicked.connect(self.close)
        self.box.addLayout(_button_row(self.list_button, self.rename_button, close))
        self.setTabOrder(self.folder_label, self.old)  # the folder first, as on screen (A11Y-92)
        self._show(S.SIGREN_TYPE)

    # ---- the window -----------------------------------------------------------------------
    def fill(self, old: str | None) -> None:
        """Take `old` (the signal of the selected pin or wire) as the old name; the list of the
        names before is dropped."""
        if old:
            self.old.setText(old)
            self.new.clear()
            self.plan = None
            self._show(S.SIGREN_TYPE)

    def present(self) -> None:
        folder = self.folder()
        self.folder_label.setText(S.SIGREN_FOLDER.format(folder=folder) if folder else "")
        super().present()
        target = self.new if self.old.text().strip() else self.old
        target.setFocus()

    def _names(self) -> tuple[str, str]:
        return self.old.text().strip(), self.new.text().strip()

    def _names_changed(self) -> None:
        if self.plan is not None and (self.plan.old, self.plan.new) != self._names():
            self._show(S.SIGREN_RELIST, self.places.toPlainText().splitlines())

    def _current(self) -> bool:
        """True when the list is of the names typed now."""
        return self.plan is not None and (self.plan.old, self.plan.new) == self._names()

    def _open_name(self, folder: Path) -> str | None:
        """The open harness when it is a harness of `folder` (its name without `.yml`)."""
        path = self.store.path
        if path is None or path.parent.resolve() != folder.resolve():
            return None
        return path.name.removesuffix(".yml")

    @property
    def busy(self) -> bool:
        """True while a list or a rename runs in the background."""
        return bool(self._mode)

    def _ask(self, shown: list[str] | None = None, listed: Path | None = None) -> _Ask | None:
        """The run for the names typed now (None: no project folder, which is said)."""
        folder = self.folder()
        if folder is None:
            self._show(S.SIGREN_NO_FOLDER)
            return None
        folder = Path(folder)
        old, new = self._names()
        name = self._open_name(folder)
        # a copy: the worker reads it while the person may go on editing the open harness
        docs = {name: self.store.doc.copy()} if name is not None else {}
        writable = {name: not self.store.read_only} if name is not None else {}
        skip = {name} if name is not None else set()
        return _Ask(folder, old, new, docs, writable, shown, listed, skip)

    def list_places(self, wait: bool = True) -> RenamePlan | None:
        """List places (or Enter): the plan of the names typed, shown; nothing is written. It is
        made in the background; with `wait` (tests) this blocks until it is shown and returns
        it, else None is returned and the list comes when it is made."""
        if self.busy:
            return None
        ask = self._ask()
        if ask is None:
            return None
        self._start("list", ask, S.SIGREN_LISTING.format(old=ask.old))
        result = self._finish(wait)
        return result if isinstance(result, RenamePlan) else None

    def rename(self, wait: bool = True) -> bool:
        """Rename: the project read again; when the list would differ, the new list is shown and
        nothing is written. Else the other harnesses are written as one step, then the open
        harness changes in one undo step. Both in the background; with `wait` (tests) this
        blocks until done and returns True when anything was renamed, else returns False and the
        outcome comes when it is done."""
        if self.busy or not self._current() or self.plan is None or self.plan.blocked():
            return False
        ask = self._ask(plan_lines(self.plan), self.plan.folder)
        if ask is None:
            return False
        self._start("rename", ask, S.SIGREN_RENAMING.format(old=ask.old, new=ask.new))
        return bool(self._finish(wait))

    def wait(self) -> object:
        """Block until the running list or rename is done and shown (tests, a person's keys in
        a test). Returns what it gave: the plan of a list, True for a rename that wrote."""
        self._pool.waitForDone()
        QCoreApplication.sendPostedEvents(self._relay)
        QCoreApplication.processEvents()
        return self._result

    def _start(self, mode: str, ask: _Ask, line: str) -> None:
        self._mode = mode
        self._result = None
        focus = QApplication.focusWidget()
        buttons = (self.list_button, self.rename_button)
        self._back = focus if focus in buttons else None
        self.list_button.setEnabled(False)
        self.rename_button.setEnabled(False)
        self.setCursor(Qt.CursorShape.BusyCursor)
        self.outcome.setText(line)  # said once; the progress line is not
        self._pool.start(_RenameJob(self._relay, ask))

    def _finish(self, wait: bool) -> object:
        return self.wait() if wait else None

    def _step(self, part: str, k: int, n: int) -> None:
        """The part read now (R-PERF-32); not said aloud nor to the status bar."""
        if self.busy:
            self.progress.setText(S.SIGREN_STEPS[part].format(k=k, n=n))

    def _done(self, out: _Outcome) -> None:
        mode, self._mode = self._mode, ""
        self.unsetCursor()
        self.progress.setText("")
        self.list_button.setEnabled(True)
        if mode == "list":
            self._listed(out)
        else:
            self._renamed(out)
        # Qt moved the focus off the greyed button: back on it (List places when Rename is
        # greyed now), so that Space after the run does not land on Close (as A11Y3-08)
        back, self._back = self._back, None
        if back is not None and (QApplication.focusWidget() is None or has_focus_in(self)):
            (back if back.isEnabled() else self.list_button).setFocus()

    def _listed(self, out: _Outcome) -> None:
        plan = out.plan
        if out.error is not None or plan is None or out.lines is None:
            self.plan = None
            error = out.error
            self._show(str(error) if isinstance(error, RenameError) else _failed(error))
            return
        self.plan = plan
        self._result = plan
        why = plan.blocked()
        if (plan.old, plan.new) != self._names():  # typed over while it was made
            line = S.SIGREN_RELIST
        elif why:
            line = S.SIGREN_BLOCKED.format(summary=plan.summary(), why=why)
        else:
            line = S.SIGREN_READY.format(
                summary=plan.summary(), folder=plan.folder.name or plan.folder
            )
        self._show(line, out.lines)

    def _renamed(self, out: _Outcome) -> None:
        shown = self.places.toPlainText().splitlines()
        plan = out.plan
        if out.error is not None or plan is None or out.lines is None:
            if out.stage == "plan" and isinstance(out.error, RenameError):
                self.plan = None
                self._show(str(out.error))
            else:
                self._show(_failed(out.error), shown)
            return
        if not out.written:  # the list would differ, or the rename is blocked now
            self.plan = plan
            why = plan.blocked()
            line = S.SIGREN_BLOCKED.format(summary=plan.summary(), why=why) if why else ""
            self._show(f"{S.SIGREN_CHANGED} {line}".strip(), out.lines)
            return
        changed = {c.harness for c in plan.changes}
        kept = [h for h in out.skip if h in changed]  # left by the worker to this thread
        done = sorted(changed - set(kept))  # written by the worker
        messages: list[str] = []
        name = self._open_name(plan.folder)
        for harness in kept:
            if harness != name:  # closed, or another harness opened, while it ran (CHKH-01)
                messages.append(self._closed(plan, harness, changed, done))
        if name is not None and name in changed and self._holds_old(plan.old, name):
            was_saved = self.store.is_saved
            others = sorted(h for h in done if h != name)
            names = ", ".join(others[:NAMES_SHOWN]) + (", …" if len(others) > NAMES_SHOWN else "")
            have = "has" if len(others) == 1 else "have"
            words = {"name": name, "old": plan.old, "new": plan.new, "others": names, "have": have}
            text = (S.SIGREN_UNDO_ONLY if others else S.SIGREN_UNDO).format(**words)
            if self.store.apply(text, lambda d: apply_rename(d, plan.old, plan.new)) is not None:
                done = sorted({*done, name})
                if was_saved:
                    self.save()
                    said = S.SIGREN_OPEN_SAVED_ONLY if others else S.SIGREN_OPEN_SAVED
                else:
                    said = S.SIGREN_OPEN_UNSAVED_ONLY if others else S.SIGREN_OPEN_UNSAVED
                messages.append(said.format(**words))
        if done:  # only the harnesses that hold the new name now (CHKH-01)
            names = ", ".join(sorted(done))
            messages.insert(0, S.SIGREN_DONE.format(old=plan.old, new=plan.new, names=names))
        self.plan = None
        self._result = bool(done)
        self._show(" ".join(messages), out.lines)
        if not self.isVisible():  # closed while it ran: the status bar says it (R-PERF-33)
            self.told.emit(" ".join(messages))
        if done:
            self.renamed.emit()

    def _holds_old(self, old: str, name: str) -> bool:
        """Whether the open harness still has `old` as a label: not when it was opened after
        the worker wrote its file."""
        return any(p.text == old for p in labels(self.store.doc, name))

    def _closed(self, plan: RenamePlan, harness: str, changed: set[str], done: list[str]) -> str:
        """Rename the file of `harness`, the harness open at the start and not open now (closed,
        or another harness opened while the rename ran, CHKH-01): read again from disk, with
        its `.bak`, here in the window thread. When the file changed since the list (an edit
        discarded or saved at the close) or holds an autosave copy, it is not written. Adds it
        to `done` when renamed; returns what the outcome says of it."""
        change = next(c for c in plan.changes if c.harness == harness)
        words = {"name": harness, "old": plan.old, "new": plan.new}
        if autosave_paths(change.path, meta_path_for(change.path))[0].exists():
            return S.SIGREN_CLOSED_LEFT.format(**words, why=S.SIGREN_CLOSED_AUTOSAVE)
        try:
            write_rename(plan, changed - {harness}, lambda _k, _n: None)
        except RenameError as exc:  # its first sentence: "nothing was renamed" is not so here
            why = " ".join(str(exc).split())
            why = re.split(r" (?:List the places again|Nothing was renamed)", why)[0]
            return S.SIGREN_CLOSED_LEFT.format(**words, why=why)
        except PairError as exc:
            return S.SIGREN_CLOSED_LEFT.format(**words, why=files_message(exc))
        done.append(harness)
        return S.SIGREN_CLOSED_RENAMED.format(**words)

    def _show(self, line: str, lines: list[str] | None = None) -> None:
        ready = (
            not self.busy and self._current() and self.plan is not None and not self.plan.blocked()
        )
        self.rename_button.setEnabled(ready)
        self.outcome.setText(line)
        self.places.setPlainText("\n".join(lines or []))
        self.places.setVisible(bool(lines))
        self.adjustSize()


def _failed(error: Exception | None) -> str:
    """ "Nothing was renamed: …" for what stopped a run (a disk error in the words of
    `hds.files`)."""
    if isinstance(error, PairError):
        return S.SIGREN_FAILED.format(why=files_message(error))
    return S.SIGREN_FAILED.format(why=" ".join(str(error).split()))
