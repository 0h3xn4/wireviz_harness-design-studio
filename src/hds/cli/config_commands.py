# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The commands on the config folder: config (make a folder, apply a profile, add a family
pattern, set or unset a key) and import-parts (merge a parts list into parts.json). Split from
`harness_commands` (R142) when the export grew."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from hds.cli.base import FAIL, OK, PROG, UsageError, _err, _input, _out


class _Edit(argparse.Action):
    """`--set FILE.KEY VALUE` and `--unset FILE.KEY` into one list, in the order given."""

    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: str | Sequence[Any] | None,
        option_string: str | None = None,
    ) -> None:
        edits = list(getattr(namespace, self.dest) or [])
        if option_string == "--set" and isinstance(values, (list, tuple)):
            edits.append((str(values[0]), str(values[1])))
        else:
            edits.append((str(values), None))
        setattr(namespace, self.dest, edits)


def cmd_config(args: argparse.Namespace) -> int:
    from hds import config
    from hds.reqs import REQUIREMENTS_FILE, load_requirements

    if args.edits:
        return config_edit(args)
    if args.family_patterns and args.reviewed:
        raise UsageError("--add-family-pattern does not go with --reviewed.")
    if args.reviewed and not args.apply_profile:
        raise UsageError("--reviewed goes with --apply-profile.")
    if args.apply_profile and args.apply_profile not in config.PROFILES:
        known = ", ".join(config.PROFILES)
        raise UsageError(f"Unknown profile '{args.apply_profile}'; known: {known}.")
    directory = Path(args.dir)
    written, notes = list(config.init_config(directory)), []
    if args.apply_profile:
        before = config.reviewed_files(directory, args.apply_profile)
        profiled = config.write_profile(directory, args.apply_profile, args.reviewed)
        written += profiled
        if not args.reviewed:  # HF6-13: a reviewed file made a placeholder again is named
            notes = config.profile_lines(directory, args.apply_profile, before, profiled)
    if args.family_patterns:
        written += config_family_patterns(directory, args.family_patterns)
    for line in [f"wrote {p}" for p in dict.fromkeys(written)] + notes:
        _out(line)
    if not written:
        _out(f"{directory}: nothing to write")
    if args.apply_profile or args.family_patterns:
        config_family_notes(directory)
    for p in config.check_config(directory):  # every file, of the kind folders too
        kind = p.parent.name
        _out(
            f"checked {config.KINDS_DIR}/{kind}/{p.name}: replaces {p.name} for harness kind {kind}"
        )
    for line in config.config_warnings(directory):  # stops nothing (review entry 1, 6.38.0)
        _out(f"warning: {line}")
    empty_kind_warnings(directory)
    if (directory / config.LIBRARY_FILE).is_file():
        config.library_kicad(directory)  # the whole file is strict: folder, exclude and kicad
        _out(f"checked {config.LIBRARY_FILE}")
    listed = load_requirements(directory)  # strict too; a RequirementsError names the line
    if listed is not None:
        _out(f"checked {REQUIREMENTS_FILE}: {len(listed.ids)} requirement IDs")
    return OK


def config_family_patterns(directory: Path, pairs: Sequence[Sequence[str]]) -> list[Path]:
    """`config DIR --add-family-pattern FAMILY PATTERN`: add each pattern to the `match` list of
    its family of `parts.json` (R104 TPL-28); the checks of `config --set`, all or nothing. A
    family that the file does not have is refused: no rating is made up here."""
    from hds.config import ConfigError
    from hds.family_gaps import plan_add_patterns

    adding: dict[str, list[str]] = {}
    for family, pattern in pairs:
        if not pattern.strip():
            raise UsageError("--add-family-pattern: give a pattern that is not empty.")
        adding.setdefault(family.strip(), []).append(pattern.strip())
    try:
        plan = plan_add_patterns(directory, adding)
    except ConfigError as exc:
        raise UsageError(str(exc)) from None
    for family, patterns in adding.items():
        _out(f"family {family}: match {', '.join(patterns)} added")
    return list(plan.write())


def config_family_notes(directory: Path) -> None:
    """After `--apply-profile` or `--add-family-pattern`: one note per connector of the project
    folder (the folder of the config folder) with a pigtail or a family-like type that no
    family of `parts.json` matches, with the command that adds its MPN (R104 TPL-28)."""
    from hds.family_gaps import project_gaps

    def quoted(text: str) -> str:
        return f'"{text}"' if any(ch.isspace() or ch in "()" for ch in text) else text

    for g in project_gaps(directory.resolve().parent, directory):
        where = (
            f"note: {g.text()} matches no family of parts.json; its contact current is not checked"
        )
        if g.pattern is None:
            _out(f"{where}. Give it a WireViz mpn (or a part ID) to add it to a family.")
            continue
        family = quoted(g.family) if g.family else "FAMILY"
        _out(
            f"{where}. To add it: harness-design-studio config {quoted(str(directory))} "
            f"--add-family-pattern {family} {quoted(g.pattern)}"
        )


def config_edit(args: argparse.Namespace) -> int:
    """`config DIR --set FILE.KEY VALUE` and `--unset FILE.KEY`: the planner of `hds.config`,
    the same as the Config window. All or nothing: a refused edit writes no file."""
    from hds import config

    if args.apply_profile or args.reviewed or args.family_patterns:
        raise UsageError(
            "--set and --unset do not go with --apply-profile, --reviewed or --add-family-pattern."
        )
    for target, _value in args.edits:
        try:
            config.split_target(target)
        except config.ConfigError as exc:
            raise UsageError(str(exc)) from None
    directory = Path(args.dir)
    plan = config.plan_edits(directory, args.edits)
    written = config.init_config(directory)  # nothing in a kind folder: the key's file only
    for edit in plan.edits:
        _out(edit.text())
    removed = plan.removed()  # a kind file that an unset left with no value
    written += plan.write()
    for p in removed:
        _out(f"removed {p}")
    for p in dict.fromkeys(written):
        _out(f"wrote {p}")
    for note in plan.notes():
        _out(note)
    empty_kind_warnings(directory)
    return OK


def empty_kind_warnings(directory: Path) -> None:
    """A warning for each file of a kind folder that holds no value and hides the base file
    (`config --set` into a kind folder wrote them before 6.47.0), with the command that removes
    it. The command removes nothing by itself."""
    from hds import config

    for line in config.empty_kind_lines(directory, f"{PROG} config"):
        _out(f"warning: {line}")


def cmd_import_parts(args: argparse.Namespace) -> int:
    from hds.drc.parts import import_parts

    src = _input(args.file)
    directory = Path(args.config)
    if not directory.is_dir():
        raise FileNotFoundError(f"There is no config folder {directory}.")
    result = import_parts(src, directory)
    counts = ", ".join(
        f"{len(names)} {word}"
        for word, names in (
            ("added", result.added),
            ("updated", result.updated),
            ("unchanged", result.unchanged),
        )
    )
    _out(f"parts: {counts}{result.rows_left_out}; wrote {result.path}")  # HF6-20
    taken = ", ".join(f"{heading} -> {key}" for heading, key in result.columns)
    _out(f"columns read: {taken}")
    _out(f"columns left out: {', '.join(result.left_out) if result.left_out else 'none'}")
    if result.recorded:
        source = result.source
        _out(f"recorded {source.get('file')} (sha256 {source.get('sha256')}) in _imports")
    if result.placeholder:  # R104 TPL-12: never a silent placeholder
        _out(
            "note: parts.json is still a placeholder: the rules and the plan do not use it until "
            f"a person sets placeholder false (config {directory} --set parts.placeholder false)"
        )
    for p in result.problems:
        _err(p)
    return OK if result.ok else FAIL


def add_config_parsers(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """The commands on the config folder: config and import-parts."""
    p = sub.add_parser("config", help="make a config folder (files to fill in)")
    p.add_argument("dir", help="the config folder")
    p.add_argument("--apply-profile", metavar="NAME", help="write the files of a profile")
    p.add_argument(
        "--reviewed", action="store_true", help="mark filled-in profile files as reviewed"
    )
    p.add_argument(
        "--add-family-pattern",
        dest="family_patterns",
        nargs=2,
        action="append",
        default=[],
        metavar=("FAMILY", "PATTERN"),
        help="add an MPN pattern to a family of parts.json, for example --add-family-pattern "
        "'Micro-D (MIL-DTL-83513)' 'MDM-*' (repeatable; the family must exist)",
    )
    p.add_argument(
        "--set",
        dest="edits",
        nargs=2,
        action=_Edit,
        default=[],
        metavar=("FILE.KEY", "VALUE"),
        help="set one key, for example --set derating.contact_current_factor 0.5 (repeatable)",
    )
    p.add_argument(
        "--unset",
        dest="edits",
        action=_Edit,
        default=[],
        metavar="FILE.KEY",
        help="remove one key (repeatable)",
    )
    p.set_defaults(fn=cmd_config)

    p = sub.add_parser("import-parts", help="merge a parts list into config/parts.json")
    p.add_argument("file", help="CSV, TSV, JSON, XLSX or ODS parts list")
    p.add_argument("--config", required=True, help="the config folder")
    p.set_defaults(fn=cmd_import_parts)
