# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The command `export` (roadmap R183, from `harness_commands`): the diagram, BOM, harness plan,
rule report and provenance of a harness in one go, the PDF for the cable maker, the overview PDF
and the label list; `--check`, `--project` and `--release`, and the options of the command."""

from __future__ import annotations

import argparse
import signal
import threading
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Any

from hds.cli.base import (
    FAIL,
    OK,
    PROG,
    USAGE,
    UsageError,
    _err,
    _input,
    _out,
)
from hds.cli.harness_base import _config_of, _config_used, _view

if TYPE_CHECKING:
    from hds.adapter import HarnessView

# the papers of `export --pdf` (`hds.harness_pdf.SHEETS`)
SHEET_NAMES = ("A0", "A1", "A2", "A3", "A4")
#: the exit code of `export --project` stopped with Ctrl+C (V645-S-06), as a shell gives a
#: program ended by it
STOPPED = 130
STOPPING = (
    "Stopping (Ctrl+C): the harnesses that are being exported are finished, no other is started."
)
STOPPED_NOTE = (
    "Stopped (Ctrl+C): {n} of {total} harness{es} not exported; {their} outputs are as they "
    "were. Run the command again to export {them}."
)
DOT_ONCE_FROM_NOW = (
    "Graphviz dot was stopped on both tries for {n} harnesses: the drawing of each of the rest is "
    "tried once only."
)


def export_check(args: argparse.Namespace) -> int:
    """`export --check`: compare the provenance file of the output folder with the inputs as
    they are now and with the outputs, and name the "no new row" warning (HF8-18). Draws nothing."""
    from hds.adapter import config_for
    from hds.export import check_lines
    from hds.meta import load_meta, meta_path_for
    from hds.project_status import checked_outputs
    from hds.provenance import input_files, provenance_path

    yml = _input(args.file)
    if args.meta is not None and not Path(args.meta).is_file():
        raise FileNotFoundError(f"There is no meta file {args.meta}.")
    meta = Path(args.meta) if args.meta is not None else meta_path_for(yml)
    sidecar = load_meta(meta)
    config = config_for(folder := _config_of(args, _out), sidecar)  # the files of its kind
    out_dir = Path(args.output) if args.output else yml.parent
    prov = provenance_path(out_dir, yml.stem)
    if not prov.is_file():
        _out(f"{prov}: there is no provenance file. Export first.")
        return FAIL
    # also the outputs of an export that the provenance file does not list (V645-S-05)
    result = checked_outputs(prov, input_files(yml, meta, config, meta=sidecar))
    for line in check_lines(result, yml, out_dir, meta, folder, bool(sidecar.changes)):
        _out(line)
    return OK if result.ok else FAIL


def _say_refused(refused: Sequence[str], yml: Path, out_dir: Path, view: HarnessView) -> None:
    """Why the export of `yml` wrote nothing: the outputs `refused` were changed after the last
    export (a plan with written results, with the reason that they are not carried over)."""
    from hds.ods import written_results

    for name in refused:
        written = written_results(out_dir / name) if name == f"{yml.stem}.ods" else 0
        if written:
            _err(
                f"{PROG} export: {out_dir / name} holds {written} written test "
                f"result{'' if written == 1 else 's'}."
            )
            why = _not_carried(out_dir, view)
            if why:  # the real reason, not only "changed" (V645-U-01)
                _err(f"{PROG} export: its results are not carried over: {why}.")
        else:
            _err(f"{PROG} export: {out_dir / name} was changed after the last export.")
    _err(
        f"{PROG} export: nothing written. Export again with --force to replace the changed "
        "file(s); a plan that people filled in is then kept as "
        f"{yml.stem}.results-<date>.ods. Save a copy of any other changed file first."
    )
    if any(name == f"{yml.stem}.ods" for name in refused):
        _err(
            f"{PROG} export: `{PROG} plan {yml} --retest` lists the tests to repeat "
            "(new, changed and gone), before or after the export."
        )


def _not_carried(out_dir: Path, view: HarnessView) -> str:
    """Why the export does not carry the written results of the plan of `view` over
    (`hds.ods.carry_reason`, V645-U-01); empty when it cannot tell."""
    from hds.ods import carry_reason

    try:
        return carry_reason(out_dir, view)
    except (OSError, ValueError):
        return ""


def cmd_export(args: argparse.Namespace) -> int:
    from hds.export import export_harness

    _pdf_usage(args)
    if args.project is not None:
        return export_project(args)
    if args.file is None:
        raise UsageError("Give a harness file or --project DIR.")
    if args.all:
        raise UsageError("--all goes with --project only.")
    if args.check:
        if args.strict or args.force or args.release or args.overview_pdf or args.labels:
            raise UsageError(
                "--check does not go with --strict, --release, --force, --overview-pdf or --labels."
            )
        return export_check(args)
    view = _view(args, _out)
    yml = Path(args.file)
    out_dir = Path(args.output) if args.output else yml.parent
    result = export_harness(
        yml,
        out_dir,
        view=view,
        force=args.force,
        overview_pdf=args.overview_pdf,
        pdf=args.pdf,
        paper=_paper(args),
        overview_paper=_paper(args),
        labels=args.labels,
        dot_retry=True,  # a stopped dot is tried once more (R200)
    )
    if result.refused:
        _say_refused(result.refused, yml, out_dir, view)
        return FAIL
    if result.kept is not None:
        _out(f"kept a copy of the old plan as {result.kept}")
    for line in result.warnings:
        _err(line)
    _wrote_lines(result, yml.stem)
    _config_used(view)
    for problem in result.plan_problems:
        _err(f"plan check: {problem}")
    for f in result.failed:
        _err(f"{PROG} export: {f}")
    if result.rules is not None and result.open_errors:
        n = result.open_errors
        _err(
            f"design rules: {n} open error(s), see {out_dir / (yml.stem + '.drc.txt')}"
            + (" (--strict: code 1)" if args.strict else " (export goes on)")
        )
    if args.release and not export_release(result):
        return FAIL
    if not result.ok:
        return FAIL
    return FAIL if args.strict and result.open_errors else OK


def _pdf_usage(args: argparse.Namespace) -> None:
    """`--paper` goes with `--pdf` or `--overview-pdf`; `--check` writes no PDF (R91, VIS4-07)."""
    if args.paper is not None and not (args.pdf or args.overview_pdf):
        raise UsageError("--paper is the sheet of the PDF: give it with --pdf or --overview-pdf.")
    if args.check and args.pdf:
        raise UsageError("--check writes nothing: it does not go with --pdf.")


def _paper(args: argparse.Namespace) -> str:
    from hds.harness_pdf import DEFAULT_SHEET

    return str(args.paper or DEFAULT_SHEET)


def _wrote_lines(result: Any, stem: str) -> None:
    """`wrote ...` for each output; a plan kept (HF6-03) or rewritten (HF7-04) says so."""
    for p in result.outputs:
        _out(result.plan_line(p) or f"wrote {_wrote(p, result)}")


def _wrote(path: Path, result: Any) -> str:
    """The written file; the PDF for print with its paper, pages and smallest text (R91)."""
    sheet = result.sheet
    return sheet.line() if sheet is not None and path == sheet.path else str(path)


CARRIES = "the export carries them over into the new plan"  # HF7-04


def _refused_hints(done: Sequence[Any], folder: Path) -> None:
    """`export --project`: what to do when an output changed after the last export stopped a
    harness; a filled-in plan names the retest list too (UPG-06)."""
    if any(d.result is not None and d.result.refused for d in done):
        _err(
            f"{PROG} export: export again with --force to replace the changed file(s); a plan "
            "that people filled in is then kept as <stem>.results-<date>.ods. Save a copy of any "
            "other changed file first."
        )
    if any(d.result is not None and f"{d.result.stem}.ods" in d.result.refused for d in done):
        _err(_retest_hint(folder))


def _retest_hint(folder: Path) -> str:
    """UPG-06: a filled-in plan stops `export --project` (also after an update alone, which makes
    every output stale): the person should see which tests to repeat before `--force` hands out
    blank plans (R180)."""
    return (
        f"{PROG} export: `{PROG} plan --retest --project {folder}` lists the tests to repeat in "
        "each harness (new, changed and gone), before or after the export; after an update of "
        "the program alone it lists none."
    )


def _project_check(listing: Any) -> int:
    """`export --project DIR --check`: the list only; code 1 when a harness needs an export or
    cannot be read. The harnesses that cannot be read are named apart from those that need an
    export, and a plan with written test results says that the export needs `--force` (HF5-18),
    unless the export carries them over into the new plan (a change of the change register only,
    HF7-04: the decision of `export`)."""
    for item in listing.items:
        notes = list(item.notes)
        if item.needed and (item.filled or item.typed):
            notes.append(item.plan_note(CARRIES))
        why = f" ({'; '.join(notes)})" if notes else ""
        _out(f"{item.file}: {item.state}{why}")
    n = len(listing.items)
    need = [i.file for i in listing.items if i.needed]
    unreadable = [i.file for i in listing.items if not i.readable]
    if not need and not unreadable:
        _out(f"All {n} harness(es) are current{listing.unmoved_note()}.")
        return OK
    parts = []
    if need:
        parts.append(f"{len(need)} of {n} harness(es) need an export: {', '.join(need)}")
    if unreadable:
        parts.append(f"{len(unreadable)} cannot be read: {', '.join(unreadable)}")
    current = n - len(need) - len(unreadable)
    _out("; ".join(parts) + f". {current} of {n} are current{listing.unmoved_note()}.")
    if any(i.needed and i.filled and i.guarded for i in listing.items):
        _out(_retest_hint(listing.folder))
    return FAIL


def export_project(args: argparse.Namespace) -> int:
    """`export --project DIR`: export each harness of the folder whose outputs are not current
    (`hds.project_export`), one line each, then a summary. Code 1 when one could not be read or
    exported or refused to replace a changed output (and with `--strict` / `--release` as for
    one file, over every harness of the folder)."""
    from hds.export import ExportBusy
    from hds.project_export import ProjectError, export_item, list_project

    if args.file is not None:
        raise UsageError("Give a harness file or --project DIR, not both.")
    if args.meta is not None:
        raise UsageError("--meta does not go with --project: each harness has its own sidecar.")
    if args.check and (
        args.strict or args.force or args.release or args.all or args.overview_pdf or args.labels
    ):
        raise UsageError(
            "--check does not go with --strict, --release, --force, --all, --overview-pdf or "
            "--labels."
        )
    try:
        listing = list_project(args.project, args.config, args.output)
    except ProjectError as exc:
        _err(f"{PROG} export: {exc}")
        return USAGE
    if args.check:
        return _project_check(listing)
    _out(f"config folder: {listing.config}" if listing.config else "config folder: none")
    try:
        done = _export_items(args, listing, export_item)
    except ExportBusy as exc:  # another export writes into an output folder (V645-S-05)
        _err(f"{PROG} export: {exc}")
        return FAIL
    _out(listing.summary(done))
    _refused_hints(done, listing.folder)
    stopped = [d for d in done if d.stopped]
    if stopped:
        n, total = len(stopped), len(done)
        one = n == 1
        _err(
            STOPPED_NOTE.format(
                n=n,
                total=total,
                es="" if total == 1 else "es",
                their="its" if one else "their",
                them="it" if one else "them",
            )
        )
        return STOPPED
    bad = any(d.failed for d in done)
    if args.strict and any(d.open_errors for d in done):
        _err("design rules: open errors (--strict: code 1)")
        bad = True
    if args.release and not _project_release(done):
        bad = True
    return FAIL if bad else OK


def _export_items(args: argparse.Namespace, listing: Any, export_item: Any) -> list[Any]:
    """Export each harness of `listing` (`export_item`), one line each with its warnings under
    it; the line of a second try comes before the line of its harness (CHKH-12). After
    `DOT_RETRY_HARNESSES` harnesses whose drawing was stopped on both tries, the rest are tried
    once (CHKH-02). The rules of all harnesses read the other harnesses of the folder once
    (`folder_run`, SPD-04): the export writes none of them. A few harnesses are exported at the
    same time (`hds.project_export.export_items`, SPD-07); the lines come in the order of the
    list, as one after another."""
    from hds.drc import folder_run

    with folder_run(), _ctrl_c() as stop:
        return _export_each(args, listing, export_item, stop)


@contextmanager
def _ctrl_c() -> Iterator[threading.Event]:
    """An event that Ctrl+C sets while the block runs, in place of a KeyboardInterrupt in the
    middle of the export (V645-S-06): the harnesses that run end as they are and their lines
    are printed, no other starts. Only the main thread can catch the signal: elsewhere the
    event is never set."""
    stop = threading.Event()
    if threading.current_thread() is not threading.main_thread():
        yield stop
        return

    def caught(_signum: int, _frame: Any) -> None:
        if not stop.is_set():
            _err(STOPPING)
        stop.set()

    before = signal.signal(signal.SIGINT, caught)
    try:
        yield stop
    finally:
        signal.signal(signal.SIGINT, before)


def _export_each(
    args: argparse.Namespace, listing: Any, export_item: Any, stop: threading.Event | None = None
) -> list[Any]:
    """`_export_items` (within `folder_run`); `stop`: no harness starts once it is set."""
    from hds.project_export import DOT_RETRY_HARNESSES, export_items

    options: dict[str, Any] = {
        "config": listing.config,
        "force": args.force,
        "every": args.all,
        "rules": args.strict or args.release,
        "overview_pdf": args.overview_pdf,
        "pdf": args.pdf,
        "paper": _paper(args),
        "overview_paper": _paper(args),
        "labels": args.labels,
    }
    exported = export_items(listing.items, export=export_item, stop=stop, **options)
    done = []
    twice = 0  # harnesses whose drawing was stopped on both tries
    for one in exported:
        d, item = one.done, one.done.item
        done.append(d)
        retried = d.result.dot_retried if d.result is not None else ""
        if retried:  # as it happened: the try, then the harness
            _err(retried)
        (_err if d.failed else _out)(d.line(listing.folder))
        if d.result is None:
            continue
        for line in d.result.warnings:
            if line != retried:
                _err(f"  {line}")
        if one.retry and d.result.dot_stopped:
            twice += 1
            if twice == DOT_RETRY_HARNESSES and item is not listing.items[-1]:
                _err(DOT_ONCE_FROM_NOW.format(n=twice))
    return done


def _project_release(done: Sequence[Any]) -> bool:
    """`export --project --release`: print the open release blockers of every harness (exported
    or skipped). False while one is open or the rules of an exported harness did not run."""
    good = True
    for d in done:
        rc = d.release_check
        if rc is None and not d.failed:
            _err(f"release check: {d.item.file}: the design rules did not run")
            good = False
        elif rc is not None and not rc.ready:
            for b in rc.blockers:
                _err(f"release check: {d.item.file}: {b.line()}")
            good = False
        if rc is not None:
            for w in rc.warnings:  # block nothing (review entry 1 of 6.38.0)
                _err(f"release check: {d.item.file}: WARNING {w}")
    return good


def export_release(result: Any) -> bool:
    """`export --release`: print the open release blockers. False while one is open, or when
    the rules could not run."""
    rc = result.release
    if rc is None:
        _err("release check: the design rules did not run, so the release check cannot pass")
        return False
    if not rc.ready:
        _err(f"release check: {len(rc.blockers)} blocker(s) (--release: code 1)")
        for b in rc.blockers:
            _err(f"  {b.line()}")
    for w in rc.warnings:  # block nothing (review entry 1 of 6.38.0)
        _err(f"release check: WARNING {w}")
    return bool(rc.ready)


def add_export_parser(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """The command `export` and its options."""
    p = sub.add_parser(
        "export", help="diagram, BOM, harness plan, rule report and provenance in one go"
    )
    p.add_argument("file", nargs="?", help="the WireViz .yml file")
    p.add_argument("--meta", help="the sidecar (default: <file>.meta.yaml next to it)")
    p.add_argument(
        "--config",
        help="the config folder (default: config/ next to the harness file, or in DIR with "
        "--project, when it exists; --config none: no config folder)",
    )
    p.add_argument(
        "-o",
        "--output",
        help="output folder (default: next to the file; with --project: the folder of the last "
        "export of each harness)",
    )
    p.add_argument(
        "--project",
        metavar="DIR",
        help="export every harness of this folder whose outputs are not current",
    )
    p.add_argument(
        "--all",
        action="store_true",
        help="with --project: export the harnesses whose outputs are current too",
    )
    p.add_argument(
        "--check",
        action="store_true",
        help="write nothing; list the outputs that are stale, modified or missing",
    )
    p.add_argument(
        "--strict",
        action="store_true",
        help="exit with code 1 when the design rules have an open error (the outputs are made)",
    )
    p.add_argument(
        "--release",
        action="store_true",
        help="exit with code 1 while a release blocker is open (the outputs are made)",
    )
    p.add_argument(
        "--force",
        action="store_true",
        help="replace outputs that were changed after the last export (a filled-in plan)",
    )
    p.add_argument(
        "--pdf",
        action="store_true",
        help="also write <file>.pdf for the cable maker: the WireViz drawing and BOM on a sheet "
        "with a title frame (landscape, portrait for a tall drawing, split over sheets at its "
        "natural size when it does not fit), page n of m and the height of the drawing's text",
    )
    p.add_argument(
        "--paper",
        choices=SHEET_NAMES,
        help="the sheet of the PDF and of the overview PDF (default: A3; A1 or A0 give a "
        "drawing of many wires larger text)",
    )
    p.add_argument(
        "--overview-pdf",
        action="store_true",
        help="also write the connection overview <file>.overview.pdf (one page, A3 unless "
        "--paper: the wires grouped by end pair and role class, the joints, the connector "
        "labels, item numbers and pin faces); the plan names it",
    )
    p.add_argument(
        "--labels",
        action="store_true",
        help="also write the label list <file>.labels.csv for a label printer: one row per "
        "label of the Labels sheet of the plan (Harness, Item, Kind, End, At, Label, Count); "
        "labels not filled in are left out with a warning",
    )
    p.set_defaults(fn=cmd_export)
