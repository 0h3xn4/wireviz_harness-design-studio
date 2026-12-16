# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""File > Import of the Workbench: the harness files and the part templates of the tool format
(`hds.tool_import`; the format is in its module text).

- "Harness from the tool format…" asks for the harness file. When the harness uses part
  templates that it does not define (`<<: *name`), it asks for the templates file (one or more
  files; the dialog names the templates and starts at the files chosen last time); a harness
  without templates asks for nothing more. The result opens as a new harness that is not saved
  (one undo step after an empty harness), and Save As offers `<name>.yml` next to the harness
  file; one message box lists the notes of the import (keys moved or not written,
  placeholders, names given anew, pictures). The person saves it: the first save also copies
  the part pictures next to the `.yml` (`ToolHarnessDoc.save`). A problem shows in a message
  box and changes nothing; a template that is still not found offers to choose another file.
- File > Open of a harness of the tool format (`ToolFormatError`) says what the file is and
  offers this import (`offer_import`).
- "Part templates into the library…" asks for the templates folder of the tool and the library
  folder (it starts at the folder of `config/library.json`), writes one library entry per
  template and lists the files written and the notes. When an entry is in the library already,
  it asks before it replaces it.

A `pinlevel` or `pinfunction` list with another number of values than the part has pins is
left out unless the person says so (AUD-52, decision D20): both imports ask once, naming the
parts, and read such lists in the order of the pins only on "Read by position". The templates
import asks before it writes anything (a first run into a temporary folder finds the parts).

Nothing here reads the network or opens a link (rule 6); the files chosen are the only input."""

from __future__ import annotations

import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtWidgets import QFileDialog, QMessageBox, QWidget

from hds.adapter import HarnessError, ToolFormatError
from hds.config import ConfigError, library_folder
from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.recent import settings
from hds.library import LibraryError
from hds.meta import MetaError
from hds.tool_import import (
    MissingTemplatesError,
    ToolImportError,
    import_tool_harness,
    import_tool_templates,
    templates_needed,
)
from hds.yaml_writer import DocError

if TYPE_CHECKING:
    from hds.gui.main_window import MainWindow

IMPORT_ERRORS = (ToolImportError, LibraryError, DocError, HarnessError, MetaError, OSError)
MAX_LISTED = 40  # the most files that the message lists by name
#: The settings key of the templates files chosen last (the next import starts there).
TEMPLATES_KEY = "tool_import/templates"


def message_box(
    parent: QWidget, icon: QMessageBox.Icon, title: str, text: str, more: str = ""
) -> QMessageBox:
    """A message box with names for screen readers; `more` is its second text."""
    box = QMessageBox(parent)
    box.setIcon(icon)
    box.setWindowTitle(title)
    box.setText(text)
    if more:
        box.setInformativeText(more)
    name_controls(box)
    return box


def bullets(lines: Sequence[str]) -> str:
    return "\n".join(f"• {line}" for line in lines)


def ask_by_position(window: QWidget, parts: Sequence[str]) -> bool:
    """True when the person reads the misaligned pin lists of `parts` by position."""
    names = list(dict.fromkeys(parts))
    shown = names[:MAX_LISTED]
    if len(names) > MAX_LISTED:
        shown.append(S.AND_MORE.format(n=len(names) - MAX_LISTED).strip())
    box = message_box(
        window,
        QMessageBox.Icon.Question,
        S.BY_POSITION_TITLE,
        S.BY_POSITION_TEXT.format(n=len(names)) if len(names) > 1 else S.BY_POSITION_TEXT_ONE,
        bullets(shown),
    )
    go = box.addButton(S.READ_BY_POSITION, QMessageBox.ButtonRole.AcceptRole)
    leave = box.addButton(S.LEAVE_OUT, QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(leave)
    name_controls(box)
    box.exec()
    return box.clickedButton() is go


def show_failed(window: QWidget, error: object) -> None:
    box = message_box(
        window,
        QMessageBox.Icon.Warning,
        S.IMPORT_FAILED_TITLE,
        S.IMPORT_FAILED.format(error=error),
    )
    box.exec()


def _start_of_templates(harness: Path) -> str:
    """Where the dialog for the templates file starts: the first file chosen last time, when it
    is still there, else the folder of the harness."""
    value = settings().value(TEMPLATES_KEY, [])
    last = [value] if isinstance(value, str) else value if isinstance(value, list) else []
    for item in last:
        if isinstance(item, str) and item and Path(item).is_file():
            return item
    return str(harness.parent)


def choose_templates(window: QWidget, harness: Path, needed: Sequence[str]) -> list[str] | None:
    """The templates files that the person chooses for `harness`, which uses the templates
    `needed`; None on Cancel."""
    more = S.AND_MORE.format(n=len(needed) - 1) if len(needed) > 1 else ""
    title = S.IMPORT_TEMPLATES_FILES.format(name=harness.name, first=needed[0], more=more)
    chosen, _ = QFileDialog.getOpenFileNames(
        window, title, _start_of_templates(harness), S.IMPORT_TEMPLATES_FILTER
    )
    return list(chosen) or None


def ask_again(window: QWidget, error: MissingTemplatesError) -> bool:
    """True when the person chooses another templates file after `error`."""
    box = message_box(
        window,
        QMessageBox.Icon.Warning,
        S.IMPORT_FAILED_TITLE,
        S.IMPORT_FAILED.format(error=error),
    )
    again = box.addButton(S.CHOOSE_TEMPLATES_AGAIN, QMessageBox.ButtonRole.AcceptRole)
    box.addButton(QMessageBox.StandardButton.Cancel)
    box.setDefaultButton(again)
    name_controls(box)
    box.exec()
    return box.clickedButton() is again


def suggested_file(harness: Path) -> Path:
    """The `.yml` that Save As offers for the import of `harness`: next to it, never the
    harness file itself."""
    out = harness.with_suffix(".yml")
    return out if out != harness else harness.with_name(f"{harness.stem}-imported.yml")


def import_harness(
    window: MainWindow,
    harness: str | Path | None = None,
    templates: Sequence[str | Path] | None = None,
    confirmed: bool = False,
) -> bool:
    """File > Import > Harness from the tool format. `harness` and `templates` (files or
    folders) skip the file dialogs; `confirmed`: the question about unsaved work was asked
    already. True when the import is open as a new harness."""
    if not confirmed and not window.confirm_discard():
        return False
    if harness is None:
        start = str(window.store.path.parent) if window.store.path else ""
        chosen, _ = QFileDialog.getOpenFileName(
            window, S.IMPORT_TOOL_TITLE, start, S.IMPORT_TOOL_FILTER
        )
        if not chosen:
            return False
        harness = chosen
    path = Path(harness)
    if templates is None:
        try:
            needed = templates_needed(path)
        except IMPORT_ERRORS as exc:
            show_failed(window, exc)
            return False
        templates = choose_templates(window, path, needed) if needed else []
        if templates is None:
            window.show_message(S.IMPORT_NEEDS_TEMPLATES.format(name=path.name))
            return False
    misaligned: list[str] = []
    while True:
        try:
            doc, notes = import_tool_harness(path, templates, misaligned=misaligned)
            if misaligned and ask_by_position(window, misaligned):
                doc, notes = import_tool_harness(path, templates, by_position=True)
        except MissingTemplatesError as exc:
            again = ask_again(window, exc) and choose_templates(window, path, exc.aliases)
            if not again:
                return False
            templates, misaligned = again, []
            continue
        except IMPORT_ERRORS as exc:
            show_failed(window, exc)
            return False
        break
    if templates:
        settings().setValue(TEMPLATES_KEY, [str(Path(t)) for t in templates])
    window.open_new_document(doc, S.UNDO_IMPORT_TOOL.format(name=path.name), suggested_file(path))
    window.show_message(S.IMPORTED_TOOL.format(name=path.name, n=len(notes)))
    if notes:
        box = message_box(
            window,
            QMessageBox.Icon.Information,
            S.IMPORT_NOTES_TITLE,
            S.IMPORT_NOTES_TEXT.format(name=path.name),
            bullets(notes),
        )
        box.exec()
    return True


def offer_import(window: MainWindow, path: Path, error: ToolFormatError) -> bool:
    """File > Open of the harness `path` of the tool format: say what it is (`error`) and offer
    the import (the question about unsaved work was asked). True when it is open (imported)."""
    box = message_box(window, QMessageBox.Icon.Question, S.TOOL_FORMAT_TITLE, str(error))
    go = box.addButton(S.TOOL_FORMAT_IMPORT, QMessageBox.ButtonRole.AcceptRole)
    box.addButton(QMessageBox.StandardButton.Cancel)
    box.setDefaultButton(go)
    name_controls(box)
    box.exec()
    if box.clickedButton() is not go:
        window.show_message(S.TOOL_FORMAT_NOT_OPENED.format(name=path.name))
        return False
    return import_harness(window, path, confirmed=True)


def ask_replace(window: QWidget, error: object) -> bool:
    box = message_box(
        window,
        QMessageBox.Icon.Question,
        S.IMPORT_TEMPLATES_REPLACE_TITLE,
        S.IMPORT_TEMPLATES_REPLACE.format(error=error),
    )
    go = box.addButton(S.REPLACE, QMessageBox.ButtonRole.AcceptRole)
    box.addButton(QMessageBox.StandardButton.Cancel)
    name_controls(box)
    box.exec()
    return box.clickedButton() is go


def _shown(files: Sequence[Path], folder: Path) -> list[str]:
    names = []
    for f in files:
        try:
            names.append(str(f.relative_to(folder)))
        except ValueError:
            names.append(str(f))
    if len(names) > MAX_LISTED:
        names = [*names[:MAX_LISTED], S.AND_MORE.format(n=len(names) - MAX_LISTED).strip()]
    return names


def import_templates(
    window: MainWindow,
    templates: str | Path | None = None,
    library: str | Path | None = None,
) -> list[Path] | None:
    """File > Import > Part templates into the library. `templates` (a file or a folder) and
    `library` skip the folder dialogs. Returns the files written (None when nothing was
    imported)."""
    if templates is None:
        start = str(window.store.path.parent) if window.store.path else ""
        chosen = QFileDialog.getExistingDirectory(window, S.IMPORT_TEMPLATES_SOURCE, start)
        if not chosen:
            return None
        templates = chosen
    if library is None:
        try:
            known = library_folder(window.config_dir)
        except ConfigError:
            known = None
        chosen = QFileDialog.getExistingDirectory(
            window, S.IMPORT_LIBRARY_FOLDER, str(known) if known is not None else ""
        )
        if not chosen:
            return None
        library = chosen
    folder = Path(library)
    by_position = False
    misaligned: list[str] = []
    try:  # a first run into an empty folder: which parts have a misaligned list (AUD-52)
        with tempfile.TemporaryDirectory() as trial:
            import_tool_templates(templates, Path(trial), misaligned=misaligned)
    except IMPORT_ERRORS:
        pass  # the real run below shows the problem
    if misaligned:
        by_position = ask_by_position(window, misaligned)
    notes: list[str] = []
    try:
        try:
            written = import_tool_templates(templates, folder, notes=notes, by_position=by_position)
        except LibraryError as exc:
            # the message of an entry or picture that is in the library already (else: a disk
            # error, which no replace mends)
            taken = str(exc).startswith("The library has")
            if not taken or not ask_replace(window, exc):
                raise
            notes = []
            written = import_tool_templates(
                templates, folder, replace=True, notes=notes, by_position=by_position
            )
    except IMPORT_ERRORS as exc:
        show_failed(window, exc)
        return None
    text = (
        S.IMPORT_TEMPLATES_WROTE.format(n=len(written), folder=folder)
        if written
        else S.IMPORT_TEMPLATES_NONE.format(folder=folder)
    )
    more = "\n\n".join(x for x in (bullets(_shown(written, folder)), bullets(notes)) if x)
    box = message_box(window, QMessageBox.Icon.Information, S.IMPORT_TEMPLATES_TITLE, text, more)
    box.exec()
    window.show_message(S.IMPORTED_TEMPLATES.format(n=len(written), folder=folder))
    library_window = window.dialogs.get("library")
    if library_window is not None and hasattr(library_window, "refresh"):
        library_window.refresh()  # it may show this folder
    return written
