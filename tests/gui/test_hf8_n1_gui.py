# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 8, batch N1 (R-HFF-40, R-HFF-41), on a copy of the flatsat example.

HF8-01: Save as… with a name typed without `.yml` (`W102`) checked only the name as typed; the
suffix came after the dialog and another harness and its sidecar were replaced with no word. The
Workbench now asks with its own question once the suffix is added (D1), and the next save with
no change does not write over the backup of the replaced file.

HF8-07: a row that `harness-design-studio changes --add` wrote into the sidecar while the
Workbench held the harness with unsaved edits was lost at the next save; the question named the
`.yml`, which did not change. The new rows are now taken in under the person's edits, and a
question about a changed sidecar names the sidecar."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QFileDialog, QMessageBox

from hds.change_register import add_change
from hds.gui import a11y
from hds.gui import strings as S
from hds.gui.main_window import MainWindow
from hds.meta import load_meta

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def fs(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


def _bytes(*paths: Path) -> list[bytes]:
    return [p.read_bytes() for p in paths]


def _typed(monkeypatch: pytest.MonkeyPatch, name: Path) -> None:
    """The save dialog answers `name`, as typed by the person (Qt checked only that name)."""
    monkeypatch.setattr(
        QFileDialog, "getSaveFileName", lambda *a, **k: (str(name), "WireViz harness (*.yml)")
    )


def _asked(window: MainWindow, answer: bool) -> list[str]:
    asked: list[str] = []

    def ask(path: Path) -> bool:
        asked.append(path.name)
        return answer

    window.ask_replace = ask  # type: ignore[method-assign]
    return asked


# ---- HF8-01: Save as asks before it replaces another harness ------------------------------------
def test_save_as_without_the_suffix_asks_and_no_keeps_the_other_harness(
    window: MainWindow, fs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    w101, w102, meta = fs / "W101.yml", fs / "W102.yml", fs / "W102.meta.yaml"
    before = _bytes(w102, meta)
    assert window.open_file(w101)
    _typed(monkeypatch, fs / "W102")
    asked = _asked(window, False)
    assert not window.save_as()
    assert asked == ["W102.yml"]
    assert _bytes(w102, meta) == before  # byte for byte
    assert window.store.path == w101
    assert window.statusBar().currentMessage() == S.NOT_REPLACED_HARNESS.format(name="W102.yml")


def test_save_as_replace_keeps_the_backup_until_a_change_is_saved(
    window: MainWindow, fs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    w101, w102 = fs / "W101.yml", fs / "W102.yml"
    real = w102.read_bytes()
    assert window.open_file(w101)
    _typed(monkeypatch, fs / "W102")
    asked = _asked(window, True)
    assert window.save_as()
    assert asked == ["W102.yml"] and window.store.path == w102
    bak = fs / "W102.yml.bak"
    assert bak.read_bytes() == real
    assert "W102.yml.bak" in window.statusBar().currentMessage()
    # the reflex Ctrl+S with no change writes nothing: the backup still holds the real W102
    assert window.save()
    assert bak.read_bytes() == real
    assert window.statusBar().currentMessage() == S.NOTHING_TO_SAVE_BAK.format(
        name="W102.yml", bak="W102.yml.bak"
    )
    # a change is saved as always (the person chose to replace W102)
    window.store.apply("colour", lambda d: d.set_wire("W1", 1, colour="BU") or True)
    assert window.save()
    assert bak.read_bytes() != real
    assert window.statusBar().currentMessage().startswith("Saved W102.yml")


def test_a_name_typed_with_the_suffix_is_not_asked_twice(
    window: MainWindow, fs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Qt's own dialog (and the Windows one) asked about the full name already."""
    assert window.open_file(fs / "W101.yml")
    _typed(monkeypatch, fs / "W102.yml")
    asked = _asked(window, False)
    assert window.save_as()
    assert asked == []


def test_a_new_name_is_saved_without_a_question(
    window: MainWindow, fs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert window.open_file(fs / "W101.yml")
    _typed(monkeypatch, fs / "W108")
    asked = _asked(window, False)
    assert window.save_as()
    assert asked == [] and (fs / "W108.yml").is_file()


def test_a_sidecar_left_without_its_harness_is_asked_about(
    window: MainWindow, fs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """W102.yml was removed, its sidecar (change register, waivers) is still there: no dialog
    asks about it, so the Workbench does."""
    meta = fs / "W102.meta.yaml"
    (fs / "W102.yml").unlink()
    before = meta.read_bytes()
    assert window.open_file(fs / "W101.yml")
    _typed(monkeypatch, fs / "W102.yml")
    asked = _asked(window, False)
    assert not window.save_as()
    assert asked == ["W102.yml"]
    assert meta.read_bytes() == before and not (fs / "W102.yml").exists()


def test_the_replace_question_names_the_file_and_defaults_to_no(
    window: MainWindow, fs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[tuple[str, str, list[str]]] = []

    def answer(box: QMessageBox) -> int:
        assert not a11y.unnamed(box)  # every control of the box has a name
        default = box.defaultButton()
        texts = [b.text().replace("&", "") for b in box.buttons()]
        seen.append((box.text(), default.text() if default else "", texts))
        box.done(0)
        return 0

    monkeypatch.setattr(QMessageBox, "exec", answer)
    assert not window.ask_replace(fs / "W102.yml")
    text, default, buttons = seen[0]
    assert "W102.yml already exists" in text and "W102.meta.yaml" in text
    assert S.REPLACE_HARNESS in buttons and default != S.REPLACE_HARNESS
    (fs / "W102.yml").unlink()  # only its sidecar is left
    assert not window.ask_replace(fs / "W102.yml")
    assert seen[1][0].startswith("W102.meta.yaml already exists")


# ---- HF8-07: a row written by `changes --add` while the Workbench holds the harness ------------
def _edit_and_add_row(window: MainWindow, fs: Path) -> Path:
    w201 = fs / "W201.yml"
    assert window.open_file(w201)
    assert window.store.apply("colour W1:3", lambda d: d.set_wire("W1", 3, colour="BU") or True)
    add_change(w201, "scripted row (EXAMPLE)", by="Script")  # as `changes --add` does
    return w201


def test_a_row_added_on_the_command_line_is_kept_with_the_edit(
    window: MainWindow, fs: Path
) -> None:
    w201 = _edit_and_add_row(window, fs)
    window.ask_reload = lambda path: pytest.fail("asked")  # type: ignore[method-assign]
    window.ask_overwrite = lambda path: pytest.fail("asked")  # type: ignore[method-assign]
    assert not window.check_disk()
    message = window.statusBar().currentMessage()
    assert "W201.meta.yaml" in message and "SV003" in message
    assert not window.store.is_saved  # the wire edit is still there, not saved
    assert window.save()
    versions = [c.version for c in load_meta(fs / "W201.meta.yaml").changes]
    assert versions == ["SV001", "SV002", "SV003"]
    assert "BU" in w201.read_text()
    window.store.undo_stack.undo()  # Undo takes back the person's edit, not the new row
    assert [c.version for c in window.store.doc.meta.changes][-1] == "SV003"


def test_a_save_without_the_check_keeps_the_row_too(window: MainWindow, fs: Path) -> None:
    _edit_and_add_row(window, fs)
    window.ask_overwrite = lambda path: pytest.fail("asked")  # type: ignore[method-assign]
    assert window.save()
    versions = [c.version for c in load_meta(fs / "W201.meta.yaml").changes]
    assert versions == ["SV001", "SV002", "SV003"]
    assert "SV003" in window.statusBar().currentMessage()


def test_the_reload_question_names_the_sidecar_that_changed(
    window: MainWindow, fs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A change of the sidecar that is not new register rows (here a note written into it) is asked
    about, and the question names the sidecar, not the `.yml`."""
    w201, meta = fs / "W201.yml", fs / "W201.meta.yaml"
    assert window.open_file(w201)
    assert window.store.apply("colour W1:3", lambda d: d.set_wire("W1", 3, colour="BU") or True)
    meta.write_text(meta.read_text() + "# EXAMPLE note by another program\n", encoding="utf-8")
    texts: list[str] = []

    def answer(box: QMessageBox) -> int:
        texts.append(box.text())
        box.done(0)
        return 0

    monkeypatch.setattr(QMessageBox, "exec", answer)
    assert not window.check_disk()  # no button clicked: Keep mine
    assert "W201.meta.yaml changed on disk" in texts[0]
    assert "W201.yml changed on disk" not in texts[0]
    assert "W201.meta.yaml" in window.statusBar().currentMessage()
