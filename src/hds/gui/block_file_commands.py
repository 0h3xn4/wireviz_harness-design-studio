# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The file of the block diagram: the lock of another Workbench and Edit anyway, read, read
again after a change on disk, every change written at once (the first write keeps the file as
opened in `system.blocks.yaml.bak`), close; the types of the project (`config/types.json`)
with Types…; and the count of the values still to fill in of the harnesses in the head (R157,
`hds.gui.fill_count`) (a layer of `hds.gui.block_editor.BlockEditor`, see
`hds.gui.block_editor_base`)."""

from __future__ import annotations

import contextlib
import errno
import os
import stat
from dataclasses import replace
from pathlib import Path

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QDialog

from hds import block_edit
from hds.blocks import (
    NEW_LINES,
    BlocksError,
    Diagram,
    blocks_text,
    dump_blocks,
    load_blocks,
    project_types,
)
from hds.files import FileLock, atomic_write, disk_message, write_protected
from hds.gui import strings as S
from hds.gui.block_editor_base import ALL, file_stamp
from hds.gui.block_port_commands import PortCommands
from hds.gui.block_properties import type_icon
from hds.gui.fill_count import FillCount


class DiagramFileCommands(PortCommands):
    _fill: FillCount | None  # the values to fill in of the harnesses (R157), made when shown

    def head_text(self) -> str:
        """The head of `EditorBase`, and while it shows the status of the links, the values
        still to fill in of the harnesses of the folder once they are counted (R157): a plain
        count that blocks nothing, with where the list is."""
        text = super().head_text()
        if self.views_error is not None and self.model() is not None:  # said, not hidden (CHK-05)
            name = self.views_error.split(":", 1)[0]
            name = name if name.endswith(".yml") else S.BLK_TO_FILL_A_HARNESS
            return f"{text} · {S.BLK_TO_FILL_UNREAD.format(name=name)}"
        n = self.fill_total() if self.verification is not None else None
        failed = self._fill.failed(self.views or []) if n is not None and self._fill else []
        if not n and not failed:
            return text
        count = S.BLK_TO_FILL[0 if n == 1 else 1].format(n=n)
        if failed:  # a plan that cannot be built is not a 0 (CHK-07)
            count += " " + S.BLK_TO_FILL_FAILED.format(names=", ".join(failed))
        return f"{text} · {count}"

    def _update_head(self) -> None:
        """The head of `EditorBase`; while it shows the count, its tooltip says that the Expected
        values of the sheet Mate are not counted and where they are (CHK-01)."""
        super()._update_head()
        with contextlib.suppress(RuntimeError):  # the head that Qt is taking down
            if self.counts.text() != super().head_text():  # the count is shown
                self.counts.setToolTip(self.counts.toolTip() + "\n" + S.SYS_TO_FILL_TIP)

    def fill_total(self) -> int | None:
        """The values to fill in of the harnesses read for the status, or None while some are
        still counted in idle time (the head shows the count when the last one is done)."""
        if self.views_error is not None or not self.views:
            return None
        if getattr(self, "_fill", None) is None:
            self._fill = FillCount(self._update_head, self)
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
            act = QAction(S.BLK_ADD_TYPE.format(type=t.name), self)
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
        self.edit_anyway_button.setText(S.SYS_MAKE_WRITABLE)
        self.edit_anyway_button.setToolTip(S.SYS_MAKE_WRITABLE_TIP.format(name=self.path.name))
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
        self.edit_anyway_button.setText(S.SYS_EDIT_ANYWAY)
        self.edit_anyway_button.setToolTip(S.SYS_EDIT_ANYWAY_TIP)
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
        self._reset(block_edit.placed(diagram))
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
            self.show_message(S.BLK_UNREADABLE.format(error=exc))
            return False
        self.refresh_types()
        self.read_harnesses(force=True)
        self._reset(block_edit.placed(diagram))
        self.show_message(S.SYS_RELOADED)
        return True

    def save(self) -> bool:
        """Write the diagram now (every change is written at once anyway). When another program
        changed the file since this editor read or wrote it, the change made here is put on the
        file first (`take_disk_changes`), so that the other change is not written over."""
        if self.read_only:
            return False
        if self.changed_on_disk() and not self.take_disk_changes():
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
        self.stamp = file_stamp(self.path)
        self.disk_text = text
        self._update_head()
        return True

    def take_disk_changes(self) -> bool:
        """The file changed on the disk since this editor read or wrote it last (another
        Workbench after *Edit anyway*, `blocks rename`, a sync tool): put the changes made here
        on the file as it is now (`hds.block_edit.merged`), show that diagram and start the undo
        history again, since its steps hold diagrams without the other change (R175, CHKF-11:
        a save wrote over it, and the blocks of the other person were gone without a word).
        False when both changed one item in different ways: nothing is written, the change
        made here stays in the editor as not saved, and the status bar says so. A file that
        cannot be read now is written over as before (it keeps its .bak)."""
        try:
            disk = load_blocks(self.path, self.types)
        except (OSError, BlocksError):
            return True
        theirs = dump_blocks(block_edit.placed(disk))  # as the editor reads it (`reload`)
        if self.disk_text is None or theirs == self.disk_text:  # only its layout changed
            return True
        try:
            data = block_edit.merged(self.disk_text, dump_blocks(self.diagram), theirs)
            diagram = block_edit.placed(replace(Diagram.from_dict(data), types=self.types))
        except (block_edit.MergeConflict, BlocksError, ValueError) as exc:
            self.save_error = S.SYS_NEWER_ON_DISK.format(item=exc)
            self.show_message(S.BLK_SAVE_FAILED.format(error=self.save_error))
            self._update_head()
            return False
        selected = list(self.canvas.selected)
        self.undo_stack.blockSignals(True)
        self.undo_stack.clear()
        self.undo_stack.blockSignals(False)
        self.actions_["undo"].setEnabled(False)
        self.actions_["redo"].setEnabled(False)
        self._show(diagram, selected)
        self.show_message(S.SYS_MERGED)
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
            if not self.read_only and (
                self.save_error is not None or dump_blocks(self.diagram) != self.disk_text
            ):
                self.save()
            self._update_head()

    # ---- the state of the file and of the harnesses on the disk (moved from EditorBase by R172)
    def types_dir(self) -> Path:
        """The config folder of the project, where config/types.json is."""
        return self.config_folder() or (self.folder / "config")

    def is_modified(self) -> bool:
        """True when the last change could not be written."""
        return self.save_error is not None

    def harnesses_on_disk_changed(self) -> bool:
        return self._harness_key() != self._views_key
