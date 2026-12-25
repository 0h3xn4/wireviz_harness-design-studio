# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 9, batch P3, on the System tab: the pictures of a highlight say what they
show. Not built yet names the model shown (HF9-10) and says when no block is planned for it
(HF9-09); Export subsystem picture… asks for the highlight as Export picture… does and counts
its page (HF9-22, HF9-08); a lit link inside a folded subsystem is named (HF9-23); the PDF of
not built yet names harness changes that are not committed (HF9-05, D5); the legend of Changed
since… does not say "nothing is removed" beside a removal (HF9-21). The flatsat example and
invented EXAMPLE data only."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtWidgets import QApplication, QFileDialog

import hds.gui.block_file_commands as file_commands
from hds.blocks import FILE_NAME
from hds.gui.block_editor import BlockEditor
from hds.gui.block_highlight import CHANGED, NOT_BUILT, REQUIREMENT, TYPES, Highlight
from hds.gui.main_window import MainWindow

ROOT = Path(__file__).resolve().parents[2]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="Git is not installed")


def git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=EXAMPLE", "-c", "user.email=example@example.invalid", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


def _editor(window: MainWindow, folder: Path) -> BlockEditor:
    assert window.open_project(folder)
    window.tabs.setCurrentWidget(window.system)
    editor = window.system.editor
    assert editor is not None
    return editor


def _save_as(monkeypatch: pytest.MonkeyPatch, target: Path, starts: list[str]) -> None:
    def save(_parent, _title, start, _filter, selected="", *_a, **_k):
        starts.append(start)
        return str(target), selected

    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(save))


def _show(editor: BlockEditor, model: str | None) -> None:
    editor.show_model.setCurrentIndex(editor.show_model.findData(model))


# ---- HF9-10, HF9-09: not built yet names the model shown ---------------------------------------
def test_not_built_names_the_model_shown(
    qapp: QApplication, flatsat: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (flatsat / "W204.yml").unlink()  # IF-9 is not built yet
    (flatsat / "W204.meta.yaml").unlink()
    window = MainWindow()
    editor = _editor(window, flatsat)
    _show(editor, "Flatsat")
    editor.set_highlight(Highlight(NOT_BUILT))
    monkeypatch.setattr(editor, "ask_highlighted_picture", lambda _what, empty=False: True)
    _save_as(monkeypatch, tmp_path / "open.svg", [])
    out = editor.export_picture()
    assert out is not None
    assert "Highlight: not built yet for Flatsat, " in out.read_text(encoding="utf-8")
    assert "not built yet for Flatsat" in editor.head_text()
    _show(editor, None)  # the plan: every model
    assert "Highlight: not built yet for every model, " in editor.highlight_text()
    # FM: no block of the flatsat is planned for it, so no count that reads "all built"
    _show(editor, "FM")
    text = editor.highlight_text()
    assert "no block is planned for FM" in text and " of 16 links" not in text
    window.close()


# ---- HF9-22, HF9-08: Export subsystem picture… asks and counts its page ------------------------
def test_the_subsystem_picture_asks_for_the_highlight_and_counts_its_page(
    qapp: QApplication, flatsat: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = MainWindow()
    editor = _editor(window, flatsat)
    editor.set_highlight(Highlight(TYPES, ("power",)))
    asked: list[str] = []

    def ask(what: str, empty: bool = False) -> bool:
        asked.append(what)
        return True

    monkeypatch.setattr(editor, "ask_highlighted_picture", ask)
    starts: list[str] = []
    _save_as(monkeypatch, tmp_path / "aocs.svg", starts)
    out = editor.export_subsystem_picture("AOCS")
    assert out is not None and asked == ["power"]
    assert Path(starts[0]).name == "system.blocks.AOCS.highlight-power.svg"
    text = out.read_text(encoding="utf-8")
    assert "Highlight: power, 2 of 4 links on this page (8 of 16 in the diagram)" in text
    # the plain one, as before
    plain = editor.export_subsystem_picture("AOCS", tmp_path / "plain.svg")
    assert plain is not None and "Highlight:" not in plain.read_text(encoding="utf-8")
    window.close()


# ---- HF9-23: a lit link inside a folded subsystem is named -------------------------------------
def test_a_lit_link_inside_a_fold_is_named(qapp: QApplication, flatsat: Path) -> None:
    window = MainWindow()
    editor = _editor(window, flatsat)
    editor.set_highlight(Highlight(REQUIREMENT, requirement="REQ-FS-031"))
    assert "1 inside folded AOCS" in editor.highlight_text()
    window.close()


# ---- HF9-05 (D5): the PDF of not built yet names harness changes not committed ----------------
@needs_git
def test_the_not_built_pdf_names_harness_changes_not_committed(
    qapp: QApplication, flatsat: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    git(flatsat, "init", "-q")
    git(flatsat, "add", ".")
    git(flatsat, "commit", "-q", "-m", "baseline")
    (flatsat / "W204.yml").unlink()
    (flatsat / "W204.meta.yaml").unlink()
    seen: list[str] = []
    real = file_commands.write_pdf

    def spy(*args: Any, **kwargs: Any) -> Any:
        seen.append(args[5])
        return real(*args, **kwargs)

    monkeypatch.setattr(file_commands, "write_pdf", spy)
    window = MainWindow()
    editor = _editor(window, flatsat)
    editor.set_highlight(Highlight(NOT_BUILT))
    assert editor.export_picture(tmp_path / "open.pdf", highlighted=True) is not None
    assert editor.export_picture(tmp_path / "whole.pdf", highlighted=False) is not None
    assert "+ changes not committed" in seen[0]
    assert "changes not committed" not in seen[1]  # the whole diagram reads no harness
    window.close()


# ---- HF9-21: Changed since… names a removal once -----------------------------------------------
@needs_git
def test_changed_since_with_a_removal_does_not_say_nothing_is_removed(
    qapp: QApplication, flatsat: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    git(flatsat, "init", "-q")
    git(flatsat, "add", ".")
    git(flatsat, "commit", "-q", "-m", "baseline")
    git(flatsat, "tag", "v1")
    text = (flatsat / FILE_NAME).read_text(encoding="utf-8")
    at = text.index("- {id: IF-16,")
    end = text.index("}\n", at) + 2  # the link with its second line
    (flatsat / FILE_NAME).write_text(text[:at] + text[end:], encoding="utf-8")
    window = MainWindow()
    editor = _editor(window, flatsat)
    assert editor.highlight_changed("v1")
    assert editor.highlight == Highlight(CHANGED, rev="v1")
    assert "removed: IF-16" in editor.highlight_text()  # the head names it
    out = editor.export_picture(tmp_path / "changes.svg", highlighted=True)
    assert out is not None
    svg = out.read_text(encoding="utf-8")
    assert "nothing is removed" not in svg
    assert "unchanged since v1" in svg
    assert svg.count("IF-16") == 1  # named once, in the row of the marks
    window.close()
