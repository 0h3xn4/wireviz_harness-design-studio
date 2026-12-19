# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The connectors that look like a member of a contact rating family and that no family matches
(R104 TPL-28).

A family of `parts.json` (`families`, the profile `mil-dtl-83513` writes one) rates the contacts
of every connector whose contact part, WireViz `mpn`, WireViz `type` or part ID matches one of
its patterns (`hds.drc.rules.contact_family`). A connector of the same kind whose MPN is not in
the patterns (another maker's micro-D) stays `not checked` without a word. This module names
them, so that a person can add the pattern; it adds nothing by itself and invents no rating:

- `family_gaps(view)`: the connectors of the harness (no splice, no joint) that match no
  pattern of any family and that look like a member of one: the connector has a pigtail colour
  code (sidecar `pigtail`: a factory pigtail, as micro-D connectors are bought), or its WireViz
  `type` or `subtype` holds the stem of a family name (the words before the first `(`, letters
  and digits only: `Micro-D (MIL-DTL-83513)` -> `microd`, which `Micro-D 9 socket` holds). Only
  the family names of the team are read, so a family of its own (`Nano-D (EXAMPLE)`) works
  the same; there is no list of makers or types here. Nothing when `parts.json` has no family.
- `project_gaps(folder, config_dir)`: the same for each `.yml` of a project folder (read through
  `hds.adapter`; a file that cannot be read is left out, the other commands name it).
- `plan_add_patterns(config_dir, additions)`: the edit of `parts.families` that adds the given
  patterns to the given families (`hds.config.plan_edits`: all the checks of `config --set`,
  nothing written until `write()`). The pattern is the connector's WireViz `mpn` as it is
  written (else its part ID); a person can widen it later (`MDM-*`).

The rating of the family applies only once the person has added the pattern (the rule
`current-over-contact` then reads it), never before."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any

from hds.adapter import HarnessError, HarnessView, load_harness
from hds.config import ConfigError, ConfigPlan, plan_edits
from hds.meta import MetaError

FAMILIES_TARGET = "parts.families"


@dataclass(frozen=True)
class FamilyGap:
    """One connector that matches no family. `why`: `pigtail <code>` or `type <type>`;
    `pattern`: what to add (the WireViz mpn, else the part ID; None: the connector has neither);
    `family`: the family its type names (else the one family of the file; None: the person
    chooses); `harness`: the file name in a project (empty for one harness)."""

    connector: str
    why: str
    pattern: str | None
    family: str | None
    harness: str = ""

    @property
    def where(self) -> str:
        """`J1` or `J1 of W101.yml`."""
        return f"{self.connector} of {self.harness}" if self.harness else self.connector

    def text(self) -> str:
        """`J1 (MDM-9SSB-A174, pigtail MIL-STD-681)`, with `of W101.yml` in a project."""
        named = self.pattern or "no MPN"
        return f"{self.where} ({named}, {self.why})"


def family_stem(name: str) -> str:
    """The words of a family name before its first `(`, letters and digits only, in lower case:
    `Micro-D (MIL-DTL-83513)` -> `microd`."""
    return _plain(name.split("(", 1)[0])


def _plain(text: str) -> str:
    return re.sub(r"[\W_]+", "", text).casefold()


def families_of(view: HarnessView) -> dict[str, Any]:
    """The families of `parts.json` of the harness (its kind folder first), also of a file that
    is not reviewed yet (the profile writes it as a placeholder): the patterns are what counts
    here. Empty when there is none."""
    data = view.config.file("parts").data
    fams = data.get("families") if isinstance(data, dict) else None
    return dict(fams) if isinstance(fams, dict) else {}


def _matches(families: Mapping[str, Any], names: Iterable[str]) -> bool:
    folded = [n.casefold() for n in names]
    for rec in families.values():
        patterns = rec.get("match") if isinstance(rec, dict) else None
        for p in patterns if isinstance(patterns, list) else []:
            if any(fnmatchcase(n, str(p).casefold()) for n in folded):
                return True
    return False


def _text(v: object) -> str | None:
    return v.strip() if isinstance(v, str) and v.strip() else None


def family_gaps(view: HarnessView, harness: str = "") -> list[FamilyGap]:
    """The connectors of `view` that match no family and look like a member of one (see the
    module), in the order of the harness. `harness` names the file in `FamilyGap.harness`."""
    families = families_of(view)
    if not families:
        return []
    stems = {name: family_stem(str(name)) for name in families}
    only = next(iter(families)) if len(families) == 1 else None
    out: list[FamilyGap] = []
    for c in view.connectors():
        if c.is_splice or c.is_joint:
            continue
        wv = view.harness.connectors.get(c.id)
        mpn = _text(getattr(wv, "mpn", None))
        contacts = [c.pin(p).contact_part for p in c.pins]
        names = [n for n in (mpn, _text(c.type), _text(c.meta.part_id), *contacts) if n]
        if _matches(families, [str(n) for n in names]):
            continue
        typed = " ".join(t for t in (_text(c.type), _text(c.subtype)) if t)
        named = next((f for f, s in stems.items() if s and s in _plain(typed)), None)
        code = _text(c.meta.pigtail)
        if named is None and code is None:
            continue
        why = f"pigtail {code}" if code else f"type {typed}"
        pattern = mpn or _text(c.meta.part_id)
        out.append(FamilyGap(c.id, why, pattern, named or only, harness))
    return out


def project_gaps(folder: Path, config_dir: Path | None) -> list[FamilyGap]:
    """`family_gaps` of each `.yml` file of `folder` (not its subfolders), by file name."""
    out: list[FamilyGap] = []
    for path in sorted(Path(folder).glob("*.yml"), key=lambda p: p.name):
        try:
            view = load_harness(path, config_dir=config_dir)
        except (HarnessError, MetaError, ConfigError, OSError, ValueError):
            continue  # the other commands name a file that cannot be read
        out += family_gaps(view, path.name)
    return out


def gaps_line(gaps: Sequence[FamilyGap]) -> str:
    """The gaps in one line: `J1 (MDM-9SSB-A174, pigtail MIL-STD-681), J2 (...)`."""
    return ", ".join(g.text() for g in gaps)


def additions(gaps: Sequence[FamilyGap], fallback: str | None = None) -> dict[str, list[str]]:
    """Family -> the patterns to add, from `gaps` (each pattern once; a gap without a pattern is
    left out). A gap without a family goes to `fallback` (None: left out)."""
    out: dict[str, list[str]] = {}
    for g in gaps:
        family = g.family or fallback
        if g.pattern is None or family is None:
            continue
        patterns = out.setdefault(family, [])
        if g.pattern not in patterns:
            patterns.append(g.pattern)
    return out


def plan_add_patterns(config_dir: Path, adding: Mapping[str, Sequence[str]]) -> ConfigPlan:
    """The edit of `parts.families` of `config_dir` that adds the patterns of `adding` (family ->
    patterns) to the `match` list of each family; a pattern that is there already is not added
    twice. A family that the file does not have is refused (`ConfigError`): this adds patterns,
    it does not make a family (its rating would be invented)."""
    path = Path(config_dir) / "parts.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except (OSError, ValueError) as exc:
        raise ConfigError(f"parts.json cannot be read: {exc}") from None
    families = data.get("families") if isinstance(data, dict) else None
    if not isinstance(families, dict):
        raise ConfigError("parts.json has no families; write the profile or a family first.")
    new = json.loads(json.dumps(families))  # a copy
    for family, patterns in adding.items():
        rec = new.get(family)
        if not isinstance(rec, dict) or not isinstance(rec.get("match"), list):
            known = ", ".join(map(str, families)) or "none"
            raise ConfigError(f"parts.json has no family {family!r}; the families are {known}.")
        for p in patterns:
            if p not in rec["match"]:
                rec["match"].append(p)
    return plan_edits(Path(config_dir), [(FAMILIES_TARGET, json.dumps(new, ensure_ascii=False))])
