# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The Config window sets and unsets one key with the planner of `config --set` and shows the
parts library record; a paste into the Wires tab uses the signal map of the config folder."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from hds import config
from hds.gui.commands import DocStore
from hds.gui.config_dialog import ConfigDialog, edit_targets
from hds.gui.main_window import MainWindow
from hds.gui.wires_table import WiresTable
from hds.yaml_writer import HarnessDoc


def _dialog(qtbot: Any, folder: Path) -> ConfigDialog:
    """The Config window; the person says yes to each question (AUD-32: it asks first)."""
    d = ConfigDialog(folder)
    qtbot.addWidget(d)
    d.present()
    d.confirm = lambda *_a: True  # type: ignore[method-assign]
    return d


def test_the_window_offers_the_keys_of_config_set() -> None:
    targets = edit_targets()
    assert "derating.contact_current_factor" in targets and "naming.signal_map" in targets
    assert "parts._library.version" in targets and "parts._imports" not in targets
    for target in targets:
        config.split_target(target)  # each one is a key that `config --set` takes


def test_set_and_unset_in_the_window(qtbot: Any, tmp_path: Path) -> None:
    d = _dialog(qtbot, tmp_path)
    changed: list[object] = []
    d.folder_changed.connect(changed.append)
    d.key.setCurrentText("emc.shield_end_a")
    d.value.setText("pigtail")
    assert d.set_value() == [tmp_path / "emc.json"]
    assert json.loads((tmp_path / "emc.json").read_text()) == {
        "placeholder": True,
        "shield_end_a": "pigtail",
    }
    assert "Set emc.shield_end_a" in d.outcome.text() and "placeholder" in d.outcome.text()
    assert changed == []  # a write does not switch the folder of the rules (AUD-32)
    d.key.setCurrentText("derating.contact_current_factor")
    assert d.value.text() == ""
    d.value.setText("1.5")
    assert d.set_value() == []
    assert "Not changed" in d.outcome.text() and "at most 1" in d.outcome.text()
    assert not (tmp_path / "derating.json").exists()
    d.key.setCurrentText("emc.shield_end_a")
    assert d.value.text() == "pigtail"  # the value in the file is shown
    assert d.unset_value() == [tmp_path / "emc.json"]
    assert "shield_end_a" not in json.loads((tmp_path / "emc.json").read_text())


def test_the_window_shows_the_parts_library(qtbot: Any, tmp_path: Path) -> None:
    src = tmp_path / "list.csv"
    src.write_text("Part ID,Manufacturer\nEX-1,EXAMPLE\n", encoding="utf-8")
    d = _dialog(qtbot, tmp_path / "cfg")
    assert "not stated" in d.library.text()
    d.key.setCurrentText("parts._library.name")
    d.value.setText("EXAMPLE library")
    d.set_value()
    d.import_parts(src)
    text = d.library.text()
    assert "name EXAMPLE library" in text and "Last import: list.csv, SHA-256" in text


def test_a_paste_renames_with_the_signal_map(qtbot: Any, store: DocStore, tmp_path: Path) -> None:
    def build(doc: HarnessDoc) -> None:
        doc.add_connector("J1", "1-2")
        doc.add_connector("J2", "1-2")

    store.apply("Set up", build)
    data = {"placeholder": False, "signal_map": {"EXAMPLE_CANH": "CAN_H"}}
    (tmp_path / "naming.json").write_text(json.dumps(data), encoding="utf-8")
    folder: list[Path | None] = [None]
    table = WiresTable(store, config_dir=lambda: folder[0])
    qtbot.addWidget(table)
    messages: list[str] = []
    store.message.connect(messages.append)
    assert table.paste_text("From\tTo\tSignal\nJ1:1\tJ2:1\tEXAMPLE_CANH\n")
    first = store.doc.wires()[0]
    assert store.doc.wire_fields(first.cable, first.wire)["signal"] == "EXAMPLE_CANH"
    assert "Renamed" not in messages[-1]
    folder[0] = tmp_path
    assert table.paste_text("From\tTo\tSignal\nJ1:2\tJ2:2\tEXAMPLE_CANH\n")
    assert (
        "Renamed by the signal map (row: team -> project): 2: EXAMPLE_CANH -> CAN_H"
        in (messages[-1])
    )
    signals = [store.doc.wire_fields(w.cable, w.wire)["signal"] for w in store.doc.wires()]
    assert signals == ["EXAMPLE_CANH", "CAN_H"]


def test_the_main_window_gives_its_config_folder_to_the_wires_tab(
    window: MainWindow, tmp_path: Path
) -> None:
    window.set_config_dir(tmp_path)
    assert window.wires.config_dir() == tmp_path


def test_the_window_sets_the_source_of_a_value_and_the_library_settings(
    qtbot: Any, tmp_path: Path
) -> None:
    """Recreatable in the Workbench (examples): `_sources.<key>` is the Source field of the key,
    written with its value and removed with it; `library.json` (folder, exclude, kicad) is a
    file of the Key list too."""
    d = _dialog(qtbot, tmp_path)
    d.key.setCurrentText("derating.max_voltage_drop_v")
    assert d.source.isEnabled()
    d.value.setText("0.5")
    d.source.setText("EXAMPLE: the value of the project")
    assert d.set_value() == [tmp_path / "derating.json"]
    data = json.loads((tmp_path / "derating.json").read_text())
    assert data["max_voltage_drop_v"] == 0.5
    assert data["_sources"] == {"max_voltage_drop_v": "EXAMPLE: the value of the project"}
    d.key.setCurrentText("emc.shield_end_a")
    assert d.source.text() == ""
    d.key.setCurrentText("derating.max_voltage_drop_v")
    assert d.source.text() == "EXAMPLE: the value of the project"  # shown again
    assert d.unset_value() == [tmp_path / "derating.json"]
    data = json.loads((tmp_path / "derating.json").read_text())
    assert "max_voltage_drop_v" not in data and "_sources" not in data
    d.key.setCurrentText("library.exclude")
    assert not d.source.isEnabled()
    d.value.setText('["DBG*"]')
    assert d.set_value() == [tmp_path / "library.json"]
    d.key.setCurrentText("library.kicad.references")
    d.value.setText('["J*", "P*"]')
    d.set_value()
    assert json.loads((tmp_path / "library.json").read_text()) == {
        "exclude": ["DBG*"],
        "kicad": {"references": ["J*", "P*"]},
    }
    assert config.library_kicad(tmp_path).references == ("J*", "P*")


def test_an_import_into_a_placeholder_offers_the_review_mark(qtbot: Any, tmp_path: Path) -> None:
    """R104 TPL-12: the import says that parts.json is still a placeholder and offers to mark it
    reviewed; the person decides."""
    from hds.gui import strings as S

    src = tmp_path / "list.csv"
    src.write_text("Part ID,Manufacturer\nEX-1,EXAMPLE\n", encoding="utf-8")
    cfg = tmp_path / "cfg"
    cfg.mkdir()
    (cfg / "parts.json").write_text('{"placeholder": true}', encoding="utf-8")
    d = _dialog(qtbot, cfg)
    asked: list[str] = []

    def no(title: str, text: str, go: str, details: str = "") -> bool:
        asked.append(go)
        return go != S.IMPORT_REVIEW_GO

    d.confirm = no  # type: ignore[method-assign]
    result = d.import_parts(src)
    assert result is not None and result.placeholder
    assert S.IMPORT_REVIEW_GO in asked
    assert S.IMPORT_STILL_PLACEHOLDER.strip() in d.outcome.text()
    assert json.loads((cfg / "parts.json").read_text())["placeholder"] is True
    d.confirm = lambda *_a: True  # type: ignore[method-assign]
    result = d.import_parts(src)
    assert result is not None and not result.placeholder
    assert json.loads((cfg / "parts.json").read_text())["placeholder"] is False
    assert S.IMPORT_REVIEWED.strip() in d.outcome.text()
