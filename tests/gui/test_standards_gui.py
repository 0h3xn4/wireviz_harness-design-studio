# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Design > Team standards… (`hds.gui.standards_dialog`): save the config folder as a team
standard, choose the standards folder, and apply a standard to a config folder (with the files
that differ kept or replaced), after which the Workbench reads the config again."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from hds import standards as st
from hds.gui.main_window import MainWindow
from hds.gui.standards_dialog import StandardsDialog, standards_folder
from hds.vocabulary import load_types

EXAMPLE = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "project" / "config"


@pytest.fixture
def config(tmp_path: Path) -> Path:
    out = tmp_path / "project" / "config"
    shutil.copytree(EXAMPLE, out)
    (out / "types.json").write_text(json.dumps({"models": {"PFM": {}}}), encoding="utf-8")
    return out


def _dialog(qtbot: object, config: Path | None, folder: Path) -> StandardsDialog:
    d = StandardsDialog(lambda: config, None)
    qtbot.addWidget(d)  # type: ignore[attr-defined]
    d.ask_folder = lambda _t: folder  # type: ignore[method-assign]
    assert d.change_folder()
    assert standards_folder() == folder
    return d


def test_the_window_saves_the_config_as_a_standard(
    config: Path, tmp_path: Path, qtbot: object
) -> None:
    d = _dialog(qtbot, config, tmp_path / "standards")
    assert d.table.rowCount() == 0
    d.ask_save = lambda: ("ACME flight", "2", "flight harnesses")  # type: ignore[method-assign]
    assert d.save()
    assert d.table.rowCount() == 1
    assert [d.table.item(0, c).text() for c in range(2)] == ["ACME flight", "2"]  # type: ignore[union-attr]
    # the same name again: replaced only after the question
    d.confirm = lambda *_a: "cancel"  # type: ignore[method-assign]
    assert not d.save()
    d.confirm = lambda *_a: "go"  # type: ignore[method-assign]
    d.ask_save = lambda: ("ACME flight", "3", "")  # type: ignore[method-assign]
    assert d.save()
    assert st.find(tmp_path / "standards", "ACME flight").version == "3"


def test_without_a_config_folder_save_says_so(tmp_path: Path, qtbot: object) -> None:
    d = _dialog(qtbot, None, tmp_path / "standards")
    assert not d.save()
    assert "config folder" in d.outcome.text()


def test_the_workbench_applies_a_standard_and_reads_the_config(
    config: Path, tmp_path: Path, qtbot: object
) -> None:
    folder = tmp_path / "standards"
    st.apply(st.save_plan(config, folder, "Team"))
    main = MainWindow()
    qtbot.addWidget(main)  # type: ignore[attr-defined]
    main.ask_unsaved = lambda: "discard"  # type: ignore[method-assign]
    new = tmp_path / "new" / "config"
    dialog = main.show_standards()
    assert isinstance(dialog, StandardsDialog)
    dialog.ask_folder = lambda _t: folder  # type: ignore[method-assign]
    dialog.change_folder()
    dialog.select("Team")
    asked: list[list[str]] = []
    dialog.ask_folder = lambda _t: new  # type: ignore[method-assign]  # no config folder yet
    dialog.confirm = lambda _t, lines, _o="": asked.append(lines) or "go"  # type: ignore[method-assign]
    assert dialog.apply()
    assert "types.json: new" in asked[-1]
    assert main.config_dir == new and "PFM" in main.types.kind_keys()
    # a file the project changed: kept, or replaced with the other button
    (new / "emc.json").write_text('{"placeholder": true}\n', encoding="utf-8")
    dialog.confirm = lambda _t, lines, other="": asked.append([other, *lines]) or "go"  # type: ignore[method-assign]
    assert not dialog.apply()  # kept: nothing to write
    assert asked[-1][0] and any(line.startswith("emc.json: kept") for line in asked[-1])
    assert (new / "emc.json").read_text(encoding="utf-8") == '{"placeholder": true}\n'
    dialog.confirm = lambda *_a: "other"  # type: ignore[method-assign]
    assert dialog.apply()
    assert (new / "emc.json").read_bytes() == (config / "emc.json").read_bytes()
    assert load_types(new).model("PFM") is not None
