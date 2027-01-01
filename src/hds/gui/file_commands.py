# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The file commands of the main window: New, Open, Open recent, Save, Save As, Close, the
lock files, the change on disk, the autosave copies and the copies of untitled work, the config
folder of the open harness and its parts (a layer of `hds.gui.main_window.MainWindow`, see
`hds.gui.window_base`)."""

from __future__ import annotations

import contextlib
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemDelegate,
    QAbstractItemView,
    QApplication,
    QFileDialog,
    QListWidgetItem,
    QMessageBox,
)

from hds import project_rename
from hds.adapter import HarnessError, ToolFormatError, config_for
from hds.block_harness import (
    FIRST_HARNESS_NAME,
    folder_kinds,
    name_series,
    next_harness_name,
    taken_names,
)
from hds.block_tie import KEY as TIE_KEY
from hds.blocks import FILE_NAME as BLOCKS_FILE
from hds.config import (
    ConfigError,
    label_format,
    label_not_connected,
    label_open_roles,
    pin_table_words,
    project_types,
    reviewed_parts,
    role_map,
)
from hds.file_names import windows_unfit_message
from hds.files import (
    DeviceNameError,
    FileLock,
    LockInfo,
    check_new_file,
    disk_message,
    same_file,
)
from hds.gui import crash_copies, tool_import_gui, untitled, window_base
from hds.gui import strings as S
from hds.gui.a11y import name_controls, plural, status_hushed
from hds.gui.add_connector_dialog import AddConnectorDialog
from hds.gui.carry_dialog import ask_carry, files_text
from hds.gui.dialogs import MessageBox
from hds.gui.edit_dialogs import ConnectPinsDialog, NewHarnessDialog
from hds.gui.harness_canvas_items import LabelRule
from hds.gui.icons import icon
from hds.gui.inspector_fields import set_connector_meta, set_harness_meta
from hds.gui.pin_table import built_in_words
from hds.gui.start_card import OPEN_ERRORS, recent_name, recent_text
from hds.gui.window_base import WindowBase
from hds.gui.yaml_words_note import ask_quote_words
from hds.meta import MetaError, meta_path_for
from hds.newer_files import says_newer
from hds.signal_names import BUILT_IN, Naming, naming_of
from hds.vocabulary import SHIPPED, Types
from hds.yaml_writer import DocError, HarnessDoc

if TYPE_CHECKING:
    from hds.gui.commands import DocStore

FILE_FILTER = S.FILE_FILTER

OPEN_FILTER = S.OPEN_FILTER  # File > Open: a harness or the block diagram of a project

Answer = Literal["save", "discard", "cancel"]

RestoreAnswer = crash_copies.RestoreAnswer


class FileCommands(WindowBase):
    if TYPE_CHECKING:  # ProjectCommands (above) opens the project of a system.blocks.yaml

        def open_project(self, folder: str | Path | None = None) -> bool: ...

    def _update_recent(self) -> None:
        files = self.recent.files()
        pinned = self.recent.pinned()
        self.start_card.set_recent(files, pinned)
        menu = self.recent_menu
        menu.clear()
        for i, f in enumerate(files, start=1):
            act = menu.addAction(recent_text(f, i))
            if f in pinned:
                act.setIcon(icon("pin"))
            act.setToolTip(str(f))
            act.triggered.connect(lambda _c=False, p=f: self.open_recent(p))
        if not files:
            none = menu.addAction(S.NO_RECENT)
            none.setEnabled(False)
        menu.addSeparator()
        clear = menu.addAction(S.CLEAR_LIST_KEEP_PINS if pinned else S.CLEAR_LIST)
        clear.setObjectName("action_clear_recent")
        clear.setEnabled(len(files) > len(pinned))
        clear.triggered.connect(lambda _c=False: self.recent.clear())

    def pin_recent(self, path: Path, on: bool = True) -> None:
        """Pin a file of the recent list to its top (`on` False: unpin it)."""
        self.recent.pin(path, on)
        text = S.PINNED_FILE if on else S.UNPINNED_FILE
        self.show_message(text.format(name=recent_name(path)))

    def remove_recent(self, path: Path) -> None:
        """Take a file off the recent list (the file stays on the disk)."""
        self.recent.remove(path)
        self.show_message(S.REMOVED_FILE.format(name=recent_name(path)))

    def _open_recent_item(self, item: QListWidgetItem) -> None:
        self.open_recent(Path(str(item.data(Qt.ItemDataRole.UserRole))))

    def open_recent(self, path: Path) -> bool:
        """Open a file of the recent list; a file that is gone is taken off the list (a pinned
        one stays: its drive may only be away)."""
        if not path.is_file():
            if path in self.recent.pinned():
                self.show_message(S.RECENT_PINNED_GONE.format(name=recent_name(path)))
                return False
            self.recent.remove(path)
            self.show_message(S.NO_LONGER_ON_DISK_LIST.format(name=path.name))
            return False
        return self.open_file(path)

    def commit_edits(self) -> str | None:
        """Take the value that is still being typed (in the Inspector or in a table cell), as
        Enter would. Returns the message when it is refused, else None."""
        errors: list[str] = []

        def failed(text: str) -> None:
            errors.append(text)

        self.store.failed.connect(failed)
        try:
            focus = QApplication.focusWidget()
            view = focus.parentWidget() if focus is not None else None
            while view is not None and not isinstance(view, QAbstractItemView):
                view = view.parentWidget()
            if (
                focus is not None
                and view is not None
                and view.state() == QAbstractItemView.State.EditingState
            ):
                view.commitData(focus)
                view.closeEditor(focus, QAbstractItemDelegate.EndEditHint.NoHint)
            self.inspector.commit_pending()
        finally:
            self.store.failed.disconnect(failed)
        return errors[0] if errors else None

    def _step_done(self, _index: int) -> None:
        with contextlib.suppress(RuntimeError):  # the stack that Qt is taking down
            self._start_autosave()

    def _start_autosave(self) -> None:
        if not self.autosave_timer.isActive() and (
            self.store.path is not None or self.store.has_work
        ):
            self.autosave_timer.start()

    def autosave_now(self) -> bool:
        """Write the autosave copy of work that is not saved: next to the file, or, for a
        harness without a file name, a read-only file or a file whose kept copy waits, in the
        settings folder (`hds.gui.untitled`, D16, E2E-H-07). True when a copy was written."""
        return crash_copies.autosave_now(self)

    def _update_kept(self) -> list[untitled.Kept]:
        copies = untitled.kept_copies()
        self.start_card.set_kept(copies)
        return copies

    def restore_untitled(self) -> bool:
        """Restore the newest kept copy of unsaved work as a harness without a file name (not
        saved), after the question about unsaved work. The copy becomes the copy of this
        window. True when it was restored."""
        copies = untitled.kept_copies()
        if not copies:
            self.show_message(S.NO_KEPT_COPY)
            self._update_kept()
            return False
        kept = copies[0]
        try:
            doc = kept.load()
        except OPEN_ERRORS as exc:
            self.show_error(S.KEPT_UNREADABLE.format(name=kept.copies[0].name, error=exc))
            return False
        if not self.confirm_discard():
            return False
        # the file of the work, when it had one: Save offers it, with the config of its folder
        self.open_new_document(doc, S.UNDO_RESTORE_KEPT, kept.origin)  # (V645-E-04)
        self.autosave_now()  # this window keeps it now
        kept.remove()
        self._update_kept()
        origin = kept.origin
        self.show_message(
            S.RESTORED_KEPT_FROM.format(name=origin.name, folder=origin.parent)
            if origin is not None
            else S.RESTORED_KEPT
        )
        return True

    def ask_delete_kept(self, kept: untitled.Kept) -> bool:
        """True when the person deletes the kept copy `kept` (Cancel is the default): it is
        the only copy of that work, and a delete has no undo (UX-FILES-05)."""
        try:
            what = S.KEPT_WHAT.format(n=len(kept.load().connectors))
        except OPEN_ERRORS:
            what = kept.copies[0].name
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(S.DELETE_KEPT_TITLE)
        when = kept.when.strftime("%Y-%m-%d %H:%M")
        box.setText(S.DELETE_KEPT_TEXT.format(when=when, what=what))
        go = box.addButton(S.DELETE_KEPT, QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        name_controls(box)
        box.exec()
        return box.clickedButton() is go

    def delete_untitled(self) -> bool:
        """Delete the newest kept copy of unsaved work, after a question. True when one was
        deleted."""
        copies = untitled.kept_copies()
        if copies and not self.ask_delete_kept(copies[0]):
            return False
        if copies:
            copies[0].remove()
            self.show_message(S.DELETED_KEPT)
        self._update_kept()
        return bool(copies)

    # ---- files ------------------------------------------------------------------------------
    def ask_unsaved(self) -> Answer:
        """Ask once what to do with unsaved changes."""
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(S.UNSAVED_TITLE)
        text = S.UNSAVED_TEXT.format(name=self.store.title().rstrip(" *"))
        box.setText(f"{session_end_lead()} {text}" if self.session_ending else text)
        steps = self._unsaved_renames()
        if steps:  # Discard would leave a chain with two names (CHKG-02)
            box.setInformativeText("\n".join(S.SIGREN_UNSAVED_NOTE.format(step=t) for t in steps))
        box.setStandardButtons(
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel
        )
        box.setDefaultButton(QMessageBox.StandardButton.Save)
        name_controls(box)
        answer = box.exec()
        if answer == QMessageBox.StandardButton.Save:
            return "save"
        if answer == QMessageBox.StandardButton.Discard:
            return "discard"
        return "cancel"

    def _unsaved_renames(self) -> list[str]:
        """The undo steps not saved yet that renamed a signal in the open harness only, while
        Rename signal wrote the other harnesses (CHKG-02)."""
        stack = self.store.undo_stack
        clean, now = stack.cleanIndex(), stack.index()
        if clean > now:  # steps undone since the save: Discard keeps the saved, renamed file
            return []
        head = S.SIGREN_UNDO_ONLY.split("{old}", 1)[0]
        texts = [stack.text(i) for i in range(max(clean, 0), now)]
        return [t for t in texts if t.startswith(head) and " only (" in t]

    def ask_waiting_rows(self, n: int) -> bool:
        """True when the person discards the pasted rows that wait in the Wires tab."""
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(S.WAITING_TITLE)
        box.setText(S.WAITING_TEXT.format(n=n))
        go = box.addButton(S.DISCARD_ROWS, QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        name_controls(box)
        box.exec()
        return box.clickedButton() is go

    def ask_drop_refused(self, lines: list[str]) -> bool:
        """True when the person discards the texts that the Inspector did not take (`lines`:
        the field, the value that the file keeps, the typed text); Cancel (Esc) keeps them in
        their fields, as the Config window keeps a typed value (HF9-13)."""
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(S.REFUSED_KEPT_TITLE)
        box.setText(S.REFUSED_KEPT_TEXT.format(lines="\n".join(lines)))
        drop = box.addButton(S.CONFIG_TYPED_DISCARD, QMessageBox.ButtonRole.DestructiveRole)
        cancel = box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(cancel)
        box.setEscapeButton(cancel)
        name_controls(box)
        box.exec()
        return box.clickedButton() is drop

    def confirm_discard(self) -> bool:
        """True when the work can go: it is saved, saved now, or the person discards it. A value
        still being typed (in the Inspector or in a table cell, no Enter yet) is taken first, as
        Save takes it, so it counts as unsaved work; a value that is refused says why and the
        work stays (HF3-03); once that was said, a refused text that its field still holds is
        asked about each time (HF9-13). Pasted wire rows that wait (not in the harness) are asked
        about next."""
        self.close_error()  # not left open over the close question (A11Y3-04)
        with status_hushed():  # a refusal is said once, by the error box (A11Y3-04)
            error = self.commit_edits()
        if error is not None:
            self.show_error(S.NOT_CLOSED_EDIT.format(error=error))
            return False
        held = self.inspector.held_refusals()  # said once: from now on asked each time (HF9-13)
        if held and not self.ask_drop_refused(held):
            return False
        waiting = self.wires.waiting_rows()
        if waiting and not self.ask_waiting_rows(waiting):
            self.tabs.setCurrentWidget(self.wires)
            return False
        if not self.store.is_saved:
            answer = self.ask_unsaved()
            if answer == "save":
                if not self.save():
                    return False
            elif answer != "discard":
                return False
        if waiting:
            self.wires.clear_waiting()
        return True

    def ask_new(self) -> NewHarnessDialog:
        """The dialog of File > New: the kind of the new harness, then "Create"."""
        dialog = self._dialog(
            "new", lambda: NewHarnessDialog(self.new_file, self, kinds=lambda: self.types)
        )
        assert isinstance(dialog, NewHarnessDialog)
        return dialog

    def new_file(self, kind: str | None = None) -> bool:
        """An empty harness of the kind `kind` (sidecar `harness.kind`; None: not set), after
        the question about unsaved work."""
        if not self.confirm_discard():
            return False
        self.store.new(kind)
        # The project on the System tab is the folder of the new harness, with its config and
        # library (HF4-19; it is no other harness, D7). With none, no config of another one.
        project = self.system.folder
        self.new_folder = project
        self.save_hint = None
        self.untitled.drop()  # the work before was saved or discarded
        self._hold(None)
        if project is None:
            self.set_config_dir(None)
        else:
            self.set_config_dir(self.config_next_to(project / S.DEFAULT_FILE_NAME))
        text = S.NEW_HARNESS_KIND.format(kind=kind) if kind else S.NEW_HARNESS
        if project is not None:
            text += S.NEW_HARNESS_IN_PROJECT.format(folder=project.name or project)
        self.show_message(text)
        return True

    def close_harness(self) -> bool:
        """File > Close: after the question about unsaved work, close the harness and show the
        start card (the home screen)."""
        name = self.store.title().rstrip(" *")
        if self.store.is_empty and self.store.path is None:
            self.tabs.setCurrentWidget(self.harness_page)
            self.start_card.focus_first()
            return True
        if not self.confirm_discard():
            return False
        self.store.new(None)
        self.new_folder = None
        self.save_hint = None
        self.untitled.drop()  # the work before was saved or discarded
        self._hold(None)
        self.set_config_dir(None)
        self.tabs.setCurrentWidget(self.harness_page)
        self.start_card.focus_first()
        self.show_message(S.CLOSED_HARNESS.format(name=name))
        return True

    def open_new_document(self, doc: HarnessDoc, what: str, suggest: Path | None = None) -> None:
        """`doc` as a new harness that is not saved (an import): the person saves it. Ask about
        unsaved work first (`confirm_discard`). `suggest` is the file that Save As offers. The
        config folder is the one next to `suggest`, else none: never that of the harness open
        before (D7, HF2-07)."""
        self.store.new_from(doc, what)
        self.save_hint = suggest
        self.set_config_dir(self.config_next_to(suggest) if suggest is not None else None)
        self._hold(None)
        self.tabs.setCurrentWidget(self.harness_page)
        self.canvas.fit()

    def proposed_name(self) -> str:
        """The file name that Save offers a new harness: the next free number of the series of
        the harnesses of its kind in the folder, of all of them when none has the kind (W108
        after the Flatsat harnesses W101 to W107), as New harnesses… names them (HF5-19,
        DOCS-66); `W001.yml` for a harness of a project whose folder has no harness yet, the
        first of a series (V645-B-04), else `harness.yml`."""
        folder = self.start_folder()
        names = folder_kinds(folder)
        blank = not names and self.store.path is None and folder == self.new_folder
        if blank and FIRST_HARNESS_NAME.lower() not in taken_names(folder):
            return f"{FIRST_HARNESS_NAME}.yml"
        if name_series(list(names)) is None:
            return S.DEFAULT_FILE_NAME
        kind = self.store.doc.meta.harness.kind
        return next_harness_name(names, kind, taken_names(folder)) + ".yml"

    def start_folder(self) -> Path:
        """Where the Open and Save dialogs start: the folder of the open harness, of the links
        of a new one, of the newest recent file that is still there, else Documents. Never the
        working folder of the process (UX-FILES-06)."""
        if self.store.path is not None:
            return self.store.path.parent
        if self.new_folder is not None:
            return self.new_folder
        for f in self.recent.files():
            if f.parent.is_dir():
                return f.parent
        return window_base.documents_folder()

    def open_file(self, path: str | Path | None = None, confirmed: bool = False) -> bool:
        """Open the harness `path` (None: the person chooses a file). A `system.blocks.yaml`
        opens the block diagram editor of its folder instead; the open harness stays.
        `confirmed`: the question about unsaved work was asked already."""
        if path is None:
            start = str(self.start_folder())
            chosen, _ = QFileDialog.getOpenFileName(self, S.OPEN_TITLE, start, OPEN_FILTER)
            if not chosen:
                return False
            path = chosen
        p = Path(path)
        if p.name == BLOCKS_FILE:
            return self.open_project(p.parent)
        if not confirmed and not self.confirm_discard():
            return False
        lock = self._free_lock(p)
        if lock is False:
            return False
        # the canvas draws the file once, with the labels of its own config folder (R100)
        self.canvas.hold()
        try:
            try:
                self.store.open(p)
            except ToolFormatError:  # a harness of the tool format: import it (nothing changes)
                self.canvas.release()
                return tool_import_gui.open_tool_harness(self, p)
            except OSError as exc:
                error = disk_message(exc, p, writing=False)
                self.show_error(S.CANNOT_OPEN.format(name=p.name, error=error))
                return False
            except OPEN_ERRORS as exc:
                self.show_error(S.CANNOT_OPEN.format(name=p.name, error=exc))
                return False
            self._hold(lock if not self.store.read_only else None)
            self.save_hint = None
            self.untitled.drop()
            self.recent.add(p)
            self.set_config_dir(self.config_next_to(p))  # D7: never another harness's folder
        finally:
            self.canvas.release()
        self.tabs.setCurrentWidget(self.harness_page)
        self.canvas.fit()
        if self.store.read_only:
            opened = S.OPENED_READ_ONLY.format(name=p.name)
        else:
            opened = S.OPENED.format(name=p.name)
        has_blocks = S.HAS_BLOCKS if self.system.has_diagram else ""
        # a config that cannot be read is named here: Opened replaced the message (V645-R-06)
        problem = f"{self.config_problem} " if self.config_problem else ""
        self.show_message(f"{opened} {self.config_text()}. {problem}{has_blocks}")
        if not self.offer_autosave():
            self.offer_quotes()
        return True

    def offer_quotes(self) -> bool:
        """Offer to quote the words of the open files that YAML reads as something else (R167):
        Quote them writes the files with those words in quotes as one undo step; Not now leaves
        them (Check lists them). True when they were quoted."""
        words, path = self.store.yaml_words, self.store.path
        if not words or path is None or not self.store.is_saved:
            return False
        if not ask_quote_words(self, path.name, words, self.store.read_only):
            return False
        try:
            n = self.store.quote_words()
        except OPEN_ERRORS as exc:
            self.show_error(S.QUOTE_FAILED.format(error=exc))
            return False
        self.show_message(S.QUOTED.format(words=plural(n, "word"), name=path.name))
        return True

    # ---- lock, change on disk, autosave -----------------------------------------------------
    def _free_lock(self, path: Path) -> FileLock | None | Literal[False]:
        """A new lock for `path` when no other Workbench holds it, or when the person opens it
        anyway; False when the person cancels; None without lock files."""
        if not window_base.LOCK_FILES:
            return None
        if self.lock is not None and same_file(self.lock.path, path):
            return self.lock  # also by another spelling of the path (E2E-H-13)
        lock = FileLock(path)
        holder = lock.holder()
        if holder is not None and not self.ask_locked(path, holder):
            self.show_message(S.OPEN_ELSEWHERE.format(name=path.name))
            return False
        return lock

    def _hold(self, lock: FileLock | None) -> None:
        """Release the lock of the file before and hold `lock`."""
        if self.lock is not None and self.lock is not lock:
            self.lock.release()
        self.lock = lock
        if lock is not None:
            lock.acquire()

    def ask_locked(self, path: Path, holder: LockInfo) -> bool:
        """True when the person opens a file that another Workbench holds. The default (Enter)
        and Esc are Cancel (CHK-B05)."""
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(S.LOCKED_TITLE)
        box.setText(S.LOCKED_TEXT.format(name=path.name, holder=holder.describe()))
        go = box.addButton(S.OPEN_ANYWAY, QMessageBox.ButtonRole.AcceptRole)
        cancel = box.addButton(QMessageBox.StandardButton.Cancel)
        # Enter out of habit must not make two writers of one file (CHK-B05)
        box.setDefaultButton(cancel)
        box.setEscapeButton(cancel)
        name_controls(box)
        box.exec()
        return box.clickedButton() is go

    def _changed_files(self, path: Path) -> tuple[bool, bool]:
        """Which files of the harness `path` changed on disk: (the `.yml`, the sidecar). The
        `.yml` when the store cannot tell (HF8-07: the question names the file that changed)."""
        changed = self.store.changed_on_disk() if path == self.store.path else []
        meta = meta_path_for(path) in changed
        return (path in changed or not meta), meta

    def _changed_words(self, path: Path) -> str:
        """The names of the files of `path` that changed on disk, for a status line."""
        yml, meta = self._changed_files(path)
        if yml and meta:
            return S.CHANGED_BOTH.format(name=path.name, meta=meta_path_for(path).name)
        return meta_path_for(path).name if meta else path.name

    def ask_reload(self, path: Path) -> bool:
        """True when the person reloads a file that changed on disk. The question names the
        files that changed: the `.yml`, its sidecar or both (HF8-07)."""
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(S.CHANGED_TITLE)
        lose = S.RELOAD_LOSES if not self.store.is_saved else ""
        yml, meta = self._changed_files(path)
        text = S.RELOAD_BOTH_TEXT if yml and meta else S.RELOAD_SIDECAR_TEXT if meta else ""
        if meta and not yml and not meta_path_for(path).exists():  # removed, not changed (H-11)
            text = S.RELOAD_SIDECAR_GONE_TEXT
        mp = meta_path_for(path).name
        box.setText(
            text.format(name=path.name, meta=mp, lose=lose)
            if text
            else S.RELOAD_TEXT.format(name=path.name, lose=lose)
        )
        go = box.addButton(S.RELOAD, QMessageBox.ButtonRole.AcceptRole)
        box.addButton(S.KEEP_MINE, QMessageBox.ButtonRole.RejectRole)
        name_controls(box)
        box.exec()
        return box.clickedButton() is go

    def ask_overwrite(self, path: Path) -> bool:
        """True when the person saves over a file that changed on disk. The default (Enter) and
        Esc are Cancel (CHK-B05)."""
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(S.CHANGED_TITLE)
        yml, meta = self._changed_files(path)
        text = S.OVERWRITE_BOTH_TEXT if yml and meta else S.OVERWRITE_SIDECAR_TEXT
        if meta and not yml and not meta_path_for(path).exists():  # removed, not changed (H-11)
            kept = self.store.doc.to_meta() is not None
            text = S.OVERWRITE_SIDECAR_GONE_TEXT if kept else S.OVERWRITE_SIDECAR_GONE_EMPTY
        box.setText(
            text.format(name=path.name, meta=meta_path_for(path).name)
            if meta
            else S.OVERWRITE_TEXT.format(name=path.name)
        )
        go = box.addButton(S.SAVE_OVER, QMessageBox.ButtonRole.AcceptRole)
        cancel = box.addButton(QMessageBox.StandardButton.Cancel)
        # Enter out of habit must not overwrite what another person saved (CHK-B05)
        box.setDefaultButton(cancel)
        box.setEscapeButton(cancel)
        name_controls(box)
        box.exec()
        return box.clickedButton() is go

    def ask_replace(self, path: Path) -> bool:
        """HF8-01: True when the person saves over another harness `path` (or over the sidecar
        that its removed `.yml` left) that no file dialog asked about. The default is No."""
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(S.REPLACE_HARNESS_TITLE)
        meta = meta_path_for(path).name
        text = S.REPLACE_HARNESS_TEXT if path.is_file() else S.REPLACE_SIDECAR_TEXT
        box.setText(text.format(name=path.name, meta=meta))
        go = box.addButton(S.REPLACE_HARNESS, QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        name_controls(box)
        box.exec()
        return box.clickedButton() is go

    def take_new_changes(self) -> str:
        """HF8-07: take the rows that another program added to the change register of the open
        harness (`changes --add`) under the person's edits. Returns the line that says so, ""
        when nothing was taken."""
        path = self.store.path
        rows = self.store.take_new_changes()
        if path is None or rows is None:
            return ""
        versions = ", ".join(c.version for c in rows)
        return S.TOOK_NEW_CHANGES.format(meta=meta_path_for(path).name, rows=versions)

    def ask_restore(self, path: Path, when: str, newer: str = "") -> RestoreAnswer:
        """What to do with the autosave copy of `path`; `newer`: when the file on disk changed
        after the copy was made (E2E-H-02)."""
        return crash_copies.ask_restore(self, path, when, newer)

    def offer_autosave(self) -> bool:
        """Offer the autosave copy of the open file. True when it was restored."""
        return crash_copies.offer_autosave(self)

    def check_disk(self) -> bool:
        """Ask to reload when the open file changed on disk. True when it was reloaded."""
        path = self.store.path
        if self._checking_disk or path is None or not self.store.disk_changed():
            return False
        self._checking_disk = True
        try:
            if not path.is_file():
                self.store.accept_disk()
                self.show_message(S.NO_LONGER_ON_DISK.format(name=path.name))
                return False
            took = self.take_new_changes()
            if took:  # nothing to ask: the new rows are in, the edits stay
                self.show_message(took)
                return False
            words = self._changed_words(path)
            if not self.ask_reload(path):
                self.store.accept_disk()
                self.show_message(S.KEPT_MINE.format(name=words))
                return False
            try:
                self.store.reload()
            except OPEN_ERRORS as exc:
                self.store.accept_disk(unread=True)  # Save still asks (E2E-H-11)
                self.show_error(S.CANNOT_RELOAD_KEPT.format(name=path.name, error=exc))
                return False
            self.show_message(S.RELOADED.format(name=path.name))
            return True
        finally:
            self._checking_disk = False

    def save(self) -> bool:
        self.close_error()  # this try stands for the last failed one (A11Y3-04)
        with status_hushed():  # a refusal is said once, by the error box (A11Y3-04)
            error = self.commit_edits()  # the value still being typed goes into the file
        if error is not None:
            self.show_error(S.NOT_SAVED_EDIT.format(error=error))
            return False
        if self._nothing_to_save_on_system_tab():
            self.show_message(S.SYSTEM_SAVES_ITSELF)
            return False
        if self.store.path is None or self.store.read_only:
            return self.save_as()
        path, store = self.store.path, self.store
        if store.is_saved and store.as_read and not store.carry and not store.disk_changed():
            # (a failed reload or an older restored copy clears `as_read`: those save, and ask)
            held = self.inspector.held_refusals()
            self.show_message(nothing_to_save(path, store, self.wires.waiting_rows(), held))
            return True
        return self._save_to(path)

    def _nothing_to_save_on_system_tab(self) -> bool:
        """HF6-15 (D10): Ctrl+S on the System tab with an untitled harness that holds nothing and
        has no change: the diagram saves itself, so no empty harness file is offered."""
        store = self.store
        return (
            self.tabs.currentWidget() is self.system
            and store.path is None
            and store.is_empty
            and store.is_saved
        )

    def save_as(self, path: str | Path | None = None) -> bool:
        self.close_error()  # this try stands for the last failed one (A11Y3-04)
        with status_hushed():  # a refusal is said once, by the error box (A11Y3-04)
            error = self.commit_edits()
        if error is not None:
            self.show_error(S.NOT_SAVED_EDIT.format(error=error))
            return False
        if path is None:
            start = str(
                self.store.path or self.save_hint or self.start_folder() / self.proposed_name()
            )
            chosen, _ = QFileDialog.getSaveFileName(self, S.SAVE_TITLE, start, FILE_FILTER)
            if not chosen:
                return False
            path = chosen
        p = Path(path)
        unfit = windows_unfit_message(p.name)  # a:b.yml, trailing.yml. (E2E-H-18)
        if unfit is not None:
            self.show_error(S.CANNOT_SAVE.format(name=p.name, error=unfit))
            return False
        added = p.suffix.lower() not in (".yml", ".yaml")
        if added:
            p = p.with_name(p.name + ".yml")
        try:
            check_new_file(p)  # CON.yml, AUX.yml...: before the lock file is made
        except DeviceNameError as exc:
            self.show_error(S.CANNOT_SAVE.format(name=p.name, error=exc.strerror))
            return False
        # HF8-01 (D1): the dialog checked the name as typed; a name that got its suffix here,
        # or a sidecar left without its `.yml`, was asked about by nobody
        unasked = (added and p.is_file()) or (not p.exists() and meta_path_for(p).is_file())
        if unasked and p != self.store.path and not self.ask_replace(p):
            self.show_message(S.NOT_REPLACED_HARNESS.format(name=p.name))
            return False
        return self._save_to(p)

    def _save_to(self, path: Path) -> bool:
        lock = self.lock
        took = ""
        if path == self.store.path:
            if self.store.disk_changed():
                took = self.take_new_changes()  # rows added by `changes --add` stay (HF8-07)
            if self.store.disk_changed() or self.store.disk_unasked():
                words = self._changed_words(path)
                if not self.ask_overwrite(path):
                    self.show_message(S.NOT_SAVED_CHANGED.format(name=words))
                    return False
        else:
            free = self._free_lock(path)
            if free is False:
                return False
            lock = free
        moved = path != self.store.path
        before, carry = self.store.path, dict(self.store.carry)
        try:
            self.store.save(path)
        except OSError as exc:
            self.show_error(S.CANNOT_SAVE.format(name=path.name, error=disk_message(exc, path)))
            return False
        except (DocError, HarnessError, MetaError) as exc:
            self.show_error(S.CANNOT_SAVE.format(name=path.name, error=exc))
            return False
        self._hold(lock)
        self.untitled.drop()  # the work has a file name now
        self.recent.add(path)
        switched = ""
        if moved and before is None and self.config_next_to(path) != self.config_dir:
            # a harness that had no file yet (an import, a new harness) takes the config of its
            # first file, or none, as a reopen gives it (HF2-07, E2E-H-06)
            self.set_config_dir(self.config_next_to(path))
            switched = " " + switched_text(self.config_dir, self.config_text())
        elif moved and self.config_dir is None:
            folder = self.config_next_to(path)  # the config folder of the new place (D7)
            if folder is not None:
                self.set_config_dir(folder)
        elif moved and self.config_next_to(path) != self.config_next_to(before or path):
            # into another project: its config folder (or none), as Open gives it (HF3-20); a
            # Save As in the same project keeps the folder that the person chose
            self.set_config_dir(self.config_next_to(path))
            switched = " " + switched_text(self.config_dir, self.config_text())
        self.dialogs_follow_project()  # also when the config folder stays (none in either)
        note = switched + self.carry_after_save(before, path, carry)
        if took:
            note += " " + took
        held = self.inspector.held_refusals()  # a "Saved" that is not read as "taken" (HF9-13)
        if held:
            note += " " + " ".join(held)
        if self.store.replaced == path:
            note += S.SAVED_REPLACED_BAK.format(bak=path.with_name(path.name + ".bak").name)
        waiting = self.wires.waiting_rows()
        if waiting:
            self.show_message(S.SAVED_ROWS_WAIT.format(name=path.name, n=waiting) + note)
        else:
            self.show_message(S.SAVED.format(name=path.name) + note)
        return True

    # ---- a rename that the other sidecars follow (R43) ----------------------------------------
    def ask_carry(
        self, plan: project_rename.Plan, old: str, new: str, why: str, cancel: bool = True
    ) -> bool | None:
        """True when the person changes the other sidecars that name `old` too, False for
        *Only here*, None for *Cancel* (Esc; only with `cancel`): the rename is taken back
        (HF7-10)."""
        return ask_carry(self, plan, old, new, why, cancel)

    def connector_renamed(self, old: str, new: str) -> None:
        """A connector of the open harness got a new name: when other sidecars of the folder
        name it (an inline pair), the person sees the list and chooses. They follow at the next
        save of the harness, so that the files on disk always agree."""
        path, carry = self.store.path, self.store.carry
        if path is None:
            return  # a harness without a file name: no other sidecar can name it
        if any(v == old for v in carry.values()):  # the person said yes before: it follows
            self.store.carry = project_rename.follow(carry, old, new)
            self.store.mark_carried(old, new)  # Undo carries it back too (E2E-H-05)
            return
        try:
            plan = project_rename.plan_connector(path.parent, path.stem, old, new)
        except project_rename.ProjectRenameError:
            return
        if plan.empty:
            return
        why = S.CARRY_WHY_CONNECTOR.format(name=path.name)
        answer = self.ask_carry(plan, old, new, why)
        if answer is None:  # Cancel (Esc): the rename is taken back, nothing written (HF7-10)
            self._take_back_rename()
            self.show_message(S.CARRY_CANCELLED.format(old=old))
        elif answer:
            self.store.carry = project_rename.follow(carry, old, new)
            self.store.mark_carried(old, new)
            self.show_message(S.CARRY_ON_SAVE.format(files=files_text(plan.files), name=path.name))
        else:
            self.show_message(S.CARRY_KEPT.format(files=files_text(plan.files), old=old))

    def _take_back_rename(self) -> None:
        """Undo the rename that the person cancelled, and leave nothing to redo: Redo made the
        cancelled rename again with no question, and the other files did not follow (HF9-24).
        An obsolete step is not redone; Qt drops it from the stack."""
        stack = self.store.undo_stack
        stack.undo()
        step = stack.command(stack.index())
        if step is not None:
            step.setObsolete(True)
            stack.redo()

    def carry_after_save(self, before: Path | None, path: Path, carry: dict[str, str]) -> str:
        """After a save: the other sidecars of the folder follow the connector renames that the
        person chose to carry (`carry`), and, after Save as under a new name in the same folder,
        the new file name when the person says so. Returns the note for the status bar ("" when
        nothing changed)."""
        if before is None or before.parent.resolve() != path.parent.resolve():
            return ""  # a new file, or another folder: no sidecar there names this harness
        doc = self.store.doc
        moves = {k: v for k, v in carry.items() if v in doc.connectors and k not in doc.connectors}
        try:
            plan = project_rename.plan_harness(path.parent, before.stem, path.stem, moves)
        except project_rename.ProjectRenameError:
            return ""
        if plan.empty:
            return ""
        if before.stem != path.stem:  # Save as: the old file stays, so ask
            why = S.CARRY_WHY_HARNESS.format(old=before.stem)
            # the file is written already: no Cancel, Esc leaves the other files (HF7-10)
            if not self.ask_carry(plan, before.stem, path.stem, why, False):
                return " " + S.CARRY_KEPT.format(files=files_text(plan.files), old=before.stem)
        try:
            done = project_rename.apply(plan)
        except OSError as exc:  # a PairError names the sidecar that failed
            where = getattr(exc, "path", path)
            self.show_error(S.CARRY_FAILED.format(error=disk_message(exc, where)))
            return ""
        self.system.refresh()
        return " " + S.CARRY_DONE.format(files=files_text([p.name for p in done])) if done else ""

    def sidecars_followed(self, changes: list[project_rename.Change]) -> None:
        """Sidecars of the folder were written to follow a rename of the block diagram. When one
        of them is the sidecar of the open harness: saved work is read again; unsaved work gets
        the same values under its unsaved steps (`DocStore.follow`), so that its save keeps
        them and Ctrl+Z here takes back the person's own last edit, not the rename, which is
        undone on the System tab (HF3-21, as HF3-12)."""
        path = self.store.path
        if path is None:
            return
        meta = meta_path_for(path).resolve()
        mine = [c for c in changes if c.path.resolve() == meta]
        if not mine or not self.store.disk_changed():
            return
        if self.store.is_saved:
            try:
                self.store.reload()
            except OPEN_ERRORS as exc:
                self.store.accept_disk(unread=True)  # Save still asks (E2E-H-11)
                self.show_message(S.CANNOT_RELOAD.format(name=path.name, error=exc))
                return
            self.show_message(S.CARRY_FOLLOWED.format(name=path.name))
            return

        def edit(doc: HarnessDoc) -> bool:
            for c in mine:
                if c.key == TIE_KEY:  # Tie by id (R54): harness.implements
                    if ", ".join(doc.meta.harness.implements) == c.old:
                        ids = [i for i in c.new.split(", ") if i]
                        set_harness_meta(doc, TIE_KEY, ids or None)
                    continue
                rec = doc.meta.connector(c.connector) if c.connector in doc.connectors else None
                if rec is not None and getattr(rec, c.key) == c.old:
                    set_connector_meta(doc, c.connector, c.key, c.new)
            return True

        self.store.follow(edit)
        self.store.accept_disk()
        self.show_message(
            S.CARRY_FOLLOWED_OPEN.format(name=path.name) + " " + S.CARRY_UNDO_ON_SYSTEM_TAB
        )

    def add_connector_parts(self) -> None:
        dialog = self.dialogs.get("add_connector")
        if isinstance(dialog, AddConnectorDialog):
            dialog.fill_library()  # the config folder names the library folder
            dialog.fill_parts()
        pins = self.dialogs.get("connect_pins")
        if isinstance(pins, ConnectPinsDialog):
            pins.fill_parts()  # the parts of the wires too (R98)

    def set_config_dir(self, folder: object) -> None:
        self.config_dir = Path(str(folder)) if folder is not None else None
        self.load_parts()
        self.dialogs_follow_project()  # after Open, New, Save As into another project

    def naming(self) -> Naming:
        """How the project writes its signal names (the reviewed naming.json of the config
        folder, `hds.signal_names`), for Connect by signal names, as the rules read it."""
        try:
            f = config_for(self.config_dir, self.store.doc.meta).file("naming")
        except (ConfigError, OSError):
            return BUILT_IN  # the message comes from load_parts
        return naming_of(f.values()) if f.usable else BUILT_IN

    def load_parts(self) -> int:
        """The parts of the reviewed parts.json of the config folder, for the part pickers, and
        the reviewed role_map of naming.json, for the (auto) roles."""
        self._parts_kind = self.store.doc.meta.harness.kind
        old = (self.parts, self.roles, self.types)
        self.types, self.types_problem = types_or_problem(self.config_dir)
        try:
            config = config_for(self.config_dir, self.store.doc.meta)  # the files of its kind
            self.parts = dict(reviewed_parts(config))
            self.roles = role_map(config)
            self.pin_words = pin_table_words(config)
            # the connector labels of the Harness tab, as the plan writes them (R100)
            rule = LabelRule(
                label_format(config), self.parts, label_not_connected(config),
                label_open_roles(config),
            )  # fmt: skip
        except (ConfigError, OSError) as exc:
            self.parts = {}
            self.roles = {}
            self.pin_words = built_in_words()
            rule = None
            # the file that failed by its name: not "the parts list" for types.json (UPG-09)
            self.config_problem = self.types_problem or S.PARTS_UNREADABLE.format(error=exc)
            self.show_message(self.config_problem)
        else:
            self.config_problem = self.types_problem
            if self.types_problem is not None:
                self.show_message(self.types_problem)
        self.canvas.set_label_rule(rule)
        if (self.parts, self.roles, self.types) != old:  # the pickers and role hints change
            self.inspector.rebuild()
        self.add_connector_parts()
        return len(self.parts)


def session_end_lead() -> str:
    """The sentence before the close question at a session end, which says why the question
    comes now: a setup may wait on the answer (UPG-16)."""
    return S.SESSION_END_WINDOWS if sys.platform == "win32" else S.SESSION_END_DESKTOP


def switched_text(config_dir: Path | None, config: str) -> str:
    """What a save into another folder says about the config of the rules: that of the new
    folder, or none when the new folder has none (V645-E-06: not "the config of the new folder.
    Config: no config folder in use")."""
    if config_dir is None:
        return S.SAVED_CONFIG_NONE
    return S.SAVED_CONFIG_SWITCHED.format(config=config)


def session_gone_text() -> str:
    """The status line when the Workbench still runs some seconds after the answer to the
    questions of a session end (WIN42-06)."""
    return S.SESSION_GONE_WINDOWS if sys.platform == "win32" else S.SESSION_GONE_DESKTOP


def types_or_problem(config_dir: Path | None) -> tuple[Types, str | None]:
    """The types of the config folder, and None; or, when config/types.json cannot be read, the
    shipped types and why (UPG-09). The shipped types stand in so that a harness still opens and
    its other edits work; the edits that would write a shipped name instead of the team's (a
    splice S1 for SP1) are refused while the reason is set (`EditCommands`, the Inspector)."""
    try:
        return project_types(config_dir), None
    except ConfigError as exc:
        error = str(exc).rstrip()
        error = error if error.endswith((".", "?", "!")) else f"{error}."
        todo = S.TYPES_TODO_UPDATE if says_newer(error) else S.TYPES_TODO_FIX
        return SHIPPED, S.TYPES_UNREADABLE_EDITS.format(error=error, todo=todo)


def nothing_to_save(path: Path, store: DocStore, waiting: int, held: Sequence[str]) -> str:
    """The status line of a Save that writes nothing: no change since the file was read or
    written, and the files on disk are those (not after Keep mine: `DocStore.as_read`). Such a
    save wrote the file again in the layout of the Workbench (its sets, block style, no inline
    comments), so Git showed a file that nobody changed (UPG-02); right after a Save as over
    another harness, it wrote the backup of the replaced file over (HF8-01). The line names
    what a Save names too: pasted wire rows that wait in the Wires tab and a refused Inspector
    value (HF9-13)."""
    if store.replaced == path:
        bak = path.with_name(path.name + ".bak").name
        text = S.NOTHING_TO_SAVE_BAK.format(name=path.name, bak=bak)
    else:
        text = S.NOTHING_TO_SAVE.format(name=path.name)
    if waiting:
        text += " " + S.ROWS_STILL_WAIT.format(n=waiting)
    return " ".join([text, *held])
