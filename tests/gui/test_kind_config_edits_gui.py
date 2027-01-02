# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The Config window and the files of a kind folder that hold no value (documentation pass of
6.47.0): `config --set` into a kind folder wrote placeholder files there before 6.47.0, and each
hid a reviewed base file for the harnesses of the kind. The window names them when it opens and
after a write, removes nothing by itself, and Unset of `FILE.placeholder` for the kind removes
one. A Set in a kind folder writes the file of its key only (it did already)."""

from __future__ import annotations

import json
from pathlib import Path

from hds.config import load_config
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
    assert "replaces derating.json whole for harness kind Bench" in dialog.outcome.text()


def test_the_window_names_empty_kind_files_and_unset_removes_one(
    window: MainWindow, tmp_path: Path
) -> None:
    harness, config = _project(tmp_path)
    kind = config / "kinds" / "Bench"
    for name in ("emc", "parts"):  # as config --set of 6.46.0 left them
        (kind / f"{name}.json").write_text('{"placeholder": true}', encoding="utf-8")
    assert window.open_file(harness)
    dialog = _config(window)
    text = dialog.outcome.text()
    assert "Each of emc.json, parts.json in kinds/Bench holds no value" in text
    assert "FILE.placeholder" in text
    assert (kind / "emc.json").is_file() and (kind / "parts.json").is_file()  # nothing removed
    dialog.choose_kind("Bench")
    dialog.key.setCurrentText("emc.placeholder")
    dialog.unset_value()
    assert not (kind / "emc.json").exists()
    assert load_config(config, "Bench").file("emc").source == "emc.json"
    # the window names what is left, not what it removed
    text = dialog.outcome.text()
    assert "Each of parts.json in kinds/Bench holds no value" in text
    assert "emc.json in kinds/Bench" not in text
