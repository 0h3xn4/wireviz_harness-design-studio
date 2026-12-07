# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""What the Workbench's Export window says before an export (design of 5.4.0, 7.2). It shows only
what makes the written files wrong: a wire to a pin that does not exist, a wire with the same pin
at both ends, a connector of a device that was deleted (the errors of `check_integrity`). Every
other open finding is a note for a production harness: counted in one line, listed on request,
never in the way of the export."""

from collections.abc import Iterable

from harness_design_studio.core.checks import Finding
from harness_design_studio.core.integrity import check_integrity
from harness_design_studio.core.issues import errors
from harness_design_studio.core.model import Project


def output_problems(project: Project) -> list[str]:
    """The sentences of the problems that make an output wrong; an empty list when there is none."""
    return [i.message for i in errors(check_integrity(project))]


def production_notes(findings: Iterable[Finding]) -> list[Finding]:
    """The open findings (errors and warnings that are not waived) that matter for a production
    harness and not for the files: the notes of the Export window, in the order given."""
    return [f for f in findings if f.waiver is None and f.severity in ("error", "warning")]
