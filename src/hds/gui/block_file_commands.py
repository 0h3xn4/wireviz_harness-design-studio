# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The file of the block diagram: the lock of another Workbench and Edit anyway, read, read
again after a change on disk, every change written at once (the first write keeps the file as
opened in `system.blocks.yaml.bak`), close; the types of the project (`config/types.json`)
with Types…; and the count of the values still to fill in of the harnesses in the head (R157,
`hds.gui.fill_count`); the pictures: Export picture…, Export subsystem picture…, Export
picture with changes marked… and Copy as picture (moved from EditorActions by R183) (a layer of
`hds.gui.block_editor.BlockEditor`, see `hds.gui.block_editor_base`)."""

from __future__ import annotations

import contextlib
import errno
import os
import shutil
import stat
import time
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QGuiApplication, QImage
from PySide6.QtWidgets import QDialog, QFileDialog, QInputDialog, QMessageBox

from hds import block_edit
from hds.block_highlight import changes_slug, highlight_slug
from hds.block_outputs import (
    DEFAULT_PAPER,
    DRAWING_SUFFIXES,
    ChangeMarks,
    Faint,
    LinkStatus,
    page_heading,
    png,
    subsystem_stem,
    write_drawing,
    write_pdf,
)
from hds.blocks import (
    NEW_LINES,
    BlocksError,
    Diagram,
    Problem,
    blocks_text,
    dump_blocks,
    load_blocks,
    project_types,
)
from hds.files import FileLock, atomic_write, disk_message, write_protected
from hds.gui import block_editor_head as head
from hds.gui import gc_quiet
from hds.gui import strings as S
from hds.gui.a11y import name_controls, set_text, wrapped_tip
from hds.gui.block_editor_base import (
    ALL,
    STEM,
    DiagramStep,
    drop_waiting,
    file_stamp,
    write_waiting,
)
from hds.gui.block_highlight import CHANGED, NOT_BUILT
from hds.gui.block_port_commands import PortCommands
from hds.gui.block_properties import type_icon
from hds.gui.carry_dialog import files_text
from hds.gui.dialogs import MessageBox
from hds.gui.fill_count import FillCount

#: the suffix of each file type of the picture export dialog (HF7-13)
FILTER_SUFFIXES = {
    S.BLK_EXPORT_SVG: ".svg",
    S.BLK_EXPORT_PNG: ".png",
    S.BLK_EXPORT_PDF_A3: ".pdf",
    S.BLK_EXPORT_PDF_A4: ".pdf",
}


def picture_filter(name: str) -> str:
    """The file type of the picture export dialog that fits the suffix of `name`: SVG, PNG or
    the A3 PDF (`S.BLK_EXPORT_FILTER`); SVG for any other name."""
    suffix = Path(name).suffix.lower()
    return {".png": S.BLK_EXPORT_PNG, ".pdf": S.BLK_EXPORT_PDF_A3}.get(suffix, S.BLK_EXPORT_SVG)


def new_errors(merged: Diagram, mine: Diagram, theirs: Diagram) -> list[Problem]:
    """The errors of the check of `merged` that neither `mine` nor `theirs` has (by code and
    item): what the 3-way merge of the two made (E2E-S-10)."""
    had = {(p.code, p.target) for d in (mine, theirs) for p in d.check() if p.severity == "error"}
    return [p for p in merged.check() if p.severity == "error" and (p.code, p.target) not in had]


# A diagram of more links than this is drawn in the worker of the canvas when its project opens
# (the window answers): its first drawing places every label and line, 0.3 s for 150 links and
# 1.5 s for 400 in a Linux container, two to three times that on Windows (LAG2-01).
def menu_name(name: str) -> str:
    """The name of a block type as an entry of Diagram > Add, beside Unit and EGSE: its first
    letter upper case ("on-board computer" -> "On-board computer"), unless the name mixes the
    case of its first two letters on purpose ("xTCA crate" stays). VIS10-15."""
    if len(name) > 1 and name[1].isupper():
        return name
    return name[:1].upper() + name[1:]


FIRST_BESIDE = 100


class DiagramFileCommands(PortCommands):
    _fill: FillCount | None  # the values to fill in of the harnesses (R157), made when shown
    _fill_shown: str | None = None  # what `fill_text` gave last, while the harnesses were read
    _disk_note: str | None  # what the last save did to the file on disk, said after the step
    beside_once: bool = False  # `load` reads the harnesses beside, also a few (SPD-08)

    def fill_text(self) -> str | None:
        """While the head shows the status of the links, the values still to fill in of the
        harnesses of the folder once they are counted (R157): a plain count that blocks nothing
        (the tooltip says where the list is), and while they are counted how far the count is
        (PERF-04); None: no count to show. While the worker reads the harnesses again after a
        save, the count of before (PR919-02)."""
        if self.views is None and self.reading_harnesses():
            return self._fill_shown
        self._fill_shown = self._fill_now()
        return self._fill_shown

    def _fill_now(self) -> str | None:
        if self.views_error is not None and self.model() is not None:  # said, not hidden (CHK-05)
            name = self.views_error.split(":", 1)[0]
            name = name if name.endswith(".yml") else S.BLK_TO_FILL_A_HARNESS
            return S.BLK_TO_FILL_UNREAD.format(name=name)
        n = self.fill_total() if self.verification is not None else None
        counter = getattr(self, "_fill", None)  # made by `fill_total` once there are views
        if n is None and self.verification is not None and counter and self.views:
            k = counter.counted(self.views)  # not counted yet is not 0 (PERF-04)
            return S.BLK_TO_FILL_COUNTING.format(k=k, n=len(self.views))
        failed = self._fill.failed(self.views or []) if n is not None and self._fill else []
        # the values that only the printed plan can take, counted apart (HF10-03)
        paper = self._fill.on_paper(self.views or []) if n is not None and self._fill else 0
        if not n and not failed and not paper:
            return None
        count = S.BLK_TO_FILL[0 if n == 1 else 1].format(n=n)
        if paper:
            count += " " + S.BLK_TO_FILL_PAPER.format(n=paper)
        if failed:  # a plan that cannot be built is not a 0 (CHK-07)
            count += " " + S.BLK_TO_FILL_FAILED.format(names=", ".join(failed))
        return count

    def _update_head(self) -> None:
        """The head of `EditorBase`; while it shows the count, its tooltip says that the Expected
        values of the sheet Mate are not counted and where they are (CHK-01)."""
        super()._update_head()
        with contextlib.suppress(RuntimeError):  # the head that Qt is taking down
            if self.fill_text():  # the count is shown
                self.counts.setToolTip(self.counts.toolTip() + "\n" + S.SYS_TO_FILL_TIP)
        # the harnesses, plans or counts are in: the objects of a big project leave the passes
        # of Python's cycle collector when the window is quiet (LAG2-05)
        gc_quiet.freeze_soon(len(self.views or ()))

    def _fill_progress(self) -> None:
        """While the values to fill in are counted, only the head line follows how far the count
        is (PERF-04): the whole head (`_update_head`) also greys the commands that have nothing to
        act on, about 0.1 s on a 150-harness project, and the count says how far it is every
        half second (LAG-03)."""
        with contextlib.suppress(RuntimeError):  # the head that Qt is taking down
            head.set_head_line(self, head.head_parts(self))
            more = self.counts.accessibleDescription()  # the rest of the tooltip, as it was
            tip = self.counts.text() + "\n" + more
            self.counts.setToolTip(tip + ("\n" + S.SYS_TO_FILL_TIP if self.fill_text() else ""))

    def _head_line(self) -> None:
        """While the plans are read (LAG-04), only the head line follows, as for the count."""
        self._fill_progress()

    def fill_total(self) -> int | None:
        """The values to fill in of the harnesses read for the status, or None while some are
        still counted in idle time (the head shows the count when the last one is done)."""
        if self.views_error is not None or not self.views:
            return None
        if getattr(self, "_fill", None) is None:
            self._fill = FillCount(self._update_head, self, progress=self._fill_progress)
        assert self._fill is not None
        key = tuple(k for k in self._views_key or () if k[0].startswith("config/"))
        return self._fill.total(self.views, self._project_config, key)

    def refresh_types(self) -> None:
        """The choices that follow the types of the project: an Add entry for each type that is
        not shipped, the shipped ones that are hidden go, the type of a new link, Show."""
        shipped = [t.key for t in self.types.block_types if t.shipped]
        for t in self.types.block_types:
            act = self.actions_.get(f"add_{t.key}")
            if t.shipped and act is not None:
                act.setVisible(not t.hidden)
                act.setIcon(type_icon(self.types, t))
        for act in self.type_actions:
            self.add_menu.removeAction(act)
            act.deleteLater()
        self.type_actions = []
        for t in self.types.offered_block_types():
            if t.key in shipped:
                continue
            act = QAction(S.BLK_ADD_TYPE.format(type=menu_name(t.name)), self)
            act.setObjectName(f"block_action_add_type_{t.key}")
            act.setIcon(type_icon(self.types, t))
            act.triggered.connect(lambda _c=False, k=t.key: self.add_block(k))
            self.type_actions.append(act)
        if self.type_actions:
            self.add_menu.insertActions(self.actions_["add_subsystem"], self.type_actions)
        visible = [self.actions_[f"add_{k}"] for k in shipped if f"add_{k}" in self.actions_]
        self.canvas.ground_actions = [
            *(a for a in visible if a.isVisible()),
            *self.type_actions,
            self.actions_["paste"],
            self.actions_["insert_subsystem"],
            self.actions_["right_angle"],
        ]
        self.fill_link_types()
        self.fill_show_model()

    def show_types(self) -> QDialog | None:
        """Types…: the types of the project (`hds.gui.types_dialog.TypesDialog`). The diagram
        is always saved, so a rename can change its file at once."""
        from hds.gui.types_dialog import TypesDialog

        if self.read_only:
            self.show_message(S.TYPES_READ_ONLY)
            return None
        if self.save_error is not None and not self.save():
            self.show_message(S.TYPES_SAVE_FIRST)
            return None
        dialog = TypesDialog(self.folder, self.types_dir(), self)
        dialog.changed.connect(self.types_changed)
        dialog.changed.connect(self.types_written.emit)
        dialog.show()
        self.types_dialog = dialog
        return dialog

    def types_changed(self) -> None:
        """The types of the project changed (and maybe the diagram file): read both again. When
        the diagram is the same (a colour, a text, a new field, a unit), the undo steps stay:
        each step shows the types of now (HF3-22). When the change rewrote the diagram (a rename
        or a removal that the values follow), the steps go, since they hold the names of
        before, and the status bar says so."""
        try:
            self.types = project_types(self.types_dir())
            diagram = (
                load_blocks(self.path, self.types)
                if self.path.is_file()
                else replace(self.diagram, types=self.types)
            )
        except (OSError, BlocksError) as exc:
            self.show_message(S.BLK_UNREADABLE.format(error=exc))
            return
        self.refresh_types()
        if self.model() is not None:
            self.read_harnesses(force=True)
        diagram = block_edit.placed(diagram)
        same = diagram == replace(self.diagram, types=diagram.types)
        if same or not self.undo_stack.count():
            self._show(diagram, list(self.canvas.selected))
            self.stamp = file_stamp(self.path)
            self.disk_text = dump_blocks(self.diagram)
            self._update_head()
            return
        self._reset(diagram)
        self.show_message(S.BLK_UNDO_CLEARED_TYPES)

    def follow_requirements(self, ids: dict[str, str]) -> bool:
        """Design > Requirements… renamed requirement IDs (`ids`: old -> new) in the diagram
        file too, or took such a rename back. When the file is now the diagram of the editor
        with those IDs and nothing else changed, the editor takes them into what it shows and
        into each undo step, so that Ctrl+Z here still takes back the person's own drawing steps
        (E2E-S-09: the diagram was read again and its undo history went without a word). False
        when the file differs in more (or cannot be read): nothing changed here, and the caller
        reads it again."""
        try:
            disk = block_edit.placed(load_blocks(self.path, self.types))
        except (OSError, BlocksError):
            return False
        mine = renamed_reqs(self.diagram, ids)
        steps = [self.undo_stack.command(i) for i in range(self.undo_stack.count())]
        if disk != replace(mine, types=disk.types) or not all(
            isinstance(s, DiagramStep) for s in steps
        ):
            return False
        for step in steps:
            assert isinstance(step, DiagramStep)
            step.before = renamed_reqs(step.before, ids)
            step.after = renamed_reqs(step.after, ids)
        self._show(mine, list(self.canvas.selected))
        self.stamp = file_stamp(self.path)
        self.disk_text = dump_blocks(self.diagram)
        self._update_head()
        return True

    # ---- the file --------------------------------------------------------------------------
    def _check_writable(self) -> bool:
        """CHK-B01: a `system.blocks.yaml` that is write-protected (chmod 444, the read-only
        attribute of Windows), or a folder that takes no new file, opens read-only with the
        reason in the row above the toolbar. For a write-protected file the row asks whether to
        make it writable (no dead end: one click and the person edits). False: read-only."""
        folder_ok = os.access(self.folder, os.W_OK | os.X_OK)
        if folder_ok and not write_protected(self.path):
            self.protected = None
            return True
        self.read_only = True
        if folder_ok:
            self.protected = S.SYS_PROTECTED.format(name=self.path.name)
        else:
            self.protected = S.SYS_FOLDER_READ_ONLY.format(folder=self.folder)
        self.lock_label.setText(self.protected)
        set_text(self.edit_anyway_button, S.SYS_MAKE_WRITABLE)  # VAL3-11
        tip = S.SYS_MAKE_WRITABLE_TIP.format(name=self.path.name)
        wrapped_tip(self.edit_anyway_button, tip)  # VIS8-13
        self.edit_anyway_button.setVisible(folder_ok)  # a read-only folder: nothing to click
        self.lock_row.setVisible(True)
        return False

    def make_writable(self) -> bool:
        """Make writable (CHK-B01): the write protection of the file goes (the owner's write
        bit, the read-only attribute on Windows), then the diagram is edited here as any other
        (the lock of another Workbench still counts). False: it cannot be changed (another
        owner); the row says why."""
        try:
            mode = os.stat(self.path).st_mode
            os.chmod(self.path, stat.S_IMODE(mode) | stat.S_IWUSR)
        except OSError as exc:
            self.protected = S.SYS_CANNOT_MAKE_WRITABLE.format(error=disk_message(exc, self.path))
            self.lock_label.setText(self.protected)
            self.edit_anyway_button.setVisible(False)
            return False
        if write_protected(self.path):  # this user may not write it all the same
            self.protected = S.SYS_CANNOT_MAKE_WRITABLE.format(
                error=disk_message(PermissionError(errno.EACCES, ""), self.path)
            )
            self.lock_label.setText(self.protected)
            self.edit_anyway_button.setVisible(False)
            return False
        self.protected = None
        self.read_only = False
        self.lock_row.setVisible(False)
        set_text(self.edit_anyway_button, S.SYS_EDIT_ANYWAY)
        wrapped_tip(self.edit_anyway_button, S.SYS_EDIT_ANYWAY_TIP)
        self._take_lock()
        self.show_message(S.SYS_MADE_WRITABLE.format(name=self.path.name))
        self._update_head()
        return True

    def _take_lock(self) -> None:
        lock = FileLock(self.path)
        holder = lock.holder()
        if holder is not None:
            self.read_only = True
            self.holder = holder.describe()
            self.lock_label.setText(S.SYS_LOCKED.format(holder=self.holder))
            self.lock_row.setVisible(True)
            return
        if lock.acquire():
            self.lock = lock

    def edit_anyway(self) -> None:
        """Edit a diagram that another Workbench holds: the changes here are written (the last
        one written wins). On a write-protected file the same button makes it writable
        (`make_writable`, CHK-B01)."""
        if not self.read_only:
            return
        if self.protected is not None:
            self.make_writable()
            return
        self.read_only = False
        self.lock_row.setVisible(False)
        self.show_message(S.SYS_EDITING_ANYWAY)
        self._update_head()

    def load(self) -> None:
        """Read the diagram of the folder (an empty one when there is none yet). Raises
        `BlocksError` and `OSError`. With harnesses in the folder, the lines show their status
        for all models (else the plan)."""
        self.types = project_types(self.types_dir())
        self.refresh_types()
        diagram = (
            load_blocks(self.path, self.types)
            if self.path.is_file()
            else Diagram(types=self.types, lines=NEW_LINES)  # a new diagram: right-angle lines
        )
        has_harnesses = any(self.folder.glob("*.yml"))
        self.show_model.setCurrentIndex(self.show_model.findData(ALL if has_harnesses else None))
        diagram = block_edit.placed(diagram)
        if has_harnesses:
            # a big project shows at once, the status follows (R225); the project of the file
            # the Workbench starts with too (SPD-08: 0.6-1 s right after the window showed)
            self.read_beside(diagram, always=self.beside_once)
        if len(diagram.interfaces) > FIRST_BESIDE:
            self.canvas.slow = True  # the first drawing of a big diagram: in the worker
        self._reset(diagram)
        if self.canvas.drawing_follows():  # the whole drawing, once it is shown
            self.canvas.drawn.connect(self.canvas.fit, Qt.ConnectionType.SingleShotConnection)
        else:
            self.canvas.fit()

    def _reset(self, diagram: Diagram) -> None:
        """Show `diagram` as read from the file: no undo steps (they hold another file)."""
        self._show(diagram, [])
        self.undo_stack.blockSignals(True)
        self.undo_stack.clear()
        self.undo_stack.blockSignals(False)
        self.actions_["undo"].setEnabled(False)
        self.actions_["redo"].setEnabled(False)
        self.stamp = file_stamp(self.path)
        self.disk_text = dump_blocks(diagram)
        self.unreadable = None
        self._update_head()

    def changed_on_disk(self) -> bool:
        """True when the file is not the one that the editor read or wrote last."""
        return file_stamp(self.path) != self.stamp

    def reload(self) -> bool:
        """Read the file again after another program (or Git) changed it. False: it cannot be
        read; the editor keeps what it shows and says why."""
        try:
            self.types = project_types(self.types_dir())
            diagram = load_blocks(self.path, self.types)
        except (OSError, BlocksError) as exc:
            self.stamp = file_stamp(self.path)  # ask once, not at each activation
            # ... but the next save knows: it keeps the file as a copy first (E2E-S-01), and
            # the head does not say "Saved" meanwhile (E2E-S-13)
            self.unreadable = str(exc)
            self.show_message(S.SYS_RELOAD_UNREADABLE.format(error=exc))
            self._update_head()
            return False
        self.refresh_types()
        self.read_harnesses(force=True)
        dropped = drop_waiting(self)  # the diagram that they follow is not written (V645-E-01)
        self._reset(block_edit.placed(diagram))
        kept = S.SYS_RELOADED_NOT_CARRIED.format(files=files_text(dropped)) if dropped else ""
        self.show_message(f"{S.SYS_RELOADED} {kept}".strip())
        return True

    def save(self) -> bool:
        """Write the diagram now (every change is written at once anyway). When another program
        changed the file since this editor read or wrote it, the change made here is put on the
        file first (`take_disk_changes`), so that the other change is not written over."""
        if self.read_only:
            return False
        if (self.changed_on_disk() or self.unreadable is not None) and not (
            self.take_disk_changes()
        ):
            return False
        text = dump_blocks(self.diagram)
        try:  # the comment lines at the top of the file stay (CHK-B04)
            written = atomic_write(
                self.path, blocks_text(self.diagram, self.path), backup=not self._backed_up
            )
        except OSError as exc:
            self.save_error = disk_message(exc, self.path)
            self.show_message(S.BLK_SAVE_FAILED.format(error=self.save_error))
            self._update_head()
            return False
        self._backed_up = self._backed_up or written
        self.save_error = None
        self.unreadable = None
        self.stamp = file_stamp(self.path)
        self.disk_text = text
        write_waiting(self)  # the sidecars follow the diagram, never before it (V645-E-01)
        self._update_head()
        return True

    def show_message(self, text: str) -> None:
        """The status bar; what the last save did to the file on disk (merged a change of
        another program, kept a damaged file as a copy) is said after the message of the step
        that saved, not replaced by it (E2E-S-10)."""
        note = self._disk_note
        if note is not None and text != note:
            self._disk_note = None
            if note not in text:  # a step that names it already (the id of a link)
                text = f"{text} {note}"
        super().show_message(text)

    def _say_disk_note(self, text: str) -> None:
        """Say `text` now, and again with the message of the step that saved (the same event)."""
        self.show_message(text)
        self._disk_note = text
        QTimer.singleShot(0, self, self._forget_disk_note)

    def _forget_disk_note(self) -> None:
        self._disk_note = None

    def keep_unreadable(self, error: object) -> Path | None:
        """Copy the file on disk that cannot be read to `system.blocks.yaml.unreadable-<time>`
        beside it, before the editor writes over it (E2E-S-01: the blocks and links of a
        colleague inside Git conflict markers were gone, and the .bak held the file as opened).
        The copy; None when it could not be made (`save_error` then says why)."""
        stamp = time.strftime("%Y%m%d-%H%M%S")
        copy = self.path.with_name(f"{self.path.name}.unreadable-{stamp}")
        n = 1
        while copy.exists():
            n += 1
            copy = self.path.with_name(f"{self.path.name}.unreadable-{stamp}-{n}")
        try:
            shutil.copy2(self.path, copy)
        except OSError as exc:
            self.save_error = S.SYS_UNREADABLE_NOT_KEPT.format(
                name=self.path.name, error=error, why=disk_message(exc, copy)
            )
            self.show_message(S.BLK_SAVE_FAILED.format(error=self.save_error))
            self._update_head()
            return None
        self._say_disk_note(
            S.SYS_UNREADABLE_KEPT.format(name=self.path.name, error=error, copy=copy.name)
        )
        return copy

    def take_disk_changes(self) -> bool:
        """The file changed on the disk since this editor read or wrote it last (another
        Workbench after *Edit anyway*, `blocks rename`, a sync tool): put the changes made here
        on the file as it is now (`hds.block_edit.merged`), show that diagram and start the undo
        history again, since its steps hold diagrams without the other change (R175, CHKF-11:
        a save wrote over it, and the blocks of the other person were gone without a word).
        False when both changed one item in different ways, or when the merged diagram would
        have an error that neither side has (a link to a block that the other program renamed,
        E2E-S-10): nothing is written, the change made here stays in the editor as not saved,
        and the status bar says so. A file that cannot be read now is kept as a copy beside it
        first (`keep_unreadable`, E2E-S-01); False when that copy cannot be made."""
        try:
            disk = load_blocks(self.path, self.types)
        except FileNotFoundError:
            return True  # gone: written anew
        except (OSError, BlocksError) as exc:
            return self.keep_unreadable(self.unreadable or exc) is not None
        self.unreadable = None
        theirs = dump_blocks(block_edit.placed(disk))  # as the editor reads it (`reload`)
        if self.disk_text is None or theirs == self.disk_text:  # only its layout changed
            return True
        try:
            data = block_edit.merged(self.disk_text, dump_blocks(self.diagram), theirs)
            diagram = block_edit.placed(replace(Diagram.from_dict(data), types=self.types))
        except (block_edit.MergeConflict, BlocksError, ValueError) as exc:
            error: str | None = S.SYS_NEWER_ON_DISK.format(item=exc)
        else:
            broken = new_errors(diagram, self.diagram, disk)  # (a problem ends with a stop)
            error = (
                S.SYS_MERGE_BROKEN.format(problem=broken[0].text().rstrip(".")) if broken else None
            )
        if error is not None:
            self.save_error = error
            # said with the message of the step that saved, not replaced by it (E2E-S-10)
            self._say_disk_note(S.BLK_SAVE_FAILED.format(error=error))
            self._update_head()
            return False
        selected = list(self.canvas.selected)
        self.undo_stack.blockSignals(True)
        self.undo_stack.clear()
        self.undo_stack.blockSignals(False)
        self.actions_["undo"].setEnabled(False)
        self.actions_["redo"].setEnabled(False)
        self._show(diagram, selected)
        self._say_disk_note(S.SYS_MERGED)
        return True

    def close_editor(self) -> None:
        """The System tab shows another folder or the Workbench closes: the lock goes."""
        if self.check_dialog is not None:
            self.check_dialog.close()
        if self.types_dialog is not None:
            self.types_dialog.close()
        self.end_nudge()  # a run of arrow keys still open is written (R86)
        self.undo_stack.blockSignals(True)
        if self.lock is not None:
            self.lock.release()
            self.lock = None

    def end_nudge(self) -> None:
        """The end of a run of arrow keys (R86): the diagram is written now, once."""
        if self._nudge_step is None:
            return
        self.forget_nudge()
        with contextlib.suppress(RuntimeError):  # the tab is being taken down
            if not self.read_only and (
                self.save_error is not None or dump_blocks(self.diagram) != self.disk_text
            ):
                self.save()

    def _stack_changed(self) -> None:
        """An edit, an undo or a redo: written at once (no Save, nothing to lose). A diagram
        that is the one read or written last is not written again: a step that changed nothing,
        and the undo stack that empties itself when Qt deletes an editor that was not closed (a
        write then could undo the change of another Workbench, and made a .bak of nothing). The
        first arrow key of a run is written when the run ends (`end_nudge`, R86); any other
        change ends the run and writes it with itself (an Undo of the run: nothing to write)."""
        if self._nudge_pushing:
            self._update_head()
            return
        self.forget_nudge()
        # the undo stack also sends its signals while Qt takes the tab down (its children are
        # gone by then): nothing to write any more
        with contextlib.suppress(RuntimeError):
            need = self.save_error is not None or dump_blocks(self.diagram) != self.disk_text
            wrote = not self.read_only and need and self.save()
            if not need and not self.read_only:
                write_waiting(self)  # a step that changes sidecars only (Tie by id)
            if not wrote:  # (a written diagram has its head refreshed by `save` already)
                self._update_head()

    # ---- the state of the file and of the harnesses on the disk (moved from EditorBase by R172)
    def types_dir(self) -> Path:
        """The config folder of the project, where config/types.json is."""
        return self.config_folder() or (self.folder / "config")

    def is_modified(self) -> bool:
        """True when the last change could not be written."""
        return self.save_error is not None

    def harnesses_on_disk_changed(self) -> bool:
        """True when the files of the folder are not the ones of the status shown: changed on
        the disk, or read since by a side reader without a new status (CHKI-01)."""
        return self._harness_key() != self._views_key or self._views_key != self._shown_key

    # ---- the pictures: Export picture…, Copy as picture (moved from EditorActions by R183) -------
    def export_picture(
        self,
        path: str | Path | None = None,
        paper: str = DEFAULT_PAPER,
        highlighted: bool | None = None,
    ) -> Path | None:
        """Write the drawing: SVG, PNG or a PDF page (`paper` A3 or A4, the filter chosen in the
        file dialog) with the title line of the project. With a highlight on, the person chooses
        first: the highlighted picture (the rest faint, the highlight named under the title and
        in the file name offered) or the whole diagram (R140); `highlighted` gives the choice
        (None: ask, when no `path` is given; a given `path` alone writes the whole diagram, as
        before)."""
        if (n := self._errors()) > 0:
            self.show_message(S.BLK_EXPORT_ERRORS.format(n=n))
            return None
        faint = self.highlight_faint()
        if faint is not None and highlighted is None and path is None:
            highlighted = self.ask_highlighted_picture(faint.name, empty=not faint.keys)
            if highlighted is None:
                return None
        if not highlighted:
            faint = None
        marks = self._highlight_marks(faint)
        if path is None:
            title, start = S.BLK_EXPORT_TITLE, f"{STEM}.svg"
            if faint is not None:
                title = S.BLK_EXPORT_HIGHLIGHT_TITLE.format(what=faint.name)
                start = f"{STEM}.{self.highlight_file_part()}.svg"
            chosen = self._picture_file(title, start)
            if chosen is None:
                return None
            path, paper = chosen
        return self._write_picture(Path(path), None, paper, marks, faint)

    def highlight_file_part(self) -> str:
        """The part of the file name offered for a picture of the highlight on:
        `highlight-power`, `highlight-not-built-FM` (as `blocks export --highlight`)."""
        hl = self.highlight
        if hl is None:
            return ""
        return highlight_slug(hl, (self.model() or None) if hl.kind == NOT_BUILT else None)

    def ask_highlighted_picture(self, what: str, empty: bool = False) -> bool | None:
        """Export picture… with a highlight on (R140): True for the highlighted picture (the
        default button, as the canvas shows it), False for the whole diagram, None for
        Cancel. `empty`: the highlight holds nothing (not built yet with every link built): the
        question says so and the whole diagram is the default, so that Enter does not write a
        faint picture of nothing (A11Y3-16)."""
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(S.BLK_EXPORT_WHICH_TITLE)
        box.setText((S.BLK_EXPORT_WHICH_EMPTY if empty else S.BLK_EXPORT_WHICH).format(what=what))
        lit_one = box.addButton(S.BLK_EXPORT_HIGHLIGHTED, QMessageBox.ButtonRole.AcceptRole)
        whole = box.addButton(S.BLK_EXPORT_WHOLE, QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(whole if empty else lit_one)
        name_controls(box)
        box.exec()
        clicked = box.clickedButton()
        if clicked is lit_one:
            return True
        if clicked is whole:
            return False
        return None

    def export_subsystem_picture(
        self,
        name: str | None = None,
        path: str | Path | None = None,
        paper: str = DEFAULT_PAPER,
        highlighted: bool | None = None,
    ) -> Path | None:
        """Write the picture of one subsystem with its partners (`blocks export --subsystem`):
        the subsystem `name`, else the selected frame, else the one the user picks. With a
        highlight on it asks first, as Export picture… does (HF9-22): the highlighted picture,
        whose row counts what is on the page (HF9-08), or the plain one; `highlighted` gives
        the choice (None: ask, when no `path` is given)."""
        if (n := self._errors()) > 0:
            self.show_message(S.BLK_EXPORT_ERRORS.format(n=n))
            return None
        names = [s.name for s in self.diagram.subsystems]
        if not names:
            self.show_message(S.BLK_NO_SUBSYSTEM)
            return None
        if name is None:
            name = self.selected_subsystem()
        if name is None:
            picked, ok = QInputDialog.getItem(
                self, S.BLK_PICK_SUBSYSTEM_TITLE, S.BLK_PICK_SUBSYSTEM, names, 0, False
            )
            if not ok or not picked:
                return None
            name = picked
        if self.diagram.subsystem(name) is None:
            return None
        faint = self.highlight_faint(name)
        if faint is not None and highlighted is None and path is None:
            highlighted = self.ask_highlighted_picture(faint.name, empty=not faint.keys)
            if highlighted is None:
                return None
        if not highlighted:
            faint = None
        marks = self._highlight_marks(faint)
        if path is None:
            title = S.BLK_EXPORT_SUBSYSTEM_TITLE.format(name=name)
            start = subsystem_stem(name)
            if faint is not None:
                title = S.BLK_EXPORT_HIGHLIGHT_TITLE.format(what=faint.name)
                start += "." + self.highlight_file_part()
            chosen = self._picture_file(title, f"{start}.svg")
            if chosen is None:
                return None
            path, paper = chosen
        return self._write_picture(Path(path), name, paper, marks, faint)

    def export_changes_picture(
        self, rev: str | None = None, path: str | Path | None = None, paper: str = DEFAULT_PAPER
    ) -> Path | None:
        """Write the drawing with the changes since a Git revision marked, for a review board
        (`blocks export --mark-changes`, roadmap R73): the revision `rev`, else that of the
        Changed since… highlight on, else the one the person chooses. Export picture… marks
        the changes only in the highlighted picture of Changed since…"""
        if (n := self._errors()) > 0:
            self.show_message(S.BLK_EXPORT_ERRORS.format(n=n))
            return None
        hl = self.highlight
        if rev is None and hl is not None and hl.kind == CHANGED:
            rev = hl.rev
        if rev is None:
            rev = self.ask_revision(S.BLK_EXPORT_CHANGES_REV_TITLE)
            if rev is None:
                return None
        marks = self.marks_since(rev)
        if marks is None:
            return None
        if path is None:
            title = S.BLK_EXPORT_CHANGES_TITLE.format(rev=rev)
            chosen = self._picture_file(title, f"{STEM}.{changes_slug(rev)}.pdf")
            if chosen is None:
                return None
            path, paper = chosen
        return self._write_picture(Path(path), None, paper, marks)

    def _picture_file(self, title: str, start: str) -> tuple[str, str] | None:
        """The file the user names for a picture, and the sheet of a PDF (the filter chosen:
        A4 only when the A4 filter was chosen). The file type shown at first is the one of the
        suffix of `start` (VIS3-06: a proposed .pdf with the SVG type let a dialog rewrite it).
        A name typed without a known suffix gets the one of the file type chosen (HF7-13: the
        A4 PDF filter and `review_board` wrote an SVG). The dialog asked about the name as
        typed; when the name with its suffix exists, the System tab asks itself (HF8-19, D1:
        `review1` again replaced the review PDF with no word). None: nothing chosen."""
        name, picked = QFileDialog.getSaveFileName(
            self, title, str(self.folder / start), S.BLK_EXPORT_FILTER, picture_filter(start)
        )
        if not name:
            return None
        if Path(name).suffix.lower() not in DRAWING_SUFFIXES:
            name += FILTER_SUFFIXES.get(picked, ".svg")
            if Path(name).exists() and not self.ask_replace_picture(Path(name)):
                self.show_message(S.BLK_PICTURE_NOT_REPLACED.format(name=Path(name).name))
                return None
        sheets = {S.BLK_EXPORT_PDF_A3: "A3", S.BLK_EXPORT_PDF_A4: "A4"}
        return name, sheets.get(picked, DEFAULT_PAPER)

    def ask_replace_picture(self, path: Path) -> bool:
        """HF8-19 (D1): True when the person replaces the picture `path` that no file dialog
        asked about (its suffix was added after the dialog). The default is Cancel."""
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(S.BLK_PICTURE_REPLACE_TITLE)
        box.setText(S.BLK_PICTURE_REPLACE_TEXT.format(name=path.name, folder=path.parent))
        go = box.addButton(S.REPLACE, QMessageBox.ButtonRole.DestructiveRole)
        cancel = box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(cancel)
        name_controls(box)
        box.exec()
        return box.clickedButton() is go

    def picture_status(self) -> dict[str, LinkStatus] | None:
        """The status for an exported or copied picture: as on the canvas, but without the halo
        of the harness that happens to be open in the Workbench. Reviewers read a yellow line as
        flagged, and the picture must not depend on which harness was open (VIS2-05; as
        `blocks export`)."""
        if self.status is None:
            return None
        return {k: replace(v, highlight=False) for k, v in self.status.items()}

    def _write_picture(
        self,
        target: Path,
        subsystem: str | None,
        paper: str,
        marks: ChangeMarks | None = None,
        faint: Faint | None = None,
    ) -> Path | None:
        """Write the drawing (of `subsystem`, None for the whole) to `target`; a name with no
        known suffix becomes an SVG. A PDF gets the title line of the project folder. `marks`:
        the changes to mark (Export picture with changes marked…); None marks nothing. `faint`:
        the highlight to draw (R140); None draws every item as it is."""
        if target.suffix.lower() not in DRAWING_SUFFIXES:
            target = target.with_suffix(".svg")
        try:
            if target.suffix.lower() == ".pdf":
                reads = faint is not None and faint.harnesses  # HF9-05
                heading = page_heading(self.folder, subsystem, harnesses=reads)
                status = self.picture_status()
                page = write_pdf(
                    self.diagram, target, status, subsystem, paper, heading, marks, faint
                )
                self.show_message(
                    S.BLK_WROTE_PDF.format(path=page.path, paper=paper, mm=page.text_mm)
                )
                return page.path
            out = write_drawing(
                self.diagram,
                target,
                self.picture_status(),
                subsystem=subsystem,
                marks=marks,
                faint=faint,
            )
        except OSError as exc:
            self.show_message(S.BLK_SAVE_FAILED.format(error=disk_message(exc, target)))
            return None
        self.show_message(S.BLK_WROTE.format(path=out))
        return out

    def copy_picture(self) -> bool:
        image = QImage.fromData(png(self.diagram, status=self.picture_status()))
        if image.isNull():
            return False
        QGuiApplication.clipboard().setImage(image)
        self.show_message(S.BLK_COPIED_PICTURE)
        return True


def renamed_reqs(diagram: Diagram, ids: dict[str, str]) -> Diagram:
    """`diagram` with each requirement ID of `ids` (old -> new) renamed in the `reqs` of its
    blocks and interfaces, as `hds.project_rename.plan_requirement` renames them in the file: a
    list that holds the new ID already is left as it is."""

    def follow(reqs: tuple[str, ...]) -> tuple[str, ...]:
        for old, new in ids.items():
            if old in reqs and new not in reqs:
                reqs = tuple(new if r == old else r for r in reqs)
        return reqs

    return replace(
        diagram,
        blocks=tuple(replace(b, reqs=follow(b.reqs)) for b in diagram.blocks),
        interfaces=tuple(replace(i, reqs=follow(i.reqs)) for i in diagram.interfaces),
    )
