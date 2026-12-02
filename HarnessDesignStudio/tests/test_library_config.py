# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""REQ-LIB-01 / REQ-CFG-01: starter library and configuration never invent engineering numbers."""

from harness_design_studio.core.model import PART_CATEGORIES
from harness_design_studio.core.model.config import CONFIG_NAMES, default_configs
from harness_design_studio.core.starter import starter_interface_types, starter_parts


def test_starter_parts_are_unverified_examples_without_numbers() -> None:
    parts = starter_parts()
    assert len({p.id for p in parts}) == len(parts)
    assert all(p.unverified and p.approval == "pending" for p in parts)
    assert all(p.mass_g is None and p.mass_per_m_g is None and not p.ratings for p in parts)
    assert all("example" in (p.description or "").lower() for p in parts)
    assert {p.category for p in parts} <= set(PART_CATEGORIES)
    assert {"connector", "wire", "sleeving", "label"} <= {p.category for p in parts}


def test_starter_covers_connector_families_from_spec() -> None:
    ids = " ".join(p.id for p in starter_parts())
    for family in ("DSUB", "MICROD", "MDM", "CIRC", "SMA", "TNC"):
        assert family in ids


def test_starter_interface_types_cover_spec_list() -> None:
    types = {t.id: t for t in starter_interface_types()}
    for tid in ("power_primary", "power_secondary", "rs422", "rs485", "spacewire", "can", "mil1553b",
                "lvds", "i2c", "analog", "thermistor", "heater", "discrete", "pyro", "rf_coax", "ground"):  # fmt: skip
        assert tid in types
    assert all(
        t.unverified and t.impedance_ohm is None and t.default_gauge_awg is None
        for t in types.values()
    )
    assert len(types["spacewire"].signals) == 8  # 4 differential pairs
    assert {s.pair for s in types["rs422"].signals} == {"TX", "RX"}


def test_config_set_complete_and_placeholders_flagged() -> None:
    cfg = default_configs()
    # `model` is optional (D-193): a new project has no model.json and behaves as before
    assert set(cfg) == set(CONFIG_NAMES) - {"model", "harness_plan"}  # (optional files)
    assert {n for n, c in cfg.items() if c.placeholder} == {
        "segmentation", "segregation", "derating", "emc", "titleblock", "generation"
    }  # fmt: skip


def test_the_config_checklist_does_not_use_decision_log_numbers() -> None:
    """`harness-design-studio config` is read by people who have no access to the repository's decision log."""
    import re

    from harness_design_studio.core import configcheck
    from harness_design_studio.core.samples import new_project

    text, _ok = configcheck.report(new_project())
    assert "Not reviewed yet: config/segmentation.json" in text  # 5.3.0: no "owner decision"
    assert "--reviewed segmentation" in text
    assert not re.search(r"\bD-\d+\b", text), text


def test_config_reviewed_and_placeholder_mark_files(tmp_path, capsys) -> None:  # type: ignore[no-untyped-def]
    """5.3.0, fast and easy (audit finding 4.4): the placeholder mark of a file is set by a command,
    not by editing JSON; the gate of a release names the command."""
    from harness_design_studio.cli.main import main
    from harness_design_studio.core import templates
    from harness_design_studio.core.io.loader import load_project
    from harness_design_studio.core.vcs.release import placeholder_blockers

    folder = tmp_path / "p"
    templates.create_project(folder, "first-steps")
    project = load_project(folder).project
    (gate,) = placeholder_blockers(project, None)
    assert (
        "config DIR --reviewed derating,emc,generation,segmentation,segregation,titleblock"
        in gate.message
    )
    main(["config", str(folder), "--reviewed", "segmentation,titleblock"])
    assert (
        "Marked reviewed: config/segmentation.json, config/titleblock.json."
        in capsys.readouterr().out
    )
    assert set(load_project(folder).project.placeholder_configs()) == {
        "derating",
        "emc",
        "generation",
        "segregation",
    }
    main(["config", str(folder), "--reviewed", "all"])
    assert load_project(folder).project.placeholder_configs() == []
    assert not placeholder_blockers(load_project(folder).project, None)
    main(["config", str(folder), "--placeholder", "derating"])
    assert load_project(folder).project.placeholder_configs() == ["derating"]
    before = (folder / "config" / "emc.json").read_bytes()
    assert main(["config", str(folder), "--reviewed", "nope"]) == 1
    assert "nope is not a configuration file" in capsys.readouterr().err
    assert (folder / "config" / "emc.json").read_bytes() == before


def test_the_release_window_names_the_switch_not_the_command() -> None:
    from harness_design_studio.core.samples import new_project
    from harness_design_studio.core.vcs.release import placeholder_blockers
    from harness_design_studio.gui import strings
    from harness_design_studio.gui.release_text import plain_blocker

    (gate,) = placeholder_blockers(new_project(), None)
    shown = plain_blocker(gate.message)
    assert strings.RELEASE_TEXT_REVIEWED in shown and "--reviewed" not in shown
