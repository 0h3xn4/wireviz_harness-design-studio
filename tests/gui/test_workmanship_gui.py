# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R97 in the Workbench: the Config window writes the profile nasa-std-8739.4a, keeps a reference
that a person wrote, and sets one reference with its source. EXAMPLE values only."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from hds.config import PROFILES
from hds.gui.config_dialog import ConfigDialog, edit_targets


def _dialog(qtbot: Any, folder: Path) -> ConfigDialog:
    d = ConfigDialog(folder)
    qtbot.addWidget(d)
    d.present()
    d.confirm = lambda *_a: True  # type: ignore[method-assign]
    return d


def _read(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def test_the_window_writes_the_workmanship_profile(qtbot: Any, tmp_path: Path) -> None:
    d = _dialog(qtbot, tmp_path)
    assert [d.profile.itemText(i) for i in range(d.profile.count())] == list(PROFILES)
    (tmp_path / "workmanship.json").write_text(
        json.dumps({"placeholder": False, "references": {"crimp": "EX-WI-1"}}), encoding="utf-8"
    )
    d.profile.setCurrentText("nasa-std-8739.4a")
    written = d.write_profile()
    assert tmp_path / "workmanship.json" in written
    assert "Kept 1 value" in d.outcome.text()
    data = _read(tmp_path / "workmanship.json")
    assert data["references"]["crimp"] == "EX-WI-1"
    assert "chapter 19" in data["references"]["splice"]
    assert data["max_shield_wires_per_splice"] == 4 and data["placeholder"] is True


def test_one_reference_and_its_source_in_the_window(qtbot: Any, tmp_path: Path) -> None:
    assert "workmanship.references.splice" in edit_targets()
    assert "workmanship.max_wires_per_joint" in edit_targets()
    d = _dialog(qtbot, tmp_path)
    d.key.setCurrentText("workmanship.references.crimp")
    assert d.source.isEnabled()
    d.value.setText("EX-WI-1 crimping")
    d.source.setText("EXAMPLE: team instruction")
    assert d.set_value() == [tmp_path / "workmanship.json"]
    data = _read(tmp_path / "workmanship.json")
    assert data["references"] == {"crimp": "EX-WI-1 crimping"}
    assert data["_sources"] == {"references.crimp": "EXAMPLE: team instruction"}
    d.key.setCurrentText("workmanship.max_wires_per_joint")
    d.value.setText("0")
    assert d.set_value() == []
    assert "from 1 to 10000" in d.outcome.text()
