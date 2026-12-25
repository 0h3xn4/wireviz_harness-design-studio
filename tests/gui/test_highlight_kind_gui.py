# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Highlight > Harness kind on the System tab (roadmap R156): one tick per harness kind of the
project, the team's own names; a kind lights the links that its harnesses build and their
blocks, the head counts them and says when a kind builds none, and Export picture… offers the
picture named after the kind. A view only: nothing is saved. The devices are EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QFileDialog

from hds.block_outputs import item_key
from hds.blocks import FILE_NAME
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.block_highlight import HARNESS_KIND, Highlight
from hds.gui.main_window import MainWindow

ROOT = Path(__file__).resolve().parents[2]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


def _editor(window: MainWindow, folder: Path) -> BlockEditor:
    assert window.open_project(folder)
    window.tabs.setCurrentWidget(window.system)
    editor = window.system.editor
    assert editor is not None
    return editor


def _kind_actions(editor: BlockEditor) -> dict[str, object]:
    editor.highlight_menu.aboutToShow.emit()
    assert editor.highlight_kind_menu.menuAction() in editor.highlight_menu.actions()
    return {
        a.objectName().removeprefix("block_highlight_kind_"): a
        for a in editor.highlight_kind_menu.actions()
    }


# ---- R-VIEW-29: Highlight > Harness kind -------------------------------------------------
def test_the_menu_offers_the_kinds_and_lights_the_bench(qapp: QApplication, project: Path) -> None:
    window = MainWindow()
    editor = _editor(window, project)
    before = (project / FILE_NAME).read_bytes()
    acts = _kind_actions(editor)
    assert "Bench" in acts and "Flatsat" in acts and "TVAC" not in acts  # TVAC is hidden
    bench = acts["Bench"]
    assert bench.text() == "Bench (EGSE bench cable)"  # type: ignore[attr-defined]
    assert editor.highlight_kind_menu.title() == S.BLK_HL_KINDS
    bench.trigger()  # type: ignore[attr-defined]
    assert editor.highlight == Highlight(HARNESS_KIND, harness_kind="Bench")
    assert editor.highlight_text() == "Highlight: harness kind Bench, 6 of 16 links"
    assert editor.highlight_button.isChecked()
    assert not editor.canvas.is_faint(item_key("interface", "IF-12"))  # W201 builds it
    assert not editor.canvas.is_faint(item_key("block", "SAS"))
    assert editor.canvas.is_faint(item_key("interface", "IF-1"))  # a flatsat harness
    acts = _kind_actions(editor)
    assert acts["Bench"].isChecked() and not acts["Flatsat"].isChecked()  # type: ignore[attr-defined]
    editor.set_highlight(None)
    assert not editor.canvas.is_faint(item_key("interface", "IF-1"))
    assert (project / FILE_NAME).read_bytes() == before  # a view only
    window.close()


def test_a_kind_without_links_says_so_and_the_picture_names_it(
    qapp: QApplication, project: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = MainWindow()
    editor = _editor(window, project)
    editor.set_highlight(Highlight(HARNESS_KIND, harness_kind="TVAC"))
    assert editor.highlight_text() == (
        "Highlight: harness kind TVAC, 0 of 16 links (no harness of this kind builds a link)"
    )
    editor.set_highlight(Highlight(HARNESS_KIND, harness_kind="Bench"))
    starts: list[str] = []

    def save(_parent, _title, start, _filter, selected="", *_a, **_k):
        starts.append(start)
        return str(tmp_path / "bench.svg"), selected

    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(save))
    monkeypatch.setattr(editor, "ask_highlighted_picture", lambda what, empty=False: True)
    editor.export_picture()
    assert starts and starts[0].endswith("system.blocks.highlight-kind-Bench.svg")
    text = (tmp_path / "bench.svg").read_text(encoding="utf-8")
    assert "Highlight: harness kind Bench, 6 of 16 links" in text
    window.close()


def test_not_known_while_a_harness_cannot_be_read(qapp: QApplication, project: Path) -> None:
    (project / "W999.yml").write_text("connectors: [this is not a harness\n", encoding="utf-8")
    window = MainWindow()
    editor = _editor(window, project)
    editor.set_highlight(Highlight(HARNESS_KIND, harness_kind="Bench"))
    assert editor.highlight_text() == S.BLK_HL_STATE_UNKNOWN.format(what="harness kind Bench")
    assert not editor.canvas.is_faint(item_key("interface", "IF-1"))  # nothing is faint
    assert editor.highlight_faint() is None  # no highlighted picture is offered
    window.close()
