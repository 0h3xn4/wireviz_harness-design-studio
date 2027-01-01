# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R200 and R226 in the Workbench: a drawing whose Graphviz `dot` does not answer is tried once
more by itself (Export, Export project, the Preview, Check), as the command line does. When the
second try stops too, the Export and Export project windows name the harness, say what to do and
turn their button into Try again; the Preview says that the picture was not drawn instead of
going quiet. A stand-in `dot` that never answers, or only on its second run, takes the place of
`dot` (as in tests/test_dot_limit.py)."""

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
from pathlib import Path

mode = os.environ["HDS_DOT_STAND_IN"]
marker = Path(os.environ["HDS_DOT_STAND_IN_MARK"])
with open(marker.with_name("stand_in_calls"), "a", encoding="utf-8") as calls:
    calls.write("dot\\n")  # each start of `dot`, for the count
if mode == "hang" or (mode == "once" and not marker.exists()):
    marker.write_text("started", encoding="utf-8")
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
    monkeypatch.setenv("HDS_DOT_STAND_IN_MARK", str(tmp_path / "stand_in_started"))
    yield


def dot_calls(tmp_path: Path) -> int:
    """How many times the stand-in was started."""
    calls = tmp_path / "stand_in_calls"
    return len(calls.read_text(encoding="utf-8").splitlines()) if calls.is_file() else 0


def reset_calls(tmp_path: Path) -> None:
    for name in ("stand_in_calls", "stand_in_started"):
        (tmp_path / name).unlink(missing_ok=True)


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
    reset_calls(tmp_path)
    result = dialog.export(wait=True)
    assert result is not None and result.dot_stopped and not result.ok
    assert dot_calls(tmp_path) == 2  # the try and the second try of its own (R226)
    text = dialog.outcome.text() + "\n" + "\n".join(dialog._lines)
    shown = " ".join(text.split())
    assert (
        "W001.yml: Graphviz dot did not finish in 3 s and was stopped. It was stopped on a second "
        "try too; see Troubleshooting in the user manual." in shown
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
    assert dot_calls(tmp_path) == 2  # tried once more by itself (R226)
    assert any(
        line.startswith("W001.yml: ")
        and "Graphviz dot did not finish in 3 s" in line
        and "stopped on a second try too" in line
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
    qtbot: Any, store: DocStore, stand_in: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(graphviz_check, "dot_available", lambda **_kw: True)
    pane = PreviewPane(store)
    qtbot.addWidget(pane)
    pane.resize(600, 400)
    pane.show()
    store.apply("add", lambda d: d.add_connector("J1", "1-3"))
    with qtbot.waitSignal(pane.rendered, timeout=int(2 * LIMIT * 1000) + 15_000):
        pane.refresh()
    assert pane.last_svg == ""
    assert dot_calls(tmp_path) == 2  # the message only after the second try (R226)
    assert pane.message_label.text() == S.PREVIEW_DOT_STOPPED.format(seconds="3")
    assert pane.message_label.text().startswith(
        "Picture not drawn: Graphviz dot did not finish in 3 s and was stopped, also on a second "
        "try."
    )


# ---- R226: one try more by itself in the Workbench -----------------------------------------------
@needs_dot
def test_the_export_window_tries_once_more_by_itself(
    window: MainWindow, tmp_path: Path, stand_in: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-DOT-12: a single stop needs no click: the export draws once more and is complete; the
    result says that it tried again, and the button stays Export again."""
    shutil.copytree(PROJECT, tmp_path / "work")
    window.open_file(tmp_path / "work" / "W001.yml")
    dialog = window.show_export()
    dialog.folder.edit.setText(str(tmp_path / "out"))
    monkeypatch.setenv("HDS_DOT_STAND_IN", "once")
    result = dialog.export(wait=True)
    assert result is not None and result.ok and not result.dot_stopped
    assert dot_calls(tmp_path) >= 2  # the stopped try, then the pictures of the second
    assert result.dot_retried == (
        "Graphviz dot did not finish in 3 s and was stopped. Trying W001.yml once more."
    )
    assert result.dot_retried in result.warnings
    assert dialog.export_button.text() != S.EXPORT_TRY_AGAIN
    assert (tmp_path / "out" / "W001.svg").is_file()
    assert (tmp_path / "out" / "W001.provenance.json").is_file()  # the outputs are current


@needs_dot
def test_the_project_export_tries_once_more_by_itself(
    window: MainWindow, tmp_path: Path, stand_in: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    for name in ("W002", "W003", "W004"):
        for suffix in (".yml", ".meta.yaml"):
            (folder / f"{name}{suffix}").unlink()
    dialog = window.show_export_project()
    dialog._timer.stop()
    dialog.folder.edit.setText(str(folder))
    dialog._timer.stop()
    dialog.refresh(wait=True)
    monkeypatch.setenv("HDS_DOT_STAND_IN", "once")
    done = dialog.export(wait=True)
    assert done is not None and done[0].result is not None
    assert not done[0].failed and not done[0].result.dot_stopped and done[0].result.dot_retried
    assert dot_calls(tmp_path) >= 2  # the stopped try, then the pictures of the second
    dialog.wait()
    assert not dialog.export_button.text().startswith("Try again")


def test_the_project_export_tries_once_only_after_two_harnesses_stopped_twice(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """As `export --project` (CHKH-02): after DOT_RETRY_HARNESSES harnesses whose drawing was
    stopped on both tries, the rest are tried once, so a `dot` that never answers costs one
    wait per harness from then on."""
    from hds.gui import project_export_dialog as ped
    from hds.project_export import DOT_RETRY_HARNESSES

    asked: list[bool] = []

    class _Result:
        dot_stopped = True

    class _Done:
        result = _Result()

    def export_item(item: object, **kwargs: Any) -> _Done:
        retry = kwargs["dot_retry"]  # asked when the dot stops (SPD-07: harnesses in threads)
        asked.append(retry() if callable(retry) else retry)
        return _Done()

    class _Relay:
        class _Sig:
            def emit(self, *args: object) -> None:
                pass

        step = done = _Sig()

    class _Listing:
        config = None

    class _Item:
        file = "W001.yml"
        stem = "W001"
        out_dir = tmp_path  # the run locks it (V645-S-05)
        readable = True

    monkeypatch.setattr(ped, "export_item", export_item)
    job = ped._ExportJob(_Relay(), _Listing(), [_Item()] * 4, force=False)  # type: ignore[arg-type]
    job.run()
    assert DOT_RETRY_HARNESSES == 2
    assert asked == [True, True, False, False]


@needs_dot
def test_the_preview_tries_once_more_by_itself(
    qtbot: Any, store: DocStore, stand_in: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """R-DOT-13: a single stop draws the picture on the second try, with no message."""
    monkeypatch.setattr(graphviz_check, "dot_available", lambda **_kw: True)
    monkeypatch.setenv("HDS_DOT_STAND_IN", "once")
    pane = PreviewPane(store)
    qtbot.addWidget(pane)
    pane.resize(600, 400)
    pane.show()
    store.apply("add", lambda d: d.add_connector("J1", "1-3"))
    with qtbot.waitSignal(pane.rendered, timeout=int(2 * LIMIT * 1000) + 15_000):
        pane.refresh()
    assert pane.last_svg.lstrip().startswith(("<?xml", "<svg"))
    assert dot_calls(tmp_path) == 2
    assert "Picture not drawn" not in pane.message_label.text()


@needs_dot
def test_a_preview_drawing_no_longer_wanted_is_not_tried_again(
    stand_in: None, tmp_path: Path
) -> None:
    """A newer document waits: the stopped drawing of the old one is not drawn once more, the
    newer one is drawn next anyway."""
    from hds.gui import preview_pane as pp
    from hds.yaml_writer import HarnessDoc

    got: list[tuple[int, object, str]] = []

    class _Sig:
        def emit(self, generation: int, drawn: object, problem: str, warnings: list) -> None:
            got.append((generation, drawn, problem))

    class _Relay:
        done = _Sig()

    doc = HarnessDoc()
    doc.add_connector("J1", "1-3")
    job = pp._Job(_Relay(), 7, doc.wireviz_data(), None, wanted=lambda: False)  # type: ignore[arg-type]
    job.run()
    assert dot_calls(tmp_path) == 1
    assert got and got[0][0] == 7 and got[0][2].startswith("Picture not drawn")


@needs_dot
def test_check_draws_once_more_by_itself(
    qtbot: Any, stand_in: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Check: the drawing of the rule `pdf-text-size` is tried once more by itself too."""
    from hds.adapter import load_harness
    from hds.gui import check_dialog as cd

    flatsat = tmp_path / "flatsat"
    shutil.copytree(ROOT / "src" / "hds" / "examples" / "flatsat", flatsat)
    view = load_harness(flatsat / "W101.yml", None, flatsat / "config")
    monkeypatch.setenv("HDS_DOT_STAND_IN", "once")
    got: list[object] = []

    class _Sig:
        def emit(self, view: object, stopped: object) -> None:
            got.append(stopped)

    class _Relay:
        done = _Sig()

    cd._DrawJob(_Relay(), view).run()  # type: ignore[arg-type]
    assert got == [None] and dot_calls(tmp_path) == 2
