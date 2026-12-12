# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The release readiness check: what still blocks handing a harness over, read from the rule
report (`run_drc`) and the config folder. `drc --release` and `export --release` give code 1 while
a blocker is open. The check stores nothing: no release record, no journal, no lock.

A blocker is

- an open error (errors cannot be waived),
- an open warning of `part-unapproved`, `wire-end-open` or `connector-check-stale`, and
- a config file that the outputs read (`hds.config.OUTPUT_FILES`) and that is still a
  placeholder: the tool uses none of its values, so the rules that read it are not checked.

A waiver with a written reason clears a blocking warning (as for any warning) and a placeholder
config file: `{rule_id: config-placeholder, target: config/derating.json, reason: ...}` in the
sidecar. The other warnings and not-checked rules do not block; the rule report lists them."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from hds.adapter import HarnessView
from hds.config import OUTPUT_FILES, ConfigFile
from hds.meta import Waiver

from .report import DrcReport, Finding, IgnoredWaiver

BLOCKING_RULES: tuple[str, ...] = ("part-unapproved", "wire-end-open", "connector-check-stale")
PLACEHOLDER = "config-placeholder"  # the rule ID that a waiver of a placeholder config file names
WAIVER_RULES: tuple[str, ...] = (PLACEHOLDER,)  # waivers that only the release check reads

NOT_A_PLACEHOLDER = "the file is not a placeholder config file of the harness"


@dataclass(frozen=True)
class Blocker:
    """One thing that blocks a release: an open finding (`severity` error or warning) or a
    placeholder config file (`severity` "config"). `reason` is set on a cleared blocker only:
    the written reason of its waiver."""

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
    placeholder waivers that had no effect."""

    harness: str = "harness"
    blockers: list[Blocker] = field(default_factory=list)
    cleared: list[Blocker] = field(default_factory=list)
    ignored_waivers: list[IgnoredWaiver] = field(default_factory=list)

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
            lines += ["", "Release waivers without effect:"]
            for w in self.ignored_waivers:
                lines.append(
                    f"  {w.waiver.rule_id} {w.waiver.target}: {w.why} (reason given: "
                    f"{w.waiver.reason})"
                )
        return "\n".join(lines) + "\n"


def _of(f: Finding) -> Blocker:
    return Blocker(f.rule_id, f.severity, f.target, f.message, f.waiver_reason)


def _blocks(f: Finding) -> bool:
    return f.severity == "error" or f.rule_id in BLOCKING_RULES


def _placeholder_text(f: ConfigFile, report: DrcReport) -> str:
    rules = list(dict.fromkeys(n.rule_id for n in report.not_checked if f.label in n.reason))
    which = f", so these rules are not checked: {', '.join(rules)}" if rules else ""
    return (
        f"{f.label} is a placeholder (not reviewed by a person yet): the tool uses none of its "
        f"values{which}"
    )


def release_check(view: HarnessView, report: DrcReport) -> ReleaseCheck:
    """The release blockers of the harness `view`, whose rule report is `report`."""
    rc = ReleaseCheck(harness=view.name)
    rc.blockers = [_of(f) for f in report.findings if _blocks(f)]
    rc.cleared = [_of(f) for f in report.waived if _blocks(f)]
    waivers = [w for w in view.meta.waivers if w.rule_id == PLACEHOLDER]
    used: set[int] = set()
    if view.config.directory is not None:
        for name in OUTPUT_FILES:
            f = view.config.file(name)
            if not (f.present and f.placeholder):
                continue
            b = Blocker(PLACEHOLDER, "config", f.label, _placeholder_text(f, report))
            current: list[Waiver] = []
            for w in waivers:
                if w.target in (f.label, f.source):
                    used.add(id(w))
                    if w.finding is None or w.finding == b.message:
                        current.append(w)
                    else:
                        why = f"the file changed since it was waived (waived: {w.finding})"
                        rc.ignored_waivers.append(IgnoredWaiver(w, why))
            if current:
                rc.cleared.append(Blocker(**{**b.to_dict(), "reason": _reasons(current)}))
            else:
                rc.blockers.append(b)
    for w in waivers:
        if id(w) not in used:
            rc.ignored_waivers.append(IgnoredWaiver(w, NOT_A_PLACEHOLDER))
    return rc


def _reasons(waivers: list[Waiver]) -> str:
    return "; ".join(w.reason for w in waivers)


__all__ = [
    "BLOCKING_RULES",
    "PLACEHOLDER",
    "WAIVER_RULES",
    "Blocker",
    "ReleaseCheck",
    "release_check",
]
