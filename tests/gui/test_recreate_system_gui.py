# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The System tab from a blank project (recreate-from-blank audit, batch D): a link's id can be
given and corrected (REC-09), a new frame that lands inside another one says so (REC-13), and a
shipped type renamed and renamed back is shown again (REC-14)."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from PySide6.QtWidgets import QApplication

from hds.blocks import FILE_NAME
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.inspector_fields import set_harness_meta
from hds.gui.main_window import MainWindow


def pe() -> None:
    QApplication.processEvents()


def type_in(edit, text: str) -> None:  # type: ignore[no-untyped-def]
    edit.setText(text)
    edit.editingFinished.emit()
    pe()


def blank(window: MainWindow, tmp_path: Path) -> tuple[BlockEditor, Path]:
    folder = tmp_path / "blank"
    folder.mkdir()
    editor = window.create_project_diagram(folder)
    assert editor is not None
    return editor, folder


def data(folder: Path) -> dict:  # type: ignore[type-arg]
    return yaml.safe_load((folder / FILE_NAME).read_text("utf-8"))


# ---- REC-13 -----------------------------------------------------------------------------------
def test_a_new_frame_inside_another_one_says_so(window: MainWindow, tmp_path: Path) -> None:
    """A second frame added with nothing selected lands in the frame under the middle of the
    view; the status bar names that frame and the way to the top of the diagram."""
    e, folder = blank(window, tmp_path)
    e.canvas.select([])
    e.actions_["add_subsystem"].trigger()
    pe()
    type_in(e.properties.sub_name, "Payload")
    e.canvas.select([])
    pe()
    e.actions_["add_subsystem"].trigger()
    pe()
    assert data(folder)["subsystems"]["Subsystem"]["parent"] == "Payload"
    assert e.last_message == S.BLK_FRAME_INSIDE.format(name="Subsystem", parent="Payload")
    assert S.BLK_TOP in e.last_message and S.BLK_PARENT in e.last_message
    # the way the message names: Inside = (top of the diagram)
    combo = e.properties.sub_parent
    combo.setCurrentIndex(combo.findData(None))
    combo.activated.emit(combo.currentIndex())
    pe()
    assert "parent" not in data(folder)["subsystems"]["Subsystem"]


def test_a_frame_at_the_top_or_round_the_selection_says_nothing_more(
    window: MainWindow, tmp_path: Path
) -> None:
    e, _folder = blank(window, tmp_path)
    e.canvas.select([])
    e.actions_["add_subsystem"].trigger()
    pe()
    assert "inside" not in e.last_message
    # a frame round the selected frame holds it, as asked: no note
    e.canvas.select(["subsystem:Subsystem"])
    pe()
    e.actions_["add_subsystem"].trigger()
    pe()
    assert e.diagram.subsystem("Subsystem").parent == "Subsystem 2"  # type: ignore[union-attr]
    assert "inside" not in e.last_message


# ---- REC-09 -----------------------------------------------------------------------------------
PLAN = """\
format: 1
title: Link ids (EXAMPLE)
blocks:
  OBC: {type: flight, models: [FM]}
  PCDU: {type: flight, models: [FM]}
  TRX: {type: flight, models: [FM]}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}
- {id: IF-2, from: OBC, to: TRX, name: RS422 data, type: data, redundant_with: IF-1}
"""
HARNESS = "connectors:\n  X1: {pins: [1, 2]}\n  X2: {pins: [1, 2]}\n"


def _harness(folder: Path, name: str, ids: str) -> Path:
    (folder / f"{name}.yml").write_text(HARNESS, encoding="utf-8")
    meta = folder / f"{name}.meta.yaml"
    meta.write_text(
        "# kept comment\n"
        f"harness: {{kind: FM, implements: [{ids}]}}\n"
        "connectors:\n"
        "  X1: {mates_device: OBC, mates_connector: J1}\n",
        encoding="utf-8",
    )
    return meta


def _project(window: MainWindow, tmp_path: Path) -> tuple[BlockEditor, Path]:
    folder = tmp_path / "project"
    folder.mkdir()
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    _harness(folder, "W001", "IF-1")
    _harness(folder, "W002", "IF-2, IF-1")
    assert window.open_project(folder)
    window.tabs.setCurrentWidget(window.system)
    editor = window.system.editor
    assert editor is not None
    return editor, folder


def _implements(folder: Path, name: str) -> list[str]:
    meta = yaml.safe_load((folder / f"{name}.meta.yaml").read_text("utf-8"))
    return list(meta["harness"]["implements"])


def test_a_deleted_link_drawn_again_takes_its_old_id(window: MainWindow, tmp_path: Path) -> None:
    """The ICD keeps IF-1..IF-3: IF-2 deleted and drawn again comes back as IF-4, and its ID in
    the Properties gives it IF-2 again."""
    e, folder = blank(window, tmp_path)
    for n in "ABCD":
        e.canvas.select([])
        e.actions_["add_flight"].trigger()
        pe()
        type_in(e.properties.block_name, n)
    for a, b in (("A", "B"), ("A", "C"), ("A", "D")):
        e.canvas.select([f"block:{a}", f"block:{b}"])
        pe()
        e.actions_["link_selected"].trigger()
        pe()
    e.canvas.select(["interface:IF-2"])
    pe()
    e.actions_["delete"].trigger()
    pe()
    e.canvas.select(["block:C", "block:A"])
    pe()
    e.actions_["link_selected"].trigger()
    pe()
    assert e.canvas.selected == ["interface:IF-4"]
    assert e.properties.if_id.text() == "IF-4"
    type_in(e.properties.if_id, "IF-2")
    assert [i["id"] for i in data(folder)["interfaces"]] == ["IF-1", "IF-3", "IF-2"]
    assert e.canvas.selected == ["interface:IF-2"]
    assert e.last_message == S.BLK_LINK_ID_DONE.format(old="IF-4", new="IF-2")
    e.undo_stack.undo()
    pe()
    assert [i["id"] for i in data(folder)["interfaces"]] == ["IF-1", "IF-3", "IF-4"]


def test_a_new_link_id_changes_the_sidecars_that_name_it(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    e, folder = _project(window, tmp_path)
    asked: list[str] = []

    def ask(plan, old, new, why):  # type: ignore[no-untyped-def]
        asked.extend(plan.lines)
        assert why == S.CARRY_WHY_LINK_ID
        return True

    monkeypatch.setattr(e, "ask_carry", ask)
    e.canvas.select(["interface:IF-1"])
    pe()
    pins = e.show_link_pins()
    assert pins is not None and pins.iid == "IF-1"
    type_in(e.properties.if_id, "IF-10")
    assert pins.iid == "IF-10"
    assert pins.windowTitle() == S.LINKPINS_WINDOW.format(iid="IF-10")
    pins.close()
    assert asked == [
        "W001.meta.yaml: harness implements IF-1 -> IF-10",
        "W002.meta.yaml: harness implements IF-2, IF-1 -> IF-2, IF-10",
    ]
    assert _implements(folder, "W001") == ["IF-10"]
    assert _implements(folder, "W002") == ["IF-2", "IF-10"]
    text = (folder / "W001.meta.yaml").read_text("utf-8")
    assert text.startswith("# kept comment\n") and "mates_device: OBC" in text
    # the redundant pair follows the id
    assert data(folder)["interfaces"][1]["redundant_with"] == "IF-10"
    assert e.last_message.startswith(S.BLK_LINK_ID_DONE.format(old="IF-1", new="IF-10"))
    assert "W001.meta.yaml, W002.meta.yaml changed too" in e.last_message
    # one Undo takes the diagram and the sidecars back, Redo writes them again
    e.undo_stack.undo()
    pe()
    assert [i["id"] for i in data(folder)["interfaces"]] == ["IF-1", "IF-2"]
    assert _implements(folder, "W001") == ["IF-1"]
    assert _implements(folder, "W002") == ["IF-2", "IF-1"]
    e.undo_stack.redo()
    pe()
    assert _implements(folder, "W001") == ["IF-10"]
    assert data(folder)["interfaces"][0]["id"] == "IF-10"


def test_only_here_and_cancel_of_a_new_link_id(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    e, folder = _project(window, tmp_path)
    answer: list[bool | None] = [None]
    monkeypatch.setattr(e, "ask_carry", lambda *a: answer[0])
    e.canvas.select(["interface:IF-1"])
    pe()
    type_in(e.properties.if_id, "IF-10")  # Cancel (Esc)
    assert data(folder)["interfaces"][0]["id"] == "IF-1"
    assert e.properties.if_id.text() == "IF-1"
    assert e.last_message == S.BLK_LINK_ID_CANCELLED.format(old="IF-1")
    answer[0] = False  # Only here
    type_in(e.properties.if_id, "IF-10")
    assert data(folder)["interfaces"][0]["id"] == "IF-10"
    assert _implements(folder, "W001") == ["IF-1"]
    assert "still name IF-1" in e.last_message


def test_a_link_id_that_cannot_be_taken_is_refused(window: MainWindow, tmp_path: Path) -> None:
    e, folder = _project(window, tmp_path)
    e.canvas.select(["interface:IF-1"])
    pe()
    before = (folder / FILE_NAME).read_text("utf-8")
    for bad, why in (
        ("IF-2", "is the id of the link OBC - TRX"),
        ("", "give an id of letters"),
        ("IF 7", "give an id of letters"),
        ("PCDU", "is the name of a block"),
    ):
        type_in(e.properties.if_id, bad)
        assert e.last_message.startswith(S.BLK_REFUSED.split("{", 1)[0]), bad
        assert why in e.last_message, bad
        assert e.properties.if_id.text() == "IF-1"
    assert (folder / FILE_NAME).read_text("utf-8") == before


def test_an_id_that_harnesses_name_ties_them_to_the_link(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A harness names IF-7 (its link was deleted): the link given IF-7 is built by it now,
    and the status bar says so."""
    e, folder = _project(window, tmp_path)
    _harness(folder, "W003", "IF-7")
    monkeypatch.setattr(e, "ask_carry", lambda *a: True)
    e.read_harnesses(force=True)
    e.canvas.select(["interface:IF-2"])
    pe()
    type_in(e.properties.if_id, "IF-7")
    assert data(folder)["interfaces"][1]["id"] == "IF-7"
    assert _implements(folder, "W002") == ["IF-7", "IF-1"]
    assert S.BLK_LINK_ID_TIED.format(harnesses="W003.yml", new="IF-7") in e.last_message


def test_the_open_harness_with_unsaved_work_takes_the_new_link_id(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    e, folder = _project(window, tmp_path)
    assert window.open_file(folder / "W002.yml")
    window.store.apply("unsaved", lambda d: set_harness_meta(d, "label", "W002 (EDITED)"))
    window.tabs.setCurrentWidget(window.system)
    monkeypatch.setattr(e, "ask_carry", lambda *a: True)
    e.canvas.select(["interface:IF-1"])
    pe()
    type_in(e.properties.if_id, "IF-10")
    assert window.store.doc.meta.harness.implements == ("IF-2", "IF-10")
    assert window.store.doc.meta.harness.label == "W002 (EDITED)"  # the unsaved work stays
    assert window.save()
    assert _implements(folder, "W002") == ["IF-2", "IF-10"]
