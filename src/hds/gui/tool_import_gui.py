# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""File > Import of the Workbench: the harness files and the part templates of the tool format
(`hds.tool_import`; the format is in its module text).

- "Harness from the tool format…" asks for the harness file. When the harness uses part
  templates that it does not define (`<<: *name`), the import looks for the templates file
  itself: the files chosen last time and the templates files next to the harness
  (`hds.tool_import.find_templates`). Only when they are not there it asks, in one box that
  names the parts: choose the file, open without it (the parts get only the pins their wires
  use, and a note on the drawing), or cancel. A harness without templates asks for nothing.
  The result opens as a new harness that is not saved (one undo step after an empty harness),
  and Save As offers `<name>.yml` next to the harness file; one message box lists the notes of
  the import. The person saves it: the first save also copies the part pictures next to the
  `.yml` (`ToolHarnessDoc.save`). A problem shows in a message box and changes nothing; a
  file that does not hold all the templates asks again.
- File > Open of a harness of the tool format (`hds.adapter.ToolFormatError`) runs this
  import at once (`open_tool_harness`): the harness file is not changed, so there is nothing
  to confirm.
- "Part templates into the library…" asks for the templates folder of the tool and the library
  folder (it starts at the folder of `config/library.json`), writes one library entry per
  template and lists the files written and the notes. When an entry is in the library already,
  it asks before it replaces it.

A `pinlevel` or `pinfunction` list with another number of values than the part has pins is
left out unless the person says so (AUD-52, decision D20): both imports ask once, naming each
list with its counts, and read such lists in the order of the pins only on "Use from pin 1".
The templates import asks before it writes anything (a first run into a temporary folder
finds the parts).

Nothing here reads the network or opens a link (rule 6); the files chosen are the only input."""

from __future__ import annotations

import os
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtWidgets import QFileDialog, QMessageBox, QWidget

from hds.adapter import HarnessError
from hds.config import ConfigError, library_folder
from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.recent import settings
from hds.library import LibraryError
from hds.meta import MetaError
from hds.tool_import import (
    MissingTemplatesError,
    ToolImportError,
    find_templates,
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


Misfit = tuple[str, str, int, int]  # a pin list of another length: part, key, values, pins


def ask_by_position(window: QWidget, misfits: Sequence[Misfit]) -> bool:
    """True when the person reads the pin lists `misfits` of another length than the pins of
    their part from pin 1 on (by position); the default leaves them out."""
    found = list(dict.fromkeys(misfits))
    if len(found) == 1:
        part, key, values, pins = found[0]
        text = S.BY_POSITION_TEXT_ONE.format(part=part, key=key, values=values, pins=pins)
        more = S.BY_POSITION_MORE
    else:
        text = S.BY_POSITION_TEXT.format(n=len(found))
        lines = [
            S.BY_POSITION_LINE.format(part=part, key=key, values=values, pins=pins)
            for part, key, values, pins in found[:MAX_LISTED]
        ]
        if len(found) > MAX_LISTED:
            lines.append(S.AND_MORE.format(n=len(found) - MAX_LISTED).strip())
        more = f"{bullets(lines)}\n\n{S.BY_POSITION_MORE}"
    box = message_box(window, QMessageBox.Icon.Question, S.BY_POSITION_TITLE, text, more)
    leave = box.addButton(S.LEAVE_OUT, QMessageBox.ButtonRole.RejectRole)
    go = box.addButton(S.READ_BY_POSITION, QMessageBox.ButtonRole.AcceptRole)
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
    for item in remembered_templates():
        if Path(item).is_file():
            return item
    return str(harness.parent)


def remembered_templates() -> list[str]:
    """The templates files chosen last time (QSettings `TEMPLATES_KEY`)."""
    value = settings().value(TEMPLATES_KEY, [])
    last = [value] if isinstance(value, str) else value if isinstance(value, list) else []
    return [x for x in last if isinstance(x, str) and x]


def choose_templates(window: QWidget, harness: Path) -> list[str] | None:
    """The templates files that the person chooses for `harness`; None on Cancel."""
    chosen, _ = QFileDialog.getOpenFileNames(
        window, S.IMPORT_TEMPLATES_FILES, _start_of_templates(harness), S.IMPORT_TEMPLATES_FILTER
    )
    return list(chosen) or None


#: What the person does when the templates file is not found: the files chosen, or WITHOUT.
WITHOUT = "without"


def ask_templates(
    window: QWidget, harness: Path, missing: Sequence[str], wrong: bool = False
) -> list[str] | str | None:
    """Ask for the templates file of `harness`, which uses the templates `missing` that no file
    found defines (`wrong`: the person chose a file that does not define them all). Returns the
    files chosen, `WITHOUT` to open without them, or None on Cancel."""
    names = list(dict.fromkeys(missing))
    if wrong:
        text = S.TEMPLATES_WRONG_TEXT.format(name=harness.name)
    elif len(names) == 1:
        text = S.TEMPLATES_MISSING_TEXT_ONE.format(name=harness.name)
    else:
        text = S.TEMPLATES_MISSING_TEXT.format(name=harness.name, n=len(names))
    shown = names[:MAX_LISTED]
    if len(names) > MAX_LISTED:
        shown.append(S.AND_MORE.format(n=len(names) - MAX_LISTED).strip())
    more = S.TEMPLATES_MISSING_MORE.format(names=bullets(shown))
    while True:
        box = message_box(window, QMessageBox.Icon.Question, S.TEMPLATES_MISSING_TITLE, text, more)
        choose = box.addButton(S.CHOOSE_TEMPLATES, QMessageBox.ButtonRole.AcceptRole)
        without = box.addButton(S.OPEN_WITHOUT_TEMPLATES, QMessageBox.ButtonRole.ActionRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(choose)
        name_controls(box)
        box.exec()
        clicked = box.clickedButton()
        if clicked is without:
            return WITHOUT
        if clicked is not choose:
            return None
        chosen = choose_templates(window, harness)
        if chosen is not None:
            return chosen
        # Cancel in the file dialog: back to the question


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
    without = False
    found: list[Path] = []  # the templates files found next to the harness or chosen last
    if templates is None:
        try:
            needed = templates_needed(path)
            found = find_templates(path, needed, remembered_templates()) if needed else []
            templates = list(found)
        except IMPORT_ERRORS as exc:
            show_failed(window, exc)
            return False
        if needed and not templates:
            answer = ask_templates(window, path, needed)
            if answer is None:
                window.show_message(S.IMPORT_NEEDS_TEMPLATES.format(name=path.name))
                return False
            without = answer == WITHOUT
            templates = [] if isinstance(answer, str) else answer
    misfits: list[tuple[str, str, int, int]] = []
    while True:
        try:
            doc, notes = import_tool_harness(
                path, templates, misfits=misfits, without_templates=without
            )
            if misfits and ask_by_position(window, misfits):
                doc, notes = import_tool_harness(
                    path, templates, by_position=True, without_templates=without
                )
        except MissingTemplatesError as exc:
            answer = ask_templates(window, path, exc.aliases, wrong=bool(templates))
            if answer is None:
                window.show_message(S.IMPORT_NEEDS_TEMPLATES.format(name=path.name))
                return False
            without = answer == WITHOUT
            templates = templates if isinstance(answer, str) else answer
            misfits = []
            continue
        except IMPORT_ERRORS as exc:
            show_failed(window, exc)
            return False
        break
    if templates:
        settings().setValue(TEMPLATES_KEY, [str(Path(t)) for t in templates])
    if found and list(templates) == found:  # say which files it took, as nobody chose them
        text = S.TEMPLATES_FOUND if len(found) == 1 else S.TEMPLATES_FOUND_MANY
        notes.insert(0, text.format(files=", ".join(_place(f, path) for f in found)))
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


def _place(file: Path, harness: Path) -> str:
    """`file` as a path from the folder of `harness` when it is near it, else in full."""
    try:
        return Path(os.path.relpath(file, harness.parent)).as_posix()
    except ValueError:  # another drive (Windows)
        return str(file)


def open_tool_harness(window: MainWindow, path: Path) -> bool:
    """File > Open of the harness `path` of the tool format (`ToolFormatError`): import it at
    once (the question about unsaved work was asked). The harness file is not changed and the
    result is a new harness that is not saved, so nothing needs a question first. True when it
    is open."""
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
    misfits: list[tuple[str, str, int, int]] = []
    try:  # a first run into an empty folder: which parts have a misaligned list (AUD-52)
        with tempfile.TemporaryDirectory() as trial:
            import_tool_templates(templates, Path(trial), misfits=misfits)
    except IMPORT_ERRORS:
        pass  # the real run below shows the problem
    if misfits:
        by_position = ask_by_position(window, misfits)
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
