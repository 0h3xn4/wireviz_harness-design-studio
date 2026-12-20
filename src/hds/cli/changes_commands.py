# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The command `changes`: the change register of a harness from the command line (roadmap
R122), the same register as Design > Change register… (`hds.change_register`).

    harness-design-studio changes H.yml [--json]
    harness-design-studio changes H.yml --add [VERSION] --text TEXT [--by NAME]
                                  [--date YYYY-MM-DD] [--revision REV] [--sheets SHEETS]
    harness-design-studio changes H.yml --suggest REV

`--add` writes one row at the end through the strict sidecar check, only the sidecar (its
`.bak` kept, the `.yml` untouched), and prints the row it wrote; it fills in no day and no name
that were not given, and the latest WireViz revision unless `--revision` is given, as the window
offers it (HF8-26). A version that does not move forward is refused (HF8-02). `--suggest`
prints the text that Suggest from Git… would put in and writes nothing. Rows are changed and
removed in the window, where undo exists.

Human factors: a team that exports at night from Git otherwise edits `changes:` by hand and
breaks the sidecar, or forgets the row because it needs the Workbench; then the bench gets an
export without the change it must rework. A version already in the register is refused, and
the row written is printed."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import TYPE_CHECKING

from hds.cli.base import FAIL, OK, PROG, UsageError, _err, _harness_config, _input, _out

if TYPE_CHECKING:
    from hds.change_register import VersionPattern
    from hds.meta import Change
    from hds.yaml_writer import HarnessDoc

#: what a row of the text list shows for a missing day, name or text (as the plan)
TO_FILL_IN = "to fill in"
#: the options that go with --add only
ADD_ONLY = ("text", "by", "date", "revision", "sheets")
#: the end of the export's warning for a sheet that the plan does not have (`hds.ods`)
SHEET_PROBLEM = "is not a sheet of this plan"


def _pattern(args: argparse.Namespace, yml: Path, kind: str | None) -> VersionPattern:
    """The version pattern of the team: `plan.json` `change_version` of the config folder of
    the harness (`--config DIR`, else `config/` next to it), `SV{n:03}` without one, with the
    line that says where it comes from (`hds.change_register.version_pattern`, HF7-06). A config
    that cannot be read stays an error of the command."""
    from hds.change_register import version_pattern
    from hds.config import load_config

    folder, _default = _harness_config(args.config, yml)
    config = load_config(folder, kind)
    return version_pattern(lambda: config)


def _row_line(change: Change) -> str:
    """One row of the register as a line: version, day, name, text, then the revision and the
    sheets in brackets when given."""
    parts = [change.version]
    parts += [change.date or TO_FILL_IN, change.by or TO_FILL_IN, change.text or TO_FILL_IN]
    extra = [f"revision {change.revision}"] if change.revision else []
    extra += [f"sheets {change.sheets}"] if change.sheets else []
    line = "  ".join(parts)
    return f"{line}  [{'; '.join(extra)}]" if extra else line


def cmd_changes(args: argparse.Namespace) -> int:
    """`changes HARNESS`: list, add (`--add`) or suggest (`--suggest REV`) a row of the change
    register of the harness."""
    from hds.change_register import (
        COLUMNS,
        add_change,
        latest_revision,
        next_version,
        off_pattern_note,
    )
    from hds.files import FileLock

    yml = _input(args.file)
    if args.add is None:
        given = [f"--{k}" for k in ADD_ONLY if getattr(args, k) is not None]
        if given:
            raise UsageError(f"{given[0]} goes with --add (a new row of the register).")
    if args.json and (args.add is not None or args.suggest is not None):
        raise UsageError("--json goes with the list of the register only.")
    if args.suggest is not None:
        return _suggest(yml, args.suggest.strip())
    from hds.yaml_writer import HarnessDoc

    doc = HarnessDoc.load(yml)
    used = _pattern(args, yml, doc.meta.harness.kind)
    pattern = used.pattern
    if args.add is None:
        changes = doc.meta.changes
        upcoming = next_version(changes, pattern)
        if args.json:
            rows = [{k: getattr(c, k) for k in COLUMNS} for c in changes]
            out = {"harness": yml.name, "pattern": pattern, "next_version": upcoming}
            _out(json.dumps({**out, "changes": rows}, indent=2, ensure_ascii=False))
            return OK
        if not changes:
            _out(f"{yml.name}: the change register is empty (next version {upcoming}).")
            _out(used.note)
            _out("Add a row: --add --text TEXT [--by NAME] [--date YYYY-MM-DD].")
            return OK
        rows_word = "1 row" if len(changes) == 1 else f"{len(changes)} rows"
        _out(
            f"{yml.name}: change register, {rows_word} (latest {changes[-1].version}, "
            f"next version {upcoming})"
        )
        for c in changes:
            _out(_row_line(c))
        _out(used.note)
        return OK
    if args.text is None or not args.text.strip():
        raise UsageError("--add needs --text TEXT: what changed, for the cable maker.")
    # the latest WireViz revision unless one is given, as the window offers it (HF8-26)
    revision = args.revision if args.revision is not None else latest_revision(doc.data)
    change, sidecar = add_change(
        yml,
        args.text,
        version=args.add or None,
        date=args.date,
        by=args.by,
        revision=revision or None,
        sheets=args.sheets,
        pattern=pattern,
    )
    _out(f"added {_row_line(change)}")
    note = off_pattern_note(change.version, pattern)
    if note:
        _err(f"note: {note}")
    for problem in _row_problems(args, yml, doc, change):
        _err(f"note: {problem}; the export warns about it too.")
    if sidecar is not None:
        _out(f"wrote {sidecar} (the old file kept as .bak; {yml.name} unchanged)")
    holder = FileLock(yml).holder()
    if holder is not None:
        _err(
            f"note: {yml.name} is open in a Workbench ({holder.describe()}); it keeps the new "
            "row when it saves (it asks first only when its change register was edited there)."
        )
    return OK


def _row_problems(
    args: argparse.Namespace, yml: Path, doc: HarnessDoc, change: Change
) -> list[str]:
    """What the export would warn about the new row (HF7-05, HF8-26): a revision that is not a
    revision of the WireViz metadata, and a sheet that the plan of the harness does not have
    (the plan is made in a temporary folder to read its sheet names, only when a sheet other
    than `all` is named). Each text as the export words it (`hds.ods.register_problems`)."""
    import tempfile

    from hds.adapter import load_harness
    from hds.odf_read import OdsError, ods_sheet_names
    from hds.ods import register_problems, write_plan

    named = [p.strip() for p in (change.sheets or "").split(",") if p.strip()]
    if change.revision is None and all(p.casefold() == "all" for p in named):
        return []
    folder, _default = _harness_config(args.config, yml)
    view = load_harness(yml, None, folder)
    names: list[str] = []
    if any(p.casefold() != "all" for p in named):
        try:
            with tempfile.TemporaryDirectory() as tmp:
                names = ods_sheet_names(write_plan(view, Path(tmp) / f"{yml.stem}.ods"))
        except (OSError, OdsError, ValueError):
            names = []
    own = f"{change.version}: "
    found = [p for p in register_problems(view, names) if p.startswith(own)]
    if not names:  # no plan to compare with: the sheets stay for the export to check
        found = [p for p in found if not p.endswith(SHEET_PROBLEM)]
    return found


def _suggest(yml: Path, rev: str) -> int:
    """`changes HARNESS --suggest REV`: the text of Suggest from Git… on the standard output,
    nothing written. No text (a note on the standard error) when nothing but the places and
    the register changed since REV. A folder outside Git is said in the words of the window,
    not Git's own (HF8-25)."""
    import shutil

    from hds.adapter import load_harness
    from hds.change_register import NOT_IN_GIT, suggest_from_git
    from hds.git_show import git_work_tree

    if not rev:
        raise UsageError("--suggest needs a Git revision: a tag, a branch or a commit.")
    if shutil.which("git") is not None and not git_work_tree(yml.parent):
        _err(f"{PROG} changes: {NOT_IN_GIT} Give the text with --add --text TEXT.")
        return FAIL
    text = suggest_from_git(yml, rev, load_harness(yml))
    if not text:
        _err(f"{yml.name}: nothing changed since {rev} (the places and the register left out).")
        return OK
    _out(text)
    return OK


def add_changes_parser(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """The command `changes`."""
    p = sub.add_parser(
        "changes",
        help="list the change register of a harness, add a row, or suggest its text from Git",
    )
    p.add_argument("file", help="the WireViz .yml file")
    g = p.add_mutually_exclusive_group()
    g.add_argument(
        "--add",
        nargs="?",
        const="",
        metavar="VERSION",
        help="add a row at the end (the version: default the next one of plan.json "
        "change_version, SV001 ...); writes the sidecar only, the old one kept as .bak",
    )
    g.add_argument(
        "--suggest",
        metavar="REV",
        help="print the text that Suggest from Git… proposes: what changed in the harness since "
        "this Git tag, branch or commit; writes nothing",
    )
    p.add_argument("--text", help="with --add: what changed (necessary)")
    p.add_argument("--by", metavar="NAME", help="with --add: who made the change")
    p.add_argument(
        "--date", metavar="YYYY-MM-DD", help="with --add: the day of the change (no default)"
    )
    p.add_argument(
        "--revision",
        metavar="REV",
        help="with --add: the WireViz revision the row belongs to (default: the latest revision "
        'of the harness; "" for none)',
    )
    p.add_argument("--sheets", help="with --add: the sheets the change touches")
    p.add_argument("--json", action="store_true", help="list the register as JSON")
    p.add_argument(
        "--config",
        help="the config folder of plan.json change_version (default: config/ next to the "
        "harness; none for none)",
    )
    p.set_defaults(fn=cmd_changes)
