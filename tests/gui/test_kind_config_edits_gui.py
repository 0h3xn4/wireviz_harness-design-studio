# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The Config window and the files of a kind folder (documentation pass of 6.47.0): a Set in a
kind folder writes the file of its key only (it did already), and its note says that the base
file counts until the kind file is reviewed (6.48.0)."""

from __future__ import annotations

import json
from pathlib import Path

from hds.gui.config_dialog import ConfigDialog
from hds.gui.main_window import MainWindow

TYPES = {"harness_kinds": {"Bench": {"name": "EGSE bench cable"}}}


def _project(tmp_path: Path) -> tuple[Path, Path]:
    project = tmp_path / "proj"
    config = project / "config"
    kind = config / "kinds" / "Bench"
    kind.mkdir(parents=True)
    (config / "types.json").write_text(json.dumps(TYPES), encoding="utf-8")
    (config / "emc.json").write_text(json.dumps({"placeholder": False}), encoding="utf-8")
    harness = project / "W1.yml"
    harness.write_text("connectors:\n  X1:\n    pincount: 2\n", encoding="utf-8")
    return harness, config


def _config(window: MainWindow) -> ConfigDialog:
    window.actions_["config"].trigger()
    dialog = window.dialogs["config"]
    assert isinstance(dialog, ConfigDialog)
    dialog.confirm = lambda *a, **k: True  # type: ignore[method-assign]
    return dialog


def test_a_set_for_a_kind_writes_the_file_of_its_key_only(
    window: MainWindow, tmp_path: Path
) -> None:
    harness, config = _project(tmp_path)
    assert window.open_file(harness)
    dialog = _config(window)
    dialog.choose_kind("Bench")
    dialog.key.setCurrentText("derating.contact_current_factor")
    dialog.value.setText("0.5")
    assert dialog.set_value() == [config / "kinds" / "Bench" / "derating.json"]
    assert sorted(p.name for p in (config / "kinds" / "Bench").iterdir()) == ["derating.json"]
    assert "Until then the harnesses of kind Bench use derating.json" in dialog.outcome.text()
