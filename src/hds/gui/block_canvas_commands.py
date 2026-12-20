# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The edits of the block diagram on the System tab: a change of the Properties, a new block,
frame or link (also one dropped on empty ground), Add copies…, Insert subsystem…, a rename and
the sidecars that follow it, delete (asking first for a link that a harness builds), Select all,
Align, one change on several selected items (R69), Copy, Cut, Paste, the lines and their bend
points, the arrow keys and Link selected blocks (R86). Each is one undo step (a layer of
`hds.gui.block_editor.BlockEditor`, see `hds.gui.block_editor_base`)."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path

import yaml
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QDialog, QFileDialog, QMessageBox

from hds import block_edit, project_rename
from hds.block_harness import device_of
from hds.block_outputs import item_key
from hds.block_ports import port_of
from hds.block_verify import OPEN, same_name, short, verify
from hds.blocks import BlocksError, Diagram, Interface, dump_blocks, load_blocks
from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.block_canvas_items import kind_of, name_of
from hds.gui.block_dialogs import CopiesDialog, InsertSubsystemDialog
from hds.gui.block_editor_base import DiagramStep, EditorBase, cut_waiting
from hds.gui.carry_dialog import files_text
from hds.gui.dialogs import MessageBox

CLIP_MARK = "#hds-blocks-part\n"  # the first line of copied blocks on the clipboard
NAMES_SHOWN = 20  # the status bar names this many items of a change on several, then "and n more"
NUDGE_PAUSE = 800  # ms without an arrow key that end a run of them (one undo step, R86)


def nudge_where(dx: float, dy: float) -> str:
    """How far a run of arrow keys moved, in grid steps: "3 right, 1 down" (R86)."""
    steps = []
    for v, plus, minus in (
        (dx, S.BLK_NUDGE_RIGHT, S.BLK_NUDGE_LEFT),
        (dy, S.BLK_NUDGE_DOWN, S.BLK_NUDGE_UP),
    ):
        n = round(v / block_edit.GRID)
        if n:
            steps.append((plus if n > 0 else minus).format(n=abs(n)))
    return ", ".join(steps) or S.BLK_NUDGE_BACK


def names_text(names: Sequence[str]) -> str:
    """The names of the items of a change on several (R69), with a comma between them."""
    shown = ", ".join(names[:NAMES_SHOWN])
    rest = len(names) - NAMES_SHOWN
    return shown + (S.MULTI_MORE.format(n=rest) if rest > 0 else "")


def back_text(back: block_edit.LinksBack | None) -> list[str]:
    """The sentences of the status bar on the links that a Paste after Cut brought back and on
    those that stay away (R87); none for the paste of a copy."""
    if back is None:
        return []
    out = []
    if back.same:
        out.append(S.SYS_PASTE_SAME.format(ids=", ".join(back.same)))
    if back.renumbered:
        moved = ", ".join(S.SYS_PASTE_AS.format(old=a, new=b) for a, b in back.renumbered)
        out.append(S.SYS_PASTE_NEW_ID.format(ids=moved))
    if back.gone:
        away = ", ".join(S.SYS_PASTE_GONE_ONE.format(id=i, block=b) for i, b in back.gone)
        out.append(S.SYS_PASTE_GONE.format(ids=away))
    out += [S.SYS_PASTE_PAIR.format(a=a, b=b) for a, b in back.pairs]
    return out


class CanvasCommands(EditorBase):
    # ---- edits -----------------------------------------------------------------------------
    def apply(
        self,
        edit: Callable[[Diagram], Diagram],
        text: str,
        select: list[str] | None = None,
        files: project_rename.Plan | None = None,
    ) -> bool:
        """Make the change `edit` one undo step (written at once). A change that the model
        refuses changes nothing; the status bar tells why. Read-only: nothing changes."""
        if self.read_only:
            self.show_message(S.SYS_READ_ONLY.format(holder=self.holder or "-"))
            self.properties.fill()
            return False
        try:
            after = edit(self.diagram)
        except (BlocksError, ValueError) as exc:
            self.show_message(S.BLK_REFUSED.format(error=exc))
            self.properties.fill()
            return False
        if after == self.diagram:
            if select is not None:
                self.canvas.select(select)
            return False
        step = DiagramStep(self, self.diagram, after, text, files)
        step.selected = select
        refused = self.last_message.startswith(S.BLK_REFUSED.split("{", 1)[0])
        self.undo_stack.push(step)
        if refused and self.last_message.startswith(S.BLK_REFUSED.split("{", 1)[0]):
            # a "Not changed: …" of an earlier value does not stay under a change that was
            # made (HF5-23); a step with its own sentence replaces this one
            self.show_message(S.SYS_STEP_DONE.format(what=text))
        return True

    def rename(self, old: str, new: str, select: list[str] | None = None) -> bool:
        """Rename a block or a subsystem in one undo step. When sidecars of the folder name it
        (`mates_device`), the person sees the list first and chooses: *Change them too* writes
        them with the step (Undo writes them back), *Only here* leaves them (R43), *Cancel*
        (Esc) takes the rename back and writes nothing (HF7-10)."""
        text = S.BLK_UNDO_EDIT.format(name=old)

        def edit(d: Diagram) -> Diagram:
            return self.pinned(d, [old]).rename(old, new)

        try:
            self.diagram.rename(old, new)
            plan = project_rename.plan_device(self.folder, old, new)
        except (BlocksError, ValueError):  # the diagram says why
            return self.apply(edit, text, select)
        files: project_rename.Plan | None = None
        if not self.read_only and not plan.empty:
            if self._carrying:
                return False  # the question is open (the name field lost the focus to it)
            self._carrying = True
            try:
                carry = self.ask_carry(plan, old, new)
            finally:
                self._carrying = False
            if carry is None:
                return self.rename_cancelled(old)
            if carry:
                files = plan
            else:
                self.show_message(S.CARRY_KEPT.format(files=files_text(plan.files), old=old))
        return self.apply(edit, text, select, files=files)

    def rename_cancelled(self, old: str) -> bool:
        """Cancel (Esc) in the question of a rename: nothing changes; the Properties show the
        old name again and the status bar says so (HF7-10)."""
        self.properties.fill()
        self.show_message(S.CARRY_CANCELLED.format(old=old))
        return False

    def pinned(self, diagram: Diagram, blocks: Sequence[str]) -> Diagram:
        """`diagram` with `library: <device>` written into each block of `blocks` that has no
        `library` but a device of its name in the library (`device_of`), so that a rename or a
        copy keeps the ports of the block (HF2-09)."""
        lib = self.library()
        out = diagram
        for name in blocks:
            b = out.block(name)
            if b is None or b.library:
                continue
            device = device_of(out, name, lib)
            if device is not None:
                out = out.update_block(replace(b, library=device.name))
        return out

    def rename_interface(self, old: Interface, new: Interface, select: list[str]) -> bool:
        """Change a link (Properties). When its name changes and harnesses tied to it give the
        old name as the `interface:` of their connectors, the person sees the list first and
        chooses: *Change them too* writes them with the step (Undo writes them back), *Only
        here* leaves them (HF2-10), *Cancel* (Esc) changes nothing (HF7-10). The library
        devices are not changed: they are shared."""
        text = S.BLK_UNDO_EDIT.format(name=old.id)
        files: project_rename.Plan | None = None
        if not self.read_only and old.name and new.name and old.name != new.name:
            plan, shared = self.interface_plan(old, new.name)
            if shared:
                self.show_message(S.CARRY_IF_SHARED.format(files=files_text(shared), old=old.name))
            if not plan.empty:
                if self._carrying:
                    return False
                self._carrying = True
                try:
                    carry = self.ask_carry(plan, old.name, new.name, S.CARRY_WHY_INTERFACE)
                finally:
                    self._carrying = False
                if carry is None:
                    return self.rename_cancelled(old.name)
                if carry:
                    files = plan
                else:
                    self.show_message(
                        S.CARRY_KEPT.format(files=files_text(plan.files), old=old.name)
                    )
        return self.apply(lambda d: d.update_interface(new), text, select, files=files)

    def interface_plan(self, iface: Interface, new: str) -> tuple[project_rename.Plan, list[str]]:
        """The sidecars of the harnesses tied to `iface` (explicitly or by name) whose
        connectors at its two blocks give its old name (`project_rename.plan_interface`), and
        the harnesses left out because they are tied to another interface of the same name too
        (a rename of one of them cannot tell which connector is which)."""
        empty = project_rename.Plan()
        if not iface.name:
            return empty, []
        self.read_harnesses()
        views = self.views or []
        try:
            covers = verify(self.diagram, views).covers if views else {}
        except (BlocksError, ValueError):
            return empty, []
        twins = {
            i.id
            for i in self.diagram.interfaces
            if i.id != iface.id and same_name(i.name, iface.name)
        }
        tied = [h for h, ids in covers.items() if iface.id in ids]
        shared = [h for h in tied if twins & set(covers[h])]
        mine = [h.removesuffix(".yml") for h in tied if h not in shared]
        ends = (iface.from_block, iface.to_block)
        try:
            plan = project_rename.plan_interface(
                self.folder, mine, iface.name, new, ends, same_name
            )
        except ValueError:
            plan = empty
        return plan, shared

    def set_lines(self, style: str) -> bool:
        """Draw the links of the diagram `style` (`LINE_STYLES`): one undo step, written at
        once, as every change."""
        done = self.apply(lambda d: replace(d, lines=style), S.BLK_UNDO_LINES[style])
        self.show_lines(self.diagram.lines)
        return done

    def add_block(self, kind: str, at: tuple[float, float] | None = None) -> str | None:
        where = at if at is not None else self.view_centre()
        if at is None:  # side by side when the button is pressed again
            taken = [b.box.centre for b in self.diagram.blocks if b.box is not None]
            x, y = block_edit.snap(where[0]), block_edit.snap(where[1])
            step = 4 * block_edit.GRID
            while any(abs(cx - x) < step / 2 and abs(cy - y) < step / 2 for cx, cy in taken):
                x, y = x + step, y + step
            where = (x, y)
        made: list[str] = []

        def edit(d: Diagram) -> Diagram:
            out, name = block_edit.add_block(d, kind, where)
            made.append(name)
            return out

        name = self.diagram.free_name(self.types.block_type(kind).new_name)
        if self.apply(edit, S.BLK_UNDO_ADD.format(name=name), [item_key("block", name)]):
            self.properties.focus_name()
            return made[0]
        return None

    def add_subsystem(self) -> str | None:
        around = [name_of(k) for k in self.canvas.selected if kind_of(k) != "interface"]
        name = self.diagram.free_name(block_edit.NEW_SUBSYSTEM)
        at = self.view_centre()
        if self.apply(
            lambda d: block_edit.add_subsystem(d, at, around)[0],
            S.BLK_UNDO_ADD.format(name=name),
            [item_key("subsystem", name)],
        ):
            self.properties.focus_name()
            return name
        return None

    def link(self, a: str, b: str, kind: str | None = None) -> str | None:
        """Add an interface from block `a` to block `b`, of the type of the toolbar."""
        kind = kind or str(self.link_type.currentData())
        taken = self.taken_link_ids()
        iid = block_edit.free_link_id(self.diagram, taken)
        if not self.apply(
            lambda d: block_edit.add_link(d, a, b, None, kind, taken)[0],
            S.BLK_UNDO_LINK.format(id=iid),
            [item_key("interface", iid)],
        ):
            return None
        self.show_message(S.BLK_LINKED.format(id=iid, a=a, b=b))
        self.properties.focus_name()
        return iid

    def tied_link_ids(self) -> set[str]:
        """The link ids that the harnesses of the folder name in `harness.implements` (read as
        for the status, again only when a file changed)."""
        self.read_harnesses()
        return {i for _, view in self.views or () for i in view.meta.harness.implements}

    def taken_link_ids(self) -> set[str]:
        """The ids that a new link must not take although the diagram has no such link now
        (HF5-11): those of the last Cut of this diagram, which a Paste brings back, and those
        that harnesses of the folder name in `harness.implements`."""
        taken = self.tied_link_ids()
        record = self.cut_record
        if record is not None and record[1] == self.path:
            taken |= {i.id for i in record[2].links}
        return taken

    def link_selected(self) -> str | None:
        """Diagram > Add > Link selected blocks (Ctrl+Shift+L, R86): with exactly two blocks
        selected, a link from the first selected to the second, of the type of the toolbar, as
        a drag adds it (one undo step, the link selected with the cursor in its Name). Else
        nothing, and the status bar says what to select."""
        keys = self.canvas.selected
        if len(keys) != 2 or any(kind_of(k) != "block" for k in keys):
            self.show_message(self.link_selected_why())
            return None
        return self.link(name_of(keys[0]), name_of(keys[1]))

    def nudge_open(self) -> bool:
        """True while a run of arrow keys is open: its step is the last one of the undo stack
        and was not undone."""
        stack = self.undo_stack
        return self._nudge_step is not None and stack.index() == stack.count() == self._nudge_at

    def nudge(self, names: list[str], dx: float, dy: float) -> bool:
        """Move the blocks and frames `names` by (dx, dy): an arrow key on the canvas (R86).
        The presses of one run (until another key, a click, the focus elsewhere or
        `NUDGE_PAUSE` ms without one) are one undo step, written once when the run ends
        (`DiagramFileCommands.end_nudge`); the status bar says what moved and how far in all,
        and that one Ctrl+Z takes the run back. Nothing changes its subsystem
        (`block_edit.nudge`)."""
        if self.read_only:
            self.show_message(S.SYS_READ_ONLY.format(holder=self.holder or "-"))
            return False
        after = block_edit.nudge(self.diagram, names, dx, dy)
        if after == self.diagram:
            return False
        if self.nudge_open():
            assert self._nudge_step is not None
            self._nudge_step.after = after
            self._show(after, None)
        else:  # a new run (an earlier one is written: the stack changed since)
            self.forget_nudge()
            self._nudge_step = DiagramStep(self, self.diagram, after, S.BLK_UNDO_MOVE)
            self._nudge_sum = (0.0, 0.0)
            self._nudge_pushing = True  # the first press: written when the run ends
            try:
                self.undo_stack.push(self._nudge_step)
            finally:
                self._nudge_pushing = False
            self._nudge_at = self.undo_stack.index()
        sx, sy = self._nudge_sum = (self._nudge_sum[0] + dx, self._nudge_sum[1] + dy)
        what = names[0] if len(names) == 1 else S.BLK_NUDGE_MANY.format(n=len(names))
        self.show_message(S.BLK_NUDGED.format(what=what, where=nudge_where(sx, sy)))
        self._nudge_timer.start(NUDGE_PAUSE)
        return True

    def forget_nudge(self) -> None:
        """The run of arrow keys is over without a write (another change writes the file)."""
        self._nudge_step = None
        self._nudge_timer.stop()

    def link_to_ground(
        self, source: str, port: str | None, x: float, y: float, kind: str | None = None
    ) -> str | None:
        """A link dragged from block `source` (from its port `port`, None: none) and let go on
        empty ground at (x, y) (roadmap R37, 5.3 REQ-GUI-28): a new plain block there, of the
        type of a double-click, and the link to it, of the type of the toolbar and named after
        the interface of the port. One undo step; the new block is selected with the cursor in
        its Name, and the status bar names both so that a stray block is seen at once. Returns
        the name of the new block (None: nothing added, as in a read-only diagram)."""
        pa = port_of(self.canvas.ports, source, port) if port else None
        name = pa.interface if pa else None
        link_type = kind or str(self.link_type.currentData())
        block_type = self.first_type()
        made: list[tuple[str, str]] = []
        taken = self.taken_link_ids()

        def edit(d: Diagram) -> Diagram:
            out, block, iid = block_edit.add_linked_block(
                d, source, block_type, (x, y), name, link_type, taken
            )
            made.append((block, iid))
            return out

        new = self.diagram.free_name(self.types.block_type(block_type).new_name)
        if not self.apply(
            edit,
            S.BLK_UNDO_ADD_LINKED.format(name=new, block=source),
            [item_key("block", new)],
        ):
            return None
        block, iid = made[-1]
        self.show_message(S.BLK_ADDED_LINKED.format(name=block, id=iid, block=source))
        self.properties.focus_name()
        return block

    def ask_copies(
        self, block: str
    ) -> tuple[list[str], list[str]] | tuple[list[str], list[str], bool] | None:
        """Ask for the names of the copies of `block`, the links they get and whether the
        copied links are redundant with the originals (R72) (None: cancelled)."""
        dialog = CopiesDialog(self.diagram, block, self)
        if dialog.exec() != QDialog.DialogCode.Accepted or not dialog.names():
            return None
        return dialog.names(), dialog.links(), dialog.redundant()

    def add_copies(self, block: str | None = None) -> list[str]:
        """Add copies… (roadmap R38, 5.3 REQ-EDIT-03): redundant copies of `block` (default: the
        selected block) with the links the person keeps ticked (`hds.block_edit.add_copies`),
        one undo step, written at once. The copies are selected and the status bar names them.
        Returns their names (empty: nothing added)."""
        block = block or self.selected_block()
        if block is None or self.diagram.block(block) is None:
            self.show_message(S.BLK_COPIES_SELECT)
            return []
        if self.read_only:
            self.show_message(S.SYS_READ_ONLY.format(holder=self.holder or "-"))
            return []
        answer = self.ask_copies(block)
        if answer is None:
            return []
        names, links = answer[0], answer[1]
        redundant = len(answer) > 2 and bool(answer[2])
        made: list[tuple[list[str], list[str]]] = []

        def edit(d: Diagram) -> Diagram:
            out, new, ids = block_edit.add_copies(
                self.pinned(d, [block]), block, names, links, redundant
            )
            made.append((new, ids))
            return out

        if not self.apply(
            edit,
            S.BLK_UNDO_COPIES.format(block=block, names=", ".join(names)),
            [item_key("block", n) for n in names],
        ):
            return []
        new, ids = made[-1]
        self.show_message(S.BLK_COPIES_ADDED.format(names=", ".join(new), n=len(ids), block=block))
        return new

    def ask_subsystem_file(self) -> Path | None:
        """Ask for the block diagram file to insert a subsystem of (None: cancelled)."""
        name, _ = QFileDialog.getOpenFileName(
            self, S.BLK_INSERT_FILE_TITLE, str(self.folder.parent), S.BLK_INSERT_FILTER
        )
        return Path(name) if name else None

    def ask_insert(self, path: Path, source: Diagram) -> tuple[str, dict[str, str]] | None:
        """Ask which subsystem of `source` (the file `path`) to insert and the name of each of its
        items here (None: cancelled)."""
        library = self.library_devices() or None
        known = self.known_requirements()
        dialog = InsertSubsystemDialog(
            self.diagram, source, path, lambda d: d.check(library, known), self
        )
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.subsystem() is None:
            return None
        return str(dialog.subsystem()), dialog.renames()

    def insert_subsystem(self, path: str | Path | None = None) -> list[str]:
        """Insert subsystem… (roadmap R39, 5.3 REQ-LIB-05): a subsystem of the block diagram file
        `path` (None: ask), with its frames, blocks and the links between them, renamed where
        this diagram has the name (`hds.block_edit.insert_subsystem`). The file is only read; its
        requirement IDs are not copied. One undo step, written at once; the new items are
        selected. Returns their names (empty: nothing inserted)."""
        if self.read_only:
            self.show_message(S.SYS_READ_ONLY.format(holder=self.holder or "-"))
            return []
        chosen = Path(path) if path is not None else self.ask_subsystem_file()
        if chosen is None:
            return []
        try:
            source = load_blocks(chosen, self.diagram.types)
        except (BlocksError, OSError) as exc:
            self.show_message(S.BLK_INSERT_UNREADABLE.format(error=exc))
            return []
        if not source.subsystems:
            self.show_message(S.BLK_INSERT_NO_SUBSYSTEM.format(path=chosen))
            return []
        answer = self.ask_insert(chosen, source)
        if answer is None:
            return []
        subsystem, renames = answer
        try:
            ins = block_edit.insertion(self.diagram, source, subsystem)
            ins = block_edit.pin_devices(ins, self.library_devices())
            probe = block_edit.insert_subsystem(self.diagram, ins, renames)
        except BlocksError as exc:
            self.show_message(S.BLK_REFUSED.format(error=exc))
            return []
        after, names, ids = probe
        keys = [
            item_key("subsystem" if after.subsystem(n) is not None else "block", n) for n in names
        ]
        if not self.apply(lambda _d: after, S.BLK_UNDO_INSERT.format(subsystem=subsystem), keys):
            return []
        blocks = sum(after.block(n) is not None for n in names)
        self.show_message(
            S.BLK_INSERTED.format(subsystem=subsystem, path=chosen, blocks=blocks, links=len(ids))
        )
        return names

    def add_bend_at_menu(self) -> None:
        """Add bend point (the menu of a link): at the point of the right click."""
        ids = self.selected_interfaces()
        if len(ids) == 1:
            self.canvas.add_bend(ids[0], self.canvas.menu_point)
            self.show_message(S.BLK_BEND_HINT)

    def remove_bend_at_menu(self) -> None:
        if self.canvas.menu_bend is not None:
            self.canvas.remove_bend(*self.canvas.menu_bend)

    def straighten_selected(self) -> None:
        iid = self.canvas.menu_bend[0] if self.canvas.menu_bend else self._bent_link()
        if iid is not None:
            self.canvas.straighten(iid)

    # ---- redundant pairs (R72) ---------------------------------------------------------------
    def mark_redundant(self, a: str | None = None, b: str | None = None) -> bool:
        """Mark as redundant pair: the two links `a` and `b` (default: the two selected links)
        become a redundant pair (`Diagram.mark_redundant`), one undo step, written at once."""
        if a is None or b is None:
            ids = self.selected_interfaces()
            if len(ids) != 2:
                self.show_message(S.BLK_REDUNDANT_SELECT)
                return False
            a, b = ids
        if b in self.diagram.redundant_partners(a):
            self.show_message(S.BLK_REDUNDANT_ALREADY.format(a=a, b=b))
            return False
        first, second = a, b
        done = self.apply(
            lambda d: d.mark_redundant(first, second),
            S.BLK_UNDO_REDUNDANT.format(a=a, b=b),
            [item_key("interface", a), item_key("interface", b)],
        )
        if done:
            self._selection()
            self.show_message(S.BLK_REDUNDANT_DONE.format(a=a, b=b))
        return done

    def unpair(self, ids: Sequence[str] | None = None) -> bool:
        """Take redundant pair apart: the selected links (or `ids`) are no longer in a redundant
        pair; with two links that are a pair, only that pair goes. One undo step."""
        chosen = list(ids) if ids is not None else self.selected_interfaces()
        paired = [i for i in chosen if self.diagram.redundant_partners(i)]
        if not paired:
            self.show_message(S.BLK_UNPAIR_SELECT)
            return False
        d0 = self.diagram
        both = len(chosen) == 2 and chosen[1] in d0.redundant_partners(chosen[0])

        def edit(d: Diagram) -> Diagram:
            if both:
                return d.unmark_redundant(chosen[0], chosen[1])
            for iid in paired:
                d = d.unmark_redundant(iid)
            return d

        text = ", ".join(chosen if both else paired)
        done = self.apply(
            edit,
            S.BLK_UNDO_UNPAIR.format(ids=text),
            [item_key("interface", i) for i in chosen],
        )
        if done:
            self._selection()
            self.show_message(S.BLK_UNPAIR_DONE.format(ids=text))
        return done

    def going_links(self, keys: list[str]) -> list[str]:
        """The ids of the links that a delete of the items `keys` removes: the selected links
        and the links of the selected blocks (a block takes its links with it), in the order of
        the file."""
        names = {name_of(k) for k in keys if kind_of(k) != "interface"}
        blocks = {n for n in names if self.diagram.block(n) is not None}
        ids = {name_of(k) for k in keys if kind_of(k) == "interface"}
        return [
            i.id
            for i in self.diagram.interfaces
            if i.id in ids or i.from_block in blocks or i.to_block in blocks
        ]

    def lost_pairs(self, gone: list[str]) -> list[str]:
        """One line for each link that stays but loses its redundant pair because its partner
        is in `gone`: `redundant-shared` no longer checks it (HF4-16)."""
        out = []
        for a, b in self.diagram.redundant_pairs():
            for stay, go in ((a.id, b.id), (b.id, a.id)):
                if go in gone and stay not in gone:
                    out.append(S.SYS_PAIR_LOST.format(id=stay, pair=go))
        return out

    def built_links(self, keys: list[str]) -> dict[str, list[str]]:
        """The links that the items `keys` delete (a block takes its links with it) and that a
        harness of the folder builds, with those harnesses: a delete would cut them off."""
        v = self.harness_verification()
        if v is None:
            return {}
        names = {name_of(k) for k in keys if kind_of(k) != "interface"}
        inside = set(names)
        for n in names:
            if self.diagram.subsystem(n) is not None:
                inside |= set(self.diagram.inside(n))
        ids = [name_of(k) for k in keys if kind_of(k) == "interface"]
        ids += [
            i.id
            for i in self.diagram.interfaces
            if (i.from_block in inside or i.to_block in inside) and i.id not in ids
        ]
        out: dict[str, list[str]] = {}
        for iid in ids:
            planned = v.planned_of(iid)
            if planned is None:
                continue
            files = [h for st in planned.shown(None) if st.state != OPEN for h in st.harnesses]
            if files:
                out[iid] = list(dict.fromkeys(files))
        return out

    def ask_delete_built(
        self, built: dict[str, list[str]], lost: Sequence[str] = (), cut: bool = False
    ) -> bool:
        """True when the person deletes (with `cut`: cuts) links that harnesses build (the
        harnesses stay; their tie to the plan breaks). `lost`: the links that lose their
        redundant pair (HF4-16)."""
        lines = "\n".join(
            S.SYS_DELETE_BUILT_LINE.format(id=i, harnesses=", ".join(short(h) for h in hs))
            for i, hs in built.items()
        )
        text = (S.SYS_CUT_BUILT_TEXT if cut else S.SYS_DELETE_BUILT_TEXT).format(lines=lines)
        if lost:
            text += "\n\n" + "\n".join(lost)
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(S.SYS_CUT_BUILT_TITLE if cut else S.SYS_DELETE_BUILT_TITLE)
        box.setText(text)
        go = box.addButton(
            S.SYS_CUT_BUILT_GO if cut else S.SYS_DELETE_BUILT_GO,
            QMessageBox.ButtonRole.DestructiveRole,
        )
        cancel = box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(cancel)
        name_controls(box)
        box.exec()
        return box.clickedButton() is go

    def delete_selection(self) -> int:
        keys = list(self.canvas.selected)
        if not keys:
            return 0
        built = self.built_links(keys) if not self.read_only else {}
        lost = self.lost_pairs(self.going_links(keys))
        if built and not self.ask_delete_built(built, lost):
            self.show_message(S.SYS_DELETE_KEPT)
            return 0

        def edit(d: Diagram) -> Diagram:
            # interfaces first, then blocks (with their interfaces), then frames
            order = sorted(
                keys, key=lambda k: ("interface", "block", "subsystem").index(kind_of(k))
            )
            for k in order:
                n = name_of(k)
                if n in d.names() or d.interface(n) is not None:
                    d = d.remove(n)
            return d

        if self.apply(edit, S.BLK_UNDO_DELETE.format(n=len(keys)), []):
            self.show_message(" ".join([S.SYS_DELETED.format(n=len(keys)), *lost]))
        return len(keys)

    def select_all(self) -> None:
        keys = [f"subsystem:{s.name}" for s in self.diagram.subsystems]
        keys += [f"block:{b.name}" for b in self.diagram.blocks]
        self.canvas.select(keys)

    def _selected_items(self) -> list[str]:
        """The selected blocks and frames, in the order of the selection."""
        return [name_of(k) for k in self.canvas.selected if kind_of(k) != "interface"]

    def _tidy(self, edit: Callable[[Diagram], Diagram], text: str, needs: int, few: str) -> bool:
        """Align, spread or same size (R58) as one undo step. With fewer than `needs` blocks
        and frames that have a place, the status bar says `few`; when they are tidy already, it
        says so: never a click that does nothing without a word."""
        names = self._selected_items()
        if len(block_edit.placed_tops(self.diagram, names)) < needs:
            self.show_message(few)
            return False
        if self.apply(edit, text):
            return True
        if not self.read_only and edit(self.diagram) == self.diagram:
            self.show_message(S.BLK_TIDY_ALREADY)
        return False

    def edit_selected(
        self,
        change: block_edit.Change,
        what: str,
        value: str = "",
        after: Callable[[Diagram], Diagram] | None = None,
    ) -> bool:
        """One change (`block_edit.edit_many`) on each selected block, link and subsystem, as
        one undo step (R69). The status bar names each item changed (`what` with `value`, a key
        of `S.MULTI_WHAT`) and each item it does not fit; when every item has it already, it
        says so. `after` changes the diagram once more in the same undo step (the unfold of the
        folded subsystem that blocks move into, HF4-13); its folded subsystems that it unfolds
        are named."""
        items = [(kind_of(k), name_of(k)) for k in self.canvas.selected]
        try:
            done = block_edit.edit_many(self.diagram, items, change)
        except (BlocksError, ValueError) as exc:
            self.show_message(S.BLK_REFUSED.format(error=exc))
            self.properties.fill()
            return False
        why = S.MULTI_WHY.get(what, "")
        if not done.changed:
            if done.skipped and not self.read_only:
                self.show_message(
                    S.MULTI_NOTHING_FITS.format(why=why, names=names_text(done.skipped))
                )
            elif not self.read_only:
                self.show_message(S.MULTI_NOTHING)
            self.properties.fill()
            return False
        kinds = {kind for kind, name in items if name in done.changed}
        n = len(done.changed)
        if len(kinds) == 1:
            one, several = S.MULTI_KINDS[next(iter(kinds))]
        else:
            one, several = "item", "items"
        text = S.MULTI_DONE.format(
            what=S.MULTI_WHAT[what].format(value=value),
            n=n,
            items=one if n == 1 else several,
            names=names_text(done.changed),
        )
        if done.skipped:
            text += S.MULTI_SKIPPED.format(why=why, names=names_text(done.skipped))
        then = after or (lambda d: d)
        final = then(done.diagram)
        unfolded = [
            s.name
            for s in done.diagram.subsystems
            if s.folded and (x := final.subsystem(s.name)) is not None and not x.folded
        ]
        if unfolded:
            text += S.MOVED_UNFOLDED.format(
                names=", ".join(unfolded), verb="was" if len(unfolded) == 1 else "were"
            )
        select = list(self.canvas.selected)
        if not self.apply(
            lambda d: then(block_edit.edit_many(d, items, change).diagram),
            S.MULTI_UNDO.format(n=n),
            select,
        ):
            return False
        self.show_message(text)
        return True

    def align(self, how: str) -> bool:
        """Align the selected blocks and frames (`block_edit.align`); they keep their frame."""
        names = self._selected_items()
        return self._tidy(
            lambda d: block_edit.align(d, names, how), S.BLK_UNDO_ALIGN, 2, S.BLK_ALIGN_FEW
        )

    def spread(self, how: str) -> bool:
        """Spread the selected blocks and frames evenly (`block_edit.spread`)."""
        names = self._selected_items()
        return self._tidy(
            lambda d: block_edit.spread(d, names, how), S.BLK_UNDO_SPREAD, 3, S.BLK_SPREAD_FEW
        )

    def same_size(self) -> bool:
        """Give the selected blocks and frames the size of the first one selected."""
        names = self._selected_items()
        return self._tidy(
            lambda d: block_edit.same_size(d, names),
            S.BLK_UNDO_SAME_SIZE,
            2,
            S.BLK_SAME_SIZE_FEW,
        )

    # ---- the clipboard ---------------------------------------------------------------------
    def copy(self) -> int:
        names = [name_of(k) for k in self.canvas.selected if kind_of(k) != "interface"]
        part = self.diagram.part(names)
        n = len(part.blocks) + len(part.subsystems)
        if not n:
            return 0
        QGuiApplication.clipboard().setText(CLIP_MARK + dump_blocks(part))
        self.show_message(S.BLK_COPIED.format(n=n))
        return n

    def cut(self) -> int:
        if self.read_only:
            self.show_message(S.SYS_READ_ONLY.format(holder=self.holder or "-"))
            return 0
        names = [name_of(k) for k in self.canvas.selected if kind_of(k) != "interface"]
        part = self.diagram.part(names)
        if not part.blocks and not part.subsystems:
            return 0
        # a cut frame goes with all it holds, as Copy takes it (R87: before, the blocks stayed
        # and Paste added copies of them)
        keys = [item_key("subsystem", s.name) for s in part.subsystems]
        keys += [item_key("block", b.name) for b in part.blocks]
        every = [name_of(k) for k in keys]
        # Cut removes the links of a cut block as Delete does; it asks Delete's question and
        # names what goes (HF4-03, HF4-16). The Paste of these items brings the links back to
        # the blocks that are still there, with their ids (R87)
        going = self.going_links(keys)
        built = self.built_links(keys)
        lost = self.lost_pairs(going)
        if built and not self.ask_delete_built(built, lost, cut=True):
            self.show_message(S.SYS_CUT_KEPT)
            return 0
        n = self.copy()
        if n:

            def edit(d: Diagram) -> Diagram:
                for name in sorted(every, key=lambda x: d.subsystem(x) is not None):
                    if name in d.names():
                        d = d.remove(name)
                return d

            before = self.diagram
            if self.apply(edit, S.BLK_UNDO_CUT.format(n=n), []):
                text = QGuiApplication.clipboard().text()
                self.cut_record = (
                    text,
                    self.path,
                    block_edit.cut_links(before, self.diagram, names),
                )
                what = ", ".join(names)
                if len(every) > len(set(names)):
                    what += S.SYS_CUT_INSIDE.format(n=len(every) - len(set(names)))
                if going:
                    k = len(going)
                    line = S.SYS_CUT_LINKS.format(
                        what=what, n=k, s="" if k == 1 else "s", ids=", ".join(going)
                    )
                else:
                    line = S.SYS_CUT_DONE.format(what=what)
                self.show_message(" ".join([line, *lost]))
        return n

    def _cut_of(self, text: str) -> block_edit.CutLinks | None:
        """What the last Cut of this diagram took away, when the clipboard still holds its
        items (`text`); else None (a Copy, or a Cut of another project)."""
        record = self.cut_record
        if record is None or record[0] != text or record[1] != self.path:
            return None
        return record[2]

    def paste(self) -> list[str]:
        text = QGuiApplication.clipboard().text()
        if not text.startswith(CLIP_MARK):
            self.show_message(S.BLK_NOTHING_TO_PASTE)
            return []
        try:
            part = Diagram.from_dict(yaml.safe_load(text))
        except (BlocksError, yaml.YAMLError):
            self.show_message(S.BLK_NOTHING_TO_PASTE)
            return []
        made: list[str] = []
        cut = self._cut_of(text)
        # a Cut of another project: its links come back only there; say so (HF5-03)
        elsewhere = cut_waiting(self.cut_record, self.path, text)
        # each paste goes where it lies on nothing, a move back to the old places (VIS3-01, -22)
        dx, dy = block_edit.paste_offset(self.diagram, part, cut)
        result: list[block_edit.LinksBack | None] = [None]

        tied = self.tied_link_ids()

        def edit(d: Diagram) -> Diagram:
            out, names, back = block_edit.paste_cut(d, part, cut, dx, dy, tied)
            made[:] = names
            result[0] = back
            return block_edit.fit_frames(out)

        probe, names, _ = block_edit.paste_cut(self.diagram, part, cut, dx, dy, tied)
        keys = [f"{'block' if probe.block(n) else 'subsystem'}:{n}" for n in names]
        if self.apply(edit, S.BLK_UNDO_PASTE.format(n=len(names)), keys):
            self.canvas.reveal(keys)
            n = len(made)
            pasted = S.BLK_PASTED.format(n=n, s="" if n == 1 else "s")
            notes = back_text(result[0]) if elsewhere is None else [elsewhere]
            self.show_message(" ".join([pasted, *notes]))
        return made

    # ---- fold a subsystem (R59) ------------------------------------------------------------
    def fold(self, names: Sequence[str] | None = None) -> bool:
        """Fold the subsystems `names` (default: the selected frames that are not folded) into
        one box each, as one undo step (written at once: the exported pictures follow)."""
        names = list(names) if names is not None else self.selected_frames()
        names = [n for n in names if (s := self.diagram.subsystem(n)) is not None and not s.folded]
        if not names:
            self.show_message(S.BLK_SELECT_FRAMES)
            return False
        keys = [item_key("subsystem", n) for n in names if self.diagram.fold_of(n) is None]
        text = S.BLK_UNDO_FOLD.format(names=", ".join(names))
        return self.apply(lambda d: block_edit.fold(d, names), text, keys)

    def unfold(self, names: Sequence[str] | None = None) -> bool:
        """Unfold the subsystems `names` (default: the selected folded frames), as one undo
        step: each frame grows round what it holds again."""
        names = list(names) if names is not None else self.selected_frames()
        names = [n for n in names if (s := self.diagram.subsystem(n)) is not None and s.folded]
        if not names:
            self.show_message(S.BLK_SELECT_FRAMES)
            return False
        text = S.BLK_UNDO_UNFOLD.format(names=", ".join(names))
        keys = [item_key("subsystem", names[0])]
        return self.apply(lambda d: block_edit.unfold(d, names), text, keys)

    def unfold_all(self) -> bool:
        """Unfold every folded subsystem (one undo step)."""
        names = [s.name for s in self.diagram.subsystems if s.folded]
        if not names:
            self.show_message(S.BLK_NOTHING_FOLDED)
            return False
        text = S.BLK_UNDO_UNFOLD.format(names=", ".join(names))
        return self.apply(lambda d: block_edit.unfold(d, names), text, [])
