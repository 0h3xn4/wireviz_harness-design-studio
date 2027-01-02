# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The export: every output of one harness into one folder. The command line (`export`) and the
Export window of the Workbench both call `export_harness`, so they make the same files and the
same checks (AUD-36).

    export_harness(yml, out_dir, ...)   # the WireViz outputs, the plan, the rule report, provenance
    modified_outputs(out_dir, stem)     # outputs changed after the last export (filled in by hand)
    rule_counts(report)                 # the counts of a rule report
    render_files(yml, out_dir, formats) # the WireViz outputs only (`render`)
    export_harness(..., pdf=True)       # and the drawing as a PDF for print (R91, `PdfRequest`)
    export_harness(..., overview_pdf=True)  # and the connection overview as a PDF (R102)
    export_harness(..., labels=True)    # and the label list for a label printer (R142)
    drawing_revision(metadata)          # the revision line on the drawing (AUD-12)
    use_local_dot()                     # the full path of Graphviz `dot` for WireViz (AUD-43)
    wireviz_problem()                   # a WireViz that is not the one next to hds (AUD-68)

The export removes the provenance file of the last export first and writes the new one last, so
a folder that an export left half made (a crash, a killed program) has no provenance file that
vouches for it (AUD-27). WireViz writes its outputs into the output folder itself: its HTML page
reads a template of that folder and names the output path.

The drawing (`.svg`, `.png` and the diagram of the `.html` page) shows the revision of the
harness at its bottom right: the last entry of the WireViz `metadata.revisions`, its date and the
part number (`metadata.pn`). WireViz draws it, as a Graphviz label from its own `tweak.append`,
added to the data that `wireviz.parse()` gets; the `.yml` file is not changed (rule 3). The
output names stay the same, and so does the `.bom.tsv` table, which other tools read. A harness
without a revision gets a warning (AUD-12).

The PDF for print (roadmap R91, off by default: `export --pdf`, the tick *PDF for print* of the
Workbench) is `<stem>.pdf`: the PNG and the BOM rows that the same `wireviz.parse()` call returns
(the rows of `.bom.tsv`, by WireViz's own `bom_list` and `tuplelist2tsv`), put on a sheet with a
title frame by `hds.harness_pdf`, which draws nothing of the harness. An export without it warns
when the folder holds a `<stem>.pdf` of an earlier export: that PDF does not show this export.

The change register of the harness (sidecar `changes`) is compared with the last export into
the folder (`hds.provenance.register_not_moved`, HF7-01): when the harness changed since its
latest change version was exported and the register has no new row, the export warns (the
command line, the Export window and a row of the plan's *Start here*); a row of the register
whose revision or sheets name nothing of the harness and its plan is a warning too (HF7-05).
When only the register (or the layout of the connection overview) changed since the last export
and people typed into the plan, the rows of the plan are the same: the export writes the plan
again with the new register and carries each written *Result* and *Checked by* over, cell by
cell (`plan_to_carry`, HF7-04), and every other typed cell that matches a row of the new plan
(the *Done* ticks and joint locations of *Workmanship*, a label, a fill-in of the cover); a typed
cell that the new plan does not carry is named in a warning (HF8-08, `hds.ods.carry`). The old
plan is kept as `<stem>.results-<date>.ods`.

The connection overview (roadmap R102, off by default: `export --overview-pdf`, the tick
*Connection overview (PDF)*) is `<stem>.overview.pdf`, written by `hds.overview_pdf`; the plan
names it on its harness sheet. An export without it warns, the same way, when the folder holds
one of an earlier export.

The label list (roadmap R142, off by default: `export --labels`, the tick *Label list (.csv)*) is
`<stem>.labels.csv`, written by `hds.ods.write_label_list` from the rows of the plan's *Labels*
sheet, for the software of a label printer. A label that is not filled in is left out of it with
a warning that names it (also a label that holds `to fill in` in part, HF9-01). An export
without it warns, the same way, when the folder holds one of an earlier export: printed from, it
would put old labels on the harness; `export --check` and the project state name such a file
until it is deleted or written again (`hds.provenance.check_outputs`, HF9-06, decision D3). An
export without it does not refuse on a list changed by hand, which it does not write (HF9-27):
the warning says that it was changed by hand."""

from __future__ import annotations

import contextvars
import json
import os
import sys
import threading
import uuid
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, TYPE_CHECKING, Any

from hds.drc import rules_once
from hds.files import atomic_write, is_disk_error, output_message
from hds.print_sheet import (
    drawing_revision,
    drawing_stopped,
    one_wait_per_drawing,
    own_graph_label,
    with_revision_label,
)
from hds.thread_output import capture

if TYPE_CHECKING:
    from hds.adapter import HarnessView
    from hds.harness_pdf import SheetResult, TitleFrame
    from hds.ods import LabelList, PlanCarry
    from hds.overview_pdf import OverviewPdf

# WireViz output formats that `render` passes on, and the file each one writes
RENDER_FORMATS = {
    "svg": ".svg",
    "png": ".png",
    "html": ".html",
    "tsv": ".bom.tsv",
    "gv": ".gv",
}
DEFAULT_FORMATS = ("svg", "png", "html", "tsv")

# The steps of an export, in their order (the words of the command line and the Workbench)
STEP_RENDER = "diagram and BOM"
STEP_PLAN = "harness plan"
STEP_RULES = "design rules"
STEP_PROVENANCE = "provenance"
STEP_OVERVIEW = "connection overview"  # only with `overview_pdf` (roadmap R102)
STEP_LABELS = "label list"  # only with `labels` (roadmap R142)
STEPS = (STEP_RENDER, STEP_PLAN, STEP_RULES, STEP_PROVENANCE)
OVERVIEW_SUFFIX = ".overview.pdf"
LABELS_SUFFIX = ".labels.csv"  # the label list (R142), `hds.ods.LABEL_LIST_SUFFIX`

PDF_SUFFIX = ".pdf"  # the drawing for print (R91)
OLD_PDF = (
    "{name} in {folder} is from an earlier export: it does not show this one. Export with the "
    "PDF for print again, or delete it before the folder is sent."
)
OLD_OVERVIEW = (
    "{name} in {folder} is from an earlier export: it does not show this one. Export with the "
    "connection overview (PDF) again, or delete it before the folder is sent."
)
OLD_LABELS = (
    "{name} in {folder} is from an earlier export{by_hand}: its labels may not be those of this "
    "one. Delete it before labels are printed from it, or export with the label list again; "
    "until then export --check names it."
)
OLD_LABELS_BY_HAND = " and was changed by hand"  # HF9-27: kept, not replaced, not refused on


# the warning of an export whose step failed: it writes no provenance file (V645-S-05)
NOT_VOUCHED = (
    "{stem}: no provenance file was written, because a step failed: the outputs in the folder "
    "do not count as exported. Fix the cause and export again."
)


# ---- one export into a folder at a time (V645-S-05) ---------------------------------------------
#: the file that an export holds locked in its output folder while it writes there (V645-S-05):
#: a second export into the folder, from another program or window, is refused while it is held.
#: The lock is the one of the operating system, so a killed program leaves no lock behind; the
#: file itself is removed when the export ends.
LOCK_FILE = ".hds-export.lock"
EXPORT_BUSY = (
    "Another export writes into {folder} now (it holds {file}). Wait until it has ended, then "
    "export again: two exports into one folder at the same time spoil each other's files."
)
# the folders whose lock the current export run holds: its threads share it (`export_items`)
_HELD: contextvars.ContextVar[frozenset[str]] = contextvars.ContextVar(
    "hds_export_held", default=frozenset()
)


class ExportBusy(OSError):
    """Another export writes into the output folder now (`EXPORT_BUSY`, V645-S-05)."""


def _lock_key(folder: Path) -> str:
    return os.path.normcase(str(folder.resolve()))


def _lock_file(handle: IO[bytes]) -> bool:
    """Lock the open file `handle` without waiting; False when another holds it."""
    try:
        if sys.platform == "win32":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def _take_lock(folder: Path) -> IO[bytes] | None:
    """Lock `LOCK_FILE` in `folder`: the open file, or None when the folder takes no file (the
    export then names the folder in its own words). ExportBusy when another export holds it."""
    path = folder / LOCK_FILE
    for _try in range(3):
        try:
            handle = open(path, "a+b")  # noqa: SIM115 - held open until `_drop_lock`
        except OSError:
            return None
        if not _lock_file(handle):
            handle.close()
            raise ExportBusy(EXPORT_BUSY.format(folder=folder, file=LOCK_FILE))
        try:  # the file that another export removed as it ended: lock the new one instead
            same = os.path.samestat(os.fstat(handle.fileno()), os.stat(path))
        except OSError:
            same = False
        if same:
            return handle
        handle.close()
    return None


def _drop_lock(folder: Path, handle: IO[bytes]) -> None:
    """Unlock the lock file by closing it and remove it. On Linux it is removed first, so no
    other export locks a file that is about to go; Windows removes no file that is open, so
    there it is closed first (a file that another program holds open then stays)."""
    if sys.platform == "win32":
        handle.close()
    try:
        (folder / LOCK_FILE).unlink()
    except OSError:
        pass
    handle.close()


@contextmanager
def locked_folders(*folders: Path) -> Iterator[frozenset[str]]:
    """Take the export lock of each of `folders` (`LOCK_FILE`, V645-S-05) while the block runs,
    and give the keys of the folders now held; ExportBusy when another export holds one. A
    folder that does not exist yet is not locked, nor one whose lock the current run holds
    already (the threads of `export_items`). It marks nothing as held: `export_lock` does, and
    `holding_locks` for the context of other threads."""
    held = _HELD.get()
    todo = {}
    for folder in folders:
        folder = Path(folder)
        if folder.is_dir() and _lock_key(folder) not in held:
            todo[_lock_key(folder)] = folder
    taken: list[tuple[Path, IO[bytes]]] = []
    try:
        for key in sorted(todo):
            handle = _take_lock(todo[key])
            if handle is not None:
                taken.append((todo[key], handle))
        yield held | frozenset(todo)
    finally:
        for folder, handle in reversed(taken):
            _drop_lock(folder, handle)


@contextmanager
def export_lock(*folders: Path) -> Iterator[None]:
    """`locked_folders`, with the folders marked as held by the current run while the block
    runs (an export within it takes them no more)."""
    with locked_folders(*folders) as keys:
        token = _HELD.set(keys)
        try:
            yield
        finally:
            _HELD.reset(token)


def holding_locks(context: contextvars.Context, keys: frozenset[str]) -> None:
    """Mark the folders of `keys` (from `locked_folders`) as held by the run of `context`: the
    exports that run in a copy of it take their locks no more."""
    context.run(_HELD.set, keys)


# ---- Graphviz and WireViz -----------------------------------------------------------------------
def _dot_name() -> str:
    return "dot.exe" if sys.platform == "win32" else "dot"


def find_dot(path: str | None = None) -> Path | None:
    """The first `dot` in the folders of `path` (default: the PATH). Only absolute folders count:
    an empty entry or `.` would be the current folder, where a received harness folder could hold
    a `dot.exe` of its own (AUD-43). A folder that this user may not search, or one on a network
    drive that is offline, is passed over as `shutil.which` does (CHK-B03: it stopped every
    command with a traceback)."""
    text = os.environ.get("PATH", "") if path is None else path
    for entry in text.split(os.pathsep):
        folder = Path(entry.strip().strip('"')) if entry.strip() else None
        if folder is None or not folder.is_absolute():
            continue
        candidate = folder / _dot_name()
        try:
            if candidate.is_file() and os.access(candidate, os.X_OK):
                return candidate
        except OSError:
            continue
    return None


def use_local_dot() -> Path | None:
    """Give the graphviz package (which WireViz uses) the full path of `dot`, so that no `dot` of
    the current folder can run (AUD-43). Keeps a full path that is set already (the frozen
    program sets its own Graphviz). Windows: programs started from here do not look in the current
    folder either. Returns the path, or None when no `dot` is on the PATH. Does not change
    `src/wireviz`."""
    if sys.platform == "win32":
        os.environ["NoDefaultCurrentDirectoryInExePath"] = "1"
    try:
        from graphviz.backend import dot_command  # type: ignore[import-untyped,unused-ignore]
    except ImportError:  # pragma: no cover - the graphviz package comes with WireViz
        return None
    current = Path(dot_command.DOT_BINARY)
    if current.is_absolute():
        return current
    dot = find_dot()
    if dot is not None:
        from hds.dot_names import readable_dot

        # Windows: a Graphviz folder with a letter outside the code page by its short name (R217)
        dot = Path(readable_dot(dot))
        dot_command.DOT_BINARY = dot
    return dot


def wireviz_problem() -> str | None:
    """A text when the WireViz that Python imports is not the copy that comes with Harness Design
    Studio (the PyPI package `wireviz` installed into the same environment, AUD-68); else None."""
    import hds
    import wireviz

    ours = Path(hds.__file__).resolve().parent.parent
    got = Path(wireviz.__file__ or "").resolve().parent
    if got.parent == ours:
        return None
    return (
        f"WireViz is loaded from {got}, not from the copy that comes with Harness Design Studio "
        f"({ours / 'wireviz'}). Its outputs may differ. Uninstall the PyPI package wireviz from "
        "this Python environment, then install Harness Design Studio again."
    )


# ---- the revision on the drawing (AUD-12) -------------------------------------------------------
OWN_LABEL = (
    "{name}: the drawing has a graph label of its own (tweak), so the revision line is not "
    "added to it: the label stays as WireViz draws it. The PDF title frame still names the "
    "revision."
)
NO_REVISION = (
    "{name}: the WireViz metadata has no revision (metadata: revisions), so the drawing shows "
    "none. Add the revision of this harness; the WireViz template din-6771 (metadata: template: "
    "name: din-6771) also shows the revisions in a title block."
)


# ---- a dot that did not answer (R200) -----------------------------------------------------------
# the warning before the second try of the command line; the text of `hds.dot_limit` comes first
DOT_TRY_AGAIN = "Trying {name} once more."
# the files of an earlier export that a stopped drawing left in the folder (CHKH-04)
OLD_DRAWING = (
    "{names} in {folder} {are} from an earlier export ({when}): {they} not show this harness, "
    "because its drawing was not made. Export again, or delete {them} before the folder is sent."
)


def _stray_files(out_dir: Path, stem: str) -> dict[Path, int | None]:
    """The files that Graphviz writes while it draws `stem` and that WireViz removes after a
    finished drawing (the Graphviz source `<stem>`, `<stem>.tmp`, `<stem>.tmp.svg`), each with
    the time it was last written (None: not there)."""
    return {p: _written(p) for p in (out_dir / f"{stem}{end}" for end in ("", ".tmp", ".tmp.svg"))}


def _written(path: Path) -> int | None:
    try:
        return path.stat().st_mtime_ns if path.is_file() else None
    except OSError:
        return None


def _remove_strays(before: dict[Path, int | None]) -> None:
    """Remove the files of `_stray_files` that a stopped (CHKH-04) or failed (R217) drawing
    wrote; a file that was there before and did not change stays."""
    for path, when in before.items():
        now = _written(path)
        if now is not None and now != when:
            try:
                path.unlink()
            except OSError:
                pass  # a file that cannot go stays; the export says the drawing was not made


def _keep_sibling(yml: Path, out_dir: Path) -> tuple[Path, Path] | None:
    """WireViz draws `<stem>` through the temporary file `<stem>.tmp.svg`, which is the drawing
    of a harness `<stem>.tmp` in the same folder (V645-S-04): it would be overwritten and then
    moved to `<stem>.svg`. Such a drawing is moved aside under a name of its own until the
    drawing of `<stem>` is made (`_put_back`). None when there is none (the file of a harness
    `<stem>.tmp`: its `.yml` beside `yml`, or its provenance file in `out_dir`)."""
    from hds.provenance import provenance_path

    sibling = f"{yml.stem}.tmp"
    drawing = out_dir / f"{sibling}{RENDER_FORMATS['svg']}"
    if not drawing.is_file():
        return None
    if not (
        yml.with_name(f"{sibling}.yml").is_file() or provenance_path(out_dir, sibling).is_file()
    ):
        return None  # a temporary drawing that an earlier drawing of `<stem>` left
    aside = out_dir / f".{drawing.name}.{uuid.uuid4().hex[:12]}.keep"
    os.replace(drawing, aside)
    return aside, drawing


def _put_back(kept: tuple[Path, Path] | None) -> None:
    """Put the drawing that `_keep_sibling` moved aside back under its name."""
    if kept is not None:
        os.replace(*kept)


def old_drawing_warning(before: dict[Path, int | None]) -> str:
    """The warning on the files of an earlier export (`before`: each with the time it was last
    written before the drawing started, None: not there) that are still in the folder unchanged
    after the drawing was stopped (CHKH-04); "" when there is none."""
    import datetime as dt

    old = [p for p, when in before.items() if when is not None and _written(p) == when]
    if not old:
        return ""
    names = [p.name for p in old]
    text = names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"
    newest = max(before[p] or 0 for p in old)
    when = dt.datetime.fromtimestamp(newest / 1e9).strftime("%Y-%m-%d %H:%M")
    one = len(old) == 1
    return OLD_DRAWING.format(
        names=text,
        folder=old[0].parent,
        are="is" if one else "are",
        when=when,
        they="it does" if one else "they do",
        them="it" if one else "them",
    )


# ---- WireViz ------------------------------------------------------------------------------------
@dataclass
class PdfRequest:
    """The PDF for print that `render_files` writes too (roadmap R91): the title frame
    (`hds.harness_pdf.title_frame`) and the paper; `done` is the written PDF."""

    frame: TitleFrame
    paper: str = "A3"
    done: SheetResult | None = None
    notes: list[str] = field(default_factory=list)  # a character its fonts do not hold
    min_text_mm: float | None = None  # plan.json pdf_min_text_mm: the team limit (TPL-17)
    # the spliced pigtail leads (`hds.ods.lead_rows`): a table after the BOM (HF6-01)
    leads: list[tuple[str, ...]] = field(default_factory=list)


def render_files(
    yml: Path,
    out_dir: Path,
    formats: Sequence[str],
    warnings: list[str] | None = None,
    pdf: PdfRequest | None = None,
) -> list[Path]:
    """The WireViz outputs of `yml` in `out_dir`, made by `wireviz.parse()` itself, with the
    revision on the drawing (AUD-12). What WireViz prints, and the warning on a harness without
    a revision, go into `warnings` (or to stderr when no list is given). With `pdf`, also
    `<stem>.pdf`: the PNG and the BOM rows of the same `wireviz.parse()` call on a print sheet
    (`hds.harness_pdf`, R91)."""
    import yaml

    from hds import dot_limit
    from hds.adapter import HarnessError, RenderStopped, check_expanded_size, tool_format_error
    from hds.drawn_texts import explain
    from hds.meta import load_yaml, yaml_error
    from wireviz import wireviz

    dot_limit.install()  # a dot that never answers is stopped (R200)

    # the same strict read as the other commands (a key written twice is an error), before
    # WireViz reads the file itself
    text = yml.read_text(encoding="utf-8")
    try:
        data = load_yaml(text)
    except yaml.YAMLError as exc:
        raise (tool_format_error(yml, text) or HarnessError(yaml_error(yml, exc, text))) from exc
    tool = tool_format_error(yml, text, data)
    if tool is not None:  # a harness of the tool format: it needs the import first
        raise tool
    check_expanded_size(data, yml.name)  # WireViz would expand an alias bomb (AUD-65)
    inp: Path | dict[str, Any] = yml
    printed: list[str] = []
    if isinstance(data, dict):  # anything else: WireViz reads the file and reports it
        line = drawing_revision(data.get("metadata"))
        if line is None:
            printed.append(NO_REVISION.format(name=yml.name))
        elif own_graph_label(data):  # its own label stays as WireViz draws it (VAL2-05)
            printed.append(OWN_LABEL.format(name=yml.name))
        else:
            inp = with_revision_label(data, line)
    out_dir.mkdir(parents=True, exist_ok=True)
    kept = _keep_sibling(yml, out_dir)  # the drawing of `<stem>.tmp` (V645-S-04)
    strays = _stray_files(out_dir, yml.stem)
    out, buf = capture()  # what WireViz prints for this harness, also in a thread
    got: Any = None
    try:
        got = wireviz.parse(
            inp,
            return_types=("png", "harness") if pdf is not None else None,
            output_formats=tuple(formats),
            output_dir=out_dir,
            output_name=yml.stem,
            image_paths=[yml.parent],
        )
    except dot_limit.DotStopped as exc:  # the name of the harness and what to do (R200)
        _remove_strays(strays)  # no half-made Graphviz file stays in the folder (CHKH-04)
        raise RenderStopped(yml.name, exc) from exc
    except Exception as exc:  # WireViz and Graphviz raise plain exceptions
        _remove_strays(strays)  # a failed dot leaves no Graphviz source either (R217)
        if type(exc).__module__.split(".")[0] == "yaml":
            raise HarnessError(yaml_error(yml, exc)) from exc
        if isinstance(exc, OSError) and is_disk_error(exc):
            raise  # the folder takes no file: no fault of the harness (CHK-B09)
        reason = str(exc) or type(exc).__name__  # MemoryError has no text (AUD-65)
        # a text that Graphviz reads as markup is named in plain words (E2E-H-04)
        reason = explain(data) or reason
        raise HarnessError(f"WireViz cannot render {yml.name}: {reason}") from exc
    finally:
        _put_back(kept)
        out.buffers.pop(threading.get_ident(), None)
        printed += [text for text in buf.getvalue().splitlines() if text.strip()]
        if warnings is not None:
            warnings.extend(printed)
        elif printed:
            print("\n".join(printed), file=sys.stderr)
    later: list[str] = []
    if "html" in formats and isinstance(data, dict):
        later += _copy_logos(yml, out_dir, data)
    written = [
        p for p in (out_dir / f"{yml.stem}{RENDER_FORMATS[f]}" for f in formats) if p.is_file()
    ]
    if pdf is not None and got is not None:
        svg = out_dir / f"{yml.stem}{RENDER_FORMATS['svg']}" if "svg" in formats else None
        written.append(_write_pdf(out_dir / f"{yml.stem}{PDF_SUFFIX}", got, pdf, later, svg))
    if later:
        if warnings is not None:
            warnings.extend(later)
        else:
            print("\n".join(later), file=sys.stderr)
    return written


def _write_pdf(
    path: Path, got: Any, pdf: PdfRequest, warnings: list[str], svg: Path | None = None
) -> Path:
    """The PDF for print of the PNG and the Harness object that `wireviz.parse()` returned:
    the BOM rows are those of `.bom.tsv`, made by WireViz's own `bom_list` and `tuplelist2tsv`.
    `svg`: the SVG that the same call wrote; its size is the natural size of the drawing
    (VAL2-02: Graphviz draws a PNG over 32767 pixels smaller)."""
    from hds.harness_pdf import (
        coarse_warning,
        small_text_warning,
        smallest_font_pt,
        split_note,
        unprintable_warning,
        write_sheet,
    )
    from wireviz.wv_bom import bom_list
    from wireviz.wv_helper import tuplelist2tsv

    png, harness = got
    rows = [line.split("\t") for line in tuplelist2tsv(bom_list(harness.bom())).splitlines()]
    font = smallest_font_pt(harness.graph.source)
    natural = _natural_size(png, harness, svg)
    pdf.done = write_sheet(
        path,
        png,
        rows,
        pdf.frame,
        pdf.paper,
        font,
        pdf.leads,
        min_text_mm=pdf.min_text_mm,
        natural=natural,
    )
    notes = [unprintable_warning(pdf.done), coarse_warning(pdf.done), split_note(pdf.done)]
    drawing = pdf.done.drawing_mm
    if pdf.min_text_mm is not None and drawing is not None:
        by_paper = dict(pdf.done.drawing_by_paper)
        notes.append(small_text_warning(path.name, pdf.paper, drawing, pdf.min_text_mm, by_paper))
    for note in notes:
        if note:
            warnings.append(note)
            pdf.notes.append(note)
    return path


def _natural_size(png: bytes, harness: Any, svg: Path | None) -> tuple[float, float] | None:
    """The size in pt that Graphviz laid the drawing out at: that of the SVG `svg` of the same
    `wireviz.parse()` call. Without it, only a PNG that reaches the largest side of Graphviz
    (`CAIRO_MAX_PX`, so it may be drawn smaller) is laid out once more as SVG; else None (the
    PNG has its natural size)."""
    from hds.print_sheet import CAIRO_MAX_PX, png_size, svg_size_pt

    if svg is not None and svg.is_file():
        with svg.open(encoding="utf-8", errors="replace") as f:
            return svg_size_pt(f.read(8192))
    if max(png_size(png)[0]) < CAIRO_MAX_PX - 1:
        return None
    return svg_size_pt(harness.graph.pipe(format="svg").decode("utf-8", "replace"))


def _copy_logos(yml: Path, out_dir: Path, data: dict[str, Any]) -> list[str]:
    """Copy the company logo of the HTML page (`hds.adapter.logo_paths`) from the folder of
    `yml` into `out_dir` with the same relative path, so that the page in another folder shows
    it. A different file there is not replaced (a warning). Returns the warnings."""
    from hds.adapter import logo_paths
    from hds.files import atomic_write_bytes

    out: list[str] = []
    if out_dir.resolve() == yml.parent.resolve():
        return out
    for rel in sorted(logo_paths(data)):
        source, target = yml.parent / rel, out_dir / rel
        if not source.is_file():
            continue
        if not target.resolve().is_relative_to(out_dir.resolve()):
            continue
        content = source.read_bytes()
        if target.is_file():
            if target.read_bytes() != content:
                out.append(f"The logo {rel} in {out_dir} is another picture: not replaced.")
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_bytes(target, content, backup=False)
    return out


# ---- the export ---------------------------------------------------------------------------------
def rule_counts(report: Any) -> dict[str, int]:
    """The counts of a rule report (`hds.drc.DrcReport`)."""
    return {
        "errors": len(report.errors),
        "warnings": len(report.warnings),
        "waived": len(report.waived),
        "not_checked": len(report.not_checked),
    }


def output_names(stem: str) -> list[str]:
    """The files that an export of the harness `stem` writes, the provenance file last."""
    from hds.provenance import SUFFIX

    rendered = [f"{stem}{RENDER_FORMATS[f]}" for f in DEFAULT_FORMATS]
    return [*rendered, f"{stem}.ods", f"{stem}.drc.txt", f"{stem}.drc.json", f"{stem}{SUFFIX}"]


# the end of the line `plan kept: <plan> (<n> written results; ...)` of the CLI (HF6-03)
PLAN_KEPT_NOTE = (
    "the harness did not change since the plan was made, so it stays as people filled it in"
)
#: the end of the result line of a harness whose filled plan stayed as it was while the export
#: added the connection overview: the kept plan does not name it (HF8-24; FU-03 for the export
#: of one harness, where it ends the `plan kept:` line)
# with the action that the Export window names, and not "kept" twice (HF9-16)
KEPT_PLAN_NO_OVERVIEW = (
    "the kept plan does not name the overview {file}: hand the overview to the bench with the plan"
)


def names_overview(plan: Path, file: str) -> bool:
    """True when the plan `plan` names the connection overview `file` (the line `Connection
    overview: <file> ...` of its harness sheet, R102; looked for in every sheet, so that a
    renamed sheet is found too). False when it does not or cannot be read: a kept plan is then
    said not to name it (HF8-24)."""
    from hds.odf_read import OdsError, ods_rows, sheet_names

    try:
        return any(
            file in c for name in sheet_names(plan) for _, row in ods_rows(plan, name) for c in row
        )
    except (OSError, OdsError):
        return False


def plan_to_keep(out_dir: Path, view: HarnessView, changed: Sequence[str]) -> int | None:
    """The written results of the plan `<stem>.ods` in `out_dir` when an export may keep it as
    it is and write the other outputs (HF6-03): the plan holds written test results, it is the
    only output changed after the last export, and nothing that made the outputs changed since
    (the inputs, the versions of the tool and WireViz: `hds.provenance.check_outputs`). None
    when the plan must be written again (or the export refuses without --force)."""
    from hds.ods import plan_path, written_results
    from hds.provenance import check_outputs, provenance_path, view_inputs

    plan = plan_path(out_dir, view.name)
    if list(changed) != [plan.name] or not plan.is_file():
        return None
    path = provenance_path(out_dir, view.name)
    if not path.is_file():
        return None  # nothing says which harness the plan was made from
    try:
        check = check_outputs(path, view_inputs(view))
    except (OSError, ValueError):
        return None
    if check.reasons or check.failed:
        return None
    written = written_results(plan)  # test records; any other change by hand is still asked
    return written if written else None


# the end of the line `wrote <plan> (...)` of the CLI when the results were carried over (HF7-04)
PLAN_CARRIED_NOTE = "plan rewritten for the change register; {n} written result{s} carried over"
# ... and when other typed cells were carried over too (HF8-08)
PLAN_CARRIED_CELLS = (
    "plan rewritten for the change register; {n} written result{s} and {k} other typed "
    "cell{ks} carried over"
)
PLAN_CARRIED_ONLY_CELLS = "plan rewritten for the change register; {k} typed cell{ks} carried over"
# the head of those lines when another version of HDS wrote the filled plan (V645-U-01)
PLAN_REWRITTEN = "plan rewritten for the change register"
# (no brackets: the line stands in the brackets of `wrote out/W101.ods (...)`)
PLAN_REWRITTEN_VERSION = "plan rewritten by {now}; the filled plan was written by {old}"
# the warning when typed cells of the filled plan are not in the new plan (HF8-08)
NOT_CARRIED = (
    "{plan}: {k} typed cell{ks} of the filled plan {verb} not carried into the new plan "
    "({cells}); see the kept copy {copy}"
)
# ... when another version wrote the filled plan: a cell may hold its text (V645-U-01)
NOT_CARRIED_VERSION = (
    "{plan}: {k} cell{ks} of the filled plan {verb} not carried into the new plan ({cells}): "
    "typed in, or written by {old} other than this version writes {it}; see the kept copy {copy}"
)


def plan_carried_note(n: int, cells: int = 0, old: str = "") -> str:
    """`plan rewritten for the change register; 2 written results carried over` (HF7-04), with
    the other typed cells carried over (`... and 3 other typed cells carried over`, HF8-08);
    `plan rewritten by Harness Design Studio 6.47.0; the filled plan was written by Harness
    Design Studio 6.43.1; ...` when `old` names the programs that wrote it (V645-U-01)."""
    s, ks = "" if n == 1 else "s", "" if cells == 1 else "s"
    if not cells:
        text = PLAN_CARRIED_NOTE.format(n=n, s=s)
    elif not n:
        text = PLAN_CARRIED_ONLY_CELLS.format(k=cells, ks=ks)
    else:
        text = PLAN_CARRIED_CELLS.format(n=n, s=s, k=cells, ks=ks)
    if old:
        import hds
        from hds.provenance import TOOL_NAME

        head = PLAN_REWRITTEN_VERSION.format(now=f"{TOOL_NAME} {hds.__version__}", old=old)
        text = head + text[len(PLAN_REWRITTEN) :]
    return text


def not_carried_note(plan: str, carry: PlanCarry, copy: str) -> str:
    """The warning that names the typed cells of the filled plan `plan` that the new plan does
    not carry (HF8-08), and the kept copy `copy` that holds them; empty when there are none.
    When another version wrote the plan, a cell named may hold a text of that version
    (`NOT_CARRIED_VERSION`, V645-U-01)."""
    k = carry.left_count
    if not k:
        return ""
    verb = "is" if k == 1 else "are"
    if carry.old_version:
        return NOT_CARRIED_VERSION.format(
            plan=plan,
            k=k,
            ks="" if k == 1 else "s",
            verb=verb,
            cells=carry.left_text(),
            old=carry.old_version,
            it="it" if k == 1 else "them",
            copy=copy,
        )
    return NOT_CARRIED.format(
        plan=plan, k=k, ks="" if k == 1 else "s", verb=verb, cells=carry.left_text(), copy=copy
    )


def plan_to_carry(
    out_dir: Path,
    view: HarnessView,
    changed: Sequence[str],
    before: dict[str, Any] | None,
    overview: str | None = None,
) -> PlanCarry | None:
    """What the plan `<stem>.ods` in `out_dir` that people filled in carries over into the plan
    an export writes again (HF7-04, HF8-08; `hds.ods.carry_over`): the plan is the only output
    changed after the last export, and only the change register or the layout changed since that
    export (`before`, its provenance: `hds.provenance.register_only_change`); then its written
    *Result* and *Checked by* and every other typed cell that matches a row of the new plan are
    carried, and the typed cells that do not are named (`PlanCarry.left`). `overview`: the
    connection overview that the new plan names. None when the export must refuse without
    --force (a typed cell cannot be matched reliably, nothing is typed)."""
    from hds.ods import carry_over

    return carry_over(out_dir, view, changed, before, overview)


def carries_plan(out_dir: Path, view: HarnessView) -> PlanCarry | None:
    """`plan_to_carry` for the outputs of `view` in `out_dir` as they are now
    (`hds.ods.carries_plan`): the export list, the project status and `export --project --check`
    take the same decision as the export (HF7-04, HF8-12)."""
    from hds.ods import carries_plan as carries

    return carries(out_dir, view)


def register_warning(
    yml: Path, out_dir: Path, meta: Path | None = None, config_dir: Path | None = None
) -> str:
    """The warning of the export that the harness `yml` (its sidecar `meta`, the config folder)
    changed since its latest change version was exported and the change register has no new row
    (`hds.provenance.register_not_moved`, HF7-01), from the provenance of the last export into
    `out_dir`: it stands until the register has a new row, also while the outputs are current
    (`export --check`, HF8-18). Empty when there is none or the harness cannot be read."""
    from hds.adapter import HarnessError, load_harness
    from hds.provenance import provenance_path, read_quietly, register_not_moved

    try:
        view = load_harness(Path(yml), meta, config_dir)
    except (HarnessError, OSError, ValueError):
        return ""
    return register_not_moved(read_quietly(provenance_path(Path(out_dir), view.name)), view) or ""


def check_lines(
    check: Any,
    yml: Path,
    out_dir: Path,
    meta: Path | None = None,
    config_dir: Path | None = None,
    register: bool = True,
) -> list[str]:
    """The lines of `export --check` for the provenance check `check`
    (`hds.provenance.OutputCheck`): when the outputs are current and the harness has a change
    register (`register`) whose "no new row" warning stands (`register_warning`), the last line
    says it: `9 output(s) are current; warning: W201 changed since SV002 ...` (HF8-18)."""
    lines: list[str] = check.lines()
    if check.ok and register:
        side = meta if meta is not None and Path(meta).is_file() else None
        note = register_warning(yml, out_dir, side, config_dir)
        if note:
            lines[-1] = f"{lines[-1].rstrip('.')}; warning: {note}"
    return lines


def keeps_plan(yml: Path, out_dir: Path, config_dir: Path | None = None) -> int | None:
    """`plan_to_keep` (or `plan_to_carry`) for the saved harness `yml` and its outputs in
    `out_dir`: the written results of a filled plan that an export without --force keeps or
    carries over into the new plan (the Export window asks nothing then, HF6-03, HF7-04); None
    when the export would refuse or replace it, or the harness cannot be read."""
    from hds.adapter import HarnessError, load_harness

    changed = modified_outputs(out_dir, Path(yml).stem) if Path(out_dir).is_dir() else []
    if not changed:
        return None
    try:
        view = load_harness(Path(yml), None, config_dir)
    except (HarnessError, OSError, ValueError):
        return None
    kept = plan_to_keep(Path(out_dir), view, changed)
    if kept is not None:
        return kept
    carried = carries_plan(Path(out_dir), view)
    return None if carried is None else carried.written


def _old_plan_check(out_dir: Path, stem: str) -> str:
    """The status of the plan check of the last export (`passed`, `failed`), from its
    provenance file; `not made` when it cannot be read."""
    from hds.provenance import provenance_path, read_provenance

    try:
        doc = read_provenance(provenance_path(out_dir, stem))
    except (OSError, ValueError):
        return "not made"
    check = doc.get("plan_check")
    status = check.get("status") if isinstance(check, dict) else None
    return status if isinstance(status, str) else "not made"


def modified_outputs(out_dir: Path, stem: str) -> list[str]:
    """The outputs in `out_dir` that were changed after the last export of `stem` (a plan that
    people filled in, for example), from its provenance file, and the plan `<stem>.ods` when it
    holds written test results also without a provenance file (made by `plan`, HF3-01). An export
    would replace them (`hds.ods.changed_outputs`)."""
    from hds.ods import changed_outputs

    return changed_outputs(out_dir, stem)


@dataclass
class ExportResult:
    """What `export_harness` did. `outputs` are the files written into the output folder (the
    provenance file last, when it was written); `failed` the steps that failed with their reason;
    `plan_problems` what the check of the plan found; `rules` the counts of the rule report (None
    when the rules could not run); `warnings` what WireViz printed (and the warning on a harness
    without a revision); `revision` the revision line on the drawing (None: the harness has no
    revision, AUD-12); `refused` the outputs that were changed after the last export, when the
    export refused to replace them (nothing is written then); `release` the release check
    (`hds.drc.release.ReleaseCheck`, None when the rules could not run); `kept` the copy of the
    replaced plan with its test results (`<stem>.results-<date>.ods`, HF3-04) and `kept_written`
    the results it holds. No output holds it. `plan_kept`: the plan that people filled in
    stayed as it was, because the harness did not change since it was made and only the plan
    was changed (HF6-03), with the count of its written results; None when the plan was written.
    `carried`: the written results carried over into the plan written again, when only the
    change register changed since the last export (HF7-04), or the version of HDS (V645-U-01;
    `carried_from` names the programs that wrote the filled plan then); None when none were
    carried.
    `carried_cells`: the other typed cells carried over then (`carried_sheets` by sheet),
    `not_carried` the typed cells of the filled plan that the new plan does not carry
    (`Workmanship F9; Labels G8`, HF8-08; `not_carried_count` of them; also in `warnings` with
    the kept copy).
    `register_note`: the warning that the harness changed since its latest change version was
    exported and the change register has no new row (HF7-01; also in `warnings`);
    `register_problems`: the rows of the register that name a revision or a sheet that the
    harness and its plan do not have (HF7-05; also in `warnings`).
    `sheet`: the PDF for print (`--pdf`, R91), None
    without it; `pdf_notes` the warnings on it (also in `warnings`): a logo it cannot show, a
    character its fonts do not hold, an old PDF in the folder. `sub_version`: the version of the
    latest change of the register (R110), which the PDF title frame prints beside the revision;
    None when the register is empty. `overview`: the connection overview PDF
    (`overview_pdf`, R102), None without it. `labels`: the label list (`labels`, R142), None
    without it; the labels it leaves out (not filled in) are a warning in `warnings`.
    `old_labels`: the warning on a label list of an earlier export left in the folder by an export
    without it (also in `warnings`, HF9-02). `dot_stopped`: Graphviz `dot` did not finish the
    drawing within its time limit and was stopped (R200); the render step is in `failed`, and
    `old_drawing` names the files of an earlier export that it left in the folder (also in
    `warnings`, CHKH-04). `dot_retried`: the line of the second try (`dot_retry`; also in
    `warnings`), which `export --project` prints before the line of the harness (CHKH-12)."""

    folder: Path
    stem: str
    outputs: list[Path] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    dot_stopped: bool = False
    dot_retried: str = ""
    old_drawing: str = ""
    plan_problems: list[str] = field(default_factory=list)
    rules: dict[str, int] | None = None
    warnings: list[str] = field(default_factory=list)
    revision: str | None = None
    refused: list[str] = field(default_factory=list)
    release: Any = None
    kept: Path | None = None
    kept_written: int = 0
    plan_kept: int | None = None  # the filled plan stayed: its written results (HF6-03)
    carried: int | None = None  # the written results carried into the new plan (HF7-04)
    carried_cells: int = 0  # the other typed cells carried into the new plan (HF8-08)
    carried_from: str = ""  # the programs that wrote the filled plan, when not these (V645-U-01)
    carried_sheets: str = ""  # ... by sheet: `Workmanship 3, Labels 1`
    not_carried: str = ""  # the typed cells not carried into it (HF8-08)
    not_carried_count: int = 0
    register_note: str = ""  # the harness changed, its change register did not (HF7-01)
    register_problems: list[str] = field(default_factory=list)  # HF7-05
    sheet: SheetResult | None = None
    pdf_notes: list[str] = field(default_factory=list)
    sub_version: str | None = None
    overview: OverviewPdf | None = None
    labels: LabelList | None = None
    old_labels: str = ""  # the warning on a label list of an earlier export in the folder
    unnamed_overview: str = ""  # the overview PDF written beside a kept plan that does not name it

    @property
    def ok(self) -> bool:
        """True when every step was made and the plan check passed (open rule errors do not
        count here; see `open_errors`)."""
        return not (self.failed or self.plan_problems or self.refused)

    def plan_line(self, path: Path) -> str | None:
        """The line of the command line for the plan `path` when it was kept as people filled it
        in (HF6-03) or written again with the results carried over (HF7-04); else None."""
        if path.name != f"{self.stem}.ods":
            return None
        if self.carried is not None:
            note = plan_carried_note(self.carried, self.carried_cells, self.carried_from)
            return f"wrote {path} ({note})"
        if self.plan_kept is not None:
            n = self.plan_kept
            note = PLAN_KEPT_NOTE
            if self.unnamed_overview:  # the bench must not look for it in the plan (FU-03)
                note += "; " + KEPT_PLAN_NO_OVERVIEW.format(file=self.unnamed_overview)
            return f"plan kept: {path} ({n} written result{'' if n == 1 else 's'}; {note})"
        return None

    @property
    def open_errors(self) -> int:
        return self.rules["errors"] if self.rules else 0

    @property
    def provenance(self) -> Path | None:
        from hds.provenance import provenance_path

        p = provenance_path(self.folder, self.stem)
        return p if p in self.outputs else None

    @property
    def files(self) -> list[Path]:
        """The outputs without the provenance file: the files that a person hands over."""
        prov = self.provenance
        return [p for p in self.outputs if p != prov]


@one_wait_per_drawing()  # a stopped drawing is not waited for again in the rules (CHKH-02)
@rules_once()  # the plan, its check and the rule report share one run of the rules (SPD-05)
def export_harness(
    yml: Path,
    out_dir: Path,
    *,
    meta: Path | None = None,
    config_dir: Path | None = None,
    view: HarnessView | None = None,
    force: bool = False,
    progress: Callable[[str], None] | None = None,
    overview_pdf: bool = False,
    pdf: bool = False,
    paper: str = "A3",
    overview_paper: str = "A3",
    labels: bool = False,
    dot_retry: bool | Callable[[], bool] = False,
) -> ExportResult:
    """Export the harness `yml` (with its sidecar `meta`, default next to it, and the config
    folder) into `out_dir`: the WireViz outputs, the harness plan, the rule report and the
    provenance file. `view` is the harness when it was read already. `overview_pdf` also writes
    the connection overview `<stem>.overview.pdf` (`hds.overview_pdf`, roadmap R102; off by
    default), after the drawing, and the plan names it on its harness sheet.

    Without `force` the export writes nothing when an output of the last export into the
    folder was changed after it (`refused`, AUD-25). Each step that fails is reported in
    `failed`; the others are made. `progress` is called with the name of each step before it
    runs (from the thread of the export). `pdf` also writes `<stem>.pdf` on the sheet `paper`
    (`hds.harness_pdf.SHEETS`, R91), and the overview on the sheet `overview_paper` (one of
    the same, VIS4-07: `export --overview-pdf --paper`). `labels` also writes the label list
    `<stem>.labels.csv` (R142) after the plan. When Graphviz `dot` does not finish the drawing
    in its time limit (`hds.dot_limit`, R200), the render step fails and `dot_stopped` is set;
    with `dot_retry` (the command line) the drawing is tried once more first (a callable is
    asked at that moment: Export project decides by the harnesses before it, SPD-07). The
    rules and the plan of the same export do not draw it again (`one_wait_per_drawing`,
    CHKH-02). The export holds the lock of `out_dir` while it runs (`export_lock`,
    V645-S-05): ExportBusy when another export writes there. No provenance file is written when
    a step failed: the folder does not count as exported then (V645-S-05). Raises
    HarnessError (and the errors of the sidecar and the config) when the harness cannot be
    read."""
    with export_lock(Path(out_dir)):
        return _export_harness(
            yml,
            out_dir,
            meta=meta,
            config_dir=config_dir,
            view=view,
            force=force,
            progress=progress,
            overview_pdf=overview_pdf,
            pdf=pdf,
            paper=paper,
            overview_paper=overview_paper,
            labels=labels,
            dot_retry=dot_retry,
        )


def _export_harness(
    yml: Path,
    out_dir: Path,
    *,
    meta: Path | None = None,
    config_dir: Path | None = None,
    view: HarnessView | None = None,
    force: bool = False,
    progress: Callable[[str], None] | None = None,
    overview_pdf: bool = False,
    pdf: bool = False,
    paper: str = "A3",
    overview_paper: str = "A3",
    labels: bool = False,
    dot_retry: bool | Callable[[], bool] = False,
) -> ExportResult:
    """`export_harness` within the lock of `out_dir`."""
    from hds.adapter import RenderStopped, load_harness
    from hds.provenance import (
        Checks,
        provenance_path,
        read_quietly,
        register_not_moved,
        write_provenance,
    )

    yml, out_dir = Path(yml), Path(out_dir)
    if pdf:
        from hds.harness_pdf import SHEETS

        if paper not in SHEETS:
            raise ValueError(f"{paper}: the paper of the PDF is one of {', '.join(SHEETS)}.")
    if overview_pdf:
        from hds.overview_pdf import OVERVIEW_PAPERS

        if overview_paper not in OVERVIEW_PAPERS:
            raise ValueError(
                f"{overview_paper}: the paper of the overview is one of "
                f"{', '.join(OVERVIEW_PAPERS)}."
            )
    stem = yml.stem
    result = ExportResult(out_dir, stem)
    if view is None:
        view = load_harness(yml, meta, config_dir)
    # a drawing with a graph label of its own shows no revision line (VAL2-05)
    own = own_graph_label(view.yaml_data)
    result.revision = None if own else drawing_revision(view.harness.metadata)
    latest = view.meta.latest_change
    result.sub_version = latest.version if latest is not None else None
    changed = modified_outputs(out_dir, stem) if out_dir.is_dir() else []
    labels_by_hand = f"{stem}{LABELS_SUFFIX}" in changed
    if not labels:  # not written, so not refused on: the warning names it (HF9-27)
        changed = [n for n in changed if n != f"{stem}{LABELS_SUFFIX}"]
    # the provenance of the last export: what the change register was then (HF7-01, HF7-04)
    before = read_quietly(provenance_path(out_dir, stem)) if out_dir.is_dir() else None
    carry: PlanCarry | None = None
    if not force and changed:
        # a filled plan of a harness that did not change stays; the rest is written (HF6-03)
        result.plan_kept = plan_to_keep(out_dir, view, changed)
        if result.plan_kept is None:
            # only the change register changed: the plan is written again with the results
            # carried over (HF7-04)
            overview = f"{stem}{OVERVIEW_SUFFIX}" if overview_pdf else None
            carry = plan_to_carry(out_dir, view, changed, before, overview)
            if carry is None:
                result.refused = changed
                return result
            result.carried = carry.written
            result.carried_cells = carry.typed
            result.carried_from = carry.old_version
            result.carried_sheets = carry.typed_text()
            result.not_carried = carry.left_text()
            result.not_carried_count = carry.left_count
    result.register_note = register_not_moved(before, view) or ""
    if result.register_note:
        result.warnings.append(result.register_note)
    plan_status = _old_plan_check(out_dir, stem) if result.plan_kept is not None else "not made"
    out_dir.mkdir(parents=True, exist_ok=True)
    # No provenance file vouches for a folder that is half made: the old one goes first, the new
    # one is written last (AUD-27).
    provenance_path(out_dir, stem).unlink(missing_ok=True)

    def step(name: str, fn: Callable[[], list[Path]]) -> None:
        if progress is not None:
            progress(name)
        try:
            result.outputs.extend(fn())
        except OSError as exc:  # the output and its folder in plain words, no temp file (CHK-B09)
            result.failed.append(f"{name}: {output_message(exc, out_dir)}")
        except Exception as exc:  # report every step that fails, make the others
            result.failed.append(f"{name}: {exc}")

    def render() -> list[Path]:
        request = None
        if pdf:
            from hds.config import pdf_min_text_mm
            from hds.harness_pdf import title_frame
            from hds.ods import lead_rows

            frame, notes = title_frame(view, yml)
            result.pdf_notes.extend(notes)
            request = PdfRequest(
                frame,
                paper,
                min_text_mm=pdf_min_text_mm(view.config),
                leads=list(lead_rows(view)),
            )
        elif (out_dir / f"{stem}{PDF_SUFFIX}").is_file():
            result.pdf_notes.append(OLD_PDF.format(name=f"{stem}{PDF_SUFFIX}", folder=out_dir))
        result.warnings.extend(result.pdf_notes)
        # the files of the export before, to name those that a stopped drawing leaves (CHKH-04)
        ends = [RENDER_FORMATS[f] for f in DEFAULT_FORMATS] + ([PDF_SUFFIX] if pdf else [])
        before = {p: _written(p) for p in (out_dir / f"{stem}{end}" for end in ends)}

        def stopped(exc: RenderStopped) -> None:
            result.dot_stopped = True
            drawing_stopped(view, exc.stopped)  # the rules do not wait for it again (CHKH-02)
            result.old_drawing = old_drawing_warning(before)
            if result.old_drawing:
                result.warnings.append(result.old_drawing)

        try:
            try:
                return render_files(yml, out_dir, DEFAULT_FORMATS, result.warnings, request)
            except RenderStopped as first:  # a dot that did not answer (R200)
                if not (dot_retry() if callable(dot_retry) else dot_retry):
                    stopped(first)
                    raise
                result.dot_retried = f"{first.stopped} {DOT_TRY_AGAIN.format(name=yml.name)}"
                result.warnings.append(result.dot_retried)
            try:  # a second run of the same input usually finishes
                return render_files(yml, out_dir, DEFAULT_FORMATS, result.warnings, request)
            except RenderStopped as again:
                stopped(again)
                raise RenderStopped(yml.name, again.stopped, tries=2) from again
        finally:
            if request is not None:
                result.sheet = request.done
                result.pdf_notes.extend(request.notes)

    def plan() -> list[Path]:
        from hds.ods import keep_old_plan, verify_plan, write_plan, written_results

        nonlocal plan_status
        old = out_dir / f"{stem}.ods"
        # a replaced plan that people filled in is kept, never overwritten (HF3-04)
        result.kept_written = written_results(old) or 0
        result.kept = keep_old_plan(old, always=old.name in changed)
        overview = f"{stem}{OVERVIEW_SUFFIX}" if overview_pdf else None
        note = result.register_note
        results = carry.results if carry is not None else None
        cells = carry.cells if carry is not None else None
        path = write_plan(view, old, overview, register_note=note, carried=results, cells=cells)
        result.plan_problems = list(
            verify_plan(path, view, overview, register_note=note, carried=results, cells=cells)
        )
        if carry is not None and result.kept is not None:  # never dropped without a word
            left = not_carried_note(old.name, carry, result.kept.name)
            if left:
                result.warnings.append(left)
        plan_status = "failed" if result.plan_problems else "passed"
        return [path]

    def register_check() -> None:
        """The rows of the change register that name a revision or a sheet that the harness and
        its plan do not have (HF7-05)."""
        plan = out_dir / f"{stem}.ods"
        if not view.meta.changes or plan not in result.outputs:
            return
        from hds.odf_read import OdsError, ods_sheet_names
        from hds.ods import register_problems

        try:
            names = ods_sheet_names(plan)
        except (OSError, OdsError):
            return
        result.register_problems = register_problems(view, names)
        result.warnings += [f"{stem}: change register: {text}" for text in result.register_problems]

    def rules() -> list[Path]:
        from hds.drc import release_check, run_drc

        report = run_drc(view, paper if pdf else None)  # judge the text on that paper
        result.rules = rule_counts(report)
        result.release = release_check(view, report)
        txt = out_dir / f"{stem}.drc.txt"
        js = out_dir / f"{stem}.drc.json"
        atomic_write(txt, report.to_text().rstrip("\n") + "\n", backup=False)
        atomic_write(
            js, json.dumps(report.to_dict(), indent=2, ensure_ascii=False) + "\n", backup=False
        )
        return [txt, js]

    def connection_overview() -> list[Path]:
        from hds.overview_pdf import write_overview_pdf

        path = out_dir / f"{stem}{OVERVIEW_SUFFIX}"
        result.overview = write_overview_pdf([view], path, overview_paper)
        return [result.overview.path]

    def label_list() -> list[Path]:
        from hds.ods import write_label_list

        path = out_dir / f"{stem}{LABELS_SUFFIX}"
        result.labels = write_label_list(view, path)
        note = result.labels.note(path.name)
        if note:
            result.warnings.append(note)
        return [path]

    def provenance() -> list[Path]:
        checks = Checks(plan_status, tuple(result.plan_problems), result.rules)
        return [write_provenance(view, out_dir, result.outputs, checks, before)]

    step(STEP_RENDER, render)
    if overview_pdf:
        step(STEP_OVERVIEW, connection_overview)
    elif (out_dir / f"{stem}{OVERVIEW_SUFFIX}").is_file():
        result.warnings.append(OLD_OVERVIEW.format(name=f"{stem}{OVERVIEW_SUFFIX}", folder=out_dir))
    if result.plan_kept is None:
        step(STEP_PLAN, plan)
    else:  # kept as people filled it in; the provenance vouches for it again (HF6-03)
        result.outputs.append(out_dir / f"{stem}.ods")
        if result.overview is not None:  # made without it: say so (HF8-24, FU-03)
            file = result.overview.path.name
            if not names_overview(out_dir / f"{stem}.ods", file):
                result.unnamed_overview = file
    register_check()
    if labels:
        step(STEP_LABELS, label_list)
    elif (out_dir / f"{stem}{LABELS_SUFFIX}").is_file():
        result.old_labels = OLD_LABELS.format(
            name=f"{stem}{LABELS_SUFFIX}",
            folder=out_dir,
            by_hand=OLD_LABELS_BY_HAND if labels_by_hand else "",
        )
        result.warnings.append(result.old_labels)
    step(STEP_RULES, rules)
    # Only a whole export is vouched for: after a failed step (a stopped or failed drawing, a
    # plan or rule report that could not be written) no provenance file says the outputs are
    # current (R200, AUD-27, V645-S-05)
    if result.failed:
        result.warnings.append(NOT_VOUCHED.format(stem=stem))
    else:
        step(STEP_PROVENANCE, provenance)
    return result


__all__ = [
    "DEFAULT_FORMATS",
    "EXPORT_BUSY",
    "LOCK_FILE",
    "NOT_VOUCHED",
    "ExportBusy",
    "export_lock",
    "holding_locks",
    "locked_folders",
    "DOT_TRY_AGAIN",
    "OLD_DRAWING",
    "RENDER_FORMATS",
    "NO_REVISION",
    "OLD_LABELS",
    "OLD_LABELS_BY_HAND",
    "OLD_OVERVIEW",
    "LABELS_SUFFIX",
    "STEP_LABELS",
    "OLD_PDF",
    "OVERVIEW_SUFFIX",
    "PDF_SUFFIX",
    "NOT_CARRIED",
    "PLAN_CARRIED_CELLS",
    "PLAN_CARRIED_NOTE",
    "PLAN_CARRIED_ONLY_CELLS",
    "PLAN_KEPT_NOTE",
    "KEPT_PLAN_NO_OVERVIEW",
    "names_overview",
    "PdfRequest",
    "STEPS",
    "STEP_OVERVIEW",
    "ExportResult",
    "drawing_revision",
    "export_harness",
    "find_dot",
    "keeps_plan",
    "modified_outputs",
    "carries_plan",
    "check_lines",
    "not_carried_note",
    "plan_carried_note",
    "plan_to_carry",
    "register_warning",
    "plan_to_keep",
    "old_drawing_warning",
    "output_names",
    "render_files",
    "rule_counts",
    "use_local_dot",
    "wireviz_problem",
    "with_revision_label",
]
