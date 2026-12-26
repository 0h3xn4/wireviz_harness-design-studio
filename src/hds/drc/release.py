# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The release readiness check: what still blocks handing a harness over, read from the rule
report (`run_drc`) and the config folder. `drc --release` and `export --release` give code 1 while
a blocker is open. The check stores nothing: no release record, no journal, no lock.

A blocker is

- an open error (errors cannot be waived),
- an open warning of `part-unapproved`, `wire-end-open` or `connector-check-stale`, or of a
  rule that the team lists in `plan.json` `release_blockers` (for example `part-generic`, R99),
  and
- a config file that the outputs read (`hds.config.OUTPUT_FILES`) and that is still a
  placeholder (`config-placeholder`) or does not exist (`config-missing`): the tool has none of its
  values, so the rules that read it are not checked; a harness without a config folder has one
  `config-missing` blocker with the target `config`. An optional file
  (`hds.config.OPTIONAL_FILES`: `workmanship.json`) that does not exist blocks nothing; a
  placeholder of it blocks as the others do.

An entry of `release_blockers` that is no rule ID (a typing error) blocks nothing: it is a warning
of the release check (`warnings`) and a not-checked line of the rule report, and the rest of the
project keeps working (review list entry 1 of 6.38.0).

A waiver with a written reason clears a blocking warning (as for any warning) and a config
blocker: `{rule_id: config-placeholder, target: config/derating.json, reason: ...}` or
`{rule_id: config-missing, target: config, reason: ...}` in the sidecar. The other warnings and
not-checked rules do not block; the rule report lists them."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from hds.adapter import HarnessView
from hds.config import OPTIONAL_FILES, OUTPUT_FILES, release_blocker_problems, release_blockers
from hds.meta import Waiver

from .report import DrcReport, Finding, IgnoredWaiver

BLOCKING_RULES: tuple[str, ...] = ("part-unapproved", "wire-end-open", "connector-check-stale")
PLACEHOLDER = "config-placeholder"  # the rule ID that a waiver of a placeholder config file names
MISSING = "config-missing"  # ... and of a config file (or the config folder) that does not exist
WAIVER_RULES: tuple[str, ...] = (PLACEHOLDER, MISSING)  # waivers that only the release check reads
CONFIG_FOLDER = "config"  # the target of the blocker of a harness without a config folder

NOT_A_PLACEHOLDER = "the file is not a placeholder config file of the harness"
NOT_MISSING = "the harness has that config file (or config folder)"


@dataclass(frozen=True)
class Blocker:
    """One thing that blocks a release: an open finding (`severity` error or warning) or a
    config file that is a placeholder or missing (`severity` "config"). `reason` is set on a
    cleared blocker only: the written reason of its waiver."""

    rule_id: str
    severity: str
    target: str
    message: str
    reason: str | None = None

    def to_dict(self) -> dict[str, str]:
        out = {
            "rule_id": self.rule_id,
            "severity": self.severity,
            "target": self.target,
            "message": self.message,
        }
        if self.reason is not None:
            out["reason"] = self.reason
        return out

    def line(self) -> str:
        return f"{self.severity.upper():7} {self.rule_id} {self.target}: {self.message}"


@dataclass
class ReleaseCheck:
    """`blockers` are open; `cleared` were waived with a written reason; `ignored_waivers` are
    config waivers that had no effect; `warnings` block nothing (a `release_blockers` entry
    that is no rule ID)."""

    harness: str = "harness"
    blockers: list[Blocker] = field(default_factory=list)
    cleared: list[Blocker] = field(default_factory=list)
    ignored_waivers: list[IgnoredWaiver] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ready(self) -> bool:
        return not self.blockers

    def summary(self) -> str:
        n = len(self.blockers)
        if not n:
            return f"Release check of {self.harness}: no blocker."
        return f"Release check of {self.harness}: {n} blocker(s). Not ready for release."

    def to_dict(self) -> dict[str, Any]:
        return {
            "harness": self.harness,
            "ready": self.ready,
            "blockers": [b.to_dict() for b in self.blockers],
            "cleared": [b.to_dict() for b in self.cleared],
            "ignored_waivers": [w.to_dict() for w in self.ignored_waivers],
            "warnings": list(self.warnings),
        }

    def to_text(self) -> str:
        lines = [self.summary()]
        if self.blockers:
            lines += ["", "Blockers (fix them, or waive a warning with a written reason):"]
            lines += [f"  {b.line()}" for b in self.blockers]
            if any(b.rule_id == PLACEHOLDER for b in self.blockers):
                lines += [
                    "",
                    'A placeholder config file: review its values and set "placeholder": '
                    "false, or waive it in the sidecar with {rule_id: config-placeholder, "
                    "target: <file>, reason: ...}.",
                ]
        if self.cleared:
            lines += ["", "Cleared by a written reason:"]
            for b in self.cleared:
                lines += [f"  {b.line()}", f"          because: {b.reason}"]
        if self.ignored_waivers:
            lines += ["", "Config waivers without effect:"]
            for w in self.ignored_waivers:
                lines.append(
                    f"  {w.waiver.rule_id} {w.waiver.target}: {w.why} (reason given: "
                    f"{w.waiver.reason})"
                )
        if self.warnings:
            lines += ["", "Warnings (they block nothing):"]
            lines += [f"  WARNING {w}" for w in self.warnings]
        return "\n".join(lines) + "\n"


def _of(f: Finding) -> Blocker:
    return Blocker(f.rule_id, f.severity, f.target, f.message, f.waiver_reason)


def _blocks(f: Finding, more: tuple[str, ...] = ()) -> bool:
    return f.severity == "error" or f.rule_id in BLOCKING_RULES or f.rule_id in more


def _not_checked(label: str, report: DrcReport) -> str:
    rules = list(dict.fromkeys(n.rule_id for n in report.not_checked if label in n.reason))
    return f", so these rules are not checked: {', '.join(rules)}" if rules else ""


def _config_blockers(view: HarnessView, report: DrcReport) -> list[Blocker]:
    """A blocker for each config file that the outputs read and that is a placeholder or does
    not exist; one blocker for the whole folder when the harness has none."""
    if view.config.directory is None:
        return [
            Blocker(
                MISSING,
                "config",
                CONFIG_FOLDER,
                "The harness has no config folder: the tool has no config values, so the rules "
                "that read them are not checked",
            )
        ]
    out = []
    for name in OUTPUT_FILES:
        f = view.config.file(name)
        if not f.present and name in OPTIONAL_FILES:
            continue  # an optional file (workmanship.json) that is not there blocks nothing
        if not f.present:
            text = f"{f.label} does not exist: the tool has none of its values"
            out.append(Blocker(MISSING, "config", f.label, text + _not_checked(f.label, report)))
        elif f.placeholder:
            text = (
                f"{f.label} is a placeholder (not reviewed by a person yet): the tool uses none "
                "of its values"
            )
            out.append(
                Blocker(PLACEHOLDER, "config", f.label, text + _not_checked(f.label, report))
            )
    return out


def release_check(view: HarnessView, report: DrcReport) -> ReleaseCheck:
    """The release blockers of the harness `view`, whose rule report is `report`."""
    rc = ReleaseCheck(harness=view.name, warnings=release_blocker_problems(view.config))
    more = release_blockers(view.config)  # the team's own blocking rules (R99)
    rc.blockers = [_of(f) for f in report.findings if _blocks(f, more)]
    rc.cleared = [_of(f) for f in report.waived if _blocks(f, more)]
    waivers = [w for w in view.meta.waivers if w.rule_id in WAIVER_RULES]
    used: set[int] = set()
    for b in _config_blockers(view, report):
        current: list[Waiver] = []
        for w in waivers:
            if w.rule_id == b.rule_id and w.target in (b.target, b.target.removeprefix("config/")):
                used.add(id(w))
                if w.finding is None or w.finding == b.message:
                    current.append(w)
                else:
                    why = f"the config changed since it was waived (waived: {w.finding})"
                    rc.ignored_waivers.append(IgnoredWaiver(w, why))
        if current:
            rc.cleared.append(Blocker(**{**b.to_dict(), "reason": _reasons(current)}))
        else:
            rc.blockers.append(b)
    for w in waivers:
        if id(w) not in used:
            why = NOT_A_PLACEHOLDER if w.rule_id == PLACEHOLDER else NOT_MISSING
            rc.ignored_waivers.append(IgnoredWaiver(w, why))
    return rc


def _reasons(waivers: list[Waiver]) -> str:
    return "; ".join(w.reason for w in waivers)


__all__ = [
    "BLOCKING_RULES",
    "MISSING",
    "PLACEHOLDER",
    "WAIVER_RULES",
    "Blocker",
    "ReleaseCheck",
    "release_check",
]
