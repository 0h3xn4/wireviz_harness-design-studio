# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Design > Check against ICD… (roadmap R11): the Workbench compares the harness, as Save would
write it, with an ICD wire list (`.csv`, `.tsv`, `.xlsx`, `.ods`) or a KiCad netlist with the logic
of `verify --against`, and lists the differences in a read-only window with Show and Copy. The ICD
is read for this check only: nothing is stored, the harness is not written. The Help text and
the guide also describe `library-drift` and Update from library.

All values are EXAMPLE data (the bench lead of tests/fixtures/bench.yml), not a real design."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QFileDialog

from hds import cli
from hds.adapter import load_harness
from hds.gui import recent
from hds.gui import strings as S
from hds.gui.icd_dialog import IcdDialog
from hds.gui.main_window import MainWindow
from hds.ods.odf import Cell, Sheet, Workbook, write_ods
from hds.verify_icd import verify

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / "tests" / "fixtures" / "bench.yml"
# The ICD of the bench lead, as in tests/test_ods_input.py.
BENCH_ICD = [
    ["From", "To", "Signal"],
    ["J1:1", "J2:1", "+28V"],
    ["J1:2", "J2:2", "RTN"],
    ["J1:3", "J2:3", "CAN_H"],
    ["J1:4", "J2:4", "CAN_L"],
    ["J2:5", "S1", "SHLD"],
]


def _csv(path: Path, rows: list[list[str]]) -> Path:
    path.write_text("\n".join(",".join(r) for r in rows) + "\n", encoding="utf-8")
    return path


def _ods(path: Path, rows: list[list[str]]) -> Path:
    sheet = Sheet("Sheet1", tuple(tuple(Cell(v) for v in r) for r in rows))
    path.write_bytes(write_ods(Workbook("ICD (EXAMPLE)", (sheet,))))
    return path


@pytest.fixture
def bench(window: MainWindow, tmp_path: Path) -> Path:
    """The bench lead, copied and open in the window."""
    folder = tmp_path / "harness"
    folder.mkdir()
    yml = folder / "bench.yml"
    shutil.copy(BENCH, yml)
    meta = BENCH.with_name("bench.meta.yaml")
    if meta.exists():
        shutil.copy(meta, folder / meta.name)
    assert window.open_file(yml)
    return yml


def _text(label_text: str) -> str:
    """A label text without the zero-width spaces that let a long path break."""
    return label_text.replace("\u200b", "")


def _files(folder: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in folder.iterdir() if p.is_file()}


def test_the_design_menu_has_the_entry_after_check(window: MainWindow, bench: Path) -> None:
    design = next(m for m in window.menuBar().actions() if m.text() == S.MENU_DESIGN)
    menu = design.menu()
    keys = [a.objectName() for a in menu.actions() if not a.isSeparator()]  # type: ignore[union-attr]
    assert keys == [
        "action_check",
        "action_check_icd",
        "action_config",
        "action_types",
        "action_standards",
        "action_requirements",
        "action_project_parts",
        "action_change_register",
    ]
    act = window.actions_["check_icd"]
    assert act.text() == "Check against ICD…"
    assert act.isEnabled()
    window.new_file("EM")
    assert not act.isEnabled()  # an empty harness has nothing to compare


def test_a_matching_ods_icd_gives_the_report_of_the_command(
    window: MainWindow, bench: Path, tmp_path: Path
) -> None:
    icd = _ods(tmp_path / "icd.ods", BENCH_ICD)
    dialog = window.check_icd(icd)
    assert isinstance(dialog, IcdDialog) and dialog.isVisible()
    assert window.dialogs["check_icd"] is dialog
    assert dialog.result is not None and dialog.result.ok
    assert dialog.tree.topLevelItemCount() == 0
    assert "matches the ICD: 4 connections" in dialog.summary.text()
    assert str(icd) in _text(dialog.file_line.text())
    # Copy gives the text of `verify --against` on the same files
    expected = verify(load_harness(bench), icd).to_text()
    assert dialog.copy() == expected
    assert QApplication.clipboard().text() == expected


def test_differences_are_listed_and_show_selects_their_wires(
    window: MainWindow, bench: Path, tmp_path: Path
) -> None:
    rows = [r[:] for r in BENCH_ICD]
    rows[3][1], rows[4][1] = "J2:4", "J2:3"  # CAN_H and CAN_L crossed in the ICD
    icd = _csv(tmp_path / "icd.csv", rows)
    dialog = window.check_icd(icd)
    assert dialog is not None and dialog.result is not None and not dialog.result.ok
    kinds = [dialog.tree.topLevelItem(i).text(0) for i in range(dialog.tree.topLevelItemCount())]
    assert "crossed" in kinds
    assert "difference" in dialog.summary.text() and "crossed" in dialog.summary.text()
    item = dialog.tree.topLevelItem(kinds.index("crossed"))
    assert item.text(1) == "row 4, row 5"
    assert not dialog.show_button.isEnabled()  # nothing selected
    dialog.tree.setCurrentItem(item)
    assert dialog.show_button.isEnabled()
    assert dialog.note.text() == dialog.result.findings[kinds.index("crossed")].message
    ids = dialog.show_selected()
    assert ids and all(i.startswith("wire:") for i in ids)
    assert window.store.selection == ids


def test_the_check_uses_the_unsaved_harness_and_writes_nothing(
    window: MainWindow, bench: Path, tmp_path: Path
) -> None:
    icd = _csv(tmp_path / "icd.csv", BENCH_ICD)
    before = _files(bench.parent)
    dialog = window.check_icd(icd)
    assert dialog is not None and dialog.result is not None and dialog.result.ok
    # remove the wire J1:1 - J2:1 without saving: the check sees the change
    window.store.select(["wire:W1:1"])
    assert window.delete_selection()
    assert dialog.stale and not dialog.tree.isEnabled() and not dialog.copy_button.isEnabled()
    assert dialog.copy() == ""
    result = dialog.run()  # Check again: the same ICD
    assert result is not None and not dialog.stale
    assert [f.kind for f in result.findings] == ["missing"]
    assert dialog.copy_button.isEnabled()
    item = dialog.tree.topLevelItem(0)
    dialog.tree.setCurrentItem(item)
    assert not dialog.show_button.isEnabled()  # a missing connection has no wire to show
    assert dialog.note.text() == f"{result.findings[0].message} {S.ICD_NO_WIRES}"
    # nothing written next to the harness, no path in the settings of the Workbench
    assert _files(bench.parent) == before
    assert recent.SETTINGS_FILE is not None
    settings = recent.SETTINGS_FILE
    assert not settings.exists() or "icd" not in settings.read_text(encoding="utf-8")


def test_the_file_dialog_offers_ods_and_cancel_does_nothing(
    window: MainWindow, bench: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[tuple[object, ...]] = []

    def cancel(*args: object, **_kwargs: object) -> tuple[str, str]:
        asked.append(args)
        return "", ""

    monkeypatch.setattr(QFileDialog, "getOpenFileName", cancel)
    window.actions_["check_icd"].trigger()
    assert len(asked) == 1
    _parent, title, start, filters = asked[0]
    assert title == S.ICD_CHOOSE
    assert start == str(bench.parent)  # the folder of the harness, not a remembered path
    first = str(filters).split(";;")[0]
    for suffix in ("*.csv", "*.tsv", "*.xlsx", "*.ods", "*.net"):
        assert suffix in first
    assert "check_icd" not in window.dialogs


def test_choose_icd_in_the_window_checks_the_new_file(
    window: MainWindow, bench: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    good = _csv(tmp_path / "good.csv", BENCH_ICD)
    other = _csv(tmp_path / "other.tsv", [["From", "To"], ["J1:1", "J2:2"]])
    other.write_text("From\tTo\nJ1:1\tJ2:2\n", encoding="utf-8")
    dialog = window.check_icd(good)
    assert dialog is not None
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (str(other), ""))
    dialog.choose_button.click()
    assert dialog.icd == other and str(other) in _text(dialog.file_line.text())
    assert dialog.result is not None and not dialog.result.ok


def test_an_icd_that_cannot_be_read_says_why(
    window: MainWindow, bench: Path, tmp_path: Path
) -> None:
    bad = _csv(tmp_path / "bad.csv", [["From", "To"], ["J1", "J2:1"]])
    dialog = window.check_icd(bad)
    assert dialog is not None and dialog.result is None
    assert _text(dialog.summary.text()).startswith("The ICD check cannot run:")
    assert "row 2" in _text(dialog.summary.text())
    assert not dialog.copy_button.isEnabled() and dialog.tree.topLevelItemCount() == 0
    assert dialog.run_button.isEnabled()  # fix the file, then Check again
    missing = window.check_icd(tmp_path / "gone.csv")
    assert missing is dialog and "There is no ICD file" in _text(dialog.summary.text())


def test_the_signal_map_of_the_config_renames_the_icd(
    window: MainWindow, bench: Path, tmp_path: Path
) -> None:
    config = tmp_path / "config"
    assert cli.main(["config", str(config)]) == 0
    naming = config / "naming.json"
    data = json.loads(naming.read_text(encoding="utf-8"))
    naming.write_text(
        json.dumps({**data, "placeholder": False, "signal_map": {"EXAMPLE_CANH": "CAN_H"}}),
        encoding="utf-8",
    )
    window.set_config_dir(config)
    rows = [r[:] for r in BENCH_ICD]
    rows[3][2] = "EXAMPLE_CANH"
    dialog = window.check_icd(_csv(tmp_path / "icd.csv", rows))
    assert dialog is not None and dialog.result is not None and dialog.result.ok
    assert dialog.renamed.isVisibleTo(dialog)
    assert "row 4: signal EXAMPLE_CANH -> CAN_H" in _text(dialog.renamed.text())
    assert str(config) in _text(dialog.config_line.text())


def test_help_and_guide_describe_the_icd_check_and_library_drift() -> None:
    guide = (ROOT / "docs" / "GETTING_STARTED.md").read_text(encoding="utf-8")  # also F1
    for words in ("Check against ICD…", ".ods", ".net", "library-drift", "Update from library"):
        assert words in guide, words
    part_a = guide.split("## Part B", 1)[0]
    assert "### Check against the ICD\n" in part_a
    assert "**Design > Check against ICD…**" in part_a
    assert "### Keep connectors in step with the library\n" in part_a
    assert "`library-drift`" in part_a and "**Update from library**" in part_a
