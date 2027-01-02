# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The harnesses of the links of the block diagram: Show (the status per model), the harness
open in the Workbench, Highlight (roadmap R57), a double-click on a link, Open harness, New
harness…, Implement in open harness and a drag from a port that builds a planned link (a layer of
`hds.gui.block_editor.BlockEditor`, see `hds.gui.block_editor_base`)."""

from __future__ import annotations

import shutil
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QPoint, QSize, Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from hds import block_edit
from hds.block_changes import change_marks, compare, revision_blocks
from hds.block_harness import (
    BatchRow,
    EndChoice,
    NewHarnessError,
    batch_rows,
    check_names,
    default_ends,
    end_pins,
    folder_kinds,
    interfaces_of,
    kinds_of_harnesses,
    make_harnesses,
    name_series,
    new_harness,
    next_names,
    pins_text,
    taken_names,
)
from hds.block_outputs import ChangeMarks, item_key
from hds.block_ports import port_of
from hds.block_verify import ANY, DONE, OPEN, link_status, short
from hds.blocks import Diagram
from hds.git_show import git_tags
from hds.gui import strings as S
from hds.gui.a11y import name_controls, refill_rows
from hds.gui.block_canvas_commands import CanvasCommands
from hds.gui.block_canvas_items import kind_of, name_of
from hds.gui.block_dialogs import _Ask
from hds.gui.block_highlight import (
    BOUNDARY,
    CHANGED,
    HARNESS_KIND,
    REQUIREMENT,
    Highlight,
    toggled,
)
from hds.gui.dialogs import note_label
from hds.gui.harness_reading import many_harnesses
from hds.gui.proposal_dialog import ProposePanel
from hds.gui.theme import mark
from hds.gui.theme.tokens import FOCUS_RING
from hds.gui.window_header import WindowHeader
from hds.proposal import ProjectFacts, Row, read_facts
from hds.proposal import batch_rows as proposal_rows
from hds.vocabulary import Types


def harness_kinds(diagram: Diagram, types: Types, ids: list[str]) -> list[str]:
    """The harness kinds for a new harness of the interfaces `ids`: the models that all of them
    need (for links between flight blocks), else every kind."""
    common: list[str] | None = None
    for i in interfaces_of(diagram, ids):
        need = diagram.needed_models(i)
        if need is None:
            continue
        common = [m for m in (need if common is None else common) if m in need]
    return list(common) if common else list(types.offered_kinds())


# Propose harnesses… follows a change of the diagram or of the harnesses this long after the last
# one (a run of arrow keys, a drag: one new proposal, not one per step)
PROPOSAL_FOLLOW_MS = 300
# the canvas keeps at least this much of the width while Propose harnesses… is open (HF10-13)
PROPOSAL_CANVAS_LEAST = 360
PROPOSAL_CANVAS_SHARE = 0.4  # and this share of it, the rest to the panel

# New harness… is at least this many average characters wide: narrower, its word-wrapped texts
# were cut and Create lay outside the window (VIS2-02)
NEW_HARNESS_CHARS = 60


class _EndsArea(QScrollArea):
    """The ends of New harness… (one heading and the connector ticks per block): as high as they
    need, up to 3/4 of the screen; a device with many connectors scrolls instead of pushing
    Create off the screen (VIS2-02)."""

    def __init__(self, inner: QWidget) -> None:
        super().__init__()
        self.setWidget(inner)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def sizeHint(self) -> QSize:
        inner = self.widget()
        layout = inner.layout() if inner is not None else None
        width = max(self.width(), self.minimumWidth())
        if layout is None:
            return super().sizeHint()
        bar = self.verticalScrollBar().sizeHint().width()
        need = (
            layout.totalHeightForWidth(width - bar)
            if layout.hasHeightForWidth()
            else layout.sizeHint().height()
        )
        screen = self.screen()
        room = screen.availableGeometry().height() * 3 // 4 if screen is not None else need
        return QSize(width, min(need + 2 * self.frameWidth(), room))


class LinkHarnessDialog(_Ask):
    """New harness… of the block diagram: the kind of the harness (the model it is for) and, per
    block at its ends, the connectors of the library device (ticked: those whose interface name
    is that of a selected interface). At least `NEW_HARNESS_CHARS` wide; the ends scroll when
    they need more than 3/4 of the screen."""

    def __init__(
        self,
        ids: list[str],
        kinds: list[str],
        shown: str | None,
        ends: list[EndChoice],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(S.BLK_NEW_TITLE)
        self._ends = ends
        self.ticks: dict[str, dict[str, QCheckBox]] = {}
        self.pins: dict[str, QLineEdit] = {}  # block -> the pins of its connector to fill in
        box = QVBoxLayout(self)
        # the one header (VIS10-04): one sentence, the rest behind How this works (F1)
        self.header = WindowHeader(
            S.BLK_NEW_TITLE, S.BLK_NEW_INTRO.format(ids=", ".join(ids)), S.BLK_NEW_MORE
        )
        box.addWidget(self.header)
        form = QFormLayout()
        self.kind_box = QComboBox()
        for k in kinds:
            self.kind_box.addItem(k, k)
        self.kind_box.addItem(S.NOT_SET, None)
        index = self.kind_box.findData(shown) if shown else -1
        self.kind_box.setCurrentIndex(max(0, index))
        form.addRow(S.BLK_NEW_KIND, self.kind_box)
        box.addLayout(form)
        outer = box
        inner = QWidget()
        box = QVBoxLayout(inner)
        box.setContentsMargins(0, 0, 0, 0)
        for end in ends:
            heading = QLabel(S.BLK_NEW_END.format(block=end.block))
            heading.setProperty("heading", True)
            box.addWidget(heading)
            if end.device is None:
                box.addWidget(note_label(S.BLK_NEW_NO_DEVICE.format(block=end.block)))
                pins = QLineEdit(end.pins)  # the Add connector syntax (V645-B-01)
                pins.setPlaceholderText(S.PINS_PLACEHOLDER)
                pins.setAccessibleName(S.BLK_NEW_PINS.format(block=end.block))
                self.pins[end.block] = pins
                pins_form = QFormLayout()
                pins_form.addRow(S.BLK_NEW_PINS.format(block=end.block), pins)
                box.addLayout(pins_form)
                continue
            box.addWidget(note_label(S.BLK_NEW_DEVICE.format(device=end.device)))
            ticks: dict[str, QCheckBox] = {}
            for connector, iface in end.options:
                tick = QCheckBox(
                    S.BLK_NEW_CONNECTOR.format(
                        connector=connector, interface=iface or S.BLK_NEW_NO_INTERFACE
                    )
                )
                tick.setChecked(connector in end.connectors)
                ticks[connector] = tick
                box.addWidget(tick)
            if len(end.choose) > 1:  # more than one has the interface: not ticked (HF2-23)
                text = S.BLK_NEW_CHOOSE_ONE.format(n=len(end.choose), device=end.device)
                box.addWidget(note_label(text))
            box.addWidget(note_label(S.BLK_NEW_NONE_CHOSEN.format(block=end.block)))
            self.ticks[end.block] = ticks
        box.addStretch(1)
        self.ends_area = _EndsArea(inner)
        outer.addWidget(self.ends_area, 1)
        box = outer
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok is not None:
            ok.setText(S.BLK_NEW_CREATE)
            mark(ok, "primary")  # the one main action of the window (VIS10-05)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)
        self.setMinimumWidth(self.fontMetrics().averageCharWidth() * NEW_HARNESS_CHARS)
        name_controls(self)
        self.header.last_in_tab_order()  # after Cancel: the keys go to the work first
        self.adjustSize()

    def kind(self) -> str | None:
        data = self.kind_box.currentData()
        return None if data is None else str(data)

    def ends(self) -> list[EndChoice]:
        out = []
        for end in self._ends:
            ticks = self.ticks.get(end.block)
            if ticks is None:
                pins = self.pins.get(end.block)
                out.append(end if pins is None else replace(end, pins=pins.text().strip()))
                continue
            chosen = tuple(c for c, tick in ticks.items() if tick.isChecked())
            out.append(replace(end, connectors=chosen))
        return out


class ManyHarnessDialog(QDialog):
    """New harnesses… of the block diagram (R70): one row per link, with a tick, the name of
    its new harness file, its kind and the harnesses that build it already (those rows start
    unticked). "For model" fills the rows again for another model. Create checks the names
    first (`check_names`) and says in the window what is wrong."""

    COL_LINK, COL_NAME, COL_KIND, COL_BUILT = range(4)

    def __init__(
        self,
        folder: Path,
        rows_for: Callable[[str | None], list[BatchRow]],
        built_for: Callable[[str, str | None], str],
        kinds: list[str],
        model: str | None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(S.BLK_MANY_TITLE)
        self.setObjectName("block_new_harnesses")
        self._folder = folder
        self._rows_for = rows_for
        self._built_for = built_for
        self._kinds = kinds
        self._rows: list[BatchRow] = []
        box = QVBoxLayout(self)
        # the one header (VIS10-04): one sentence, the rest behind How this works (F1)
        self.header = WindowHeader(
            S.BLK_MANY_TITLE,
            S.BLK_MANY_INTRO.format(folder=folder.name or folder),
            S.BLK_MANY_MORE,
        )
        box.addWidget(self.header)
        form = QFormLayout()
        self.model_box = QComboBox()
        self.model_box.addItem(S.BLK_MANY_EACH, None)
        for k in kinds:
            self.model_box.addItem(k, k)
        self.model_box.setCurrentIndex(max(0, self.model_box.findData(model) if model else 0))
        form.addRow(S.BLK_MANY_MODEL, self.model_box)
        # a folder with no numbered harness yet: the first name sets the series of all of them,
        # not harness-1 … harness-N (WALK-10); the link of each stays beside its name
        self.first = QLineEdit()
        self.first.setPlaceholderText(S.BLK_MANY_FIRST_HINT)
        self.first.setToolTip(S.BLK_MANY_FIRST_TIP)
        self.first.setAccessibleName(S.BLK_MANY_FIRST)
        self.new_series = name_series(list(folder_kinds(folder))) is None
        if self.new_series:
            form.addRow(S.BLK_MANY_FIRST, self.first)
        self.first.editingFinished.connect(self.renumber)
        box.addLayout(form)
        self.table = QTableWidget(0, 4)
        self.table.setObjectName("block_new_harnesses_table")
        self.table.setAccessibleName(S.BLK_MANY_TITLE)
        self.table.setHorizontalHeaderLabels(list(S.BLK_MANY_COLUMNS))
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setStretchLastSection(True)
        box.addWidget(self.table, 1)
        self.empty = note_label(S.BLK_MANY_NONE)
        box.addWidget(self.empty)
        self.error = note_label("")
        self.error.setVisible(False)
        box.addWidget(self.error)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        if self.ok is not None:
            mark(self.ok, "primary")  # Create N: the one main action of the window (VIS10-05)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)
        self.model_box.currentIndexChanged.connect(lambda _i: self.fill())
        self.table.itemChanged.connect(lambda _item: self._count())
        self.fill()
        self.resize(760, 460)
        name_controls(self)
        self.header.last_in_tab_order()  # after Cancel: the keys go to the work first

    def exec(self) -> int:
        """Modal to the main window only: the manual (F1, a window of its own) can still be
        scrolled and searched while this window asks (HF5-16)."""
        self.setWindowModality(Qt.WindowModality.WindowModal)
        return super().exec()

    def fill(self) -> None:
        """The rows for the model chosen."""
        data = self.model_box.currentData()
        self._rows = self._rows_for(None if data is None else str(data))
        self.table.blockSignals(True)
        refill_rows(self.table, len(self._rows))  # not read from the fill before (A11Y3-03)
        for n, r in enumerate(self._rows):
            link = QTableWidgetItem(r.label)
            link.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            link.setCheckState(Qt.CheckState.Checked if r.tick else Qt.CheckState.Unchecked)
            self.table.setItem(n, self.COL_LINK, link)
            self.table.setItem(n, self.COL_NAME, QTableWidgetItem(r.name))
            kind = QComboBox()
            kind.setAccessibleName(S.BLK_MANY_COLUMNS[self.COL_KIND])
            for k in dict.fromkeys([*self._kinds, *([r.kind] if r.kind else [])]):
                kind.addItem(k, k)
            kind.addItem(S.NOT_SET, None)
            kind.setCurrentIndex(max(0, kind.findData(r.kind)) if r.kind else kind.count() - 1)
            kind.currentIndexChanged.connect(lambda _i, row=n: self._kind_changed(row))
            self.table.setCellWidget(n, self.COL_KIND, kind)
            built = QTableWidgetItem(r.note)
            built.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.table.setItem(n, self.COL_BUILT, built)
        self.table.blockSignals(False)
        if self._rows:  # rows as high as the Kind combos, which were cut and overlapped (VIS2-06)
            height = self._kind_box(0).sizeHint().height()
            rows = self.table.verticalHeader()
            rows.setMinimumSectionSize(height)
            rows.setDefaultSectionSize(max(rows.defaultSectionSize(), height))
            self.table.resizeRowsToContents()
            # the Kind column as wide as its widest box: sized to its (empty) cells, it cut the
            # boxes ("Flatsat" in a box of 77 px that needs 81: VIS10-18). A box sits inside the
            # focus ring of its cell on both sides and left of the grid line: the column holds
            # them too, else the box was still 5 px short of its text
            header = self.table.horizontalHeader()
            wide = max(self._kind_box(n).sizeHint().width() for n in range(len(self._rows)))
            wide += 2 * FOCUS_RING + int(self.table.showGrid())
            header.setSectionResizeMode(self.COL_KIND, QHeaderView.ResizeMode.Interactive)
            header.resizeSection(self.COL_KIND, max(wide, header.sectionSizeHint(self.COL_KIND)))
        self.empty.setVisible(not self._rows)
        self.error.setVisible(False)
        if self.new_series and self.first.text().strip():
            self.renumber()  # the series typed holds for the rows of another model too
        self._count()

    def renumber(self) -> None:
        """The names of the rows from the first name typed: it and the next numbers of its
        series, the ticked rows first (as the rows were numbered), no name of a file of the
        folder."""
        text = self.first.text().strip()
        if not text or not self._rows:
            return
        if name_series([text]) is None:
            self.error.setText(S.BLK_MANY_FIRST_NO_NUMBER.format(name=text))
            self.error.setVisible(True)
            return
        self.error.setVisible(False)
        rows = self.rows()
        order = [n for n, r in enumerate(rows) if r.tick] + [
            n for n, r in enumerate(rows) if not r.tick
        ]
        taken = taken_names(self._folder) | {text.lower()}
        names = [text, *next_names([text], taken, len(order) - 1)]
        self.table.blockSignals(True)
        for n, name in zip(order, names, strict=True):
            item = self.table.item(n, self.COL_NAME)
            if item is not None:
                item.setText(name)
        self.table.blockSignals(False)

    def _kind_box(self, row: int) -> QComboBox:
        box = self.table.cellWidget(row, self.COL_KIND)
        assert isinstance(box, QComboBox)
        return box

    def _kind_changed(self, row: int) -> None:
        data = self._kind_box(row).currentData()
        item = self.table.item(row, self.COL_BUILT)
        if item is not None:
            item.setText(
                self._built_for(self._rows[row].interface, None if data is None else str(data))
            )

    def _count(self) -> None:
        n = sum(r.tick for r in self.rows())
        if self.ok is not None:
            self.ok.setText(S.BLK_MANY_CREATE.format(n=n))
            self.ok.setEnabled(n > 0)

    def rows(self) -> list[BatchRow]:
        """The rows as the person left them (tick, name, kind)."""
        out = []
        for n, r in enumerate(self._rows):
            link = self.table.item(n, self.COL_LINK)
            name = self.table.item(n, self.COL_NAME)
            data = self._kind_box(n).currentData()
            out.append(
                replace(
                    r,
                    tick=link is not None and link.checkState() == Qt.CheckState.Checked,
                    name=name.text().strip() if name is not None else r.name,
                    kind=None if data is None else str(data),
                )
            )
        return out

    def accept(self) -> None:
        try:
            check_names(self._folder, self.rows())
        except NewHarnessError as exc:
            self.error.setText(str(exc))
            self.error.setVisible(True)
            return
        super().accept()


class HarnessCommands(CanvasCommands):
    # the model that a new harness of a double-click is for (the menu of HF5-19)
    _model_hint: str | None = None
    highlight_kind_menu: QMenu  # Highlight > Harness kind (R156), made by EditorActions
    # Propose harnesses… beside the canvas, in the place of the Properties (HF10-13, D3): the
    # panel (None: closed), the splitter sizes before it, the diagram and the harness files it
    # was worked out from, and the timer that makes it follow a change
    proposal_panel: ProposePanel | None
    _side_sizes: list[int] | None
    # the goals in their order and the most plugs of the panel closed last: the next one starts
    # from them, Close lost the ranked goals (PROP6-03)
    _proposal_goals: tuple[tuple[str, ...], int | None] | None
    _proposal_of: tuple[Diagram, object] | None
    _proposal_timer: QTimer

    # ---- Highlight (roadmap R57): a view of the diagram, never saved --------------------------
    def set_highlight(self, highlight: Highlight | None) -> None:
        """Highlight `highlight` (None: end the highlight) and say so in the status bar."""
        self.highlight = highlight
        self._show(self.diagram, None)
        self.show_message(self.highlight_text() if highlight is not None else S.BLK_HL_ENDED)

    def fill_highlight_kind_menu(self) -> None:
        """Highlight > Harness kind (R156): one tick per harness kind of the project (its own
        names, `config/types.json`; a hidden kind only when a harness of the folder has it) and
        each kind of a harness that the project does not list; the tick says which is on. A
        kind lights the links that its harnesses build, so that a test set-up shows alone."""
        menu = self.highlight_kind_menu
        menu.clear()
        hl = self.highlight
        on = hl.harness_kind if hl is not None and hl.kind == HARNESS_KIND else None
        views = getattr(self, "views", None) or ()  # read already: opening a menu reads nothing
        used = tuple(dict.fromkeys(k for _n, view in views if (k := view.meta.harness.kind)))
        for key in self.types.offered_kinds(used):
            name = self.types.kind_name(key)
            act = menu.addAction(S.BLK_HL_KIND_ITEM.format(kind=key, name=name) if name else key)
            act.setObjectName(f"block_highlight_kind_{key}")
            act.setToolTip(S.BLK_HL_KIND_TIP.format(kind=key))
            act.setCheckable(True)
            act.setChecked(key == on)
            act.triggered.connect(
                lambda _c=False, k=key: self.set_highlight(Highlight(HARNESS_KIND, harness_kind=k))
            )
        if menu.isEmpty():
            menu.addAction(S.BLK_HL_NO_KINDS).setEnabled(False)

    def toggle_highlight_type(self, type_key: str) -> None:
        """Tick or untick the interface type `type_key` in the highlight."""
        self.set_highlight(toggled(self.highlight, type_key))

    def highlight_requirement(self, req: str | None = None) -> bool:
        """Highlight the items that name the requirement ID `req` (None: ask for it, with the
        IDs of the diagram and of `config/requirements.csv` offered). False: none given."""
        if req is None:
            ids = [r for _kind, _target, reqs in self.diagram.items_with_reqs() for r in reqs]
            ids += list(self.known_requirements() or ())
            choices = sorted(dict.fromkeys(ids), key=str.casefold)
            now = self.highlight
            start = now.requirement if now is not None and now.kind == REQUIREMENT else ""
            if start and start not in choices:
                choices.insert(0, start)
            index = choices.index(start) if start else 0
            got, ok = QInputDialog.getItem(
                self, S.BLK_HL_REQ_TITLE, S.BLK_HL_REQ_LABEL, choices, index, True
            )
            if not ok:
                return False
            req = got
        req = req.strip()
        if not req:
            return False
        self.set_highlight(Highlight(REQUIREMENT, requirement=req))
        return True

    def highlight_boundary(self, name: str | None = None) -> bool:
        """Highlight the links across the boundary of the subsystem `name` (R170; None: the
        one subsystem selected, else ask, with the subsystems of the diagram offered and the
        one of the highlight on first). False: none given, or the diagram has no subsystem."""
        names = [s.name for s in self.diagram.subsystems]
        if not names:
            self.show_message(S.BLK_HL_NO_SUBSYSTEM)
            return False
        if name is None:
            name = self.selected_subsystem()
        if name is None:
            now = self.highlight
            start = now.subsystem if now is not None and now.kind == BOUNDARY else ""
            index = names.index(start) if start in names else 0
            got, ok = QInputDialog.getItem(
                self, S.BLK_HL_BOUNDARY_TITLE, S.BLK_HL_BOUNDARY_LABEL, names, index, False
            )
            if not ok or not got:
                return False
            name = got
        if self.diagram.subsystem(name) is None:
            return False
        self.set_highlight(Highlight(BOUNDARY, subsystem=name))
        return True

    # ---- Changed since… (roadmap R73): the changes since a Git revision ----------------------
    def ask_revision(self, title: str) -> str | None:
        """The Git revision the person compares with: the tags of the repository offered, the
        latest first (the revision of the highlight on, when there is one); any revision can be
        typed (a branch, a commit, HEAD~3). None: cancelled, or Git is not installed (said in
        the status bar)."""
        if shutil.which("git") is None:
            self.show_message(S.BLK_NO_GIT)
            return None
        tags = git_tags(self.folder)
        now = self.highlight
        start = now.rev if now is not None and now.kind == CHANGED else ""
        choices = list(dict.fromkeys([start, *tags] if start else tags)) or [""]
        label = S.BLK_HL_CHANGED_LABEL if tags else S.BLK_HL_CHANGED_LABEL_NO_TAGS
        got, ok = QInputDialog.getItem(self, title, label, choices, 0, True)
        if not ok or not got.strip():
            return None
        return got.strip()

    def revision_diagram(self, rev: str) -> Diagram | None:
        """The block diagram as it was at `rev` (an empty one when the revision has no
        system.blocks.yaml here, said in the status bar). None when Git, the folder or the
        revision cannot give it: the status bar says why."""
        try:
            old = revision_blocks(self.folder, rev)
        except (OSError, ValueError) as exc:  # GitError, BlocksError, BlockChangesError
            self.show_message(S.BLK_CHANGES_FAILED.format(rev=rev, error=exc))
            return None
        return Diagram() if old is None else old

    def highlight_changed(self, rev: str | None = None) -> bool:
        """Highlight what was added or changed since the Git revision `rev` (None: ask for it,
        `ask_revision`); the state line names what was removed. False: none given, or the
        revision cannot be read (the highlight stays as it was)."""
        if rev is None:
            rev = self.ask_revision(S.BLK_HL_CHANGED_TITLE)
            if rev is None:
                return False
        old = self.revision_diagram(rev)
        if old is None:
            return False
        self.changes_base = (rev, old)
        self.set_highlight(Highlight(CHANGED, rev=rev))
        if not old.blocks and not old.subsystems and not old.interfaces:
            self.show_message(S.BLK_HL_CHANGED_NO_FILE.format(rev=rev))
        return True

    def marks_since(self, rev: str) -> ChangeMarks | None:
        """The marks of the changes since `rev` for an exported picture (the diagram as it is
        now against the revision, read from Git again: a branch may have moved since the
        highlight read it); None when the revision cannot be read."""
        old = self.revision_diagram(rev)
        if old is None:
            return None
        marks = change_marks(compare(self.folder, rev, old, self.diagram))
        if not old.blocks and not old.subsystems and not old.interfaces:
            # no block diagram at the revision: every item is new, the legend says so (HF5-27)
            self.show_message(S.BLK_HL_CHANGED_NO_FILE.format(rev=rev))
            return replace(marks, all_new=True)
        return marks

    def refresh_status(self, reread: bool = False) -> None:
        """Show the status for the Show choice (read the harnesses again with `reread`)."""
        if self.model() is not None or reread:
            self.read_harnesses(force=reread)
            if self.views_error is not None:
                self.show_message(S.BLK_STATUS_UNREADABLE.format(error=self.views_error))
        self._show(self.diagram, None)

    def set_open_harness(self, name: str | None) -> None:
        """The file name of the harness open in the Workbench (its lines get a halo). Only the
        halo changes: the harnesses are not compared with the diagram again (opening a harness
        of a big project redrew the whole System tab twice, LAG-02)."""
        if name == self.open_harness:
            return
        self.open_harness = name
        if self.model() is None:
            return
        if self.verification is None:  # no status yet (or the diagram has errors)
            self._show(self.diagram, None)
            return
        self.status = link_status(self.verification, self.model() or None, name)
        self._draw(None)

    def harnesses_changed(self) -> None:
        """A harness of the folder was opened or saved: read the harnesses again, and show the
        status again only when a file of the folder changed (LAG-02)."""
        if self.reading_harnesses():
            return  # the worker reads them; the status shows what changed meanwhile (R225)
        key = self._harness_key()
        if self.views is not None and key != self._views_key and many_harnesses(key):
            # a harness of a big project saved: read and compared in the worker, as when the
            # project opened (LAG4-04: the window held 0.65-1.1 s after a save of one of 400
            # harnesses on a Windows runner, most of it the comparison of the whole project)
            self.read_beside(self.diagram)
            self._update_head()  # the head says that the status follows (PR919-02)
            return
        self.read_harnesses()
        if self._views_key == self._shown_key and self.views is not None:
            return  # the status shown is made of these files (a side reader may have read them)
        self._show(self.diagram, None)

    def activate(self, key: str) -> None:
        """A double-click on `key`: a link opens its harness, or starts it when it has none; a
        block or a frame puts the cursor in its Name."""
        if kind_of(key) != "interface":
            self.show_properties()
            return
        iid = name_of(key)
        names = self.harnesses_of(iid)
        missing = self.open_models(iid) if names else []
        if names and missing:
            # built for some models, not others (Show is the plan or all models): open which, or
            # start which (HF5-19); a double-click never opens another model's harness silently
            choice = self.choose_open_or_new(iid, names, missing)
            if choice is None:
                return
            what, value = choice
            if what == "open":
                self.open_harness_requested.emit(self.folder / value)
            else:
                self._model_hint = value
                try:
                    self.new_harness([iid])
                finally:
                    self._model_hint = None
        elif names:
            self.open_harness_of(iid, names)
        else:
            self.new_harness([iid])

    def open_models(self, iid: str) -> list[str]:
        """The models of the interface `iid` that have no harness yet, while Show is the plan or
        all models (no one model chosen): [] when a model is shown, or every model is built."""
        if self.model():
            return []
        v = self.harness_verification()
        planned = None if v is None else v.planned_of(iid)
        if planned is None:
            return []
        return [s.model for s in planned.shown(None) if s.state == OPEN and s.model != ANY]

    def built_models(self, iid: str) -> dict[str, str]:
        """harness file -> the model it builds the interface `iid` for."""
        v = self.harness_verification()
        planned = None if v is None else v.planned_of(iid)
        out: dict[str, str] = {}
        for st in () if planned is None else planned.shown(None):
            for h in st.harnesses:
                out.setdefault(h, st.model)
        return out

    def choose_open_or_new(
        self, iid: str, names: list[str], missing: list[str]
    ) -> tuple[str, str] | None:
        """A small menu at a double-click on a link built for some models only: "Open W101
        (Flatsat)" for each harness, "New harness (FM)…" for each model without one. Returns
        ("open", file) or ("new", model); None when the menu was closed."""
        models = self.built_models(iid)
        menu = QMenu(self)
        menu.setObjectName("system_open_or_new")
        for n in names:
            model = models.get(n, ANY)
            text = short(n) if model == ANY else S.SYS_OPEN_FOR.format(name=short(n), model=model)
            menu.addAction(text).setData(("open", n))
        menu.addSeparator()
        for m in missing:
            menu.addAction(S.SYS_NEW_FOR.format(model=m)).setData(("new", m))
        chosen = menu.exec(self.canvas.mapToGlobal(QPoint(self.canvas.width() // 2, 40)))
        if chosen is None:
            return None
        what, value = chosen.data()
        return str(what), str(value)

    def link_between(
        self, a: str, b: str, from_port: str | None = None, to_port: str | None = None
    ) -> list[str]:
        """The planned links of the blocks `a` and `b` (selected; those that the ports serve
        first), and their harness as a double-click when there is one link: it opens, or it
        starts with the dragged ports as its end connectors. Adds no link."""
        ids = [
            i.id for i in self.diagram.interfaces if {i.from_block, i.to_block} == {a, b} and a != b
        ]
        if not ids:
            self.show_message(S.SYS_NO_LINK.format(a=a, b=b))
            return []
        served = self._served(a, b, from_port, to_port)
        if served & set(ids):
            ids = [i for i in ids if i in served]
        self.canvas.select([item_key("interface", i) for i in ids])
        if len(ids) == 1:
            self._pinned = {block: c for block, c in ((a, from_port), (b, to_port)) if c}
            try:
                self.activate(item_key("interface", ids[0]))
            finally:
                self._pinned = {}
        else:
            self.show_message(S.SYS_SEVERAL_LINKS.format(a=a, b=b, ids=", ".join(ids)))
        return ids

    def open_selected(self) -> bool:
        ids = self.selected_interfaces()
        if len(ids) != 1:
            return False
        names = self.harnesses_of(ids[0])
        return bool(names) and self.open_harness_of(ids[0], names)

    def choose_harness(self, iid: str, names: list[str]) -> str | None:
        """Which of the harnesses `names` of the interface `iid` to open (a menu)."""
        menu = QMenu(self)
        menu.setObjectName("system_choose_harness")
        for n in names:
            menu.addAction(short(n)).setData(n)
        chosen = menu.exec(self.canvas.mapToGlobal(QPoint(self.canvas.width() // 2, 40)))
        return None if chosen is None else str(chosen.data())

    def open_harness_of(self, iid: str, names: list[str]) -> bool:
        name = names[0] if len(names) == 1 else self.choose_harness(iid, names)
        if name is None:
            return False
        self.open_harness_requested.emit(self.folder / name)
        return True

    def kind_choices(self, ids: list[str]) -> list[str]:
        """The harness kinds for a new harness of the interfaces `ids` (`harness_kinds`)."""
        return harness_kinds(self.diagram, self.types, ids)

    def ask_new_harness(
        self, ids: list[str], kinds: list[str], ends: list[EndChoice]
    ) -> tuple[str | None, list[EndChoice]] | None:
        """Ask for the kind and the end connectors of a new harness (None: cancelled)."""
        model = self._model_hint or self.model() or None
        dialog = LinkHarnessDialog(ids, kinds, model, ends, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        return dialog.kind(), dialog.ends()

    def new_harness(
        self,
        ids: list[str] | None = None,
        kind: str | None = None,
        ends: list[EndChoice] | None = None,
        ask: bool = True,
    ) -> object | None:
        """A new harness for the interfaces `ids` (default: the selected ones), with only its end
        connectors (the ports that a drag chose, else those of `default_ends`): sent to the
        Workbench (`new_harness_requested`). With `ask`, the person chooses the kind and the
        connectors first. Returns the new `HarnessDoc` (None: none)."""
        ids = ids if ids is not None else self.selected_interfaces()
        if not ids:
            self.show_message(S.BLK_SELECT_LINKS)
            return None
        library = self.library()
        try:
            if ends is None:
                ends = [
                    replace(e, connectors=(self._pinned[e.block],))
                    if e.block in self._pinned
                    and any(c == self._pinned[e.block] for c, _i in e.options)
                    else e
                    for e in default_ends(self.diagram, ids, library)
                ]
            ends = self._with_pins(ids, ends)
            if ask:
                answer = self.ask_new_harness(ids, self.kind_choices(ids), ends)
                if answer is None:
                    return None
                kind, ends = answer
            doc = new_harness(self.diagram, ids, kind, ends, library)
        except NewHarnessError as exc:
            self.show_message(S.BLK_NEW_FAILED.format(error=exc))
            return None
        self.new_harness_requested.emit(doc, self.folder)
        return doc

    def _with_pins(self, ids: list[str], ends: list[EndChoice]) -> list[EndChoice]:
        """`ends` with the pins of each connector to fill in that none names yet: one for each
        line of the links (`end_pins`, V645-B-01), shown in New harness… to change."""
        chosen = interfaces_of(self.diagram, ids)
        return [
            replace(e, pins=pins_text(end_pins(self.diagram, chosen, e.block)))
            if e.device is None and not e.pins
            else e
            for e in ends
        ]

    def batch_rows_for(self, ids: list[str] | None, model: str | None) -> list[BatchRow]:
        """The rows of New harnesses… for the interfaces `ids` (None: every link) and `model`
        (None: per link a model not built yet)."""
        return batch_rows(
            self.diagram,
            self.harness_verification(),
            kinds_of_harnesses(self.views or []),
            taken_names(self.folder),
            ids,
            model,
            list(self.types.offered_kinds()),
        )

    def built_text(self, iid: str, kind: str | None) -> str:
        """The Built already cell of the interface `iid` for the kind `kind`."""
        rows = self.batch_rows_for([iid], kind)
        return rows[0].note if rows else ""

    def ask_new_harnesses(self, ids: list[str] | None, model: str | None) -> list[BatchRow] | None:
        """Ask which links get a new harness, with which name and kind (None: cancelled)."""
        dialog = ManyHarnessDialog(
            self.folder,
            lambda m: self.batch_rows_for(ids, m),
            self.built_text,
            list(self.types.offered_kinds()),
            model,
            self,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        return dialog.rows()

    def new_harnesses(
        self, ids: list[str] | None = None, rows: list[BatchRow] | None = None
    ) -> list[Path]:
        """New harnesses… (R70): a new harness file for each of the selected links (none
        selected: every link), each made as New harness… makes one, written at once in the
        folder of the diagram (never over a file). The person chooses the links, names and
        kinds first (`rows` skips the question). Returns the files written."""
        if self.harness_verification() is None:
            self.show_message(self._why_no_verification(S.BLK_MANY_ERRORS, S.BLK_MANY_UNREADABLE))
            return []
        if rows is None:
            ids = ids if ids is not None else (self.selected_interfaces() or None)
            shown = self.model()
            model = shown if shown else None
            try:
                rows = self.ask_new_harnesses(ids, model)
            except NewHarnessError as exc:
                self.show_message(S.BLK_NEW_FAILED.format(error=exc))
                return []
            if rows is None:
                return []
        if not any(r.tick for r in rows):
            self.show_message(S.BLK_MANY_NOTHING)
            return []
        try:
            made = make_harnesses(self.diagram, self.folder, rows, self.library())
        except NewHarnessError as exc:
            self.show_message(S.BLK_NEW_FAILED.format(error=exc))
            return []
        names = ", ".join(m.path.stem for m in made)
        text = S.BLK_MANY_DONE if len(made) > 1 else S.BLK_MANY_DONE_ONE
        self.show_message(text.format(n=len(made), folder=self.folder.name, names=names))
        self.harnesses_changed()
        return [m.path for m in made]

    def proposal_facts(self) -> ProjectFacts | None:
        """What Propose harnesses… reads of the folder (None while the diagram has errors or a
        harness cannot be read)."""
        result = self.harness_verification()
        if result is None:
            return None
        return read_facts(
            self.folder,
            self.diagram,
            self.views or [],
            self.config_folder(),
            self.library(),
            result,
        )

    def ask_proposal(self, facts: ProjectFacts) -> list[Row] | None:
        """Show Propose harnesses… beside the canvas (HF10-13, decision D3). Its Create writes
        the rows later (`create_proposed`), so there is nothing to write now: None."""
        self.show_proposal(facts)
        return None

    def show_proposal(self, facts: ProjectFacts) -> ProposePanel:
        """Open Propose harnesses… in the place of the Properties, the canvas beside it, and put
        the focus in its goals; when it is open already, it follows the diagram of now."""
        panel = self.proposal_panel
        if panel is None:
            shown = self.model()
            panel = ProposePanel(
                self.folder,
                self.diagram,
                facts,
                list(self.types.offered_kinds()),
                shown if shown else None,
                lambda ids: self.canvas.select([item_key("interface", i) for i in ids]),
                self.create_proposed,
                goals=self._proposal_goals,
            )
            panel.closed.connect(self.close_proposal)
            panel.back.connect(lambda: self.canvas.setFocus(Qt.FocusReason.ShortcutFocusReason))
            self.side.addWidget(panel)  # its parts scroll on a low screen, its buttons stay
            self.proposal_panel = panel
            self._side_sizes = self.splitter.sizes()
        elif self._proposal_stale():
            panel.set_facts(self.diagram, facts)
        if panel.outdated:  # created, then the diagram changed: propose again (PROP6-05)
            panel.refresh()
        self._proposal_of = (self.diagram, self._views_key)
        self.side.setCurrentWidget(panel)
        total = sum(self.splitter.sizes()) or self.splitter.width() or 1000
        canvas = max(PROPOSAL_CANVAS_LEAST, int(total * PROPOSAL_CANVAS_SHARE))
        self.splitter.setSizes([canvas, max(1, total - canvas)])
        panel.goals.setFocus(Qt.FocusReason.OtherFocusReason)
        return panel

    def close_proposal(self) -> None:
        """Close of Propose harnesses…: the Properties come back, with the canvas as wide as
        before; nothing is written."""
        panel = self.proposal_panel
        if panel is None:
            return
        self._proposal_timer.stop()
        panel.jobs.wait()
        self._proposal_goals = panel.kept_goals()
        self.proposal_panel = None
        self._proposal_of = None
        self.side.setCurrentIndex(0)
        self.side.removeWidget(panel)
        panel.deleteLater()
        if self._side_sizes and sum(self._side_sizes) > 0:
            self.splitter.setSizes(self._side_sizes)
        self._side_sizes = None
        self.canvas.setFocus(Qt.FocusReason.OtherFocusReason)
        self.show_message(S.PROP_CLOSED)

    def show_properties(self) -> None:
        """Enter on the canvas, a double-click on a block: the Properties with the cursor in the
        Name. While Propose harnesses… shows, it gives them its place and stays open behind
        them, with its goals; Diagram > Propose harnesses… brings it back. The Properties were
        out of reach and the cursor went into a hidden field (PROP6-03)."""
        panel = self.proposal_panel
        if panel is not None and self.side.currentWidget() is panel:
            self.side.setCurrentIndex(0)
            if self._side_sizes and sum(self._side_sizes) > 0:
                self.splitter.setSizes(self._side_sizes)
            self.show_message(S.PROP_BEHIND)
        super().show_properties()

    def _side_named(self, _index: int = -1) -> None:
        """The side panel is named for what it shows: a screen reader never said Propose
        harnesses when the panel took the place of the Properties (PROP6-07)."""
        panel = self.proposal_panel
        shown = panel is not None and self.side.currentWidget() is panel
        self.side.setAccessibleName(panel.heading.text() if shown and panel else S.SYS_SIDE)

    def _why_no_verification(self, errors: str, unreadable: str) -> str:
        """Why the harnesses are not compared with the diagram: `errors` while the diagram has
        errors, else `unreadable` with the harness that cannot be read (E2E-S-08: "the diagram
        has errors" sent the person to a diagram that Check called clean)."""
        if self.views_error is not None and not self._errors():
            return unreadable.format(error=self.views_error)
        return errors

    def library_changed(self) -> None:
        """A device of the library changed (Edit port…): an open proposal is worked out again,
        and its Create waits for it, as after a change of the diagram (E2E-S-03: it wrote the
        port names of before)."""
        super().library_changed()
        self._proposal_of = None
        self.proposal_follows()

    def _proposal_stale(self) -> bool:
        """Whether the diagram, the harness files or the library (`library_changed`) changed
        since the proposal was worked out."""
        of = self._proposal_of
        return of is None or of[0] is not self.diagram or of[1] != self._views_key

    def proposal_follows(self) -> None:
        """The diagram or the status was shown again: the open proposal follows, once the
        changes stop (`PROPOSAL_FOLLOW_MS`)."""
        if self.proposal_panel is not None and self._proposal_stale():
            self._proposal_timer.start()

    def follow_proposal(self) -> None:
        """Work the open proposal out again for the diagram and the harnesses of now; while the
        diagram has errors it says so and Create waits."""
        panel = self.proposal_panel
        if panel is None or not self._proposal_stale():
            return
        self._proposal_timer.stop()
        facts = self.proposal_facts()
        self._proposal_of = (self.diagram, self._views_key)
        if facts is None:
            panel.hold(self._why_no_verification(S.PROP_ERRORS, S.PROP_UNREADABLE))
            return
        panel.set_facts(self.diagram, facts)

    def create_proposed(self, rows: list[Row]) -> list[str] | None:
        """Create of Propose harnesses…: write the ticked `rows`; the names of the files written
        (None: nothing written, the status bar or the panel says why). A diagram changed since
        the proposal gets a new proposal first, to be checked before Create."""
        panel = self.proposal_panel
        if panel is not None and self._proposal_stale():
            self.follow_proposal()
            self.show_message(S.PROP_CHANGED)
            return None
        facts = panel.facts if panel is not None else self.proposal_facts()
        if facts is None:
            self.show_message(self._why_no_verification(S.PROP_ERRORS, S.PROP_UNREADABLE))
            return None
        made = self.write_proposed(rows, facts)
        return [p.stem for p in made] or None

    def propose_harnesses(self, rows: list[Row] | None = None) -> list[Path]:
        """Propose harnesses… (R222): which links not built yet go together into one harness,
        for the goals the person ranks; the panel beside the canvas shows the proposal and its
        Create writes the ticked rows as New harnesses… writes them (never over a file). `rows`
        skips the panel. Returns the files written."""
        facts = self.proposal_facts()
        if facts is None:
            self.show_message(self._why_no_verification(S.PROP_ERRORS, S.PROP_UNREADABLE))
            return []
        if rows is None:
            rows = self.ask_proposal(facts)
            if rows is None:
                return []
        return self.write_proposed(rows, facts)

    def write_proposed(self, rows: list[Row], facts: ProjectFacts) -> list[Path]:
        """Write the ticked `rows` of a proposal; the files written."""
        if not any(r.tick for r in rows):
            self.show_message(S.PROP_NOTHING)
            return []
        try:
            made = make_harnesses(self.diagram, self.folder, proposal_rows(rows), facts.library)
        except NewHarnessError as exc:
            self.show_message(S.BLK_NEW_FAILED.format(error=exc))
            return []
        names = ", ".join(m.path.stem for m in made)
        text = S.PROP_DONE if len(made) > 1 else S.PROP_DONE_ONE
        self.show_message(text.format(n=len(made), folder=self.folder.name, names=names))
        self.harnesses_changed()
        return [m.path for m in made]

    def _selection(self) -> None:
        """A link selected on the canvas selects the row of its harness in Propose harnesses…
        (design D10)."""
        super()._selection()
        panel = self.proposal_panel
        if panel is not None:
            ids = self.selected_interfaces()
            if ids:
                panel.show_row_of(ids[0])

    def implement(self, ids: list[str] | None = None) -> list[str]:
        """Ask the Workbench to add the interfaces `ids` (default: the selected ones) to
        `harness.implements` of its open harness."""
        ids = ids if ids is not None else self.selected_interfaces()
        if not ids:
            self.show_message(S.BLK_SELECT_LINKS)
            return []
        self.implement_requested.emit(list(ids))
        return list(ids)

    def port_link(
        self, a: str, b: str, from_port: str | None, to_port: str | None, kind: str | None = None
    ) -> str | None:
        """A link dragged from a port of block `a` to block `b` (snapped to its port `to_port`).
        When the ports serve a planned link between the two blocks, the drag builds it (as a
        double-click on that link: its harness opens or starts with these ports). Else it is a
        new interface named after the interface of the ports, so that both fit it, of the type
        of the toolbar; the name and the type stay editable."""
        if self._served(a, b, from_port, to_port):
            ids = self.link_between(a, b, from_port, to_port)
            return ids[0] if len(ids) == 1 else None
        ports = self.canvas.ports
        pa = port_of(ports, a, from_port) if from_port else None
        pb = port_of(ports, b, to_port) if to_port else None
        name = (pa.interface if pa else None) or (pb.interface if pb else None)
        kind = kind or str(self.link_type.currentData())
        taken = self.taken_link_ids()
        iid = block_edit.free_link_id(self.diagram, taken)
        if not self.apply(
            lambda d: block_edit.add_link(d, a, b, name, kind, taken)[0],
            S.BLK_UNDO_LINK.format(id=iid),
            [item_key("interface", iid)],
        ):
            return None
        ends = S.BLK_PORT_ENDS.format(
            a=a, pa=from_port or S.BLK_NO_PORT, b=b, pb=to_port or S.BLK_NO_PORT
        )
        if name and from_port and to_port:
            self.show_message(S.BLK_PORT_LINKED.format(id=iid, ends=ends, name=name))
        elif name:  # one end has no port (CHK-B12)
            block = b if from_port else a
            self.show_message(
                S.BLK_PORT_LINKED_ONE.format(id=iid, ends=ends, name=name, block=block)
            )
        else:
            self.show_message(S.BLK_PORT_LINKED_UNNAMED.format(id=iid, ends=ends))
            self.name_focus()
        return iid

    # ---- the state of a link for the Properties, the ports of a link (moved from EditorBase by
    # R172)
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
