# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The harnesses of the links of the block diagram: Show (the status per model), the harness
open in the Workbench, Highlight (roadmap R57), a double-click on a link, Open harness, New
harness…, Implement in open harness and a drag from a port that builds a planned link (a layer of
`hds.gui.block_editor.BlockEditor`, see `hds.gui.block_editor_base`)."""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import QPoint
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QInputDialog,
    QLabel,
    QMenu,
    QVBoxLayout,
    QWidget,
)

from hds.block_harness import EndChoice, NewHarnessError, default_ends, interfaces_of, new_harness
from hds.block_outputs import item_key
from hds.block_ports import port_of
from hds.block_verify import short
from hds.blocks import Diagram
from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.block_canvas import kind_of, name_of
from hds.gui.block_canvas_commands import CanvasCommands
from hds.gui.block_highlight import REQUIREMENT, Highlight, toggled
from hds.gui.dialogs import note_label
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


class LinkHarnessDialog(QDialog):
    """New harness… of the block diagram: the kind of the harness (the model it is for) and, per
    block at its ends, the connectors of the library device (ticked: those whose interface name
    is that of a selected interface)."""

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
        box = QVBoxLayout(self)
        box.addWidget(note_label(S.BLK_NEW_INTRO.format(ids=", ".join(ids))))
        form = QFormLayout()
        self.kind_box = QComboBox()
        for k in kinds:
            self.kind_box.addItem(k, k)
        self.kind_box.addItem(S.NOT_SET, None)
        index = self.kind_box.findData(shown) if shown else -1
        self.kind_box.setCurrentIndex(max(0, index))
        form.addRow(S.BLK_NEW_KIND, self.kind_box)
        box.addLayout(form)
        for end in ends:
            heading = QLabel(S.BLK_NEW_END.format(block=end.block))
            heading.setProperty("heading", True)
            box.addWidget(heading)
            if end.device is None:
                box.addWidget(note_label(S.BLK_NEW_NO_DEVICE.format(block=end.block)))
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
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok is not None:
            ok.setText(S.BLK_NEW_CREATE)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)
        name_controls(self)

    def kind(self) -> str | None:
        data = self.kind_box.currentData()
        return None if data is None else str(data)

    def ends(self) -> list[EndChoice]:
        out = []
        for end in self._ends:
            ticks = self.ticks.get(end.block)
            if ticks is None:
                out.append(end)
                continue
            chosen = tuple(c for c, tick in ticks.items() if tick.isChecked())
            out.append(replace(end, connectors=chosen))
        return out


class HarnessCommands(CanvasCommands):
    # ---- Highlight (roadmap R57): a view of the diagram, never saved --------------------------
    def set_highlight(self, highlight: Highlight | None) -> None:
        """Highlight `highlight` (None: end the highlight) and say so in the status bar."""
        self.highlight = highlight
        self._show(self.diagram, None)
        self.show_message(self.highlight_text() if highlight is not None else S.BLK_HL_ENDED)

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

    def refresh_status(self, reread: bool = False) -> None:
        """Show the status for the Show choice (read the harnesses again with `reread`)."""
        if self.model() is not None or reread:
            self.read_harnesses(force=reread)
            if self.views_error is not None:
                self.show_message(S.BLK_STATUS_UNREADABLE.format(error=self.views_error))
        self._show(self.diagram, None)

    def set_open_harness(self, name: str | None) -> None:
        """The file name of the harness open in the Workbench (its lines get a halo)."""
        if name != self.open_harness:
            self.open_harness = name
            if self.model() is not None:
                self._show(self.diagram, None)

    def harnesses_changed(self) -> None:
        """A harness of the folder was saved: read the harnesses again."""
        self.read_harnesses()
        self._show(self.diagram, None)

    def activate(self, key: str) -> None:
        """A double-click on `key`: a link opens its harness, or starts it when it has none; a
        block or a frame puts the cursor in its Name."""
        if kind_of(key) != "interface":
            self.properties.focus_name()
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
        dialog = LinkHarnessDialog(ids, kinds, self.model() or None, ends, self)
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
        iid = self.diagram.next_interface_id()
        if not self.apply(
            lambda d: d.add_interface(a, b, name, kind)[0],
            S.BLK_UNDO_LINK.format(id=iid),
            [item_key("interface", iid)],
        ):
            return None
        ends = S.BLK_PORT_ENDS.format(
            a=a, pa=from_port or S.BLK_NO_PORT, b=b, pb=to_port or S.BLK_NO_PORT
        )
        if name:
            self.show_message(S.BLK_PORT_LINKED.format(id=iid, ends=ends, name=name))
        else:
            self.show_message(S.BLK_PORT_LINKED_UNNAMED.format(id=iid, ends=ends))
            self.properties.focus_name()
        return iid
