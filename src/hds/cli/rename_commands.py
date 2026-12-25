# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The command `rename-connector`: a connector of a harness gets a new name, and the sidecars of
the folder that name it follow (roadmap R43; a module of its own since R183)."""

from __future__ import annotations

import argparse
from pathlib import Path

from hds.cli.base import OK, UsageError, _out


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
