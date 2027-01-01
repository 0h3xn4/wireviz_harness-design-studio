# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The findings of the first-time user walk (R189, WALK-01 to WALK-11, A11Y-100): the first-start
instruction is shown whole, new blocks never cover each other, a link name typed after a refused
link or into the Requirement ID of several items changes nothing, the library chosen in the
Devices window can become that of the project, a config folder next to the harness is named,
the System-tab Check speaks a summary, and small words and outcome lines."""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import make_active  # the conftest of tests/gui (its folder is on sys.path)
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog

from hds.blocks import FILE_NAME, Box, Diagram, load_blocks
from hds.gui import strings as S
from hds.gui import window_base
from hds.gui.block_editor import BlockEditor
from hds.gui.main_window import MainWindow

SMALL = """\
format: 1
title: Small (EXAMPLE)
subsystems:
  Avionics: {x: 0, y: 0, width: 400, height: 200}
blocks:
  OBC: {type: flight, models: [FM], subsystem: Avionics, x: 30, y: 60, width: 150, height: 60}
  PCDU: {type: flight, models: [FM], x: 600, y: 60, width: 150, height: 60}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}
"""

EMPTY = "format: 1\ntitle: New (EXAMPLE)\n"


def _project(tmp_path: Path, text: str = SMALL) -> Path:
    out = tmp_path / "project"
    out.mkdir()
    (out / FILE_NAME).write_text(text, encoding="utf-8")
    return out


def _open(folder: Path, qtbot: object) -> BlockEditor:
    window = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    window.load()
    window.resize(1300, 800)
    window.show()
    QApplication.processEvents()
    return window


def _focus_canvas(window: BlockEditor, qtbot: object) -> None:
    make_active(qtbot, window)
    window.canvas.setFocus()
    QApplication.processEvents()


def _boxes(d: Diagram) -> dict[str, Box]:
    return {b.name: b.box for b in d.blocks if b.box is not None}


def _overlap(a: Box, b: Box) -> bool:
    return (
        a.x < b.x + b.width
        and b.x < a.x + a.width
        and a.y < b.y + b.height
        and b.y < a.y + a.height
    )


# ---- R-WALK-01: the first-start instruction is shown whole ----------------------------------
@pytest.mark.parametrize("size", [(1280, 800), (1600, 900), (1024, 700)])
def test_the_first_start_instruction_has_the_height_of_its_text(
    window: MainWindow, size: tuple[int, int]
) -> None:
    window.resize(*size)
    QApplication.processEvents()
    intro = window.start_card.intro
    assert intro.isVisibleTo(window) and intro.text() == S.START_FIRST
    assert intro.height() >= intro.heightForWidth(intro.width())
    # two lines at the width of the card, not one line cut off
    assert intro.height() > intro.fontMetrics().height() * 1.5


# ---- R-WALK-12: Block diagram… does not start in the working folder ---------------------------
def test_the_project_folder_dialog_starts_where_open_starts(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    docs = tmp_path / "Documents"
    docs.mkdir()
    monkeypatch.setattr(window_base, "documents_folder", lambda: docs)
    monkeypatch.chdir(tmp_path)
    seen: list[str] = []

    def chosen(_parent: object, _title: str, start: str) -> str:
        seen.append(start)
        return ""

    monkeypatch.setattr(QFileDialog, "getExistingDirectory", chosen)
    assert window.ask_project_folder() is None
    assert seen == [str(window.start_folder())]
    assert Path(seen[0]) != Path.cwd()


# ---- R-WALK-02: blocks added by keyboard never cover each other --------------------------------
def test_blocks_added_one_after_another_make_a_row(tmp_path: Path, qtbot: object) -> None:
    folder = _project(tmp_path, EMPTY)
    window = _open(folder, qtbot)
    names = []
    for _ in range(5):
        name = window.add_block(window.first_type())
        assert name is not None
        names.append(name)
    boxes = _boxes(window.diagram)
    assert len(boxes) == 5
    for i, a in enumerate(names):
        for b in names[i + 1 :]:
            assert not _overlap(boxes[a], boxes[b]), (a, b)
    # each next to the one before, to its right, while it is in view: a row
    for a, b in zip(names[:3], names[1:3], strict=False):
        assert boxes[b].x > boxes[a].x and boxes[b].y == boxes[a].y
    view = window.canvas.mapToScene(window.canvas.viewport().rect()).boundingRect()
    assert view.contains(*boxes[names[-1]].centre)  # past the edge: the next row, in view
    # and the same in the file
    on_disk = {b.name: b.box for b in load_blocks(folder / FILE_NAME).blocks}
    assert set(on_disk) == set(names)


def test_a_new_block_takes_no_place_in_a_frame_that_does_not_hold_it(
    tmp_path: Path, qtbot: object
) -> None:
    folder = _project(tmp_path)
    window = _open(folder, qtbot)
    window.canvas.select(["block:PCDU"])
    name = window.add_block(window.first_type())
    assert name is not None
    d = window.diagram
    new = d.block(name)
    assert new is not None and new.box is not None and new.subsystem is None
    frame = d.subsystem("Avionics")
    assert frame is not None and frame.box is not None
    for other in d.blocks:
        if other.name != name and other.box is not None:
            assert not _overlap(new.box, other.box), other.name
    assert not _overlap(new.box, frame.box)
    # next to the block in a frame: in its frame, and the frame holds it
    window.canvas.select(["block:OBC"])
    inner = window.add_block(window.first_type())
    assert inner is not None
    assert window.diagram.block(inner).subsystem == "Avionics"  # type: ignore[union-attr]


# ---- R-WALK-03: a name typed after a refused link makes no block --------------------------------
def test_text_typed_after_a_refused_link_is_not_a_command(tmp_path: Path, qtbot: object) -> None:
    folder = _project(tmp_path)
    window = _open(folder, qtbot)
    window.canvas.select(["block:PCDU"])  # one block only: the link is refused
    _focus_canvas(window, qtbot)
    QTest.keyClick(
        window.canvas,
        Qt.Key.Key_L,
        Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier,
    )
    assert window.last_message == S.BLK_LINK_SELECTED_WHY.format(selected="1 block")
    before = [b.name for b in window.diagram.blocks]
    QTest.keyClicks(window.canvas, "Bench power")
    assert [b.name for b in window.diagram.blocks] == before  # B added no block
    assert window.last_message == S.BLK_TYPED_NOT_LINKED
    assert window.undo_stack.count() == 0
    # another key ends the guard: B adds a block again
    QTest.keyClick(window.canvas, Qt.Key.Key_Escape)
    QTest.keyClick(window.canvas, Qt.Key.Key_B)
    assert len(window.diagram.blocks) == len(before) + 1


def test_enter_in_the_requirement_id_of_several_items_adds_nothing(
    tmp_path: Path, qtbot: object
) -> None:
    folder = _project(tmp_path)
    window = _open(folder, qtbot)
    window.canvas.select(["block:PCDU", "interface:IF-1"])
    page = window.properties.several_page
    page.req_id.setText("28V PL")
    QTest.keyClick(page.req_id, Qt.Key.Key_Return)
    assert window.diagram.block("PCDU").reqs == ()  # type: ignore[union-attr]
    assert window.diagram.interface("IF-1").reqs == ()  # type: ignore[union-attr]
    assert window.last_message == S.MULTI_REQ_ENTER.format(ids="28V PL", n=2)
    assert page.req_id.text() == "28V PL"  # kept, for the button
    page.req_add.click()
    assert window.diagram.block("PCDU").reqs == ("28V PL",)  # type: ignore[union-attr]


# ---- R-WALK-05: the library chosen in Devices becomes that of the project ---------------------
def test_a_library_chosen_in_devices_can_become_that_of_the_project(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, qtbot: object
) -> None:
    project = _project(tmp_path)
    library = project / "library"
    library.mkdir()
    window.show_block_diagram(project)
    assert window.library_project() == project
    devices = window.show_devices()
    asked: list[str] = []

    def answer(text: str) -> bool:
        asked.append(text)
        return True

    monkeypatch.setattr(devices, "ask_use_library", answer)
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *_a: str(library))
    devices.folder.button.click()
    assert devices.folder.folder() == library
    assert len(asked) == 1 and "folder = ../library" in asked[0]
    config = project / "config"
    assert (config / "library.json").is_file()
    from hds.config import library_folder

    assert library_folder(config).resolve() == library.resolve()  # type: ignore[union-attr]
    assert S.USE_LIBRARY_WRITTEN.split("{", 1)[0] in devices.outcome.text()
    assert window.config_dir == config  # the rules use the folder they would find at an open
    # chosen again: the project uses it already, nothing is asked
    devices.folder.button.click()
    assert len(asked) == 1


def test_only_in_this_window_writes_nothing(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _project(tmp_path)
    library = tmp_path / "lib"
    library.mkdir()
    window.show_block_diagram(project)
    lib_window = window.show_library()
    monkeypatch.setattr(lib_window, "ask_use_library", lambda _t: False)
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *_a: str(library))
    lib_window.folder.button.click()
    assert not (project / "config").exists()
    assert S.USE_LIBRARY_NOT_WRITTEN in lib_window.outcome.text()


def test_the_library_device_box_says_where_a_library_comes_from(
    tmp_path: Path, qtbot: object
) -> None:
    folder = _project(tmp_path)
    window = _open(folder, qtbot)
    window.canvas.select(["block:PCDU"])
    props = window.properties
    line = props.library.lineEdit()
    assert line is not None and line.placeholderText() == S.BLK_LIBRARY_NONE
    line.setText("PCDU_X")
    line.editingFinished.emit()
    assert window.diagram.block("PCDU").library == "PCDU_X"  # type: ignore[union-attr]
    assert S.BLK_LIBRARY_NO_LIBRARY.format(name="PCDU_X") in window.last_message


def test_config_asks_for_a_library_folder_that_is_not_there(
    tmp_path: Path, qtbot: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hds.gui.config_dialog import ConfigDialog

    project = tmp_path / "sat"
    (project / "library").mkdir(parents=True)
    config = project / "config"
    d = ConfigDialog(config)
    qtbot.addWidget(d)  # type: ignore[attr-defined]
    d.present()
    d.confirm = lambda *_a: True  # type: ignore[method-assign]
    d.key.setCurrentText("library.folder")
    asked: list[str] = []
    monkeypatch.setattr(d, "ask_library_folder", lambda t: asked.append(t) or "cancel")
    d.value.setText("library")  # the natural guess: relative to the project, not to config
    assert d.set_value() == []
    assert len(asked) == 1 and str((config / "library").resolve()) in asked[0]
    assert not (config / "library.json").exists()
    # Choose… writes the chosen folder relative to the config folder
    monkeypatch.setattr(d, "ask_library_folder", lambda _t: "choose")
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *_a: str(project / "library"))
    assert d.set_value() == [config / "library.json"]
    assert d.value.text() == "../library"
    # a folder that is there is written without a question
    monkeypatch.setattr(d, "ask_library_folder", lambda _t: pytest.fail("asked"))
    d.value.setText("../library")
    d.set_value()


# ---- R-WALK-08: a config folder next to the harness that is not in use is named ---------------
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def test_a_config_folder_written_after_the_open_is_named_with_the_way_to_use_it(
    window: MainWindow, tmp_path: Path
) -> None:
    import shutil

    demo = tmp_path / "demo"
    demo.mkdir()
    yml = demo / "demo.yml"
    shutil.copy(FIXTURES / "bench.yml", yml)
    assert window.open_file(yml)
    assert window.config_dir is None
    assert S.NO_CONFIG_FOLDER in window.config_text()
    assert "next to the harness" not in S.NO_CONFIG_FOLDER.split("(")[0]
    config = demo / "config"
    dialog = window.show_config()
    dialog.confirm = lambda *_a: True  # type: ignore[method-assign]
    dialog.folder.edit.setText(str(config))
    dialog.write_profile()
    assert (config).is_dir()
    assert S.FOLDER_NONE_IN_USE in dialog.outcome.text()
    line = S.CONFIG_NOT_IN_USE.format(folder=config)
    # the status line names the folder by its last two folders (R216 PATHS-07)
    assert S.CONFIG_NOT_IN_USE.format(folder=Path("demo", "config")) in window.config_text()
    check = window.show_check()
    assert line in check.config_line.text()
    dialog.use_folder()
    assert window.config_dir == config
    assert S.CONFIG_NEXT_TO in window.config_text() and "none in use" not in window.config_text()


# ---- R-A11Y-100: the Check of the System tab says a summary, the report is a field ------------
def test_the_check_of_the_system_tab_shows_a_summary_and_the_report_in_a_field(
    tmp_path: Path, qtbot: object
) -> None:
    from PySide6.QtWidgets import QLabel, QPlainTextEdit

    folder = _project(tmp_path)
    window = _open(folder, qtbot)
    dialog = window.show_check()
    text = window.check_text()
    first = text.split("\n", 1)[0]
    assert dialog.summary.text() == first
    report = dialog.text
    assert isinstance(report, QPlainTextEdit) and report.isReadOnly()
    # the field holds the rest of the report: its first line is the summary (VIS10-13)
    rest = text.split("\n", 1)[1].lstrip("\n")
    assert report.toPlainText() == rest and report.focusPolicy() != Qt.FocusPolicy.NoFocus
    # no label of the window holds the report: it is not read as the text of the window
    labels = [w.text() for w in dialog.findChildren(QLabel) if w.isVisibleTo(dialog)]
    assert all(len(t) <= len(first) for t in labels), labels
    # an empty frameless box comes right before the field (A11Y-93 pattern)
    box = dialog.box
    index = box.indexOf(report)
    gap = box.itemAt(index - 1).widget()
    assert gap is not None and gap.objectName() == "report_gap"
    # checked again after a change: both parts follow
    window.canvas.select(["block:PCDU"])
    window.show_check()
    assert dialog.summary.text() == window.check_text().split("\n", 1)[0]


# ---- R-WALK-15: an edit in the Wires table says what it changed -------------------------------
def test_a_cell_edit_of_the_wires_table_says_what_it_changed(window: MainWindow) -> None:
    from hds.yaml_writer import HarnessDoc

    def build(d: HarnessDoc) -> None:
        d.add_connector("W1_J1", "1-4")
        d.add_connector("PL_J2", "1-4")
        d.add_wire(("W1_J1", "1"), ("PL_J2", "1"), cable="W1")
        d.add_wire(("W1_J1", "2"), ("PL_J2", "2"), cable="W1")

    window.store.apply("Set up", build)
    window.tabs.setCurrentWidget(window.wires)
    model = window.wires.model
    row = model.rows_of(("W1", 2))[0]
    assert model.setData(model.index(row, 1), "PL_J2:3")
    assert window.statusBar().currentMessage() == S.WIRE_CELL_DONE.format(
        cable="W1", wire=2, column="To", value="PL_J2:3"
    )
    assert model.setData(model.index(row, 3), "RTN")  # Signal
    assert "Signal is now RTN" in window.statusBar().currentMessage()
    assert model.setData(model.index(row, 3), "")
    assert window.statusBar().currentMessage() == S.WIRE_CELL_CLEARED.format(
        cable="W1", wire=2, column="Signal"
    )


# ---- R-WALK-13: the YAML word note says that 010 becomes 10 --------------------------------------
def test_the_yaml_word_note_does_not_promise_quotes_for_a_number() -> None:
    assert "in quotes, or a number without its leading zeros" in S.QUOTE_TEXT
    assert "with these words in quotes" not in S.QUOTE_TEXT


# ---- R-WALK-14: New harnesses in a folder with no series asks for the first name ---------------
FOUR = """\
format: 1
title: Sat (EXAMPLE)
blocks:
  OBC: {type: flight, models: [FM], x: 0, y: 0, width: 150, height: 60}
  PCDU: {type: flight, models: [FM], x: 300, y: 0, width: 150, height: 60}
  PL: {type: flight, models: [FM], x: 600, y: 0, width: 150, height: 60}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V OBC, type: power}
- {id: IF-2, from: PCDU, to: PL, name: 28 V PL, type: power}
- {id: IF-3, from: OBC, to: PL, name: TM, type: data}
"""


def test_new_harnesses_in_a_new_folder_take_the_series_of_the_first_name(
    tmp_path: Path, qtbot: object
) -> None:
    from hds.gui.block_harness_commands import ManyHarnessDialog

    folder = _project(tmp_path, FOUR)
    blocks = _open(folder, qtbot)
    blocks.read_harnesses()
    dialog = ManyHarnessDialog(
        folder,
        lambda m: blocks.batch_rows_for(None, m),
        blocks.built_text,
        list(blocks.types.offered_kinds()),
        "FM",
    )
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    assert dialog.new_series and dialog.first.isVisibleTo(dialog)
    rows = dialog.rows()
    assert [r.name for r in rows] == ["harness-1", "harness-2", "harness-3"]
    assert [r.label for r in rows][0].startswith("IF-1")  # the link beside its name
    dialog.first.setText("W101")
    dialog.first.editingFinished.emit()
    assert [r.name for r in dialog.rows()] == ["W101", "W102", "W103"]
    dialog.first.setText("cable")
    dialog.first.editingFinished.emit()
    assert dialog.error.isVisibleTo(dialog)
    assert S.BLK_MANY_FIRST_NO_NUMBER.format(name="cable") == dialog.error.text()
    assert [r.name for r in dialog.rows()] == ["W101", "W102", "W103"]  # left as they were
    # a folder with a series already: no field, the next numbers as before
    (folder / "W201.yml").write_text("connectors: {}\n", encoding="utf-8")
    again = ManyHarnessDialog(
        folder,
        lambda m: blocks.batch_rows_for(None, m),
        blocks.built_text,
        list(blocks.types.offered_kinds()),
        "FM",
    )
    qtbot.addWidget(again)  # type: ignore[attr-defined]
    assert not again.new_series and not again.first.isVisibleTo(again)
