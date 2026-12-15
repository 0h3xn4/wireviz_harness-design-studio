# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The System tab of the Workbench: the block diagram of the project as the canvas of the AIT
engineer and the harness designer.

It shows the block diagram (`system.blocks.yaml`, `hds.blocks`) of the project folder: the folder
of the open harness, or a folder that the person opened a block diagram of. It is the drawing of
`blocks export` with the status of each planned interface (`hds.block_verify`): a built link is
solid and names its harness, a link not built yet is grey and dashed, a problem is magenta, and the
lines of the open harness have a halo. Show chooses all models or one.

From here the harness work starts, without the editor:

- **Double-click a link** (or select it and click **Open harness**): its harness opens in the
  Harness tab; with several harnesses, a menu asks which one. A link with no harness for the
  model shown starts its harness instead (**New harness…**).
- **Drag from one block to another**: the planned link between them, as a double-click on it.
  With no planned link between them, the tab says so: the plan is the systems engineer's, so the
  tab never adds a link (**Edit diagram…** opens the editor).
- **New harness…** makes the harness of the selected links with only its end connectors
  (`hds.block_harness`, the dialog of the editor) and opens it, not saved, in the Workbench.

The tab changes no file. With no project, or a project without a diagram, it says so and offers
to choose a folder or to start the diagram."""

from __future__ import annotations

import contextlib
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QPainter, QPaintEvent
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from hds import block_edit
from hds.adapter import HarnessView
from hds.block_harness import EndChoice, NewHarnessError, default_ends, new_harness
from hds.block_outputs import LinkStatus
from hds.block_ports import block_ports, port_of
from hds.block_verify import DONE, OPEN, Planned, Verification, link_status, short, verify
from hds.blocks import BlocksError, Diagram, blocks_path, load_blocks
from hds.gui import strings as S
from hds.gui.block_canvas import BlockCanvas, kind_of, name_of
from hds.gui.block_window import LinkHarnessDialog, harness_kinds, project_library
from hds.gui.icons import icon
from hds.gui.theme import current_theme, mark
from hds.library import Library
from hds.vocabulary import SHIPPED, Types

ALL = ""  # the Show choice for every model


def _stamp(path: Path) -> tuple[int, int] | None:
    try:
        st = path.stat()
    except OSError:
        return None
    return st.st_mtime_ns, st.st_size


class ElidedLabel(QLabel):
    """A one-line label that ends in "…" when it is cut (the folder of the title stopped in the
    middle of a letter: VIS-28); the tooltip has the folder whole."""

    def shown_text(self) -> str:
        width = self.contentsRect().width()
        return self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, width)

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


class SystemTab(QWidget):
    """The block diagram of the project as a canvas (read only)."""

    open_harness_requested = Signal(object)  # the path of a harness of the folder
    new_harness_requested = Signal(object, object)  # HarnessDoc, project folder
    edit_requested = Signal(object)  # the project folder: open the editor
    choose_requested = Signal()  # no project yet: the person chooses a folder
    message = Signal(str)

    def __init__(
        self,
        config_folder: Callable[[], Path | None] = lambda: None,
        types: Callable[[], Types] = lambda: SHIPPED,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("system_tab")
        self.config_folder = config_folder
        self.types = types
        self.folder: Path | None = None
        self.open_harness: str | None = None  # the file name of the harness open in the folder
        self.diagram: Diagram | None = None
        self.problem: str | None = None  # why the diagram cannot be shown
        self.views: list[tuple[str, HarnessView]] = []
        self.views_error: str | None = None
        self.verification: Verification | None = None
        self.status: dict[str, LinkStatus] | None = None
        self._stamps: object = None  # the files read last (diagram and harnesses)
        self.library: Library | None = None  # the connector library of the project (the ports)
        self._pinned: dict[str, str] = {}  # block -> the port that a drag chose, for its harness
        theme = current_theme()

        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        bar = QWidget()
        bar.setObjectName("system_bar")
        row = QHBoxLayout(bar)
        row.setContentsMargins(theme.space(8), theme.space(4), theme.space(8), theme.space(4))
        self.title = ElidedLabel()
        self.title.setObjectName("system_title")
        mark(self.title, "heading")
        # a long folder name is cut, not a reason for a wider window (the tooltip has it whole)
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        row.addWidget(self.title, 1)
        self.show_label = QLabel(S.SYS_SHOW)
        row.addWidget(self.show_label)
        self.show_model = QComboBox()
        self.show_model.setObjectName("system_show")
        self.show_model.setToolTip(S.SYS_SHOW_TIP)
        self.show_model.setAccessibleName(S.SYS_SHOW)
        self.show_model.activated.connect(lambda _i: self._redraw())
        row.addWidget(self.show_model)
        self.open_button = QPushButton(icon("open"), S.SYS_OPEN)
        self.open_button.setObjectName("system_open_harness")
        self.open_button.setToolTip(S.SYS_OPEN_TIP)
        self.open_button.clicked.connect(lambda: self.open_selected())
        self.new_button = QPushButton(icon("new"), S.SYS_NEW)
        self.new_button.setObjectName("system_new_harness")
        self.new_button.setToolTip(S.SYS_NEW_TIP)
        self.new_button.clicked.connect(lambda: self.new_harness())
        self.edit_button = QPushButton(icon("blocks"), S.SYS_EDIT)
        self.edit_button.setObjectName("system_edit")
        self.edit_button.setToolTip(S.SYS_EDIT_TIP)
        self.edit_button.clicked.connect(self._edit)
        for b in (self.open_button, self.new_button, self.edit_button):
            row.addWidget(b)
        box.addWidget(bar)

        self.pages = QStackedWidget()
        self.canvas = BlockCanvas()
        self.canvas.setObjectName("system_canvas")
        self.canvas.setAccessibleName(S.SYS_CANVAS)
        self.canvas.editable = False
        self.canvas.selection_changed.connect(lambda _k: self._update_buttons())
        self.canvas.name_requested.connect(self.activate)
        self.canvas.link_requested.connect(self.link_between)
        self.canvas.port_link_requested.connect(self.link_between)
        self.canvas.message.connect(self.message.emit)
        self.note = QWidget()  # no project, no diagram or an unreadable one
        notes = QVBoxLayout(self.note)
        notes.addStretch(1)
        self.note_label = QLabel()
        self.note_label.setObjectName("system_note")
        self.note_label.setWordWrap(True)
        self.note_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark(self.note_label, "muted")
        notes.addWidget(self.note_label)
        self.note_button = QPushButton()
        self.note_button.setObjectName("system_note_button")
        self.note_button.clicked.connect(self._note_action)
        notes.addWidget(self.note_button, 0, Qt.AlignmentFlag.AlignHCenter)
        notes.addStretch(2)
        self.pages.addWidget(self.note)
        self.pages.addWidget(self.canvas)
        box.addWidget(self.pages, 1)
        self.set_folder(None)

    # ---- the project -----------------------------------------------------------------------
    @property
    def has_diagram(self) -> bool:
        return self.diagram is not None

    def set_folder(self, folder: Path | None, open_harness: str | None = None) -> None:
        """Show the block diagram of the project folder `folder` (None: no project);
        `open_harness`: the file name of the harness open in the Workbench, in that folder."""
        folder = Path(folder).resolve() if folder is not None else None
        changed = folder != self.folder
        self.folder, self.open_harness = folder, open_harness
        if changed:
            self.canvas.selected = []
            self._stamps = None
        self.refresh()

    def _harness_files(self) -> list[Path]:
        if self.folder is None:
            return []
        return sorted(self.folder.glob("*.yml")) + sorted(self.folder.glob("*.meta.yaml"))

    def refresh(self, force: bool = False) -> None:
        """Read the diagram and the harnesses of the folder again when a file changed (or with
        `force`) and draw them."""
        folder = self.folder
        if folder is None:
            self.diagram, self.problem = None, None
            self._show_note(S.SYS_NO_PROJECT, S.SYS_CHOOSE)
            return
        path = blocks_path(folder)
        stamps = (
            str(self.config_folder()),
            _stamp(path),
            tuple((p.name, _stamp(p)) for p in self._harness_files()),
        )
        if force or stamps != self._stamps:
            self._stamps = stamps
            self._read(path)
            if self.diagram is not None:
                self._fill_models()
        self._redraw()

    def _read(self, path: Path) -> None:
        self.diagram, self.problem, self.library = None, None, None
        self.views, self.views_error = [], None
        if not path.is_file():
            return
        config = self.config_folder()
        try:
            # a place for every block (the automatic layout when the file has none): the canvas
            # finds the blocks under the mouse by their places
            self.diagram = block_edit.placed(load_blocks(path, self.types() if config else None))
        except (OSError, BlocksError) as exc:
            self.problem = str(exc)
            return
        from hds.connection_list import load_views

        if self.folder is not None:
            self.library = project_library(self.folder, config)

        if self.folder is not None and any(self.folder.glob("*.yml")):
            try:
                self.views = load_views(self.folder)
            except (OSError, ValueError) as exc:
                self.views_error = str(exc)

    def model(self) -> str | None:
        """The Show choice: a model, or None for every model."""
        data = self.show_model.currentData()
        return str(data) if data else None

    def _fill_models(self) -> None:
        keep = self.show_model.currentData()
        self.show_model.clear()
        self.show_model.addItem(S.SYS_ALL_MODELS, ALL)
        used = [m for b in self.diagram.blocks for m in b.models] if self.diagram else []
        for m in self.types().offered_models(used):
            self.show_model.addItem(m, m)
        index = self.show_model.findData(keep)
        self.show_model.setCurrentIndex(max(0, index))

    def _redraw(self) -> None:
        folder, diagram = self.folder, self.diagram
        if folder is None:
            return
        if diagram is None:
            if self.problem is not None:
                self._show_note(S.SYS_UNREADABLE.format(error=self.problem), S.SYS_EDIT)
            else:
                self._show_note(S.SYS_NO_DIAGRAM.format(folder=folder), S.SYS_START)
            return
        self.verification, self.status = None, None
        errors = [f for f in diagram.check() if f.severity == "error"]
        if not errors and self.views_error is None:
            self.verification = verify(diagram, self.views)
            self.status = link_status(self.verification, self.model(), self.open_harness)
        ports = block_ports(diagram, self.library, self.verification, self.model())
        self.canvas.show_diagram(diagram, status=self.status, ports=ports)
        self.title.setText(S.SYS_TITLE.format(title=diagram.title or folder.name, folder=folder))
        self.title.setToolTip(str(folder))
        self.pages.setCurrentWidget(self.canvas)
        for w in (self.show_label, self.show_model):
            w.setVisible(True)
        if errors:
            self.message.emit(S.SYS_ERRORS.format(n=len(errors)))
        elif self.views_error is not None:
            self.message.emit(S.BLK_STATUS_UNREADABLE.format(error=self.views_error))
        self._update_buttons()

    def _show_note(self, text: str, button: str) -> None:
        self.title.setText(S.SYS_TITLE_NONE if self.folder is None else str(self.folder))
        self.title.setToolTip("" if self.folder is None else str(self.folder))
        self.note_label.setText(text)
        self.note_button.setText(button)
        self.pages.setCurrentWidget(self.note)
        for w in (self.show_label, self.show_model):
            w.setVisible(False)
        self.verification, self.status = None, None
        self._update_buttons()

    def _note_action(self) -> None:
        if self.folder is None:
            self.choose_requested.emit()
        else:
            self.edit_requested.emit(self.folder)

    def _edit(self) -> None:
        if self.folder is None:
            self.choose_requested.emit()
        else:
            self.edit_requested.emit(self.folder)

    # ---- the links -------------------------------------------------------------------------
    def selected_interfaces(self) -> list[str]:
        return [name_of(k) for k in self.canvas.selected if kind_of(k) == "interface"]

    def harnesses_of(self, iid: str) -> list[str]:
        """The harness files of the folder that build the interface `iid` for the model shown."""
        planned = self._planned(iid)
        if planned is None:
            return []
        names: list[str] = []
        for st in planned.shown(self.model()):
            if st.state != OPEN:
                names += [h for h in st.harnesses if h not in names]
        return names

    def _planned(self, iid: str) -> Planned | None:
        v = self.verification
        return None if v is None else v.planned_of(iid)

    def is_open(self, iid: str) -> bool:
        """True when the interface `iid` has no harness yet for the model shown."""
        planned = self._planned(iid)
        if planned is None:
            return True
        shown = planned.shown(self.model())
        return not any(st.state == DONE for st in shown) and not self.harnesses_of(iid)

    def _update_buttons(self) -> None:
        ids = self.selected_interfaces()
        self.new_button.setEnabled(bool(ids) and self.diagram is not None)
        self.open_button.setEnabled(len(ids) == 1 and bool(self.harnesses_of(ids[0])))
        self.edit_button.setText(S.SYS_EDIT if self.diagram is not None else S.SYS_START)

    def activate(self, key: str) -> None:
        """A double-click on `key`: a link opens its harness, or starts it when it has none."""
        if kind_of(key) != "interface":
            return
        iid = name_of(key)
        names = self.harnesses_of(iid)
        if names:
            self.open_harness_of(iid, names)
        else:
            self.new_harness([iid])

    def link_between(
        self, a: str, b: str, from_port: str | None = None, to_port: str | None = None
    ) -> list[str]:
        """A drag from block `a` (its port `from_port`) to block `b` (snapped to its port
        `to_port`): their planned links (selected), as a double-click when there is one; links
        that the ports serve come first. The tab adds no link. A new harness then starts with
        the dragged ports as its end connectors."""
        diagram = self.diagram
        if diagram is None:
            return []
        ids = [i.id for i in diagram.interfaces if {i.from_block, i.to_block} == {a, b} and a != b]
        if not ids:
            self.message.emit(S.SYS_NO_LINK.format(a=a, b=b))
            return []
        served: set[str] = set()
        for block, connector in ((a, from_port), (b, to_port)):
            port = port_of(self.canvas.ports, block, connector) if connector else None
            if port is not None:
                served |= set(port.links)
        if served & set(ids):
            ids = [i for i in ids if i in served]
        self.canvas.select([f"interface:{i}" for i in ids])
        if len(ids) == 1:
            self._pinned = {block: c for block, c in ((a, from_port), (b, to_port)) if c}
            try:
                self.activate(f"interface:{ids[0]}")
            finally:
                self._pinned = {}
        else:
            self.message.emit(S.SYS_SEVERAL_LINKS.format(a=a, b=b, ids=", ".join(ids)))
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
        if name is None or self.folder is None:
            return False
        self.open_harness_requested.emit(self.folder / name)
        return True

    def ask_new_harness(
        self, ids: list[str], kinds: list[str], ends: list[EndChoice]
    ) -> tuple[str | None, list[EndChoice]] | None:
        """Ask for the kind and the end connectors of a new harness (None: cancelled)."""
        dialog = LinkHarnessDialog(ids, kinds, self.model(), ends, self)
        if dialog.exec() != LinkHarnessDialog.DialogCode.Accepted:
            return None
        return dialog.kind(), dialog.ends()

    def new_harness(self, ids: list[str] | None = None) -> object | None:
        """The harness of the links `ids` (default: the selected ones) with only its end
        connectors, after the dialog of the editor: sent to the Workbench. Returns the new
        `HarnessDoc` (None: none)."""
        diagram, folder = self.diagram, self.folder
        ids = ids if ids is not None else self.selected_interfaces()
        if diagram is None or folder is None or not ids:
            self.message.emit(S.BLK_SELECT_LINKS)
            return None
        library = self.library
        try:
            ends = [
                replace(e, connectors=(self._pinned[e.block],))
                if e.block in self._pinned
                and any(c == self._pinned[e.block] for c, _i in e.options)
                else e
                for e in default_ends(diagram, ids, library)
            ]
            answer = self.ask_new_harness(ids, harness_kinds(diagram, self.types(), ids), ends)
            if answer is None:
                return None
            kind, ends = answer
            doc = new_harness(diagram, ids, kind, ends, library)
        except NewHarnessError as exc:
            self.message.emit(S.BLK_NEW_FAILED.format(error=exc))
            return None
        self.new_harness_requested.emit(doc, folder)
        return doc

    def select_interfaces(self, ids: list[str]) -> None:
        """Select the links `ids` (those of the diagram) and show them."""
        with contextlib.suppress(RuntimeError):
            keys = [f"interface:{i}" for i in ids if self.canvas.has(f"interface:{i}")]
            self.canvas.select(keys)
            items = [it for k in keys for it in self.canvas.items_of(k)]
            if items:
                self.canvas.ensureVisible(items[0].sceneBoundingRect())
