# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R104 findings TPL-17, TPL-18, TPL-19 and TPL-22 on invented harnesses (EXAMPLE names):

- TPL-18: the label field `{no}` (and the default label) names an open pin of role
  signal_ground by the short name of the role (`no SGND`), from plan.json
  `label_not_connected_roles` (default signal_ground SGND, user-editable);
- TPL-19: the project interfaces orient through joints: no self pair, no pair of two
  connectors on one side of a joint, `via <joint>` on the route;
- TPL-17: A1 and A0 for the PDF for print, the team limit `pdf_min_text_mm` (export warning,
  rule pdf-text-size), no built-in height;
- TPL-22: CON sheet B13 shows the ICD link when no ICD document is given."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
import yaml
from test_plan53 import cells_of, text

from hds import config
from hds.adapter import load_harness
from hds.cli.harness_commands import SHEET_NAMES
from hds.config import ConfigError, label_open_roles, load_config, pdf_min_text_mm
from hds.drc import run_drc
from hds.harness_pdf import SHEETS, small_text_warning
from hds.interfaces import read_interfaces
from hds.ods import verify_plan, write_plan
from hds.ods.plan import plan_bytes

needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is not installed")

# A device lead: J1 mates EXAMPLE-OBC J1 (pins 1-4), J2 mates EXAMPLE-PCDU J2; pin 3 of J1 is a
# signal ground left open, pin 4 a shield left open.
LEAD: dict[str, Any] = {
    "connectors": {
        "J1": {"type": "EX-D9", "pins": [1, 2, 3, 4], "pinlabels": ["TX", "RX", "SGND_A", "SHLD"]},
        "J2": {"type": "EX-D9", "pins": [1, 2], "pinlabels": ["RX", "TX"]},
    },
    "cables": {"W1": {"wirecount": 2, "colors": ["WH", "BN"], "length": 1}},
    "connections": [[{"J1": [1, 2]}, {"W1": [1, 2]}, {"J2": [1, 2]}]],
}
LEAD_META: dict[str, Any] = {
    "connectors": {
        "J1": {"mates_device": "EXAMPLE-OBC", "mates_connector": "J1", "icd_link": "icd/EX-1.pdf"},
        "J2": {"mates_device": "EXAMPLE-PCDU", "mates_connector": "J2", "icd_doc": "EX-ICD-2",
               "icd_link": "icd/EX-2.pdf"},
    },
    "pins": {"J1": {"3": {"role": "signal_ground"}}},
}  # fmt: skip


def _project(folder: Path, data: dict[str, Any], meta: dict[str, Any], **plan: Any) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    yml = folder / "EX1.yml"
    yml.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    (folder / "EX1.meta.yaml").write_text(yaml.safe_dump(meta), encoding="utf-8")
    if plan:
        cfg = folder / "config"
        config.init_config(cfg)
        config.write_json(cfg / "plan.json", {"placeholder": False, **plan})
    return yml


def _view(yml: Path) -> Any:
    cfg = yml.parent / "config"
    return load_harness(yml, None, cfg if cfg.is_dir() else None)


def _labels(view: Any) -> dict[str, str]:
    from hds.ods.plan import connector_label

    return {c.id: connector_label(view, c) or "" for c in view.connectors()}


# ---- TPL-18 ------------------------------------------------------------------------------------
def test_the_default_label_names_an_open_signal_ground_by_its_short_name(tmp_path: Path) -> None:
    view = _view(_project(tmp_path, LEAD, LEAD_META))
    labels = _labels(view)
    assert labels["J1"] == "to fill in [EX1:EXAMPLE-OBC:J1] no SGND"
    assert labels["J2"] == "to fill in [EX1:EXAMPLE-PCDU:J2]"  # nothing left open
    out = write_plan(view, tmp_path / "EX1.ods")
    assert verify_plan(out, view) == []


def test_the_short_names_are_the_teams(tmp_path: Path) -> None:
    yml = _project(
        tmp_path, LEAD, LEAD_META,
        label_format="{connector} {no}", label_not_connected=["SHLD"],
        label_not_connected_roles={"signal_ground": "SIG GND"},
    )  # fmt: skip
    view = _view(yml)
    assert label_open_roles(view.config) == {"signal_ground": "SIG GND"}
    assert _labels(view)["J1"] == "J1 no SIG GND, no SHLD"
    assert verify_plan(write_plan(view, tmp_path / "EX1.ods"), view) == []
    (yml.parent / "config" / "plan.json").unlink()
    config.write_json(
        yml.parent / "config" / "plan.json",
        {"placeholder": False, "label_format": "{connector} {no}", "label_not_connected_roles": {}},
    )
    assert _labels(_view(yml))["J1"] == "J1"  # {} names no role


def test_the_role_names_are_strict(tmp_path: Path) -> None:
    cfg = tmp_path / "config"
    config.init_config(cfg)
    config.write_json(
        cfg / "plan.json", {"placeholder": False, "label_not_connected_roles": {"x": " A"}}
    )
    with pytest.raises(ConfigError, match="label_not_connected_roles"):
        load_config(cfg)


# ---- TPL-22 ------------------------------------------------------------------------------------
def test_con_sheet_b13_shows_the_link_when_no_document_is_given(tmp_path: Path) -> None:
    view = _view(_project(tmp_path, LEAD, LEAD_META))
    data = plan_bytes(view)
    obc = cells_of(data, "CON_EXAMPLE-OBC-J1")
    assert text(obc, "B13") == "icd/EX-1.pdf" and text(obc, "C13") == ""
    pcdu = cells_of(data, "CON_EXAMPLE-PCDU-J2")
    assert text(pcdu, "B13") == "EX-ICD-2" and text(pcdu, "C13") == "icd/EX-2.pdf"
    assert verify_plan(write_plan(view, tmp_path / "EX1.ods"), view) == []


# ---- TPL-19 ------------------------------------------------------------------------------------
# Three near pins on the inputs of solder joint SJ1 (two of one device connector, one of a second
# device), its output to a far device.
JOINT: dict[str, Any] = {
    "connectors": {
        "A": {"pins": [1, 2]},
        "B": {"pins": [1]},
        "C": {"pins": [1]},
        "SJ1": {"type": "Solder joint", "pins": ["IN1", "IN2", "IN3", "OUT"]},
    },
    "cables": {f"W{n}": {"wirecount": 1, "colors": ["BK"]} for n in range(1, 5)},
    "connections": [
        [{"A": [1]}, {"W1": [1]}, {"SJ1": ["IN1"]}],
        [{"A": [2]}, {"W2": [1]}, {"SJ1": ["IN2"]}],
        [{"B": [1]}, {"W3": [1]}, {"SJ1": ["IN3"]}],
        [{"SJ1": ["OUT"]}, {"W4": [1]}, {"C": [1]}],
    ],
}
JOINT_META: dict[str, Any] = {
    "connectors": {
        "A": {"mates_device": "EX-NEAR-1", "mates_connector": "J1"},
        "B": {"mates_device": "EX-NEAR-2", "mates_connector": "J2"},
        "C": {"mates_device": "EX-FAR", "mates_connector": "J3"},
        "SJ1": {"joint": True},
    }
}


def test_interfaces_orient_through_a_joint(tmp_path: Path) -> None:
    _project(tmp_path, JOINT, JOINT_META)
    result = read_interfaces(tmp_path)
    rows = [(r.device_a, r.device_b, r.harnesses, r.joints) for r in result.interfaces]
    assert rows == [
        ("EX-FAR", "EX-NEAR-1", ("EX1.yml",), ("SJ1",)),
        ("EX-FAR", "EX-NEAR-2", ("EX1.yml",), ("SJ1",)),
    ]  # no EX-NEAR-1 to itself, no EX-NEAR-1 to EX-NEAR-2 (one side of the joint)
    assert result.interfaces[0].cells()[5] == "EX1.yml via SJ1"
    far = {(p.device, p.pin): [f.text() for f in p.far_ends] for p in result.pins}
    assert far[("EX-NEAR-1", "1")] == ["EX-FAR : J3 : 1 via SJ1"]
    assert far[("EX-FAR", "1")] == [
        "EX-NEAR-1 : J1 : 1 via SJ1",
        "EX-NEAR-1 : J1 : 2 via SJ1",
        "EX-NEAR-2 : J2 : 1 via SJ1",
    ]
    rows_c = {(r.device, r.pin): r.far_ends for r in result.connections.rows}
    assert rows_c[("EX-NEAR-2", "1")] == ("C:1 (EX-FAR J3) via SJ1",)
    pin = next(p for p in result.data()["pins"] if p["device"] == "EX-NEAR-2")
    assert pin["far_ends"][0]["joints"] == ["SJ1"]


def test_an_unclear_split_keeps_every_pin_of_the_net(tmp_path: Path) -> None:
    """Both near connectors put on the far end by the person contradict the joint: the split is
    not clear there, so no far end is dropped."""
    meta = {
        **JOINT_META,
        "connectors": {
            **JOINT_META["connectors"],
            "B": {**JOINT_META["connectors"]["B"], "plan_side": "far"},
            "C": {**JOINT_META["connectors"]["C"], "plan_side": "far"},
        },
    }
    _project(tmp_path, JOINT, meta)
    far = {(p.device, p.pin): p.far_ends for p in read_interfaces(tmp_path).pins}
    assert len(far[("EX-NEAR-2", "1")]) == 3


# ---- TPL-17 ------------------------------------------------------------------------------------
def test_a1_and_a0_are_papers_of_the_pdf() -> None:
    assert SHEETS["A1"] == (841.0, 594.0) and SHEETS["A0"] == (1189.0, 841.0)
    assert SHEET_NAMES == tuple(SHEETS)


def test_the_text_limit_is_the_teams_and_strict(tmp_path: Path) -> None:
    assert pdf_min_text_mm(load_config(None)) is None  # no height is built in
    cfg = tmp_path / "config"
    config.init_config(cfg)
    config.write_json(cfg / "plan.json", {"placeholder": False, "pdf_min_text_mm": 1.5})
    assert pdf_min_text_mm(load_config(cfg)) == 1.5
    config.write_json(cfg / "plan.json", {"placeholder": False, "pdf_min_text_mm": 0})
    with pytest.raises(ConfigError, match="pdf_min_text_mm"):
        load_config(cfg)


def test_the_warning_names_a_larger_paper_and_the_bundle() -> None:
    by_paper = {"A0": 1.2, "A1": 0.85, "A2": 0.6, "A3": 0.42, "A4": 0.3}
    text = small_text_warning("EX1.pdf", "A3", 0.42, 0.8, by_paper)
    assert text is not None
    assert "0.4 mm on A3" in text and "team limit of 0.8 mm" in text
    assert "Print on A1 (0.8 mm) or larger" in text and "bundle" in text
    nothing = small_text_warning("EX1.pdf", "A3", 0.42, 2.0, by_paper)
    assert nothing is not None and "Even A0 gives 1.2 mm" in nothing
    assert small_text_warning("EX1.pdf", "A3", 0.42, 0.4, by_paper) is None


@needs_dot
def test_the_rule_compares_the_drawing_with_the_limit(tmp_path: Path) -> None:
    view = _view(_project(tmp_path / "none", LEAD, LEAD_META))
    report = run_drc(view)
    assert "pdf-text-size" in {n.rule_id for n in report.not_checked}
    view = _view(_project(tmp_path / "big", LEAD, LEAD_META, pdf_min_text_mm=500))
    hits = [f for f in run_drc(view).findings if f.rule_id == "pdf-text-size"]
    assert len(hits) == 1 and "below the team limit of 500 mm" in hits[0].message
    view = _view(_project(tmp_path / "small", LEAD, LEAD_META, pdf_min_text_mm=0.1))
    report = run_drc(view)
    assert not [f for f in report.findings if f.rule_id == "pdf-text-size"]
    assert "pdf-text-size" not in {n.rule_id for n in report.not_checked}


@needs_dot
def test_export_warns_on_text_below_the_limit(tmp_path: Path) -> None:
    from hds.export import export_harness

    yml = _project(tmp_path, LEAD, LEAD_META, pdf_min_text_mm=500)
    result = export_harness(yml, tmp_path / "out", config_dir=tmp_path / "config", pdf=True)
    assert result.sheet is not None and result.sheet.drawing_mm is not None
    assert any("pdf_min_text_mm" in w and "on A3" in w for w in result.warnings)
    assert any("pdf_min_text_mm" in n for n in result.pdf_notes)
    assert "smallest text" in result.sheet.line()
