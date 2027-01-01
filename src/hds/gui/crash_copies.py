# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The autosave copies of the open harness in the window (the crash copies): where the copy of
unsaved work goes, the offer of a copy when its file opens, and the question about it. The
methods of `hds.gui.file_commands.FileCommands` with the same names call these.

- A copy goes next to the file (`DocStore.write_autosave`). When it cannot go there (a read-only
  file, E2E-H-07; a kept copy of other work waits there, E2E-H-01; a disk error), it goes into
  the settings folder, as for a harness without a file name (`hds.gui.untitled`), so that every
  unsaved work has a copy.
- An offered copy that the person keeps for later ("Not now"), or that cannot be read, stays on
  the disk until the person restores or deletes it: no open, close, save or autosave of other
  work removes it (E2E-H-01).
- A copy records the state of the files that it was made from: when the file on disk changed
  after it, the question says so, Not now is its default, and after a Restore the next Save asks
  before it writes over the later changes (E2E-H-02)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from PySide6.QtWidgets import QMessageBox

from hds.files import disk_message
from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.dialogs import MessageBox
from hds.gui.start_card import OPEN_ERRORS
from hds.meta import meta_path_for

if TYPE_CHECKING:
    from PySide6.QtWidgets import QWidget

    from hds.gui.file_commands import FileCommands

RestoreAnswer = Literal["restore", "delete", "keep"]


def _when(seconds: float) -> str:
    return datetime.fromtimestamp(seconds).strftime("%Y-%m-%d %H:%M")


def _stamp(path: Path) -> str:
    return _when(path.stat().st_mtime)


def autosave_now(win: FileCommands) -> bool:
    """Write the autosave copy of work that is not saved: next to the file, else in the settings
    folder (see the module). Returns True when a copy was written."""
    store = win.store
    if store.copy_next_to_file:
        if store.write_autosave(report=False):
            win.untitled.drop()  # the copy next to the file stands for the work
            return True
        if store.is_saved:
            win.untitled.drop()
            return False
        # a disk error next to the file: the copy goes into the settings folder
    elif store.is_saved or not store.has_work:
        win.untitled.drop()
        return False
    try:
        win.untitled.write(store.doc, origin_of(win))
    except OSError as exc:
        win.show_message(S.NO_AUTOSAVE.format(error=disk_message(exc, win.untitled.yml)))
        return False
    return True


def origin_of(win: FileCommands) -> Path | None:
    """The file that the unsaved work of the window belongs to: its file (read-only, or its
    copy waits), else the file that Save offers (a restored copy, an import); None for new
    work (V645-E-04)."""
    return win.store.path or win.save_hint


def ask_restore(parent: QWidget, path: Path, when: str, newer: str = "") -> RestoreAnswer:
    """What to do with the autosave copy of `path` made at `when`. `newer`: the time when the
    file on disk changed after the copy was made ("" when it did not); the question then says
    so, and Not now is the default (E2E-H-02)."""
    box = MessageBox(parent)
    box.setIcon(QMessageBox.Icon.Warning if newer else QMessageBox.Icon.Question)
    box.setWindowTitle(S.AUTOSAVE_TITLE)
    if newer:
        box.setText(S.AUTOSAVE_OLDER_TEXT.format(name=path.name, when=when, newer=newer))
    else:
        box.setText(S.AUTOSAVE_TEXT.format(name=path.name, when=when))
    restore = box.addButton(S.RESTORE, QMessageBox.ButtonRole.AcceptRole)
    delete = box.addButton(S.DELETE_COPY, QMessageBox.ButtonRole.DestructiveRole)
    later = box.addButton(S.NOT_NOW, QMessageBox.ButtonRole.RejectRole)
    if newer:  # Enter out of habit must not take back the later changes
        box.setDefaultButton(later)
    name_controls(box)
    box.exec()
    if box.clickedButton() is restore:
        return "restore"
    return "delete" if box.clickedButton() is delete else "keep"


def file_changed_at(win: FileCommands) -> str:
    """The time when the files of the open harness on disk were written last."""
    path = win.store.path
    assert path is not None
    times = [p.stat().st_mtime for p in (path, meta_path_for(path)) if p.exists()]
    return _when(max(times)) if times else ""


def offer_autosave(win: FileCommands) -> bool:
    """Offer the autosave copy of the open file. True when it was restored."""
    store = win.store
    path, files = store.path, store.autosave_files()
    if path is None or files is None:
        return False
    try:
        doc = store.read_autosave()
    except OPEN_ERRORS as exc:
        store.keep_autosave()  # the only copy of that work: not removed (E2E-H-01)
        win.show_message(S.AUTOSAVE_UNREADABLE.format(name=files[0].name, error=exc))
        return False
    if doc is None:
        return False
    when = _stamp(files[0])
    older = store.autosave_is_older()
    if older:
        answer = win.ask_restore(path, when, file_changed_at(win) or when)
    else:
        answer = win.ask_restore(path, when)
    if answer == "restore":
        store.restore(doc, older=older)
        text = S.RESTORED_OLDER if older else S.RESTORED
        win.show_message(text.format(name=path.name))
        return True
    if answer == "delete":
        store.delete_autosave()
        win.show_message(S.DELETED_AUTOSAVE.format(name=path.name))
    else:
        store.keep_autosave()
        win.show_message(S.KEPT_AUTOSAVE.format(name=path.name))
    return False
