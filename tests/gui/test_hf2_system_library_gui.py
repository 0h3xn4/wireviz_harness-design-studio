# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The System tab and the connector library after the human factors audit HF2 (batch F1):

- HF2-01, HF2-12: Undo and Redo of a port step write the device files back only when they still
  hold what the step left; a device edited since (Devices…, Edit device…, an editor) is left as
  it is and a message box says so. A replaced or removed device file keeps its `.bak`.
- HF2-08: renaming a port that harnesses plug into carries `mates_connector` and `library` of
  their sidecars (the list first, *Change them too* / *Only here*), with the undo.
- HF2-09: a block whose ports come from a device of its name keeps them on rename, and its
  copies get them.
- HF2-10: renaming a link carries the `interface:` of the harnesses tied to it (never the
  library).
- HF2-21: removing the last port leaves the device with no ports (its file stays, with the
  `.bak` of before), so the block keeps its device (R54).
- HF2-22: Undo of a carried rename goes back value by value, so an edit elsewhere in a sidecar
  does not leave it half done.

EXAMPLE data only (the flatsat example and small invented diagrams)."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from hds.blocks import FILE_NAME, load_blocks
from hds.gui.block_editor import BlockEditor
from hds.meta import load_meta
from hds.project_rename import Plan

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"

PLAN = """\
format: 1
title: Ports (EXAMPLE)
blocks:
  PCDU: {type: flight, models: [FM], x: 0, y: 0, width: 200, height: 80}
  OBC: {type: flight, models: [FM], x: 400, y: 0, width: 200, height: 80}
interfaces:
- {id: IF-1, from: PCDU, to: OBC, name: 28 V power (EXAMPLE), type: power}
"""


class Asked:
    """A stand-in for a question: records what was asked and answers `answer`."""

    def __init__(self, answer: bool) -> None:
        self.answer = answer
        self.asked: list[tuple[str, ...]] = []

    def __call__(self, *args: object) -> bool:
        self.asked.append(tuple(str(a) for a in args if not isinstance(a, Plan)))
        return self.answer


@pytest.fixture
def small(tmp_path: Path) -> Path:
    folder = tmp_path / "small"
    folder.mkdir()
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    return folder


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


def _editor(folder: Path, qtbot: object) -> tuple[BlockEditor, list[str]]:
    editor = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(editor)  # type: ignore[attr-defined]
    editor.load()
    editor.ask_make_library = lambda _f: True  # type: ignore[method-assign]
    warned: list[str] = []
    editor.warn_files = warned.append  # type: ignore[method-assign]
    editor.read_harnesses(force=True)
    editor.canvas.ports = editor.ports()
    return editor, warned


def _ports(editor: BlockEditor, block: str) -> list[str]:
    editor.library_changed()
    return [p.connector for p in editor.ports().get(block, ()) if p.device]


def _connector(folder: Path, harness: str, connector: str) -> tuple[str | None, ...]:
    rec = load_meta(folder / f"{harness}.meta.yaml").connectors[connector]
    return rec.mates_device, rec.mates_connector, rec.library, rec.interface


# ---- HF2-01, HF2-12: undo and redo never overwrite a device edited since ----------------------
def test_undo_of_a_port_step_leaves_a_device_edited_since(small: Path, qtbot: object) -> None:
    editor, warned = _editor(small, qtbot)
    assert editor.add_port("PCDU", "J1", "28 V power (EXAMPLE)") == "J1"
    device = small / "library" / "PCDU.yml"
    filled = device.read_text(encoding="utf-8").replace("pins: [1]", "pins: [1, 2, 3, 4]")
    device.write_text(filled, encoding="utf-8")  # the engineer fills the device in (Devices…)
    editor.library_changed()
    editor.add_block(editor.first_type())  # one more diagram edit
    editor.undo_stack.undo()
    editor.undo_stack.undo()  # the undo of the port step
    assert device.read_text(encoding="utf-8") == filled  # not deleted, not reverted
    assert warned and "PCDU.yml" in warned[-1] and "left as they are" in warned[-1]
    editor.undo_stack.redo()
    assert device.read_text(encoding="utf-8") == filled
    assert len(warned) == 2


def test_undo_and_redo_of_a_port_step_keep_a_bak(small: Path, qtbot: object) -> None:
    editor, warned = _editor(small, qtbot)
    editor.add_port("PCDU", "J1", None)
    editor.add_port("PCDU", "J2", None)
    device = small / "library" / "PCDU.yml"
    two = device.read_text(encoding="utf-8")
    editor.undo_stack.undo()
    assert "J2" not in device.read_text(encoding="utf-8")
    assert (small / "library" / "PCDU.yml.bak").read_text(encoding="utf-8") == two
    editor.undo_stack.undo()  # the device was new: it goes, its content stays in the .bak
    assert not device.exists() and (small / "library" / "PCDU.yml.bak").is_file()
    editor.undo_stack.redo()
    editor.undo_stack.redo()
    assert device.read_text(encoding="utf-8") == two and warned == []


# ---- HF2-21 (R54): the last port leaves the device with no ports ------------------------------
def test_removing_the_last_port_keeps_the_device_and_the_block_keeps_it(
    small: Path, qtbot: object
) -> None:
    editor, warned = _editor(small, qtbot)
    editor.add_port("PCDU", "J1", None)
    editor.canvas.ports = editor.ports()
    device = small / "library" / "PCDU.yml"
    one = device.read_text(encoding="utf-8")
    assert editor.remove_port("PCDU", "J1")  # no question: nothing of the device goes
    assert device.is_file() and _ports(editor, "PCDU") == []
    assert (small / "library" / "PCDU.yml.bak").read_text(encoding="utf-8") == one
    assert "has no port now" in editor.last_message and "Devices" in editor.last_message
    assert editor.diagram.block("PCDU").library == "PCDU"  # type: ignore[union-attr]
    editor.library_changed()
    assert editor.library_devices() == ["PCDU"]  # the check finds the device of the block
    editor.undo_stack.undo()
    assert device.read_text(encoding="utf-8") == one and _ports(editor, "PCDU") == ["J1"]
    editor.undo_stack.redo()
    assert _ports(editor, "PCDU") == [] and device.is_file() and warned == []
    assert editor.add_port("PCDU", "J1", "Power") == "J1"  # a port again on the same device


# ---- HF2-09: a block keeps its ports on rename and its copies get them -------------------------
def test_a_block_keeps_its_ports_on_rename_and_its_copies_get_them(
    small: Path, qtbot: object
) -> None:
    editor, _warned = _editor(small, qtbot)
    editor.add_port("OBC", "J1", None)
    block = editor.diagram.block("OBC")
    assert block is not None and block.library == "OBC"  # written also for a device of its name
    editor.ask_copies = lambda _b: (["OBC-R"], [])  # type: ignore[method-assign]
    assert editor.add_copies("OBC") == ["OBC-R"]
    assert _ports(editor, "OBC-R") == ["J1"]
    assert editor.rename("OBC", "OBC-A")
    assert _ports(editor, "OBC-A") == ["J1"]


def test_a_block_tied_by_name_only_is_pinned_before_a_rename(small: Path, qtbot: object) -> None:
    editor, _warned = _editor(small, qtbot)
    editor.add_port("OBC", "J1", None)
    # a diagram of an older version: the block names no library, the device has its name
    text = (small / FILE_NAME).read_text(encoding="utf-8")
    (small / FILE_NAME).write_text(re.sub(r",? ?library: OBC", "", text), encoding="utf-8")
    editor.load()
    assert editor.diagram.block("OBC").library is None  # type: ignore[union-attr]
    assert editor.rename("OBC", "OBC-A")
    assert editor.diagram.block("OBC-A").library == "OBC"  # type: ignore[union-attr]
    assert _ports(editor, "OBC-A") == ["J1"]
    assert load_blocks(small / FILE_NAME).block("OBC-A").library == "OBC"  # type: ignore[union-attr]


# ---- HF2-08: a port rename carries through the harnesses ---------------------------------------
def test_a_port_rename_carries_through_the_harnesses(flatsat: Path, qtbot: object) -> None:
    editor, _warned = _editor(flatsat, qtbot)
    asked = Asked(True)
    editor.ask_carry = asked  # type: ignore[method-assign]
    assert editor.edit_port("PCDU", "J2", name="J2A") == "J2A"
    assert asked.asked and asked.asked[0][:2] == ("J2", "J2A")
    assert _connector(flatsat, "W101", "PCDU_J2")[:3] == ("PCDU", "J2A", "PCDU:J2A")
    assert _connector(flatsat, "W101", "OBC_J1")[:3] == ("OBC", "J1", "OBC:J1")  # other ends stay
    editor.undo_stack.undo()
    assert _connector(flatsat, "W101", "PCDU_J2")[:3] == ("PCDU", "J2", "PCDU:J2")
    editor.undo_stack.redo()
    assert _connector(flatsat, "W101", "PCDU_J2")[:3] == ("PCDU", "J2A", "PCDU:J2A")


def test_only_here_keeps_the_harnesses_and_says_so(flatsat: Path, qtbot: object) -> None:
    editor, _warned = _editor(flatsat, qtbot)
    editor.ask_carry = Asked(False)  # type: ignore[method-assign]
    assert editor.edit_port("PCDU", "J2", name="J2A") == "J2A"
    assert _connector(flatsat, "W101", "PCDU_J2")[:3] == ("PCDU", "J2", "PCDU:J2")


# ---- HF2-10: a link rename carries the interface name of its harnesses -------------------------
def _untie(folder: Path) -> None:
    """Harnesses tied by interface names only, as an imported tool harness is."""
    for f in folder.glob("*.meta.yaml"):
        f.write_text(re.sub(r"\n  implements: \[[^\]]*\]", "", f.read_text("utf-8")), "utf-8")


def _rename_link(editor: BlockEditor, iid: str, name: str) -> None:
    editor.canvas.select([f"interface:{iid}"])
    QApplication.processEvents()
    field = editor.properties.if_name
    field.setText(name)
    field.editingFinished.emit()


def test_a_link_rename_carries_the_interface_of_its_harnesses(flatsat: Path, qtbot: object) -> None:
    _untie(flatsat)
    editor, _warned = _editor(flatsat, qtbot)
    before = _connector(flatsat, "W105", "OBC_J3")
    assert before[3] == "RS422 TM/TC"
    asked = Asked(True)
    editor.ask_carry = asked  # type: ignore[method-assign]
    _rename_link(editor, "IF-8", "RS422 TM/TC nominal")
    assert asked.asked and asked.asked[0][:2] == ("RS422 TM/TC", "RS422 TM/TC nominal")
    assert _connector(flatsat, "W105", "OBC_J3")[3] == "RS422 TM/TC nominal"
    editor.read_harnesses(force=True)
    assert "W105" in editor.status_text("IF-8")  # still built
    assert not list((flatsat / "library").glob("*.bak"))  # the library is never changed
    editor.undo_stack.undo()
    assert _connector(flatsat, "W105", "OBC_J3")[3] == "RS422 TM/TC"


def test_a_harness_tied_to_two_links_of_the_name_is_left_and_named(
    flatsat: Path, qtbot: object
) -> None:
    _untie(flatsat)
    editor, _warned = _editor(flatsat, qtbot)
    asked = Asked(True)
    editor.ask_carry = asked  # type: ignore[method-assign]
    messages: list[str] = []
    editor.message.connect(messages.append)
    _rename_link(editor, "IF-6", "CAN bus nominal")  # W104 implements IF-6 and IF-7 (both CAN bus)
    assert asked.asked == []
    assert any("W104.yml" in m and "another link" in m for m in messages)
    assert "CAN bus" in (flatsat / "W104.meta.yaml").read_text("utf-8")


# ---- HF2-22: undo of a carried rename goes value by value --------------------------------------
def test_undo_of_a_carried_rename_survives_an_edit_elsewhere(flatsat: Path, qtbot: object) -> None:
    editor, warned = _editor(flatsat, qtbot)
    editor.ask_carry = Asked(True)  # type: ignore[method-assign]
    assert editor.rename("PCDU", "PCDU-FM")
    assert _connector(flatsat, "W101", "PCDU_J2")[0] == "PCDU-FM"
    meta = flatsat / "W101.meta.yaml"
    meta.write_text(meta.read_text("utf-8").replace("W101 (EXAMPLE)", "W101 B (EXAMPLE)"), "utf-8")
    editor.undo_stack.undo()
    assert _connector(flatsat, "W101", "PCDU_J2")[0] == "PCDU"
    assert "W101 B (EXAMPLE)" in meta.read_text("utf-8")  # the other edit stays
    assert warned == []


def test_a_value_changed_since_is_left_and_shown_in_a_box(flatsat: Path, qtbot: object) -> None:
    editor, warned = _editor(flatsat, qtbot)
    editor.ask_carry = Asked(True)  # type: ignore[method-assign]
    assert editor.rename("PCDU", "PCDU-FM")
    meta = flatsat / "W101.meta.yaml"
    text = meta.read_text("utf-8").replace("mates_device: PCDU-FM", "mates_device: PCDU-EM", 1)
    meta.write_text(text, "utf-8")
    editor.undo_stack.undo()
    assert _connector(flatsat, "W101", "PCDU_J2")[0] == "PCDU-EM"  # left as the person set it
    assert warned and "W101.meta.yaml" in warned[-1]
