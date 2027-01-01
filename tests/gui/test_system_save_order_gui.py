# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The System tab writes the harness sidecars only after the diagram (audit verify-6.45, batch
F2), and a drawing error never costs the change (VAL3-13).

V645-E-01: a block rename or a new link id with *Change them too* wrote the sidecars before the
diagram save; when the save was refused (another program changed the diagram), the sidecars
named a block or link that the diagram on disk did not have, and the return to the window took
the undo step away. E2E-S-10 (rest): the refusal was replaced at once by the message of the step,
with a double full stop. VAL3-13: an error of the drawing inside an undo step stopped the save,
so the change was never written. EXAMPLE data (the flatsat example)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from hds.blocks import FILE_NAME, load_blocks
from hds.cli import main
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.main_window import MainWindow

ROOT = Path(__file__).resolve().parents[2]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


def _editor(window: MainWindow, project: Path) -> BlockEditor:
    assert window.open_project(project)
    editor = window.system.editor
    assert editor is not None
    editor.ask_carry = lambda *a, **k: True  # type: ignore[method-assign]  # Change them too
    return editor


def _sidecars(project: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in sorted(project.glob("*.meta.yaml"))}


def _verify_errors(project: Path, capsys: pytest.CaptureFixture[str]) -> list[str]:
    capsys.readouterr()
    main(["blocks", "verify", str(project)])
    return [line for line in capsys.readouterr().out.splitlines() if "ERROR" in line]


def test_a_refused_save_of_a_new_link_id_leaves_every_sidecar_as_it_was(
    window: MainWindow, project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    editor = _editor(window, project)
    # another program renames a block at the end of IF-1 meanwhile (no return to the window)
    assert main(["blocks", "rename", "PCDU", "PCDU-X", str(project)]) == 0
    before, on_disk = _sidecars(project), (project / FILE_NAME).read_bytes()
    editor.set_link_id("IF-1", "IF-101")
    assert editor.save_error is not None  # the save is refused: the diagram on disk stays
    assert (project / FILE_NAME).read_bytes() == on_disk
    assert _sidecars(project) == before  # was: W101.meta.yaml named IF-101
    assert S.SYS_STATE_NOT_SAVED in editor.head_text()
    window.system.refresh()  # the person comes back to the window: the file is read again
    assert editor.diagram.interface("IF-1") is not None
    assert "W101.meta.yaml" in editor.last_message  # named as left as it was
    assert _sidecars(project) == before
    assert not _verify_errors(project, capsys)  # was: unknown-interface IF-101


def test_a_refused_save_of_a_block_rename_leaves_every_sidecar_as_it_was(
    window: MainWindow, project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    editor = _editor(window, project)
    # a colleague changes the notes of OBC meanwhile: the rename of OBC meets that change
    path = project / FILE_NAME
    text = path.read_text(encoding="utf-8")
    assert "notes: On-board computer" in text
    path.write_text(text.replace("notes: On-board computer", "notes: OBC of a colleague"), "utf-8")
    before = _sidecars(project)
    editor.rename("OBC", "OBC-B")
    assert editor.save_error is not None
    assert "OBC-B" not in path.read_text(encoding="utf-8")
    assert _sidecars(project) == before  # was: mates_device OBC-B in 6 sidecars
    window.system.refresh()
    assert _sidecars(project) == before
    assert not _verify_errors(project, capsys)  # was: not-joined


def test_undo_of_a_refused_step_writes_nothing_and_the_next_save_works(
    window: MainWindow, project: Path
) -> None:
    editor = _editor(window, project)
    assert main(["blocks", "rename", "PCDU", "PCDU-X", str(project)]) == 0
    before = _sidecars(project)
    editor.set_link_id("IF-1", "IF-101")
    assert editor.save_error is not None
    editor.undo_stack.undo()  # the change goes: the other program's file is taken as it is
    assert editor.save_error is None
    assert _sidecars(project) == before
    assert load_blocks(project / FILE_NAME).block("PCDU-X") is not None


def test_a_saved_step_still_writes_its_sidecars_and_undo_writes_them_back(
    window: MainWindow, project: Path
) -> None:
    editor = _editor(window, project)
    before = _sidecars(project)
    assert editor.set_link_id("IF-1", "IF-101")
    assert editor.save_error is None
    assert "IF-101" in (project / "W101.meta.yaml").read_text(encoding="utf-8")
    assert "IF-101" in (project / FILE_NAME).read_text(encoding="utf-8")
    editor.undo_stack.undo()
    # the text of before (a checkout on Windows may have given the file CRLF line ends)
    back = (project / "W101.meta.yaml").read_text(encoding="utf-8")
    assert back == before["W101.meta.yaml"].decode("utf-8").replace("\r\n", "\n")
    editor.undo_stack.redo()
    assert "IF-101" in (project / "W101.meta.yaml").read_text(encoding="utf-8")


def test_the_refusal_of_a_drawn_link_stays_beside_the_message_of_the_step(
    window: MainWindow, project: Path
) -> None:
    """E2E-S-10 (rest): Draw link onto a block that another program renamed."""
    editor = _editor(window, project)
    assert main(["blocks", "rename", "OBC", "OBC-B", str(project)]) == 0
    on_disk = (project / FILE_NAME).read_bytes()
    iid = editor.link("RW1", "OBC")
    assert iid is not None
    assert (project / FILE_NAME).read_bytes() == on_disk
    message = editor.last_message
    assert S.BLK_LINKED.format(id=iid, a="RW1", b="OBC") in message
    assert "Cannot save the block diagram" in message  # was: replaced by "Added IF-…"
    assert ".." not in message  # was: "diagram.. Your change"


def test_a_drawing_error_in_a_step_does_not_stop_the_save(
    window: MainWindow, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """VAL3-13: the router raised IndexError for two linked blocks on the same place, inside
    the undo step, and the save never ran."""
    editor = _editor(window, project)

    def broken(*_a: object, **_k: object) -> None:
        raise IndexError("list index out of range")

    monkeypatch.setattr(editor.canvas, "show_diagram", broken)
    name = editor.add_block("flight")
    assert name is not None
    assert load_blocks(project / FILE_NAME).block(name) is not None  # was: never written
    assert editor.save_error is None and not editor.is_modified()
    assert "IndexError" in editor.last_message
    assert "the drawing cannot show it" in editor.last_message
