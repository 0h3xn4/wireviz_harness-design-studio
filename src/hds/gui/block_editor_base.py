# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The state of the block diagram editor on the System tab and what every part of it needs.

The editor (`hds.gui.block_editor.BlockEditor`) is built in layers, one class per module, each on
top of the one below it; a layer calls only itself and the layers below it:

    EditorBase          hds.gui.block_editor_base      the state and the signals, the head, the
                                                       selection, messages, the harnesses of the
                                                       folder against the plan, the undo steps
    CanvasCommands      hds.gui.block_canvas_commands  the edits of the diagram: add, link,
                                                       delete, align, copy, cut, paste, lines
                                                       and bends
    HarnessCommands     hds.gui.block_harness_commands the harnesses of the links: Show, open,
                                                       New harness…, Implement, a drag from a
                                                       port
    PortCommands        hds.gui.block_port_commands    the ports of a block: the connectors of
                                                       its library device; a rename and the
                                                       sidecars that follow it; Add copies…,
                                                       Insert subsystem…
    DiagramFileCommands hds.gui.block_file_commands    the file: lock, read, read again, write
                                                       at once, close; the types of the
                                                       project; the pictures (Export picture…,
                                                       Copy as picture)
    EditorActions       hds.gui.block_editor_actions   the actions, the Diagram menu, the
                                                       toolbar, Export list, Import list and
                                                       Check
    BlockEditor         hds.gui.block_editor           the widgets and the signals of the editor

`EditorBase` names the widgets and the state that `BlockEditor.__init__` makes, so that each
layer knows them. The Properties at the right are `hds.gui.block_properties`."""

from __future__ import annotations

import contextlib
import fnmatch
import os
import time
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QPainter, QPaintEvent, QUndoCommand, QUndoStack
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QToolBar,
    QToolButton,
    QWidget,
)

from hds import block_edit, project_rename
from hds.adapter import HarnessView
from hds.block_changes import change_marks, changed_keys, compare, removed_words
from hds.block_highlight import (
    harness_links,
)
from hds.block_outputs import ChangeMarks, Faint, LinkStatus, list_rows
from hds.block_ports import Port, block_ports
from hds.block_tie import TieOffer
from hds.block_verify import (
    ANY,
    DONE,
    LINES_MISSING,
    OPEN,
    STARTED,
    Verification,
    VerifyCache,
    link_status,
    short,
)
from hds.blocks import BLOCK_TYPES, FILE_NAME, RIGHT_ANGLE, STRAIGHT, DeviceNames, Diagram
from hds.config import KINDS_DIR, Config, load_config
from hds.connection_list import ViewCache
from hds.files import FileLock, disk_message
from hds.gui import block_editor_head as head
from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.block_canvas import BlockCanvas
from hds.gui.block_canvas_items import kind_of, name_of
from hds.gui.block_highlight import (
    BOUNDARY,
    CHANGED,
    FROM_HARNESSES,
    Highlight,
    Lit,
    lit,
    open_links,
)
from hds.gui.block_properties import Properties, type_text
from hds.gui.carry_dialog import ask_carry, files_text
from hds.gui.dialogs import MessageBox, ReportDialog
from hds.gui.harness_reading import HarnessReading, many_harnesses
from hds.gui.plan_reading import PlanReading
from hds.library import Library, restore_checked
from hds.ods import (
    results_short,
    results_summary,
)
from hds.project_status import CONFIG_FOLDER
from hds.vocabulary import Types

STEM = FILE_NAME.removesuffix(".yaml")  # the outputs: system.blocks.svg, .png, .ods, ...

ALL = ""  # the Show choice "All models" (None is the plan)
TITLE_CHARS = 24  # the title of the diagram keeps about this many letters (VIS2-04)
STATE_CHARS = 8  # the state line beside it may shrink to this many, ending in "…"


def selected_words(keys: Sequence[str]) -> str:
    """What is selected, in words with the right plural: "nothing is", "1 block", "2 blocks of
    3 items" (Link selected blocks, R86)."""
    if not keys:
        return S.BLK_SELECTED_NONE

    def count(forms: tuple[str, str], n: int) -> str:
        return forms[0 if n == 1 else 1].format(n=n)

    blocks = sum(1 for k in keys if kind_of(k) == "block")
    if blocks == len(keys):
        return count(S.BLK_N_BLOCKS, blocks)
    return S.BLK_SELECTED_OF.format(
        blocks=count(S.BLK_N_BLOCKS, blocks), items=count(S.BLK_N_ITEMS, len(keys))
    )


# the files whose change makes the System tab read the harnesses again: the harnesses and their
# sidecars, the plans, for the written test results, also in the folder of the last export
# (HF3-19), and the config files (the team's words for a test result, plan.json, R143); by
# (folder, name pattern), "*" for each folder in the project folder. The config files of each
# kind of harness, config/kinds/<KIND>/*.json, count too (`folder_key`, CHKI-04)
KEY_FILES = (
    ("", "*.yml"),
    ("", "*.meta.yaml"),
    ("", "*.ods"),
    ("*", "*.ods"),
    ("*", "*.provenance.json"),
    ("config", "*.json"),
)


def _listing(folder: Path) -> list[os.DirEntry[str]]:
    try:
        with os.scandir(folder) as found:
            return list(found)
    except OSError:
        return []


def folder_key(folder: Path) -> tuple[tuple[str, int, int], ...]:
    """The path (from `folder`), time and size of each file of KEY_FILES, by pattern and then
    path. Each folder is listed once and the time and size come with the listing: on Windows
    without opening each file (a glob per pattern and a stat per file held the window 0.3 s on
    Linux and 1 to 2 s on Windows after each change of a project of 400 harnesses, LAG-01)."""
    top = _listing(folder)
    folders: dict[str, list[os.DirEntry[str]]] = {}
    for entry in top:
        with contextlib.suppress(OSError):
            if entry.is_dir():
                folders[entry.name] = _listing(Path(entry.path))
    out = []
    for where, pattern in KEY_FILES:
        found: list[tuple[tuple[str, ...], os.DirEntry[str]]] = []
        if where == "":
            found = [((e.name,), e) for e in top if fnmatch.fnmatch(e.name, pattern)]
        else:
            norm = os.path.normcase(where)
            for name in [n for n in folders if where == "*" or os.path.normcase(n) == norm]:
                found += [
                    ((name, e.name), e) for e in folders[name] if fnmatch.fnmatch(e.name, pattern)
                ]
        for parts, entry in sorted(found, key=lambda f: [os.path.normcase(p) for p in f[0]]):
            with contextlib.suppress(OSError):
                st = entry.stat()
                out.append(("/".join(parts), st.st_mtime_ns, st.st_size))
    out += _kinds_key(folder)
    return tuple(out)


def _kinds_key(folder: Path) -> list[tuple[str, int, int]]:
    """The config files of each kind of harness (`config/kinds/<KIND>/*.json`, read for the
    harnesses of that kind: the plan, the team's words for a test result): a change of the team
    standard of a kind changes the values to fill in and the test results of the head (CHKI-04:
    the head kept the old count). Only when the folder `config/kinds` is there."""
    kinds = folder / "config" / KINDS_DIR
    out: list[tuple[str, int, int]] = []
    if not kinds.is_dir():
        return out
    for kind in sorted(_listing(kinds), key=lambda e: os.path.normcase(e.name)):
        found = [e for e in _listing(Path(kind.path)) if fnmatch.fnmatch(e.name, "*.json")]
        for entry in sorted(found, key=lambda e: os.path.normcase(e.name)):
            with contextlib.suppress(OSError):
                st = entry.stat()
                name = f"config/{KINDS_DIR}/{kind.name}/{entry.name}"
                out.append((name, st.st_mtime_ns, st.st_size))
    return out


def library_names(config: Path) -> DeviceNames:
    """The device names of the connector library of the config folder `config` (none: empty),
    with the device files that cannot be read and why (UPG-12)."""
    from hds.config import ConfigError, library_folder
    from hds.library import LibraryError, devices, load_library

    try:
        folder = library_folder(config) if config.is_dir() else None
        if folder is None or not folder.is_dir():
            return DeviceNames()
        lib = load_library(folder)
    except (ConfigError, LibraryError, OSError):
        return DeviceNames()
    unreadable = {path.stem: why for path, why in lib.problems}
    return DeviceNames((d.name for d in devices(lib)), unreadable)


def write_plan(
    editor: EditorBase, plan: project_rename.Plan, again: bool, back: bool, tie: bool = False
) -> None:
    """Write the sidecars of a rename (R43), or of a Tie by id (`tie`, R54): `again` after an
    Undo, `back` the Undo itself. A file that changed since is left as it is, and the person is
    told (the status bar; a message box for the files left)."""
    try:
        if back:
            done, left = project_rename.undo(plan)
        elif again:
            done, left = project_rename.redo(plan)
        else:
            done, left = project_rename.apply(plan), []
    except OSError as exc:
        where = Path(getattr(exc, "path", None) or exc.filename or editor.folder)
        editor.show_message(S.CARRY_FAILED.format(error=disk_message(exc, where)))
        return
    names = [p.name for p in done]
    if names and tie:
        editor.show_message(
            S.BLK_TIE_UNDONE.format(files=files_text(names))
            if back
            else S.BLK_TIE_DONE.format(n=len(names), files=files_text(names))
        )
    elif names:
        old = plan.changes[0].old
        editor.show_message(
            S.CARRY_UNDONE.format(files=files_text(names), old=old)
            if back
            else S.CARRY_DONE.format(files=files_text(names))
        )
    if left:
        text = S.BLK_TIE_FILES_LEFT if tie else S.CARRY_LEFT
        editor.warn_files(text.format(files=files_text([p.name for p in left])))
    editor.read_harnesses(force=True)
    changes = [c.reverse() if back else c for c in plan.changes if c.path in done]
    if changes:
        editor.sidecars_written.emit(changes)


def write_waiting(editor: EditorBase) -> None:
    """The diagram was written (or did not change): the sidecars of the steps done or undone
    since are written now, in the order of the steps (V645-E-01: they were written before the
    save, which another program's change could refuse)."""
    waiting, editor.files_waiting = editor.files_waiting, []
    wrote = [step.write_files() for step in dict.fromkeys(waiting)]
    if any(wrote):  # the status compares the sidecars as they are now
        _drawn(editor, editor.diagram, list(editor.canvas.selected))


def drop_waiting(editor: EditorBase) -> list[str]:
    """The diagram of the editor is dropped unwritten (read again from the file): the sidecars
    of its waiting steps are not written either; the names of those files."""
    waiting, editor.files_waiting = editor.files_waiting, []
    steps = [s for s in dict.fromkeys(waiting) if s.want != s.carried and s.files is not None]
    return sorted({name for s in steps if s.files is not None for name in s.files.files})


class DiagramStep(QUndoCommand):
    """One change of the diagram: the window shows `before` on undo and `after` on redo.

    The step keeps the selection too (UX-CANVAS-07): Undo selects again what was selected when
    the change was made (after Undo of a delete: the items that came back), Redo what was
    selected when the step was undone; both bring those items into view when they are out of
    it. The first redo (the push) selects `selected` (None: what is still there).

    The sidecars that follow the step (`files`, R43) are written only after the diagram: the
    step waits in `files_waiting` until the editor wrote it (`write_waiting`), so that a save
    that is refused leaves every harness file as it was (V645-E-01)."""

    tie = False  # the sidecars are those of a Tie by id (R54)

    def __init__(
        self,
        window: EditorBase,
        before: Diagram,
        after: Diagram,
        text: str,
        files: project_rename.Plan | None = None,
    ) -> None:
        super().__init__(text)
        self.editor, self.before, self.after = window, before, after
        self.selected: list[str] | None = None
        self.selected_before = list(window.canvas.selected)
        self.files = files
        self.want = False  # the sidecars should hold the change (the step is done)
        self.carried = False  # the sidecars on the disk hold it
        self._applied = False  # written once: a later write is a redo of the plan
        self._pushed = False

    def write_files(self) -> bool:
        """Write the sidecars to what the step wants, when they do not hold it yet (True)."""
        if self.files is None or self.want == self.carried:
            return False
        write_plan(self.editor, self.files, self._applied, not self.want, self.tie)
        self._applied = True
        self.carried = self.want
        return True

    def _wait(self, want: bool) -> None:
        if self.files is not None:
            self.want = want
            self.editor.files_waiting.append(self)

    def redo(self) -> None:
        self._wait(True)
        _drawn(self.editor, self.after, self.selected)
        if self._pushed:
            self.editor.canvas.reveal(self.editor.canvas.selected)
        self._pushed = True

    def undo(self) -> None:
        self._wait(False)
        self.selected = list(self.editor.canvas.selected)
        _drawn(self.editor, self.before, self.selected_before)
        self.editor.canvas.reveal(self.editor.canvas.selected)


def _drawn(editor: EditorBase, diagram: Diagram, selected: list[str] | None) -> None:
    """Show `diagram` in the editor. A drawing that fails still leaves the diagram in the
    editor, so that the save that follows the step writes it (VAL3-13: an error of the drawing
    inside an undo step stopped the save, and the change was lost without a word)."""
    try:
        editor._show(diagram, selected)
    except Exception as exc:  # noqa: BLE001 (any error of the drawing: the data goes first)
        editor.diagram = diagram
        editor.show_message(S.BLK_DRAW_FAILED.format(error=f"{type(exc).__name__}: {exc}"))


class TieStep(DiagramStep):
    """Tie by id (R54): the sidecars of the harnesses tied by name get `harness.implements`.
    The diagram does not change; undo writes the sidecars back as they were, redo as the tie
    left them, each only while it holds what the step left (a sidecar saved since is left as
    it is, and a message box says so)."""

    tie = True


class PortStep(DiagramStep):
    """A change of a port: the files of a library device (and the diagram, when the block gets
    its `library` device; and the sidecars that follow a port rename, `plan`): undo writes the
    device files back as they were, redo as they were after the change (the first redo is the
    change itself, already written). The files are written back only when they still hold what
    the step left, byte for byte: a device edited since (Devices…, Edit device…, an editor) is
    left as it is, and a message box says so (HF2-01, HF2-12). Each replaced or removed device
    file keeps its `.bak`."""

    def __init__(
        self,
        window: EditorBase,
        before: Diagram,
        after: Diagram,
        text: str,
        files: tuple[dict[Path, bytes | None], dict[Path, bytes | None]],
        plan: project_rename.Plan | None = None,
    ) -> None:
        super().__init__(window, before, after, text, plan)
        self.files_before, self.files_after = files

    def _write(self, expect: dict[Path, bytes | None], files: dict[Path, bytes | None]) -> None:
        try:
            _done, left = restore_checked(expect, files)
        except OSError as exc:
            self.editor.warn_files(
                S.BLK_PORT_FILES_FAILED.format(
                    error=disk_message(exc, Path(exc.filename or self.editor.folder))
                )
            )
            return
        if left:
            self.editor.warn_files(
                S.BLK_PORT_FILES_LEFT.format(files=files_text(sorted({p.name for p in left})))
            )

    def redo(self) -> None:
        if self._pushed:
            self._write(self.files_before, self.files_after)
        self.editor.library_changed()
        super().redo()

    def undo(self) -> None:
        self._write(self.files_after, self.files_before)
        self.editor.library_changed()
        super().undo()


CutRecord = tuple[str, Path, block_edit.CutLinks]  # clipboard text, diagram file, what went


class CutStore:
    """The last Cut on the System tab (R87): the clipboard text, the diagram file and what the
    Cut took away. The System tab keeps one store for all the editors it makes, so that the
    Paste after a look at another project still brings the cut links back (HF5-03)."""

    def __init__(self) -> None:
        self.record: CutRecord | None = None


def cut_waiting(
    record: CutRecord | None, path: Path, clip: str, text: str = S.SYS_CUT_WAITING
) -> str | None:
    """The sentence of the status bar when the clipboard holds a Cut of another diagram than
    `path` that took links away: those links come back only in their own project (HF5-03).
    `text` is the sentence (`S.SYS_CUT_WAITING` at a Paste, `S.SYS_CUT_PENDING` when another
    project opens). None when there is no such Cut."""
    if record is None or record[0] != clip or record[1] == path or not record[2].links:
        return None
    ids = [i.id for i in record[2].links]
    k = len(ids)
    return text.format(
        n=k,
        s="" if k == 1 else "s",
        what=", ".join(record[2].names),
        ids=", ".join(ids),
        project=record[1].parent,
    )


class ElidedLabel(QLabel):
    """A one-line label that ends in "…" when it is cut (the folder of the title stopped in the
    middle of a letter: VIS-28); the tooltip has the folder whole. `elide` says where the "…"
    goes."""

    elide = Qt.TextElideMode.ElideRight
    #: shorter forms of the text, each shorter than the one before; the first that fits is
    #: shown whole, else the last ends in "…" (VIS8-01: the parts that give way first go)
    shorter: tuple[str, ...] = ()

    def shown_text(self) -> str:
        width = self.contentsRect().width()
        metrics = self.fontMetrics()
        texts = (self.text(), *self.shorter)
        for text in texts:
            if metrics.horizontalAdvance(text) <= width:
                return text
        return metrics.elidedText(texts[-1], self.elide, width)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        self.style().drawItemText(
            painter,
            self.contentsRect(),
            int(self.alignment()),
            self.palette(),
            self.isEnabled(),
            self.shown_text(),
            self.foregroundRole(),
        )


def file_stamp(path: Path) -> tuple[int, int] | None:
    """When and how large the file `path` was written (None: no file)."""
    try:
        st = path.stat()
    except OSError:
        return None
    return st.st_mtime_ns, st.st_size


def project_library(folder: Path, config: Path | None) -> Library | None:
    """The connector library of the project folder `folder` (its config folder `config`, else
    `config/` in the folder); None: none known or unreadable."""
    from hds.config import ConfigError, library_folder
    from hds.library import LibraryError, load_library

    config = config or (folder / "config")
    try:
        lib = library_folder(config) if config.is_dir() else None
        if lib is not None and lib.is_dir():
            return load_library(lib)
    except (ConfigError, LibraryError, OSError):
        return None
    return None


class EditorBase(QWidget):
    # the widgets and the state that BlockEditor.__init__ makes; every layer uses them
    folder: Path
    path: Path
    config_folder: Callable[[], Path | None]
    read_only: bool
    lock: FileLock | None
    holder: str | None  # who holds the lock of another Workbench
    protected: str | None  # why the file cannot be written here (CHK-B01), None: it can
    # the block types, models and interface types of the project (config/types.json)
    types: Types
    type_actions: list[QAction]  # Add > a block of each type of the project
    types_dialog: QDialog | None
    diagram: Diagram
    undo_stack: QUndoStack
    actions_: dict[str, QAction]
    link_type: QComboBox
    check_dialog: ReportDialog | None
    tie_button: QPushButton | None  # Tie by id… of the Check window (R54)
    ties: TieOffer | None  # what Tie by id… writes (filled by the check)
    check_status: str  # "pass", "warning" or "error": the worst finding of the last check
    _library: DeviceNames | None
    _lib: Library | None | bool  # False: not read yet
    # the status of the planned interfaces (R26): the Show choice, the harnesses of the folder
    # (read when the status is shown) and the result of the comparison
    show_model: QComboBox
    views: list[tuple[str, HarnessView]] | None
    views_error: str | None
    tests_line: str  # the written results of the plans of the folder (R49)
    tests_head: str  # the same, short, for the head: the failed count first (VIS8-01)
    _views_key: tuple[tuple[str, int, int], ...] | None
    _shown_key: tuple[tuple[str, int, int], ...] | None  # the `_views_key` of the status shown
    _view_cache: ViewCache  # a harness is read again only when it changed (R55)
    _plans: PlanReading | None  # the written results of the plans, read beside the window
    _reading: HarnessReading | None  # the first reading of many harnesses, beside the window
    _reading_since: float | None = None  # when that reading started (`head.say_status_in`)
    verification: Verification | None
    _verify: VerifyCache  # the comparison, again only when more than places changed (LAG-01)
    status: dict[str, LinkStatus] | None
    # Highlight (R57): what the person chose (None: nothing), the items it keeps as they are,
    # the toolbar button that says it is on and its menu (a view only: never saved)
    highlight: Highlight | None
    lit_items: Lit | None
    highlight_button: QToolButton
    highlight_menu: QMenu
    # Changed since… (R73): the Git revision and the diagram as it was then (read once, so that
    # an edit is compared at once without Git), and what was removed since (for the state line)
    changes_base: tuple[str, Diagram] | None
    removed_since: tuple[str, ...]
    # the changes that the canvas outlines while Changed since… is on (VIS3-07); else None
    change_marks: ChangeMarks | None
    open_harness: str | None  # the file name of the harness open in the Workbench
    _pinned: dict[str, str]  # block -> the port that a drag chose, for its harness
    _backed_up: bool  # the file as opened is kept in system.blocks.yaml.bak
    _carrying: bool  # the question of a rename is open (R43)
    files_waiting: list[DiagramStep]  # steps whose sidecars wait for the save (V645-E-01)
    # a run of arrow keys (R86): its undo step (None: no run), the stack index after it, how
    # far it moved in all, the first press being pushed (not written yet) and the pause timer
    _nudge_step: DiagramStep | None
    _nudge_at: int
    _nudge_sum: tuple[float, float]
    _nudge_pushing: bool
    _nudge_timer: QTimer
    save_error: str | None  # why the last write failed (None: saved)
    unreadable: str | None  # why the file on disk cannot be read (None: it can, E2E-S-01)
    stamp: tuple[int, int] | None  # the file as read or written last
    disk_text: str | None  # the diagram as read or written last (dump_blocks), None: not yet
    last_message: str
    # the last Cut of the window (R87, HF5-03): kept by the System tab, so that it outlives
    # the editor of one project (another project shown in between)
    cuts: CutStore
    canvas: BlockCanvas
    properties: Properties
    splitter: QSplitter
    # the Properties at the right, or Propose harnesses… in their place (HF10-13, decision D3)
    side: QStackedWidget
    title: ElidedLabel
    counts: ElidedLabel
    lock_row: QWidget
    lock_label: QLabel
    edit_anyway_button: QPushButton
    add_menu: QMenu
    port_menu: QMenu  # Diagram > Port (HF8-14)
    link_menu: QMenu  # Diagram > Link: Straighten link and the redundant pair (HF8-14)
    align_menu: QMenu
    fold_menu: QMenu
    toolbar: QToolBar

    #: a new harness for interfaces of the diagram (`HarnessDoc`) and the project folder
    new_harness_requested = Signal(object, object)

    #: interface ids to add to `harness.implements` of the harness open in the Workbench
    implement_requested = Signal(list)

    #: the path of a harness of the folder to open in the Workbench
    open_harness_requested = Signal(object)

    #: the types of the project were changed (config/types.json, maybe sidecars)
    types_written = Signal()

    #: sidecars of the folder were written to follow a rename (R43): the changed values
    #: (`hds.project_rename.Change`, as they are on disk now)
    sidecars_written = Signal(list)

    #: a message for the status bar of the Workbench
    message = Signal(str)

    #: the undo steps, the saved state or the read-only state changed (the Workbench actions)
    state_changed = Signal()

    # ---- the types of the project ----------------------------------------------------------
    def first_type(self) -> str:
        """The block type that a double-click adds: a flight unit, or the first type offered."""
        offered = [t.key for t in self.types.offered_block_types()]
        return "flight" if "flight" in offered or not offered else offered[0]

    def fill_show_model(self) -> None:
        """Show: the plan, all models, then each model of the project and of the diagram."""
        now = self.show_model.currentData() if self.show_model.count() else None
        self.show_model.clear()
        self.show_model.addItem(S.BLK_SHOW_PLAN, None)
        self.show_model.addItem(S.BLK_SHOW_ALL, ALL)
        used = [m for b in self.diagram.blocks for m in b.models]
        for m in self.types.offered_models(used):
            self.show_model.addItem(m, m)
        self.show_model.setCurrentIndex(max(0, self.show_model.findData(now)))

    def fill_link_types(self) -> None:
        """The type of a new link: the interface types of the project (the one chosen stays
        when it is still there)."""
        now = self.link_type.currentData() if self.link_type.count() else "data"
        self.link_type.clear()
        for t in self.types.offered_interface_types():
            self.link_type.addItem(type_text(t), t.key)
        index = self.link_type.findData(now)
        self.link_type.setCurrentIndex(index if index >= 0 else 0)

    # ---- showing ---------------------------------------------------------------------------
    def _show(self, diagram: Diagram, selected: list[str] | None) -> None:
        if diagram.types is not self.types:  # an undo step keeps the types of now
            diagram = replace(diagram, types=self.types)
        self.diagram = diagram
        errors = self._errors()
        self._compare(errors)
        self._draw(selected)

    def _draw(self, selected: list[str] | None) -> None:
        """Draw the diagram with the status of `_compare` as it is (`_show` without comparing
        the harnesses again: the halo of the open harness, LAG-02)."""
        diagram = self.diagram
        self.change_marks = None
        self.lit_items = self._lit()
        keys = None if self.lit_items is None else self.lit_items.keys
        hl = self.highlight
        boundary = hl.subsystem if hl is not None and hl.kind == BOUNDARY else ""  # CHKF-18
        self.canvas.show_diagram(
            diagram, selected, self.status, self.ports(), keys, self.change_marks, boundary
        )
        self.proposal_follows()
        # the canvas says its selection (`selection_changed`), which fills the side panel: a
        # second fill here took 20-40 ms on 150 links for nothing
        if self.canvas.signalsBlocked():
            self._selection()
        self._update_head()

    # ---- Highlight (roadmap R57) -------------------------------------------------------------
    def open_links(self) -> set[str] | None:
        """The interfaces with no harness yet, or only harnesses with no wire between the two
        blocks (HF5-02), for the model that Show shows (every model for the plan); None while
        the diagram has errors or the harnesses cannot be read."""
        v = self.harness_verification()
        if v is None:
            return None
        return open_links(self.diagram, v, self.model() or None)

    def from_harnesses(self) -> set[str] | None:
        """The links that the harnesses give the highlight on (`harness_links`, R156); None for
        another highlight and while the diagram has errors or the harnesses cannot be read."""
        hl = self.highlight
        if hl is None or hl.kind not in FROM_HARNESSES:
            return None
        return harness_links(self.diagram, hl, self.harness_verification(), self.model() or None)

    def _lit(self) -> Lit | None:
        hl = self.highlight
        if hl is None:
            return None
        if hl.kind == CHANGED:
            base = self.changes_base
            old = base[1] if base is not None and base[0] == hl.rev else Diagram()
            changes = compare(self.folder, hl.rev, old, self.diagram)
            self.removed_since = removed_words(changes)
            # the changed items get the dashed outline of the exported picture, so that they
            # do not look like the unchanged ends of a changed link (VIS3-07)
            self.change_marks = change_marks(changes)
            return lit(self.diagram, hl, changed=changed_keys(changes))
        return lit(self.diagram, hl, self.from_harnesses())

    def highlight_what(self) -> str:
        """What the highlight shows ("Power, Data"; `block_editor_head`)."""
        return head.highlight_what(self)

    def highlight_text(self, names: bool = True) -> str:
        """The state line of the highlight (`block_editor_head`)."""
        return head.highlight_text(self, names)

    def model_not_planned(self) -> bool:
        """Not built yet for a model that no block is planned for (`block_editor_head`)."""
        return head.model_not_planned(self)

    def highlight_faint(self, subsystem: str | None = None) -> Faint | None:
        """The highlight on, for a picture of it (`block_editor_head`)."""
        return head.highlight_faint(self, subsystem)

    def _highlight_marks(self, faint: Faint | None) -> ChangeMarks | None:
        """The marks of a picture of Changed since… (`block_editor_head`)."""
        return head.highlight_marks(self, faint)

    def _mark_highlight(self) -> None:
        """The toolbar button says that a highlight is on (pressed; its tooltip, the head and
        the status bar say what it shows), so that nobody takes the faint items for gone. The
        text stays "Highlight": a longer one pushed New harness off the toolbar (VIS2-03)."""
        button = getattr(self, "highlight_button", None)
        if button is None:
            return
        on = self.highlight is not None
        button.setChecked(on)
        what = self.highlight_what()
        button.setText(S.BLK_HL)
        button.setToolTip(S.BLK_HL_ON_TIP.format(what=what) if on else S.BLK_HL_TIP)

    def head_text(self) -> str:
        """The state at the right of the head (`block_editor_head`)."""
        return head.head_text(self)

    def fill_text(self) -> str | None:
        """The values still to fill in, for the head (`DiagramFileCommands`); None: no count."""
        return None

    def _update_head(self) -> None:
        with contextlib.suppress(RuntimeError):  # the head that Qt is taking down
            title = self.diagram.title or self.folder.resolve().name or str(self.folder)
            self.title.setText(S.SYS_TITLE.format(title=title, folder=self.folder))
            self.title.setToolTip(str(self.folder))
            head.set_head_line(self, head.head_parts(self))
            self._mark_highlight()
            more = head.state_tip(self) + head.status_tip(self)
            if self.tests_line:  # whole, with the plans that are not counted (VIS8-01)
                more += "\n" + self.tests_line + "\n" + S.SYS_TESTS_TIP
            if self.undo_stack.canUndo():
                more += "\n" + S.SYS_UNDO_TIP.format(what=self.undo_stack.undoText())
            self.counts.setToolTip(self.counts.text() + "\n" + more)
            self.counts.setAccessibleDescription(more)  # not the name again (CHK-C06)
            undo, redo = self.actions_["undo"], self.actions_["redo"]
            undo.setToolTip(S.UNDO_TIP.format(what=self.undo_stack.undoText()).strip())
            redo.setToolTip(S.REDO_TIP.format(what=self.undo_stack.redoText()).strip())
            editing = not self.read_only
            for key in (
                "cut",
                "paste",
                "delete",
                *(f"align_{h}" for h in block_edit.ALIGNS),
                *(f"spread_{h}" for h in block_edit.SPREADS),
                "same_size",
                "right_angle",
                "add_subsystem",
                "link",
                "types",
                *(f"add_{k}" for k in BLOCK_TYPES),
            ):
                self.actions_[key].setEnabled(editing)
            for act in self.type_actions:
                act.setEnabled(editing)
            self._enable_for_content()
            self.canvas.editable = editing
            self.properties.setEnabled(editing)
            self.state_changed.emit()

    def _enable_for_content(self) -> None:
        """Grey what has nothing to act on (HF4-21): Cut, Copy, Delete and the Align submenu
        with nothing selected, Select all on an empty diagram, Unfold all with nothing folded,
        and the pictures, New harnesses… and Highlight with no block."""
        d = self.diagram
        editing = not self.read_only
        chosen = bool(self.canvas.selected)
        tops = any(kind_of(k) != "interface" for k in self.canvas.selected)
        for key in ("cut", "delete"):
            self.actions_[key].setEnabled(editing and chosen)
        self.actions_["copy"].setEnabled(chosen)
        for key in (
            *(f"align_{h}" for h in block_edit.ALIGNS),
            *(f"spread_{h}" for h in block_edit.SPREADS),
            "same_size",
        ):
            self.actions_[key].setEnabled(editing and tops)
        self.align_menu.setEnabled(editing and tops)
        has = bool(d.blocks or d.subsystems)
        self.actions_["select_all"].setEnabled(has)
        self.actions_["unfold_all"].setEnabled(editing and any(s.folded for s in d.subsystems))
        for key in ("export", "copy_picture", "new_harnesses", "propose_harnesses"):
            self.actions_[key].setEnabled(bool(d.blocks))
        self.actions_["export_subsystem"].setEnabled(bool(d.subsystems))
        self.highlight_menu.setEnabled(bool(d.blocks))
        # the keys of R86: Tab walks the blocks while there is one (else Tab moves the focus,
        # as everywhere); Link selected blocks with two blocks selected, else its tooltip says
        # what to select
        walkable = bool(self.canvas.walk_order())
        for key in ("next_block", "previous_block", "keep_selected"):
            self.actions_[key].setEnabled(walkable)
        two = len(self.canvas.selected) == 2
        two = two and all(kind_of(k) == "block" for k in self.canvas.selected)
        link = self.actions_["link_selected"]
        link.setEnabled(editing and two)
        link.setToolTip(
            S.BLK_ACTIONS["link_selected"][1] if editing and two else self.link_selected_why()
        )

    def link_selected_why(self) -> str:
        """Why Link selected blocks (R86) does nothing now: what to select."""
        if self.read_only:
            return read_only_text(self)
        return S.BLK_LINK_SELECTED_WHY.format(selected=selected_words(self.canvas.selected))

    def proposal_follows(self) -> None:
        """The diagram or the status was shown again: Propose harnesses…, while it is open,
        follows (`HarnessCommands`)."""

    def _selection(self) -> None:
        ids = self.selected_interfaces()
        self.actions_["new_harness"].setEnabled(bool(ids))
        self.actions_["implement"].setEnabled(bool(ids))
        self.actions_["open_harness"].setEnabled(len(ids) == 1 and bool(self.harnesses_of(ids[0])))
        self.actions_["copies"].setEnabled(self.selected_block() is not None)
        self.actions_["add_port"].setEnabled(self.selected_block() is not None)
        ports = bool(self.device_ports(self.selected_block() or ""))  # HF8-14
        self.actions_["edit_port"].setEnabled(ports)
        self.actions_["remove_port"].setEnabled(ports)
        self.actions_["straighten"].setEnabled(self._bent_link() is not None)
        frames = self.selected_frames()
        folded = {s.name for s in self.diagram.subsystems if s.folded}
        self.actions_["fold"].setEnabled(any(f not in folded for f in frames))
        self.actions_["unfold"].setEnabled(any(f in folded for f in frames))
        self.actions_["redundant_pair"].setEnabled(len(ids) == 2)
        self.actions_["unpair"].setEnabled(any(self.diagram.redundant_partners(i) for i in ids))
        self._enable_for_content()
        self.properties.fill()

    def selected_frames(self) -> list[str]:
        """The subsystem frames of the selection."""
        return [name_of(k) for k in self.canvas.selected if kind_of(k) == "subsystem"]

    def unfold_for(self, keys: list[str]) -> None:
        """Unfold the folded frames that hide the items `keys` (Find, a link to show: R59), as
        one undo step; the status bar says which. Nothing while the diagram is read-only."""
        names = block_edit.hidden(self.diagram, keys)
        if not names or self.read_only:
            return
        after = block_edit.unfold_for(self.diagram, names)
        still = {s.name for s in after.subsystems if s.folded}
        opened = ", ".join(
            s.name for s in self.diagram.subsystems if s.folded and s.name not in still
        )
        step = DiagramStep(self, self.diagram, after, S.BLK_UNDO_UNFOLD.format(names=opened))
        step.selected = list(keys)
        self.undo_stack.push(step)
        self.show_message(S.BLK_UNFOLDED_TO_SHOW.format(names=opened))

    def device_ports(self, block: str) -> list[str]:
        """The ports of `block` that its library device has (those Edit port… and Remove port
        change), in the order of the canvas."""
        return [p.connector for p in self.canvas.ports.get(block, ()) if p.device]

    def selected_block(self) -> str | None:
        """The block when exactly one block and nothing else is selected (None: else)."""
        keys = self.canvas.selected
        if len(keys) == 1 and kind_of(keys[0]) == "block":
            return name_of(keys[0])
        return None

    # ---- the status of the planned interfaces (R26) ----------------------------------------
    def model(self) -> str | None:
        """The Show choice: None for the plan, `ALL` ("") for every model, or a model."""
        data = self.show_model.currentData()
        return None if data is None else str(data)

    def _harness_key(self) -> tuple[tuple[str, int, int], ...]:
        return folder_key(self.folder)

    def read_harnesses(self, force: bool = False) -> None:
        """Read the harnesses of the folder for the status (again only when a file changed, or
        with `force`). The harnesses that the worker reads are waited for first (R225)."""
        self._take_read()
        key = self._harness_key()
        if not force and key == self._views_key and self.views is not None:
            return
        self._views_key = key
        self.views, self.views_error, self.tests_line, self.tests_head = [], None, "", ""
        if not any(name.endswith(".yml") for name, _, _ in key):
            return
        try:
            self.views = self._view_cache.load(self.folder)  # only the changed ones (R55)
        except (OSError, ValueError) as exc:
            self.views_error = str(exc)
            return
        self._read_plans()

    def read_beside(self, diagram: Diagram, always: bool = False) -> None:
        """Read the harnesses of a folder of many in the worker of `HarnessReading` and compare
        them there with `diagram`, the diagram that is shown next (R225): the System tab of a
        big project shows at once, without the status, and `_harnesses_read` shows the status
        when they are read; a folder of few when the status is shown (`always`: beside, SPD-08)."""
        key = self._harness_key()
        if not always and not many_harnesses(key):
            return
        if self._reading is None:
            self._reading = HarnessReading(self._harnesses_read, self)
        elif self._reading.reading:
            self._take_read()
        if diagram.types is not self.types:  # as `_show` shows it
            diagram = replace(diagram, types=self.types)
        self.views, self.views_error, self._views_key, self._shown_key = None, None, None, None
        self.tests_line, self.tests_head = "", ""
        self._reading_since = time.monotonic()
        self._reading.start(key, self.folder, self._view_cache, self._verify, diagram)

    def reading_harnesses(self) -> bool:
        """True while the worker reads the harnesses (the status follows)."""
        return self._reading is not None and self._reading.reading

    def _take_read(self) -> None:
        """Take what the worker read (after waiting for it), as `read_harnesses` would have
        read it when the worker started; a worker that read nothing leaves the reading to
        `read_harnesses` (it raises there as it did before the worker)."""
        read = None if self._reading is None else self._reading.take()
        if read is None or (read.views is None and read.error is None):
            return
        self._views_key = read.key
        self.views, self.views_error = read.views or [], read.error
        self.tests_line, self.tests_head = "", ""
        if read.error is None:
            self._read_plans()

    def _harnesses_read(self) -> None:
        """The worker read the harnesses: the lines show their status (with the comparison of
        the worker when the diagram is still the one it compared). A command that took them
        before may have shown it already: then only a harness saved meanwhile shows it again."""
        since, self._reading_since = self._reading_since, None
        if self.reading_harnesses():
            self._take_read()
        elif self.verification is not None:
            self.read_harnesses()
            if self._views_key == self._shown_key:
                return
        self.read_harnesses()  # also a harness saved while the worker read (one by one, R55)
        # nobody waits for this drawing: the worker of the canvas makes it (the first drawing
        # with the status places every label again, 0.2-0.3 s for 150 links)
        self.canvas.slow = True
        self._show(self.diagram, None)
        self._update_head()
        head.say_status_in(self, since)  # once, when it came late (LAG3-08)

    def _read_plans(self) -> None:
        """The written results of the plans of the harnesses read for the status (R49): at once
        when they are few, else in the worker of `PlanReading` while the head says how far it
        is (LAG-04); `_plans_read` shows them when the last one is read."""
        if self._plans is None:
            self._plans = PlanReading(self._plans_read, self, progress=self._plans_progress)
        got = self._plans.results(self.views or [], self.folder, self._project_config)
        if got is None:
            k, n = self._plans.counted()
            self.tests_line = S.SYS_TESTS_READING.format(k=k, n=n)
            self.tests_head = S.SYS_TESTS_READING_HEAD
            return
        results, places = got
        self.tests_line = results_summary(results, places)
        self.tests_head = results_short(results)  # the plans counted are in the tooltip

    def _plans_read(self) -> None:
        """The worker read the last plan: the head shows the test results (when the harnesses
        did not change meanwhile; else the next reading shows them)."""
        if self.views is None or self.views_error is not None:
            return
        self._read_plans()
        self._update_head()

    def _plans_progress(self) -> None:
        """The head line follows how far the plans are read (`_read_plans` set the line); the
        layer of the head (`DiagramFileCommands`) changes only the head line, not the commands."""
        if self._plans is not None and self._plans.reading and self.views:
            k, n = self._plans.counted()
            self.tests_line = S.SYS_TESTS_READING.format(k=k, n=n)
            self.tests_head = S.SYS_TESTS_READING_HEAD
        self._head_line()

    def _head_line(self) -> None:
        """Show the head line again (the whole head here; the head layer does less)."""
        self._update_head()

    def _project_config(self, kind: str | None) -> Config | None:
        """The config folder `config/` of the project for a harness of `kind`, for the team's
        words for a test result (plan.json result_words, R143); None without the folder or when
        it cannot be read (the rules of the harness say why)."""
        try:
            return load_config(self.folder / CONFIG_FOLDER, kind) if self._has_config() else None
        except (OSError, ValueError):
            return None

    def _has_config(self) -> bool:
        return (self.folder / CONFIG_FOLDER).is_dir()

    def _compare(self, errors: int) -> None:
        """Compare the harnesses with the diagram for the Show choice (nothing for the plan,
        or while the diagram has errors)."""
        self.verification, self.status = None, None
        model = self.model()
        if model is not None and not errors and self.views is None and not self.reading_harnesses():
            self.read_harnesses()
        # what the status is made of: a side reader (free pins, Go to…, a Pins window) that reads
        # the harnesses again leaves the status old until it is made again (CHKI-01)
        self._shown_key = self._views_key
        if model is None or errors or self.views is None or self.views_error is not None:
            return  # no status, or it follows when the worker has read them (R225)
        self.verification = self._verify.verify(self.diagram, self.views or [])
        self.status = link_status(self.verification, model or None, self.open_harness)

    def harness_verification(self) -> Verification | None:
        """The harnesses of the folder against the diagram, also while Show is the plan (to
        open the harness of a link); None while the diagram has errors. After a reading of the
        worker (started by a save) not shown yet, of what it read (it is waited for, PR919-01)."""
        if self.verification is not None and self._shown_key is not None:
            return self.verification
        if self._errors():
            return None
        if self.views is None:
            self.read_harnesses()
        if self.views_error is not None:
            return None
        return self._verify.verify(self.diagram, self.views or [])

    def state_text(self, iid: str, ends: bool = False) -> str:
        """The state of an interface in one line, for the model shown ("" without status);
        with `ends`, the box connectors at both ends of each built model (roadmap R30)."""
        v = self.verification
        p = None if v is None else v.planned_of(iid)
        if p is None:
            return ""
        model = self.model() or None
        parts = []
        for st in p.shown(model):
            names = ", ".join(short(h) for h in st.harnesses)
            what = {
                DONE: names,
                STARTED: S.BLK_STATUS_STARTED.format(names=names),
                LINES_MISSING: S.BLK_STATUS_LINES_MISSING.format(
                    names=names, lines=", ".join(st.lines_missing)
                ),
                OPEN: S.BLK_STATUS_OPEN,
            }.get(st.state, S.BLK_STATUS_PROBLEM)
            built = st.state in (DONE, LINES_MISSING)
            where = st.ends_text(p.interface) if ends and built else ""
            if where:
                what = S.BLK_STATUS_ENDS.format(what=what, ends=where)
            name = S.BLK_STATUS_ANY if st.model == ANY else st.model
            parts.append(S.BLK_STATUS_LINE.format(model=name, what=what))
        return "; ".join(parts) or S.BLK_STATUS_NOT_NEEDED

    def selected_interfaces(self) -> list[str]:
        return [name_of(k) for k in self.canvas.selected if kind_of(k) == "interface"]

    def library(self) -> Library | None:
        """The connector library of the project (None: none known)."""
        if self._lib is False:
            self._lib = project_library(self.folder, self.config_folder())
        return self._lib if isinstance(self._lib, Library) else None

    # ---- the harnesses of the links ----------------------------------------------------------
    def harnesses_of(self, iid: str) -> list[str]:
        """The harness files of the folder that build the interface `iid` for the model shown
        (every model while Show is the plan)."""
        v = self.harness_verification()
        planned = None if v is None else v.planned_of(iid)
        if planned is None:
            return []
        names: list[str] = []
        for st in planned.shown(self.model() or None):
            if st.state != OPEN:
                names += [h for h in st.harnesses if h not in names]
        return names

    # ---- Find (Edit > Find on the System tab, roadmap R44) -----------------------------------
    @property
    def cut_record(self) -> CutRecord | None:
        """The last Cut of the window (see `CutStore`)."""
        return self.cuts.record

    @cut_record.setter
    def cut_record(self, record: CutRecord | None) -> None:
        self.cuts.record = record

    def show_message(self, text: str) -> None:
        self.last_message = text
        self.message.emit(text)

    def warn_files(self, text: str) -> None:
        """Files of the project or the library were left as they are by an undo or a redo
        (they changed since the step): the status bar and a message box say which, so that
        nobody takes the undo for complete (HF2-01, HF2-22)."""
        self.show_message(text)
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(S.FILES_LEFT_TITLE)
        box.setText(text)
        box.addButton(QMessageBox.StandardButton.Ok)
        name_controls(box)
        box.exec()

    def library_devices(self) -> DeviceNames:
        """The device names of the connector library of the project (empty: none known), with
        the device files that cannot be read and why (UPG-12)."""
        if self._library is None:
            self._library = library_names(self.config_folder() or (self.folder / "config"))
        return self._library

    def known_requirements(self) -> tuple[str, ...] | None:
        """The known requirement IDs of the project (`config/requirements.csv`); None when there
        is none or it cannot be read (the IDs of the diagram are then not checked)."""
        from hds.reqs import RequirementsError, load_requirements

        config = self.config_folder() or (self.folder / "config")
        try:
            known = load_requirements(config if config.is_dir() else None)
        except RequirementsError:
            return None
        return None if known is None else known.ids

    def ask_carry(
        self, plan: project_rename.Plan, old: str, new: str, why: str = S.CARRY_WHY_BLOCK
    ) -> bool | None:
        """True when the person changes the sidecars that name `old` too, False for *Only
        here*, None for *Cancel* (Esc): the change is taken back (HF7-10)."""
        return ask_carry(self, plan, old, new, why)

    def _lines_wanted(self) -> str:
        return RIGHT_ANGLE if self.actions_["right_angle"].isChecked() else STRAIGHT

    def show_lines(self, style: str) -> None:
        """Tick Right-angle lines in the menus when the diagram draws them."""
        act = self.actions_.get("right_angle")
        if act is None:  # (the Properties fill before the actions are made)
            return
        act.blockSignals(True)
        act.setChecked(style == RIGHT_ANGLE)
        act.blockSignals(False)

    def view_centre(self) -> tuple[float, float]:
        c = self.canvas.mapToScene(self.canvas.viewport().rect().center())
        return c.x(), c.y()

    def ports(self) -> dict[str, tuple[Port, ...]]:
        """The ports of the blocks: the connectors of their library devices and of the built
        harnesses (for the Show choice), `hds.block_ports`."""
        model = self.model()
        return block_ports(self.diagram, self.library(), self.verification, model or None)

    # ---- the ports of a block: connectors of its device in the library -----------------------
    def library_changed(self) -> None:
        """A device file of the library changed: read the library again for the ports."""
        self._lib = False
        self._library = None

    # ---- the bend points of a link ----------------------------------------------------------
    def _bent_link(self) -> str | None:
        """The one selected link when it has bend points."""
        ids = self.selected_interfaces()
        i = self.diagram.interface(ids[0]) if len(ids) == 1 else None
        return i.id if i is not None and i.route else None

    # ---- outputs ---------------------------------------------------------------------------
    def _errors(self) -> int:
        return sum(p.severity == "error" for p in self.diagram.check())

    def selected_subsystem(self) -> str | None:
        """The one subsystem frame of the selection (None: none, or more than one)."""
        frames = [name_of(k) for k in self.canvas.selected if kind_of(k) == "subsystem"]
        return frames[0] if len(frames) == 1 else None

    def list_rows(self) -> list[tuple[str, ...]]:
        return list_rows(self.diagram)

    def point(self, x: float, y: float) -> QPointF:
        """The point of the view for the point (x, y) of the file (for tests)."""
        return QPointF(self.canvas.mapFromScene(QPointF(x, y)))


def read_only_text(editor: EditorBase) -> str:
    """Why the diagram is read-only here: the file is write-protected or its folder takes no
    file (CHK-B01), or another Workbench has it open."""
    if editor.protected is not None:
        return editor.protected
    return S.SYS_READ_ONLY.format(holder=editor.holder or "-")
