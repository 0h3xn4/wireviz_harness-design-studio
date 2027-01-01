# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The block diagram of a project, edited in place on the System tab of the Workbench (R25,
R26; since 6.21 no window of its own).

A systems engineer draws the one block diagram of a project here, as quickly as in draw.io, and
the AIT engineer uses it at once, in the same view, with no Save and no loading step: devices
(flight units, EGSE, GSE, facility), subsystem frames that nest, and typed interfaces between
devices ("OBC to payload, RS422 data"; "PCDU to payload, 28 V power"). No connectors, no pins and
no wires: the AIT engineer builds the harness of each interface the usual way. The diagram is the
file `system.blocks.yaml` of the project folder (`hds.blocks`).

Everyone edits: there is no edit mode and no lock for a role. Human factors instead of a lock:

- **Every change is written at once** (the head says "Saved"); a write that fails says so in the
  head and in the status bar. The first write of a session keeps the file as it was opened in
  `system.blocks.yaml.bak`, a way back after the session.
- **Undo takes any change back** (Ctrl+Z on the System tab, also in the Edit menu; the
  tooltip of the head names what Undo takes back), also a move by a slip of the mouse.
- **Deleting a link that a harness builds asks first** (a block or a frame takes its links with
  it): the harness stays, its tie to the plan would break.
- A diagram that another Workbench has open shows read-only with a line that says who has it
  and **Edit anyway** (the last write wins).
- A file changed by another program (Git, an editor) is read again when the Workbench comes back
  to the front.

The parts:

- **Head:** the title and the folder; the state (saved, problems, the status counts).
- **Toolbar:** Undo, Redo; Unit, EGSE, GSE, Facility (a new block in the middle of the view; `B`
  adds a unit; the Add menu has the block types of the project, `config/types.json`, and Types…
  adds, renames and removes them through every file of the project); Subsystem (a frame, round
  the selected blocks when some are selected); Link (`L`) and the type of a new link; Delete;
  Fit; Check; Export (picture, subsystem picture, list, copy as picture); Show; Highlight; Open
  harness; New harness….
- **Canvas** (`hds.gui.block_canvas`): exactly the drawing that `blocks export` writes. A
  double-click on empty ground adds a unit; on a block or a frame it puts the cursor in its
  Name; on a link it opens its harness (a menu when there are several), or starts it when it has
  none (**New harness…**).
- **Properties** at the right: of the selected block (name, type, models, subsystem, library
  device, requirements, notes, its interfaces), frame (name, the frame it is inside, notes),
  interface (its two blocks, name, type, requirements, notes, the harnesses it needs per model,
  its status), or of the diagram (title) when nothing is selected. A change is one undo step. A
  new block is a plain named box until the person chooses its library device.
- **Diagram menu** of the Workbench (`fill_menu`): the same actions, with Align, Export list…,
  Copy as picture, Read harnesses again and Implement in open harness.
- **Highlight** (roadmap R57, beside Show and in the Diagram menu): interface types, the links
  not built yet, the links of a harness kind (R156, a submenu filled from the kinds of the
  project), the items with a field left empty or a requirement ID stay as they are, the
  rest is drawn faint (`hds.gui.block_highlight`). The button stays pressed and names what it
  shows, the head counts it ("Highlight: Power, 14 of 52 links"); Nothing or Esc ends it. A
  view only: not saved, not in exported pictures, Find still finds faint items. **Changed
  since…** (R73) keeps what was added or changed since a Git revision (the latest tag offered)
  and names what was removed; **Export picture with changes marked…** writes a picture for a
  review board with the changes outlined (`hds.block_outputs.ChangeMarks`).

**Connect the dots** (roadmap R26): **Show** turns the plan into the status of each planned
interface, for all models or for one: a line with its harness is solid with the harness name, a
line with no harness yet is grey and dashed, a problem is magenta (`hds.block_verify`); the lines of
the harness that is open in the Workbench have a yellow halo. A drag from a port to a block whose
planned link that port serves builds that link (its harness opens or starts with the dragged
ports as end connectors); any other drag from a port, from the edge of a block or in Link mode
adds a link. **Implement in open harness** adds the selected interfaces to `harness.implements`
of the harness open in the Workbench. **Check** says which harnesses are tied to their links by
interface name only and offers **Tie by id…** (roadmap R54, `hds.block_tie`): after the list of
sidecars, it writes `harness.implements` into them as one undo step, so the tie no longer depends
on names."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QEvent, QSize, Qt, QTimer
from PySide6.QtGui import QKeySequence, QResizeEvent, QShortcut, QUndoStack
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from hds.block_outputs import item_key
from hds.block_verify import VerifyCache
from hds.blocks import Diagram, blocks_path
from hds.connection_list import ViewCache
from hds.device_pins import ProjectPinsCache
from hds.free_pins import FreePinsCache
from hds.gui import strings as S
from hds.gui.a11y import name_controls, tab_readable, wrapped_tip
from hds.gui.block_canvas import BlockCanvas
from hds.gui.block_editor_actions import EditorActions
from hds.gui.block_editor_base import STATE_CHARS, TITLE_CHARS, CutStore, ElidedLabel
from hds.gui.block_fields import TypeBox
from hds.gui.block_harness_commands import PROPOSAL_FOLLOW_MS
from hds.gui.block_properties import Properties
from hds.gui.link_check_job import LinkCheckJobs
from hds.gui.lookup import Found, find_in_diagram
from hds.gui.theme import current_theme, mark
from hds.vocabulary import SHIPPED


class HeadBar(QWidget):
    """The head of the System tab, in a box that keeps a new state text to itself (LAG-11):
    each new text (`counting (12 of 150)`, Saved, the open harness) asks for a new layout of the
    head, and a layout that reaches the tab page made Qt lay out and paint the whole page again
    (the toolbar, the side panel, on Windows the drawing too: 40-150 ms on a 150-link project).
    The head row (`inner`) is laid out in this box, which has no layout of its own, so the new
    layout stops here; the box is as high as the row asks, as before."""

    def __init__(self) -> None:
        super().__init__()
        self.inner = QWidget(self)

    def sizeHint(self) -> QSize:
        return self.inner.sizeHint()

    def minimumSizeHint(self) -> QSize:
        return self.inner.minimumSizeHint()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.inner.setGeometry(self.rect())

    def event(self, event: QEvent) -> bool:
        # a new font or style may make the row higher (or lower): the box asks its layout again
        if event.type() == QEvent.Type.LayoutRequest:
            if self.inner.sizeHint().height() != self.height():
                self.updateGeometry()
        return super().event(event)


class BlockEditor(EditorActions):
    """The block diagram of one project folder, edited in place on the System tab: see the
    module."""

    def __init__(
        self,
        folder: Path,
        config_folder: Callable[[], Path | None] = lambda: None,
        lock_files: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("block_editor")
        self.folder = Path(folder)
        self.path = blocks_path(self.folder)
        self.config_folder = config_folder
        self.read_only = False
        self.lock = None
        self.holder = None  # who holds the lock of another Workbench
        # why the file cannot be written here (write-protected, a read-only folder), None: it can
        self.protected = None
        # the block types, models and interface types of the project (config/types.json)
        self.types = SHIPPED
        self.type_actions = []  # Add > a block of each type of the project
        self.types_dialog = None
        self.diagram = Diagram()
        self.undo_stack = QUndoStack(self)
        self.actions_ = {}
        # the arrow keys open its list, they do not change the type of every next link
        # without a word (HF7-23, as the Type of a block, HF6-09)
        self.link_type = TypeBox()
        self.check_dialog = None
        self.tie_button = None  # Tie by id… of the Check window (R54)
        self.ties = None  # what Tie by id… writes (filled by the check)
        self.check_status = "pass"  # the worst finding of the last check (VIS10-13)
        self._library = None
        self._lib = False  # False: not read yet
        # the status of the planned interfaces (R26): the Show choice, the harnesses of the
        # folder (read when the status is shown) and the result of the comparison
        self.show_model = QComboBox()
        self.views = None
        self.views_error = None
        self.tests_line = ""  # the written results of the plans of the folder (R49)
        self.tests_head = ""  # the same, short, for the head (VIS8-01)
        self._views_key = None
        self._shown_key = None  # the `_views_key` of the status shown (CHKI-01)
        self._view_cache = ViewCache()  # a harness is read again only when it changed (R55)
        self._plans = None
        self._reading = None
        self.verification = None
        self._verify = VerifyCache()  # compared again only when more than places changed
        self.status = None
        self._free = FreePinsCache()  # the free pins of the box connectors (R154)
        self._pins = ProjectPinsCache()  # the pins of every device (R155)
        self.pins_window = None  # Pins of OBC… (R155): made the first time
        self.link_window = None  # Pins of IF-5… (R202): made the first time
        # Propose harnesses… beside the canvas (HF10-13): the panel, the splitter sizes before
        # it, and what it was worked out from (it follows a change)
        self.proposal_panel = None
        self._side_sizes = None
        self._proposal_goals = None
        self._proposal_of = None
        self._proposal_timer = QTimer(self)
        self._proposal_timer.setSingleShot(True)
        self._proposal_timer.setInterval(PROPOSAL_FOLLOW_MS)
        self._proposal_timer.timeout.connect(self.follow_proposal)
        self._link_check, self._link_rows = None, {}
        self._link_jobs, self._link_failed = LinkCheckJobs(self), None  # CHKH-11
        self._link_jobs.done.connect(self._link_checked)
        self.highlight = None  # Highlight (R57): a view only, never saved
        self.lit_items = None
        self.changes_base = None  # Changed since… (R73): (revision, the diagram as it was then)
        self.removed_since = ()
        self.open_harness = None  # the file name of the harness open in the Workbench
        self._pinned = {}  # block -> the port that a drag chose, for its harness
        # every change is written at once; the first write of a session keeps the file as it
        # was opened in system.blocks.yaml.bak (a way back after the session)
        self._backed_up = False
        self._carrying = False  # the question of a rename is open (R43)
        self.files_waiting = []  # sidecars are written after the diagram (V645-E-01)
        self.save_error = None  # why the last write failed (None: saved)
        # why the file on disk cannot be read (None: it can): a Git conflict, a typo (E2E-S-01)
        self.unreadable = None
        self._disk_note = None  # said with the message of the step that saved (E2E-S-10)
        self.stamp = None  # the file as read or written last
        self.disk_text = None  # the diagram as read or written last: a step back to it is no write
        self.last_message = ""
        # the last Cut, for the Paste that brings its links back (R87); the System tab gives
        # its own store, shared by the editors of all projects (HF5-03)
        self.cuts = CutStore()
        # a run of arrow keys (R86): one undo step, written when the keys stop
        self._nudge_step = None
        self._nudge_at = -1
        self._nudge_sum = (0.0, 0.0)
        self._nudge_pushing = False
        self._nudge_timer = QTimer(self)
        self._nudge_timer.setSingleShot(True)
        self._nudge_timer.timeout.connect(self.end_nudge)
        theme = current_theme()

        self.canvas = BlockCanvas()
        self.canvas.setObjectName("system_canvas")
        self.canvas.setAccessibleName(S.SYS_CANVAS)
        self.properties = Properties(self)
        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        split.addWidget(self.canvas)
        scroll = QScrollArea()  # the Properties scroll on a low screen at a large text size
        scroll.setWidget(self.properties)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        # Propose harnesses… takes the place of the Properties, beside the canvas (HF10-13)
        self.side = QStackedWidget()
        self.side.setObjectName("system_side")
        self.side.setAccessibleName(S.SYS_SIDE)
        self.side.addWidget(scroll)
        self.side.currentChanged.connect(self._side_named)
        split.addWidget(self.side)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 0)
        split.setSizes([900, 320])
        self.splitter = split

        # the head: the title of the diagram and its folder, then the state (saved, problems,
        # status counts, what Undo takes back)
        bar = HeadBar()
        head = bar.inner
        head.setObjectName("system_bar")
        row = QHBoxLayout(head)
        row.setContentsMargins(theme.space(8), theme.space(4), theme.space(12), theme.space(4))
        self.title = ElidedLabel()
        self.title.setObjectName("system_title")
        mark(self.title, "heading")
        # a long folder name is cut, not a reason for a wider window (the tooltip has it whole)
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        row.addWidget(self.title, 1)
        # the state line ends in "…" when the row is short and the title keeps about
        # TITLE_CHARS letters: the state grew (Highlight, test results, open harness) and
        # squeezed the title to nothing (VIS2-04); the tooltip has the state whole
        chars = self.title.fontMetrics().averageCharWidth()
        self.title.setMinimumWidth(chars * TITLE_CHARS)
        self.counts = ElidedLabel()
        self.counts.setObjectName("system_state")
        # cut in the middle: the start (Saved) and the end (the open harness that Implement
        # uses) stay; the highlight that is cut first is in the status bar and on its button
        # (VIS7-15)
        self.counts.elide = Qt.TextElideMode.ElideMiddle
        self.counts.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.counts.setMinimumWidth(chars * STATE_CHARS)
        mark(self.counts, "muted")
        # Tab reaches the state, the test results and the values to fill in (CHK-C06)
        tab_readable(self.counts)
        row.addWidget(self.counts)
        # the diagram is open in another Workbench: read-only here, until the person edits anyway
        self.lock_row = QWidget()
        self.lock_row.setObjectName("system_lock")
        lock_box = QHBoxLayout(self.lock_row)
        lock_box.setContentsMargins(theme.space(8), 0, theme.space(8), theme.space(4))
        self.lock_label = QLabel()
        self.lock_label.setWordWrap(True)
        mark(self.lock_label, "warning")
        lock_box.addWidget(self.lock_label, 1)
        self.edit_anyway_button = QPushButton(S.SYS_EDIT_ANYWAY)
        self.edit_anyway_button.setObjectName("system_edit_anyway")
        wrapped_tip(self.edit_anyway_button, S.SYS_EDIT_ANYWAY_TIP)
        self.edit_anyway_button.clicked.connect(self.edit_anyway)
        lock_box.addWidget(self.edit_anyway_button)
        self.lock_row.setVisible(False)

        self._make_actions()
        self._make_toolbar()
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        box.addWidget(bar)
        box.addWidget(self.lock_row)
        box.addWidget(self.toolbar)
        box.addWidget(split, 1)

        self.canvas.selection_changed.connect(lambda _k: self._selection())
        self.show_model.activated.connect(lambda _i: self.refresh_status())
        self.canvas.edit_requested.connect(self.apply)
        self.canvas.add_requested.connect(lambda x, y: self.add_block(self.first_type(), (x, y)))
        self.canvas.link_requested.connect(self.link)
        self.canvas.port_link_requested.connect(self.port_link)
        self.canvas.ground_link_requested.connect(self.link_to_ground)
        self.canvas.name_requested.connect(self.activate)
        self.canvas.message.connect(self.show_message)
        # the drawing of a big diagram came from the worker: the head no longer says it follows
        self.canvas.drawn.connect(self._head_line)
        # the keyboard (R86): arrows move, Enter goes to the Properties, Esc there comes back
        self.canvas.nudge_requested.connect(self.nudge)
        self.canvas.nudge_ended.connect(self.end_nudge)
        self.canvas.properties_requested.connect(self.show_properties)
        self.canvas.link_selected_action = self.actions_["link_selected"]
        back = QShortcut(QKeySequence(Qt.Key.Key_Escape), self.properties)
        back.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        back.activated.connect(self.canvas.setFocus)
        self.canvas.highlight_end_requested.connect(lambda: self.set_highlight(None))
        self.canvas.item_actions = [
            *(self.actions_[k] for k in ("cut", "copy", "delete", "copies")),
            self.align_menu.menuAction(),
        ]
        self.canvas.ground_actions = [
            self.actions_[k]
            for k in (
                "add_flight",
                "add_egse",
                "add_gse",
                "add_facility",
                "paste",
                "insert_subsystem",
                "right_angle",
            )
        ]
        self.canvas.frame_actions = [
            self.actions_[k] for k in ("fold", "unfold", "highlight_boundary", "export_subsystem")
        ]
        self.canvas.unfold_requested.connect(lambda name: self.unfold([name]))
        self.canvas.block_actions = [
            self.actions_[k] for k in ("device_pins", "add_port", "link_selected")
        ]
        self.canvas.port_actions = [self.actions_[k] for k in ("edit_port", "remove_port")]
        self.canvas.link_actions = [
            self.actions_[k]
            for k in ("link_pins", "add_bend", "straighten", "redundant_pair", "unpair")
        ]
        self.canvas.bend_actions = [self.actions_[k] for k in ("remove_bend", "straighten")]
        self.canvas.port_edit_requested.connect(lambda b, c: self.edit_port(b, c))
        self.undo_stack.indexChanged.connect(lambda _i: self._stack_changed())
        if self._check_writable() and lock_files:
            self._take_lock()
        self._update_head()
        name_controls(self)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.fit_toolbar()

    # ---- Find, Go to and the selection of interfaces (moved from EditorBase by R172) --------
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
