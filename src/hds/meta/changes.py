# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The two lists of the sidecar: the waivers of a rule (`Waiver`) and the change register of the
harness (`Change`, `read_changes`, roadmap R110), with the order of its versions
(`version_number`)."""

from __future__ import annotations

import re
import string
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, ClassVar

from hds.meta.base import MetaError, _date, _name, _text
from hds.newer_files import newer


@dataclass(frozen=True)
class Waiver:
    """A warning that a person accepted: the rule, the target and the written reason. The
    record of what was accepted is optional, for the waivers written before it: `finding` is the
    text of the finding as it was waived (the rule report shows the waiver as "changed since
    waived" and leaves the finding open when the text differs), `waived_by` who accepted it and
    `waived_on` the day."""

    rule_id: str
    target: str
    reason: str
    finding: str | None = None
    waived_by: str | None = None
    waived_on: str | None = None

    REQUIRED: ClassVar[tuple[str, ...]] = ("rule_id", "target", "reason")
    OPTIONAL: ClassVar[tuple[str, ...]] = ("finding", "waived_by", "waived_on")
    # the checks of the optional fields (`field_schema` gives their JSON Schema)
    CHECKS: ClassVar[dict[str, Any]] = {"finding": _name, "waived_by": _name, "waived_on": _date}

    @classmethod
    def read(cls, path: str, raw: object) -> Waiver:
        if (
            not isinstance(raw, Mapping)
            or not set(cls.REQUIRED) <= set(raw)
            or not set(raw) <= {*cls.REQUIRED, *cls.OPTIONAL}
        ):
            raise MetaError(
                f"{path}: a waiver has rule_id, target and reason, and may have finding, "
                "waived_by and waived_on."
            )
        rule_id = _text(f"{path}.rule_id", raw["rule_id"]).strip()
        target = _text(f"{path}.target", raw["target"]).strip()
        reason = _text(f"{path}.reason", raw["reason"]).strip() if raw["reason"] else ""
        if not rule_id or not target:
            raise MetaError(f"{path}: a waiver names a rule and a target.")
        if not reason:
            raise MetaError(f"{path}: a waiver needs a written reason.")
        record = {
            k: cls.CHECKS[k](f"{path}.{k}", v)
            for k in cls.OPTIONAL
            if (v := raw.get(k)) is not None
        }
        return cls(rule_id, target, reason, **record)

    def to_dict(self) -> dict[str, str]:
        out = {"rule_id": self.rule_id, "target": self.target, "reason": self.reason}
        for key in self.OPTIONAL:
            value = getattr(self, key)
            if value is not None:
                out[key] = value
        return out


@dataclass(frozen=True)
class Change:
    """One row of the change register of the harness (roadmap R110): a version of the team's
    own pattern (`plan.json` `change_version`, `SV001` by default), the day, who made it, what
    changed, and, optional, the WireViz revision it belongs to (a key of `metadata.revisions`)
    and the sheets it touches. Only `version` must be given: the harness plan shows `to fill
    in` for a missing day, name or text, and nothing is filled in for the person (rule 5)."""

    version: str
    date: str | None = None
    by: str | None = None
    text: str | None = None
    revision: str | None = None
    sheets: str | None = None

    REQUIRED: ClassVar[tuple[str, ...]] = ("version",)
    OPTIONAL: ClassVar[tuple[str, ...]] = ("date", "by", "text", "revision", "sheets")
    # the checks of the fields (`field_schema` gives their JSON Schema)
    CHECKS: ClassVar[dict[str, Any]] = {
        "version": _name,
        "date": _date,
        "by": _name,
        "text": _name,
        "revision": _name,
        "sheets": _name,
    }

    @classmethod
    def read(cls, path: str, raw: object) -> Change:
        if not isinstance(raw, Mapping) or "version" not in raw:
            raise MetaError(f"{path}: a change has a version, such as {{version: SV001}}.")
        unknown = sorted(str(k) for k in set(raw) - set(cls.CHECKS))
        if unknown:
            raise MetaError(
                newer(
                    f"{path}.{unknown[0]}: unknown field {unknown[0]!r}; the fields are "
                    f"{', '.join(cls.CHECKS)}."
                )
            )
        if raw["version"] is None:
            raise MetaError(f"{path}.version: give the version of the change, such as SV001.")
        values = {k: cls.CHECKS[k](f"{path}.{k}", v) for k, v in raw.items() if v is not None}
        return cls(**values)

    @property
    def line(self) -> str:
        """The change as the PDF title frame shows it: the version and its day (`SV003,
        2026-12-19`), the version alone without a day."""
        return f"{self.version}, {self.date}" if self.date else self.version

    def to_dict(self) -> dict[str, str]:
        out = {"version": self.version}
        for key in self.OPTIONAL:
            value = getattr(self, key)
            if value is not None:
                out[key] = value
        return out


def read_changes(raw: object) -> list[Change]:
    """The sidecar list `changes`, each version once (the register names a change by it).
    Versions are compared without case: `sv002` is `SV002` for the cable maker who reads the
    label (HF8-02)."""
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise MetaError("changes: give a list of changes, such as [{version: SV001, ...}].")
    out: list[Change] = []
    seen: dict[str, str] = {}
    for i, rec in enumerate(raw):
        change = Change.read(f"changes[{i}]", rec)
        first = seen.get(change.version.casefold())
        if first is not None:
            also = "" if first == change.version else f" (also as {first})"
            raise MetaError(
                f"changes[{i}].version: {change.version} is in the list twice{also}; give each "
                "version once."
            )
        seen[change.version.casefold()] = change.version
        out.append(change)
    return out


def version_number(version: str, pattern: str, *, ignore_case: bool = True) -> int | None:
    """The number of a change version by the version pattern (`plan.json` `change_version`):
    `SV003`, `SV3` and `sv003` are 3 by `SV{n:03}`, letters compared without case (HF8-02;
    `ignore_case=False` compares them as typed). None for a version of another form, or a
    pattern without the field `{n}` (`hds.config.change_version_ok` tells a valid pattern)."""
    out: list[str] = []
    fields = 0
    try:
        parts = list(string.Formatter().parse(pattern))
    except ValueError:
        return None
    for literal, name, _spec, _conv in parts:
        out.append(re.escape(literal))
        if name is not None:
            out.append(r"(\d+)")
            fields += 1
    if fields != 1:
        return None
    flags = re.IGNORECASE if ignore_case else 0
    m = re.fullmatch("".join(out), version, flags)
    return int(m.group(1)) if m else None
