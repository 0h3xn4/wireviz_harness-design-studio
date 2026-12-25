# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The state of the block diagram editor on the System tab and what every part of it needs.

The editor (`hds.gui.block_editor.BlockEditor`) is built in layers, one class per module, each on
top of the one below it; a layer calls only itself and the layers below it:

    EditorBase          hds.gui.block_editor_base      the state and the signals, the head, the
                                                       selection, messages, the harnesses of the
                                                       folder against the plan, the undo steps
    CanvasCommands      hds.gui.block_canvas_commands  the edits of the diagram: add, link,
                                                       copies, insert, rename, delete, align,
                                                       copy, cut, paste, lines and bends
    HarnessCommands     hds.gui.block_harness_commands the harnesses of the links: Show, open,
                                                       New harness…, Implement, a drag from a
                                                       port
    PortCommands        hds.gui.block_port_commands    the ports of a block: the connectors of
                                                       its library device
    DiagramFileCommands hds.gui.block_file_commands    the file: lock, read, read again, write
                                                       at once, close; the types of the project
    EditorActions       hds.gui.block_editor_actions   the actions, the Diagram menu, the
                                                       toolbar, Export and Check
    BlockEditor         hds.gui.block_editor           the widgets and the signals of the editor

`EditorBase` names the widgets and the state that `BlockEditor.__init__` makes, so that each
layer knows them. The Properties at the right are `hds.gui.block_properties`."""

from __future__ import annotations

import contextlib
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
    QToolBar,
    QToolButton,
    QWidget,
)

from hds import block_edit, project_rename
from hds.adapter import HarnessView
from hds.block_changes import change_marks, changed_keys, compare, removed_words
from hds.block_highlight import (
    faint_of,
    harness_links,
    hidden_note,
    highlight_name,
    kind_none_note,
    page_line,
    planned_models,
    subsystem_lit,
)
from hds.block_outputs import ChangeMarks, Faint, LinkStatus, item_key, list_rows
from hds.block_ports import Port, block_ports, port_of
from hds.block_tie import TieOffer
from hds.block_verify import (
    ANY,
    DONE,
    LINES_MISSING,
    OPEN,
    STARTED,
    Finding,
    Verification,
    link_status,
    short,
    verify,
)
from hds.blocks import BLOCK_TYPES, FILE_NAME, RIGHT_ANGLE, STRAIGHT, Diagram
from hds.config import Config, ResultWords, load_config, result_words
from hds.connection_list import ViewCache
from hds.files import FileLock, disk_message
from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.block_canvas import BlockCanvas
from hds.gui.block_canvas_items import kind_of, name_of
from hds.gui.block_highlight import (
    CHANGED,
    FROM_HARNESSES,
    HARNESS_KIND,
    LINK_KINDS,
    NOT_BUILT,
    REDUNDANT,
    REQUIREMENT,
    TYPES,
    Highlight,
    Lit,
    lit,
    open_links,
)
from hds.gui.block_properties import Properties, type_text
from hds.gui.carry_dialog import ask_carry, files_text
from hds.gui.dialogs import MessageBox, TextDialog
from hds.gui.lookup import Found, find_in_diagram
from hds.library import Library, restore_checked
from hds.ods import PlanResults, outputs_folder, plan_path, plan_results, results_summary
from hds.project_status import CONFIG_FOLDER
from hds.vocabulary import Types

STEM = FILE_NAME.removesuffix(".yaml")  # the outputs: system.blocks.svg, .png, .ods, ...

ALL = ""  # the Show choice "All models" (None is the plan)
REMOVED_NAMED = 3  # the head names this many renamed and removed items each, the rest counted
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


class DiagramStep(QUndoCommand):
    """One change of the diagram: the window shows `before` on undo and `after` on redo.

    The step keeps the selection too (UX-CANVAS-07): Undo selects again what was selected when
    the change was made (after Undo of a delete: the items that came back), Redo what was
    selected when the step was undone; both bring those items into view when they are out of
    it. The first redo (the push) selects `selected` (None: what is still there)."""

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
        # the sidecars that follow a rename (R43): written with the step, written back on Undo
        self.files = files
        self._pushed = False

    def redo(self) -> None:
        if self.files is not None:
            self.editor.carry_files(self.files, again=self._pushed)
        self.editor._show(self.after, self.selected)
        if self._pushed:
            self.editor.canvas.reveal(self.editor.canvas.selected)
        self._pushed = True

    def undo(self) -> None:
        if self.files is not None:
            self.editor.carry_files(self.files, back=True)
        self.selected = list(self.editor.canvas.selected)
        self.editor._show(self.before, self.selected_before)
        self.editor.canvas.reveal(self.editor.canvas.selected)


class TieStep(DiagramStep):
    """Tie by id (R54): the sidecars of the harnesses tied by name get `harness.implements`.
    The diagram does not change; undo writes the sidecars back as they were, redo as the tie
    left them, each only while it holds what the step left (a sidecar saved since is left as
    it is, and a message box says so)."""

    def redo(self) -> None:
        if self.files is not None:
            self.editor.tie_files(self.files, again=self._pushed)
        files, self.files = self.files, None
        super().redo()
        self.files = files

    def undo(self) -> None:
        if self.files is not None:
            self.editor.tie_files(self.files, back=True)
        files, self.files = self.files, None
        super().undo()
        self.files = files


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


def harness_findings_text(found: Sequence[Finding]) -> str:
    """The findings of the harnesses against the diagram (`blocks verify`) in the head of the
    System tab: "1 harness warning (Check)", "2 harness errors, 1 harness warning (Check)"
    (HF5-13)."""
    errors = sum(f.severity == "error" for f in found)
    warnings = len(found) - errors
    words = []
    if errors:
        words.append(S.BLK_HARNESS_ERRORS[0 if errors == 1 else 1].format(n=errors))
    if warnings:
        words.append(S.BLK_HARNESS_WARNINGS[0 if warnings == 1 else 1].format(n=warnings))
    return S.BLK_HARNESS_FINDINGS.format(what=", ".join(words))


class ElidedLabel(QLabel):
    """A one-line label that ends in "…" when it is cut (the folder of the title stopped in the
    middle of a letter: VIS-28); the tooltip has the folder whole. `elide` says where the "…"
    goes."""

    elide = Qt.TextElideMode.ElideRight

    def shown_text(self) -> str:
        width = self.contentsRect().width()
        return self.fontMetrics().elidedText(self.text(), self.elide, width)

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
    check_dialog: TextDialog | None
    tie_button: QPushButton | None  # Tie by id… of the Check window (R54)
    ties: TieOffer | None  # what Tie by id… writes (filled by the check)
    _library: list[str] | None
    _lib: Library | None | bool  # False: not read yet
    # the status of the planned interfaces (R26): the Show choice, the harnesses of the folder
    # (read when the status is shown) and the result of the comparison
    show_model: QComboBox
    views: list[tuple[str, HarnessView]] | None
    views_error: str | None
    tests_line: str  # the written results of the plans of the folder (R49)
    _views_key: tuple[tuple[str, int, int], ...] | None
    _view_cache: ViewCache  # a harness is read again only when it changed (R55)
    _results: dict[
        str,
        tuple[HarnessView, tuple[Path, tuple[int, int] | None, ResultWords | None], PlanResults],
    ]
    verification: Verification | None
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
    # a run of arrow keys (R86): its undo step (None: no run), the stack index after it, how
    # far it moved in all, the first press being pushed (not written yet) and the pause timer
    _nudge_step: DiagramStep | None
    _nudge_at: int
    _nudge_sum: tuple[float, float]
    _nudge_pushing: bool
    _nudge_timer: QTimer
    save_error: str | None  # why the last write failed (None: saved)
    stamp: tuple[int, int] | None  # the file as read or written last
    disk_text: str | None  # the diagram as read or written last (dump_blocks), None: not yet
    last_message: str
    # the last Cut of the window (R87, HF5-03): kept by the System tab, so that it outlives
    # the editor of one project (another project shown in between)
    cuts: CutStore
    canvas: BlockCanvas
    properties: Properties
    splitter: QSplitter
    title: ElidedLabel
    counts: QLabel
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

    def types_dir(self) -> Path:
        """The config folder of the project, where config/types.json is."""
        return self.config_folder() or (self.folder / "config")

    def is_modified(self) -> bool:
        """True when the last change could not be written."""
        return self.save_error is not None

    # ---- showing ---------------------------------------------------------------------------
    def _show(self, diagram: Diagram, selected: list[str] | None) -> None:
        if diagram.types is not self.types:  # an undo step keeps the types of now
            diagram = replace(diagram, types=self.types)
        self.diagram = diagram
        errors = self._errors()
        self._compare(errors)
        self.change_marks = None
        self.lit_items = self._lit()
        keys = None if self.lit_items is None else self.lit_items.keys
        self.canvas.show_diagram(
            diagram, selected, self.status, self.ports(), keys, self.change_marks
        )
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
        """What the highlight shows, in a few words ("Power, Data"); "" without one."""
        hl = self.highlight
        if hl is None:
            return ""
        if hl.kind in (TYPES, HARNESS_KIND, REQUIREMENT):  # as `blocks export --highlight`
            return highlight_name(hl, self.types)
        if hl.kind == NOT_BUILT:  # with the model that Show shows (HF9-10), as the CLI
            return S.BLK_HL_NOT_BUILT_SHORT.format(model=self.model() or S.BLK_HL_EVERY_MODEL)
        if hl.kind == REDUNDANT:
            return S.BLK_HL_REDUNDANT_SHORT
        if hl.kind == CHANGED:
            return S.BLK_HL_CHANGED_SHORT.format(rev=hl.rev)
        return S.BLK_HL_EMPTY_FIELD_SHORT

    def highlight_text(self, names: bool = True) -> str:
        """The state line of the highlight: "Highlight: Power, 14 of 52 links"; "" without
        one. A lit link that a folded subsystem hides is named ("1 inside folded AOCS",
        HF9-23). `names`: Changed since… names what was renamed and removed (False for a
        picture, whose row of the marks names them once, HF9-21)."""
        hl, got = self.highlight, self.lit_items
        if hl is None or got is None:
            return ""
        what = self.highlight_what()
        if hl.kind in FROM_HARNESSES and self.harness_verification() is None:
            return S.BLK_HL_STATE_UNKNOWN.format(what=what)
        if self.model_not_planned():  # HF9-09
            return S.BLK_HL_STATE_NO_MODEL.format(what=what, model=self.model())
        if hl.kind in LINK_KINDS:
            text = S.BLK_HL_STATE_LINKS.format(what=what, n=got.links, total=got.all_links)
            text += kind_none_note(hl, got)  # a kind that builds no link says so (R156)
        elif hl.kind == CHANGED:
            text = self._changed_text(what, got, names)
        else:
            text = S.BLK_HL_STATE_ITEMS.format(
                what=what,
                blocks=got.blocks,
                all_blocks=got.all_blocks,
                links=got.links,
                all_links=got.all_links,
            )
        return text + hidden_note(got)

    def model_not_planned(self) -> bool:
        """Not built yet is on while Show shows a model that no block of the diagram is planned
        for: no link needs it, so a count of 0 would read "that model is complete" (HF9-09)."""
        model = self.model()
        hl = self.highlight
        return (
            hl is not None
            and hl.kind == NOT_BUILT
            and bool(model)
            and model not in planned_models(self.diagram)
        )

    def _changed_text(self, what: str, got: Lit, names: bool = True) -> str:
        """The state line of Changed since…: the changed blocks and links, what was renamed (as
        `blocks diff` and the review picture name it, HF8-21) and what was removed (it cannot be
        drawn, so it is named): the first few of each, the rest counted. Without `names` only
        the counts (the picture names them in the row of the marks, HF9-21)."""
        text = S.BLK_HL_STATE_CHANGED.format(
            what=what,
            blocks=got.blocks,
            bs="" if got.blocks == 1 else "s",
            links=got.links,
            ls="" if got.links == 1 else "s",
        )
        marks = self.change_marks
        renamed = marks.renamed if marks is not None else ()
        removed = self.removed_since
        if not removed and not got.keys:
            return S.BLK_HL_STATE_UNCHANGED.format(what=what)
        if not names:
            return text
        for words, items in ((S.BLK_HL_RENAMED, renamed), (S.BLK_HL_REMOVED, removed)):
            if items:
                text += words.format(names=", ".join(items[:REMOVED_NAMED]))
                if len(items) > REMOVED_NAMED:
                    text += S.BLK_HL_REMOVED_MORE.format(n=len(items) - REMOVED_NAMED)
        return text

    def highlight_faint(self, subsystem: str | None = None) -> Faint | None:
        """The highlight on, for a picture of it (R140); None without one, and while what it
        keeps is not known (Not built yet while the diagram has errors or the harnesses cannot
        be read: the canvas then draws every item as it is). `subsystem`: for the picture of
        that subsystem, whose row counts what is on its page (HF9-08, HF9-22). The row of
        Changed since… leaves the removed items to the row of the marks (HF9-21)."""
        hl, got = self.highlight, self.lit_items
        if hl is None or got is None:
            return None
        if hl.kind in FROM_HARNESSES and self.harness_verification() is None:
            return None
        what, line = self.highlight_what(), self.highlight_text(names=False)
        if subsystem is not None and self.diagram.subsystem(subsystem) is not None:
            links = self.from_harnesses()
            marks = self.change_marks if hl.kind == CHANGED else None
            changed = marks.keys if marks is not None else frozenset()
            page = subsystem_lit(self.diagram, hl, subsystem, links, changed)
            if not self.model_not_planned():
                line = page_line(hl, what, page, got)
            return faint_of(page, line, what, hl)
        return faint_of(got, line, what, hl)

    def _highlight_marks(self, faint: Faint | None) -> ChangeMarks | None:
        """The marks of a picture of Changed since… (`faint` drawn), as the canvas outlines the
        changed items (VIS3-07); None for any other picture."""
        if faint is not None and self.highlight is not None and self.highlight.kind == CHANGED:
            return self.change_marks
        return None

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
        """The state at the right of the head: saved, the problems, the status counts, the open
        harness and what Undo takes back."""
        problems = self.diagram.check()
        errors = sum(p.severity == "error" for p in problems)
        parts = []
        if self.read_only:
            parts.append(S.SYS_STATE_READ_ONLY)
        elif self.save_error is not None:
            parts.append(S.SYS_STATE_NOT_SAVED)
        else:
            parts.append(S.SYS_STATE_SAVED)
        if self.highlight is not None:
            parts.append(self.highlight_text())
        found = self.verification.findings if self.verification is not None else ()
        warnings = len(problems) - errors
        counts = {
            "errors": S.BLK_ERRORS_COUNT[0 if errors == 1 else 1].format(n=errors),
            "warnings": S.BLK_WARNINGS_COUNT[0 if warnings == 1 else 1].format(n=warnings),
        }
        if found:
            # the findings of the harnesses count too, not only those of the diagram (HF5-13)
            parts.append(S.BLK_PROBLEMS_DIAGRAM.format(**counts))
            parts.append(harness_findings_text(found))
        else:
            parts.append(S.BLK_PROBLEMS.format(**counts))
        if self.verification is not None:
            model = self.model()
            done, opened = self.verification.counts(model or None)
            started = self.verification.started(model or None)
            bad = self.verification.problems(model or None)
            parts.append(
                S.BLK_STATUS_COUNTS_STARTED.format(
                    done=done, started=started, open=opened, problems=bad
                )
                if started  # harnesses with no wire yet are not done (HF5-02)
                else S.BLK_STATUS_COUNTS.format(done=done, open=opened, problems=bad)
            )
            if self.tests_line:
                parts.append(self.tests_line)
            if self.open_harness:
                parts.append(S.BLK_OPEN_HARNESS.format(name=self.open_harness))
        return " · ".join(parts)

    def _update_head(self) -> None:
        with contextlib.suppress(RuntimeError):  # the head that Qt is taking down
            title = self.diagram.title or self.folder.resolve().name or str(self.folder)
            self.title.setText(S.SYS_TITLE.format(title=title, folder=self.folder))
            self.title.setToolTip(str(self.folder))
            self.counts.setText(self.head_text())
            self._mark_highlight()
            more = S.SYS_STATE_TIP.format(path=self.path)
            if self.tests_line:
                more += "\n" + S.SYS_TESTS_TIP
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
        for key in ("export", "copy_picture", "new_harnesses"):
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
        out = []
        # the plans, for the written test results, also in the folder of the last export (HF3-19),
        # and the config files (the team's words for a test result, plan.json, R143)
        names = ("*.yml", "*.meta.yaml", "*.ods", "*/*.ods", "*/*.provenance.json", "config/*.json")
        for path in [p for n in names for p in sorted(self.folder.glob(n))]:
            with contextlib.suppress(OSError):
                st = path.stat()
                out.append((path.relative_to(self.folder).as_posix(), st.st_mtime_ns, st.st_size))
        return tuple(out)

    def read_harnesses(self, force: bool = False) -> None:
        """Read the harnesses of the folder for the status (again only when a file changed, or
        with `force`)."""
        key = self._harness_key()
        if not force and key == self._views_key and self.views is not None:
            return
        self._views_key = key
        self.views, self.views_error, self.tests_line = [], None, ""
        if not any(name.endswith(".yml") for name, _, _ in key):
            return
        try:
            self.views = self._view_cache.load(self.folder)  # only the changed ones (R55)
        except (OSError, ValueError) as exc:
            self.views_error = str(exc)
            return
        places: dict[str, None] = {}
        results = []
        configs: dict[str | None, Config | None] = {}
        for _, view in self.views:
            folder = outputs_folder(self.folder, view.name)
            if folder != self.folder:
                places[f"{folder.name}/"] = None
            kind = view.meta.harness.kind
            if kind not in configs:
                configs[kind] = self._project_config(kind)
            results.append(self._plan_results(view, folder, configs[kind]))
        self.tests_line = results_summary(results, tuple(places))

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

    def _plan_results(
        self, view: HarnessView, folder: Path | None = None, config: Config | None = None
    ) -> PlanResults:
        """The written results of the plan of `view` (R49) in `folder` (default: the folder of
        the diagram), counted by the team's words of `config` (R143), read again only when the
        harness, its plan or the words changed (time or size, as `_harness_key`), not for each
        saved harness (R55)."""
        folder = self.folder if folder is None else folder
        path = plan_path(folder, view.name)
        try:
            st = path.stat()
            stamp: tuple[int, int] | None = (st.st_mtime_ns, st.st_size)
        except OSError:
            stamp = None
        words = result_words(config) if config is not None else None
        hit = self._results.get(view.name)
        if hit is not None and hit[0] is view and hit[1] == (path, stamp, words):
            return hit[2]
        result = plan_results(view, folder, config)
        self._results[view.name] = (view, (path, stamp, words), result)
        return result

    def harnesses_on_disk_changed(self) -> bool:
        return self._harness_key() != self._views_key

    def _compare(self, errors: int) -> None:
        """Compare the harnesses with the diagram for the Show choice (nothing for the plan,
        or while the diagram has errors)."""
        self.verification, self.status = None, None
        model = self.model()
        if model is None or errors:
            return
        if self.views is None:
            self.read_harnesses()
        if self.views_error is not None:
            return
        self.verification = verify(self.diagram, self.views or [])
        self.status = link_status(self.verification, model or None, self.open_harness)

    def harness_verification(self) -> Verification | None:
        """The harnesses of the folder against the diagram, also while Show is the plan (to
        open the harness of a link); None while the diagram has errors."""
        if self.verification is not None:
            return self.verification
        if self._errors():
            return None
        if self.views is None:
            self.read_harnesses()
        if self.views_error is not None:
            return None
        return verify(self.diagram, self.views or [])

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

    def status_text(self, iid: str) -> str:
        """The state of an interface per model and its problems, for the Properties."""
        if self.model() is None:
            return S.BLK_STATUS_OFF
        if self.verification is None:
            if self.views_error is not None:
                return S.BLK_STATUS_UNREADABLE.format(error=self.views_error)
            return S.BLK_STATUS_ERRORS
        if not self.verification.harnesses:
            return S.BLK_STATUS_NONE
        p = self.verification.planned_of(iid)
        if p is None:
            return ""
        lines = self.state_text(iid, ends=True).split("; ")
        lines += [f.message for f in self.verification.findings if f.target == iid]
        return "\n".join(x for x in lines if x)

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

    def is_open(self, iid: str) -> bool:
        """True when the interface `iid` has no harness yet for the model shown."""
        v = self.harness_verification()
        planned = None if v is None else v.planned_of(iid)
        if planned is None:
            return True
        shown = planned.shown(self.model() or None)
        return not any(st.state == DONE for st in shown) and not self.harnesses_of(iid)

    def _served(self, a: str, b: str, from_port: str | None, to_port: str | None) -> set[str]:
        """The planned links between `a` and `b` that the ports `from_port` and `to_port`
        serve."""
        served: set[str] = set()
        for block, connector in ((a, from_port), (b, to_port)):
            port = port_of(self.canvas.ports, block, connector) if connector else None
            if port is not None:
                served |= set(port.links)
        between = {
            i.id for i in self.diagram.interfaces if {i.from_block, i.to_block} == {a, b} and a != b
        }
        return served & between

    def select_interfaces(self, ids: list[str]) -> None:
        """Select the interfaces `ids` (those that the diagram has) and show them."""
        keys = [item_key("interface", i) for i in ids if self.diagram.interface(i) is not None]
        self.unfold_for(keys)
        self.canvas.select(keys)
        items = [it for k in keys for it in self.canvas.items_of(k)]
        if items:
            rect = items[0].sceneBoundingRect()
            for it in items[1:]:
                rect = rect.united(it.sceneBoundingRect())
            self.canvas.ensureVisible(rect)

    # ---- Find (Edit > Find on the System tab, roadmap R44) -----------------------------------
    def find_text(self, text: str) -> list[Found]:
        """The blocks, subsystems, ports and links that hold `text`, with the harnesses of the
        folder that build each link (all models; none while the diagram has errors) and the
        ports drawn on the canvas (HF3-15)."""
        v = self.harness_verification()
        built = {} if v is None else {p.interface.id: p.harnesses for p in v.planned}
        return find_in_diagram(self.diagram, text, built, self.canvas.ports)

    def show_keys(self, keys: list[str]) -> list[str]:
        """Select the items `keys` that the diagram has, show them in the Properties and scroll
        them into view when they are out of view (the zoom stays). Returns the keys shown."""
        self.unfold_for(keys)
        keys = [k for k in keys if self.canvas.has(k)]
        if keys:
            self.canvas.select(keys)
            self.canvas.reveal(keys)
        return keys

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

    def library_devices(self) -> list[str]:
        """The device names of the connector library of the project (empty: none known)."""
        if self._library is None:
            self._library = []
            from hds.config import ConfigError, library_folder
            from hds.library import LibraryError, devices, load_library

            config = self.config_folder() or (self.folder / "config")
            try:
                lib = library_folder(config) if config.is_dir() else None
                if lib is not None and lib.is_dir():
                    self._library = [d.name for d in devices(load_library(lib))]
            except (ConfigError, LibraryError, OSError):
                self._library = []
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

    def carry_files(
        self, plan: project_rename.Plan, again: bool = False, back: bool = False
    ) -> None:
        """Write the sidecars of a rename (`again`: after an Undo; `back`: the Undo itself).
        A file that changed since is left as it is; the status bar says so."""
        try:
            if back:
                done, left = project_rename.undo(plan)
            elif again:
                done, left = project_rename.redo(plan)
            else:
                done, left = project_rename.apply(plan), []
        except OSError as exc:
            where = Path(getattr(exc, "path", None) or exc.filename or self.folder)
            self.show_message(S.CARRY_FAILED.format(error=disk_message(exc, where)))
            return
        names = [p.name for p in done]
        changes = [c.reverse() if back else c for c in plan.changes if c.path in done]
        if names:
            old = plan.changes[0].old
            self.show_message(
                S.CARRY_UNDONE.format(files=files_text(names), old=old)
                if back
                else S.CARRY_DONE.format(files=files_text(names))
            )
        if left:
            self.warn_files(S.CARRY_LEFT.format(files=files_text([p.name for p in left])))
        self.read_harnesses(force=True)
        if changes:
            self.sidecars_written.emit(changes)

    def tie_files(self, plan: project_rename.Plan, again: bool = False, back: bool = False) -> None:
        """Write the sidecars of a Tie by id (`again`: after an Undo; `back`: the Undo itself).
        A sidecar that changed since is left as it is, and a message box says so."""
        try:
            if back:
                done, left = project_rename.undo(plan)
            elif again:
                done, left = project_rename.redo(plan)
            else:
                done, left = project_rename.apply(plan), []
        except OSError as exc:
            where = Path(getattr(exc, "path", None) or exc.filename or self.folder)
            self.show_message(S.CARRY_FAILED.format(error=disk_message(exc, where)))
            return
        names = [p.name for p in done]
        if names:
            self.show_message(
                S.BLK_TIE_UNDONE.format(files=files_text(names))
                if back
                else S.BLK_TIE_DONE.format(n=len(names), files=files_text(names))
            )
        if left:
            self.warn_files(S.BLK_TIE_FILES_LEFT.format(files=files_text([p.name for p in left])))
        self.read_harnesses(force=True)
        changes = [c.reverse() if back else c for c in plan.changes if c.path in done]
        if changes:
            self.sidecars_written.emit(changes)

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

    def library_dir(self) -> Path | None:
        """The connector library folder that `config/library.json` names (None: none). The
        folder need not exist yet."""
        from hds.config import ConfigError, library_folder

        config = self.config_folder() or (self.folder / "config")
        try:
            return library_folder(config) if config.is_dir() else None
        except ConfigError:
            return None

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
