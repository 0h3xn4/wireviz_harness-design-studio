# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R104 findings TPL-21 and TPL-28 in the Workbench (R-TPLFIX-57 to R-TPLFIX-59).

TPL-21: the Types window sets the joint name prefix, and Insert > Add solder joint names the
next joint with it. TPL-28: the Config window names the connectors that no rating family
matches after Write profile, and Add MPNs to families adds their MPNs after one question. All
names and part numbers here are invented EXAMPLE values."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from hds.config import write_profile
from hds.gui.config_dialog import ConfigDialog
from hds.gui.main_window import MainWindow
from hds.gui.types_dialog import TypesDialog
from hds.meta import ConnectorMeta
from hds.vocabulary import load_types
from hds.yaml_writer import HarnessDoc

FAMILY = "Micro-D (MIL-DTL-83513)"


def test_the_types_window_sets_the_joint_prefix_and_new_joints_take_it(
    window: MainWindow, qtbot: Any, tmp_path: Path
) -> None:
    """Fails before R104 TPL-21: a new joint was always S<n>."""
    cfg = tmp_path / "config"
    cfg.mkdir()
    dialog = TypesDialog(tmp_path, cfg)
    qtbot.addWidget(dialog)
    asked: list[list[str]] = []
    dialog.confirm = lambda lines: asked.append(lines) or True  # type: ignore[method-assign]
    assert dialog.joint_prefix.text() == "S"  # the shipped one
    assert not dialog.set_joint_prefix("SJ9")  # a digit at the end is refused
    assert "Not changed" in dialog.outcome.text() and not (cfg / "types.json").exists()
    dialog.joint_prefix.setText("SJ")
    assert dialog.set_joint_prefix()
    assert any("SJ1, SJ2" in line for line in asked[-1])
    assert load_types(cfg).joint_prefix == "SJ" and dialog.joint_prefix.text() == "SJ"
    window.set_config_dir(cfg)
    first = window.add_solder_joint(2, 1)
    second = window.add_solder_joint(3, 1)
    assert (first, second) == ("SJ1", "SJ2")


def _project(tmp_path: Path) -> Path:
    folder = tmp_path / "project"
    (folder / "config").mkdir(parents=True)
    d = HarnessDoc()
    d.add_connector("EX_PIG", "1-2")
    d.add_connector("EX_UNIT", "1-2")
    d.set_connector("EX_PIG", mpn="EX-MDM-9S")
    d.meta.connectors["EX_PIG"] = ConnectorMeta(pigtail="MIL-STD-681")
    d.add_wire(("EX_PIG", "1"), ("EX_UNIT", "1"))
    d.save(folder / "EX_H1.yml")
    return folder


def test_the_config_window_names_the_gaps_and_adds_the_mpns(qtbot: Any, tmp_path: Path) -> None:
    """Fails before R104 TPL-28: the profile said nothing about the pigtail micro-D."""
    cfg = _project(tmp_path) / "config"
    d = ConfigDialog(cfg)
    qtbot.addWidget(d)
    d.present()
    d.profile.setCurrentText("mil-dtl-83513")
    questions: list[str] = []
    d.confirm = lambda _t, text, _go: questions.append(text) or True  # type: ignore[method-assign]
    assert d.write_profile()
    text = d.outcome.text()
    assert "EX_PIG of EX_H1.yml (EX-MDM-9S, pigtail MIL-STD-681)" in text
    assert "Add MPNs to families" in text
    questions.clear()
    d.confirm = lambda _t, text, _go: questions.append(text) and False  # type: ignore[method-assign]
    assert d.add_family_patterns() == []  # the person says no: nothing is added
    data = json.loads((cfg / "parts.json").read_text(encoding="utf-8"))
    assert data["families"][FAMILY]["match"] == ["M83513/*"]
    assert f"{FAMILY}: EX-MDM-9S" in questions[0]
    d.confirm = lambda *_a: True  # type: ignore[method-assign]
    assert d.add_family_patterns() == [cfg / "parts.json"]
    data = json.loads((cfg / "parts.json").read_text(encoding="utf-8"))
    assert data["families"][FAMILY]["match"] == ["M83513/*", "EX-MDM-9S"]
    assert "Added to the families" in d.outcome.text()
    assert d.add_family_patterns() == []
    assert "matches a family" in d.outcome.text()


def test_the_person_chooses_the_family_when_none_is_named(qtbot: Any, tmp_path: Path) -> None:
    cfg = _project(tmp_path) / "config"
    write_profile(cfg, "mil-dtl-83513")
    data = json.loads((cfg / "parts.json").read_text(encoding="utf-8"))
    data["families"]["EX-Nano (EXAMPLE)"] = {"match": ["EX-N*"], "ratings": {"x": 1}}
    (cfg / "parts.json").write_text(json.dumps(data), encoding="utf-8")
    d = ConfigDialog(cfg)
    qtbot.addWidget(d)
    d.present()
    d.confirm = lambda *_a: True  # type: ignore[method-assign]
    offered: list[list[str]] = []
    d.ask_family = lambda fams, _g: offered.append(fams) and None  # type: ignore[method-assign]
    assert d.add_family_patterns() == []  # cancelled
    assert offered == [[FAMILY, "EX-Nano (EXAMPLE)"]]
    d.ask_family = lambda _f, _g: "EX-Nano (EXAMPLE)"  # type: ignore[method-assign]
    assert d.add_family_patterns()
    data = json.loads((cfg / "parts.json").read_text(encoding="utf-8"))
    assert data["families"]["EX-Nano (EXAMPLE)"]["match"] == ["EX-N*", "EX-MDM-9S"]
