# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R45 in the Workbench: File > Import > Harness from the tool format with several files, and
the question about lengths without a unit.

Task: bring a project of tool harnesses into HDS. Likely errors: skipping the notes of file 7
of 20, or taking lengths in millimetres as metres (a BOM that orders 1000 times the wire). So
the unit is asked before a file is written, Cancel is the default, and one summary shows every
file with its notes or its problem."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml
from PySide6.QtWidgets import QFileDialog, QMessageBox

from hds.gui import strings as S
from hds.gui import tool_import_gui
from hds.gui.main_window import MainWindow

AIT = Path(__file__).resolve().parents[1] / "fixtures" / "tool_format" / "ait"
SAT = "EXAMPLE_SAT_RW-D01-P02-H101.yaml"
TH1 = "EXAMPLE_TH1-VRW_StandAlone.yaml"
HTV = "EXAMPLE_HTV32-inside.yaml"

Shown = list[tuple[str, str, str, str]]  # title, text, second text, details


def _answer(monkeypatch: pytest.MonkeyPatch, labels: dict[str, str]) -> Shown:
    """Each message box is recorded and answered with the button `labels[title]` (closed
    without a button when its title is not there)."""
    shown: Shown = []

    def answer(box: QMessageBox) -> int:
        shown.append((box.windowTitle(), box.text(), box.informativeText(), box.detailedText()))
        for b in box.buttons():
            if b.text() == labels.get(box.windowTitle()):
                b.click()
        return 0

    monkeypatch.setattr(QMessageBox, "exec", answer)
    return shown


def _no_unsaved_question(window: MainWindow) -> None:
    def refuse() -> str:
        raise AssertionError("many files do not touch the open harness")

    window.ask_unsaved = refuse  # type: ignore[method-assign]


def _cable(path: Path, name: str) -> dict[str, object]:
    return dict(yaml.safe_load(path.read_text(encoding="utf-8"))["cables"][name])


def test_the_length_question_names_the_cables_and_cancel_is_the_default(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    boxes: list[QMessageBox] = []

    def look(box: QMessageBox) -> int:
        boxes.append(box)
        return 0

    monkeypatch.setattr(QMessageBox, "exec", look)
    bare = [("a.yaml", "W1", "100.0"), ("a.yaml", "W2", "0.4")]
    assert tool_import_gui.ask_length_unit(window, bare) is None  # closed: no unit guessed
    box = boxes[-1]
    assert box.windowTitle() == S.LENGTH_UNIT_TITLE
    assert box.text() == S.LENGTH_UNIT_TEXT.format(n=2, name="a.yaml")
    assert box.informativeText().startswith("• W1: 100.0\n• W2: 0.4\n\n")
    labels = [b.text() for b in box.buttons()]
    assert S.LENGTH_IN_MM in labels and S.LENGTH_IN_M in labels
    assert box.defaultButton() is box.escapeButton()
    assert box.defaultButton() is box.button(QMessageBox.StandardButton.Cancel)
    # several files: the lines name the file
    tool_import_gui.ask_length_unit(window, [*bare, ("b.yaml", "W9", "2")])
    assert boxes[-1].text() == S.LENGTH_UNIT_TEXT_FILES.format(n=3, files=2)
    assert "• b.yaml: W9: 2" in boxes[-1].informativeText()
    for label, unit in ((S.LENGTH_IN_MM, "mm"), (S.LENGTH_IN_M, "m")):
        _answer(monkeypatch, {S.LENGTH_UNIT_TITLE: label})
        assert tool_import_gui.ask_length_unit(window, bare) == unit


def test_several_files_import_into_a_folder_with_one_summary(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    shutil.copytree(AIT, tmp_path / "ait")
    ait = tmp_path / "ait"
    broken = ait / "EXAMPLE_broken.yaml"
    broken.write_text("connectors:\n  X1: {<<: *nowhere}\n", encoding="utf-8")
    out = tmp_path / "out"
    chosen = [str(ait / n) for n in (HTV, SAT, TH1, broken.name)]
    asked: list[str] = []

    def files(_parent: object, title: str, *_a: object) -> tuple[list[str], str]:
        asked.append(title)
        return chosen, ""

    def folder(_parent: object, title: str, start: str, *_a: object) -> str:
        asked.append(title)
        assert start == str(ait)
        return str(out)

    monkeypatch.setattr(QFileDialog, "getOpenFileNames", files)
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", folder)
    _no_unsaved_question(window)
    shown = _answer(
        monkeypatch,
        {
            S.TEMPLATES_MISSING_TITLE: S.IMPORT_WITHOUT_TEMPLATES,  # only the broken file
            S.BY_POSITION_TITLE: S.LEAVE_OUT,
            S.LENGTH_UNIT_TITLE: S.LENGTH_IN_MM,
        },
    )
    window.store.apply("signal", lambda d: d.add_connector("J1", "1-2"))  # open work stays
    before = window.store.doc.to_yaml()
    assert tool_import_gui.import_harness(window)
    assert asked == [S.IMPORT_TOOL_TITLE, S.IMPORT_MANY_FOLDER]
    # asked once each, before anything is written; then one summary
    assert [t for t, *_ in shown] == [
        S.TEMPLATES_MISSING_TITLE,
        S.BY_POSITION_TITLE,
        S.LENGTH_UNIT_TITLE,
        S.IMPORT_MANY_TITLE,
    ]
    assert shown[0][1] == S.TEMPLATES_MISSING_FILES_TEXT.format(files=1, n=1)
    assert shown[2][1] == S.LENGTH_UNIT_TEXT.format(n=len(_bare_cables(ait / SAT)), name=SAT)
    title, text, lines, details = shown[-1]
    assert text == S.IMPORT_MANY_TEXT.format(done=4, n=4, folder=out)  # stand-in for broken
    for name in (HTV, SAT, TH1, broken.name):
        assert f"• {name} → {Path(name).stem}.yml: " in lines
        assert f"{name}\n• " in details  # every file's notes in one place
    assert "nowhere" in details.split(broken.name)[1]  # its part without template, in the notes
    sat = _cable(out / f"{Path(SAT).stem}.yml", "Shielded and twisted 2 wire")
    assert (sat["length"], sat["length_unit"]) == (100, "mm")
    assert window.store.doc.to_yaml() == before  # the open harness is not changed
    assert window.statusBar().currentMessage() == S.IMPORT_MANY_DONE.format(done=4, n=4, folder=out)


def _bare_cables(path: Path) -> list[str]:
    cables = yaml.safe_load(path.read_text(encoding="utf-8").split("connections:")[0])["cables"]
    return [n for n, c in cables.items() if c.get("length")]


def test_a_file_that_fails_does_not_stop_the_others(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    shutil.copytree(AIT, tmp_path / "ait")
    ait = tmp_path / "ait"
    bad = ait / "EXAMPLE_bad.yaml"
    bad.write_text("connectors: [\n", encoding="utf-8")  # no YAML
    shown = _answer(monkeypatch, {S.LENGTH_UNIT_TITLE: S.LENGTH_IN_M})
    out = tmp_path / "out"
    results = tool_import_gui.import_many(window, [ait / HTV, bad], out)
    assert results is not None and [r.ok for r in results] == [True, False]
    title, text, lines, details = shown[-1]
    assert title == S.IMPORT_MANY_TITLE
    assert text == S.IMPORT_MANY_FAILED.format(done=1, n=2, folder=out, failed=1)
    assert f"• {bad.name}: not imported. " in lines
    assert (out / f"{Path(HTV).stem}.yml").is_file() and not (out / "EXAMPLE_bad.yml").exists()


def test_files_in_the_folder_are_replaced_only_when_the_person_says_so(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    out = tmp_path / "out"
    files = [AIT / HTV, AIT / TH1]  # no length without a unit, no question
    shown = _answer(monkeypatch, {})
    assert tool_import_gui.import_many(window, files, out)
    assert [t for t, *_ in shown] == [S.IMPORT_MANY_TITLE]
    target = out / f"{Path(HTV).stem}.yml"
    target.write_text("# edited by hand\n", encoding="utf-8")
    shown.clear()
    assert tool_import_gui.import_many(window, files, out) is None  # closed: Cancel
    assert shown[0][:2] == (
        S.IMPORT_MANY_REPLACE_TITLE,
        S.IMPORT_MANY_REPLACE.format(n=2, folder=out),
    )
    assert target.read_text(encoding="utf-8") == "# edited by hand\n"
    assert window.statusBar().currentMessage() == S.IMPORT_MANY_CANCELLED
    shown = _answer(monkeypatch, {S.IMPORT_MANY_REPLACE_TITLE: S.REPLACE})
    assert tool_import_gui.import_many(window, files, out)
    assert target.read_text(encoding="utf-8").startswith("# Imported from")
    assert (out / f"{target.name}.bak").read_text(encoding="utf-8") == "# edited by hand\n"


def test_templates_not_found_for_several_files_are_asked_once(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    alone = tmp_path / "alone"
    alone.mkdir()
    for name in (HTV, TH1):
        shutil.copy(AIT / name, alone / name)
    templates = AIT / "templates" / "EXAMPLE_parts.yaml"

    def files(*_a: object) -> tuple[list[str], str]:
        return [str(templates)], ""

    monkeypatch.setattr(QFileDialog, "getOpenFileNames", files)
    shown = _answer(monkeypatch, {S.TEMPLATES_MISSING_TITLE: S.CHOOSE_TEMPLATES})
    results = tool_import_gui.import_many(window, [alone], tmp_path / "out")
    assert results is not None and all(r.ok for r in results)
    assert [t for t, *_ in shown] == [S.TEMPLATES_MISSING_TITLE, S.IMPORT_MANY_TITLE]
    assert shown[0][1].startswith("2 of the files use ")
    assert all(r.templates == [templates] for r in results)
    assert tool_import_gui.remembered_templates() == [str(templates)]
    # Cancel imports nothing
    shown = _answer(monkeypatch, {})
    monkeypatch.setattr(tool_import_gui, "remembered_templates", lambda: [])
    assert tool_import_gui.import_many(window, [alone], tmp_path / "out2") is None
    assert not (tmp_path / "out2").exists()
