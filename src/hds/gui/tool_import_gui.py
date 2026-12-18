# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""File > Import of the Workbench: the harness files and the part templates of the tool format
(`hds.tool_import`; the format is in its module text).

- "Harness from the tool format…" asks for the harness file (several files: see below). When
  the harness uses part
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
- Several harness files chosen at once (`import_many`, R45): the import asks for the folder
  to write them into (it does not touch the open harness, so it asks nothing about unsaved
  work), finds the templates files of each file and asks once for the files that it does not
  find (choose, import without it, cancel). A trial run (it writes nothing) finds the questions:
  pin lists of another length and lengths without a unit are asked once for all files. Before
  it replaces a `.yml` in the folder, it asks. Then each file becomes `<name>.yml` there, and one
  summary names each file with its notes, or why it was not imported; the notes of all files
  are in its details. A file that fails does not stop the others.
- Lengths without a unit (`length: 100.0`; WireViz reads metres): the import asks once, naming
  the cables with their lengths, for their unit: Millimetres (mm), Metres (m) or Cancel (the
  default: no unit is guessed). The unit is written into the `.yml`.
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
    FileResult,
    MissingTemplatesError,
    ToolHarnessDoc,
    ToolImportError,
    find_templates,
    harness_files,
    import_tool_files,
    import_tool_harness,
    import_tool_templates,
    templates_needed,
)
from hds.yaml_writer import DocError

if TYPE_CHECKING:
    from hds.gui.file_commands import FileCommands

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
    window: QWidget,
    harness: Path,
    missing: Sequence[str],
    wrong: bool = False,
    text: str = "",
    without_label: str = S.OPEN_WITHOUT_TEMPLATES,
) -> list[str] | str | None:
    """Ask for the templates file of `harness`, which uses the templates `missing` that no file
    found defines (`wrong`: the person chose a file that does not define them all; `text`: the
    question instead of the one about `harness`). Returns the files chosen, `WITHOUT` to open
    without them, or None on Cancel."""
    names = list(dict.fromkeys(missing))
    if text:
        pass  # the question of the caller (several files)
    elif wrong:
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
        without = box.addButton(without_label, QMessageBox.ButtonRole.ActionRole)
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


Bare = tuple[str, str, str]  # a length without a unit: file, cable, length as written


def ask_length_unit(window: QWidget, bare: Sequence[Bare]) -> str | None:
    """The unit (`mm` or `m`) that the person gives to the cable lengths without a unit `bare`;
    None on Cancel, the default: no unit is guessed (rule 5)."""
    found = list(dict.fromkeys(bare))
    files = list(dict.fromkeys(f for f, _c, _v in found))
    if len(files) > 1:
        text = S.LENGTH_UNIT_TEXT_FILES.format(n=len(found), files=len(files))
        lines = [S.LENGTH_UNIT_FILE_LINE.format(file=f, cable=c, length=v) for f, c, v in found]
    else:
        one = S.LENGTH_UNIT_TEXT_ONE if len(found) == 1 else S.LENGTH_UNIT_TEXT
        text = one.format(n=len(found), name=files[0] if files else "")
        lines = [S.LENGTH_UNIT_LINE.format(cable=c, length=v) for _f, c, v in found]
    if len(lines) > MAX_LISTED:
        lines = [*lines[:MAX_LISTED], S.AND_MORE.format(n=len(lines) - MAX_LISTED).strip()]
    more = S.LENGTH_UNIT_MORE.format(lines=bullets(lines))
    box = message_box(window, QMessageBox.Icon.Question, S.LENGTH_UNIT_TITLE, text, more)
    mm = box.addButton(S.LENGTH_IN_MM, QMessageBox.ButtonRole.AcceptRole)
    m = box.addButton(S.LENGTH_IN_M, QMessageBox.ButtonRole.AcceptRole)
    cancel = box.addButton(QMessageBox.StandardButton.Cancel)
    box.setDefaultButton(cancel)
    box.setEscapeButton(cancel)
    name_controls(box)
    box.exec()
    clicked = box.clickedButton()
    return "mm" if clicked is mm else "m" if clicked is m else None


def _import_asking(
    window: QWidget,
    path: Path,
    templates: Sequence[str | Path],
    without: bool,
    length_unit: str | None,
) -> tuple[ToolHarnessDoc, list[str]] | None:
    """The import of `path` after the questions that its first run finds: pin lists that do not
    fit their pins, and the unit of lengths without one (unless `length_unit`). None when the
    person cancels the unit question. Raises what `import_tool_harness` raises."""
    misfits: list[tuple[str, str, int, int]] = []
    bare: list[tuple[str, str]] = []
    doc, notes = import_tool_harness(
        path,
        templates,
        misfits=misfits,
        without_templates=without,
        length_unit=length_unit,
        bare=bare,
    )
    by_position = bool(misfits) and ask_by_position(window, misfits)
    unit = length_unit
    if bare and unit is None:
        unit = ask_length_unit(window, [(path.name, c, v) for c, v in bare])
        if unit is None:
            return None
    if by_position or unit != length_unit:
        doc, notes = import_tool_harness(
            path, templates, by_position=by_position, without_templates=without, length_unit=unit
        )
    return doc, notes


def import_harness(
    window: FileCommands,
    harness: str | Path | None = None,
    templates: Sequence[str | Path] | None = None,
    confirmed: bool = False,
    length_unit: str | None = None,
) -> bool:
    """File > Import > Harness from the tool format. `harness` and `templates` (files or
    folders) skip the file dialogs; `confirmed`: the question about unsaved work was asked
    already; `length_unit` (`m`, `mm`): the unit of the lengths without a unit, not asked. True
    when the import is open as a new harness. Several files chosen in the dialog go to
    `import_many` (True when at least one was imported)."""
    if harness is None:
        start = str(window.store.path.parent) if window.store.path else ""
        chosen, _ = QFileDialog.getOpenFileNames(
            window, S.IMPORT_TOOL_TITLE, start, S.IMPORT_TOOL_FILTER
        )
        if not chosen:
            return False
        if len(chosen) > 1:
            results = import_many(window, chosen) or []
            return any(r.ok for r in results)
        harness = chosen[0]
    if not confirmed and not window.confirm_discard():
        return False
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
    while True:
        try:
            imported = _import_asking(window, path, templates, without, length_unit)
            if imported is None:
                window.show_message(S.IMPORT_LENGTH_CANCELLED.format(name=path.name))
                return False
            doc, notes = imported
        except MissingTemplatesError as exc:
            answer = ask_templates(window, path, exc.aliases, wrong=bool(templates))
            if answer is None:
                window.show_message(S.IMPORT_NEEDS_TEMPLATES.format(name=path.name))
                return False
            without = answer == WITHOUT
            templates = templates if isinstance(answer, str) else answer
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


def _missing_templates(files: Sequence[Path], extra: Sequence[str]) -> dict[Path, list[str]]:
    """The files of `files` whose templates files are not found (`find_templates`, also among
    `extra`), each with the templates that it needs. A file that cannot be read is left out: its
    import says why."""
    missing: dict[Path, list[str]] = {}
    for f in files:
        try:
            needed = templates_needed(f)
            if needed and not find_templates(f, needed, extra):
                missing[f] = needed
        except IMPORT_ERRORS:
            continue
    return missing


def ask_replace_files(window: QWidget, files: Sequence[Path], folder: Path) -> bool:
    """True when the person replaces the `.yml` files `files` that are in `folder` already."""
    more = bullets(_shown(list(files), folder))
    text = S.IMPORT_MANY_REPLACE.format(n=len(files), folder=folder)
    box = message_box(window, QMessageBox.Icon.Question, S.IMPORT_MANY_REPLACE_TITLE, text, more)
    go = box.addButton(S.REPLACE, QMessageBox.ButtonRole.AcceptRole)
    cancel = box.addButton(QMessageBox.StandardButton.Cancel)
    box.setDefaultButton(cancel)
    name_controls(box)
    box.exec()
    return box.clickedButton() is go


def show_summary(window: QWidget, results: Sequence[FileResult], folder: Path) -> None:
    """One box for many imports: each file with its count of notes, or why it was not imported;
    the notes of every file in its details."""
    done = sum(r.ok for r in results)
    failed = len(results) - done
    lines = [
        S.IMPORT_MANY_LINE_OK.format(
            file=r.source.name, output=r.output.name if r.output else "", n=len(r.notes)
        )
        if r.ok
        else S.IMPORT_MANY_LINE_FAILED.format(file=r.source.name, problem=r.problem)
        for r in results
    ]
    if failed:
        text = S.IMPORT_MANY_FAILED.format(done=done, n=len(results), folder=folder, failed=failed)
    else:
        text = S.IMPORT_MANY_TEXT.format(done=done, n=len(results), folder=folder)
    icon = QMessageBox.Icon.Warning if failed else QMessageBox.Icon.Information
    box = message_box(window, icon, S.IMPORT_MANY_TITLE, text, bullets(lines))
    details = []
    for r in results:
        found = (
            [
                (S.TEMPLATES_FOUND if len(r.templates) == 1 else S.TEMPLATES_FOUND_MANY).format(
                    files=", ".join(_place(f, r.source) for f in r.templates)
                )
            ]
            if r.templates
            else []
        )
        body = bullets([*found, *r.notes]) if r.ok else bullets([r.problem])
        details.append(f"{r.source.name}\n{body}" if body else r.source.name)
    box.setDetailedText("\n\n".join(details))
    name_controls(box)
    box.exec()


def import_many(
    window: FileCommands,
    files: Sequence[str | Path],
    folder: str | Path | None = None,
    length_unit: str | None = None,
) -> list[FileResult] | None:
    """File > Import > Harness from the tool format with several files (or folders): each into
    `<folder>/<name>.yml` (`hds.tool_import.import_tool_files`), then one summary. `folder`
    skips the folder dialog, `length_unit` the question about lengths without a unit. The open
    harness is not changed. Returns the result of each file; None when nothing was imported
    (Cancel)."""
    paths = [Path(f) for f in files]
    if folder is None:
        chosen = QFileDialog.getExistingDirectory(
            window, S.IMPORT_MANY_FOLDER, str(paths[0].parent) if paths else ""
        )
        if not chosen:
            return None
        folder = chosen
    out = Path(folder)
    try:
        sources = harness_files(paths)
    except IMPORT_ERRORS as exc:
        show_failed(window, exc)
        return None
    extra = remembered_templates()
    without = False
    chosen_templates: list[str] = []
    missing = _missing_templates(sources, extra)
    if missing:
        names = list(dict.fromkeys(a for needed in missing.values() for a in needed))
        text = S.TEMPLATES_MISSING_FILES_TEXT.format(files=len(missing), n=len(names))
        answer = ask_templates(
            window, next(iter(missing)), names, text=text, without_label=S.IMPORT_WITHOUT_TEMPLATES
        )
        if answer is None:
            window.show_message(S.IMPORT_MANY_CANCELLED)
            return None
        without = answer == WITHOUT
        chosen_templates = [] if isinstance(answer, str) else answer
    extra_templates = [*chosen_templates, *extra]

    misfits: list[tuple[str, str, int, int]] = []
    bare: list[tuple[str, str, str]] = []
    trial = import_tool_files(  # writes nothing: what to ask
        sources,
        out,
        extra_templates=extra_templates,
        without_templates=without,
        length_unit=length_unit,
        write=False,
        misfits=misfits,
        bare=bare,
    )
    by_position = bool(misfits) and ask_by_position(window, misfits)
    unit = length_unit
    if bare and unit is None:
        unit = ask_length_unit(window, bare)
        if unit is None:
            window.show_message(S.IMPORT_MANY_CANCELLED)
            return None
    there = [
        out / f"{r.source.stem}.yml"
        for r in trial
        if r.ok and (out / f"{r.source.stem}.yml").exists()
    ]
    if there and not ask_replace_files(window, there, out):
        window.show_message(S.IMPORT_MANY_CANCELLED)
        return None
    results = import_tool_files(
        sources,
        out,
        extra_templates=extra_templates,
        without_templates=without,
        length_unit=unit,
        by_position=by_position,
    )
    if chosen_templates and any(r.ok for r in results):
        settings().setValue(TEMPLATES_KEY, [str(Path(t)) for t in chosen_templates])
    done = sum(r.ok for r in results)
    window.show_message(S.IMPORT_MANY_DONE.format(done=done, n=len(results), folder=out))
    show_summary(window, results, out)
    return results


def _place(file: Path, harness: Path) -> str:
    """`file` as a path from the folder of `harness` when it is near it, else in full."""
    try:
        return Path(os.path.relpath(file, harness.parent)).as_posix()
    except ValueError:  # another drive (Windows)
        return str(file)


def open_tool_harness(window: FileCommands, path: Path) -> bool:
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
    window: FileCommands,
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
