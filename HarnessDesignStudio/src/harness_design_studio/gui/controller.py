# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""EditorController: the only object that changes the project. The GUI asks, it executes.

Every edit goes through `History.execute`, so it is a transaction (rolled back if it would leave the
project inconsistent), undoable, autosaved to the recovery journal, and reported to the views as a
small `Delta` so they redraw only what changed.
"""

import atexit
import dataclasses
import json
import threading
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from pydantic import ValidationError
from PySide6.QtCore import QCoreApplication, QElapsedTimer, QObject, QThread, QTimer, Signal

from harness_design_studio.core import (
    cable_ends,
    checks,
    copies,
    device_check,
    devices,
    drc,
    edit,
    first_connector,
    ground_equipment,
    journal,
    library_pointer,
    linepos,
    links,
    manual_harness,
    own_design,
    part_approval,
    row_layout_edit,
)
from harness_design_studio.core.clone import clone_with
from harness_design_studio.core.commands import Delete, History, Op, Put, SetZones, apply_ops
from harness_design_studio.core.drc import by_rule
from harness_design_studio.core.errors import HarnessError, SaveError, TransactionError
from harness_design_studio.core.extensions import attach as attach_extensions
from harness_design_studio.core.extensions import refresh as refresh_extensions
from harness_design_studio.core.generate.engine import GenerationPlan
from harness_design_studio.core.generation_status import generation_status, input_hash
from harness_design_studio.core.imports import ImportPlan
from harness_design_studio.core.integrity import (
    current_issues,
    row_layout_issues,
    shield_place_issues,
)
from harness_design_studio.core.io.fs import ProjectLock
from harness_design_studio.core.io.loader import LoadResult, disk_fingerprint, load_project
from harness_design_studio.core.io.saver import save_project
from harness_design_studio.core.io.upgrade import UpgradeResult, upgrade_project
from harness_design_studio.core.issues import Issue
from harness_design_studio.core.model import DiagramMark, Project, RowLayout, evolve
from harness_design_studio.core.outputs.build import DEFAULT_FOLDER, outputs_status
from harness_design_studio.core.recovery import (
    clear_journal,
    has_journal,
    journal_bytes,
    journal_differs_from_disk,
    journal_path,
    read_journal,
    write_journal,
    write_journal_bytes,
)
from harness_design_studio.core.samples import mini3, new_project, start_project
from harness_design_studio.core.vcs import lockview
from harness_design_studio.core.vcs.release import ReleasePlan

from . import gc_policy, strings
from .canvas_state import StateIndex, build_index
from .drc_process import abort_check, run_check
from .release_text import plain_blocker

JOURNAL_DELAY_MS = 1500
DRC_DELAY_MS = 1200  # run only after the user pauses (the check itself runs in another process)


class DrcWorker(QThread):
    """Runs the design rule check on a private copy of the project, in a helper process (this thread
    only waits for it, so it does not hold up the editor)."""

    def __init__(self, snapshot: Project, token: tuple[int, int]) -> None:
        super().__init__()
        self.snapshot = snapshot
        self.token = token
        self.found: list[checks.Finding] = []
        self.error: str | None = None  # why the check could not be completed
        self.completed = False  # set by run(), before the thread's `finished` signal
        self._cancelled = False

    def cancel(self) -> None:
        """Stop waiting for the helper (the result would be thrown away): kill it, and do not
        repeat the check in this thread."""
        self._cancelled = True
        abort_check()

    def run(self) -> None:
        try:
            self.found = run_check(self.snapshot, lambda: self._cancelled)
        except Exception as exc:  # never let it escape the thread: that would read as "no problems"
            self.error = reason_of(exc)
        finally:
            self.completed = True


class JournalWorker(QThread):
    """Writes the autosave journal of a private copy of the project off the GUI thread (audit A-9:
    on the GUI thread it took 0.3 s at 200 devices after every pause, 0.6 s the first time). The
    copy is cheap because entities are immutable. The controller bumps `generation` when the
    journal must not be written any more (a save, a discard, another project); the check and the
    write happen under `lock`, so a write that has begun is finished before the journal is
    cleared, and one that has not begun never happens."""

    def __init__(
        self,
        snapshot: Project,
        root: Path,
        fingerprint: str | None,
        lock: threading.Lock,
        generation: int,
        current: Callable[[], int],
    ) -> None:
        super().__init__()
        self.snapshot, self.root, self.fingerprint = snapshot, root, fingerprint
        self.lock, self.generation, self.current = lock, generation, current
        self.error: str | None = None  # why the journal could not be written
        self.completed = False  # set by run(), before the thread's `finished` signal

    def run(self) -> None:
        try:
            data = journal_bytes(self.snapshot, base_fingerprint=self.fingerprint)
            with self.lock:
                if self.current() == self.generation:
                    write_journal_bytes(self.root, data)
        except HarnessError as exc:
            self.error = str(exc)
        except ValueError:  # text that cannot be encoded
            self.error = strings.SAVE_BAD_TEXT
        except Exception as exc:  # never let it escape the thread
            self.error = reason_of(exc)
        finally:
            self.completed = True


@dataclass
class Delta:
    """What a change touched. `full` means redraw everything."""

    units: set[str] = field(default_factory=set)
    interfaces: set[str] = field(default_factory=set)
    links: set[str] = field(default_factory=set)  # connections of two connectors (core/links.py)
    harnesses: set[str] = field(
        default_factory=set
    )  # harnesses that changed (cables drawn by hand)
    followers: set[str] = field(default_factory=set)  # in `interfaces` only because a unit moved
    marks: set[str] = field(
        default_factory=set
    )  # things the person moved or put back (diagram_marks)
    full: bool = False
    tables: bool = True


@dataclass(frozen=True)
class Selection:
    kind: str  # "unit" | "interface"
    id: str


@dataclass(frozen=True)
class ConnectFrom:
    unit_id: str
    connector_id: str | None


class NeedSaveAs(HarnessError):
    """The project has no folder yet (sample or unsaved)."""


RELEASE_WAIT_MS = 5000  # how long closing the window waits for a check that cannot be stopped
_ABANDONED: list[QThread] = []  # checks still running at exit: kept alive so Qt does not abort
_STARTED: list[QThread] = []  # workers started and not yet seen finished (see `_start_worker`)


def _is_running(worker: QThread) -> bool:
    try:
        return worker.isRunning()
    except RuntimeError:  # the C++ object is already gone
        return False


def _start_worker(worker: QThread) -> None:
    """Start a background worker and remember it until it has finished, so that `_finish_workers`
    can wait for it when the program ends without the window being closed."""
    _STARTED[:] = [w for w in _STARTED if _is_running(w)]
    _STARTED.append(worker)
    worker.start()


@atexit.register
def _finish_workers() -> None:
    """Qt aborts the whole process ("QThread: Destroyed while thread is still running") when the
    interpreter ends while a worker is still writing the autosave journal or checking the design.
    Closing the window waits for them (`Controller.release`); this covers every other way out."""
    for worker in [*_STARTED, *_ABANDONED]:
        if _is_running(worker):
            worker.wait(RELEASE_WAIT_MS)


MANY_FINDINGS = 1000  # above this, panels listing findings refresh on a short timer
LIST_DELAY_MS = 60


class EditorController(QObject):
    changed = Signal(object)  # Delta
    selectionChanged = Signal()
    connectChanged = Signal()
    modeChanged = Signal()
    message = Signal(str, bool)  # text, offer an Undo button
    stateChanged = Signal()  # title, dirty, read-only, banners
    drcChanged = Signal()  # new design rule results arrived
    drcStateChanged = Signal()  # checking started or finished
    marksChanged = Signal()  # diff marks on the diagram changed
    openRequested = Signal(str, str)  # kind ("unit" | "interface"), id: show it in the plans view
    linkRequested = Signal(str, str, str, str)  # device A, connector A or "", device B, connector B
    linkSelectionChanged = Signal()  # the connection picked in the tree or on the diagram changed
    cableHint = Signal(str)  # what to tell while a cable is in hand on the diagram ("" clears it)
    projectSaved = Signal()  # the project was written to its folder (a draft end is dropped)
    endSelectionChanged = Signal()  # the end of a cable drawn by hand that is picked changed (M4c)
    branchPicked = Signal(str)  # a branch point was picked on the diagram (2.3.0)
    joinRequested = Signal(str, str)  # device connector, harness to keep: join (2.3.0)

    def __init__(
        self, journal_delay_ms: int = JOURNAL_DELAY_MS, drc_delay_ms: int = DRC_DELAY_MS
    ) -> None:
        super().__init__()
        gc_policy.install()  # worker threads must never run the cyclic collector (see the module)
        self.project: Project = new_project()
        self.history = History(self.project)
        self.root: Path | None = None
        self.sample = False
        self.mode = "guided"
        self._selected: tuple[Selection, ...] = ()  # everything selected, in the order picked
        self._primary: Selection | None = None  # the one the panels show (the last one picked)
        self.tool = "select"
        self.connect_type: str | None = None
        self.connect_from: ConnectFrom | None = None
        self.selected_link: str | None = None  # the connection (a core.links.Link) picked
        self.selected_end: str | None = None  # the end of a cable drawn by hand that is picked
        self.picked_branch: str | None = None  # a branch point picked on the diagram (2.3.0)
        self._lock: ProjectLock | None = None
        self._fingerprint: str | None = None
        self._saved_revision = 0
        self._kept_fingerprint: str | None = None  # "Keep my version": the disk state we ignore
        self.open_note: str | None = None  # why the last open_path was not a normal open
        # why the open project is read-only: "older" or "newer" format, "in_use" (open in another
        # window) or "no_lock" (cannot be locked here); None: not said (`read_only_banner`)
        self.read_only_cause: str | None = None
        self.upgraded: UpgradeResult | None = None  # what the last open_path upgraded, if it did
        self.journal_error_shown = False
        self._journal_worker: JournalWorker | None = None
        self._journal_again = False  # a change came while a write ran: write once more
        self._journal_generation = 0  # a write for an older generation is not made
        self._journal_lock = threading.Lock()
        self._findings_cache: tuple[object, list[checks.Finding]] | None = None
        self._open_cache: list[checks.Finding] | None = None
        self._counts_cache: tuple[object, tuple[int, int]] | None = None
        self._notes_cache: tuple[object, list[Issue]] | None = None
        self._infos_cache: tuple[object, list[Issue]] | None = None
        self._owners: dict[str, str] = {}
        self._ends: dict[str, tuple[str, ...]] = {}
        self._installs = 0
        self.diff_marks: dict[str, str] = {}  # object ID -> added | changed | removed
        self.user_name = ""
        self.today: Callable[[], str] = lambda: date.today().isoformat()
        self._drc_raw: list[checks.Finding] = []
        self._drc_token: tuple[int, int] | None = None  # (installs, revision) the result is for
        self._drc_worker: DrcWorker | None = None
        self._retired: list[DrcWorker] = []  # cancelled checks that have not ended yet
        self._drc_version = 0
        self.drc_error: str | None = None  # the last check failed (shown instead of "all checked")
        self._drc_failed_token: tuple[int, int] | None = None
        self._drc_timer = QTimer(self)
        self._drc_timer.setSingleShot(True)
        self._drc_timer.setInterval(drc_delay_ms)
        self._drc_timer.timeout.connect(self._start_drc)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(journal_delay_ms)
        self._timer.timeout.connect(self._journal_tick)

    # ---- state ------------------------------------------------------------------------------

    def findings_key(self) -> tuple[int, int, int, int]:
        """Changes whenever the findings may have changed (an edit, an install, a rule result)."""
        return (self._installs, self.history.revision, id(self.project), self._drc_version)

    def findings_are_many(self) -> bool:
        """True when the last result was large; lists that depend on it then update after the
        canvas has been redrawn instead of inside the edit (cheap: nothing is recomputed)."""
        return self._findings_cache is not None and len(self._findings_cache[1]) > MANY_FINDINGS

    def findings(self) -> list[checks.Finding]:
        """Logical findings plus the latest design rule findings, computed once per change."""
        key = self.findings_key()
        if self._findings_cache is None or self._findings_cache[0] != key:
            merged = [*checks.find(self.project), *drc.apply_waivers(self.project, self._drc_raw)]
            if self.drc_error is not None:
                merged.append(self._drc_failure_finding(self.drc_error))
            order = {"error": 0, "warning": 1, "info": 2}
            merged.sort(key=lambda f: (order[f.severity], f.id))
            self._findings_cache = (key, merged)
            self._open_cache = None
        return self._findings_cache[1]

    # ---- design rule check (background) --------------------------------------------------------

    @property
    def drc_current(self) -> bool:
        return self._drc_token == (self._installs, self.history.revision)

    @staticmethod
    def _drc_failure_finding(message: str) -> checks.Finding:
        return checks.Finding(
            id="drc-failed",
            rule="drc-failed",
            severity="error",
            object_id="",
            title=message,
            why=strings.DRC_FAILED_WHY,
        )

    @property
    def drc_scheduled(self) -> bool:
        """The design changed and the check starts as soon as the person pauses (the result shown
        is out of date, and a new one is on its way)."""
        return self._drc_timer.isActive()

    def _schedule_drc(self) -> None:
        self._drc_timer.start()
        self.drcStateChanged.emit()

    def _start_drc(self) -> None:
        if self._drc_worker is not None:  # one at a time; the finished handler reschedules
            return
        token = (self._installs, self.history.revision)
        worker = DrcWorker(edit.clone_with(self.project, []), token)
        worker.finished.connect(self._drc_done)
        self._drc_worker = worker
        _start_worker(worker)

    def _drc_done(self) -> None:
        self._retired = [w for w in self._retired if not w.wait(0)]
        worker = self._drc_worker
        if worker is None or not worker.completed:  # the signal was a retired check's
            return
        self._drc_worker = None
        worker.wait()
        if worker.token[0] == self._installs:
            if worker.error is None:
                self._drc_raw, self._drc_token = worker.found, worker.token
                self.drc_error = self._drc_failed_token = None
            else:  # not a result: stays "not current" and is not retried until something changes
                self._drc_raw, self._drc_token = [], None
                self.drc_error = strings.DRC_FAILED.format(worker.error)
                self._drc_failed_token = worker.token
            self._drc_version += 1
        if not self.drc_current and self._drc_failed_token != (
            self._installs,
            self.history.revision,
        ):
            self._schedule_drc()
        self.drcChanged.emit()
        self.drcStateChanged.emit()

    def run_drc_now(self) -> None:
        """Synchronous check (tests, scripts); the editor itself uses the background worker."""
        self._drc_timer.stop()
        self.wait_drc()
        self._drc_raw = drc.run(self.project)
        self._drc_token = (self._installs, self.history.revision)
        self.drc_error = self._drc_failed_token = None
        self._drc_version += 1
        self.drcChanged.emit()
        self.drcStateChanged.emit()

    def wait_drc(self) -> None:
        """Forget the running check without waiting for a long or stuck one: its helper is killed
        and its result, if it still arrives, is not used."""
        worker, self._drc_worker = self._drc_worker, None
        if worker is None:
            return
        worker.cancel()
        self._retired = [w for w in self._retired if not w.wait(0)]
        if not worker.wait(0):
            self._retired.append(worker)

    def open_findings(self) -> list[checks.Finding]:
        """Findings without a waiver, built once per change (a project can have tens of
        thousands, and several panels ask on every edit)."""
        found = self.findings()
        if self._open_cache is None:
            self._open_cache = [f for f in found if f.waiver is None]
        return self._open_cache

    def severity_counts(self) -> tuple[int, int]:
        """(errors, warnings) among the open findings."""
        key = self.findings_key()
        if self._counts_cache is None or self._counts_cache[0] != key:
            open_ = self.open_findings()
            errors = sum(f.severity == "error" for f in open_)
            warnings = sum(f.severity == "warning" for f in open_)
            self._counts_cache = (key, (errors, warnings))
        return self._counts_cache[1]

    def todos(self) -> list[checks.Todo]:
        return checks.todos_from(self.findings())

    @property
    def autosaves(self) -> bool:
        """Whether unsaved changes are being kept in the recovery journal (needs a project folder)."""
        return self.root is not None and not self.read_only and not self.journal_error_shown

    @property
    def dirty(self) -> bool:
        return self.history.revision != self._saved_revision

    @property
    def read_only(self) -> bool:
        return self.project.read_only

    @property
    def title(self) -> str:
        name = self.project.meta.name
        return f"{name}{' *' if self.dirty else ''}{' (read-only)' if self.read_only else ''}"

    def set_mode(self, mode: str) -> None:
        if mode in ("guided", "expert") and mode != self.mode:
            self.mode = mode
            self.connect_from = None
            self.modeChanged.emit()
            self.connectChanged.emit()

    # ---- running edits -----------------------------------------------------------------------

    def run(
        self, label: str, ops: list[Op], *, message: str | None = None, undo: bool = True
    ) -> bool:
        """Execute ops as one transaction. Returns False (and tells the user why) if rejected."""
        if not ops:
            return True
        before = self._before_change()
        try:
            self.history.execute(label, ops)
        except TransactionError as exc:
            self._say_why_not(exc)
            return False
        except HarnessError as exc:
            self.message.emit(str(exc), False)
            return False
        self._after_change(self.history.last_ops, before)
        if message:
            self.message.emit(message, undo)
        return True

    def attempt(self, label: str, build: object, *, message: str | None = None) -> bool:
        """Build ops with a function that may raise EditError, then run them."""
        try:
            ops = build()  # type: ignore[operator]
        except (HarnessError, ValidationError) as exc:
            self.message.emit(_plain(exc), False)
            return False
        return self.run(label, ops, message=message)

    def undo(self) -> None:
        if self.history.can_undo and not self.read_only:
            before = self._before_change()
            try:
                label = self.history.undo()
            except HarnessError as exc:  # for example a step that removes a saved release record
                self._say_why_not(exc)
                return
            self._after_change(self.history.last_ops, before)
            self.message.emit(strings.UNDONE.format(label), False)

    def redo(self) -> None:
        if self.history.can_redo and not self.read_only:
            before = self._before_change()
            try:
                label = self.history.redo()
            except HarnessError as exc:  # for example a harness that was released in the meantime
                self._say_why_not(exc)
                return
            self._after_change(self.history.last_ops, before)
            self.message.emit(strings.REDONE.format(label), False)

    def _say_why_not(self, exc: HarnessError) -> None:
        problems = exc.problems[:2] if isinstance(exc, TransactionError) else []
        self.message.emit(f"{exc} {' '.join(problems)}".strip(), False)

    def _before_change(self) -> tuple[dict[str, str], dict[str, tuple[str, ...]]]:
        """Unit of every box connector and units at the ends of every interface, captured before a
        change so that deletions (and the undo of an addition) can be attributed."""
        owners = {c.id: c.unit_id for c in self.project.connectors.values() if c.unit_id}
        ends = {
            i.id: tuple(e.unit_id for e in i.endpoints) for i in self.project.interfaces.values()
        }
        return owners, ends

    def _after_change(
        self,
        ops: list[Op],
        before: tuple[dict[str, str], dict[str, tuple[str, ...]]] | None = None,
    ) -> None:
        self._owners, self._ends = before or ({}, {})
        self._clear_stale_connect()
        delta = self._delta_of(ops)
        if (
            ops
            and delta.marks
            and not (
                delta.units or delta.interfaces or delta.links or delta.harnesses or delta.full
            )
        ):
            # only labels moved: no table, check or route has anything new to say
            delta.tables = False
            self.changed.emit(delta)
            self.stateChanged.emit()
            self._schedule_journal()
            return
        self._prune_selection()
        if self.selected_link is not None and self.selected_link not in self.project.links:
            self.selected_link = None
            self.linkSelectionChanged.emit()
        if (
            self.selected_end is not None
            and (delta.full or delta.harnesses)
            and cable_ends.connector_of(self.project, self.selected_end) is None
        ):
            self.selected_end = None
            self.endSelectionChanged.emit()
        self.changed.emit(delta)
        self.stateChanged.emit()
        self._schedule_journal()
        self._schedule_drc()

    def _clear_stale_connect(self) -> None:
        """The connect tool forgets a first pick whose unit is gone (deleted, or its add undone)."""
        src = self.connect_from
        if src is not None and src.unit_id not in self.project.units:
            self.connect_from = None
            self.connectChanged.emit()

    def _prune_selection(self) -> None:
        """Forget selected items the edit removed (the primary one moves to the last that is left)."""
        if not self._selected:
            return
        kept = tuple(s for s in self._selected if self._exists(s))
        if kept != self._selected:
            primary = self._primary if self._primary in kept else (kept[-1] if kept else None)
            self._set_selection(kept, primary)

    def _exists(self, s: Selection) -> bool:
        return s.id in (self.project.units if s.kind == "unit" else self.project.interfaces)

    def _delta_of(self, ops: list[Op]) -> Delta:
        d = Delta()
        for op in ops:
            if isinstance(op, SetZones):
                d.full = True
            elif isinstance(op, (Put, Delete)):
                self._note(d, op)
        # links follow their units
        for i in self.project.interfaces.values():
            if i.id not in d.interfaces and any(e.unit_id in d.units for e in i.endpoints):
                d.interfaces.add(i.id)
                d.followers.add(i.id)
        return d

    def _note(self, d: Delta, op: Put | Delete) -> None:
        key = op.obj.id if isinstance(op, Put) else op.key  # type: ignore[attr-defined]
        if op.collection == "diagram_marks":
            d.marks.add(key)
        elif op.collection in ("units", "placements"):
            d.units.add(key)
        elif op.collection == "interfaces":
            d.interfaces.add(key)
            d.units.update(self._ends.get(key, ()))  # as it was before (it may be gone now)
            for e in (
                self.project.interfaces[key].endpoints if key in self.project.interfaces else ()
            ):
                d.units.add(e.unit_id)
            if isinstance(op, Put):
                d.units.update(e.unit_id for e in op.obj.endpoints)  # type: ignore[attr-defined]
        elif op.collection == "links":
            d.links.add(key)
        elif op.collection == "harnesses":
            d.harnesses.add(key)
        elif op.collection == "connectors":
            unit = op.obj.unit_id if isinstance(op, Put) else self._owners.get(key)  # type: ignore[attr-defined]
            if unit:
                d.units.add(unit)
            else:
                d.full = True

    # ---- selection and connect tool ---------------------------------------------------------

    @property
    def selection(self) -> Selection | None:
        """The primary selected item (the one picked last), or None. With several items selected
        the others are in `selected`."""
        return self._primary

    @selection.setter
    def selection(self, value: Selection | None) -> None:
        # (silent: callers that assign emit selectionChanged themselves)
        self._selected = () if value is None else (value,)
        self._primary = value

    @property
    def selected(self) -> tuple[Selection, ...]:
        """Every selected item, in the order they were picked; the primary one is last."""
        return self._selected

    def selected_ids(self, kind: str) -> list[str]:
        return [s.id for s in self._selected if s.kind == kind]

    def is_selected(self, kind: str, id_: str) -> bool:
        return any(s.kind == kind and s.id == id_ for s in self._selected)

    def select(self, kind: str | None, id_: str | None = None) -> None:
        """Select one item, replacing any selection (None clears it)."""
        new = Selection(kind, id_) if kind and id_ else None
        if new is None:
            self._set_selection((), None)
        else:
            self._set_selection((new,), new)

    def select_many(
        self,
        items: Iterable[tuple[str, str] | Selection],
        *,
        primary: tuple[str, str] | Selection | None = None,
        add: bool = False,
    ) -> None:
        """Select several items at once (`add` keeps what is selected). The primary item is the
        last one given unless `primary` names one."""
        chosen: list[Selection] = list(self._selected) if add else []
        for item in items:
            sel = item if isinstance(item, Selection) else Selection(*item)
            if sel not in chosen:
                chosen.append(sel)
        if primary is not None:
            head = primary if isinstance(primary, Selection) else Selection(*primary)
            if head in chosen:
                chosen.remove(head)
            chosen.append(head)
        self._set_selection(tuple(chosen), chosen[-1] if chosen else None)

    def toggle(self, kind: str, id_: str) -> None:
        """Add the item to the selection, or take it out if it is already in (Ctrl+click)."""
        sel = Selection(kind, id_)
        if sel in self._selected:
            rest = tuple(s for s in self._selected if s != sel)
            primary = self._primary if self._primary != sel else (rest[-1] if rest else None)
            self._set_selection(rest, primary)
        else:
            self._set_selection((*self._selected, sel), sel)

    def select_all(self) -> None:
        """Every unit and every interface."""
        p = self.project
        self.select_many(
            [
                *(("unit", u) for u in sorted(p.units)),
                *(("interface", i) for i in sorted(p.interfaces)),
            ]
        )

    def _set_selection(self, items: tuple[Selection, ...], primary: Selection | None) -> None:
        if items != self._selected or primary != self._primary:
            self._selected, self._primary = items, primary
            if items and self.selected_link is not None:  # one thing is picked at a time
                self.selected_link = None
                self.linkSelectionChanged.emit()
            if items and self.selected_end is not None:
                self.selected_end = None
                self.endSelectionChanged.emit()
            if items:
                self.picked_branch = None
            self.selectionChanged.emit()

    def request_open(self, kind: str, id_: str) -> None:
        """Ask the window to show a unit or link in the harness plans (double-click, Enter)."""
        self.openRequested.emit(kind, id_)

    def refuse_read_only(self) -> None:
        """Say why an edit did nothing (a read-only project refuses edits)."""
        self.message.emit(strings.READ_ONLY_REFUSAL, False)

    def begin_connect(self, type_id: str | None) -> None:
        if type_id is not None and type_id not in self.project.interface_types:
            type_id = None  # a type that is not in this project (stale menu entry)
        self.tool = "connect"
        self.connect_type = type_id
        self.connect_from = None
        self.connectChanged.emit()

    @property
    def linking(self) -> bool:
        """The Connect tool is on and joins two connectors (the way of the pinout); with an
        interface type chosen it makes an interface instead."""
        return self.tool == "connect" and self.connect_type is None

    def begin_link(self) -> None:
        """Connect tool, the pinout way: click a device, then a second one."""
        self.tool = "connect"
        self.connect_type = None
        self.connect_from = None
        self.connectChanged.emit()

    def end_connect(self) -> None:
        self.tool = "select"
        self.connect_type = None
        self.connect_from = None
        self.connectChanged.emit()

    def unit_compat(self, unit_id: str) -> edit.Compat:
        src = self.connect_from.unit_id if self.connect_from else None
        if self.connect_type is None:
            return edit.Compat(False, strings.PICK_TYPE_SHORT, strings.PICK_TYPE_FIRST)
        return edit.unit_compat(self.project, self.connect_type, unit_id, src)

    def connector_compat(self, connector_id: str) -> edit.Compat:
        """Can the connector take an interface of the chosen type (Expert mode)? A connector that
        carries interfaces takes one more while it has room (D-237); the answer's `note` says
        what the person should know although it is taken (a second plug, a released harness)."""
        src = self.connect_from
        if self.connect_type is None:
            return edit.Compat(False, strings.PICK_TYPE_SHORT, strings.PICK_TYPE_FIRST)
        c = edit.connector_compat(
            self.project,
            self.connect_type,
            connector_id,
            src.unit_id if src else None,
            far_connector=src.connector_id if src else None,
        )
        if not c.ok and c.short == "Full":  # (the core's word; the screen's is in strings)
            return dataclasses.replace(c, short=strings.CONNECTOR_FULL)
        return c

    def _connect_notes(self, unit_id: str, connector_id: str | None) -> str:
        """The notes of the two connectors of a new interface (Expert mode), each counted with the
        other end as its far end; "" when there is none."""
        src = self.connect_from
        if src is None or self.connect_type is None:
            return ""
        notes: list[str] = []
        for here, far_unit, far_conn in (
            (src.connector_id, unit_id, connector_id),
            (connector_id, src.unit_id, src.connector_id),
        ):
            if here is None:
                continue
            c = edit.connector_compat(
                self.project, self.connect_type, here, far_unit=far_unit, far_connector=far_conn
            )
            if c.ok and c.note and c.note not in notes:
                notes.append(c.note)
        return " ".join(notes)

    def unit_has_valid_connector(self, unit_id: str) -> bool:
        if self.connect_type is None:
            return False
        if self.mode == "guided":
            return self.unit_compat(unit_id).ok
        return any(
            self.connector_compat(c.id).ok for c in edit.unit_connectors(self.project, unit_id)
        )

    def connect_hint(self) -> str:
        return self.connect_hint_and_warning()[0]

    def connect_hint_and_warning(self) -> tuple[str, bool]:
        """The line under the toolbar while connecting, and whether it is a warning (no unit can
        take the chosen type)."""
        if self.tool != "connect":
            return "", False
        if self.connect_type is None:
            if self.connect_from is None:
                return strings.LINK_HINT_FIRST, False
            return strings.LINK_HINT_SECOND.format(self.connect_from.unit_id), False
        itype = self.project.interface_types.get(self.connect_type)
        if itype is None:  # a type that is not in this project (cannot normally happen)
            return strings.CONNECT_PICK_TYPE, False
        name = itype.name
        thing = strings.CONNECTOR_WORD if self.mode == "expert" else strings.UNIT_WORD
        if self.connect_from is None:
            return strings.CONNECT_FIRST.format(thing, name), False
        others = [u for u in self.project.units if u != self.connect_from.unit_id]
        if not any(self.unit_has_valid_connector(u) for u in others):
            return strings.CONNECT_NONE_FREE.format(name), True
        return strings.CONNECT_SECOND.format(thing), False

    def pick(self, unit_id: str, connector_id: str | None = None) -> None:
        """Connect tool: first pick sets the source, second pick creates the interface (or, with
        no interface type, asks the window to link the connectors of the two devices)."""
        if self.linking:
            self._pick_link(unit_id, connector_id)
            return
        if self.read_only or self.connect_type is None:
            return
        self._clear_stale_connect()
        compat = (
            self.connector_compat(connector_id)
            if self.mode == "expert" and connector_id
            else self.unit_compat(unit_id)
        )
        if self.mode == "expert" and connector_id is None:
            self.message.emit(strings.CLICK_CONNECTOR, False)
            return
        if not compat.ok:
            self.message.emit(compat.why, False)
            return
        if self.connect_from is None:
            self.connect_from = ConnectFrom(unit_id, connector_id)
            self.connectChanged.emit()
            return
        src, type_id = self.connect_from, self.connect_type
        notes = self._connect_notes(unit_id, connector_id) if self.mode == "expert" else ""
        try:
            ops, iid = edit.ops_add_interface(
                self.project, type_id, src.unit_id, unit_id, src.connector_id, connector_id
            )
        except HarnessError as exc:
            self.message.emit(str(exc), False)
            self.connect_from = None
            self.connectChanged.emit()
            return
        auto = strings.IF_ADDED_AUTO if self.mode == "guided" else ""
        said = strings.IF_ADDED.format(iid) + auto + (f" {notes}" if notes else "")
        if self.run(strings.STEP_ADD_INTERFACE, ops, message=said):
            self.connect_from = None
            self.select("interface", iid)
            self.connectChanged.emit()

    def _pick_link(self, unit_id: str, connector_id: str | None) -> None:
        if self.read_only:
            self.refuse_read_only()
            return
        self._clear_stale_connect()
        if self.connect_from is None:
            self.connect_from = ConnectFrom(unit_id, connector_id)
            self.connectChanged.emit()
            return
        src = self.connect_from
        if src.unit_id == unit_id:
            self.message.emit(strings.LINK_SAME_DEVICE.format(unit_id), False)
            return
        self.connect_from = None  # (before the window opens its dialog)
        self.connectChanged.emit()
        self.linkRequested.emit(src.unit_id, src.connector_id or "", unit_id, connector_id or "")

    # ---- high-level edits --------------------------------------------------------------------

    def add_unit(
        self, template_id: str, x: float | None = None, y: float | None = None
    ) -> str | None:
        try:
            ops, uid = edit.ops_add_unit(self.project, template_id, x, y)
        except HarnessError as exc:
            self.message.emit(str(exc), False)
            return None
        label = edit.TEMPLATES[template_id].label
        if self.run(strings.STEP_ADD.format(label), ops):
            self.select("unit", uid)
            return uid
        return None

    def delete_impact(self, unit_id: str) -> edit.DeleteImpact:
        return edit.delete_impact(self.project, unit_id)

    def delete_selected(self) -> bool:
        """Delete everything selected as one undoable step."""
        chosen = self._selected
        if not chosen:
            return False
        units, links = self.selected_ids("unit"), self.selected_ids("interface")
        if len(chosen) == 1:
            only = chosen[0]
            label, message = strings.STEP_DELETE.format(only.id), strings.DELETED.format(only.id)
        else:
            label = strings.STEP_DELETE_MANY.format(len(chosen))
            message = strings.DELETED_MANY.format(len(chosen))
        return self.attempt(
            label, lambda: edit.ops_delete_many(self.project, units, links), message=message
        )

    def move_units(self, positions: Mapping[str, tuple[float, float]]) -> bool:
        """Move several units in one undoable step."""
        if len(positions) == 1:
            ((uid, (x, y)),) = positions.items()
            self.move_unit(uid, x, y)
            return True
        return self.attempt(
            strings.STEP_MOVE_MANY.format(len(positions)),
            lambda: edit.ops_move_units(self.project, positions),
        )

    def align_selected(self, mode: str, heights: Mapping[str, float] | None = None) -> bool:
        units = self.selected_ids("unit")
        return self.attempt(
            strings.STEP_ALIGN,
            lambda: edit.ops_align(self.project, units, mode, heights),
        )

    def distribute_selected(self, axis: str, heights: Mapping[str, float] | None = None) -> bool:
        units = self.selected_ids("unit")
        return self.attempt(
            strings.STEP_DISTRIBUTE,
            lambda: edit.ops_distribute(self.project, units, axis, heights),
        )

    def duplicate_selected(self) -> list[str]:
        """Copy every selected unit (one undo step) and select the copies. Returns their IDs."""
        units = self.selected_ids("unit")
        if not units:
            return []
        ops: list[Op] = []
        made: list[str] = []
        scratch = self.project
        try:
            for uid in units:
                new_ops, new_id = edit.ops_duplicate_unit(scratch, uid)
                ops += new_ops
                made.append(new_id)
                scratch = edit.clone_with(scratch, new_ops)  # the next copy sees this one
        except HarnessError as exc:
            self.message.emit(str(exc), False)
            return []
        label = (
            strings.STEP_DUPLICATE.format(units[0])
            if len(units) == 1
            else strings.STEP_DUPLICATE_MANY.format(len(units))
        )
        if not self.run(label, ops, message=strings.DUPLICATED.format(", ".join(made))):
            return []
        self.select_many([("unit", m) for m in made])
        return made

    def update_units(self, unit_ids: Iterable[str], **changes: object) -> bool:
        """Change the same plain fields of several units in one undoable step."""
        ids = sorted(unit_ids)
        return self.attempt(
            strings.STEP_EDIT_MANY.format(len(ids)),
            lambda: [
                op for uid in ids for op in edit.ops_update_unit(self.project, uid, **changes)
            ],
        )

    def update_interfaces(self, interface_ids: Iterable[str], **changes: object) -> bool:
        ids = sorted(interface_ids)
        return self.attempt(
            strings.STEP_EDIT_MANY.format(len(ids)),
            lambda: [
                op for iid in ids for op in edit.ops_update_interface(self.project, iid, **changes)
            ],
        )

    def update_interface_rows(self, rows: Mapping[str, Mapping[str, object]], label: str) -> bool:
        """Change different fields of different interfaces in one undoable step (a paste)."""
        return self.attempt(
            label,
            lambda: [
                op
                for iid in sorted(rows)
                for op in edit.ops_update_interface(self.project, iid, **rows[iid])
            ],
        )

    def update_unit_rows(self, rows: Mapping[str, Mapping[str, object]], label: str) -> bool:
        """Change different fields of different units in one undoable step (a paste)."""
        return self.attempt(
            label,
            lambda: [
                op
                for uid in sorted(rows)
                for op in edit.ops_update_unit(self.project, uid, **rows[uid])
            ],
        )

    def move_unit(self, unit_id: str, x: float, y: float) -> None:
        zone_before = self.project.units[unit_id].zone
        if self.attempt(
            strings.STEP_MOVE.format(unit_id),
            lambda: edit.ops_move_unit(self.project, unit_id, x, y),
        ):
            zone = self.project.units[unit_id].zone
            if zone != zone_before:
                self.message.emit(strings.NOW_IN_ZONE.format(unit_id, zone), True)

    def mark_of(self, mark_id: str) -> DiagramMark | None:
        """Where the person moved this thing in the diagram (None: it is where the tool put it)."""
        return self.project.diagram_marks.get(mark_id)

    def move_mark(self, mark_id: str, dx: float, dy: float) -> bool:
        """Remember that a label is `dx`, `dy` away from its automatic place (one undoable step; a
        move of less than a pixel puts it back). It is diagram layout only: no model hash, no
        written output."""
        if abs(dx) < 1.0 and abs(dy) < 1.0:
            return self.reset_mark(mark_id)
        mark = DiagramMark(id=mark_id, dx=round(dx, 1), dy=round(dy, 1))
        if self.mark_of(mark_id) == mark:
            return True
        kind, _, name = mark_id.partition(":")
        step = {
            "route": strings.STEP_MOVE_ROUTE,
            cable_ends.POS_KIND: strings.STEP_MOVE_LOOSE,
            cable_ends.BRANCH_KIND: strings.STEP_MOVE_BRANCH,
            "hpos": strings.STEP_MOVE_BLOCK,  # a connector in the harness editor (5.4.0)
        }.get(kind, strings.STEP_MOVE_LABEL)
        return self.run(step.format(name), [Put("diagram_marks", mark)])

    def slide_mark(self, mark_id: str, t: float) -> bool:
        """Remember that a label sits at the fraction `t` of the length of its line (one undoable
        step; the same place again is nothing to do). Diagram layout only: no model hash, no
        written output."""
        mark = DiagramMark(id=mark_id, t=round(t, linepos.ROUND_TO))
        if self.mark_of(mark_id) == mark:
            return True
        return self.run(
            strings.STEP_MOVE_LABEL.format(mark_id.partition(":")[2].partition(":")[0]),
            [Put("diagram_marks", mark)],
        )

    def adopt_positions(self, positions: Mapping[str, float]) -> None:
        """Write the marks of an earlier version, a free offset, in the form of today (a position
        along the line) once the diagram has worked out the nearest point of the line. Nothing the
        person did: no undo step, no change of the project's state; the next save writes the new
        form."""
        for mark_id, t in positions.items():
            if mark_id in self.project.diagram_marks:
                self.project.diagram_marks[mark_id] = DiagramMark(
                    id=mark_id, t=round(t, linepos.ROUND_TO)
                )

    def reset_mark(self, mark_id: str) -> bool:
        """Put a label back to its automatic place (one undoable step; nothing to do if it is)."""
        return self.reset_marks([mark_id])

    def reset_marks(self, mark_ids: Sequence[str]) -> bool:
        """Put every one of these back to its automatic place, as one undoable step."""
        gone = [m for m in mark_ids if self.mark_of(m) is not None]
        if not gone:
            return True
        name = gone[0].partition(":")[2].partition(":")[0]
        return self.run(
            strings.STEP_RESET_LABEL.format(name), [Delete("diagram_marks", m) for m in gone]
        )

    def redundant_copy(self, unit_id: str) -> None:
        try:
            result = edit.ops_redundant_copy(self.project, unit_id)
        except HarnessError as exc:
            self.message.emit(str(exc), False)
            return
        extra = (
            strings.REDUNDANT_SKIPPED.format(len(result.skipped), ", ".join(result.skipped))
            if result.skipped
            else ""
        )
        if self.run(
            strings.STEP_REDUNDANT_COPY.format(unit_id),
            result.ops,
            message=strings.REDUNDANT_DONE.format(result.twin_id, extra),
        ):
            self.select("unit", result.twin_id)

    def apply_fix(self, finding: checks.Finding) -> None:
        try:
            ops, msg = checks.fix_ops(self.project, finding)
        except HarnessError as exc:
            self.message.emit(str(exc), False)
            return
        self.run(strings.STEP_FIX.format(finding.title), ops, message=msg)

    def fixable_count(self) -> int:
        """How many open problems have a one-click fix (the n of "Fix all (n)")."""
        return len(checks.fixable(self.open_findings()))

    def fix_all(self) -> bool:
        """Apply the fix of every open finding that has one, as ONE undo step. The fixes are made
        one after the other on a copy (a later one sees what an earlier one took), a finding that
        a release lock refuses or that an earlier fix already settled is left alone and named in
        the message. Returns True when something was changed."""
        if self.read_only:
            self.refuse_read_only()
            return False
        plan = checks.fix_all_plan(self.project, self.open_findings())
        left = (
            strings.FIX_ALL_SKIPPED.format(
                strings.problems_text(len(plan.skipped)), plan.skipped[0][1]
            )
            if plan.skipped
            else ""
        )
        if not plan.fixed:
            self.message.emit(strings.FIX_ALL_NOTHING.format(left.strip()).strip(), False)
            return False
        n = strings.problems_text(len(plan.fixed))
        return self.run(
            strings.STEP_FIX_ALL.format(len(plan.fixed)),
            plan.ops,
            message=strings.FIX_ALL_DONE.format(n, checks.fix_summary(plan.fixed)) + left,
        )

    def waive(self, finding: checks.Finding, justification: str) -> bool:
        try:
            op = checks.waive_op(finding, justification)
        except Exception as exc:  # pydantic ValidationError for short text, EditError otherwise
            self.message.emit(_plain(exc), False)
            return False
        return self.run(
            strings.STEP_WAIVE.format(finding.id),
            [op],
            message=strings.WAIVED_TOAST,
        )

    def take_back(self, finding: checks.Finding) -> bool:
        """Take back the waiver or the deviation of `finding` (5.2.0, design section 5.2): one undo
        step; the finding is open again. A release that froze the harness refuses it, with the
        reason (`run`). The journal keeps the entry of the waiver; the removal is a new one."""
        if finding.waiver is None:
            return False
        label = (
            strings.STEP_TAKE_BACK_DEVIATION if finding.deviation else strings.STEP_TAKE_BACK_WAIVER
        )
        return self.run(
            label.format(finding.id),
            [Delete("waivers", finding.id)],
            message=strings.TAKEN_BACK_TOAST,
        )

    def deviate(self, finding: checks.Finding, reason: str) -> bool:
        """Accept an error of an electrical rule as a recorded deviation (one undo step)."""
        try:
            op = checks.deviate_op(finding, reason)
        except Exception as exc:  # a reason that is too short, or a finding that cannot deviate
            self.message.emit(_plain(exc), False)
            return False
        return self.run(
            strings.STEP_DEVIATE.format(finding.id), [op], message=strings.DEVIATED_TOAST
        )

    def approve_part(self, part_id: str) -> bool:
        """A person approved a part (the Next step page asked first): one undo step."""
        return self.attempt(
            strings.STEP_APPROVE_PART.format(part_id),
            lambda: part_approval.ops_approve_part(self.project, part_id),
            message=strings.PART_APPROVED.format(part_id),
        )

    def confirm_interface(self, interface_id: str) -> None:
        self.attempt(
            strings.STEP_CONFIRM, lambda: edit.ops_confirm_interface(self.project, interface_id)
        )

    def rename_unit(self, old: str, new: str) -> bool:
        try:
            ops = edit.ops_rename_unit(self.project, old, new)
        except Exception as exc:
            self.message.emit(_plain(exc), False)
            return False
        was_selected = self.is_selected("unit", old)
        ok = self.run(strings.STEP_RENAME.format(old), ops)
        if ok and was_selected:
            others = [s for s in self._selected if s != Selection("unit", old)]
            self.select_many([*others, Selection("unit", new)])
        return ok

    def update_unit(self, unit_id: str, **changes: object) -> bool:
        return self.attempt(
            strings.STEP_EDIT.format(unit_id),
            lambda: edit.ops_update_unit(self.project, unit_id, **changes),
        )

    def update_interface(self, interface_id: str, **changes: object) -> bool:
        return self.attempt(
            strings.STEP_EDIT.format(interface_id),
            lambda: edit.ops_update_interface(self.project, interface_id, **changes),
        )

    def set_endpoint_connector(self, interface_id: str, index: int, connector_id: str) -> bool:
        return self.attempt(
            strings.STEP_CHOOSE_CONNECTOR,
            lambda: edit.ops_set_endpoint_connector(
                self.project, interface_id, index, connector_id
            ),
        )

    def set_connector_part(self, connector_id: str, part_id: str) -> bool:
        """The Inspector's part picker. A part with another pin count or a stated gender also gives
        the connector its pins and gender (the audit's CD-G5); the Devices tab asks first."""
        label = strings.STEP_CHANGE_PART
        try:
            plan = devices.plan_change_part(self.project, connector_id, part_id)
            if plan.add or plan.remove:
                label = strings.STEP_CHANGE_PART_RESIZE.format(connector_id)
        except HarnessError:
            pass  # (the planner below says what is wrong)
        return self.attempt(
            label, lambda: devices.ops_change_part(self.project, connector_id, part_id)
        )

    def add_zone(self, name: str) -> bool:
        return self.attempt(
            strings.STEP_ADD_ZONE,
            lambda: edit.ops_add_zone(self.project, name),
            message=strings.ZONE_ADDED.format(name.strip()),
        )

    # ---- devices: custom devices down to each pin (one undo step each, named) -------------------
    def add_device(
        self, *, count: int = 1, connector_part: str = "", **fields: object
    ) -> str | None:
        """Add a device in a free slot and select it; returns its ID (None: refused). It is empty
        unless `connector_part` names a connector part: then it gets a first connector of that part
        (pins 1 to N, no signals). With `count` above 1 the device is made in that number
        (`core.copies`: ID, ID-R, ID-3 ...) in the same undo step."""
        try:
            ops, uid, _cid = first_connector.plan_device_with_connector(
                self.project, connector_part or None, **fields
            )
            extra = ""
            if count > 1:
                more = copies.plan_copies(edit.clone_with(self.project, ops), uid, count)
                ops += more.ops
                extra = ", ".join(more.new_ids)
        except (HarnessError, ValidationError) as exc:
            self.message.emit(_plain(exc), False)
            return None
        label = strings.STEP_ADD_DEVICE.format(uid)
        if count > 1:
            label = strings.STEP_COPIES.format(count, uid)
        message = strings.COPIES_DONE.format(f"{uid}, {extra}", "") if extra else None
        if not self.run(label, ops, message=message):
            return None
        self.select("unit", uid)
        return uid

    def add_device_quick(self, name: str, template_id: str = "") -> str | None:
        """Quick mode's Add device: a device with this name in a free slot, as one undo step. With
        a kind (`template_id`) it has the connectors of that template; without, it has one starter
        connector (`first_connector.default_connector_part`), so that it can be connected at once.
        Returns its ID (None: refused; the reason is a message)."""
        try:
            if template_id:
                ops, uid = edit.ops_add_unit(self.project, template_id, name=name)
            else:
                ops, uid, _cid = first_connector.plan_device_with_connector(
                    self.project,
                    first_connector.default_connector_part(self.project),
                    name=name,
                    unit_id=devices.suggest_device_id(self.project, name),
                )
        except (HarnessError, ValidationError) as exc:
            self.message.emit(_plain(exc), False)
            return None
        if not self.run(strings.STEP_ADD_DEVICE.format(uid), ops):
            return None
        self.select("unit", uid)
        return uid

    def add_own_device(
        self, name: str, connectors: Sequence[own_design.ConnectorSpec]
    ) -> str | None:
        """The Workbench's Add device: a device with these connectors, typed as the person thinks
        of them (`core.own_design`), as one undo step. Returns its ID (None: refused)."""
        try:
            ops, uid, _notes = own_design.plan_own_device(self.project, name, connectors)
        except (HarnessError, ValidationError) as exc:
            self.message.emit(_plain(exc), False)
            return None
        if not self.run(strings.STEP_ADD_DEVICE.format(uid), ops):
            return None
        self.select("unit", uid)
        return uid

    def add_own_harness(
        self, name: str, connectors: Sequence[own_design.ConnectorSpec]
    ) -> str | None:
        """The Workbench's New harness: a harness with these connectors, which plug into nothing
        yet, as one undo step. Returns its ID (None: refused)."""
        try:
            ops, hid, _notes = own_design.plan_own_harness(self.project, name, connectors)
        except (HarnessError, ValidationError) as exc:
            self.message.emit(_plain(exc), False)
            return None
        if not self.run(
            strings.STEP_NEW_HARNESS.format(hid), ops, message=strings.OWN_HARNESS_MADE.format(hid)
        ):
            return None
        return hid

    def add_ground_device(self, template_id: str, name: str = "") -> str | None:
        """A device from a ground equipment template (design of 5.5.0, part E), as one undo step,
        its kind set by the template. Returns its ID (None: refused; the reason is a message)."""
        try:
            plan = ground_equipment.plan_add_ground(self.project, template_id, name or None)
        except (HarnessError, ValidationError) as exc:
            self.message.emit(_plain(exc), False)
            return None
        if not self.run(
            strings.STEP_ADD_DEVICE.format(plan.unit_id),
            plan.ops,
            message=strings.GSE_ADDED.format(plan.unit_id),
        ):
            return None
        self.select("unit", plan.unit_id)
        return plan.unit_id

    def add_plug(
        self, plug_id: str, connector_id: str, jumpers: Sequence[tuple[str, str]], name: str = ""
    ) -> str | None:
        """A safe plug or an arm plug onto a device connector, with its jumpers, as one undo step
        (design of 5.5.0, part E). Returns the harness ID (None: refused)."""
        try:
            ops, hid, _notes = ground_equipment.plan_plug(
                self.project, plug_id, connector_id, jumpers, name or None
            )
        except (HarnessError, ValidationError) as exc:
            self.message.emit(_plain(exc), False)
            return None
        if not self.run(
            strings.STEP_NEW_HARNESS.format(hid),
            ops,
            message=strings.GSE_PLUG_MADE.format(hid, connector_id),
        ):
            return None
        return hid

    def make_copies(self, unit_id: str, count: int) -> bool:
        """Bring the number of these devices up to `count` (one undo step; `core.copies`)."""
        try:
            plan = copies.plan_copies(self.project, unit_id, count)
        except HarnessError as exc:
            self.message.emit(str(exc), False)
            return False
        extra = (
            strings.REDUNDANT_SKIPPED.format(len(plan.skipped), ", ".join(plan.skipped))
            if plan.skipped
            else ""
        )
        return self.run(
            strings.STEP_COPIES.format(count, unit_id),
            plan.ops,
            message=strings.COPIES_DONE.format(", ".join(plan.new_ids), extra),
        )

    def update_device(self, unit_id: str, **changes: object) -> bool:
        return self.attempt(
            strings.STEP_EDIT.format(unit_id),
            lambda: devices.ops_update_device(self.project, unit_id, **changes),
        )

    def add_connector(self, unit_id: str, part_id: str, **fields: object) -> str | None:
        """Add a connector to a unit; returns its ID (None: refused)."""
        try:
            ops, cid = devices.ops_add_connector(self.project, unit_id, part_id=part_id, **fields)  # type: ignore[arg-type]
        except (HarnessError, ValidationError) as exc:
            self.message.emit(_plain(exc), False)
            return None
        return cid if self.run(strings.STEP_ADD_CONNECTOR.format(cid), ops) else None

    def update_connector(self, connector_id: str, **changes: object) -> bool:
        return self.attempt(
            strings.STEP_EDIT.format(connector_id),
            lambda: devices.ops_update_connector(self.project, connector_id, **changes),
        )

    def change_connector_part(
        self, connector_id: str, part_id: str, *, resize: bool, regender: bool
    ) -> bool:
        label = strings.STEP_CHANGE_PART_RESIZE if resize else strings.STEP_CHANGE_PART_OF
        return self.attempt(
            label.format(connector_id),
            lambda: devices.ops_change_part(
                self.project, connector_id, part_id, resize=resize, regender=regender
            ),
        )

    def delete_connector(self, connector_id: str) -> bool:
        return self.attempt(
            strings.STEP_DELETE.format(connector_id),
            lambda: devices.ops_delete_connector(self.project, connector_id),
        )

    def set_pin(self, connector_id: str, pin_id: str, **changes: object) -> bool:
        return self.attempt(
            strings.STEP_EDIT_PIN.format(f"{connector_id}.{pin_id}"),
            lambda: devices.ops_set_pin(self.project, connector_id, pin_id, **changes),
        )

    def rename_pin(self, connector_id: str, old: str, new: str) -> bool:
        return self.attempt(
            strings.STEP_RENAME_PIN.format(f"{connector_id}.{old}", new),
            lambda: devices.ops_rename_pin(self.project, connector_id, old, new),
        )

    def add_pins(
        self, connector_id: str, pin_ids: list[str] | None = None, *, after: str | None = None
    ) -> bool:
        return self.attempt(
            strings.STEP_ADD_PIN.format(connector_id),
            lambda: devices.ops_add_pins(self.project, connector_id, pin_ids, after=after),
        )

    def delete_pins(self, connector_id: str, pin_ids: list[str]) -> bool:
        return self.attempt(
            strings.STEP_DELETE_PINS.format(", ".join(pin_ids), connector_id),
            lambda: devices.ops_delete_pins(self.project, connector_id, pin_ids),
        )

    def paste_pin_rows(
        self, connector_id: str, rows: list[dict[str, str]], label: str, *, replace: bool = False
    ) -> bool:
        return self.attempt(
            label,
            lambda: devices.ops_paste_rows(self.project, connector_id, rows, replace=replace),
        )

    def set_pin_contacts(
        self, connector_id: str, pin_ids: list[str], contact_part: str | None
    ) -> bool:
        """The cable contact of several pins of a box connector, as one undo step."""
        name = (
            self.project.connectors[connector_id].name
            if connector_id in self.project.connectors
            else connector_id
        )
        return self.attempt(
            strings.STEP_SET_CONTACTS.format(
                strings.DV_N_PINS[0 if len(pin_ids) == 1 else 1].format(len(pin_ids)), name
            ),
            lambda: devices.ops_set_contacts(self.project, connector_id, pin_ids, contact_part),
        )

    def fill_pins(
        self, connector_id: str, pin_ids: list[str], type_id: str, *, fixed: bool
    ) -> bool:
        return self.attempt(
            strings.STEP_FILL_PINS.format(", ".join(pin_ids), type_id),
            lambda: devices.fill_from_type(
                self.project, connector_id, pin_ids, type_id, fixed=fixed
            ),
        )

    def assign_pins(
        self, connector_id: str, pin_ids: list[str], interface_id: str, signals: list[str] | None
    ) -> bool:
        return self.attempt(
            strings.STEP_ASSIGN_PINS.format(", ".join(pin_ids), interface_id),
            lambda: devices.ops_assign_pins(
                self.project, connector_id, pin_ids, interface_id, signals
            ),
        )

    def assign_port(self, connector_id: str, port: str, interface_id: str) -> bool:
        """Put an interface on a named port of a fixed pinout: its pins are locked to it (D-237)."""
        return self.attempt(
            strings.STEP_ASSIGN_PORT.format(port=port, interface=interface_id),
            lambda: devices.ops_assign_port(self.project, connector_id, port, interface_id),
        )

    def unassign_pins(self, connector_id: str, pin_ids: list[str]) -> bool:
        return self.attempt(
            strings.STEP_UNASSIGN_PINS.format(", ".join(pin_ids), connector_id),
            lambda: devices.ops_unassign_pins(self.project, connector_id, pin_ids),
        )

    def add_part(self, pair: bool, **fields: object) -> str | None:
        """A new connector part (and its mating half): pending and unverified, never approved."""
        try:
            ops = (
                devices.ops_add_part_pair(self.project, **fields)  # type: ignore[arg-type]
                if pair
                else devices.ops_add_part(self.project, **fields)  # type: ignore[arg-type]
            )
        except (HarnessError, ValidationError) as exc:
            self.message.emit(_plain(exc), False)
            return None
        pid = str(fields.get("part_id", ""))
        return pid if self.run(strings.STEP_ADD_PART.format(pid), ops) else None

    def add_interface_type(self, **fields: object) -> str | None:
        try:
            ops = devices.ops_add_interface_type(self.project, **fields)  # type: ignore[arg-type]
        except (HarnessError, ValidationError) as exc:
            self.message.emit(_plain(exc), False)
            return None
        tid = str(fields.get("type_id", ""))
        return tid if self.run(strings.STEP_ADD_TYPE.format(tid), ops) else None

    def add_interface_between(self, type_id: str, from_unit: str, to_unit: str) -> bool:
        try:
            ops, iid = edit.ops_add_interface(self.project, type_id, from_unit, to_unit)
        except HarnessError as exc:
            self.message.emit(str(exc), False)
            return False
        if self.run(strings.STEP_ADD_INTERFACE, ops, message=strings.IF_ADDED.format(iid)):
            self.select("interface", iid)
            return True
        return False

    # ---- generation --------------------------------------------------------------------------

    def generation_status(self) -> str:
        return generation_status(self.project)

    def outputs_folder(self) -> Path | None:
        return None if self.root is None else self.root / DEFAULT_FOLDER

    def outputs_state(self) -> str:
        """Quick stale check (model hashes only); the CLI and verifier check file contents."""
        folder = self.outputs_folder()
        if folder is None:
            return "unsaved"
        return outputs_status(self.project, folder).state

    # ---- change control ----------------------------------------------------------------------

    def set_marks(self, marks: dict[str, str]) -> None:
        self.diff_marks = dict(marks)
        self.marksChanged.emit()

    def apply_change(self, plan: ReleasePlan, message: str) -> bool:
        """Run a review, release or new-revision plan as one undoable step."""
        if not plan.ok:
            self.message.emit(plain_blocker(plan.blockers[0].message), False)
            return False
        return self.run(plan.label, plan.ops, message=message)

    @staticmethod
    def plan_problems(plan: GenerationPlan) -> int:
        """Errors and warnings the plan carries; a plan with any is never "up to date"."""
        return sum(f.severity in ("error", "warning") for f in plan.report.findings)

    @property
    def state_token(self) -> tuple[int, int]:
        """Changes with every edit and every opened project (to tell if a slow job went stale)."""
        return (self._installs, self.history.revision)

    def apply_generation(
        self, plan: GenerationPlan, planned_at: tuple[int, int] | None = None
    ) -> bool:
        """Apply a plan. A plan made for an earlier state of the project (`planned_at` is the
        `state_token` it was made at) is refused: it could undo or overwrite later edits."""
        stale = planned_at is not None and planned_at != self.state_token
        if not stale:  # the inputs the plan saw must be the ones it would be applied to
            stale = input_hash(edit.clone_with(self.project, plan.ops)) != plan.record.input_hash
        if stale:
            self.message.emit(strings.GEN_STALE, False)
            return False
        errors = len(plan.report.errors)
        if plan.empty and not self.plan_problems(plan):
            if not self.project.interfaces:
                self.message.emit(strings.GEN_NO_INTERFACES, False)
                return True
            self.message.emit(strings.GEN_UP_TO_DATE, False)
            return True
        message = strings.GEN_WITH_ERRORS.format(errors) if errors else plan.report.plain_summary()
        return self.run(strings.STEP_GENERATE, plan.ops, message=message)

    def apply_import(self, plan: ImportPlan) -> bool:
        n = plan.ok_count
        return self.run(
            strings.STEP_IMPORT.format(n),
            plan.ops,
            message=strings.IMPORTED.format(n, "s" if n != 1 else ""),
        )

    # ---- project files -----------------------------------------------------------------------

    def _install(
        self, project: Project, root: Path | None, lock: ProjectLock | None, sample: bool = False
    ) -> None:
        if self._lock is not None and self._lock is not lock:
            self._lock.release()
        self._installs += 1
        self._journal_generation += 1  # a write still waiting belongs to the project left behind
        self._journal_again = False
        self.project = project
        if root is not None and project.extensions is None and (root / "extensions").is_dir():
            attach_extensions(project, root)  # a project restored from the journal has none yet
        apply_ops(project, edit.ops_autoplace(project))  # positions for units saved without any
        self.history = History(project)
        self._saved_revision = 0
        self.root = root
        self.sample = sample
        self._lock = lock
        self._fingerprint = disk_fingerprint(root) if root is not None else None
        self._kept_fingerprint = None
        self.selection = None
        if self.selected_end is not None:
            self.selected_end = None
            self.endSelectionChanged.emit()
        self.end_connect()
        self.journal_error_shown = False
        self.diff_marks = {}
        self.wait_drc()
        self._drc_raw, self._drc_token = [], None
        self.drc_error = self._drc_failed_token = None
        self._drc_version += 1
        self.changed.emit(Delta(full=True))
        self.selectionChanged.emit()
        self.stateChanged.emit()
        self._schedule_drc()

    def open_sample(self) -> None:
        self.read_only_cause = None
        self._install(mini3(), None, None, sample=True)

    def new_project(self, folder: Path, name: str) -> None:
        folder = Path(folder)
        if folder.exists() and any(folder.iterdir()):
            raise HarnessError(strings.CHOOSE_EMPTY_NEW)
        project = start_project(name)  # one harness that branches by default (D-247)
        journal.start(project, "New project.")  # the journal of a project you make is kept
        folder.mkdir(parents=True, exist_ok=True)
        lock = ProjectLock(folder)
        lock.acquire()
        try:
            save_project(project, folder)
        except Exception:
            lock.release()
            raise
        self.read_only_cause = None
        self._install(project, folder, lock)

    def open_path(
        self, folder: Path, *, read_only: bool = False, upgrade: bool = False
    ) -> LoadResult:
        """Open a project folder. A project in an older file format is never upgraded without being
        asked (plan 2.3): `upgrade=True` is the answer *Upgrade* (backup, record, check, undo on
        any difference: `core.io.upgrade`); otherwise it is open read-only. `read_only=True` is the
        answer *Open read-only* of the upgrade question or of the window that says the project is
        open in another window; `read_only_cause` keeps which reason applies, for the banner."""
        folder = Path(folder)
        lock: ProjectLock | None = None
        self.open_note = None
        self.upgraded = None
        cause = "in_use" if read_only else None  # (an older format says so below)
        if not (folder / "project.json").is_file():
            load_project(folder)  # says in plain words why this is not a project; nothing is left
        if not read_only:  # behind: a lock file would be written into a folder that is no project
            lock = ProjectLock(folder)
            try:
                lock.acquire()  # raises ProjectLockedError if open elsewhere
            except SaveError as exc:  # read-only media or no permission: reading is still possible
                lock, read_only, cause = None, True, "no_lock"
                self.open_note = strings.OPEN_NO_LOCK.format(exc)
        try:
            if upgrade and not read_only:
                self.upgraded = upgrade_project(folder)
            result = load_project(folder)
        except Exception:
            if lock:
                lock.release()
            raise
        if result.project.read_only:
            read_only, cause = True, "newer"  # (the loader reads a newer format read-only)
        if result.project.migrated_from is not None:
            # an older format is only read until the person agrees to upgrade; the note is also
            # given when the answer was *Open read-only* (end-to-end test of 2.0.0rc1)
            read_only, cause = True, "older"
            self.open_note = self.open_note or strings.OPEN_OLD_FORMAT.format(
                old=result.project.migrated_from
            )
        if read_only:
            result.project.read_only = True
        self.read_only_cause = cause if read_only else None  # (a reload or a restore keeps it)
        self._install(result.project, folder, lock)
        return result

    @property
    def read_only_banner(self) -> str:
        """The words of the banner of a read-only project: the reason that applies."""
        old = self.project.migrated_from
        if self.read_only_cause == "older" and old is not None:
            return strings.OPEN_OLD_FORMAT.format(old=old)
        return {
            "newer": strings.BANNER_READ_ONLY_NEWER,
            "in_use": strings.BANNER_READ_ONLY_IN_USE,
            "no_lock": strings.BANNER_READ_ONLY_NO_LOCK,
        }.get(self.read_only_cause or "", strings.BANNER_READ_ONLY)

    def journal_available(self) -> bool:
        return (
            self.root is not None
            and has_journal(self.root)
            and journal_differs_from_disk(self.root)
        )

    def journal_base_changed(self) -> bool:
        """True if the project files changed (for example by a Git pull) after the journal was
        started: restoring it would carry the old state over the newer files."""
        if self.root is None or self._fingerprint is None:
            return False
        try:
            payload = json.loads(journal_path(self.root).read_text(encoding="utf-8"))
            base = payload.get("base_fingerprint")
        except OSError, ValueError, AttributeError:
            return False
        return isinstance(base, str) and base != self._fingerprint

    def restore_journal(self) -> bool:
        if self.root is None:
            return False
        res = read_journal(self.root)
        if res is None:
            return False
        res.project.read_only = res.project.read_only or self.read_only  # never opens up a session
        keep_root, keep_lock = self.root, self._lock
        self._install(res.project, keep_root, keep_lock)
        self._saved_revision = -1  # restored state differs from disk: stays dirty
        self.stateChanged.emit()
        return True

    def discard_journal(self) -> None:
        if self.root is not None and self._lock is not None:  # only our own; not another window's
            self.stop_journal()  # a pending autosave would write the discarded changes again
            clear_journal(self.root)

    def start_journal(self) -> bool:
        """Give the open project a change journal and save it. False when it has one already."""
        if self.root is None:
            raise NeedSaveAs(strings.NO_FOLDER_YET)
        if not journal.start(self.project):
            return False
        self.save()
        return True

    def save(self) -> None:
        if self.root is None:
            raise NeedSaveAs(strings.NO_FOLDER_YET)
        save_project(self.project, self.root, expected_fingerprint=self._fingerprint)
        self._after_save()

    def save_as(self, folder: Path) -> list[str]:
        """Write the project into a new, empty folder and work there from now on. The project's
        `device-libraries.json` comes along with its paths rewritten for the new place (D-240);
        the sentences returned say what could not come along (the save itself is done)."""
        folder = Path(folder)
        if (folder / "project.json").exists():
            raise HarnessError(strings.FOLDER_HAS_PROJECT)
        if folder.exists() and any(folder.iterdir()):
            raise HarnessError(strings.CHOOSE_EMPTY)
        folder.mkdir(parents=True, exist_ok=True)
        lock = ProjectLock(folder)
        lock.acquire()
        was_read_only = self.project.read_only
        self.project.read_only = False
        try:
            save_project(self.project, folder, allow_inconsistent=self.project.recovered)
        except Exception:
            self.project.read_only = was_read_only
            lock.release()
            raise
        notes: list[str] = []
        if self.root is not None:  # the device libraries of the project, named from the new place
            try:
                library_pointer.copy_pointer(self.root, folder)
            except (HarnessError, OSError) as exc:
                notes.append(
                    strings.SAVE_AS_POINTER_FAILED.format(file=library_pointer.FILE, why=exc)
                )
        owned = self._lock is not None
        if self._lock:
            self._lock.release()
        if self.root is not None and owned:  # a read-only copy must not delete the other's journal
            self.stop_journal()
            clear_journal(self.root)
        self._lock, self.root, self.sample = lock, folder, False
        self.read_only_cause = None
        self._after_save()
        return notes

    def _after_save(self) -> None:
        self._fingerprint = disk_fingerprint(self.root) if self.root else None
        self._kept_fingerprint = None
        self._saved_revision = self.history.revision
        if self.root is not None:
            self.stop_journal()
            clear_journal(self.root)
        self.projectSaved.emit()
        self.stateChanged.emit()

    def disk_changed(self) -> bool:
        """The files differ from what was loaded or saved, and the user has not already said
        "keep my version" for exactly this state of the files."""
        if self.root is None or self._fingerprint is None:
            return False
        now = disk_fingerprint(self.root)
        return now != self._fingerprint and now != self._kept_fingerprint

    def keep_mine(self) -> None:
        """Remember the current state of the files as seen and refused, so it is not asked again."""
        self._kept_fingerprint = disk_fingerprint(self.root) if self.root is not None else None

    def reload(self) -> LoadResult | None:
        if self.root is None:
            return None
        folder, lock = self.root, self._lock
        result = load_project(folder)
        result.project.read_only = result.project.read_only or self.read_only
        self._install(result.project, folder, lock)
        return result

    def release(self) -> None:
        self.stop_journal()
        self._drc_timer.stop()
        self.wait_drc()
        worker = self._journal_worker
        if worker is not None and not worker.wait(RELEASE_WAIT_MS):
            _ABANDONED.append(worker)  # never destroy a live thread
        self._journal_worker = None
        for w in self._retired:  # the helper is dead; this ends at once unless the check runs here
            w.wait(RELEASE_WAIT_MS)
        _ABANDONED.extend(w for w in self._retired if w.isRunning())  # never destroy a live thread
        self._retired = []
        if self._lock:
            self._lock.release()
            self._lock = None

    # ---- autosave journal --------------------------------------------------------------------

    def _schedule_journal(self) -> None:
        if self.root is not None and not self.read_only:
            self._timer.start()

    def _journal_wanted(self) -> bool:
        return self.root is not None and not self.read_only and self.dirty

    def _journal_tick(self) -> None:
        """The pause after an edit is over: write the journal in the background (one write at a
        time; an edit that comes meanwhile asks for one more when it ends)."""
        root = self.root
        if root is None or not self._journal_wanted():
            return
        if self._journal_worker is not None:
            self._journal_again = True
            return
        snapshot = edit.clone_with(self.project, [])
        snapshot.quarantine = list(self.project.quarantine)
        snapshot.quarantine_files = dict(self.project.quarantine_files)
        worker = JournalWorker(
            snapshot,
            root,
            self._fingerprint,
            self._journal_lock,
            self._journal_generation,
            lambda: self._journal_generation,
        )
        worker.finished.connect(self._journal_done)
        self._journal_worker = worker
        _start_worker(worker)

    def _journal_done(self) -> None:
        worker = self._journal_worker
        if worker is None or not worker.completed:
            return
        self._journal_worker = None
        worker.wait()
        if worker.error is not None:
            self._journal_failed(worker.error)
        if self._journal_again:
            self._journal_again = False
            self._journal_tick()

    def _journal_failed(self, why: str) -> None:
        if not self.journal_error_shown:
            self.journal_error_shown = True
            self.message.emit(strings.AUTOSAVE_FAILED.format(why), False)
            self.stateChanged.emit()  # the status line stops promising an autosave

    def stop_journal(self) -> None:
        """No journal write begins from now on, and one that has begun is finished: call it before
        the journal is cleared, or a late write would bring back what was saved or discarded."""
        self._timer.stop()
        self._journal_again = False
        self._journal_generation += 1
        with self._journal_lock:
            pass

    def write_journal_now(self) -> None:
        """Write the journal here and now (the editor itself lets `_journal_tick` do it in the
        background; tests and a caller that needs the file at once use this)."""
        root = self.root
        if root is None or not self._journal_wanted():
            return
        self._journal_generation += 1  # a write for an earlier state must not come after this one
        with self._journal_lock:
            try:
                write_journal(self.project, root, base_fingerprint=self._fingerprint)
            except (HarnessError, ValueError) as exc:  # ValueError: text that cannot be encoded
                self._journal_failed(str(exc) if isinstance(exc, HarnessError) else strings.SAVE_BAD_TEXT)  # fmt: skip

    def wait_journal(self, timeout_ms: int = 10000) -> bool:
        """Wait, keeping the event loop going, until the journal write that is running (and the
        one it asked for) is over. For tests and benchmarks; the window never needs it."""
        clock = QElapsedTimer()
        clock.start()
        while self._journal_worker is not None and clock.elapsed() < timeout_ms:
            self._journal_worker.wait(5)
            QCoreApplication.processEvents()
        QCoreApplication.processEvents()
        return self._journal_worker is None

    # ==== Checks view support (ux/checks): added methods only, nothing above changes ==============

    _rule_cache: tuple[tuple[int, int, int, int], list[by_rule.RuleResult]] | None = None

    def drc_busy(self) -> bool:
        """A check is running or about to start (the editor waits a moment after the last edit)."""
        return self._drc_worker is not None or self._drc_timer.isActive()

    def drc_has_result(self) -> bool:
        """At least one check of this project has finished (it may be out of date)."""
        return self._drc_token is not None

    def drc_rule_results(self) -> list[by_rule.RuleResult]:
        """One result per design rule (pass, fail, not checked, pending), grouped from the findings
        this controller already holds, so no rule runs twice. Built once per finished check; while a
        check is running or out of date the last finished one is returned (an empty list before
        the first). Never computed from findings that no longer match the project."""
        if self.drc_current:
            key = self.findings_key()
            if self._rule_cache is None or self._rule_cache[0] != key:
                self._rule_cache = (key, by_rule.run_by_rule(self.project, self.findings()))
        elif self._rule_cache is not None and self._rule_cache[0][0] != self._installs:
            self._rule_cache = None  # another project was opened: its rules say nothing about this
        return self._rule_cache[1] if self._rule_cache is not None else []

    def reload_extensions(self) -> None:
        """Read the project's extensions folder again (a file changed, a plug-in was trusted or
        trust was taken back) and run the check, so the rules in force are the ones listed."""
        if self.project.extensions is not None:
            refresh_extensions(self.project)
        elif self.root is not None and (self.root / "extensions").is_dir():
            attach_extensions(self.project, self.root)
        self.stateChanged.emit()
        self.check_now()

    def check_now(self) -> None:
        """Start the design rule check without waiting for the pause after an edit."""
        self._drc_timer.stop()
        self._start_drc()
        self.drcStateChanged.emit()

    def cancel_check(self) -> None:
        """Stop the running (or scheduled) check; the results stay out of date until the next one."""
        self._drc_timer.stop()
        self.wait_drc()
        self.drcStateChanged.emit()

    # ==== Canvas state support (ux/cstate): added members only, nothing above changes =============

    problemsRequested = Signal(str)  # object ID: show the Problems list filtered to that object
    whyRequested = Signal(str, str)  # kind ("interface" | "unit" | "connector"), id: show why

    _locks_cache: tuple[tuple[int, int, int], lockview.Locked] | None = None
    _state_cache: tuple[tuple[object, ...], StateIndex] | None = None

    def locked_objects(self) -> lockview.Locked:
        """Which objects a release locks, (kind, id) -> the harnesses (ID, revision) that lock
        it; worked out once per model revision (a canvas asks for it on every change)."""
        key = (self._installs, self.history.revision, id(self.project))
        if self._locks_cache is None or self._locks_cache[0] != key:
            self._locks_cache = (key, lockview.locked_objects(self.project))
        return self._locks_cache[1]

    def state_index(self) -> StateIndex:
        """Problems, pending values, not-checked, auto-filled connectors and locks of every unit
        and link, as an index (see `canvas_state`); rebuilt only when the findings, the check
        result or the model changed, so asking for it is cheap."""
        checked = self.drc_has_result() and self.drc_error is None
        key = (self.findings_key(), checked)
        if self._state_cache is None or self._state_cache[0] != key:
            index = build_index(
                self.project, self.open_findings(), self.locked_objects(), checked=checked
            )
            self._state_cache = (key, index)
        return self._state_cache[1]

    def request_problems(self, object_id: str) -> None:
        """A badge on the canvas was clicked: ask the window to show Problems for this object."""
        self.problemsRequested.emit(object_id)

    def request_why(self, kind: str, ident: str) -> None:
        """ "Why?" on the canvas: ask the window to show why this link, unit or connector is so."""
        self.whyRequested.emit(kind, ident)

    # ==== Connections (M2 of the workshop feedback): two connectors joined pin to pin ===========

    def select_link(self, link_id: str | None) -> None:
        """Pick a connection (the tree and the diagram show it); None puts it down. Picking a
        device or an interface puts the connection down, and the other way round."""
        if link_id is not None and link_id not in self.project.links:
            link_id = None
        if link_id is not None:
            self._set_selection((), None)
            self.select_end(None)
        if link_id != self.selected_link:
            self.selected_link = link_id
            self.linkSelectionChanged.emit()

    def add_link(
        self,
        a_connector: str,
        b_connector: str,
        pairs: list[tuple[str, str]],
        name: str = "",
        roles: Mapping[tuple[str, str], str] | None = None,
        first: Sequence[Op] = (),
    ) -> str | None:
        """Join two connectors with these pairs (and give pins their roles) as one undo step.
        `first` are operations that come before (connectors added in the connection window).
        Returns the link ID, or None when it was refused (the reason is a message)."""
        try:
            base = edit.clone_with(self.project, list(first)) if first else self.project
            ops, lid = links.plan_add_link(base, a_connector, b_connector, pairs, name)
            ops = [*first, *links.plan_set_roles(base, roles or {}), *ops]
        except (HarnessError, ValidationError) as exc:
            self.message.emit(_plain(exc), False)
            return None
        text = strings.LINK_ADDED.format(lid, f"{a_connector} - {b_connector}")
        if not self.run(strings.STEP_ADD_LINK.format(lid), ops, message=text):
            return None
        self.select_link(lid)
        return lid

    def edit_link(
        self,
        link_id: str,
        pairs: list[tuple[str, str]],
        name: str,
        roles: Mapping[tuple[str, str], str] | None = None,
    ) -> bool:
        """Change the pairs, the name and the pin roles of a connection (one undo step)."""

        def build() -> list[Op]:
            return [
                *links.plan_set_roles(self.project, roles or {}),
                *links.plan_set_pairs(self.project, link_id, pairs),
                *links.plan_rename_link(self.project, link_id, name),
            ]

        return self.attempt(
            strings.STEP_EDIT_LINK.format(link_id),
            build,
            message=strings.LINK_CHANGED.format(link_id),
        )

    def rename_link(self, link_id: str, name: str) -> bool:
        return self.attempt(
            strings.STEP_RENAME_LINK.format(link_id),
            lambda: links.plan_rename_link(self.project, link_id, name),
            message=strings.LINK_CHANGED.format(link_id),
        )

    def delete_link(self, link_id: str) -> bool:
        return self.attempt(
            strings.STEP_DELETE_LINK.format(link_id),
            lambda: links.plan_delete_link(self.project, link_id),
            message=strings.LINK_DELETED.format(link_id),
        )

    def move_link_end(
        self, link_id: str, end: str, connector_id: str = "", unit_id: str = ""
    ) -> bool:
        """Plug one end ("a" or "b") of a connection into another connector, or into the device
        `unit_id` (the tool then picks the connector), as one undo step: the connection keeps its
        ID and name, its pairs are proposed again. The reason is a message when it is refused."""
        chosen: list[str] = []

        def build() -> list[Op]:
            ops, connector = links.plan_move_link_end(
                self.project, link_id, end, connector_id, unit_id
            )
            chosen.append(connector)
            return ops

        before = self.history.revision
        if not self.attempt(strings.STEP_MOVE_LINK_END.format(link_id), build):
            return False
        if self.history.revision == before:  # (put back on the connector it was on: no step)
            self.message.emit(
                strings.LINK_END_MOVED_NOTHING.format(link=link_id, connector=chosen[0]), False
            )
            return True
        self.message.emit(strings.LINK_END_MOVED.format(link=link_id, connector=chosen[0]), True)
        self.select_link(link_id)
        return True

    def create_harness_from_link(self, link_id: str, splice_part: str | None = None) -> str | None:
        """The one button that makes a harness from a connection (one undo step). Returns the
        harness ID, or None when it was refused. A connection with a junction (format 5) needs the
        splice part the person chose."""
        try:
            ops, hid = links.plan_create_harness(self.project, link_id, splice_part)
        except (HarnessError, ValidationError) as exc:
            self.message.emit(_plain(exc), False)
            return None
        text = strings.LINK_HARNESS_MADE.format(hid, link_id)
        if not self.run(strings.STEP_LINK_HARNESS.format(link_id), ops, message=text):
            return None
        return hid

    # ---- cables drawn by hand: loose ends (M4c of the programme towards 2.0, D-201) -----------

    def select_end(self, connector_id: str | None) -> None:
        """Pick the end of a cable drawn by hand (a cable connector of a harness; the diagram, the
        tree and the inspector show it); None puts it down. Picking a device, an interface or a
        connection puts it down, and the other way round."""
        if connector_id is not None and cable_ends.connector_of(self.project, connector_id) is None:
            connector_id = None
        if connector_id is not None:
            self._set_selection((), None)
            if self.selected_link is not None:
                self.selected_link = None
                self.linkSelectionChanged.emit()
        if connector_id != self.selected_end:
            self.selected_end = connector_id
            self.endSelectionChanged.emit()

    def leave_loose_end(
        self, box_connector_id: str, offset: tuple[float, float] | None = None
    ) -> str | None:
        """A cable from the port `box_connector_id` whose other end stays loose: a new harness
        drawn by hand (`manual_harness.plan_cable_from_port`) and, when the end was let go away
        from where the diagram puts it, its place (`offset`, the mark `pos:`, outside the model
        hash), as one undo step. Returns the ID of the loose end, or None when it was refused
        (the reason is a message)."""
        try:
            made = manual_harness.plan_cable_from_port(self.project, box_connector_id)
        except (HarnessError, ValidationError) as exc:
            self.message.emit(_plain(exc), False)
            return None
        ops = list(made.ops)
        if offset is not None and (abs(offset[0]) >= 1.0 or abs(offset[1]) >= 1.0):
            mark = DiagramMark(
                id=cable_ends.pos_mark(made.loose_id),
                dx=round(offset[0], 1),
                dy=round(offset[1], 1),
            )
            ops.append(Put("diagram_marks", mark))
        text = strings.LOOSE_MADE.format(
            harness=made.harness_id, end=made.loose_id, port=box_connector_id
        )
        if not self.run(strings.STEP_LEAVE_LOOSE.format(box_connector_id), ops, message=text):
            return None
        self.select_end(made.loose_id)
        return made.loose_id

    def plug_loose_end(self, loose_id: str, connector_id: str = "", unit_id: str = "") -> bool:
        """Plug a loose end into the connector `connector_id` of a device, or into the device
        `unit_id` (the connector whose pins pair, `cable_ends.plug_port`), as one undo step: its
        pins are paired by signal name, else by number (`manual_harness.plan_plug_loose_end`), and
        its place on the diagram is forgotten. The reason is a message when it is refused."""
        found = cable_ends.connector_of(self.project, loose_id)
        if found is None:
            self.message.emit(strings.LOOSE_GONE.format(end=loose_id), False)
            return False
        hid = found[0].id
        chosen: list[str] = []

        def build() -> list[Op]:
            box = connector_id or cable_ends.plug_port(self.project, hid, loose_id, unit_id)
            chosen.append(box)
            ops = manual_harness.plan_plug_loose_end(self.project, hid, loose_id, box)
            mark = cable_ends.pos_mark(loose_id)
            if mark in self.project.diagram_marks:
                ops.append(Delete("diagram_marks", mark))
            return ops

        if not self.attempt(strings.STEP_PLUG_LOOSE.format(loose_id), build):
            return False
        self.message.emit(strings.LOOSE_PLUGGED.format(end=loose_id, port=chosen[0]), True)
        self.select_end(loose_id)
        return True

    def unplug(self, connector_id: str) -> bool:
        """Turn a plugged cable connector of a harness made by hand back into a loose end (its pins
        and wires stay, its part goes back to TBD-CONNECTOR; `manual_harness.plan_unplug`), as
        one undo step. A harness made from a connection or by Generate refuses, with the reason."""
        found = cable_ends.connector_of(self.project, connector_id)
        if found is None:
            self.message.emit(strings.LOOSE_GONE.format(end=connector_id), False)
            return False
        hid = found[0].id
        if not self.attempt(
            strings.STEP_UNPLUG.format(connector_id),
            lambda: manual_harness.plan_unplug(self.project, hid, connector_id),
        ):
            return False
        h = self.project.harnesses[hid]
        drawn = any(e.connector_id == connector_id for e in cable_ends.drawn_ends(self.project))
        text = strings.LOOSE_UNPLUGGED if drawn else strings.LOOSE_UNPLUGGED_LISTED
        self.message.emit(text.format(end=connector_id, harness=h.id), True)
        self.select_end(connector_id)
        return True

    def why_not_unplug(self, connector_id: str) -> str:
        """Why the cable connector cannot be unplugged now ("" when it can)."""
        found = cable_ends.connector_of(self.project, connector_id)
        if found is None:
            return strings.LOOSE_GONE.format(end=connector_id)
        try:
            manual_harness.plan_unplug(self.project, found[0].id, connector_id)
        except (HarnessError, ValidationError) as exc:
            return _plain(exc)
        return ""

    def move_loose_end(self, loose_id: str, dx: float, dy: float) -> bool:
        """Remember where a loose end hangs: `dx`, `dy` away from where the diagram puts it (one
        undo step; diagram layout only, no model hash, no written output)."""
        return self.move_mark(cable_ends.pos_mark(loose_id), dx, dy)

    def resolve_loose_end(self, loose_id: str, part_id: str) -> bool:
        """Give a loose end its connector part: the end is decided (role `cable`), plugged into
        nothing (`manual_harness.plan_resolve_loose_end`), as one undo step."""
        found = cable_ends.connector_of(self.project, loose_id)
        if found is None:
            self.message.emit(strings.LOOSE_GONE.format(end=loose_id), False)
            return False
        hid = found[0].id
        return self.attempt(
            strings.STEP_RESOLVE_LOOSE.format(loose_id),
            lambda: manual_harness.plan_resolve_loose_end(self.project, hid, loose_id, part_id),
            message=strings.LOOSE_RESOLVED.format(end=loose_id, part=part_id),
        )

    def pick_branch(self, branch_id: str | None) -> None:
        """Pick a branch point of a cable drawn by hand on the diagram (the inspector shows it);
        None puts it down. Picking a branch point puts down the devices, links and ends."""
        if branch_id is not None:
            self._set_selection((), None)
            self.select_end(None)
            if self.selected_link is not None:
                self.selected_link = None
                self.linkSelectionChanged.emit()
        self.picked_branch = branch_id
        if branch_id is not None:
            self.branchPicked.emit(branch_id)

    def add_leg(
        self,
        harness_id: str,
        box_connector_id: str,
        at: tuple[float, float] | None = None,
        home: Callable[[cable_ends.CableEnd], tuple[float, float]] | None = None,
    ) -> str | None:
        """A cable dragged from a port that a harness drawn by hand plugs into, let go on empty
        ground: a new leg of that harness (`branching.plan_add_leg`: a loose end, its wires and
        the branch point where the legs meet) and, when it was let go away from where the diagram
        puts the new end (`home` says where that is), its place (the mark `pos:`), as one undo
        step. Returns the ID of the new loose end, or None when it was refused (the reason is a
        message)."""
        from harness_design_studio.core import branching
        from harness_design_studio.core.clone import clone_with

        try:
            leg = branching.plan_add_leg(self.project, harness_id, box_connector_id)
        except (HarnessError, ValidationError) as exc:
            self.message.emit(_plain(exc), False)
            return None
        ops = list(leg.ops)
        if at is not None and home is not None:
            trial = clone_with(self.project, ops)
            end = next(
                (e for e in cable_ends.drawn_ends(trial) if e.connector_id == leg.loose_id), None
            )
            if end is not None:
                hx, hy = home(end)
                dx, dy = at[0] - hx, at[1] - hy
                if abs(dx) >= 1.0 or abs(dy) >= 1.0:
                    mark = DiagramMark(
                        id=cable_ends.pos_mark(leg.loose_id), dx=round(dx, 1), dy=round(dy, 1)
                    )
                    ops.append(Put("diagram_marks", mark))
        text = strings.LEG_MADE.format(harness=harness_id, end=leg.loose_id, port=box_connector_id)
        if not self.run(strings.STEP_ADD_LEG.format(harness_id), ops, message=text):
            return None
        self.select_end(leg.loose_id)
        return leg.loose_id

    def join_harnesses(self, keep_id: str, other_id: str, box_id: str) -> bool:
        """Join the harness `other_id` into `keep_id` where both plug into the device connector
        `box_id` (`branching.plan_join_harnesses`, one undo step); the reason is a message when it
        is refused."""
        from harness_design_studio.core import branching
        from harness_design_studio.core.integrity import mating_plugs

        if not self.attempt(
            strings.STEP_JOIN.format(other=other_id, keep=keep_id),
            lambda: branching.plan_join_harnesses(self.project, keep_id, other_id),
        ):
            return False
        left = {hid for hid, _c in mating_plugs(self.project.harnesses.values()).get(box_id, [])}
        text = strings.JOIN_DONE.format(other=other_id, keep=keep_id, box=box_id)
        if len(left) > 1:
            text += strings.JOIN_MORE_LEFT.format(box=box_id, n=len(left))
        self.message.emit(text, True)
        return True

    def rename_cable_end(self, connector_id: str, name: str) -> bool:
        """Give a cable connector of a harness made by hand a name (one undo step)."""
        from harness_design_studio.core.connector_edit import plan_edit_connector

        found = cable_ends.connector_of(self.project, connector_id)
        if found is None:
            self.message.emit(strings.LOOSE_GONE.format(end=connector_id), False)
            return False
        hid = found[0].id
        return self.attempt(
            strings.STEP_EDIT_CONNECTOR.format(connector_id),
            lambda: plan_edit_connector(self.project, hid, connector_id, name=name),
        )

    # ---- the row layout of a connector (format 4, D-251; design of 4.0.0 section 9) ------------
    def set_row_layout(
        self, layout: RowLayout | None, *, part: str | None = None, connector: str | None = None
    ) -> bool:
        """Give a connector part or a box connector these rows (None: remove them), one undo step
        through `row_layout_edit.plan_set_row_layout` (or `plan_clear_row_layout`). A box
        connector without rows of its own that is given the rows of its part keeps none: it takes
        them from the part already."""
        if layout is None:
            return self.clear_row_layout(part=part, connector=connector)
        target = part or connector or ""
        box = self.project.connectors.get(connector or "")
        if box is not None and box.row_layout is None:
            owner = self.project.parts.get(box.part_id)
            if owner is not None and owner.row_layout == layout:
                return True
        return self.attempt(
            strings.STEP_SET_ROWS.format(target),
            lambda: row_layout_edit.plan_set_row_layout(
                self.project, layout, part=part, connector=connector
            ),
            message=strings.ROWS_SET.format(target),
        )

    def clear_row_layout(self, *, part: str | None = None, connector: str | None = None) -> bool:
        """Remove the rows of a part, or the own rows of a box connector (*Back to the part's
        rows*), one undo step."""
        target = part or connector or ""
        label = strings.STEP_BACK_ROWS if connector else strings.STEP_CLEAR_ROWS
        return self.attempt(
            label.format(target),
            lambda: row_layout_edit.plan_clear_row_layout(
                self.project, part=part, connector=connector
            ),
            message=strings.ROWS_CLEARED.format(target),
        )

    def share_rows_with_part(self, connector_id: str, layout: RowLayout | None = None) -> bool:
        """*Use for every connector of this part*: the rows `layout` (default: the connector's own
        rows) move to the connector's part, and the own rows of every box connector of that part
        that equal them are cleared, the connector's own included: one undo step
        (`row_layout_edit.plan_share_with_part`, asked about the project as it would be with these
        rows on the connector)."""
        box = self.project.connectors.get(connector_id)
        part_id = box.part_id if box is not None else ""

        def build() -> list[Op]:
            view = self.project
            if box is not None and layout is not None and layout != box.row_layout:
                c = evolve(box, row_layout=layout)
                view = clone_with(view, [Put("connectors", c)])
            return row_layout_edit.plan_share_with_part(view, connector_id)

        return self.attempt(
            strings.STEP_SHARE_ROWS.format(connector_id, part_id),
            build,
            message=strings.ROWS_SHARED.format(connector_id, part_id),
        )

    def set_device_checked(self, unit_id: str, by: str, on: str, icd: str | None) -> bool:
        """*Mark as checked…* (format 5, design of 5.0.0 section 8.2): the device was checked by
        `by` on `on` against `icd` (None: the ICD its connectors name), with the SHA-256 of what
        it is now; one undo step (`device_check.plan_set_device_checked`)."""
        return self.attempt(
            strings.STEP_DEVICE_CHECKED.format(unit_id),
            lambda: (
                device_check.plan_set_device_checked(
                    self.project, unit_id, by=by, on=on, icd=icd
                ).ops
            ),
            message=strings.DEVICE_CHECKED_DONE.format(unit_id),
        )

    def clear_device_checked(self, unit_id: str) -> bool:
        """*Clear the check*: the device is not checked; one undo step."""
        return self.attempt(
            strings.STEP_DEVICE_CHECK_CLEARED.format(unit_id),
            lambda: device_check.plan_clear_device_checked(self.project, unit_id),
            message=strings.DEVICE_CHECK_CLEARED.format(unit_id),
        )

    def layout_notes(self) -> list[Issue]:
        """The notes of the check of the row layouts (`row_layout_pins_outside`, design of 4.0.0
        section 4.3): not findings of a rule (a spare contact outside the rows is no mismatch), so
        the Problems panel lists them beside the findings. Worked out once per change; none for a
        project without a layout."""
        key = self.findings_key()
        if self._notes_cache is None or self._notes_cache[0] != key:
            notes = [i for i in row_layout_issues(self.project) if i.severity == "info"]
            self._notes_cache = (key, notes)
        return self._notes_cache[1]

    def check_notes(self) -> list[Issue]:
        """The infos of format 5 that are no finding of a rule, so no written file has them
        (design of 5.0.0 sections 5.3, 6.1 and 7.3): `current_not_worked_out` (a net whose
        currents were not worked out, its first wire as the object), `shield_place_not_stated` (a
        pigtail without a place, the shield group) and the review's `link_junction` (a pin joined
        to several pins, the connection). The Problems list shows them as Info rows beside the
        notes of the row layouts. Worked out once per change; none for a project without pin
        currents, pigtail ends or junctions."""
        key = self.findings_key()
        if self._infos_cache is None or self._infos_cache[0] != key:
            p = self.project
            notes = [
                i for i in (*current_issues(p), *shield_place_issues(p)) if i.severity == "info"
            ]
            notes += [
                Issue("info", f.code, f.message, None, f.link_id)
                for f in links.check_links(p)
                if f.severity == "info"
            ]
            self._infos_cache = (key, notes)
        return self._infos_cache[1]


def reason_of(exc: BaseException) -> str:
    """The first line of an error as a reason a person can read (never a traceback)."""
    lines = (_plain(exc) or type(exc).__name__).strip().splitlines()
    return lines[0] if lines else type(exc).__name__


def _plain(exc: BaseException) -> str:
    """One readable line from an exception (pydantic errors list field problems, no values)."""
    errors = getattr(exc, "errors", None)
    if callable(errors):
        parts = [str(e.get("msg", "")).removeprefix("Value error, ") for e in errors()]
        return "; ".join(p for p in parts if p) or strings.INVALID_VALUE
    return str(exc)
