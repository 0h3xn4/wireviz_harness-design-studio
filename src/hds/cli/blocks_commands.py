# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The command `blocks` (the block diagram of a project folder) and `rename-connector`."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from hds.cli.base import FAIL, NOT_ALL_READ, OK, PROG, USAGE, UsageError, _count_of, _err, _out


# ---- the block diagram of a project -----------------------------------------------------------
def _blocks_folder(args: argparse.Namespace) -> Path:
    if getattr(args, "items", None) is not None:  # new-harness: IF ... [DIR]
        args.ids, args.folder = _ids_and_folder(args.items)
    folder = Path(args.folder)
    if not folder.is_dir():
        raise FileNotFoundError(f"There is no folder {folder}.")
    return folder


def _diagram(folder: Path, config_arg: str | None = None) -> Any:
    """The block diagram of the folder, with the types of its config folder (`--config`, else
    `DIR/config`; `config/types.json`)."""
    from hds.blocks import FILE_NAME, blocks_path, load_blocks, project_types

    path = blocks_path(folder)
    if not path.is_file():
        raise FileNotFoundError(
            f"There is no block diagram {FILE_NAME} in {folder}; a project has one, next to its "
            "harnesses (docs/BLOCKS_FORMAT.md)."
        )
    config_dir = Path(config_arg) if config_arg is not None else folder / "config"
    return load_blocks(path, project_types(config_dir if config_dir.is_dir() else None))


def _number_fields(diagram: Any) -> Any:
    """The names of the own fields of the kind number of a block type or an interface type of
    the types of `diagram` (`hds.yaml_words.blocks_words` does not judge them)."""
    types = diagram.types

    def numbers(kind: str, key: str) -> set[str]:
        defs = types.block_fields(key) if kind == "block" else types.interface_fields(key)
        return {f.name for f in defs if f.number}

    return numbers


def _library_devices(folder: Path, config_arg: str | None) -> tuple[list[str] | None, str]:
    """The device names of the connector library of the project, and why they are missing
    (None: the library links are not checked)."""
    from hds.config import LIBRARY_FILE, library_folder
    from hds.library import devices, load_library

    config_dir = Path(config_arg) if config_arg is not None else folder / "config"
    if config_arg is not None and not config_dir.is_dir():
        raise FileNotFoundError(f"There is no config folder {config_dir}.")
    if not config_dir.is_dir():
        return None, f"there is no config folder {config_dir}"
    lib_dir = library_folder(config_dir)
    if lib_dir is None:
        return None, f"{config_dir / LIBRARY_FILE} gives no library folder"
    if not lib_dir.is_dir():
        return None, f"there is no library folder {lib_dir}"
    return [d.name for d in devices(load_library(lib_dir))], ""


def _known_requirements(folder: Path, config_arg: str | None) -> tuple[tuple[str, ...] | None, str]:
    """The known requirement IDs of the project (`config/requirements.csv`), and why they are
    missing (None: the requirement IDs of the block diagram are not checked)."""
    from hds.reqs import LABEL, RequirementsError, load_requirements

    config_dir = Path(config_arg) if config_arg is not None else folder / "config"
    if config_arg is not None and not config_dir.is_dir():
        raise FileNotFoundError(f"There is no config folder {config_dir}.")
    try:
        known = load_requirements(config_dir if config_dir.is_dir() else None)
    except RequirementsError as exc:
        return None, str(exc).rstrip(".")
    if known is None:
        return None, f"there is no {LABEL}"
    return known.ids, ""


def cmd_blocks(args: argparse.Namespace) -> int:
    """`blocks check|list|export|verify|diff|rename|import-list|new-harness [DIR]`: the block
    diagram `system.blocks.yaml` of a project. Nothing is written into a harness `.yml`; only a
    rename changes the `mates_device` values of the sidecars that name the block, and
    new-harness writes new harness files (never over a file)."""
    from hds.blocks import FILE_NAME, Problem
    from hds.yaml_words import RULE_ID, blocks_words

    if args.action == "diff":  # a missing folder is a read error (2), not a change (1)
        return _blocks_diff(Path(args.folder), args)
    folder = _blocks_folder(args)
    diagram = _diagram(folder, getattr(args, "config", None))
    handler = {
        "verify": _blocks_verify,
        "rename": _blocks_rename,
        "import-list": _blocks_import_list,
        "new-harness": _blocks_new_harness,
        "list": _blocks_list,
    }.get(args.action)
    if handler is not None:
        return handler(folder, diagram, args)
    library: list[str] | None = None
    why = "no block names a library device"
    if diagram.library_links():
        library, why = _library_devices(folder, getattr(args, "config", None))
    requirements: tuple[str, ...] | None = None
    why_reqs = "no block or interface names a requirement ID"
    if diagram.items_with_reqs():
        requirements, why_reqs = _known_requirements(folder, getattr(args, "config", None))
    problems = diagram.check(library, requirements)
    errors = [p for p in problems if p.severity == "error"]
    if args.action == "check":  # and the words that YAML reads as something else (R167)
        text = (folder / FILE_NAME).read_text(encoding="utf-8")
        words = blocks_words(text, numbers=_number_fields(diagram))
        problems += [Problem("warning", RULE_ID, FILE_NAME, w.text) for w in words]
        warnings = len(problems) - len(errors)
        library_state = "checked" if library is not None else f"not checked ({why})"
        reqs_state = "checked" if requirements is not None else f"not checked ({why_reqs})"
        if args.json:
            data = {
                "file": FILE_NAME,
                "errors": len(errors),
                "warnings": warnings,
                "library": library_state,
                "requirements": reqs_state,
                "problems": [p.to_dict() for p in problems],
            }
            _out(json.dumps(data, indent=2, ensure_ascii=False))
        else:
            for p in problems:
                _out(p.text())
            _out(
                f"{FILE_NAME}: {_count_of(len(diagram.blocks), 'block')}, "
                f"{_count_of(len(diagram.subsystems), 'subsystem')}, "
                f"{_count_of(len(diagram.interfaces), 'interface')}; "
                f"{_count_of(len(errors), 'error')}, {_count_of(warnings, 'warning')}; "
                f"library links {library_state}"
                + (f"; requirement IDs {reqs_state}" if diagram.items_with_reqs() else "")
            )
        return FAIL if errors else OK
    # export
    if args.paper is not None and not args.pdf:
        raise UsageError("--paper is the sheet of the PDF: give it with --pdf.")
    if args.model is not None and (args.highlight or "").strip().casefold() != "not-built":
        raise UsageError("--model is the model of --highlight not-built: give it with that.")
    _output_is_a_folder(args.output)
    if errors:
        for p in errors:
            _err(p.text())
        _err(f"{FILE_NAME} is not drawn: fix the errors above (blocks check).")
        return FAIL
    return _blocks_drawings(folder, diagram, args)


def _blocks_list(folder: Path, diagram: Any, args: argparse.Namespace) -> int:
    """`blocks list`: the list as text or JSON, or written with `--export` (a `.ods` with the
    sheets Boundary NAME, R170); `--boundary NAME` lists one boundary."""
    from hds.block_boundary import folder_sheets
    from hds.block_outputs import list_json, list_text, write_list

    if args.export and args.json:
        raise UsageError(
            "--json writes to the standard output; the suffix of --export "
            "chooses the format of the file."
        )
    if args.boundary is not None:
        return _blocks_boundary(folder, diagram, args)
    if args.export:
        more: list[Any] = []  # a .ods adds the sheets Boundary NAME, with Built by (R170)
        why = ""
        if Path(args.export).suffix.lower() == ".ods":
            more, why = folder_sheets(folder, diagram)
        if why and more:
            _out(f"notice: Built by of the sheets Boundary may say not known: {why}.")
        _out(f"wrote {write_list(diagram, args.export, more)}")
    else:
        sys.stdout.write(list_json(diagram) if args.json else list_text(diagram))
    return OK


def _blocks_boundary(folder: Path, diagram: Any, args: argparse.Namespace) -> int:
    """`blocks list --boundary NAME` (roadmap R170): the links across the boundary of the
    subsystem NAME, with who builds them; a name that is no subsystem gives code 2."""
    from hds.block_boundary import boundary, folder_verification

    verification, why, unread = folder_verification(folder, diagram)
    try:
        found = boundary(diagram, args.boundary, verification, why, unread)
    except ValueError as exc:
        raise UsageError(f"--boundary {exc}") from exc
    if args.export:
        _out(f"wrote {found.write(args.export)}")
        _out(found.summary())
    else:
        sys.stdout.write(found.json() if args.json else found.text())
    return OK


def _output_is_a_folder(output: str | None) -> None:
    """`blocks export -o diagram.pdf`: -o names a folder; a name that ends in .svg, .png or .pdf
    and is no folder yet is refused with the options that write that file (HF6-21), so that no
    folder named like a file is made and no PDF is missing from a review."""
    suffix = Path(output).suffix.lower() if output else ""
    if suffix not in (".svg", ".png", ".pdf") or Path(output or "").is_dir():
        return
    kind = suffix[1:]
    raise UsageError(
        f"-o {output}: -o is the output folder, not a file name. For a {kind.upper()} give "
        f"--{kind} -o FOLDER (the file is named system.blocks.{kind}, or "
        f"system.blocks.NAME.{kind} with --subsystem). Nothing was written."
    )


def _change_marks(folder: Path, rev: str) -> Any:
    """`blocks export --mark-changes REV`: the marks of the changes of the block diagram since
    the Git revision REV (roadmap R73). Raises OSError or ValueError when Git or the revision
    cannot give them (then nothing is written)."""
    from hds.block_changes import change_marks, read_changes

    marks = change_marks(read_changes(folder, rev))
    if marks.all_new:  # every item is outlined: say why (HF5-27)
        _out(f"{rev} has no block diagram in this folder: every item is new.")
    renamed = f"{len(marks.renamed)} renamed, " if marks.renamed else ""  # HF7-26
    _out(
        f"marking the changes since {rev}: "
        f"{_count_of(len(marks.keys) - len(marks.renamed), 'item')} added or changed, {renamed}"
        f"{len(marks.removed)} removed" + (", the title changed" if marks.title else "")
    )
    return marks


def _highlight_faint(folder: Path, diagram: Any, args: argparse.Namespace) -> tuple[Any, str, Any]:
    """`blocks export --highlight WHAT` (roadmap R140): what the picture draws as it is (the rest
    faint, as the System tab draws it), the part of the file names that names the highlight
    ("highlight-power") and, for `changed:REV`, the marks of the changes (as Export picture… of
    Highlight > Changed since…, HF9-22). With `--subsystem` it counts what is on the page
    (HF9-08). Raises UsageError for a WHAT or --model that the project does not have, and
    OSError or ValueError when the harnesses (`not-built`, `kind:KIND`) or the revision
    (`changed:`) cannot be read (then nothing is written)."""
    from hds.block_highlight import (
        CHANGED,
        HARNESS_KIND,
        KIND_PREFIX,
        NOT_BUILT,
        faint_of,
        highlight_name,
        highlight_slug,
        kind_links,
        kinds_used,
        lit,
        page_line,
        parse_highlight,
        state_line,
        subsystem_lit,
    )

    verification = None
    if args.highlight.strip()[: len(KIND_PREFIX)].casefold() == KIND_PREFIX:  # R156
        verification = _verification(folder, diagram)
    kinds = kinds_used(verification) if verification is not None else ()
    try:
        hl = parse_highlight(
            args.highlight, diagram.types, kinds, [s.name for s in diagram.subsystems]
        )
    except ValueError as exc:
        raise UsageError(f"--highlight {exc}") from exc
    if hl.kind == CHANGED and args.mark_changes is not None:
        raise UsageError(
            f"--highlight {args.highlight} marks the changes since {hl.rev} itself: leave out "
            "--mark-changes."
        )
    model = args.model
    links = _not_built_links(folder, diagram, model) if hl.kind == NOT_BUILT else None
    if hl.kind == HARNESS_KIND and verification is not None:
        links = kind_links(verification, hl.harness_kind)
    changed: Any = ()
    marks = None
    if hl.kind == CHANGED:
        from hds.block_changes import change_marks, changed_keys, read_changes

        changes = read_changes(folder, hl.rev)
        changed, marks = changed_keys(changes), change_marks(changes)
        if marks.all_new:  # every item is outlined: say why (HF5-27)
            _out(f"{hl.rev} has no block diagram in this folder: every item is new.")
    got = lit(diagram, hl, links, changed)
    what = highlight_name(hl, diagram.types, model)
    line = state_line(hl, what, got)
    if args.subsystem is not None:  # the counts of the page (HF9-08)
        got_page = subsystem_lit(diagram, hl, args.subsystem, links, changed)
        line, got = page_line(hl, what, got_page, got), got_page
    _out(line)
    if not got.keys:  # every item faint: say why, the picture still says it (legend row)
        _out("notice: no item is in the highlight: every item is drawn faint.")
    return faint_of(got, line, what, hl), highlight_slug(hl, model), marks


def _not_built_links(folder: Path, diagram: Any, model: str | None) -> set[str]:
    """`--highlight not-built [--model MODEL]`: the links with no harness yet for MODEL (every
    model without it). Raises UsageError for a model that the project does not offer or that no
    block of the diagram is planned for (HF9-09: "not built yet for FM, 0 of 16 links" of a
    diagram that plans no FM unit reads "the FM is complete")."""
    from hds.block_highlight import open_links, planned_models
    from hds.blocks import FILE_NAME

    known = diagram.types.offered_models(m for b in diagram.blocks for m in b.models)
    if model is not None and model not in known:
        raise UsageError(f"--model: give one of {', '.join(known)}.")
    used = planned_models(diagram)
    if model is not None and model not in used:
        planned = ", ".join(used) if used else "none (no block has a model yet)"
        raise UsageError(
            f"--model {model}: no block of {FILE_NAME} is planned for {model}, so no link "
            f"needs it and nothing of it can be not built yet; the models of the diagram: "
            f"{planned}. Nothing was written."
        )
    return open_links(diagram, _verification(folder, diagram), model)


def _verification(folder: Path, diagram: Any) -> Any:
    """The harnesses of `folder` against `diagram` (`blocks verify`), for a highlight that the
    harnesses decide. Raises OSError or ValueError when a harness cannot be read."""
    from hds.block_verify import verify
    from hds.connection_list import load_views

    views = load_views(folder) if any(folder.glob("*.yml")) else []
    return verify(diagram, views)


def _blocks_drawings(folder: Path, diagram: Any, args: argparse.Namespace) -> int:
    """`blocks export`: write the drawings that the options choose (SVG and PNG by default),
    of the whole diagram or of `--subsystem`, into `-o` or the project folder; with
    `--mark-changes REV` the changes since that Git revision are marked and the file names say
    so (`system.blocks.changes-since-REV.svg`), with `--highlight WHAT` what the highlight leaves
    out is faint and the file names name it (both off by default)."""
    from hds.block_highlight import changes_slug
    from hds.block_outputs import subsystem_stem, write_drawing
    from hds.blocks import FILE_NAME

    stem = FILE_NAME.removesuffix(".yaml")
    if args.subsystem is not None:
        if diagram.subsystem(args.subsystem) is None:
            known = ", ".join(s.name for s in diagram.subsystems) or "none"
            raise UsageError(
                f"--subsystem {args.subsystem}: {FILE_NAME} has no subsystem of that name "
                f"(its subsystems: {known})."
            )
        stem = subsystem_stem(args.subsystem)
    marks = None
    if args.mark_changes is not None:
        try:
            marks = _change_marks(folder, args.mark_changes)
        except (OSError, ValueError) as exc:
            _err(f"{PROG} blocks export --mark-changes: {exc}")
            _err("Nothing was written: export without --mark-changes for a picture with no marks.")
            return FAIL
        # the name that Export picture with changes marked… of the System tab offers, so that
        # the marked picture never replaces the plain one (DOCS-06)
        stem += "." + changes_slug(args.mark_changes)
    faint = None
    if args.highlight is not None:
        try:
            faint, slug, changed_marks = _highlight_faint(folder, diagram, args)
        except (OSError, ValueError) as exc:  # a harness (not-built) or a revision (changed:)
            _err(f"{PROG} blocks export --highlight: {exc}")
            _err("Nothing was written: what the highlight keeps is not known.")
            return FAIL
        marks = changed_marks if changed_marks is not None else marks
        stem += "." + slug
    out = Path(args.output) if args.output else folder
    out.mkdir(parents=True, exist_ok=True)
    chosen = ((".svg", args.svg), (".png", args.png), (".pdf", args.pdf))
    suffixes = [s for s, on in chosen if on] or [".svg", ".png"]
    for suffix in suffixes:
        path = out / (stem + suffix)
        if suffix == ".pdf":
            _blocks_pdf(folder, diagram, path, args, marks, faint)
            continue
        written = write_drawing(diagram, path, subsystem=args.subsystem, marks=marks, faint=faint)
        _out(f"wrote {written}")
    _shared_notices(diagram, args.subsystem)
    return OK


def _shared_notices(diagram: Any, subsystem: str | None) -> None:
    """`blocks export` of the whole diagram: a notice for each pair of lines that share a track
    (a safety net for lines through bend points: the router keeps its lines apart, HF3-09)."""
    if subsystem:
        return
    from hds.block_outputs import shared_tracks

    for a, b, at in shared_tracks(diagram):
        _out(
            f"notice: {a} and {b} share a line at {at}: they read as one link. Move a block or "
            "a bend point."
        )


def _blocks_pdf(
    folder: Path,
    diagram: Any,
    path: Path,
    args: argparse.Namespace,
    marks: Any = None,
    faint: Any = None,
) -> None:
    """`blocks export --pdf`: one landscape page (A3 unless --paper A4) with the title line of
    the folder (project, file, Git revision, date); says how high its smallest text prints."""
    from hds.block_outputs import DEFAULT_PAPER, page_heading, write_pdf

    paper = args.paper or DEFAULT_PAPER
    heading = page_heading(folder, args.subsystem, harnesses=faint is not None and faint.harnesses)
    page = write_pdf(
        diagram,
        path,
        subsystem=args.subsystem,
        paper=paper,
        heading=heading,
        marks=marks,
        faint=faint,
    )
    _out(f"wrote {page.path} ({paper} landscape, smallest text {page.text_mm:.1f} mm)")


def _blocks_diff(folder: Path, args: argparse.Namespace) -> int:
    """`blocks diff [DIR] --since REV`: the subsystems, blocks and interfaces of the block
    diagram that were added, removed or changed since the Git revision REV
    (`hds.block_changes`), as text or written with `--export` (`.ods` or `.txt`). Code 0 when
    nothing changed, 1 for changes, 2 for wrong use or a diagram or revision that it cannot read
    (as `diff`)."""
    from hds.block_changes import SUFFIXES, read_changes, write_changes

    if args.export and Path(args.export).suffix.lower() not in SUFFIXES:
        raise UsageError(f"{Path(args.export).name}: diff writes an .ods or .txt file.")
    try:
        result = read_changes(folder, args.since)
    except (OSError, ValueError) as exc:  # 1 means "changed", so a read error is 2
        _err(f"{PROG} blocks: {exc}")
        return USAGE
    if args.export:
        _out(f"wrote {write_changes(result, args.export)}")
    sys.stdout.write(result.text())
    return FAIL if result.changed else OK


def _blocks_rename(folder: Path, diagram: Any, args: argparse.Namespace) -> int:
    """`blocks rename OLD NEW`: a block or a subsystem of system.blocks.yaml gets a new name,
    and each `mates_device: OLD` of the sidecars of the folder with it (not with --only-here).
    The list comes first; --dry-run writes nothing (roadmap R43)."""
    from hds import project_rename
    from hds.blocks import FILE_NAME, blocks_path, blocks_text

    old, new = args.old, args.new.strip()
    after = diagram.rename(old, new)
    if after == diagram:
        _out("nothing to change")
        return OK
    what = "subsystem" if diagram.subsystem(old) is not None else "block"
    _out(f"{FILE_NAME}: {what} {old} -> {new}")
    plan = project_rename.Plan() if args.only_here else project_rename.plan_device(folder, old, new)
    for line in plan.lines:
        _out(line)
    if args.only_here:
        _out("--only-here: the sidecars are left as they are")
    if args.dry_run:
        _out("dry run: nothing written")
        return OK
    path = blocks_path(folder)
    # the diagram and the sidecars as one step: all of them or, after a failure, none (CHK-B02)
    code = _write_all({path: blocks_text(after, path), **plan.writes})
    if code == OK:
        _lock_note(folder)
    return code


def _lock_note(folder: Path, harnesses: bool = False) -> None:
    """Say when a Workbench holds the block diagram of `folder` open (its lock file names it),
    as `changes` does for a harness (R175, CHKF-12): it reads the new files when it comes to
    the front, and a save there puts its change on the new file (CHKF-11)."""
    from hds.blocks import FILE_NAME, blocks_path
    from hds.files import FileLock

    holder = FileLock(blocks_path(folder)).holder()
    if holder is None:
        return
    what = "the new harnesses" if harnesses else "the new file"
    _err(
        f"note: {FILE_NAME} is open in a Workbench ({holder.describe()}); it reads {what} when "
        "it comes to the front, and a change saved there is put on the new file."
    )


def _write_all(writes: dict[Path, str]) -> int:
    """Write the files of a change that runs through the project as one step
    (`hds.files.write_files`) and say which were written; after a failure, say why and that
    nothing was changed (or which old contents are in their `.bak`). Code 0 or 1."""
    from hds.files import PairError, files_message, write_files

    try:
        written = write_files(writes)
    except PairError as exc:
        _err(f"{PROG} blocks: {files_message(exc)}")
        return FAIL
    for path in written:
        _out(f"wrote {path} (the old file is in {path.name}.bak)")
    return OK


def _blocks_import_list(folder: Path, diagram: Any, args: argparse.Namespace) -> int:
    """`blocks import-list FILE [DIR]`: read back a list in the layout of Export list (`.ods` or
    `.csv`) into system.blocks.yaml (roadmap R62). The list of the changes comes first;
    --dry-run writes nothing; the old file stays in system.blocks.yaml.bak. Blocks and
    interfaces that the file does not list stay, unless --remove. A rename of a block that
    harness sidecars name is offered, and made with --carry-renames, which changes those
    sidecars too (HF6-11). Code 0, or 3 when a row or a cell of the file was not read or a
    rename was held back (the list says which)."""
    from hds.block_import import BAK_BACK, ListImportError, import_list
    from hds.block_verify import built_by
    from hds.blocks import blocks_path, blocks_text
    from hds.connection_list import ProjectError, load_views

    source = Path(args.file)
    if not source.is_file():
        raise FileNotFoundError(f"There is no list {source}.")

    def harnesses(d: Any, ids: Sequence[str]) -> dict[str, tuple[str, ...]]:
        try:  # the harnesses of a moved or removed link are named (HF4-17)
            return built_by(d, load_views(folder), ids)
        except (ProjectError, OSError, ValueError):
            return {}

    try:
        result = import_list(
            diagram,
            source,
            folder,
            remove=args.remove,
            built_by=harnesses,
            carry=args.carry_renames,
        )
    except ListImportError as exc:
        raise UsageError(str(exc)) from exc
    sys.stdout.write(result.text(BAK_BACK))  # no Undo on the command line (HF7-27)
    if args.dry_run:
        _out("dry run: nothing written")
    elif result.changed:
        from hds.files import PairError, files_message, write_files

        path = blocks_path(folder)
        bak = path.with_name(path.name + ".bak")
        replaced = bak.is_file()  # one .bak level: say that the one before is gone (HF4-22)
        # the diagram and the sidecars of a carried rename (HF6-11) as one step (CHK-B02)
        writes = {path: blocks_text(result.after, path)}
        if result.files is not None:
            writes.update(result.files.writes)
        try:
            written = write_files(writes)
        except PairError as exc:
            _err(f"{PROG} blocks: {files_message(exc)}")
            return FAIL
        more = "; the .bak of the change before was replaced" if replaced else ""
        _out(f"wrote {path} (the old file is in {bak.name}{more})")
        for other in written:
            if other != path:
                _out(f"wrote {other}")
        _lock_note(folder)
    return NOT_ALL_READ if result.notes or result.held else OK


def cmd_rename_connector(args: argparse.Namespace) -> int:
    """`rename-connector HARNESS OLD NEW`: connector OLD of the harness gets the name NEW (in
    its `.yml` and its sidecar), and each `mates_connector: OLD` of the other sidecars of the
    folder that names this harness (`mates_harness`) with it (not with --only-here). The list
    comes first; --dry-run writes nothing (roadmap R43)."""
    from hds import project_rename
    from hds.yaml_writer import HarnessDoc

    path = Path(args.harness)
    if not path.is_file():
        raise FileNotFoundError(f"There is no harness {path}.")
    doc = HarnessDoc.load(path)
    old, new = args.old, args.new.strip()
    if old not in doc.connectors:
        raise UsageError(f"{path.name} has no connector {old}.")
    doc.rename_connector(old, new)
    if new == old:
        _out("nothing to change")
        return OK
    _out(f"{path.name}: connector {old} -> {new}")
    plan = (
        project_rename.Plan()
        if args.only_here
        else project_rename.plan_connector(path.parent, path.stem, old, new)
    )
    for line in plan.lines:
        _out(line)
    if args.only_here:
        _out("--only-here: the other sidecars are left as they are")
    if args.dry_run:
        _out("dry run: nothing written")
        return OK
    doc.save(path)
    project_rename.apply(plan)
    return OK


def _ids_and_folder(items: list[str]) -> tuple[list[str], str]:
    """`blocks new-harness [IF ...] [DIR]`: the last word is the project folder when it is a
    folder, else the folder is this one."""
    if items and Path(items[-1]).is_dir():
        return items[:-1], items[-1]
    return list(items), "."


def _blocks_new_harness(folder: Path, diagram: Any, args: argparse.Namespace) -> int:
    """`blocks new-harness IF ... | --not-built [--model MODEL] [DIR] [--dry-run]`: a new
    harness for each interface, made as New harness… makes one (the end connectors of the
    library devices, harness.kind and harness.implements, no wire), each in its own file with
    the next free name; a link already built for the kind is left out (roadmap R70)."""
    from hds.block_harness import (
        NewHarnessError,
        batch_rows,
        kinds_of_harnesses,
        make_harnesses,
        project_library,
        taken_names,
    )
    from hds.block_verify import verify
    from hds.blocks import FILE_NAME
    from hds.connection_list import load_views

    if args.ids and args.not_built:
        raise UsageError("give the interface ids (IF-1 IF-2 ...) or --not-built, not both.")
    if not args.ids and not args.not_built:  # DOCS-46: the other mistake, its own words
        raise UsageError("give the interface ids (IF-1 IF-2 ...) or --not-built (one of them).")
    errors = [p for p in diagram.check() if p.severity == "error"]
    if errors:
        for p in errors:
            _err(p.text())
        _err(f"{FILE_NAME} has errors: fix them first (blocks check).")
        return FAIL
    known = diagram.types.offered_kinds()
    if args.model is not None and args.model not in known:
        raise UsageError(f"--model: give one of {', '.join(known)}.")
    views = load_views(folder) if any(folder.glob("*.yml")) else []
    try:
        rows = batch_rows(
            diagram,
            verify(diagram, views),
            kinds_of_harnesses(views),
            taken_names(folder),
            args.ids or None,
            args.model,
            known,
        )
        config = Path(args.config) if args.config is not None else None
        made = make_harnesses(
            diagram, folder, rows, project_library(folder, config), dry_run=args.dry_run
        )
    except NewHarnessError as exc:
        raise UsageError(str(exc)) from exc
    for r in rows:
        if not r.tick:
            _out(f"{r.label}: left out, {r.note}")
    verb = "would write" if args.dry_run else "wrote"
    for m in made:
        _out(f"{verb} {m.path} ({m.interface}, kind {m.kind or 'not set'})")
    if not made:
        _out("nothing to make: every link is built" if rows else "no link to make")
    elif args.dry_run:
        _out("dry run: nothing written")
    else:
        _lock_note(folder, harnesses=True)
    return OK


def _blocks_verify(folder: Path, diagram: Any, args: argparse.Namespace) -> int:
    """`blocks verify [DIR]`: the harnesses of the folder against the planned block diagram.
    Exit code 1 when the diagram has an error (`blocks check`), a harness cannot be read, or a
    harness that implements an interface explicitly has a problem with it (an error finding);
    the other findings are warnings and an open interface is work to do, not a fault."""
    from hds.block_verify import verify
    from hds.blocks import FILE_NAME
    from hds.connection_list import load_views

    errors = [p for p in diagram.check() if p.severity == "error"]
    if errors:
        for p in errors:
            _err(p.text())
        _err(f"{FILE_NAME} is not verified: fix the errors above (blocks check).")
        return FAIL
    model = getattr(args, "model", None)
    known = diagram.types.offered_models(m for b in diagram.blocks for m in b.models)
    if model is not None and model not in known:
        raise UsageError(f"--model: give one of {', '.join(known)}.")
    if args.dry_run and not args.tie:
        raise UsageError("--dry-run goes with --tie.")
    if args.tie and args.json:
        raise UsageError("--tie lists what it writes as text: give it without --json.")
    views = load_views(folder)
    result = verify(diagram, views)
    sys.stdout.write(result.json(args.model) if args.json else result.text(args.model))
    if args.tie:
        _blocks_tie(folder, diagram, views, result, args.dry_run)
    return FAIL if result.errors else OK


def _blocks_tie(folder: Path, diagram: Any, views: Any, result: Any, dry_run: bool) -> None:
    """`blocks verify --tie`: write `harness.implements` into the sidecars of the harnesses that
    the diagram ties by interface name only (roadmap R54); the list comes first, --dry-run
    writes nothing. A harness that cannot be tied without doubt is listed and left."""
    from hds import project_rename
    from hds.block_tie import offer_ties

    offer = offer_ties(folder, diagram, views, result)
    if not offer.ties and not offer.left:
        _out("tie by id: every harness is tied by id already, or by nothing")
        return
    _out("tie by id:")
    for line in offer.lines:
        _out(f"  {line}")
    if dry_run:
        _out("dry run: nothing written")
        return
    written = project_rename.apply(offer.plan)
    if written:
        n = len(written)
        _out(f"tied {n} harness{'' if n == 1 else 'es'} by id (each sidecar has a .bak copy)")


def add_blocks_parser(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """The command `blocks` and its actions."""
    p = sub.add_parser(
        "blocks",
        help="check, list, draw and compare the block diagram of a project (system.blocks.yaml)",
    )
    acts = p.add_subparsers(dest="action", metavar="action", required=True)
    folder_help = "the project folder that holds system.blocks.yaml (default: this folder)"
    q = acts.add_parser("check", help="check the block diagram; exit with code 1 on an error")
    q.add_argument("folder", nargs="?", default=".", metavar="DIR", help=folder_help)
    q.add_argument(
        "--config",
        metavar="DIR",
        help="the config folder whose library.json gives the library and whose requirements.csv "
        "lists the known requirement IDs (default: DIR/config)",
    )
    q.add_argument("--json", action="store_true", help="the result as JSON")
    q = acts.add_parser("list", help="list the blocks and the interfaces")
    q.add_argument("folder", nargs="?", default=".", metavar="DIR", help=folder_help)
    q.add_argument(
        "--export", metavar="FILE", help="write the list to a .txt, .csv, .ods or .json file"
    )
    q.add_argument("--json", action="store_true", help="the list as JSON on the standard output")
    q.add_argument(
        "--boundary",
        metavar="NAME",
        help="list only the links across the boundary of the subsystem NAME (one block inside it, "
        "at any depth, one outside), with their lines, requirements and harnesses: the ICD",
    )
    q = acts.add_parser("export", help="draw the block diagram as SVG and PNG (or PDF)")
    q.add_argument("folder", nargs="?", default=".", metavar="DIR", help=folder_help)
    q.add_argument("--svg", action="store_true", help="write system.blocks.svg")
    q.add_argument("--png", action="store_true", help="write system.blocks.png")
    q.add_argument(
        "--pdf",
        action="store_true",
        help="write system.blocks.pdf: one landscape page for a review, with a title line "
        "(project, file, Git revision, date)",
    )
    q.add_argument(
        "--paper",
        choices=("A3", "A4"),
        help="the sheet of the PDF (default: A3)",
    )
    q.add_argument(
        "-o",
        "--output",
        metavar="OUT",
        help="the output folder (default: DIR); the files are named system.blocks.svg, .png, .pdf",
    )
    q.add_argument(
        "--subsystem",
        metavar="NAME",
        help="draw only this subsystem, with the blocks outside it that it has interfaces with "
        "(system.blocks.NAME.svg and .png, or .pdf)",
    )
    q.add_argument(
        "--mark-changes",
        metavar="REV",
        help="for a review: outline the subsystems, blocks and links added or changed since the "
        "Git revision REV (a tag such as v2, a branch or a commit) and name what was removed in "
        "a legend line (as blocks diff --since; off by default); the files are named "
        "system.blocks.changes-since-REV.svg, .png, .pdf, so the plain picture stays",
    )
    q.add_argument(
        "--highlight",
        metavar="WHAT",
        help="for a review: draw what the Highlight menu of the System tab would leave out faint "
        "and name the highlight under the title, in the PDF title line and in the file names "
        "(system.blocks.highlight-power.svg). WHAT: an interface type of the project (power; "
        "several with commas: power,data; type:KEY for a type whose key is one of the words), "
        "not-built, field-empty, redundant, req:ID, changed:REV, kind:KIND (the links that "
        "the harnesses of a harness kind build: kind:Bench) or boundary:NAME (the links across "
        "the boundary of a subsystem; off by default)",
    )
    q.add_argument(
        "--model",
        metavar="MODEL",
        help="with --highlight not-built: the links not built yet for this model (default: "
        "every model): FM, EM, QM, Flatsat or a model of config/types.json",
    )
    q = acts.add_parser(
        "verify",
        help="compare the harnesses of the folder with the planned interfaces of the diagram",
    )
    q.add_argument("folder", nargs="?", default=".", metavar="DIR", help=folder_help)
    q.add_argument(
        "--model",
        metavar="MODEL",
        help="show the state for this model only (default: every model): FM, EM, QM, Flatsat or "
        "a model of config/types.json",
    )
    q.add_argument("--json", action="store_true", help="the result as JSON")
    q.add_argument(
        "--tie",
        action="store_true",
        help="write harness.implements into the sidecar of each harness that is tied to its "
        "interfaces by name only, so the tie no longer depends on names (the list comes first)",
    )
    q.add_argument("--dry-run", action="store_true", help="with --tie: show what would change only")
    q = acts.add_parser(
        "diff",
        help="list the subsystems, blocks and interfaces that changed since a Git revision; "
        "exit with code 1 on a change",
    )
    q.add_argument("folder", nargs="?", default=".", metavar="DIR", help=folder_help)
    q.add_argument(
        "--since",
        required=True,
        metavar="REV",
        help="the Git revision (a tag, a branch or a commit) to compare with",
    )
    q.add_argument("--export", metavar="FILE", help="also write the changes to a .ods or .txt file")
    q = acts.add_parser(
        "rename",
        help="rename a block or a subsystem, and each mates_device that names it in the sidecars "
        "of the folder (the list comes first)",
    )
    q.add_argument("old", metavar="OLD", help="the name of the block or subsystem now")
    q.add_argument("new", metavar="NEW", help="its new name")
    q.add_argument("folder", nargs="?", default=".", metavar="DIR", help=folder_help)
    q.add_argument("--config", metavar="DIR", help="the config folder (default: DIR/config)")
    q.add_argument(
        "--only-here",
        action="store_true",
        help="rename in system.blocks.yaml only; the sidecars keep the old name",
    )
    q.add_argument("--dry-run", action="store_true", help="show what would change only")
    q = acts.add_parser(
        "import-list",
        help="read back a block list changed in a spreadsheet (.ods or .csv in the layout of "
        "blocks list --export); the list of the changes comes first",
    )
    q.add_argument("file", metavar="FILE", help="the .ods or .csv list")
    q.add_argument("folder", nargs="?", default=".", metavar="DIR", help=folder_help)
    q.add_argument("--config", metavar="DIR", help="the config folder (default: DIR/config)")
    q.add_argument(
        "--remove",
        action="store_true",
        help="remove the blocks and interfaces that the file does not list (without it, they stay)",
    )
    q.add_argument(
        "--carry-renames",
        action="store_true",
        help="rename a block that harness sidecars name (mates_device) and change those "
        "sidecars too, as blocks rename does (without it, the rename is only offered)",
    )
    q.add_argument("--dry-run", action="store_true", help="show what would change only")
    q = acts.add_parser(
        "new-harness",
        help="make a new harness for each interface (its end connectors from the library, "
        "harness.kind and harness.implements, no wire), each in a new file",
        usage=f"{PROG} blocks new-harness [IF ...] [DIR] [--not-built] [--model MODEL] "
        "[--config DIR] [--dry-run]",
    )
    q.add_argument(
        "items",
        nargs="*",
        metavar="IF",
        help="the interface ids (IF-1 IF-2 ...), then optionally DIR, the project folder "
        "(default: this folder)",
    )
    q.add_argument(
        "--not-built",
        action="store_true",
        help="every interface that no harness of the kind builds yet (with --model: every "
        "interface that the model needs)",
    )
    q.add_argument(
        "--model",
        metavar="MODEL",
        help="the kind of the new harnesses (default: the model the link needs that is not "
        "built yet): FM, EM, QM, Flatsat or a model or harness kind of config/types.json",
    )
    q.add_argument("--config", metavar="DIR", help="the config folder (default: DIR/config)")
    q.add_argument("--dry-run", action="store_true", help="show what would be written only")
    p.set_defaults(fn=cmd_blocks)


def add_rename_connector_parser(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """The command `rename-connector`."""
    p = sub.add_parser(
        "rename-connector",
        help="rename a connector of a harness, and each mates_connector of the other sidecars "
        "of the folder that names it (mates_harness; the list comes first)",
    )
    p.add_argument("harness", metavar="HARNESS", help="the harness .yml")
    p.add_argument("old", metavar="OLD", help="the name of the connector now")
    p.add_argument("new", metavar="NEW", help="its new name")
    p.add_argument(
        "--only-here",
        action="store_true",
        help="rename in this harness only; the other sidecars keep the old name",
    )
    p.add_argument("--dry-run", action="store_true", help="show what would change only")
    p.set_defaults(fn=cmd_rename_connector)
