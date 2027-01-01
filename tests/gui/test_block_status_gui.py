# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Connect the dots in the Workbench (roadmap R26): the System tab diagram shows the status of
each planned interface (Show: Plan, All models or one model) with the open harness highlighted;
New harness… makes a harness with only its end connectors and opens it, not saved, in the
Workbench; Implement in open harness adds interfaces to `harness.implements` in one undo step;
the Inspector shows and edits Implements and opens the diagram at those interfaces. The devices
and values are EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QFileDialog

from hds.block_harness import EndChoice
from hds.block_outputs import DONE, NOT_NEEDED, OPEN
from hds.blocks import FILE_NAME
from hds.gui.block_editor import BlockEditor
from hds.gui.block_editor_base import ALL
from hds.gui.block_harness_commands import LinkHarnessDialog
from hds.gui.main_window import MainWindow

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "tests" / "fixtures" / "project"

PLAN = """\
format: 1
title: Tie test (EXAMPLE)
blocks:
  OBC: {type: flight, models: [FM, EM]}
  PCDU: {type: flight, models: [FM, EM]}
  Payload: {type: flight, models: [FM]}
  EGSE: {type: egse}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}
- {id: IF-2, from: OBC, to: PCDU, name: CAN bus, type: data}
- {id: IF-3, from: OBC, to: Payload, name: RS422 data, type: data}
- {id: IF-4, from: Payload, to: PCDU, name: 28V power, type: power}
- {id: IF-5, from: EGSE, to: OBC, name: Test UART, type: data}
- {id: IF-6, from: OBC, to: Payload, name: RS422 data redundant, type: data}
"""


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    for name, head in (
        ("W001", "harness: {kind: FM}"),
        ("W003", "harness: {kind: FM, implements: [IF-3, IF-4]}"),
        ("W004", "harness: {kind: EM}"),
    ):
        meta = folder / f"{name}.meta.yaml"
        meta.write_text(head + "\n" + meta.read_text(encoding="utf-8"), "utf-8")
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    return folder


def _diagram(window: MainWindow) -> BlockEditor:
    blocks = window.show_block_diagram()
    assert blocks is not None and blocks is window.system.editor
    QApplication.processEvents()
    return blocks


def test_the_diagram_shows_the_status_with_the_open_harness_highlighted(
    window: MainWindow, project: Path
) -> None:
    assert window.open_file(project / "W003.yml")
    blocks = _diagram(window)
    assert blocks.model() == ALL  # the folder has harnesses: the status of all models
    assert blocks.open_harness == "W003.yml"
    status = blocks.status
    assert status is not None
    assert status["IF-3"].state == DONE and status["IF-3"].highlight
    assert status["IF-1"].state == OPEN and not status["IF-1"].highlight
    assert "Open harness: W003.yml" in blocks.counts.text()
    # the canvas draws what blocks export draws with the status
    texts = [it.text for it in blocks.canvas.items_of("interface:IF-3") if hasattr(it, "text")]
    assert texts == ["RS422 data: W003", "J7", "J1"]  # the box connectors at the ends (R30)
    # one model; the plan
    blocks.show_model.setCurrentIndex(blocks.show_model.findData("EM"))
    blocks.refresh_status()
    assert blocks.status is not None and blocks.status["IF-3"].state == NOT_NEEDED
    blocks.show_model.setCurrentIndex(blocks.show_model.findData(None))
    blocks.refresh_status()
    assert blocks.status is None and blocks.verification is None
    # the Properties of a block and of an interface say the state
    blocks.show_model.setCurrentIndex(blocks.show_model.findData(ALL))
    blocks.refresh_status()
    blocks.canvas.select(["interface:IF-1"])
    assert blocks.properties.if_status.text() == "FM: W001 (OBC J5 - PCDU J1)\nEM: not built yet"
    blocks.canvas.select(["block:Payload"])
    assert "IF-3 OBC: RS422 data (data) · FM: W003" in blocks.properties.block_links.text()


def test_new_harness_opens_a_harness_with_its_end_connectors(
    window: MainWindow, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert window.open_file(project / "W001.yml")
    blocks = _diagram(window)
    blocks.canvas.select(["interface:IF-2"])
    assert blocks.actions_["new_harness"].isEnabled()
    asked: list[list[str]] = []

    def answer(
        ids: list[str], kinds: list[str], ends: list[EndChoice]
    ) -> tuple[str | None, list[EndChoice]]:
        asked.append(kinds)
        return "EM", ends

    monkeypatch.setattr(blocks, "ask_new_harness", answer)
    assert blocks.actions_["new_harness"].shortcut().toString() == "Ctrl+Shift+H"
    blocks.actions_["new_harness"].trigger()
    assert asked == [["FM", "EM"]]  # the models that OBC and PCDU both have
    doc = window.store.doc
    assert window.store.path is None and not window.store.is_saved
    assert list(doc.connectors) == ["OBC", "PCDU"] and doc.cables == {}
    assert doc.meta.harness.kind == "EM" and doc.meta.harness.implements == ("IF-2",)
    assert window.new_folder == project.resolve()
    # Save asks for the name in the folder of the project
    starts: list[str] = []

    def save_name(_parent: object, _title: str, start: str, _filter: str) -> tuple[str, str]:
        starts.append(start)
        return str(project / "W010.yml"), ""

    monkeypatch.setattr(QFileDialog, "getSaveFileName", save_name)
    assert window.save_as()
    assert Path(starts[0]).parent == project.resolve()
    assert window.new_folder is None
    # the diagram reads the harnesses again: IF-2 has its EM harness, highlighted
    QApplication.processEvents()
    assert blocks.open_harness == "W010.yml"
    assert blocks.status is not None and blocks.status["IF-2"].highlight
    assert blocks.status["IF-2"].text == "FM W001; EM W010 (no wire yet)"  # HF5-02
    # Undo of the new harness is the empty harness; nothing selected: a message
    blocks.canvas.select([])
    assert not blocks.actions_["new_harness"].isEnabled()
    assert blocks.new_harness() is None


def test_implement_in_open_harness_is_one_undo_step(window: MainWindow, project: Path) -> None:
    blocks = BlockEditor(project, lock_files=False)
    blocks.load()
    blocks.implement_requested.connect(window.implement_interfaces)
    blocks.canvas.select(["interface:IF-2"])
    assert blocks.implement() == ["IF-2"]
    assert "Open or start a harness" in window.statusBar().currentMessage()
    assert window.open_file(project / "W001.yml")
    assert window.implement_interfaces(["IF-1", "IF-2"])
    assert window.store.doc.meta.harness.implements == ("IF-1", "IF-2")
    assert not window.implement_interfaces(["IF-2"])  # nothing new
    window.store.undo_stack.undo()
    assert window.store.doc.meta.harness.implements == ()
    blocks.close()


def test_the_inspector_shows_and_edits_implements(window: MainWindow, project: Path) -> None:
    assert window.open_file(project / "W003.yml")
    window.store.select([])
    QApplication.processEvents()
    ins = window.inspector
    editor = ins.editors["harness_implements"]
    assert editor.text() == "IF-3, IF-4"  # type: ignore[union-attr]
    assert ins.implements_lines() == (
        "IF-3: OBC ↔ Payload, RS422 data\nIF-4: Payload ↔ PCDU, 28V power"
    )
    assert ins.set_value("harness_implements", "IF-3 IF-9")
    assert window.store.doc.meta.harness.implements == ("IF-3", "IF-9")
    assert "IF-9: not in the block diagram" in ins.implements_lines()
    assert not ins.set_value("harness_implements", "IF-3, IF-3")  # refused: twice
    assert window.store.doc.meta.harness.implements == ("IF-3", "IF-9")
    assert ins.set_value("harness_implements", "")
    assert window.store.doc.meta.harness.implements == ()
    assert ins.implements_lines() == "The harness implements no interface of the block diagram."
    window.store.undo_stack.undo()
    # Show in block diagram: the diagram with those interfaces selected
    assert ins.diagram_button is not None and ins.diagram_button.isEnabled()
    ins.diagram_button.click()
    QApplication.processEvents()
    blocks = window.system.editor  # on the System tab of the main window, no second window
    assert blocks is not None and window.diagram_editor() is blocks
    assert blocks.canvas.selected == ["interface:IF-3"]  # IF-9 is not in the diagram


def test_an_edit_of_the_harness_reads_the_block_diagram_only_when_it_changed(
    window: MainWindow, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-54: the inspector shows the interfaces of `harness.implements` on each edit of
    the harness; the block diagram file is read again only when it changed (each edit read and
    parsed it twice: 25-35 ms for a diagram of 80 blocks, more with an antivirus)."""
    import os

    from hds.gui import project_commands

    reads: list[Path] = []
    real = project_commands.load_blocks

    def counted(path: Path, *args: object, **kwargs: object) -> object:
        reads.append(Path(path))
        return real(path, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(project_commands, "load_blocks", counted)
    assert window.open_file(project / "W003.yml")
    window.store.select([])
    QApplication.processEvents()
    ins = window.inspector
    assert ins.implements_lines().startswith("IF-3: OBC ↔ Payload")
    reads.clear()
    for text in ("IF-3", "IF-3, IF-4", "IF-4"):
        assert ins.set_value("harness_implements", text)
        QApplication.processEvents()
    assert reads == []  # the file did not change
    assert ins.implements_lines() == "IF-4: Payload ↔ PCDU, 28V power"
    path = project / FILE_NAME
    text = path.read_text(encoding="utf-8")
    assert "28V power" in text
    path.write_text(text.replace("28V power", "28V main power"), encoding="utf-8")
    later = path.stat().st_mtime_ns + 1_000_000_000  # a new time, also on a coarse file system
    os.utime(path, ns=(later, later))
    assert ins.implements_lines() == "IF-4: Payload ↔ PCDU, 28V main power"
    assert len(reads) == 1
    path.unlink()
    assert "has no block diagram" in ins.implements_lines()


def test_the_inspector_without_a_diagram(window: MainWindow, project: Path) -> None:
    (project / FILE_NAME).unlink()
    assert window.open_file(project / "W003.yml")
    window.store.select([])
    QApplication.processEvents()
    assert "has no block diagram" in window.inspector.implements_lines()
    assert window.inspector.diagram_button is not None
    assert not window.inspector.diagram_button.isEnabled()


def test_the_dialog_of_new_harness(qtbot: object) -> None:
    ends = [
        EndChoice("OBC", "OBC", ("J101",), (("J1", "Interdeck"), ("J101", "UART1"))),
        EndChoice("Payload"),
    ]
    dialog = LinkHarnessDialog(["IF-1"], ["FM", "EM"], "EM", ends)
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    assert dialog.kind() == "EM"
    ticks = dialog.ticks["OBC"]
    assert not ticks["J1"].isChecked() and ticks["J101"].isChecked()
    ticks["J1"].setChecked(True)
    ticks["J101"].setChecked(False)
    assert dialog.ends() == [
        EndChoice("OBC", "OBC", ("J1",), ends[0].options),
        EndChoice("Payload"),
    ]
    dialog.kind_box.setCurrentIndex(dialog.kind_box.count() - 1)
    assert dialog.kind() is None  # not set
    from hds.gui.a11y import unnamed

    assert not unnamed(dialog)


def test_the_head_shows_the_tests_written_of_the_plans(window: MainWindow, project: Path) -> None:
    """Roadmap R49: the head of the System tab gives the total of the written test results of
    the plans of the folder, and follows a plan that the person filled in elsewhere."""
    from hds.adapter import load_harness
    from hds.ods import write_plan

    assert window.open_file(project / "W003.yml")
    blocks = _diagram(window)
    harnesses = sorted(p.name for p in project.glob("*.yml"))
    # the head says it short, the tooltip whole with the plans not counted (VIS8-01, VIS10-19)
    assert "tests: none counted" in blocks.counts.text()
    assert f"Test results: none counted ({len(harnesses)} not exported)" in blocks.counts.toolTip()
    write_plan(load_harness(project / "W003.yml"), project / "W003.ods")
    assert blocks.harnesses_on_disk_changed()  # a plan saved outside counts as a change
    window.system.refresh()
    text = blocks.counts.toolTip()
    assert "Test results: 0 of " in text and f"({len(harnesses) - 1} not exported)" in text
    head = blocks.counts.text()
    assert "test rows filled in 0 of " in head and "not exported" not in head
    assert "counted, not judged" in blocks.counts.toolTip()  # HF3-06


def test_the_head_counts_by_the_team_words_and_follows_plan_json(
    window: MainWindow, project: Path
) -> None:
    """R143: with plan.json result_words the head counts passed, failed and not written; a
    change of plan.json (Config window or an editor) is followed at the next refresh."""
    import json

    from hds.adapter import load_harness
    from hds.ods import write_plan

    assert window.open_file(project / "W003.yml")
    blocks = _diagram(window)
    write_plan(load_harness(project / "W003.yml"), project / "W003.ods")
    window.system.refresh()
    assert "Test results: 0 of " in blocks.counts.toolTip()
    config = project / "config"
    config.mkdir()
    words = {"passed": ["PASS"], "failed": ["FAIL"]}
    plan = config / "plan.json"
    plan.write_text(json.dumps({"placeholder": False, "result_words": words}), "utf-8")
    assert blocks.harnesses_on_disk_changed()
    window.system.refresh()
    text = blocks.counts.toolTip()
    assert "Test results: 0 passed, 0 failed, " in text and " not written of " in text
    assert "tests passed 0 of " in blocks.counts.text()  # short, number last (VIS10-19)
    assert "result_words" in blocks.counts.toolTip()
    plan.write_text(json.dumps({"placeholder": False}), "utf-8")
    window.system.refresh()
    assert "Test results: 0 of " in blocks.counts.toolTip()  # without the words: nothing judged


def test_the_head_counts_the_plans_in_the_folder_of_the_last_export(
    window: MainWindow, project: Path
) -> None:
    """HF3-19: a plan exported into out/ counts on the System tab as in drc --project."""
    from hds.adapter import load_harness
    from hds.export import export_harness

    assert window.open_file(project / "W003.yml")
    blocks = _diagram(window)
    export_harness(project / "W003.yml", project / "out", view=load_harness(project / "W003.yml"))
    window.system.refresh()
    text = blocks.counts.toolTip()
    assert "Test results: 0 of " in text and "in 1 of " in text and "plans in out/" in text


def test_the_dialog_of_new_harness_is_wide_enough(qtbot: object) -> None:
    """VIS2-02: New harness… opened 245 px wide: its word-wrapped texts were cut and Create lay
    outside the window. Now it is at least 60 characters wide, every text shows whole, and many
    connectors scroll inside the window instead of growing it past the screen."""
    from PySide6.QtWidgets import QDialogButtonBox, QLabel

    from hds.gui.block_harness_commands import NEW_HARNESS_CHARS

    options = tuple((f"J{n}", f"Interface {n}") for n in range(1, 4))
    ends = [EndChoice("PCDU", "PCDU", (), options), EndChoice("OBC")]
    dialog = LinkHarnessDialog(["IF-1"], ["FM"], "FM", ends)
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    dialog.show()
    QApplication.processEvents()
    chars = dialog.fontMetrics().averageCharWidth()
    assert dialog.width() >= chars * NEW_HARNESS_CHARS
    for label in dialog.findChildren(QLabel):
        if label.wordWrap() and label.isVisible():
            assert label.height() >= label.heightForWidth(label.width()), label.text()
    buttons = dialog.findChild(QDialogButtonBox)
    assert buttons is not None
    for button in buttons.buttons():
        corner = button.mapTo(dialog, button.rect().bottomRight())
        assert dialog.rect().contains(corner)
    many = tuple((f"J{n}", f"Interface {n}") for n in range(1, 120))
    big = LinkHarnessDialog(["IF-1"], ["FM"], "FM", [EndChoice("PCDU", "PCDU", (), many)])
    qtbot.addWidget(big)  # type: ignore[attr-defined]
    big.show()
    QApplication.processEvents()
    screen = big.screen()
    assert screen is not None and big.height() <= screen.availableGeometry().height()
    assert big.ends_area.verticalScrollBar().maximum() > 0


def test_exported_pictures_have_no_halo_of_the_open_harness(
    window: MainWindow, project: Path, tmp_path: Path
) -> None:
    """VIS2-05: Export picture… and Copy as picture drew the yellow halo of the harness that
    happened to be open in the Workbench; reviewers read it as flagged. The picture is now the
    one of `blocks export` with the same status: the canvas keeps the halo."""
    from hds.block_outputs import HALO

    assert window.open_file(project / "W003.yml")
    blocks = _diagram(window)
    assert blocks.status is not None and blocks.status["IF-3"].highlight  # on the canvas
    shown = blocks.picture_status()
    assert shown is not None and not any(st.highlight for st in shown.values())
    assert shown["IF-3"].state == DONE  # the status itself stays
    out = blocks.export_picture(tmp_path / "picture.svg")
    assert out is not None
    assert HALO[0] not in out.read_text(encoding="utf-8").lower()
    assert blocks.status["IF-3"].highlight


def test_the_head_keeps_the_title_and_the_highlight_button_short(
    window: MainWindow, project: Path
) -> None:
    """VIS2-03, VIS2-04: with a highlight on, the Highlight button kept its long text and
    pushed New harness off the toolbar, and the state line squeezed the title to nothing."""
    from hds.gui import strings as S
    from hds.gui.block_editor_base import TITLE_CHARS
    from hds.gui.block_highlight import NOT_BUILT, Highlight

    assert window.open_file(project / "W003.yml")
    blocks = _diagram(window)
    window.resize(1000, 700)
    blocks.set_highlight(Highlight(NOT_BUILT))
    QApplication.processEvents()
    assert blocks.highlight_button.text() == S.BLK_HL and blocks.highlight_button.isChecked()
    assert blocks.highlight_text() in blocks.counts.text()  # the head says what it shows
    chars = blocks.title.fontMetrics().averageCharWidth()
    assert blocks.title.width() >= chars * TITLE_CHARS
    assert blocks.counts.text() in blocks.counts.toolTip()  # the state whole in the tooltip
