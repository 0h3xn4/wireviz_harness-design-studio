# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""What a proposal reads from a project folder (roadmap R222): the harnesses against the block
diagram, their kinds and the box connectors they take, the connector library and the category
pairs of `config/segregation.json`. The command line and the Workbench read it the same way."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from hds.adapter import HarnessView
from hds.block_harness import kinds_of_harnesses, project_library
from hds.block_verify import Verification, verify
from hds.blocks import Diagram
from hds.config import CHECKS, ConfigError, load_config
from hds.drc import box_uses
from hds.library import Library
from hds.newer_files import newer
from hds.proposal.links import GOALS, PLUGS, BoxUse

SEGREGATION_KEY = "category_pairs_to_separate"


@dataclass(frozen=True)
class ProjectFacts:
    """The facts of a folder that `hds.proposal.propose` takes."""

    result: Verification
    library: Library | None
    harness_kinds: dict[str, str | None]
    uses: tuple[tuple[str, str | None, Sequence[BoxUse]], ...]
    pairs: tuple[tuple[str, str], ...] | None
    pairs_why: str
    # the config folder, and the goals of the team in it (config/proposal.json, D7; None: no
    # such file, or one that cannot be read: `team_problem` says why)
    config_dir: Path | None = None
    team: TeamGoals | None = None
    team_problem: str = ""


def category_pairs(config_dir: Path | None) -> tuple[tuple[tuple[str, str], ...] | None, str]:
    """`config/segregation.json` `category_pairs_to_separate`, and why it is not used (None:
    no file, a placeholder that no person reviewed, no such key or a broken value), as the
    rule `category-mixed` reads it."""
    try:
        config = load_config(config_dir)
    except ConfigError as exc:
        return None, str(exc).rstrip(".")
    f = config.file("segregation")
    if not f.present:
        return None, "config/segregation.json does not exist"
    if f.placeholder:
        return None, f"{f.label} is a placeholder (not reviewed by a person yet)"
    value: Any = f.values().get(SEGREGATION_KEY)
    if value is None:
        return None, f"{f.label}: {SEGREGATION_KEY} is not set"
    check = CHECKS.get(("segregation", SEGREGATION_KEY))
    if check is not None and not check.check(value):
        return None, f"{f.label}: {SEGREGATION_KEY} must be {check.what}"
    return tuple((str(a), str(b)) for a, b in value), ""


def kept_categories(config_dir: Path | None) -> tuple[tuple[str, ...] | None, str]:
    """The categories that `config/segregation.json` keeps apart, in their order (None: none is
    kept apart yet; the text says why)."""
    pairs, why = category_pairs(config_dir)
    if pairs is None:
        return None, why
    return tuple(dict.fromkeys(x.strip() for pair in pairs for x in pair if x.strip())), ""


def category_note(config_dir: Path | None, category: str | None) -> str:
    """What to know about the category `category` of a link type (decision D5) in the project
    of `config_dir`: "" when config/segregation.json keeps it apart from another, else why
    Propose harnesses may put its links with any link (a typo such as `sgnal`, PRW-14)."""
    name = (category or "").strip()
    if not name:
        return ""
    kept, why = kept_categories(config_dir)
    if kept is None:
        return (
            f"No category is kept apart yet ({why}), so Propose harnesses does not use the "
            f"category {name}."
        )
    if name.casefold() in {k.casefold() for k in kept}:
        return ""
    return (
        f"{name} is not a category that config/segregation.json keeps apart "
        f"({', '.join(kept)}), so Propose harnesses may put these links with any link."
    )


def read_facts(
    folder: Path,
    diagram: Diagram,
    views: Sequence[tuple[str, HarnessView]],
    config_dir: Path | None = None,
    library: Library | None = None,
    result: Verification | None = None,
) -> ProjectFacts:
    """The facts of `folder` (`views`: its harnesses, `hds.connection_list.load_views`;
    `config_dir`: its config folder, default `folder/config`). `library` and `result` skip
    reading them again when the caller has them."""
    config = config_dir if config_dir is not None else folder / "config"
    lib = library if library is not None else project_library(folder, config)
    pairs, why = category_pairs(config if config.is_dir() else None)
    team: TeamGoals | None = None
    problem = ""
    try:
        team = read_team_goals(config if config.is_dir() else None)
    except ValueError as exc:
        problem = str(exc)
    return ProjectFacts(
        result if result is not None else verify(diagram, views),
        lib,
        kinds_of_harnesses(views),
        tuple(
            (name.removesuffix(".yml"), view.meta.harness.kind, box_uses(view))
            for name, view in views
        ),
        pairs,
        why,
        config,
        team,
        problem,
    )


# ---- the goals of the team (decision D7) --------------------------------------------------------
# The ranked goals of Propose harnesses, saved in the config folder so that a team ranks once and
# everyone starts from the same list (a team standard takes the file along):
#     {"goals": ["apart", "one-type", "plugs", "fewest"], "max_plugs": 4}
# `goals`: goal ids of `hds.proposal.GOALS`, the first counting most, each once; `max_plugs`: the
# most plugs of a harness for the goal `plugs` (a whole number, 1 or more; needed with it). The
# file is optional: without it no goal is ticked at the start.
# `_sources`: where the values come from, key -> text, as in the other config files (a team
# meeting, a requirement); read and kept, never used (Burki 12-27).
TEAM_GOALS_FILE = "proposal.json"
SOURCES = "_sources"
TEAM_GOALS_KEYS = ("goals", "max_plugs", SOURCES)


@dataclass(frozen=True)
class TeamGoals:
    """The goals of `config/proposal.json`, in their order, and the most plugs per harness."""

    goals: tuple[str, ...]
    max_plugs: int | None = None
    # `_sources` of the file: key -> where its value comes from (kept when the goals are saved)
    sources: tuple[tuple[str, str], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        if self.sources:
            out[SOURCES] = dict(self.sources)
        out["goals"] = list(self.goals)
        if self.max_plugs is not None:
            out["max_plugs"] = self.max_plugs
        return out

    def keeping_sources(self, old: TeamGoals | None) -> TeamGoals:
        """These goals with the `_sources` of `old` (the file they replace)."""
        return self if old is None or self.sources else replace(self, sources=old.sources)


def check_team_goals(raw: object, where: str = f"config/{TEAM_GOALS_FILE}") -> TeamGoals:
    """The goals of the mapping `raw` (the content of `config/proposal.json`). Raises
    `ValueError` with `where` and the bad value."""
    if not isinstance(raw, dict):
        raise ValueError(f'{where}: give an object such as {{"goals": ["apart", "fewest"]}}.')
    unknown = sorted(str(k) for k in raw if k not in TEAM_GOALS_KEYS)
    if unknown:
        raise ValueError(
            newer(
                f"{where}: unknown key {unknown[0]!r}; the keys are {', '.join(TEAM_GOALS_KEYS)}."
            )
        )
    goals = raw.get("goals")
    if not isinstance(goals, list):
        raise ValueError(f'{where}: goals: give a list of goals, such as ["apart", "fewest"].')
    out: list[str] = []
    for n, g in enumerate(goals):
        if g not in GOALS:
            raise ValueError(f"{where}: goals[{n}]: give one of {', '.join(GOALS)}.")
        if g in out:
            raise ValueError(f"{where}: goals[{n}]: the goal {g} is in the list twice.")
        out.append(g)
    most = raw.get("max_plugs")
    if most is not None and (isinstance(most, bool) or not isinstance(most, int) or most < 1):
        raise ValueError(f"{where}: max_plugs: give a whole number, 1 or more.")
    if PLUGS in out and most is None:
        raise ValueError(f"{where}: the goal plugs needs max_plugs (there is no default).")
    sources = raw.get(SOURCES, {})
    if not isinstance(sources, dict) or not all(isinstance(v, str) for v in sources.values()):
        raise ValueError(
            f'{where}: {SOURCES}: give an object of texts, such as {{"goals": "team meeting '
            '2026-11"}}.'
        )
    return TeamGoals(tuple(out), most, tuple((str(k), v) for k, v in sources.items()))


def _no_twice(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(f"the key {k!r} is written twice")
        out[k] = v
    return out


def read_team_goals(config_dir: Path | None) -> TeamGoals | None:
    """The goals of `config_dir/proposal.json` (None: no config folder or no such file).
    Raises `ValueError` with the file name and the reason when the file cannot be read."""
    import json

    if config_dir is None:
        return None
    path = Path(config_dir) / TEAM_GOALS_FILE
    if not path.is_file():
        return None
    where = f"config/{TEAM_GOALS_FILE}"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_no_twice)
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise ValueError(f"{where}: cannot be read: {exc}") from None
    return check_team_goals(raw, where)


def write_team_goals(config_dir: Path, goals: TeamGoals) -> Path:
    """Write `goals` to `config_dir/proposal.json` (the folder is made when missing; the old file
    stays as `.bak`), checked as `read_team_goals` checks it. Returns the path. Raises
    `ValueError` for goals that the file cannot hold and `OSError` when it cannot be written."""
    import json

    from hds.files import atomic_write

    check_team_goals(goals.to_dict())
    path = Path(config_dir) / TEAM_GOALS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(path, json.dumps(goals.to_dict(), indent=2) + "\n")
    return path
