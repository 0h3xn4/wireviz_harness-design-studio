# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""What a design rule check returns: findings, waived findings, waivers that did not apply, and
the rules (or parts of rules) that were not checked, with the reason."""

from __future__ import annotations

import re
from collections.abc import Collection
from dataclasses import dataclass, field, replace
from difflib import get_close_matches
from typing import Any, Literal

from hds.config import config_lines
from hds.meta import Waiver
from hds.pin_rows import natural_key
from hds.provenance import stamp_lines

Severity = Literal["error", "warning"]
_SEVERITY_ORDER = {"error": 0, "warning": 1}


@dataclass(frozen=True)
class Finding:
    """One problem. `target` names what it is about (a wire `W1:1`, a pin `J1:3`, a pair
    `C1:1+C1:2`, a connector `J1`, a part ID) and is what a waiver names. `requirement` is the ID
    (or IDs, joined by ", ") of the requirement the rule serves, "" when it serves none. `fix` is
    the rule's text on how a person fixes it by hand (the tool fixes nothing)."""

    rule_id: str
    severity: Severity
    target: str
    message: str
    requirement: str
    waiver_reason: str | None = None  # set on a waived finding only
    fix: str = ""
    # set on a waived finding only: who accepted it and when (the waivers that record it), and
    # whether every waiver that covers it records the finding text it accepted
    waived_by: str | None = None
    waived_on: str | None = None
    waiver_recorded: bool | None = None
    # what the findings of one rule are grouped by in the report (R104 TPL-06): a part ID or a
    # connector; "" groups them by the rule only. It is no part of the waiver.
    group: str = ""

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "rule_id": self.rule_id,
            "severity": self.severity,
            "target": self.target,
            "message": self.message,
            "requirement": self.requirement,
        }
        if self.group:
            out["group"] = self.group
        if self.fix:
            out["fix"] = self.fix
        if self.waiver_reason is not None:
            out["waiver_reason"] = self.waiver_reason
            if self.waived_by is not None:
                out["waived_by"] = self.waived_by
            if self.waived_on is not None:
                out["waived_on"] = self.waived_on
            out["waiver_records_finding"] = bool(self.waiver_recorded)
        return out


@dataclass(frozen=True)
class NotChecked:
    """A rule, or a part of it, that said nothing, and why: a value that is missing, a file that
    is a placeholder, data the harness does not hold, or an analysis outside the tool."""

    rule_id: str
    requirement: str
    reason: str

    def to_dict(self) -> dict[str, str]:
        return {"rule_id": self.rule_id, "requirement": self.requirement, "reason": self.reason}


@dataclass(frozen=True)
class RuleNote:
    """How a rule judged, when that is less than a reader may take it to be: the drop over the
    return wire is not added, the factor L is not applied (VAL1-04). A note is no value that is
    missing, so it does not make the rule `not_checked`; the report shows it all the same."""

    rule_id: str
    requirement: str
    text: str

    def to_dict(self) -> dict[str, str]:
        return {"rule_id": self.rule_id, "requirement": self.requirement, "text": self.text}


@dataclass(frozen=True)
class IgnoredWaiver:
    """A waiver of the sidecar that had no effect, and why (it names an error, or no finding)."""

    waiver: Waiver
    why: str

    def to_dict(self) -> dict[str, str]:
        return {**self.waiver.to_dict(), "why": self.why}


@dataclass(frozen=True)
class RuleStatus:
    """The result of one rule: `fail` (an open finding), `not_checked` (some or all of it could
    not be judged) or `pass` (it ran, found nothing and skipped nothing)."""

    rule_id: str
    requirement: str
    status: Literal["pass", "fail", "not_checked"]

    def to_dict(self) -> dict[str, str]:
        return {"rule_id": self.rule_id, "requirement": self.requirement, "status": self.status}


# A group of more warnings than this is one line in the text report, which names its first
# `FIRST_TARGETS` targets (R104 TPL-06).
SHOW_EACH = 5
FIRST_TARGETS = 3


@dataclass(frozen=True)
class FindingGroup:
    """The open findings of one rule, of one severity and one `Finding.group` (a part, a
    connector, or "" for the whole rule), in report order."""

    severity: Severity
    rule_id: str
    group: str
    findings: tuple[Finding, ...]

    @property
    def targets(self) -> list[str]:
        return [f.target for f in self.findings]

    @property
    def folded(self) -> bool:
        """True when the text report shows the group as one line: a warning group of more than
        `SHOW_EACH` findings. Errors are always listed one by one."""
        return self.severity == "warning" and len(self.findings) > SHOW_EACH

    def line(self) -> str:
        """The one line of a folded group: the count, the first targets and the first text."""
        shown = self.targets[:FIRST_TARGETS]
        more = len(self.findings) - len(shown)
        where = ", ".join(shown) + (f" and {more} more" if more else "")
        name = f" {self.group}" if self.group else ""
        return (
            f"{self.severity.upper():7} {self.rule_id}{name}: {len(self.findings)} findings on "
            f"{where}; the first: {self.findings[0].message}"
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "severity": self.severity,
            "rule_id": self.rule_id,
            "group": self.group,
            "count": len(self.findings),
            "targets": self.targets,
        }


def finding_groups(findings: list[Finding], later: tuple[str, ...] = ()) -> list[FindingGroup]:
    """The findings by severity, rule and group (`Finding.group`): the errors first, then the
    warnings of the design rules, then the warnings of the rules in `later` (the review of the
    plan data, which a large harness gives many of); in each, in the order of `findings`."""
    groups: dict[tuple[str, str, str], list[Finding]] = {}
    for f in findings:
        groups.setdefault((f.severity, f.rule_id, getattr(f, "group", "")), []).append(f)

    def rank(key: tuple[str, str, str]) -> int:
        return 0 if key[0] == "error" else 2 if key[1] in later else 1

    order = sorted(groups, key=rank)  # stable: report order inside each rank
    return [FindingGroup(k[0], k[1], k[2], tuple(groups[k])) for k in order]  # type: ignore[arg-type]


def _finding_key(f: Finding, order: dict[str, int]) -> tuple[Any, ...]:
    return (
        _SEVERITY_ORDER[f.severity],
        order.get(f.rule_id, len(order)),
        natural_key(f.target),
        f.message,
    )


@dataclass
class DrcReport:
    """`findings` are the open ones (not waived); `waived` carry their waiver's reason.
    `provenance` is the stamp of `hds.provenance.stamp` (versions and input hashes), or None.
    `config` says which config files were used (`hds.config.config_record`): None without a
    config folder."""

    harness: str = "harness"
    findings: list[Finding] = field(default_factory=list)
    waived: list[Finding] = field(default_factory=list)
    not_checked: list[NotChecked] = field(default_factory=list)
    ignored_waivers: list[IgnoredWaiver] = field(default_factory=list)
    rules: list[RuleStatus] = field(default_factory=list)
    provenance: dict[str, Any] | None = None
    config: dict[str, Any] | None = None
    # the rules of the review of the plan data (`hds.drc.review_rules`): their warnings come
    # after the warnings of the design rules in `groups` (R104 TPL-06)
    review_rules: tuple[str, ...] = ()
    # the parts that WireViz made from a template, by the name drc gives them (`__F_1`, the
    # name of the file and its sidecar) -> the name of the Workbench (`F1`, VAL3-14)
    template_names: dict[str, str] = field(default_factory=dict)
    # how the rules that ran judged, where a reader must know it (VAL1-04): no not-checked entry
    notes: list[RuleNote] = field(default_factory=list)

    @property
    def errors(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == "error"]

    @property
    def warnings(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == "warning"]

    @property
    def ok(self) -> bool:
        """True when no open error is left (warnings and not-checked rules do not block)."""
        return not self.errors

    def groups(self) -> list[FindingGroup]:
        """The open findings by severity, rule and group (`finding_groups`)."""
        return finding_groups(self.findings, self.review_rules)

    def status(self, rule_id: str) -> str | None:
        return next((r.status for r in self.rules if r.rule_id == rule_id), None)

    def sort(self, rule_order: list[str]) -> None:
        order = {r: n for n, r in enumerate(rule_order)}
        self.findings.sort(key=lambda f: _finding_key(f, order))
        self.waived.sort(key=lambda f: _finding_key(f, order))
        self.not_checked.sort(key=lambda n: (order.get(n.rule_id, len(order)), n.rule_id))
        self.notes.sort(key=lambda n: (order.get(n.rule_id, len(order)), n.rule_id))

    def to_dict(self) -> dict[str, Any]:
        """JSON-ready, in a stable order."""
        out: dict[str, Any] = {
            "harness": self.harness,
            "ok": self.ok,
            "counts": {
                "errors": len(self.errors),
                "warnings": len(self.warnings),
                "waived": len(self.waived),
                "not_checked": len(self.not_checked),
            },
            "findings": [f.to_dict() for f in self.findings],
            "groups": [g.to_dict() for g in self.groups()],
            "waived": [f.to_dict() for f in self.waived],
            "ignored_waivers": [w.to_dict() for w in self.ignored_waivers],
            "not_checked": [n.to_dict() for n in self.not_checked],
            "rules": [r.to_dict() for r in self.rules],
        }
        if self.template_names:
            out["template_names"] = dict(self.template_names)
        if self.notes:  # optional (VAL1-04): a report without notes has the keys of before
            out["notes"] = [n.to_dict() for n in self.notes]
        if self.provenance is not None:
            out["provenance"] = self.provenance
        if self.config is not None:
            out["config"] = self.config
        return out

    def _template_note(self) -> list[str]:
        """The line that gives the Workbench names of the parts made from a template that the
        findings name (VAL3-14): drc names them as WireViz does, as the sidecar of the file must;
        the Workbench shows them, and saves the file, with their normal names."""
        said = " ".join(f"{f.target} {f.message}" for f in self.findings)
        named = [
            (k, v)
            for k, v in self.template_names.items()
            if re.search(rf"(?<![\w]){re.escape(k)}(?![\w])", said)
        ]
        if not named:
            return []
        shown = ", ".join(f"{k} is {v}" for k, v in named[:FIRST_TARGETS])
        more = len(named) - FIRST_TARGETS
        return [
            "  (parts made from a template have the names WireViz gives them, which the sidecar "
            f"of this file uses; in the Workbench {shown}{f' and {more} more' if more > 0 else ''}"
            ", and a save in the Workbench writes those names)"
        ]

    def to_text(self) -> str:
        """The report for a person: the findings, the waived findings with their reason, the
        waivers that had no effect, and every rule that was not checked with the reason."""
        lines = [
            f"Design rule check of {self.harness}: {len(self.errors)} error(s), "
            f"{len(self.warnings)} warning(s), {len(self.waived)} waived, "
            f"{len(self.not_checked)} not checked. "
            + ("No open error." if self.ok else "Open errors remain.")
        ]

        def req(r: str) -> str:
            return f" [{r}]" if r else ""

        if self.findings:
            groups = self.groups()
            lines += ["", "Findings:"]
            lines += self._template_note()
            if any(g.folded for g in groups):
                lines.append(
                    f"  (more than {SHOW_EACH} warnings of one rule and part or connector are one "
                    "line; drc --json and the Check window list each)"
                )
            for g in groups:
                if g.folded:
                    lines.append(f"  {g.line()}{req(g.findings[0].requirement)}")
                    continue
                for f in g.findings:
                    lines.append(
                        f"  {f.severity.upper():7} {f.rule_id} {f.target}: {f.message}"
                        f"{req(f.requirement)}"
                    )
        fixes: dict[str, str] = {}
        for f in self.findings:
            if f.fix:
                fixes.setdefault(f.rule_id, f.fix)
        if fixes:
            lines += ["", "How to fix (the tool changes nothing; a person makes the change):"]
            lines += [f"  {rule_id}: {fix}" for rule_id, fix in fixes.items()]
        if self.waived:
            lines += ["", "Waived (a person accepted these warnings):"]
            for f in self.waived:
                lines.append(
                    f"  {f.severity.upper():7} {f.rule_id} {f.target}: {f.message}"
                    f"{req(f.requirement)}"
                )
                who = " ".join(
                    x for x in (f.waived_by and f"by {f.waived_by}", f.waived_on and
                                f"on {f.waived_on}") if x
                )  # fmt: skip
                lines.append(
                    f"          waived{' ' + who if who else ''} because: {f.waiver_reason}"
                )
                if not f.waiver_recorded:
                    lines.append(
                        "          the waiver does not record the finding it accepted, so it "
                        "covers any finding of this rule on this target; waive it again to "
                        "record it"
                    )
        if self.ignored_waivers:
            lines += ["", "Waivers without effect:"]
            for w in self.ignored_waivers:
                lines.append(
                    f"  {w.waiver.rule_id} {w.waiver.target}: {w.why} (reason given: "
                    f"{w.waiver.reason})"
                )
        if self.not_checked:
            lines += ["", "Not checked (silence here is not a pass):"]
            for n in self.not_checked:
                lines.append(f"  {n.rule_id}{req(n.requirement)}: {n.reason}")
        if self.notes:
            lines += ["", f"{NOTES_HEADING}:"]
            for note in self.notes:
                lines.append(f"  {note.rule_id}{req(note.requirement)}: {note.text}")
        if self.config is not None:
            lines += ["", *config_lines(self.config)]
        if self.provenance is not None:
            lines += ["", *stamp_lines(self.provenance)]
        return "\n".join(lines) + "\n"


CHANGED = "the finding changed since it was waived, so it is open again"
# the heading of the notes of the rules (VAL1-04), in the text report, the Check window and the
# plan
NOTES_HEADING = "Notes on the method (what the rules judged, read them with the results)"


def waiver_for(
    finding: Finding, reason: str, by: str | None = None, on: str | None = None
) -> Waiver:
    """The waiver that accepts `finding` as it is now: its rule, target and text, with the
    written `reason`, who accepts it (`by`) and the day (`on`, 2026-12-31)."""
    return Waiver(finding.rule_id, finding.target, reason, finding.message, by, on)


def _joined(values: list[str | None]) -> str | None:
    found = list(dict.fromkeys(v for v in values if v))
    return ", ".join(found) if found else None


def no_such_rule(rule_id: str, known: Collection[str]) -> str:
    """Why a waiver of `rule_id` matches no finding when no rule of `known` has that ID (a typo:
    `lenght-missing`), with the closest rule ID; "" when a rule has it (VAL1-12)."""
    if rule_id in known:
        return ""
    close = get_close_matches(rule_id, sorted(known), n=1)
    hint = f" (did you mean {close[0]}?)" if close else ""
    return f"no rule is called {rule_id}{hint}, so the waiver matches no finding"


def apply_waivers(
    report: DrcReport,
    waivers: list[Waiver],
    found: list[Finding],
    known: Collection[str] = (),
) -> None:
    """Put `found` into the report. A waiver (rule ID and target) moves a matching WARNING to
    `waived` with its reason, unless the waiver records the text of the finding it accepted
    (`finding`) and the text is not the same now: then the finding stays open and the waiver is
    listed as changed since waived. A waiver on an error has no effect: the error stays open and
    the waiver is listed with the reason. A waiver that matches nothing is listed too; with
    `known` (the IDs of the rules) one whose rule ID no rule has says so, with the closest ID."""
    by_key: dict[tuple[str, str], list[Waiver]] = {}
    for w in waivers:
        by_key.setdefault((w.rule_id, w.target), []).append(w)
    used: set[int] = set()
    for f in found:
        ws = by_key.get((f.rule_id, f.target), [])
        if not ws:
            report.findings.append(f)
            continue
        for w in ws:
            used.add(id(w))
        if f.severity != "warning":
            report.findings.append(f)
            continue
        current = [w for w in ws if w.finding is None or w.finding == f.message]
        for w in ws:
            if w not in current:
                why = f"{CHANGED} (waived: {w.finding})"
                report.ignored_waivers.append(IgnoredWaiver(w, why))
        if not current:
            report.findings.append(f)
            continue
        report.waived.append(
            replace(
                f,
                waiver_reason="; ".join(w.reason for w in current),
                waived_by=_joined([w.waived_by for w in current]),
                waived_on=_joined([w.waived_on for w in current]),
                waiver_recorded=all(w.finding is not None for w in current),
            )
        )
    seen_error: set[int] = set()
    for f in found:
        if f.severity != "error":
            continue
        for w in by_key.get((f.rule_id, f.target), []):
            if id(w) not in seen_error:
                seen_error.add(id(w))
                report.ignored_waivers.append(
                    IgnoredWaiver(w, "an error cannot be waived; the finding stays open")
                )
    for w in waivers:
        if id(w) not in used:
            why = no_such_rule(w.rule_id, known) if known else ""
            report.ignored_waivers.append(IgnoredWaiver(w, why or "the waiver matches no finding"))
