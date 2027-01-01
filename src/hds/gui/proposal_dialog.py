# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Propose harnesses… of the System tab (roadmap R222): the goals in their order, the box
connectors to choose, the proposed harnesses with why their links are together, the score, and
Compare….

A panel beside the canvas, in the place of the Properties (`ProposePanel`, HF10-13, decision
D3; design D10): the window over the whole diagram hid the links a row groups, so a proposal was
judged blind. The canvas stays usable; a row selects its links there, a link selected there
selects its row, and a change of the diagram or of the harnesses gives a new proposal
(`set_facts`). Esc goes back to the canvas; Close takes the panel away.

The proposal is worked out in a worker thread (`ProposalJobs`), so the panel does not freeze on
a big project; the newest request wins, an older answer is dropped. While it works, the panel
says so and Create waits. Every change (a goal, its order, the most plugs, a box connector, a
link moved or kept alone) asks for a new proposal; the names and ticks the person changed stay
with their rows. Nothing is written until Create; then the editor writes the ticked rows as New
harnesses… writes them (`hds.block_harness.make_harnesses`). The proposal created stays shown,
with the harnesses made from it, until the person changes it (HF10-20), and **Export…** writes
it as a record for the review (`hds.proposal.record_text`, decision D4)."""

from __future__ import annotations

import datetime as dt
import json
import sys
from collections.abc import Callable, Sequence
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any

from PySide6.QtCore import (
    QEvent,
    QObject,
    QPoint,
    QRunnable,
    QSize,
    Qt,
    QThreadPool,
    QTimer,
    Signal,
)
from PySide6.QtGui import QAction, QGuiApplication, QKeyEvent, QResizeEvent, QShowEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from hds import __version__
from hds.block_harness import (
    NewHarnessError,
    check_names,
    folder_kinds,
    name_series,
    taken_names,
)
from hds.blocks import Diagram
from hds.gui import strings as S
from hds.gui.a11y import (
    announce,
    field_help,
    name_controls,
    refill_rows,
    set_text,
)
from hds.gui.dialogs import ask_yes_no, note_label
from hds.gui.icons import icon
from hds.gui.theme import current_theme, mark
from hds.proposal import (
    FILL_IN,
    GOAL_NAMES,
    GOAL_TIPS,
    GOALS,
    PLUGS,
    Ask,
    ProjectFacts,
    Proposal,
    Row,
    Settings,
    TeamGoals,
    alternatives,
    batch_rows,
    first_names,
    gather,
    goal_name,
    goals_sentence,
    propose,
    record_dict,
    record_text,
    write_team_goals,
)

MAX_PLUGS_TOP = 99  # the spin box of the most plugs; 0 shows "not set"
PROPOSAL_ROWS_LEAST = 4  # the proposal table keeps room for this many rows (VIS9-01)
PROPOSAL_ROWS_SHOWN = 4  # rows of their own height in sight before the settings scroll (PROP6-02)
NOTE_LINES_MOST = 8  # the lines under the proposal scroll beyond this many (PROP6-02)
NOTE_LINES_LEAST = 3  # and keep this many in sight in a small panel
ASK_ROWS_MOST = 3  # the table of box connectors to choose grows with its rows up to this


def _act(menu: QMenu, text: str, slot: Callable[[], None]) -> QAction:
    act = menu.addAction(text)
    act.triggered.connect(lambda _checked=False: slot())
    return act


class _Relay(QObject):
    done = Signal(int, object)  # the number of the request, the answer or the exception


class _Job(QRunnable):
    def __init__(self, relay: _Relay, number: int, work: Callable[[], object]) -> None:
        super().__init__()
        self.relay, self.number, self.work = relay, number, work

    def run(self) -> None:
        try:
            result: object = self.work()
        except Exception as exc:  # said in the window thread
            result = exc
        try:
            self.relay.done.emit(self.number, result)
        except RuntimeError:  # the window was closed meanwhile
            pass


class ProposalJobs(QObject):
    """Runs the work of the window in one worker thread; `done(number, result)` comes in the
    window thread, only for the newest request (`latest`)."""

    done = Signal(int, object)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._relay = _Relay(self)
        self._relay.done.connect(self._done, Qt.ConnectionType.QueuedConnection)
        self.latest = 0

    def start(self, work: Callable[[], object]) -> int:
        self.latest += 1
        self._pool.start(_Job(self._relay, self.latest, work))
        return self.latest

    def busy(self) -> bool:
        return self._pool.activeThreadCount() > 0

    def _done(self, number: int, result: object) -> None:
        self.done.emit(number, result)

    def wait(self) -> None:
        """Wait for the work on its way (the tests; closing the window)."""
        self._pool.waitForDone()


class CompareDialog(QDialog):
    """Compare…: one column per goal order, with the goals, the number of harnesses and the
    result of each goal; Use order n takes that order back to the window."""

    def __init__(self, proposals: Sequence[Proposal], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(S.PROP_COMPARE_TITLE)
        self.setObjectName("propose_compare")
        self.chosen: tuple[str, ...] | None = None
        box = QVBoxLayout(self)
        goals = list(proposals[0].settings.used_goals()) if proposals else []
        heads = [*S.PROP_COMPARE_ROWS, *(GOAL_NAMES[g] for g in goals)]
        self.table = QTableWidget(len(heads), len(proposals))
        self.table.setObjectName("propose_compare_table")
        self.table.setAccessibleName(S.PROP_COMPARE_TITLE)
        self.table.setVerticalHeaderLabels(heads)
        self.table.setHorizontalHeaderLabels(
            [S.PROP_COMPARE_YOURS, *(str(n + 1) for n in range(1, len(proposals)))]
        )
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setWordWrap(True)
        for col, p in enumerate(proposals):
            count = (
                S.PROP_COMPARE_COUNT_ONE if p.count == 1 else S.PROP_COMPARE_COUNT.format(n=p.count)
            )
            cells = [goals_sentence(p.settings), count]
            for g in goals:
                r = next((x for x in p.results if x.goal == g), None)
                cells.append("" if r is None else r.text)
            for row, text in enumerate(cells):
                self.table.setItem(row, col, QTableWidgetItem(text))
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        # the rows follow the width of their columns: sized once before the window showed,
        # "One link type per harness: met" was cut before "met" (VIS9-02)
        header.sectionResized.connect(lambda *_a: self.table.resizeRowsToContents())
        self.table.resizeRowsToContents()
        box.addWidget(self.table, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        for n, p in enumerate(proposals):
            if n == 0:
                continue  # the order of the window now
            b = buttons.addButton(
                S.PROP_COMPARE_USE.format(n=n + 1), QDialogButtonBox.ButtonRole.ActionRole
            )
            b.setObjectName(f"propose_compare_use_{n + 1}")
            order = p.settings.used_goals()
            b.clicked.connect(lambda _c=False, o=order: self._use(o))
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)
        self.resize(820, 360)
        name_controls(self)

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 (Qt)
        super().showEvent(event)
        self.fit_rows()

    def fit_rows(self) -> None:
        """Rows as high as their wrapped text at the width of now, and the window as high as
        its rows, up to the screen: the last goal row was behind a scroll bar (VIS9-02)."""
        table = self.table
        table.resizeRowsToContents()
        rows = sum(table.rowHeight(n) for n in range(table.rowCount()))
        need = table.horizontalHeader().height() + rows + 2 * table.frameWidth()
        if table.horizontalScrollBar().isVisible():
            need += table.horizontalScrollBar().height()
        screen = self.screen() or QGuiApplication.primaryScreen()
        top = 10_000 if screen is None else int(screen.availableGeometry().height() * 0.9)
        height = min(top, self.height() - table.height() + need)
        if height > self.height():
            self.resize(self.width(), height)

    def _use(self, order: tuple[str, ...]) -> None:
        self.chosen = order
        self.accept()


def export_path(name: str, chosen: str) -> Path:
    """The file of Export… for the `name` typed and the filter `chosen`: the JSON filter with the
    suggested `.txt` name wrote text into a file meant for a script (PROP6-09), so JSON gives a
    `.json` name; a name typed with `.json` stays JSON under any filter."""
    path = Path(name)
    if chosen.startswith("JSON") and path.suffix.lower() != ".json":
        path = (
            path.with_suffix(".json")
            if path.suffix.lower() == ".txt"
            else path.with_name(path.name + ".json")
        )
    return path


class _Lines(QScrollArea):
    """The lines under the proposal (the score, the harnesses created, where Export… wrote, an
    error): as high as their text, up to `NOTE_LINES_MOST` lines (`NOTE_LINES_LEAST` in a small
    panel), then they scroll."""

    def __init__(self, inner: QWidget) -> None:
        super().__init__()
        self.setWidget(inner)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        inner.installEventFilter(self)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 (Qt)
        if watched is self.widget() and event.type() == QEvent.Type.LayoutRequest:
            self.updateGeometry()  # a line came or went: the area follows
        return super().eventFilter(watched, event)

    def _need(self) -> int:
        inner = self.widget()
        lay = None if inner is None else inner.layout()
        if lay is None:
            return 0
        width = self.viewport().width() or self.width()
        return (
            lay.totalHeightForWidth(width) if lay.hasHeightForWidth() else lay.sizeHint().height()
        )

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt)
        most = self.fontMetrics().lineSpacing() * NOTE_LINES_MOST
        return QSize(super().sizeHint().width(), min(self._need(), most))

    def minimumSizeHint(self) -> QSize:  # noqa: N802 (Qt)
        least = self.fontMetrics().lineSpacing() * NOTE_LINES_LEAST
        return QSize(0, min(self.sizeHint().height(), least))


class _Parts(QWidget):
    """The parts of the panel in its scroll area: only as high as they need at the least, so
    that the scroll area gives the room of a low screen to the table of the proposal (its
    stretch) rather than to the preferred height of every part (the table fell below the
    bottom of a laptop screen)."""

    def heightForWidth(self, width: int) -> int:  # noqa: N802 (Qt)
        lay = self.layout()
        return (
            lay.minimumHeightForWidth(width) if lay is not None else super().heightForWidth(width)
        )


class ProposePanel(QWidget):
    """Propose harnesses… beside the canvas (see the module). `create(rows)` writes the ticked
    rows and gives the names of the files written (None: nothing written, the editor said
    why); `closed` asks the editor to take the panel away, `back` to put the focus on the
    canvas."""

    COL_NAME, COL_KIND, COL_LINKS, COL_PLUGS, COL_WHY = range(5)

    closed = Signal()
    back = Signal()

    def __init__(
        self,
        folder: Path,
        diagram: Diagram,
        facts: ProjectFacts,
        kinds: list[str],
        model: str | None,
        show_links: Callable[[list[str]], None] | None = None,
        create: Callable[[list[Row]], list[str] | None] | None = None,
        parent: QWidget | None = None,
        goals: tuple[tuple[str, ...], int | None] | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("block_propose_harnesses")
        # the goals ticked in their order and the most plugs of the panel closed before, which
        # come before those of the team (PROP6-03)
        self._goals_before = goals
        self.setAccessibleName(S.PROP_TITLE)
        self.folder, self.diagram, self.facts = folder, diagram, facts
        self.on_create = create
        # the harnesses created from the proposal shown: it stays shown, Create waits for a
        # change (HF10-20); () while the proposal shown is not created
        self.created: tuple[str, ...] = ()
        self.created_rows: list[Row] | None = None  # the rows of the last Create (the tests)
        self._creating = False  # Create writes: the editor follows, the proposal stays
        # new facts came while Create ran but nothing was written (the diagram had changed
        # since the proposal): Create asks for the proposal of the diagram of now (PROP6-01)
        self._facts_came = False
        self._kept_diagram: Diagram | None = None  # the diagram of the proposal created
        # the diagram changed after Create: the proposal shown is of the diagram before, and
        # Diagram > Propose harnesses… proposes again (PROP6-05)
        self.outdated = False
        self.held = ""  # why no proposal can be worked out now (the diagram has errors)
        self.team = facts.team  # the goals of config/proposal.json now (D7)
        self.team_saved = False  # Save for team wrote the goals shown: the note says so
        self.show_links = show_links
        self.proposal: Proposal | None = None
        self.ports: dict[tuple[str, str], str] = {}
        self.together: list[tuple[str, str]] = []
        self.alone: set[str] = set()
        self.kinds: dict[str, str] = {}  # a link to test equipment -> the kind chosen for it
        self.kind_choices = list(kinds)
        self.names: dict[tuple[str | None, tuple[str, ...]], str] = {}
        # the drop-downs of the questions by (link, block) and of the Kind cells by the links of
        # their row (not by the row key: it holds the kind, which the box changes)
        self._ask_boxes: dict[tuple[str, str], QComboBox] = {}
        self._kind_boxes: dict[tuple[str, ...], QComboBox] = {}
        # the links of each row and whether it has a Kind cell, as last filled
        self._row_shape: list[tuple[tuple[str, ...], bool]] = []
        self.ticks: dict[tuple[str | None, tuple[str, ...]], bool] = {}
        self.jobs = ProposalJobs(self)
        self.jobs.done.connect(self._answer)
        self._asked = 0
        self._compare = 0
        # the parts scroll on a low screen (a laptop beside the canvas); Create, Export… and
        # Close stay in sight under them
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        inner = _Parts()
        inner.setObjectName("propose_inner")
        box = QVBoxLayout(inner)
        theme = current_theme()
        box.setContentsMargins(theme.space(8), theme.space(4), theme.space(8), theme.space(4))
        self.body = QScrollArea()
        self.body.setObjectName("propose_body")
        self.body.setWidget(inner)
        self.body.setWidgetResizable(True)
        self.body.setFrameShape(QFrame.Shape.NoFrame)
        # no Tab stop of its own: a screen reader said only "Side panel" there (PROP6-07)
        self.body.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        # the heading names the folder; what the panel does is its tooltip and the description
        # of the panel, so that a laptop screen keeps room for the proposal (HF10-13)
        intro = S.PROP_INTRO.format(folder=folder.name or folder)
        self.heading = QLabel(S.PROP_HEADING.format(folder=folder.name or folder))
        self.heading.setObjectName("propose_heading")
        self.heading.setToolTip(intro)
        mark(self.heading, "heading")
        box.addWidget(self.heading)
        self.setAccessibleDescription(intro)
        # For model and First name beside the goals, with the most plugs: one band of settings,
        # so that a laptop screen keeps room for the rows of the proposal (VIS9-01)
        form = QFormLayout()
        self.model_box = QComboBox()
        self.model_box.setObjectName("propose_model")
        self.model_box.addItem(S.PROP_EACH, None)
        for k in kinds:
            self.model_box.addItem(k, k)
        self.model_box.setCurrentIndex(max(0, self.model_box.findData(model) if model else 0))
        form.addRow(S.PROP_MODEL, self.model_box)
        # a folder with no numbered harness yet: the first name sets the series of all of them,
        # not harness-1 … harness-N, as in New harnesses… (PRW-13, R227)
        self.first = QLineEdit()
        self.first.setObjectName("propose_first")
        self.first.setPlaceholderText(S.BLK_MANY_FIRST_HINT)
        self.first.setToolTip(S.BLK_MANY_FIRST_TIP)
        self.first.setAccessibleName(S.BLK_MANY_FIRST)
        self.new_series = name_series(list(folder_kinds(folder))) is None
        if self.new_series:
            form.addRow(S.BLK_MANY_FIRST, self.first)
        else:
            self.first.setVisible(False)
        self.first.editingFinished.connect(self.renumber)
        self._goals_row = self._goals_area(form)
        box.addLayout(self._goals_row)
        self.sentence = note_label("")
        self.sentence.setObjectName("propose_sentence")
        box.addWidget(self.sentence)
        self.team_note = note_label("")
        self.team_note.setObjectName("propose_team_note")
        box.addWidget(self.team_note)
        self.table = QTableWidget(0, 5)
        self.table.setObjectName("propose_table")
        self.table.setAccessibleName(S.PROP_TABLE)
        field_help(self.table, S.PROP_TABLE_HELP)
        self.table.setHorizontalHeaderLabels(list(S.PROP_COLUMNS))
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.verticalHeader().setVisible(False)
        self.table.setWordWrap(True)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._menu_at)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        # Plugs and Why and notes share the width left and wrap, rather than running off to the
        # right behind a scroll bar (PROP6-02)
        header.setSectionResizeMode(self.COL_PLUGS, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(self.COL_WHY, QHeaderView.ResizeMode.Stretch)
        header.sectionResized.connect(self._why_resized)
        rows = self.table.verticalHeader().defaultSectionSize() * PROPOSAL_ROWS_LEAST
        self.table.setMinimumHeight(rows + header.sizeHint().height())
        # the box connectors to choose scroll with the settings above the proposal; the rows
        # of the proposal stay out of the scroll, below a line that moves, so that a laptop
        # screen shows several of them beside the canvas, not about one (PROP6-02)
        box.addWidget(self._asks_area(), 10)  # room to spare goes to the questions first
        box.addStretch(1)
        self.split = QSplitter(Qt.Orientation.Vertical)
        self.split.setObjectName("propose_split")
        self.split.setChildrenCollapsible(False)
        self.split.addWidget(self.body)
        self.split.addWidget(self.table)
        self.split.setStretchFactor(0, 0)
        self.split.setStretchFactor(1, 1)
        self._split_moved = False  # the person moved the line: the panel keeps it there
        self.split.splitterMoved.connect(self._moved_split)
        outer.addWidget(self.split, 1)
        # the lines under the proposal: the score, the harnesses created, where Export… wrote,
        # an error; out of the scroll, so that they are in sight on a laptop (PROP6-02)
        notes = QWidget()
        notes.setObjectName("propose_notes")
        lines = QVBoxLayout(notes)
        lines.setContentsMargins(theme.space(8), theme.space(4), theme.space(8), 0)
        lines.setSpacing(theme.space(4))
        self.working = note_label("")
        self.working.setObjectName("propose_working")
        lines.addWidget(self.working)
        self.score = note_label("")
        self.score.setObjectName("propose_score")
        lines.addWidget(self.score)
        self.others = note_label("")
        self.others.setObjectName("propose_others")
        lines.addWidget(self.others)
        self.error = note_label("")
        self.error.setObjectName("propose_error")
        lines.addWidget(self.error)
        # the harnesses created from the proposal shown, and that it stays (HF10-20)
        self.kept = note_label("")
        self.kept.setObjectName("propose_kept")
        lines.addWidget(self.kept)
        for line in (self.others, self.error, self.kept):
            line.setVisible(False)  # an empty line takes no room under the proposal
        self.notes = _Lines(notes)
        self.notes.setObjectName("propose_notes_area")
        outer.addWidget(self.notes)
        # the line above the proposal follows the size of the panel and the rows shown, until
        # the person moves it
        self._fit_timer = QTimer(self)
        self._fit_timer.setSingleShot(True)
        self._fit_timer.setInterval(0)
        self._fit_timer.timeout.connect(self.fit_split)
        buttons = self._buttons()
        buttons.setContentsMargins(theme.space(8), theme.space(4), theme.space(8), theme.space(8))
        outer.addWidget(buttons)
        self.model_box.currentIndexChanged.connect(lambda _i: self.refresh())
        self.table.itemChanged.connect(self._edited)
        self.table.currentCellChanged.connect(lambda *_a: self._row_shown())
        self._tab_order()
        name_controls(self)
        self._start_goals()  # the team's goals, else none ticked; also the first proposal
        self.goals.setFocus()

    # ---- the parts of the window ------------------------------------------------------------
    def _goals_area(self, more: QFormLayout) -> QHBoxLayout:
        """The goals with Up, Down and Save for team, and beside them `more` (For model, First
        name) with the most plugs and Same harnesses."""
        row = QHBoxLayout()
        self.goals = QListWidget()
        self.goals.setObjectName("propose_goals")
        self.goals.setAccessibleName(S.PROP_GOALS)
        self.goals.setToolTip(S.PROP_GOALS_TIP)
        for g in GOALS:
            item = QListWidgetItem(GOAL_NAMES[g])
            item.setData(Qt.ItemDataRole.UserRole, g)
            item.setToolTip(GOAL_TIPS[g])
            item.setFlags(
                Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsSelectable
                | Qt.ItemFlag.ItemIsUserCheckable
            )
            item.setCheckState(Qt.CheckState.Unchecked)
            self.goals.addItem(item)
        self.goals.setCurrentRow(0)
        frame = 2 * self.goals.frameWidth() + 2
        self.goals.setFixedHeight(self.goals.sizeHintForRow(0) * len(GOALS) + frame)
        self.goals.itemChanged.connect(self._ticked)
        self.goals.installEventFilter(self)
        side = QVBoxLayout()
        head = QHBoxLayout()
        head.addWidget(QLabel(S.PROP_GOALS))
        head.addStretch(1)
        side.addLayout(head)
        # Up and Down as two icon buttons beside the list and Save for team as a flat button
        # on the line of the label above it: three full-width buttons beside the list took its
        # width, so a goal was cut and a sideways bar hid the fifth goal on a laptop (VIS10-24)
        self.up = QToolButton()
        self.up.setText(S.PROP_UP)
        self.up.setIcon(icon("arrow-up"))
        self.up.setToolTip(S.PROP_UP_NAME)
        self.up.setObjectName("propose_up")
        self.up.setAccessibleName(S.PROP_UP_NAME)
        self.up.clicked.connect(lambda: self.move_goal(-1))
        self.down = QToolButton()
        self.down.setText(S.PROP_DOWN)
        self.down.setIcon(icon("arrow-down"))
        self.down.setToolTip(S.PROP_DOWN_NAME)
        self.down.setObjectName("propose_down")
        self.down.setAccessibleName(S.PROP_DOWN_NAME)
        self.down.clicked.connect(lambda: self.move_goal(1))
        arrows = QVBoxLayout()
        arrows.addWidget(self.up)
        arrows.addWidget(self.down)
        arrows.addStretch(1)
        goals_row = QHBoxLayout()
        goals_row.addWidget(self.goals, 1)
        goals_row.addLayout(arrows)
        side.addLayout(goals_row)
        # the goals of the team (D7): config/proposal.json, where this window starts from
        self.save_team = QPushButton(icon("save"), S.PROP_SAVE_TEAM)
        self.save_team.setObjectName("propose_save_team")
        self.save_team.setAccessibleName(S.PROP_SAVE_TEAM_NAME)
        self.save_team.setToolTip(S.PROP_SAVE_TEAM_TIP)
        self.save_team.clicked.connect(self.save_for_team)
        self.save_team.setAutoDefault(False)
        mark(self.save_team, "ghost")
        head.addWidget(self.save_team)
        side.addStretch(1)
        row.addLayout(side, 1)
        self.max_plugs = QSpinBox()
        self.max_plugs.setObjectName("propose_max_plugs")
        self.max_plugs.setRange(0, MAX_PLUGS_TOP)
        self.max_plugs.setSpecialValueText(S.PROP_MAX_PLUGS_NONE)
        self.max_plugs.setToolTip(S.PROP_MAX_PLUGS_TIP)
        self.max_plugs.valueChanged.connect(lambda _v: self.refresh())
        more.addRow(S.PROP_MAX_PLUGS, self.max_plugs)
        self.same = QCheckBox(S.PROP_SAME)
        self.same.setObjectName("propose_same")
        self.same.setToolTip(S.PROP_SAME_TIP)
        self.same.setChecked(True)
        self.same.toggled.connect(lambda _on: self.refresh())
        more.addRow(self.same)
        # where the goals of the team come from, written with Save for team (REC-22)
        self.team_source = QLineEdit()
        self.team_source.setObjectName("propose_team_source")
        self.team_source.setPlaceholderText(S.PROP_TEAM_SOURCE_HOLDER)
        self.team_source.setToolTip(S.PROP_TEAM_SOURCE_TIP)
        more.addRow(S.PROP_TEAM_SOURCE, self.team_source)
        row.addLayout(more)
        return row

    def _asks_area(self) -> QWidget:
        self.asks_box = QWidget()
        lay = QVBoxLayout(self.asks_box)
        lay.setContentsMargins(0, 0, 0, 0)
        # one line beside the canvas: why HDS asks is in the tooltip and the help of the table,
        # so that a laptop screen keeps room for the proposal (HF10-13)
        self.asks_head = QLabel(S.PROP_ASKS)
        self.asks_head.setToolTip(S.PROP_ASKS_NOTE)
        lay.addWidget(self.asks_head)
        self.asks = QTableWidget(0, 3)
        self.asks.setObjectName("propose_asks")
        self.asks.setAccessibleName(S.PROP_ASKS)
        field_help(self.asks, f"{S.PROP_ASKS_NOTE} {S.PROP_ASKS_HELP}")
        self.asks.setHorizontalHeaderLabels(list(S.PROP_ASK_COLUMNS))
        self.asks.verticalHeader().setVisible(False)
        self.asks.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.asks.horizontalHeader().setStretchLastSection(True)
        lay.addWidget(self.asks)
        self.asks_box.setVisible(False)
        return self.asks_box

    def _buttons(self) -> QDialogButtonBox:
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        self.ok = buttons.addButton(S.PROP_CREATE_WAIT, QDialogButtonBox.ButtonRole.AcceptRole)
        self.ok.setObjectName("propose_create")
        # the text and the screen reader name go together: the name stayed "OK" (A11Y4-02)
        set_text(self.ok, S.PROP_CREATE_WAIT)
        self.ok.setToolTip(S.PROP_CREATE_TIP)
        self.close_button = buttons.button(QDialogButtonBox.StandardButton.Close)
        self.close_button.setObjectName("propose_close")
        set_text(self.close_button, S.PROP_CLOSE)
        self.close_button.setToolTip(S.PROP_CLOSE_TIP)
        self.change = buttons.addButton(S.PROP_CHANGE, QDialogButtonBox.ButtonRole.ActionRole)
        self.change.setObjectName("propose_change")
        self.change.setToolTip(S.PROP_CHANGE_TIP)
        self.change.clicked.connect(self._menu_here)
        self.compare = buttons.addButton(S.PROP_COMPARE, QDialogButtonBox.ButtonRole.ActionRole)
        self.compare.setObjectName("propose_compare_button")
        self.compare.setToolTip(S.PROP_COMPARE_TIP)
        self.compare.clicked.connect(self.ask_compare)
        # a record of the proposal for the review, also after Create (HF10-20, D4)
        self.export_button = buttons.addButton(
            S.PROP_EXPORT, QDialogButtonBox.ButtonRole.ActionRole
        )
        self.export_button.setObjectName("propose_export")
        self.export_button.setToolTip(S.PROP_EXPORT_TIP)
        self.export_button.setEnabled(False)
        self.export_button.clicked.connect(lambda _c=False: self.export())
        buttons.accepted.connect(self.create_ticked)
        buttons.rejected.connect(self.close_panel)
        for b in buttons.buttons():
            if isinstance(b, QPushButton):
                b.setAutoDefault(False)  # Enter in a combo or the goal list creates nothing
                b.setDefault(False)
        return buttons

    def _tab_order(self) -> None:
        """As the band of settings reads from left to right: the goals, Up, Down, Save for
        team, For model, First name, the most plugs, Same, the source of the team goals; then
        the questions (each combo after the table, see `_fill_asks`), the proposal, the
        buttons."""
        chain = [
            self.goals,
            self.up,
            self.down,
            self.save_team,
            self.model_box,
            self.first,
            self.max_plugs,
            self.same,
            self.team_source,
        ]
        chain += [self.asks, self.table]
        for a, b in zip(chain, chain[1:], strict=False):
            QWidget.setTabOrder(a, b)

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 (Qt)
        super().showEvent(event)
        self.ok.setDefault(False)  # the button box makes its first accept button the default
        self._fit_timer.start()

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt)
        super().resizeEvent(event)
        self._fit_timer.start()

    def _why_resized(self, index: int, _old: int, _new: int) -> None:
        if index in (self.COL_PLUGS, self.COL_WHY):  # the rows follow the wrapped text
            self.table.resizeRowsToContents()

    def _moved_split(self, *_args: int) -> None:
        self._split_moved = True

    def fit_split(self) -> None:
        """The line between the settings and the proposal: the settings and the questions as
        high as they need, but never so high that fewer than `PROPOSAL_ROWS_SHOWN` rows of the
        proposal are in sight; they scroll then, with the heading and the goals always in sight.
        On a laptop the settings scrolled with the proposal, which showed about one row
        (PROP6-02). Not after the person moved the line."""
        if self._split_moved:
            return
        total = sum(self.split.sizes())
        if total <= 0:
            return
        table = self.table
        heights = [table.rowHeight(n) for n in range(table.rowCount())][:PROPOSAL_ROWS_SHOWN]
        heights += [table.verticalHeader().defaultSectionSize()] * (
            PROPOSAL_ROWS_SHOWN - len(heights)
        )
        frame = table.horizontalHeader().sizeHint().height() + 2 * table.frameWidth()
        want = max(table.minimumHeight(), frame + sum(heights))
        inner = self.body.widget()
        width = self.body.viewport().width() or self.body.width()
        lay = inner.layout() if inner is not None else None
        if lay is None:
            need = 0
        elif lay.hasHeightForWidth():  # all of the settings and every question, as preferred
            need = lay.totalHeightForWidth(width)
        else:
            need = lay.totalSizeHint().height()
        if self.asks_box.isVisibleTo(self):  # every question in sight when there is room
            asks = self.asks
            need += max(0, asks.maximumHeight() - max(asks.height(), asks.minimumHeight()))
        # the heading and the band of the goals stay in sight, the rest scrolls: the goals are
        # where the focus starts
        box = inner.layout() if inner is not None else None
        top_m, bottom_m = (
            (0, 0) if box is None else (box.contentsMargins().top(), box.contentsMargins().bottom())
        )
        spacing = 0 if box is None else max(0, box.spacing())
        least = (
            top_m
            + self.heading.sizeHint().height()
            + spacing
            + self._goals_row.sizeHint().height()
            + bottom_m
        )
        self.body.setMinimumHeight(min(least, max(1, total - want)))
        top = max(least, min(need, total - want))
        if self.split.sizes()[0] != top:
            self.split.setSizes([top, max(1, total - top)])

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 (Qt)
        """Enter does not create (Create is a click or Alt+C, PRW-04, HF10-14); Esc goes back
        to the canvas, as from the Properties, and keeps the panel and its goals (closing it
        lost the ranked goals, HF10-13)."""
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            event.accept()
            return
        if event.key() == Qt.Key.Key_Escape:
            event.accept()
            self.back.emit()
            return
        super().keyPressEvent(event)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 (Qt)
        """Ctrl+Up and Ctrl+Down (or Alt) in the goal list move the current goal."""
        if watched is self.goals and event.type() == QEvent.Type.KeyPress:
            assert isinstance(event, QKeyEvent)
            mods = event.modifiers() & (
                Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier
            )
            if mods and event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                self.move_goal(-1 if event.key() == Qt.Key.Key_Up else 1)
                return True
        return super().eventFilter(watched, event)

    def kept_goals(self) -> tuple[tuple[str, ...], int | None]:
        """The goals ticked in their order and the most plugs, for the next panel."""
        return tuple(self.ticked_goals()), self.max_plugs.value() or None

    def close_panel(self) -> None:
        """Close: the editor takes the panel away (nothing is written)."""
        self.jobs.wait()  # no answer comes back into a panel taken away
        self.closed.emit()

    def set_facts(self, diagram: Diagram, facts: ProjectFacts) -> None:
        """The diagram or the harnesses of the folder changed beside the panel (a link drawn,
        a harness saved): a new proposal for them. A proposal that was created stays shown
        until the person changes it (HF10-20); the next change works on these facts, and a
        change of the diagram says that it is of the diagram before (PROP6-05), until the
        change is undone (CHKK-04). Facts that come
        while Create runs ask for a new proposal once it wrote nothing (PROP6-01)."""
        self.diagram, self.facts = diagram, facts
        self.held = ""
        if self._creating:
            self._facts_came = True
            return
        if self.created:
            # an error line of a diagram fixed again goes, and Export… is back (PROP6-06)
            self._error("")
            self.export_button.setEnabled(self.proposal is not None)
            # by value, the types too: a change undone makes the line say so again (CHKK-04)
            kept = self._kept_diagram
            outdated = kept is None or diagram != kept or diagram.types != kept.types
            if outdated != self.outdated:
                self.outdated = outdated
                self._show_kept()
            return
        self.refresh()

    def hold(self, text: str) -> None:
        """No proposal for the diagram of now (it has errors): say `text`, Create and Export…
        wait for `set_facts`."""
        self.held = text
        self.jobs.wait()
        self.working.setText("")
        self.working.setVisible(False)
        self._error(text)
        self.ok.setEnabled(False)
        self.export_button.setEnabled(False)

    # ---- the settings ------------------------------------------------------------------------
    def ticked_goals(self) -> list[str]:
        out = []
        for n in range(self.goals.count()):
            item = self.goals.item(n)
            if item.checkState() == Qt.CheckState.Checked:
                out.append(str(item.data(Qt.ItemDataRole.UserRole)))
        return out

    def _ticked(self, item: QListWidgetItem) -> None:
        """A goal ticked goes below the goals ticked before it; one unticked goes below the
        ticked ones (PRW-07)."""
        goal = str(item.data(Qt.ItemDataRole.UserRole))
        ticked = [g for g in self.ticked_goals() if g != goal]
        if item.checkState() == Qt.CheckState.Checked:
            ticked.append(goal)
        order = self.order()
        rest = [g for g in order if g not in ticked]
        self._place([*ticked, *rest], ticked, goal)
        self.refresh()

    def order(self) -> list[str]:
        """The goals in the order of the list."""
        return [
            str(self.goals.item(n).data(Qt.ItemDataRole.UserRole))
            for n in range(self.goals.count())
        ]

    def _place(self, order: Sequence[str], ticked: Sequence[str], current: str | None) -> None:
        """Show the goals in `order`, `ticked` ticked with their rank (`1. Fewest harnesses`).
        The items are changed in place, never built anew: a screen reader read the whole window
        again (its intro, the list and its 45-word help) after each tick or move of a goal when
        the list was cleared, and said the rank of the goal only at the end (A11Y4-01; P-A3, a
        plain Qt list does the same). Only what changed is said: the item and its state."""
        unchecked = (
            {} if self.proposal is None else {r.goal for r in self.proposal.results if r.unchecked}
        )
        self.goals.blockSignals(True)
        for n, g in enumerate(order):
            name = GOAL_NAMES[g]
            if g in ticked:
                name = f"{list(ticked).index(g) + 1}. {name}"
                if g in unchecked:
                    name = S.PROP_GOAL_NOT_CHECKED.format(goal=name)
            item = self.goals.item(n)
            if item is None:  # the goals of the window are fixed; only the first fill adds
                item = QListWidgetItem()
                item.setFlags(
                    Qt.ItemFlag.ItemIsEnabled
                    | Qt.ItemFlag.ItemIsSelectable
                    | Qt.ItemFlag.ItemIsUserCheckable
                )
                self.goals.addItem(item)
            state = Qt.CheckState.Checked if g in ticked else Qt.CheckState.Unchecked
            if item.data(Qt.ItemDataRole.UserRole) != g:
                item.setData(Qt.ItemDataRole.UserRole, g)
                item.setToolTip(GOAL_TIPS[g])
            if item.text() != name:
                item.setText(name)
            if item.checkState() != state:
                item.setCheckState(state)
        row = list(order).index(current) if current is not None and current in order else 0
        if self.goals.currentRow() != row:
            self.goals.setCurrentRow(row)
        self.goals.blockSignals(False)

    def _start_goals(self) -> None:
        """The goals of the team (config/proposal.json, D7) ticked in their order, with their
        most plugs; without the file no goal is ticked, as on the command line (PRW-11). A file
        that cannot be read is not written over from here (PRW-16)."""
        team, problem = self.team, self.facts.team_problem
        if problem:
            self.save_team.setEnabled(False)
            self.save_team.setToolTip(S.PROP_SAVE_TEAM_OFF)
        if team is not None:  # the source of the goals in the file (REC-22)
            self.team_source.setText(dict(team.sources).get("goals", ""))
        if self._goals_before is not None:  # the goals of the panel closed before (PROP6-03)
            ticked, most = self._goals_before
            self.max_plugs.blockSignals(True)
            self.max_plugs.setValue(min(most or 0, MAX_PLUGS_TOP))
            self.max_plugs.blockSignals(False)
            self.set_goals(tuple(g for g in ticked if g in GOALS))
            return
        if team is None:
            self.set_goals(())
            return
        if team.max_plugs is not None:
            self.max_plugs.blockSignals(True)
            self.max_plugs.setValue(min(team.max_plugs, MAX_PLUGS_TOP))
            self.max_plugs.blockSignals(False)
        self.set_goals(team.goals)

    def _team_of(self, settings: Settings) -> TeamGoals:
        """The goals that Save for team writes: those that count now, the most plugs and the
        `_sources` of the file, with the Source field as the source of the goals and the most
        plugs (REC-22; empty: the sources of the file stay)."""
        team = TeamGoals(tuple(settings.used_goals()), settings.max_plugs)
        sources = dict(self.team.sources) if self.team is not None else {}
        text = self.team_source.text().strip()
        if text:
            sources["goals"] = text
            if team.max_plugs is not None:
                sources["max_plugs"] = text
        return replace(team, sources=tuple(sources.items()))

    def _show_team(self, settings: Settings) -> None:
        """The line under the goals: the goals of the team, whether those ticked differ from
        them (PRW-21), or why the file is not used."""
        same = self._same_as_team(settings)
        if not (self.team_saved and same):  # else: "Saved for the team …" stays
            self.team_saved = False
            if self.facts.team_problem:
                text = S.PROP_TEAM_PROBLEM.format(problem=self.facts.team_problem)
            elif self.team is None:
                text = ""
            elif same:
                text = S.PROP_TEAM_FROM
            else:
                text = S.PROP_TEAM_DIFFERS.format(goals=self._goal_words(self.team))
            self.team_note.setText(text)
        self.team_note.setVisible(bool(self.team_note.text()))

    def _same_as_team(self, settings: Settings) -> bool:
        team, now = self.team, self._team_of(settings)
        if team is None:
            return False
        plugs = PLUGS in team.goals
        return team.goals == now.goals and (not plugs or team.max_plugs == now.max_plugs)

    @staticmethod
    def _goal_words(team: TeamGoals) -> str:
        names = [goal_name(g, team.max_plugs) for g in team.goals]
        return ", ".join(names) if names else S.PROP_TEAM_NONE

    def save_for_team(self) -> bool:
        """Save the goals that count now, in their order, and the most plugs in
        config/proposal.json (D7); a file with other goals is replaced only when the person says
        so (PRW-16)."""
        if self.facts.team_problem:
            return False
        settings = self.settings()
        team = self._team_of(settings)
        if self.team is not None and not self._same_as_team(settings):
            ask = S.PROP_TEAM_REPLACE.format(
                old=self._goal_words(self.team), new=self._goal_words(team)
            )
            if not self.confirm_team(ask):
                return False
        config = self.facts.config_dir or self.folder / "config"
        try:
            path = write_team_goals(config, team)
        except (OSError, ValueError) as exc:
            self.team_note.setText(S.PROP_TEAM_FAILED.format(problem=exc))
            self.team_note.setVisible(True)
            return False
        first = self.team is None  # the first save: say what it does to an older seat (UPG-11)
        self.team = team
        self.team_saved = True
        shown = path.relative_to(self.folder) if path.is_relative_to(self.folder) else path
        text = S.PROP_TEAM_SAVED.format(path=shown.as_posix(), goals=self._goal_words(team))
        self.team_note.setText(f"{text} {S.PROP_TEAM_OLDER}" if first else text)
        self.team_note.setVisible(True)
        return True

    def confirm_team(self, text: str) -> bool:
        """Ask before other goals replace those of the team; No is the default (a test seam)."""
        return ask_yes_no(self, S.PROP_SAVE_TEAM_NAME, text, default_yes=False)

    def set_goals(self, goals: Sequence[str]) -> None:
        """Tick `goals` in this order, first; the others follow unticked."""
        order = [*goals, *(g for g in GOALS if g not in goals)]
        self._place(order, list(goals), order[0] if order else None)
        self.refresh()

    def move_goal(self, step: int) -> None:
        """Up (-1) or Down (+1): the current goal moves one place."""
        n = self.goals.currentRow()
        m = n + step
        if n < 0 or not 0 <= m < self.goals.count():
            return
        order = self.order()
        goal = order[n]
        order[n], order[m] = order[m], order[n]
        ticked = [g for g in order if g in self.ticked_goals()]
        self._place(order, ticked, goal)
        self.refresh()

    def settings(self) -> Settings:
        data = self.model_box.currentData()
        most = self.max_plugs.value()
        return Settings(
            tuple(self.ticked_goals()),
            most or None,
            self.same.isChecked(),
            None if data is None else str(data),
            dict(self.ports),
            tuple(self.together),
            frozenset(self.alone),
            dict(self.kinds),
        )

    # ---- working out -------------------------------------------------------------------------
    def work(self, settings: Settings) -> Callable[[], Proposal]:
        diagram, f = self.diagram, self.facts

        def run() -> Proposal:
            return propose(
                diagram,
                f.result,
                f.library,
                settings,
                f.harness_kinds,
                f.uses,
                f.pairs,
                f.pairs_why,
            )

        return run

    def refresh(self) -> None:
        """Ask for a new proposal for the settings of now (the newest request wins)."""
        self._keep(())
        settings = self.settings()
        if self.held:  # the facts are of a diagram with errors: no proposal until it is fixed
            self.sentence.setText(goals_sentence(settings))
            self._error(self.held)
            return
        self.sentence.setText(goals_sentence(settings))
        self._show_team(settings)
        two = len(settings.used_goals()) >= 2
        self.compare.setEnabled(two)
        self.compare.setToolTip(S.PROP_COMPARE_TIP if two else S.PROP_COMPARE_ONE)
        self.working.setText(S.PROP_WORKING)
        self.working.setVisible(True)
        self.ok.setEnabled(False)
        self.export_button.setEnabled(False)
        self._asked = self.jobs.start(self.work(settings))

    def _answer(self, number: int, result: object) -> None:
        if number == self._compare:
            self._compared(result)
            return
        if number != self._asked:
            return  # an older proposal: a newer one is on its way
        self.working.setText("")
        self.working.setVisible(False)
        if isinstance(result, Exception):
            self._error(S.PROP_FAILED.format(error=result))
            return
        assert isinstance(result, Proposal)
        self._error("")
        self.proposal = result
        self.fill(result)
        self.export_button.setEnabled(True)
        current = self.goals.currentItem()
        goal = None if current is None else str(current.data(Qt.ItemDataRole.UserRole))
        self._place(self.order(), self.ticked_goals(), goal)  # "(not checked)" marks
        announce(self.score, result.summary())

    def _error(self, text: str) -> None:
        self.error.setText(text)
        self.error.setVisible(bool(text))
        if text:
            announce(self.error, text)

    # ---- showing -------------------------------------------------------------------------------
    def fill(self, p: Proposal) -> None:
        held = self._held_focus()
        self._fill_asks(p)
        shape = [(r.links, r.free_kind) for r in p.rows]
        if shape and shape == self._row_shape and self.table.rowCount() == len(shape):
            self._update_rows(p)
        else:
            self._fill_rows(p)
        self._row_shape = shape
        self.table.resizeRowsToContents()
        self._fit_timer.start()
        lines = [p.summary(), *(r.cost for r in p.results if r.cost), *p.notes]
        if not p.rows:
            lines.insert(0, S.PROP_NONE)
        self.score.setText("\n".join(lines))
        others = []
        if p.built:
            built = ", ".join(f"{b.link} ({', '.join(b.harnesses)})" for b in p.built)
            others.append(S.PROP_BUILT.format(links=built))
        if p.skipped:
            others.append(
                S.PROP_SKIPPED.format(links="; ".join(f"{x.link}: {x.why}" for x in p.skipped))
            )
        self.others.setText("\n".join(others))
        self.others.setVisible(bool(others))
        if self.first.text().strip():
            self.renumber()  # the series typed holds for the next proposal too
        self._count()
        self._give_back_focus(held)

    def _row_cells(self, r: Row) -> tuple[str, str, str, str]:
        """The texts of the cells after the name of the row `r`: kind, labels, plugs, why."""
        return (
            r.kind or S.NOT_SET,
            "\n".join(r.labels),
            f"{len(r.plugs)}: {', '.join(r.plugs)}",
            "\n".join([*(f"together: {w}" for w in r.why), *r.problems]),
        )

    def _fill_rows(self, p: Proposal) -> None:
        """The rows of the proposal `p` made anew: other harnesses than before."""
        kinds: list[QComboBox] = []
        self._kind_boxes = {}
        self.table.blockSignals(True)
        refill_rows(self.table, len(p.rows))
        for n, r in enumerate(p.rows):
            name = QTableWidgetItem(self.names.get(r.key, r.name))
            name.setFlags(
                Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsSelectable
                | Qt.ItemFlag.ItemIsUserCheckable
                | Qt.ItemFlag.ItemIsEditable
            )
            tick = self.ticks.get(r.key, r.tick)
            name.setCheckState(Qt.CheckState.Checked if tick else Qt.CheckState.Unchecked)
            self.table.setItem(n, self.COL_NAME, name)
            for col, text in enumerate(self._row_cells(r), start=1):
                item = QTableWidgetItem(text)
                item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                self.table.setItem(n, col, item)
            if r.free_kind:
                kind = self._kind_box(r)
                self.table.setCellWidget(n, self.COL_KIND, kind)
                kinds.append(kind)
                self._kind_boxes[r.links] = kind
            else:
                self.table.removeCellWidget(n, self.COL_KIND)
        self.table.blockSignals(False)
        # the Kind choices right after their table, not after Cancel (A11Y4-04)
        chain: list[QWidget] = [self.table, *kinds]
        for x, y in zip(chain, chain[1:], strict=False):
            QWidget.setTabOrder(x, y)

    def _update_rows(self, p: Proposal) -> None:
        """The same harnesses as before (the same links in each row, a Kind cell in the same
        rows): the cells and the Kind drop-downs are kept, and only what changed is set. Made
        again, the Kind drop-down that the person had just used was deleted with the focus on
        it, and the focus passed through another control on its way back (W422-05)."""
        self.table.blockSignals(True)
        for n, r in enumerate(p.rows):
            name = self.table.item(n, self.COL_NAME)
            text = self.names.get(r.key, r.name)
            tick = self.ticks.get(r.key, r.tick)
            check = Qt.CheckState.Checked if tick else Qt.CheckState.Unchecked
            if name is not None:
                if name.text() != text:
                    name.setText(text)
                if name.checkState() != check:
                    name.setCheckState(check)
            for col, cell in enumerate(self._row_cells(r), start=1):
                item = self.table.item(n, col)
                if item is not None and item.text() != cell:
                    item.setText(cell)
            box = self._kind_boxes.get(r.links)
            if r.free_kind and box is not None:
                self._set_kind_box(box, r)
        self.table.blockSignals(False)

    def _held_focus(self) -> tuple[str, tuple[str, ...]] | None:
        """Which drop-down of the questions or of a Kind cell has the focus, by its key: `fill`
        makes them again, and Qt gave the focus of the deleted one to the last Kind box, where
        the next Down arrow changed the kind of that harness (WIN42-01)."""
        focus = self.window().focusWidget()  # also when the window is not the active one
        if focus is None:
            return None
        for ask, box in self._ask_boxes.items():
            if box is focus or box.isAncestorOf(focus):
                return ("ask", ask)
        for links, box in self._kind_boxes.items():
            if box is focus or box.isAncestorOf(focus):
                return ("kind", links)
        return None

    def _give_back_focus(self, held: tuple[str, tuple[str, ...]] | None) -> None:
        """The focus on the new drop-down of the same question or row (or of the row that took
        a link of it); when there is none, on its table, where an arrow moves only the current
        row."""
        if held is None:
            return
        what, key = held
        box: QComboBox | None
        if what == "ask":
            box = next((b for k, b in self._ask_boxes.items() if k == key), None)
        else:  # the row of the same links, else one that took one of them
            box = self._kind_boxes.get(key) or next(
                (b for links, b in self._kind_boxes.items() if set(links) & set(key)), None
            )
        target: QWidget = box if box is not None else self.asks if what == "ask" else self.table
        if not target.isVisibleTo(self):
            target = self.table
        target.setFocus(Qt.FocusReason.OtherFocusReason)

    def renumber(self) -> None:
        """The names of the rows from the first name typed: it and the next numbers of its
        series, the ticked rows first; no name of a file of the folder."""
        text = self.first.text().strip()
        p = self.proposal
        if not text or p is None or not p.rows:
            return
        rows = self.rows()
        try:
            names = first_names(rows, text, taken_names(self.folder))
        except ValueError as exc:
            self._error(str(exc)[0].upper() + str(exc)[1:])
            return
        self._error("")
        self.table.blockSignals(True)
        for n, (r, name) in enumerate(zip(rows, names, strict=True)):
            self.names[r.key] = name
            item = self.table.item(n, self.COL_NAME)
            if item is not None:
                item.setText(name)
        self.table.blockSignals(False)

    def _kind_box(self, row: Row) -> QComboBox:
        """The kind of a harness to test equipment, which the person may choose (PRW-02)."""
        box = QComboBox()
        self._set_kind_box(box, row)
        free = [x for x in row.links if self._free(x)]
        box.currentIndexChanged.connect(lambda _i, b=box, ids=free: self._kind_chosen(ids, b))
        return box

    def _set_kind_box(self, box: QComboBox, row: Row) -> None:
        """The name, the choices and the choice of the Kind drop-down of the row `row`, with
        its signals blocked: a choice set here is no choice of the person."""
        blocked = box.blockSignals(True)
        self._name_kind(box, self.names.get(row.key, row.name) or row.name)
        items: list[tuple[str, str | None]] = (
            [] if row.kind is not None else [(S.PROP_KIND_CHOOSE, None)]
        )
        items += [(k, k) for k in self.kind_choices]
        if [(box.itemText(i), box.itemData(i)) for i in range(box.count())] != items:
            box.clear()
            for text, data in items:
                box.addItem(text, data)
        index = max(0, box.findData(row.kind)) if row.kind is not None else 0
        if box.currentIndex() != index:
            box.setCurrentIndex(index)
        box.blockSignals(blocked)

    @staticmethod
    def _name_kind(box: QComboBox, name: str) -> None:
        """Name the Kind choice of the harness `name`; on Linux in its description too, which
        Orca reads after the value (it takes the value as the name of a combo without a label:
        three times "Bench combo box", A11Y4-04)."""
        text = S.PROP_KIND_NAME.format(name=name)
        box.setAccessibleName(text)
        if sys.platform.startswith("linux"):
            box.setAccessibleDescription(text)

    def _free(self, link: str) -> bool:
        i = self.diagram.interface(link)
        return i is not None and self.diagram.needed_models(i) is None

    def _kind_chosen(self, links: list[str], box: QComboBox) -> None:
        data = box.currentData()
        for x in links:
            if data is None:
                self.kinds.pop(x, None)
            else:
                self.kinds[x] = str(data)
        self.refresh()

    def _fill_asks(self, p: Proposal) -> None:
        keys = [(a.link, a.block) for a in p.asks]
        if keys and keys == list(self._ask_boxes) and self.asks.rowCount() == len(keys):
            self._update_asks(p)
            return
        self.asks.blockSignals(True)
        refill_rows(self.asks, len(p.asks))
        combos: list[QComboBox] = []
        self._ask_boxes = {}
        for n, a in enumerate(p.asks):
            for col, text in enumerate(self._ask_cells(a)):
                item = QTableWidgetItem(text)
                item.setToolTip(a.text())
                self.asks.setItem(n, col, item)
            combo = QComboBox()
            self._set_ask_box(combo, a)
            combo.currentIndexChanged.connect(
                lambda _i, box=combo, key=(a.link, a.block): self._port_chosen(key, box)
            )
            self.asks.setCellWidget(n, 2, combo)
            combos.append(combo)
            self._ask_boxes[(a.link, a.block)] = combo
        chain: list[QWidget] = [self.asks, *combos, self.table]
        for x, y in zip(chain, chain[1:], strict=False):
            QWidget.setTabOrder(x, y)
        self.asks.blockSignals(False)
        self.asks.resizeColumnsToContents()
        self.asks.resizeRowsToContents()
        self._fit_asks()
        self.asks_box.setVisible(bool(p.asks))

    @staticmethod
    def _ask_cells(a: Ask) -> tuple[str, str]:
        return (a.label, f"{a.block} ({a.device})")

    @staticmethod
    def _ask_items(a: Ask) -> list[tuple[str, object]]:
        """The choices of the drop-down of the question `a`: (text, data)."""
        return [
            (S.PROP_ASK_CHOOSE, None),
            *((a.choice_text(c), c) for c in a.choices),
            (S.PROP_ASK_FILL_IN, FILL_IN),
        ]

    def _set_ask_box(self, combo: QComboBox, a: Ask) -> None:
        """The name, the choices and the choice of the drop-down of the question `a`. Its
        signals are blocked: a choice set here is no choice of the person."""
        blocked = combo.blockSignals(True)
        combo.setAccessibleName(f"{S.PROP_ASK_COLUMNS[2]}: {a.link} {a.block}")
        combo.setToolTip(a.text())
        items = self._ask_items(a)
        if [(combo.itemText(i), combo.itemData(i)) for i in range(combo.count())] != items:
            combo.clear()
            for text, data in items:
                combo.addItem(text, data)
        index = max(0, combo.findData(a.chosen)) if a.chosen is not None else 0
        if combo.currentIndex() != index:
            combo.setCurrentIndex(index)
        combo.blockSignals(blocked)

    def _update_asks(self, p: Proposal) -> None:
        """The same questions as before, in the same rows: their cells and drop-downs are kept
        and only what changed is set. Made again, the drop-down that the person had just used
        was deleted with the focus on it: Qt moved the focus through the proposal table and
        back, and NVDA read about 115 words of the table before the chosen value (W422-05)."""
        self.asks.blockSignals(True)
        for n, a in enumerate(p.asks):
            for col, text in enumerate(self._ask_cells(a)):
                item = self.asks.item(n, col)
                if item is None:
                    item = QTableWidgetItem(text)
                    self.asks.setItem(n, col, item)
                elif item.text() != text:
                    item.setText(text)
                if item.toolTip() != a.text():
                    item.setToolTip(a.text())
            self._set_ask_box(self._ask_boxes[(a.link, a.block)], a)
        self.asks.blockSignals(False)
        self.asks.resizeColumnsToContents()
        self.asks.resizeRowsToContents()
        self._fit_asks()
        self.asks_box.setVisible(True)

    def _fit_asks(self) -> None:
        """The questions table as high as its rows, up to `ASK_ROWS_MOST` (the line above the
        proposal moves it further, up to all rows): a fixed 3-row table hid its fourth
        question behind a scroll bar on every screen (VIS9-01)."""
        table = self.asks
        heights = [table.rowHeight(n) for n in range(table.rowCount())]
        frame = table.horizontalHeader().sizeHint().height() + 2 * table.frameWidth()
        table.setMinimumHeight(frame + sum(heights[:ASK_ROWS_MOST]))
        bar = table.horizontalScrollBar().sizeHint().height()  # when the columns are wide
        table.setMaximumHeight(frame + max(sum(heights), 1) + bar)

    def _port_chosen(self, key: tuple[str, str], box: QComboBox) -> None:
        data = box.currentData()
        if data is None:
            self.ports.pop(key, None)
        else:
            self.ports[key] = str(data)
        self.refresh()

    def _count(self) -> None:
        if self.created or self.held:  # created already: Create waits for a change (HF10-20)
            set_text(self.ok, S.PROP_CREATE_WAIT)
            self.ok.setEnabled(False)
            return
        n = sum(r.tick for r in self.rows())
        set_text(self.ok, S.PROP_CREATE.format(n=n))
        self.ok.setEnabled(n > 0 and not self.working.text())

    def _edited(self, item: QTableWidgetItem) -> None:
        p = self.proposal
        if p is None or item.column() != self.COL_NAME or item.row() >= len(p.rows):
            return
        if self.created:  # the rows are those of the files written (PROP6-04)
            return
        r = p.rows[item.row()]
        self.names[r.key] = item.text().strip()
        tick = item.checkState() == Qt.CheckState.Checked
        was = self.ticks.get(r.key, r.tick)
        self.ticks[r.key] = tick
        kind = self.table.cellWidget(item.row(), self.COL_KIND)
        if isinstance(kind, QComboBox):  # the Kind choice follows a renamed harness
            self._name_kind(kind, self.names[r.key] or r.name)
        self._count()
        if tick != was:
            # Orca says nothing when a checkable cell is toggled (P-A1), and neither reader said
            # the new count of Create (A11Y4-03)
            text = S.PROP_ROW_TICKED if tick else S.PROP_ROW_LEFT_OUT
            n = sum(x.tick for x in self.rows())
            announce(self.table, text.format(name=self.names[r.key] or r.name, n=n))

    def _row_shown(self) -> None:
        row = self.current_row()
        if row is not None and self.show_links is not None:
            self.show_links(list(row.links))

    def show_row_of(self, link: str) -> bool:
        """A link selected on the canvas selects the row of its harness (design D10), without
        selecting the links of that row back. False: no row has it."""
        p = self.proposal
        if p is None:
            return False
        current = self.current_row()
        if current is not None and link in current.links:
            return True
        n = next((k for k, r in enumerate(p.rows) if link in r.links), None)
        if n is None:
            return False
        self.table.blockSignals(True)
        self.table.setCurrentCell(n, self.COL_NAME)
        self.table.blockSignals(False)
        self.table.viewport().update()
        return True

    def current_row(self) -> Row | None:
        n = self.table.currentRow()
        p = self.proposal
        return None if p is None or not 0 <= n < len(p.rows) else p.rows[n]

    def rows(self) -> list[Row]:
        """The rows as the person left them (tick, name)."""
        p = self.proposal
        if p is None:
            return []
        return [
            replace(
                r, name=self.names.get(r.key, r.name) or r.name, tick=self.ticks.get(r.key, r.tick)
            )
            for r in p.rows
        ]

    # ---- changes of the person --------------------------------------------------------------
    def _menu_here(self) -> None:
        rect = self.table.visualRect(self.table.model().index(max(0, self.table.currentRow()), 0))
        self._menu_at(rect.center())

    def _menu_at(self, pos: QPoint) -> None:
        menu = self.change_menu()
        if menu is not None:
            menu.exec(self.table.viewport().mapToGlobal(pos))

    def change_menu(self) -> QMenu | None:
        """The menu of the current row: move each link, keep it alone, merge, forget."""
        row = self.current_row()
        p = self.proposal
        if row is None or p is None:
            self._error(S.PROP_NO_ROW)
            return None
        menu = QMenu(self)
        menu.setAccessibleName(
            S.PROP_CHANGE_MENU.format(name=self.names.get(row.key, row.name) or row.name)
        )
        # only harnesses that share a block: a harness is one piece, so a link moved to a
        # harness it does not touch would come back as a harness of its own
        others = [r for r in self.rows() if r.key != row.key and r.kind == row.kind]
        for link in row.links:
            sub = menu.addMenu(S.PROP_MOVE.format(link=link))
            _act(sub, S.PROP_MOVE_NEW, partial(self.keep_alone, link))
            for r in others:
                if self._touch((link,), r.links):
                    _act(sub, f"{r.name} ({', '.join(r.links)})", partial(self.move_link, link, r))
        for link in row.links:
            _act(menu, S.PROP_ALONE.format(link=link), partial(self.keep_alone, link))
        merge = menu.addMenu(S.PROP_MERGE)
        for r in others:
            if self._touch(row.links, r.links):
                _act(merge, f"{r.name} ({', '.join(r.links)})", partial(self.merge, row, r))
        merge.setEnabled(not merge.isEmpty())
        menu.addSeparator()
        forget = _act(menu, S.PROP_FORGET, self.forget)
        forget.setEnabled(bool(self.together or self.alone or self.kinds))
        return menu

    def _touch(self, a: Sequence[str], b: Sequence[str]) -> bool:
        """Whether the links `a` and `b` share a block."""
        ends = {i.id: set(i.ends) for i in self.diagram.interfaces}
        blocks_a = set().union(*(ends.get(x, set()) for x in a))
        return any(blocks_a & ends.get(x, set()) for x in b)

    def _drop(self, link: str) -> None:
        self.together = [(a, b) for a, b in self.together if link not in (a, b)]
        self.alone.discard(link)

    def move_link(self, link: str, target: Row) -> None:
        """Put `link` into the harness of the row `target`."""
        self._drop(link)
        partner = next((x for x in target.links if x != link), None)
        if partner is not None:
            self.together.append((link, partner))
        self.refresh()

    def keep_alone(self, link: str) -> None:
        self._drop(link)
        self.alone.add(link)
        self.refresh()

    def merge(self, row: Row, target: Row) -> None:
        for link in (*row.links, *target.links):
            self.alone.discard(link)
        self.together.append((row.links[0], target.links[0]))
        self.refresh()

    def forget(self) -> None:
        self.together.clear()
        self.alone.clear()
        self.kinds.clear()
        self.refresh()

    # ---- Compare… ----------------------------------------------------------------------------
    def ask_compare(self) -> None:
        settings = self.settings()
        if len(settings.used_goals()) < 2:
            self._error(S.PROP_COMPARE_ONE)
            return
        diagram, f = self.diagram, self.facts

        def run() -> list[Proposal]:
            inputs = gather(
                diagram,
                f.result,
                f.library,
                settings,
                f.harness_kinds,
                f.uses,
                f.pairs,
                f.pairs_why,
            )
            return alternatives(inputs, settings, diagram)

        self.working.setText(S.PROP_WORKING)
        self._compare = self.jobs.start(run)

    def _compared(self, result: object) -> None:
        self.working.setText("")
        self._count()
        if isinstance(result, Exception):
            self._error(S.PROP_FAILED.format(error=result))
            return
        assert isinstance(result, list)
        order = self.choose_order(result)
        if order is not None:
            self.set_goals(order)

    def choose_order(self, proposals: list[Proposal]) -> tuple[str, ...] | None:
        """Show Compare…; the order the person took (None: closed). A test seam."""
        dialog = CompareDialog(proposals, self)
        dialog.exec()
        return dialog.chosen

    # ---- Create ------------------------------------------------------------------------------
    def batch(self) -> list[Any]:
        return batch_rows(self.rows())

    def create_ticked(self) -> bool:
        """Create: write the ticked rows (`on_create`); the proposal stays shown, with the
        names of the harnesses made from it, until the person changes it (HF10-20). False:
        nothing written."""
        if self.jobs.busy() or self.proposal is None or self.created or self.held:
            return False
        try:
            check_names(self.folder, self.batch())
        except NewHarnessError as exc:
            self._error(str(exc))
            return False
        rows = [r for r in self.rows() if r.tick]
        links = {i for r in rows for i in r.links}
        still = [a for a in self.proposal.asks if a.open and a.link in links]
        if still:
            text = S.PROP_CONFIRM_OPEN if len(still) > 1 else S.PROP_CONFIRM_OPEN_ONE
            ask = text.format(n=len(still), count=len(rows), folder=self.folder.name)
            if not self.confirm(ask):
                return False
        all_rows = self.rows()
        self._creating = True
        self._facts_came = False
        kept = self.diagram  # the diagram the proposal shown was worked out for
        try:
            names = [r.name for r in rows] if self.on_create is None else self.on_create(all_rows)
        finally:
            self._creating = False
        if not names:
            if self._facts_came and not self.held:
                # the diagram had changed: the editor gave its facts, so the proposal is worked
                # out again now, as the status bar says, and Create waits for it (PROP6-01)
                self.refresh()
            return False
        self.created_rows = all_rows
        self._kept_diagram = kept
        self._keep(tuple(names))
        return True

    def _keep(self, names: tuple[str, ...]) -> None:
        """Show that the harnesses `names` were created from the proposal shown, which stays
        until the person changes it; () ends that."""
        if names == self.created:
            return
        self.created = names
        self.outdated = False
        if names:
            self._show_kept()
        else:
            self._kept_diagram = None
            self.kept.setText("")
            self.kept.setVisible(False)
        self._lock_rows(bool(names))
        self._count()

    def _show_kept(self) -> None:
        """The line of the harnesses created from the proposal shown, and whether the diagram
        changed since (PROP6-05)."""
        names = ", ".join(self.created)
        text = (S.PROP_KEPT_OUTDATED if self.outdated else S.PROP_KEPT).format(names=names)
        self.kept.setText(text)
        self.kept.setVisible(True)
        announce(self.kept, text)

    def _lock_rows(self, locked: bool) -> None:
        """After Create the names, ticks and kinds of the rows are those of the files written:
        they cannot be changed until the person changes the proposal, so that Export… records
        what was created (PROP6-04)."""
        edit = Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEditable
        self.table.blockSignals(True)
        for n in range(self.table.rowCount()):
            item = self.table.item(n, self.COL_NAME)
            if item is not None:
                flags = item.flags()
                item.setFlags(flags & ~edit if locked else flags | edit)
            kind = self.table.cellWidget(n, self.COL_KIND)
            if kind is not None:
                kind.setEnabled(not locked)
        self.table.blockSignals(False)

    # ---- Export… (HF10-20, decision D4) --------------------------------------------------------
    def record(self, as_json: bool = False) -> str:
        """The proposal shown as a record for the review: the rows as the person left them
        (names, ticks), the harnesses created from it."""
        p = self.proposal
        assert p is not None
        shown = replace(p, rows=tuple(self.rows()))
        folder = self.folder.name or str(self.folder)
        day = dt.date.today().isoformat()
        if as_json:
            data = record_dict(shown, folder, __version__, day, self.created)
            return json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        return record_text(shown, folder, __version__, day, self.created)

    def export(self, path: Path | None = None) -> Path | None:
        """Export…: write the proposal shown as text (or JSON, by the file name) where the
        person says; the panel says where. None: nothing written."""
        if self.proposal is None:
            return None
        if path is None:
            path = self.ask_path()
            if path is None:
                return None
        as_json = path.suffix.lower() == ".json"
        try:
            path.write_text(self.record(as_json), encoding="utf-8", newline="\n")
        except OSError as exc:
            self._error(S.PROP_EXPORT_FAILED.format(path=path, error=exc))
            return None
        self._error("")
        text = S.PROP_EXPORTED.format(path=path)
        self.working.setText("")
        self.others.setText("\n".join(x for x in (self.others.text(), text) if x))
        self.others.setVisible(True)
        announce(self.others, text)
        return path

    def ask_path(self) -> Path | None:
        """Where Export… writes (a test seam): a text file in the project folder by default."""
        start = self.folder / S.PROP_EXPORT_FILE
        name, chosen = QFileDialog.getSaveFileName(
            self, S.PROP_EXPORT_TITLE, str(start), S.PROP_EXPORT_FILTER
        )
        return export_path(name, chosen) if name else None

    def confirm(self, text: str) -> bool:
        """Ask before Create while box connectors are still to choose (a test seam)."""
        return ask_yes_no(self, S.PROP_CONFIRM_TITLE, text)
