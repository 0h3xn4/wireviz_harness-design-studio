# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The connectors that no contact rating family matches (R104 finding TPL-28, R-TPLFIX-53 to
R-TPLFIX-56).

The profile `mil-dtl-83513` writes one family that matches `M83513/*` only. Another maker's
micro-D (a factory pigtail, a type that says Micro-D) stays `not checked` for contact current
without a word. Now the plan's *Start here*, `config --apply-profile` and the Config window name
those connectors and offer to add their MPN to the family; nothing is added unasked and no
rating is made up. All names and part numbers here are invented EXAMPLE values."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hds.adapter import HarnessView, load_harness
from hds.cli import main
from hds.config import ConfigError, write_profile
from hds.drc import run_drc
from hds.family_gaps import (
    additions,
    family_gaps,
    family_stem,
    plan_add_patterns,
    project_gaps,
)
from hds.meta import ConnectorMeta, PinMeta
from hds.ods import verify_plan
from hds.ods.plan import FAMILY_GAPS_ROW, plan_bytes, start_body
from hds.yaml_writer import HarnessDoc

FAMILY = "Micro-D (MIL-DTL-83513)"


def _project(tmp_path: Path) -> Path:
    """EX_H1: a qualified micro-D (matches the family), a pigtail micro-D of another maker, a
    socket whose type says Micro-D, a plain D-sub (no hint: not named) and a joint."""
    folder = tmp_path / "project"
    cfg = folder / "config"
    cfg.mkdir(parents=True)
    write_profile(cfg, "mil-dtl-83513")
    d = HarnessDoc()
    for cid in ("EX_QUAL", "EX_PIG", "EX_TYPED", "EX_DSUB"):
        d.add_connector(cid, "1-2")
    d.set_connector("EX_QUAL", mpn="M83513/02-EX")
    d.set_connector("EX_PIG", mpn="EX-MDM-9S")
    d.meta.connectors["EX_PIG"] = ConnectorMeta(pigtail="MIL-STD-681")
    d.set_connector("EX_TYPED", type="Micro D socket", mpn="EX-MD-25")
    d.set_connector("EX_DSUB", type="D-sub", mpn="EX-DB9")
    d.add_solder_joint(2, 1, "SJ1")
    d.add_wire(("EX_QUAL", "1"), ("SJ1", "IN1"))
    d.add_wire(("EX_PIG", "1"), ("SJ1", "IN2"))
    d.add_wire(("SJ1", "OUT"), ("EX_TYPED", "1"))
    d.add_wire(("EX_DSUB", "1"), ("EX_TYPED", "2"))
    d.save(folder / "EX_H1.yml")
    return folder


def _view(folder: Path) -> HarnessView:
    return load_harness(folder / "EX_H1.yml", config_dir=folder / "config")


def test_the_stem_of_a_family_name() -> None:
    assert family_stem(FAMILY) == "microd"
    assert family_stem("Nano-D (EXAMPLE)") == "nanod"


def test_the_connectors_no_family_matches_are_named(tmp_path: Path) -> None:
    """Fails before R104 TPL-28: nothing named them."""
    gaps = family_gaps(_view(_project(tmp_path)))
    assert [(g.connector, g.why, g.pattern, g.family) for g in gaps] == [
        ("EX_PIG", "pigtail MIL-STD-681", "EX-MDM-9S", FAMILY),
        ("EX_TYPED", "type Micro D socket", "EX-MD-25", FAMILY),
    ]


def test_no_family_no_note(tmp_path: Path) -> None:
    folder = _project(tmp_path)
    (folder / "config" / "parts.json").write_text('{"placeholder": true}', encoding="utf-8")
    assert family_gaps(_view(folder)) == []


def test_a_contact_part_or_a_team_pattern_matches(tmp_path: Path) -> None:
    folder = _project(tmp_path)
    plan_add_patterns(folder / "config", {FAMILY: ["EX-MDM-*"]}).write()
    assert [g.connector for g in family_gaps(_view(folder))] == ["EX_TYPED"]
    doc = HarnessDoc.load(folder / "EX_H1.yml")
    doc.meta.pins["EX_TYPED"] = {"1": PinMeta(contact_part="M83513/EX-PIN")}
    doc.save(folder / "EX_H1.yml")
    assert family_gaps(_view(folder)) == []


def test_adding_the_pattern_lets_the_family_rate_the_contact(tmp_path: Path) -> None:
    folder = _project(tmp_path)
    cfg = folder / "config"
    write_profile(cfg, "mil-dtl-83513", reviewed=True)
    doc = HarnessDoc.load(folder / "EX_H1.yml")
    doc.meta.pins["EX_PIG"] = {"1": PinMeta(current_a=5)}
    doc.save(folder / "EX_H1.yml")
    before = run_drc(_view(folder))
    assert not [f for f in before.findings if f.rule_id == "current-over-contact"]
    gaps = project_gaps(folder, cfg)
    assert additions(gaps) == {FAMILY: ["EX-MDM-9S", "EX-MD-25"]}
    plan_add_patterns(cfg, additions(gaps)).write()
    data = json.loads((cfg / "parts.json").read_text(encoding="utf-8"))
    assert data["families"][FAMILY]["match"] == ["M83513/*", "EX-MDM-9S", "EX-MD-25"]
    assert data["families"][FAMILY]["ratings"] == {"contact_current_a": 3}  # not touched
    after = run_drc(_view(folder))
    hits = [f for f in after.findings if f.rule_id == "current-over-contact"]
    assert hits and "family Micro-D" in hits[0].message
    assert project_gaps(folder, cfg) == []


def test_a_pattern_goes_only_into_a_family_that_exists(tmp_path: Path) -> None:
    folder = _project(tmp_path)
    with pytest.raises(ConfigError, match="no family 'EX-new'"):
        plan_add_patterns(folder / "config", {"EX-new": ["EX-1"]})


def test_start_here_names_them_and_the_plan_check_agrees(tmp_path: Path) -> None:
    folder = _project(tmp_path)
    view = _view(folder)
    path = tmp_path / "EX_H1.ods"
    path.write_bytes(plan_bytes(view))
    assert verify_plan(path, view) == []  # the independent check states the row too
    rows = [[c.value for c in row] for row in start_body(view, run_drc(view), [])]
    row = next(r for r in rows if r[0] == FAMILY_GAPS_ROW)
    assert row[1] == 2
    assert "EX_PIG (EX-MDM-9S, pigtail MIL-STD-681)" in str(row[2])
    assert "Add MPNs to families" in str(row[2])
    folder2 = _project(tmp_path / "other")
    (folder2 / "config" / "parts.json").write_text('{"placeholder": true}', encoding="utf-8")
    plain = _view(folder2)
    assert FAMILY_GAPS_ROW not in [r[0].value for r in start_body(plain, run_drc(plain), [])]


def test_the_profile_command_names_them_and_offers_the_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = _project(tmp_path)
    cfg = folder / "config"
    assert main(["config", str(cfg), "--apply-profile", "mil-dtl-83513"]) == 0
    out = capsys.readouterr().out
    assert "note: EX_PIG of EX_H1.yml (EX-MDM-9S, pigtail MIL-STD-681) matches no family" in out
    assert '--add-family-pattern "Micro-D (MIL-DTL-83513)" EX-MDM-9S' in out
    args = ["config", str(cfg), "--add-family-pattern", FAMILY, "EX-MDM-9S"]
    assert main(args) == 0
    out = capsys.readouterr().out
    assert "match EX-MDM-9S added" in out and "EX_PIG of" not in out and "EX_TYPED of" in out
    assert main(["config", str(cfg), "--add-family-pattern", "EX-none", "X"]) == 2
    assert main(["config", str(cfg), "--add-family-pattern", FAMILY, "X", "--reviewed"]) == 2
