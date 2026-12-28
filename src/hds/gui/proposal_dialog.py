# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Propose harnesses… of the System tab (roadmap R222): the goals in their order, the box
connectors to choose, the proposed harnesses with why their links are together, the score, and
Compare….

The proposal is worked out in a worker thread (`ProposalJobs`), so the window does not freeze on
a big project; the newest request wins, an older answer is dropped. While it works, the head
says so and Create waits. Every change (a goal, its order, the most plugs, a box connector, a
link moved or kept alone) asks for a new proposal; the names and ticks the person changed stay
with their rows. Nothing is written until Create; then the editor writes the ticked rows as New
harnesses… writes them (`hds.block_harness.make_harnesses`)."""

from __future__ import annotations

import sys
from collections.abc import Callable, Sequence
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any

from PySide6.QtCore import QEvent, QObject, QPoint, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtGui import QAction, QGuiApplication, QKeyEvent, QShowEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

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
from hds.gui.dialogs import note_label
from hds.proposal import (
    FILL_IN,
    GOAL_NAMES,
    GOAL_TIPS,
    GOALS,
    PLUGS,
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
    write_team_goals,
)

MAX_PLUGS_TOP = 99  # the spin box of the most plugs; 0 shows "not set"
PROPOSAL_ROWS_LEAST = 4  # the proposal table keeps room for this many rows (VIS9-01)
WIDTH_MOST = 1280  # px, the start width of the window on a wide screen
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


class ProposeDialog(QDialog):
    """Propose harnesses… (see the module)."""

    COL_NAME, COL_KIND, COL_LINKS, COL_PLUGS, COL_WHY = range(5)

    def __init__(
        self,
        folder: Path,
        diagram: Diagram,
        facts: ProjectFacts,
        kinds: list[str],
        model: str | None,
        show_links: Callable[[list[str]], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(S.PROP_TITLE)
        self.setObjectName("block_propose_harnesses")
        self.folder, self.diagram, self.facts = folder, diagram, facts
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
        self.ticks: dict[tuple[str | None, tuple[str, ...]], bool] = {}
        self.jobs = ProposalJobs(self)
        self.jobs.done.connect(self._answer)
        self._asked = 0
        self._compare = 0
        self._ask_rows = 0  # the questions shown: the line above the proposal moves on a change
        box = QVBoxLayout(self)
        box.addWidget(note_label(S.PROP_INTRO.format(folder=folder.name or folder)))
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
        box.addLayout(self._goals_area(form))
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
        header.setStretchLastSection(True)
        rows = self.table.verticalHeader().defaultSectionSize() * PROPOSAL_ROWS_LEAST
        self.table.setMinimumHeight(rows + header.sizeHint().height())
        # the box connectors to choose above the proposal, the line between them movable: a
        # person with many questions or many harnesses gives the room to the one they work on
        self.split = QSplitter(Qt.Orientation.Vertical)
        self.split.setObjectName("propose_split")
        self.split.setChildrenCollapsible(False)
        self.split.addWidget(self._asks_area())
        self.split.addWidget(self.table)
        self.split.setStretchFactor(0, 0)
        self.split.setStretchFactor(1, 1)
        box.addWidget(self.split, 1)
        self.working = note_label("")
        self.working.setObjectName("propose_working")
        box.addWidget(self.working)
        self.score = note_label("")
        self.score.setObjectName("propose_score")
        box.addWidget(self.score)
        self.others = note_label("")
        self.others.setObjectName("propose_others")
        box.addWidget(self.others)
        self.error = note_label("")
        self.error.setObjectName("propose_error")
        box.addWidget(self.error)
        box.addWidget(self._buttons())
        self.model_box.currentIndexChanged.connect(lambda _i: self.refresh())
        self.table.itemChanged.connect(self._edited)
        self.table.currentCellChanged.connect(lambda *_a: self._row_shown())
        self._size()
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
        side.addWidget(QLabel(S.PROP_GOALS))
        self.up = QPushButton(S.PROP_UP)
        self.up.setObjectName("propose_up")
        self.up.setAccessibleName(S.PROP_UP_NAME)
        self.up.clicked.connect(lambda: self.move_goal(-1))
        self.down = QPushButton(S.PROP_DOWN)
        self.down.setObjectName("propose_down")
        self.down.setAccessibleName(S.PROP_DOWN_NAME)
        self.down.clicked.connect(lambda: self.move_goal(1))
        side.addWidget(self.up)
        side.addWidget(self.down)
        # the goals of the team (D7): config/proposal.json, where this window starts from
        self.save_team = QPushButton(S.PROP_SAVE_TEAM)
        self.save_team.setObjectName("propose_save_team")
        self.save_team.setAccessibleName(S.PROP_SAVE_TEAM_NAME)
        self.save_team.setToolTip(S.PROP_SAVE_TEAM_TIP)
        self.save_team.clicked.connect(self.save_for_team)
        self.save_team.setAutoDefault(False)
        side.addWidget(self.save_team)
        side.addStretch(1)
        row.addLayout(side)
        row.addWidget(self.goals, 1)
        self.up.setAutoDefault(False)
        self.down.setAutoDefault(False)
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
        row.addLayout(more)
        return row

    def _asks_area(self) -> QWidget:
        self.asks_box = QWidget()
        lay = QVBoxLayout(self.asks_box)
        lay.setContentsMargins(0, 0, 0, 0)
        self.asks_head = QLabel(S.PROP_ASKS)
        lay.addWidget(self.asks_head)
        lay.addWidget(note_label(S.PROP_ASKS_NOTE))
        self.asks = QTableWidget(0, 3)
        self.asks.setObjectName("propose_asks")
        self.asks.setAccessibleName(S.PROP_ASKS)
        field_help(self.asks, S.PROP_ASKS_HELP)
        self.asks.setHorizontalHeaderLabels(list(S.PROP_ASK_COLUMNS))
        self.asks.verticalHeader().setVisible(False)
        self.asks.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.asks.horizontalHeader().setStretchLastSection(True)
        lay.addWidget(self.asks)
        self.asks_box.setVisible(False)
        return self.asks_box

    def _buttons(self) -> QDialogButtonBox:
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        # the text and the screen reader name go together: the name stayed "OK" (A11Y4-02)
        set_text(self.ok, S.PROP_CREATE_WAIT)
        self.ok.setToolTip(S.PROP_CREATE_TIP)
        self.change = buttons.addButton(S.PROP_CHANGE, QDialogButtonBox.ButtonRole.ActionRole)
        self.change.setObjectName("propose_change")
        self.change.setToolTip(S.PROP_CHANGE_TIP)
        self.change.clicked.connect(self._menu_here)
        self.compare = buttons.addButton(S.PROP_COMPARE, QDialogButtonBox.ButtonRole.ActionRole)
        self.compare.setObjectName("propose_compare_button")
        self.compare.setToolTip(S.PROP_COMPARE_TIP)
        self.compare.clicked.connect(self.ask_compare)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        for b in buttons.buttons():
            if isinstance(b, QPushButton):
                b.setAutoDefault(False)  # Enter in a combo or the goal list creates nothing
                b.setDefault(False)
        return buttons

    def _size(self) -> None:
        """Wide enough for the table, and most of the screen high, so that rows show."""
        screen = self.screen() or QGuiApplication.primaryScreen()
        free = screen.availableGeometry() if screen is not None else None
        height = 680 if free is None else max(480, int(free.height() * 0.9))
        # wide enough that the notes of a row seldom wrap: each wrapped line made a row taller,
        # and a laptop showed one row of the proposal (VIS9-01)
        width = 1000 if free is None else min(WIDTH_MOST, int(free.width() * 0.9))
        self.resize(width, height)

    def _tab_order(self) -> None:
        """As the band of settings reads from left to right: the goals, Up, Down, Save for
        team, For model, First name, the most plugs, Same; then the questions (each combo after
        the table, see `_fill_asks`), the proposal, the buttons."""
        chain = [
            self.goals,
            self.up,
            self.down,
            self.save_team,
            self.model_box,
            self.first,
            self.max_plugs,
            self.same,
        ]
        chain += [self.asks, self.table]
        for a, b in zip(chain, chain[1:], strict=False):
            QWidget.setTabOrder(a, b)

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 (Qt)
        super().showEvent(event)
        self.ok.setDefault(False)  # the button box makes its first accept button the default

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 (Qt)
        """Enter does not create (Create is a click or Alt+its letter, PRW-04)."""
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            event.accept()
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

    def exec(self) -> int:
        """Modal to the main window only, as New harnesses… (HF5-16)."""
        self.setWindowModality(Qt.WindowModality.WindowModal)
        return super().exec()

    def done(self, r: int) -> None:
        self.jobs.wait()  # no answer comes back into a closed window
        super().done(r)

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
        `_sources` of the file."""
        team = TeamGoals(tuple(settings.used_goals()), settings.max_plugs)
        return team.keeping_sources(self.team)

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
        answer = QMessageBox.question(
            self,
            S.PROP_SAVE_TEAM_NAME,
            text,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return answer == QMessageBox.StandardButton.Yes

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
        settings = self.settings()
        self.sentence.setText(goals_sentence(settings))
        self._show_team(settings)
        two = len(settings.used_goals()) >= 2
        self.compare.setEnabled(two)
        self.compare.setToolTip(S.PROP_COMPARE_TIP if two else S.PROP_COMPARE_ONE)
        self.working.setText(S.PROP_WORKING)
        self.working.setVisible(True)
        self.ok.setEnabled(False)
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
        self._fill_asks(p)
        kinds: list[QComboBox] = []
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
            cells = (
                r.kind or S.NOT_SET,
                "\n".join(r.labels),
                f"{len(r.plugs)}: {', '.join(r.plugs)}",
                "\n".join([*(f"together: {w}" for w in r.why), *r.problems]),
            )
            for col, text in enumerate(cells, start=1):
                item = QTableWidgetItem(text)
                item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                self.table.setItem(n, col, item)
            if r.free_kind:
                kind = self._kind_box(r)
                self.table.setCellWidget(n, self.COL_KIND, kind)
                kinds.append(kind)
            else:
                self.table.removeCellWidget(n, self.COL_KIND)
        self.table.blockSignals(False)
        # the Kind choices right after their table, not after Cancel (A11Y4-04)
        chain: list[QWidget] = [self.table, *kinds]
        for x, y in zip(chain, chain[1:], strict=False):
            QWidget.setTabOrder(x, y)
        self.table.resizeRowsToContents()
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
        self._name_kind(box, self.names.get(row.key, row.name) or row.name)
        if row.kind is None:
            box.addItem(S.PROP_KIND_CHOOSE, None)
        for k in self.kind_choices:
            box.addItem(k, k)
        if row.kind is not None:
            box.setCurrentIndex(max(0, box.findData(row.kind)))
        free = [x for x in row.links if self._free(x)]
        box.currentIndexChanged.connect(lambda _i, b=box, ids=free: self._kind_chosen(ids, b))
        return box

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
        self.asks.blockSignals(True)
        refill_rows(self.asks, len(p.asks))
        combos: list[QComboBox] = []
        for n, a in enumerate(p.asks):
            for col, text in enumerate((a.label, f"{a.block} ({a.device})")):
                item = QTableWidgetItem(text)
                item.setToolTip(a.text())
                self.asks.setItem(n, col, item)
            combo = QComboBox()
            combo.setAccessibleName(f"{S.PROP_ASK_COLUMNS[2]}: {a.link} {a.block}")
            combo.addItem(S.PROP_ASK_CHOOSE, None)
            for c in a.choices:
                combo.addItem(a.choice_text(c), c)
            combo.setToolTip(a.text())
            combo.addItem(S.PROP_ASK_FILL_IN, FILL_IN)
            if a.chosen is not None:
                combo.setCurrentIndex(max(0, combo.findData(a.chosen)))
            combo.currentIndexChanged.connect(
                lambda _i, box=combo, key=(a.link, a.block): self._port_chosen(key, box)
            )
            self.asks.setCellWidget(n, 2, combo)
            combos.append(combo)
        chain: list[QWidget] = [self.asks, *combos, self.table]
        for x, y in zip(chain, chain[1:], strict=False):
            QWidget.setTabOrder(x, y)
        self.asks.blockSignals(False)
        self.asks.resizeColumnsToContents()
        self.asks.resizeRowsToContents()
        self._fit_asks()
        shown = self.asks_box.isVisibleTo(self)
        self.asks_box.setVisible(bool(p.asks))
        if p.asks and (not shown or len(p.asks) != self._ask_rows):
            # the questions at their least height, all other room to the proposal
            least = self.asks_box.minimumSizeHint().height()
            self.split.setSizes([least, max(1, self.split.height() - least)])
        self._ask_rows = len(p.asks)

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
        n = sum(r.tick for r in self.rows())
        set_text(self.ok, S.PROP_CREATE.format(n=n))
        self.ok.setEnabled(n > 0 and not self.working.text())

    def _edited(self, item: QTableWidgetItem) -> None:
        p = self.proposal
        if p is None or item.column() != self.COL_NAME or item.row() >= len(p.rows):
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

    def accept(self) -> None:
        if self.jobs.busy() or self.proposal is None:
            return
        try:
            check_names(self.folder, self.batch())
        except NewHarnessError as exc:
            self._error(str(exc))
            return
        rows = [r for r in self.rows() if r.tick]
        links = {i for r in rows for i in r.links}
        still = [a for a in self.proposal.asks if a.open and a.link in links]
        if still:
            text = S.PROP_CONFIRM_OPEN if len(still) > 1 else S.PROP_CONFIRM_OPEN_ONE
            ask = text.format(n=len(still), count=len(rows), folder=self.folder.name)
            if not self.confirm(ask):
                return
        super().accept()

    def confirm(self, text: str) -> bool:
        """Ask before Create while box connectors are still to choose (a test seam)."""
        answer = QMessageBox.question(self, S.PROP_CONFIRM_TITLE, text)
        return answer == QMessageBox.StandardButton.Yes
