# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The command `rename-signal` (roadmap R179): `rename-signal OLD NEW --project DIR` renames a
signal in every harness of the folder (each pin label and wire label that is `OLD` as a whole,
case and all; `hds.signal_rename`), with the list of places first."""

from __future__ import annotations

import argparse
from pathlib import Path

from hds.cli.base import FAIL, OK, UsageError, _err, _out


def cmd_rename_signal(args: argparse.Namespace) -> int:
    """`rename-signal OLD NEW --project DIR [--dry-run]`: the places per harness, the case twins
    (not changed) and what else names the signal (config files, library entries, sidecar
    functions: change it there too); then (without `--dry-run`) every harness that changes is
    written as one step, each with its `.bak`. Code 1 when nothing can be written (OLD is in no
    harness, NEW is taken in a harness that holds OLD, WireViz refuses the name, a file cannot
    be written: then no file changes) or a harness cannot be read (the others are renamed)."""
    from hds.files import PairError, files_message
    from hds.signal_rename import RenameError, plan_rename, write_rename

    folder = Path(args.project)
    if not folder.is_dir():
        raise UsageError(f"There is no project folder {folder}.")
    try:
        plan = plan_rename(folder, args.old, args.new)
    except RenameError as exc:
        raise UsageError(str(exc)) from exc
    for path, why in plan.problems:
        _err(f"{path.name}: cannot be read, so it is not renamed: {why}")
    why = plan.blocked()
    verb = "would change" if args.dry_run or why else "changes"
    for change in plan.changes:
        note = "" if change.writable else " (the file cannot be written)"
        _out(f"{change.harness}: {verb}{note}:")
        for place in change.places:
            _out(f"  {place.change(plan.new)}")
    if plan.twins:
        _out("other case, not changed (rename each one by itself if it is the same signal):")
        for place in plan.twins:
            _out(f"  {place.full()}")
    if plan.also:
        _out("named elsewhere, not changed:")
        for line in plan.also:
            _out(f"  {line}")
    _out(plan.summary())
    if why:
        _err(f"nothing renamed: {why}.")
        return FAIL
    if args.dry_run:
        _out("--dry-run: nothing written")
        return FAIL if plan.problems else OK
    try:
        written = write_rename(plan)
    except RenameError as exc:
        _err(str(exc))
        return FAIL
    except PairError as exc:
        _err(files_message(exc))
        return FAIL
    for path in written:
        _out(f"wrote {path.name} (the old file kept as .bak)")
    return FAIL if plan.problems else OK


def add_rename_signal_parser(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """The command `rename-signal`."""
    p = sub.add_parser(
        "rename-signal",
        help="rename a signal (each pin label and wire label that is OLD) in every harness of "
        "a folder; the list comes first",
    )
    p.add_argument("old", metavar="OLD", help="the signal name now (whole name, case matters)")
    p.add_argument("new", metavar="NEW", help="its new name")
    p.add_argument("--project", metavar="DIR", required=True, help="the folder of the harnesses")
    p.add_argument(
        "--dry-run", action="store_true", help="list the places per harness; write nothing"
    )
    p.set_defaults(fn=cmd_rename_signal)
