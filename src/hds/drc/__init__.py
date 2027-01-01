# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Design rule check (DRC) of one harness: `run_drc(view)` runs every rule on the `HarnessView`
(the WireViz harness, its sidecar and the config folder) and applies the waivers of the sidecar.

Rule IDs are those of the archived standalone tool (HDS 5.3). Each finding names the requirement
it serves (ECSS-Q-ST-30-11C, ECSS-E-ST-20-07C, ESCC 3901). A rule whose values are missing (no
sidecar data, no config file, a placeholder file, an invalid value) says nothing and is listed
under `not_checked` with the reason; so are the checks that need an analysis outside the tool.
Only warnings can be waived."""

from __future__ import annotations

import copy
from collections.abc import Collection, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import fields
from typing import Any

from hds.adapter import HarnessView, template_names
from hds.config import RULE_IDS, config_record, release_blocker_problems
from hds.provenance import stamp

from .build_rules import BUILD_RULES, CHECK_FIELDS, connector_hash
from .context import Ctx, E, Q, Rule, name_direction, signal_relation
from .diagram_rules import (
    DIAGRAM_RULES,
    TieProblem,
    box_message,
    box_uses,
    chain_mates,
    chain_views,
    device_connectors,
    ends_text,
    folder_run,
    mated_devices,
    near_name,
    same_name,
    shared_boxes,
    sibling_ties,
    tie_problems,
    unknown_connector_text,
    unknown_device_text,
    unticked_kind,
)
from .electrical import ELECTRICAL_RULES, LINK_RULES
from .library_rules import (
    LIBRARY_RULES,
    LINE_WORDS,
    PART_ATTRS,
    SIDE_WORDS,
    PartSide,
    changed_side,
    difference_items,
    differences,
    marked_differences,
    part_of,
    pin_section,
    section_hashes,
    section_sides,
    side_hash,
)
from .print_rules import PRINT_RULES, waits_for_drawing
from .release import WAIVER_RULES, Blocker, ReleaseCheck, release_check
from .report import (
    FIRST_TARGETS,
    DrcReport,
    Finding,
    FindingGroup,
    IgnoredWaiver,
    NotChecked,
    RuleNote,
    RuleStatus,
    apply_waivers,
    finding_groups,
)
from .req_rules import REQ_RULES, items_with_reqs
from .review_rules import REVIEW_RULES
from .rules import RULES as _CONNECTOR_RULES
from .standard_rules import STANDARD_RULES
from .workmanship_rules import WORKMANSHIP_RULES

_ALL = {r.id: r for r in (*_CONNECTOR_RULES, *ELECTRICAL_RULES, *BUILD_RULES, *STANDARD_RULES,
                          *LINK_RULES, *REVIEW_RULES, *LIBRARY_RULES, *DIAGRAM_RULES,
                          *REQ_RULES, *WORKMANSHIP_RULES, *PRINT_RULES)}  # fmt: skip

# Report order: the archive's (connectors and parts, electrical, ratings, standards, links), with
# the rules on the build data of the sidecar next to the rules on the same things; the requirement
# IDs of the sidecar last.
ORDER = (
    "pin-shared", "pin-shared-mark", "mate-mismatch", *(r.id for r in ELECTRICAL_RULES),
    "current-over-contact", "current-over-wire", "voltage-drop", "current-unbalanced",
    "shield-wrong-end", "shield-place-not-stated", "shield-pin-missing", "shield-pin-wired",
    "category-mixed", "emc-mixed", "connector-lookalike", "part-unapproved",
    "part-number-unapproved",
    "depth-missing", "termination-unknown", *(r.id for r in WORKMANSHIP_RULES),
    *(r.id for r in PRINT_RULES),
    "connector-check-stale", "library-drift",
    "interface-tie", "box-connector-shared", "box-connector-unknown", "interface-shield-missing",
    *(r.id for r in REVIEW_RULES),
    *(r.id for r in STANDARD_RULES), *(r.id for r in LINK_RULES), *(r.id for r in REQ_RULES),
)  # fmt: skip
RULES: tuple[Rule, ...] = tuple(_ALL[i] for i in ORDER)
assert len(set(ORDER)) == len(ORDER) == len(_ALL), "each rule is in ORDER once"
assert set(RULE_IDS) == set(_ALL), "hds.config.RULE_IDS (release_blockers) lists every rule"

# The not-checked line of a `plan.json` `release_blockers` entry that is no rule ID.
MISSPELT_BLOCKER = "release-blockers"

# Checks that need something outside the tool: always listed as not checked (as the archive did).
ANALYSES: tuple[NotChecked, ...] = (
    NotChecked(
        "thermal-analysis",
        f"{Q}0140215, {Q}0140221",
        "Wire surface temperature under load was not checked: it needs a thermal analysis "
        "outside the tool (ECSS-Q-ST-30-11C Rev.2 6.32.4 c, 6.32.6 a)",
    ),
    NotChecked(
        "bundle-separation",
        f"{E}0080036, {E}0080033",
        "Separation of bundles of different categories (5 cm or a metallic screen), the DC "
        "resistance of shield and housing bonds, and individual shields on external cables were "
        "not checked: the harness holds no routing geometry or measurements (ECSS-E-ST-20-07C "
        "Rev.2 4.2.13.1 c, 4.2.13.2 d, e; individual shields on external cables 4.2.12.2 a)",
    ),
    NotChecked(
        "multipactor",
        f"{Q}0140060",
        "RF power and the 6 dB margin before multipactor were not checked: they need an RF "
        "analysis outside the tool (ECSS-Q-ST-30-11C 6.12.3 b)",
    ),
)


def rule(rule_id: str) -> Rule:
    return next(r for r in RULES if r.id == rule_id)


def run_rules(view: HarnessView, rule_ids: Collection[str]) -> list[Finding]:
    """The open findings of the rules `rule_ids` only on `view`, after the sidecar's waivers,
    as `run_drc` gives them: for a view that names the findings of a wire without the cost of
    every rule (Pins of a link, CHKH-05; no rule draws with Graphviz here, CHKH-03)."""
    ctx = Ctx(view, None, drawing=False)
    found = [f for r in RULES if r.id in rule_ids for f in r.run(ctx).hits]
    report = DrcReport(harness=view.name)
    waivers = [w for w in view.meta.waivers if w.rule_id not in WAIVER_RULES]
    apply_waivers(report, waivers, found, _ALL)
    return report.findings


# the reports of `rules_once`: (view, paper, drawing) -> (the view, the report)
_ONCE: ContextVar[dict[tuple[Any, ...], tuple[HarnessView, DrcReport]] | None] = ContextVar(
    "hds_drc_rules_once", default=None
)


@contextmanager
def rules_once() -> Iterator[None]:
    """Within it, `run_drc` runs the rules once for each harness view, paper and `drawing`, and
    gives a copy of that report to each later call (SPD-05: an export ran every rule three
    times, for the plan, the check of the written plan and the rule report). For one export,
    which writes none of the files the rules read. A view is the same when each of its fields
    is the same object (`hds.adapter.snapshot` of it too); a paper that the rule pdf-text-size
    does not know counts as the default paper, as it judges it. Nested: the outer one counts.
    Per thread (a `ContextVar`). Also a decorator."""
    if _ONCE.get() is not None:
        yield
        return
    token = _ONCE.set({})
    try:
        yield
    finally:
        _ONCE.reset(token)


def _once_key(view: HarnessView, paper: str | None, drawing: bool) -> tuple[Any, ...]:
    from hds.print_sheet import DEFAULT_SHEET, SHEETS

    same_paper = paper if paper in SHEETS and paper != DEFAULT_SHEET else None
    return (tuple(id(getattr(view, f.name)) for f in fields(view)), same_paper, drawing)


def run_drc(view: HarnessView, paper: str | None = None, *, drawing: bool = True) -> DrcReport:
    """Run every rule on `view` and apply the sidecar's waivers. The same input gives the same
    report, in a stable order. The report carries the tool and WireViz versions and the SHA-256
    of each input file (`hds.provenance.stamp`). A waiver of the release check (a placeholder
    config file, `hds.drc.release`) is no rule waiver: the release check reads it. `paper` is
    the paper of the PDF for print that the same export writes (`export --pdf --paper`): the
    rule pdf-text-size judges the text on it (HF6-04); None: on the default paper (A3). Without
    `drawing`, no rule has Graphviz draw the harness: pdf-text-size, a warning, is not checked
    unless the drawing is kept already (the count of the open errors before an export, CHKH-03).
    Within `rules_once`, the rules of the same view run once."""
    once = _ONCE.get()
    if once is None:
        return _run_drc(view, paper, drawing)
    key = _once_key(view, paper, drawing)
    hit = once.get(key)
    if hit is None:
        # the view is kept with its report: the ids of its fields stay its own while it lives
        hit = once[key] = (view, _run_drc(view, paper, drawing))
    return copy.deepcopy(hit[1])  # a caller may change its copy


def _run_drc(view: HarnessView, paper: str | None, drawing: bool) -> DrcReport:
    """`run_drc` without `rules_once`."""
    ctx = Ctx(view, paper, drawing)
    report = DrcReport(
        harness=view.name,
        provenance=stamp(view),
        config=config_record(view.config),
        review_rules=tuple(r.id for r in REVIEW_RULES),
        template_names=template_names(view.harness),
    )
    found: list[Finding] = []
    elsewhere: set[str] = set()  # rules whose findings another rule reports (VAL1-14)
    for r in RULES:
        out = r.run(ctx)
        found += out.hits
        report.not_checked += out.skips
        report.notes += out.notes
        if out.elsewhere:
            elsewhere.add(r.id)
    waivers = [w for w in view.meta.waivers if w.rule_id not in WAIVER_RULES]
    apply_waivers(report, waivers, found, _ALL)
    report.not_checked += ANALYSES
    # a release blocker of plan.json that is no rule ID blocks nothing (review entry 1, 6.38.0)
    report.not_checked += [
        NotChecked(MISSPELT_BLOCKER, "", p) for p in release_blocker_problems(view.config)
    ]
    report.sort([r.id for r in RULES])
    open_rules = {f.rule_id for f in report.findings} | elsewhere
    skipped = {n.rule_id for n in report.not_checked}
    report.rules = [
        RuleStatus(
            r.id,
            r.requirement,
            "fail" if r.id in open_rules else "not_checked" if r.id in skipped else "pass",
        )
        for r in RULES
    ]
    return report


__all__ = [
    "ANALYSES",
    "FIRST_TARGETS",
    "Blocker",
    "RULES",
    "DrcReport",
    "Finding",
    "FindingGroup",
    "IgnoredWaiver",
    "RuleNote",
    "NotChecked",
    "LINE_WORDS",
    "PART_ATTRS",
    "PartSide",
    "SIDE_WORDS",
    "ReleaseCheck",
    "Rule",
    "RuleStatus",
    "TieProblem",
    "box_message",
    "box_uses",
    "CHECK_FIELDS",
    "connector_hash",
    "changed_side",
    "difference_items",
    "differences",
    "ends_text",
    "folder_run",
    "finding_groups",
    "chain_mates",
    "chain_views",
    "mated_devices",
    "items_with_reqs",
    "name_direction",
    "marked_differences",
    "part_of",
    "pin_section",
    "section_hashes",
    "section_sides",
    "side_hash",
    "shared_boxes",
    "release_check",
    "rule",
    "run_drc",
    "run_rules",
    "rules_once",
    "sibling_ties",
    "signal_relation",
    "tie_problems",
    "waits_for_drawing",
    "device_connectors",
    "near_name",
    "same_name",
    "unknown_connector_text",
    "unknown_device_text",
    "unticked_kind",
]
