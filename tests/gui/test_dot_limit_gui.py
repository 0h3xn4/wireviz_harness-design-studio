# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R200 in the Workbench: when Graphviz `dot` does not answer, the Export and Export project
windows name the harness, say what to do and turn their button into Try again; the Preview says
that the picture was not drawn instead of going quiet. A stand-in `dot` that never answers takes
the place of `dot` (as in tests/test_dot_limit.py)."""

from __future__ import annotations

import shutil
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from hds import dot_limit
from hds.gui import graphviz_check
from hds.gui import strings as S
from hds.gui.commands import DocStore
from hds.gui.main_window import MainWindow
from hds.gui.preview_pane import PreviewPane

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "tests" / "fixtures" / "project"
needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")
LIMIT = 3.0
STAND_IN = """
import os, subprocess, sys, time

if os.environ["HDS_DOT_STAND_IN"] == "hang":
    time.sleep(120)
    sys.exit(0)
sys.exit(subprocess.run(["dot", *sys.argv[1:]]).returncode)
"""


@pytest.fixture
def stand_in(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    from graphviz.backend import dot_command

    script = tmp_path / "stand_in_dot.py"
    script.write_text(STAND_IN, encoding="utf-8")
    real = dot_command.command

    def command(*args: object, **kwargs: object) -> list[str]:
        cmd = real(*args, **kwargs)  # type: ignore[arg-type]
        return [sys.executable, str(script), *map(str, cmd[1:])]

    monkeypatch.setattr(dot_command, "command", command)
    monkeypatch.setattr(dot_limit, "limit", lambda _size=0: LIMIT)  # also in worker threads
    monkeypatch.setenv("HDS_DOT_STAND_IN", "hang")
    yield


@needs_dot
def test_the_export_window_names_the_harness_and_offers_try_again(
    window: MainWindow, tmp_path: Path, stand_in: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    shutil.copytree(PROJECT, tmp_path / "work")
    window.open_file(tmp_path / "work" / "W001.yml")
    dialog = window.show_export()
    dialog.folder.edit.setText(str(tmp_path / "out"))
    monkeypatch.setenv("HDS_DOT_STAND_IN", "dot")  # an export before, with its drawing
    first = dialog.export(wait=True)
    assert first is not None and first.ok
    monkeypatch.setenv("HDS_DOT_STAND_IN", "hang")
    result = dialog.export(wait=True)
    assert result is not None and result.dot_stopped and not result.ok
    text = dialog.outcome.text() + "\n" + "\n".join(dialog._lines)
    shown = " ".join(text.split())
    assert (
        "W001.yml: Graphviz dot did not finish in 3 s and was stopped. Try again; if it happens "
        "again, see Troubleshooting in the user manual." in shown
    ), shown
    # the drawing of the export before is still in the folder: the window names it (CHKH-04)
    assert result.old_drawing and " ".join(result.old_drawing.split()) in shown
    assert "W001.svg, W001.png, W001.html and W001.bom.tsv in" in shown
    assert dialog.export_button.text() == S.EXPORT_TRY_AGAIN == "Try again"
    monkeypatch.setenv("HDS_DOT_STAND_IN", "dot")  # dot answers now
    again = dialog.export(wait=True)
    assert again is not None and again.ok and not again.dot_stopped
    assert dialog.export_button.text() == S.EXPORT
    assert (tmp_path / "out" / "W001.svg").is_file()


@needs_dot
def test_the_project_export_ticks_the_stopped_harness_for_try_again(
    window: MainWindow, tmp_path: Path, stand_in: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    for name in ("W002", "W003", "W004"):  # one harness, so that the test stays short
        for suffix in (".yml", ".meta.yaml"):
            (folder / f"{name}{suffix}").unlink()
    dialog = window.show_export_project()
    dialog._timer.stop()
    dialog.folder.edit.setText(str(folder))
    dialog._timer.stop()
    dialog.refresh(wait=True)
    done = dialog.export(wait=True)
    assert done is not None and done[0].result is not None and done[0].result.dot_stopped
    assert any(
        line.startswith("W001.yml: ") and "Graphviz dot did not finish in 3 s" in line
        for line in dialog.summary.toPlainText().splitlines()
    )
    dialog.wait()  # the list read again after the export
    assert [i.file for i in dialog.chosen()] == ["W001.yml"]
    assert dialog.export_button.text() == "Try again: export 1 harness"
    monkeypatch.setenv("HDS_DOT_STAND_IN", "dot")
    again = dialog.export(wait=True)
    assert again is not None and not again[0].failed
    dialog.wait()
    assert dialog.export_button.text().startswith("Export ")


@needs_dot
def test_the_preview_says_the_picture_was_not_drawn(
    qtbot: Any, store: DocStore, stand_in: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(graphviz_check, "dot_available", lambda **_kw: True)
    pane = PreviewPane(store)
    qtbot.addWidget(pane)
    pane.resize(600, 400)
    pane.show()
    store.apply("add", lambda d: d.add_connector("J1", "1-3"))
    with qtbot.waitSignal(pane.rendered, timeout=int(LIMIT * 1000) + 15_000):
        pane.refresh()
    assert pane.last_svg == ""
    assert pane.message_label.text() == S.PREVIEW_DOT_STOPPED.format(seconds="3")
    assert pane.message_label.text().startswith(
        "Picture not drawn: Graphviz dot did not finish in 3 s and was stopped."
    )
