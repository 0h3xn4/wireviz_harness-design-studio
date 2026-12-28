# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""`blocks propose` (roadmap R222): which links of the block diagram go together into one
harness, for the goals given in their order; with --create, the proposed harnesses are written as
`blocks new-harness` writes them (end connectors and sidecar fields, no wire, never over a
file)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from hds.cli.base import FAIL, OK, PROG, UsageError, _err, _out
from hds.cli.blocks_base import FOLDER_HELP, _lock_note
from hds.newer_files import OLDER_GOALS

GOALS_HELP = (
    "the goals, the first counting most, with commas between them: fewest (fewest harnesses), "
    "apart (power and signals apart, config/segregation.json), plugs (at most --max-plugs "
    "plugs per harness), one-type (one link type per harness), subsystem (inside one "
    "subsystem); default: the goals of config/proposal.json, else none (one harness per "
    "link); '' for none"
)


def _pairs(values: list[str] | None, what: str) -> list[tuple[str, str]]:
    out = []
    for v in values or ():
        a, sep, b = v.partition(",")
        if not sep or not a.strip() or not b.strip():
            raise UsageError(f"{what}: give two interface ids with a comma, such as IF-1,IF-3.")
        out.append((a.strip(), b.strip()))
    return out


def _ports(values: list[str] | None) -> dict[tuple[str, str], str]:
    """`--port IF-3:PCDU=J2` (nothing after `=`: a connector to fill in)."""
    out: dict[tuple[str, str], str] = {}
    for v in values or ():
        left, sep, conn = v.partition("=")
        link, sep2, block = left.partition(":")
        if not sep or not sep2 or not link.strip() or not block.strip():
            raise UsageError(
                f"--port {v}: give LINK:BLOCK=CONNECTOR, such as IF-3:PCDU=J2 (nothing after = "
                "for a connector to fill in)."
            )
        out[(link.strip(), block.strip())] = conn.strip()
    return out


def _kinds(values: list[str] | None) -> dict[str, str]:
    out = {}
    for v in values or ():
        link, sep, kind = v.partition("=")
        if not sep or not link.strip() or not kind.strip():
            raise UsageError(f"--kind {v}: give LINK=KIND, such as IF-11=Bench.")
        out[link.strip()] = kind.strip()
    return out


def settings_of(args: argparse.Namespace, diagram: Any, team: Any = None) -> Any:
    """The settings of `blocks propose` from its options; `team`: the goals of the team
    (`hds.proposal.TeamGoals` of config/proposal.json, D7), taken when --goals is not given.
    Raises `UsageError`."""
    from hds.proposal import GOALS, PLUGS, Settings

    if args.goals is None and team is not None:
        args.goals = ",".join(team.goals)
        if args.max_plugs is None:
            args.max_plugs = team.max_plugs
    goals = [g.strip() for g in (args.goals or "").split(",") if g.strip()]
    unknown = [g for g in goals if g not in GOALS]
    if unknown:
        raise UsageError(f"--goals: {', '.join(unknown)}: give some of {', '.join(GOALS)}.")
    if PLUGS in goals and args.max_plugs is None:
        raise UsageError("--goals plugs needs --max-plugs N (there is no default).")
    if args.max_plugs is not None and args.max_plugs < 1:
        raise UsageError("--max-plugs: give a whole number of 1 or more.")
    known = diagram.types.offered_kinds()
    if args.model is not None and args.model not in known:
        raise UsageError(f"--model: give one of {', '.join(known)}.")
    for link in [*(a for a, _ in _pairs(args.together, "--together")), *(args.alone or [])]:
        if diagram.interface(link) is None:
            raise UsageError(f"The block diagram has no interface {link}.")
    return Settings(
        tuple(goals),
        args.max_plugs,
        not args.per_model,
        args.model,
        _ports(args.port),
        tuple(_pairs(args.together, "--together")),
        frozenset(args.alone or ()),
        _kinds(args.kind),
    )


def _replaced(old: Any, new: Any, path: Path) -> str:
    """What `--save-goals` replaced: `` (before: apart, fewest; the old file is
    proposal.json.bak)``, and a most plugs that the new goals drop (PRW-16)."""
    if old is None:
        return ""
    words = ", ".join(old.goals) or "no goal"
    if old.max_plugs is not None:
        words += f"; max_plugs {old.max_plugs}"
    dropped = ""
    if old.max_plugs is not None and new.max_plugs is None:
        dropped = f"; max_plugs {old.max_plugs} is not kept (give --max-plugs to keep it)"
    return f" (before: {words}; the old file is {path.name}.bak{dropped})"


def _blocks_propose(folder: Path, diagram: Any, args: argparse.Namespace) -> int:
    """`blocks propose [DIR] [--goals G,...] [--max-plugs N] [--model M] [--create]`: the
    proposal as text (or JSON); --create writes its ticked harnesses."""
    from dataclasses import replace

    from hds.block_harness import NewHarnessError, make_harnesses, taken_names
    from hds.blocks import FILE_NAME
    from hds.connection_list import load_views
    from hds.proposal import (
        TEAM_GOALS_FILE,
        TeamGoals,
        batch_rows,
        first_names,
        propose_for,
        read_facts,
        read_team_goals,
        write_team_goals,
        wrong_choices,
    )

    errors = [p for p in diagram.check() if p.severity == "error"]
    if errors:
        for p in errors:
            _err(p.text())
        _err(f"{FILE_NAME} has errors: fix them first (blocks check).")
        return FAIL
    config = Path(args.config) if args.config is not None else None
    config_dir = config if config is not None else folder / "config"
    stream = _err if args.json else _out
    given = args.goals is not None
    try:
        team = read_team_goals(config_dir if config_dir.is_dir() else None)
    except ValueError as exc:
        if not given:  # the goals of the team are what this run would use
            _err(f"{exc} Give --goals to work with other goals (with --save-goals to replace it).")
            return FAIL
        team = None  # --goals gives the goals: the file is not needed (PRW-17)
        _err(f"{PROG} blocks propose: warning: {exc} Not used: --goals gives the goals.")
    settings = settings_of(args, diagram, team)
    if team is not None and not given:
        stream(f"The goals of config/{TEAM_GOALS_FILE} (the team's order); --goals for others.")
    views = load_views(folder) if any(folder.glob("*.yml")) else []
    facts = read_facts(folder, diagram, views, config)
    wrong = wrong_choices(diagram, facts.library, settings)
    if wrong:
        raise UsageError(" ".join(wrong))
    proposal = propose_for(diagram, facts, settings)
    if args.first_name is not None and proposal.rows:
        try:
            names = first_names(proposal.rows, args.first_name, taken_names(folder))
        except ValueError as exc:
            raise UsageError(f"--first-name: {exc}") from exc
        rows = tuple(replace(r, name=n) for r, n in zip(proposal.rows, names, strict=True))
        proposal = replace(proposal, rows=rows)
    if args.save_goals:  # only once every option is known to be right (PRW-16)
        new = TeamGoals(settings.goals, settings.max_plugs).keeping_sources(team)
        try:
            path = write_team_goals(config_dir, new)
        except (OSError, ValueError) as exc:
            _err(f"--save-goals: {exc}")
            return FAIL
        older = f". {OLDER_GOALS}" if team is None else ""  # the first save (UPG-11)
        stream(f"wrote {path}: the goals of the team{_replaced(team, new, path)}{older}")
    if args.json:
        _out(json.dumps(proposal.to_dict(), indent=2, ensure_ascii=False))
    else:
        _out(proposal.text())
    if not args.create:
        return OK
    try:
        made = make_harnesses(diagram, folder, batch_rows(proposal.rows), facts.library)
    except NewHarnessError as exc:
        raise UsageError(str(exc)) from exc
    for m in made:
        stream(f"wrote {m.path} (kind {m.kind or 'not set'})")
    if not made:
        stream("nothing to make: no harness is ticked")
    else:
        _lock_note(folder, harnesses=True)
    return OK


def add_propose_action(acts: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """The action `blocks propose`."""
    q = acts.add_parser(
        "propose",
        help="propose which links go together into one harness, for goals in their order "
        "(nothing is written without --create)",
        usage=f"{PROG} blocks propose [DIR] [--goals G,...] [--max-plugs N] [--model MODEL] "
        "[--per-model] [--port LINK:BLOCK=CONNECTOR] [--together A,B] [--alone LINK] "
        "[--kind LINK=KIND] [--first-name NAME] [--save-goals] [--config DIR] [--json] [--create]",
    )
    q.add_argument("folder", nargs="?", default=".", metavar="DIR", help=FOLDER_HELP)
    q.add_argument("--goals", metavar="G,...", help=GOALS_HELP)
    q.add_argument(
        "--max-plugs",
        type=int,
        metavar="N",
        help="the most box connectors a harness may plug into (goal plugs; no default)",
    )
    q.add_argument(
        "--model",
        metavar="MODEL",
        help="only the links of this model, or only the links to test equipment with a harness "
        "kind that is no model (such as a bench cable kind of the project); default: every "
        "model not built yet",
    )
    q.add_argument(
        "--per-model",
        action="store_true",
        help="group each model on its own (default: the same harnesses for every model)",
    )
    q.add_argument(
        "--port",
        action="append",
        metavar="LINK:BLOCK=CONNECTOR",
        help="the box connector of a link at a block, where HDS cannot tell (nothing after = "
        "for a connector to fill in); may be repeated",
    )
    q.add_argument(
        "--together",
        action="append",
        metavar="A,B",
        help="keep two links in one harness; may be repeated",
    )
    q.add_argument(
        "--alone", action="append", metavar="LINK", help="keep a link alone; may be repeated"
    )
    q.add_argument(
        "--kind",
        action="append",
        metavar="LINK=KIND",
        help="the kind of the harness of a link to a block without models (an EGSE); may be "
        "repeated",
    )
    q.add_argument(
        "--first-name",
        metavar="NAME",
        help="the name of the first new harness, such as W101; the others take the next "
        "numbers (default: the next free names of the series of each kind)",
    )
    q.add_argument(
        "--save-goals",
        action="store_true",
        help="save the goals in their order and --max-plugs in config/proposal.json, as the "
        "goals of the team that the window and this command start from",
    )
    q.add_argument("--config", metavar="DIR", help="the config folder (default: DIR/config)")
    q.add_argument("--json", action="store_true", help="the proposal as JSON")
    q.add_argument(
        "--create",
        action="store_true",
        help="write the proposed harnesses (but those marked not ticked) as blocks new-harness "
        "writes them (never over a file)",
    )
