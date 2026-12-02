# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The release gate names the real reason a wire has no gauge (5.3.0, fast and easy, audit
finding 6.3, top 10 number 5).

Before, the gate `gauge_pending` always said "Fill in the derating values", also when every
derating value was set and the cause was an interface without a Max current, which `explain`
already showed. Now the reasons come from the same gauge search that generation runs and
`explain` shows (`generate.replay.replay_sizing`), grouped by reason with the number of wires.

Every device and number here is EXAMPLE data from the sample projects."""

from __future__ import annotations

from harness_design_studio.core.generate.engine import generate_project
from harness_design_studio.core.model import evolve
from harness_design_studio.core.samples import sat15_full
from harness_design_studio.core.vcs.release import GAUGE_HINT, gauge_reasons, release_blockers


def _blockers(project, hid: str):  # type: ignore[no-untyped-def]
    return release_blockers(
        project, hid, by="EXAMPLE", comment="EXAMPLE", when="2026-12-02", outputs_folder=None,
        check_roles=False,
    )  # fmt: skip


def _gauge_blocker(project, hid: str) -> str:  # type: ignore[no-untyped-def]
    found = [b for b in _blockers(project, hid) if b.code == "gauge_pending"]
    assert len(found) == 1
    return str(found[0].message)


def test_an_interface_without_a_current_is_named() -> None:
    p = sat15_full()
    generate_project(p)
    text = _gauge_blocker(p, "W002")
    assert (
        "interface IF-013 has no Max current (set Max current on the interface) (2 wires)" in text
    )
    assert GAUGE_HINT not in text  # the derating values are set: not the reason


def test_a_missing_derating_value_is_named_by_its_key() -> None:
    p = sat15_full()
    derating = p.config["derating"]
    values = {k: v for k, v in derating.values.items() if k != "temperature_derating"}
    p.config["derating"] = evolve(derating, values=values)
    for iid, i in list(p.interfaces.items()):
        if i.max_current_a is None:
            p.interfaces[iid] = evolve(i, max_current_a=1.0)  # EXAMPLE current
    generate_project(p)
    hid = next(h.id for h in p.harnesses.values() if any(w.gauge_awg is None for w in h.wires))
    assert "derating values not set: temperature_derating" in gauge_reasons(p, p.harnesses[hid])


def test_a_harness_with_every_gauge_has_no_reason() -> None:
    p = sat15_full()
    generate_project(p)
    assert not [b for b in _blockers(p, "W001") if b.code == "gauge_pending"]


def test_the_release_window_shows_no_command_line_words() -> None:
    from harness_design_studio.gui import strings
    from harness_design_studio.gui.release_text import plain_blocker

    p = sat15_full()
    generate_project(p)
    shown = plain_blocker(_gauge_blocker(p, "W002"))
    assert "harness-design-studio" not in shown and strings.RELEASE_TEXT_EXPLAIN in shown
