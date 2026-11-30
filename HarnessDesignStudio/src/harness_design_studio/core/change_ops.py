# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Overrides, waivers and deviations as operations on a loaded project (S4, D-191; waivers since
5.2.0, pull request 6).

The command line (`override`, `waive`, `deviation`), the editor (`controller.waive`, *Take
back…*) and the scripting interface (`api.set_override` and
the others) both call these functions, so they cannot disagree. Each one changes the project in
memory as one undo step and returns; the caller saves. A refusal is an `EditError` (the change
cannot be done, with the reason) or a `TransactionError` (a released harness)."""

from harness_design_studio.core import checks, drc
from harness_design_studio.core.commands import Delete, History
from harness_design_studio.core.edit import EditError
from harness_design_studio.core.model import Project
from harness_design_studio.core.wires import plan_clear_override, plan_override


def set_override(
    project: Project, wire_id: str, field: str, value: object, reason: str | None
) -> bool:
    """Set `field` of a generated wire by hand, with the reason. False when the wire has this
    value and reason already (nothing was changed)."""
    ops = plan_override(project, wire_id, field, value, reason)
    if ops:
        History(project).execute(f"Override {field} of {wire_id}", ops)
    return bool(ops)


def clear_override(project: Project, wire_id: str, field: str) -> bool:
    """Give `field` of the wire back to generation. False when it was not overridden."""
    ops = plan_clear_override(project, wire_id, field)
    if ops:
        History(project).execute(f"Give {field} of {wire_id} back to generation", ops)
    return bool(ops)


def findings_by_id(project: Project) -> dict[str, checks.Finding]:
    return {f.id: f for f in [*checks.find(project), *drc.run(project)]}


def _finding(project: Project, finding_id: str) -> checks.Finding:
    found = findings_by_id(project).get(finding_id)
    if found is None:
        raise EditError(f"there is no finding '{finding_id}' (see `drc`).")
    return found


def accept_deviation(project: Project, finding_id: str, reason: str | None) -> checks.Finding:
    """Accept the error `finding_id` of an electrical rule as a recorded deviation."""
    finding = _finding(project, finding_id)
    if reason is None:
        raise EditError("a deviation needs a reason.")
    History(project).execute(f"Deviation {finding.id}", [checks.deviate_op(finding, reason)])
    return finding


def remove_deviation(project: Project, finding_id: str) -> checks.Finding:
    """Take a deviation back; the finding is open again."""
    finding = _finding(project, finding_id)
    if not finding.deviation:
        raise EditError(f"{finding_id} is not a deviation.")
    History(project).execute(
        f"Take back the deviation {finding.id}", [Delete("waivers", finding.id)]
    )
    return finding


def waive(project: Project, finding_id: str, reason: str | None) -> checks.Finding:
    """Waive the open warning `finding_id` with a reason (`checks.waive_op`; the editor's *Waive…*
    and `waive DIR FINDING --reason TEXT`). A waiver that no longer fits its finding is replaced.
    An error of an electrical rule is accepted with `deviation`, not here."""
    finding = _finding(project, finding_id)
    if reason is None:
        raise EditError("a waiver needs a reason.")
    if finding.can_deviate and not finding.can_waive:
        raise EditError(
            f"{finding_id} is an error of an electrical rule: accept it with `deviation`, "
            "not a waiver."
        )
    History(project).execute(f"Waive {finding.id}", [checks.waive_op(finding, reason)])
    return finding


def remove_waiver(project: Project, waiver_id: str) -> str:
    """Take back the waiver `waiver_id` (also one that no longer fits its finding, or whose finding
    is gone); the finding is open again. The journal keeps the waiver's entry; the removal is a new
    one. A deviation is taken back with `remove_deviation`."""
    if waiver_id not in project.waivers:
        raise EditError(f"there is no waiver '{waiver_id}' (see `waive DIR`).")
    finding = findings_by_id(project).get(waiver_id)
    if finding is not None and finding.deviation:
        raise EditError(f"{waiver_id} is a deviation: take it back with `deviation --remove`.")
    History(project).execute(f"Take back the waiver {waiver_id}", [Delete("waivers", waiver_id)])
    return waiver_id
