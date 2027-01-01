# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""`blocks export` (roadmap R183, from `blocks_commands`): the drawings of the block diagram as
SVG, PNG or a PDF page, of the whole diagram or of a subsystem, with the changes since a Git
revision marked or a highlight drawn, and the options of the action."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from hds.cli.base import FAIL, OK, PROG, UsageError, _count_of, _err, _out
from hds.cli.blocks_base import FOLDER_HELP, _verification


def _blocks_export(folder: Path, diagram: Any, args: argparse.Namespace, errors: list[Any]) -> int:
    """`blocks export`, after the check of `cmd_blocks` (`errors`: the errors that it found):
    the options are checked, and a diagram with an error is not drawn."""
    from hds.blocks import FILE_NAME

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
    (a safety net for lines through bend points: the router keeps its lines apart, HF3-09), and
    for each line that passes behind a block because no way around was found (VAL3-01)."""
    if subsystem:
        return
    from hds.block_outputs import hidden_lines, shared_tracks

    for a, b, at in shared_tracks(diagram):
        _out(
            f"notice: {a} and {b} share a line at {at}: they read as one link. Move a block or "
            "a bend point."
        )
    for link, block, at in hidden_lines(diagram):  # VAL3-01, VAL3-03
        _out(
            f"notice: {link} passes behind {block} at {at}: it reads as a link to {block}. No "
            "way around was found; move a block (blocks that touch leave none) or a bend point."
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


def add_export_action(acts: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """The action `blocks export` and its options."""
    q = acts.add_parser("export", help="draw the block diagram as SVG and PNG (or PDF)")
    q.add_argument("folder", nargs="?", default=".", metavar="DIR", help=FOLDER_HELP)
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
