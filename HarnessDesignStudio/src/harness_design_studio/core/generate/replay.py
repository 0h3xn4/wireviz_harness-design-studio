# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The gauge search of one wire, run again on the design as it is now.

`replay_sizing` lives here, apart from `core.derive`, so that the release gate
(`core.vcs.release.gauge_reasons`, 5.3.0) can ask why a wire has no gauge without importing the
explanations, which import much more (CodeQL reported the cycle). `core.derive` imports it from
here, so `explain` and the gate read one search."""

from __future__ import annotations

from harness_design_studio.core import settings
from harness_design_studio.core.drc.base import cfg
from harness_design_studio.core.generate.bundle import bundle_size
from harness_design_studio.core.generate.lengths import end_depths, wire_length
from harness_design_studio.core.generate.sizing import Sizing, size_wire
from harness_design_studio.core.model import Harness, Project, Wire


def replay_sizing(project: Project, h: Harness, w: Wire) -> Sizing:
    """The search that picks the gauge of the wire, run on the design as it is now with the same
    function and the same arguments that generation uses (`engine._size`): the one place the
    explanation of a gauge and the value `generated_alternative` gives come from."""
    interface = project.interfaces.get(w.interface_id or "")
    itype = project.interface_types.get(interface.type_id) if interface else None
    rho, rho_missing = settings.resistivity(project)
    return size_wire(
        cfg(project, "derating"), cfg(project, "generation"), resistivity=(rho, rho_missing),
        current_a=interface.max_current_a if interface else None,
        length_m=wire_length(h, w, end_depths(project, h)),
        path_conductors=settings.drop_conductors(project, itype.category) if itype else 1,
        bundle_wires=bundle_size(project, h, w),
    )  # fmt: skip
