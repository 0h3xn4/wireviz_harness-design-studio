# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The command `parts`: the BOM step of a project (roadmap R99). `parts replace OLD NEW
--project DIR` replaces a part number (a generic part of the materials list, R98) by the actual
one in every harness of the folder (`hds.part_replace`), with the change list first. `parts used
MPN --project DIR` lists every item of every harness that holds the part (`hds.part_uses`,
roadmap R182)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from hds.cli.base import FAIL, OK, UsageError, _err, _out


def unlisted_note(new: str, harnesses: list[str]) -> str:
    """The note of a typed part number that is in no record of the parts list (HF9-04)."""
    return (
        f"note: {new} is in no record of the parts list (parts.json) of {', '.join(harnesses)}: "
        "the rule Approved parts (part-unapproved) warns, and blocks a release, until the part "
        "is added there with its approval and picked by its part ID"
    )


def cmd_parts_replace(args: argparse.Namespace) -> int:
    """`parts replace OLD NEW --project DIR [--manufacturer M] [--pn PN] [--dry-run]`: the
    change list per harness, then (without `--dry-run`) each harness written once with its
    `.bak`. Code 1 when a harness cannot be read or written (the others are written), or when
    an item keeps the old part (a wire of a cable with several wires, R104 TPL-10)."""
    from hds.part_replace import ReplaceError, Replacement, plan_replace, write_replace

    folder = Path(args.project)
    if not folder.is_dir():
        raise UsageError(f"There is no project folder {folder}.")
    try:
        rep = Replacement(args.old.strip(), args.new.strip(), args.manufacturer, args.pn)
    except ReplaceError as exc:
        raise UsageError(str(exc)) from exc
    plan = plan_replace(folder, rep)
    for path, why in plan.problems:
        _err(f"{path.name}: cannot be read: {why}")
    if plan.new_is_part:
        _out(
            f"{rep.new} is a part of parts.json: its pn, and the mpn and manufacturer that "
            "parts.json gives, are written (per wire in a bundle)"
        )
    else:
        _out(f"{rep.new} is not a part of parts.json: it is written as the mpn")
    if plan.new_unlisted:
        _out(unlisted_note(rep.new, plan.new_unlisted))
    verb = "would change" if args.dry_run else "changes"
    for change in plan.changes:
        note = "" if change.writable else " (the file cannot be written)"
        _out(f"{change.harness}: {verb}{note}:")
        for line in change.lines:
            _out(f"  {line}")
        for line in change.refused:
            _out(f"  left: {line}")
    _out(plan.summary())
    refused = any(c.refused for c in plan.changes)
    if refused:
        _err("some items keep the old part (see 'left:' above); nothing of theirs is written")
    if args.dry_run or not plan.changes:
        if args.dry_run:
            _out("--dry-run: nothing written")
        return FAIL if plan.problems or refused else OK
    result = write_replace(plan)
    for harness, _lines in result.written:
        _out(f"wrote {harness}.yml (the old file kept as .bak)")
    for harness, why in result.left:
        _err(f"{harness}: left as it was: {why}")
    return FAIL if result.left or plan.problems or refused else OK


def cmd_parts_used(args: argparse.Namespace) -> int:
    """`parts used PATTERN --project DIR [--format text|json]`: every item of the harnesses of
    the folder that holds the part (`hds.part_uses`, roadmap R182): one row per harness and
    item, found by a part number (WireViz `mpn`, `pn`, `spn`, the sidecar `part_id`), case
    ignored, `*` for any text and `?` for one character. TSV (or JSON) on the standard output,
    the summary on the standard error stream. Code 1 when no item holds it."""
    from hds.connection_list import load_views
    from hds.part_uses import find_part, part_json, part_near, part_summary, part_text, part_uses

    folder = Path(args.project)
    if not folder.is_dir():
        raise UsageError(f"There is no project folder {folder}.")
    if not args.part.strip():
        raise UsageError("parts used needs a part number, such as EX-DS09S-BS or 'D38999/26*'.")
    every = part_uses(load_views(folder))
    rows = find_part(every, args.part)
    if args.format == "json":
        sys.stdout.write(part_json(args.part, rows))
    elif rows:  # the heading row only above a row (as wires --signal, CHKF-08)
        sys.stdout.write(part_text(rows))
    near = part_near(every, args.part) if not rows else []
    _err(part_summary(args.part, rows, near))
    return OK if rows else FAIL


def add_parts_parser(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """The command `parts` with its subcommands `replace` and `used`."""
    p = sub.add_parser(
        "parts",
        help="the parts of a project: replace a part number everywhere, or list where it is used",
    )
    p.set_defaults(fn=cmd_parts_replace)  # its one action; argparse asks for it
    actions = p.add_subparsers(dest="action", metavar="action", required=True)
    q = actions.add_parser(
        "replace",
        help="replace a part number (a generic part) by the actual one in every harness of "
        "a folder",
    )
    q.add_argument("old", metavar="OLD", help="the part number to replace (mpn, pn or part ID)")
    q.add_argument(
        "new",
        metavar="NEW",
        help="the actual part: a part ID of parts.json, or the manufacturer part number",
    )
    q.add_argument("--project", metavar="DIR", required=True, help="the folder of the harnesses")
    q.add_argument("--manufacturer", metavar="M", help="the manufacturer to write")
    q.add_argument("--pn", metavar="PN", help="the own part number (WireViz pn) to write")
    q.add_argument(
        "--dry-run", action="store_true", help="list the changes per harness; write nothing"
    )
    q.set_defaults(fn=cmd_parts_replace)
    u = actions.add_parser(
        "used",
        help="every harness, connector and cable of a folder that holds a part (case ignored; "
        "* for any text, ? for one character)",
    )
    u.add_argument(
        "part",
        metavar="PATTERN",
        help="the part number: a WireViz mpn, pn or spn, or a sidecar part_id",
    )
    u.add_argument("--project", metavar="DIR", required=True, help="the folder of the harnesses")
    u.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="text (TSV, the default) or json",
    )
    u.set_defaults(fn=cmd_parts_used)
