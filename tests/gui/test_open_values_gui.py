# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The count of the values still to fill in in the head of the System tab (roadmap R157):
`359 values to fill in` while the head shows the status of the links, counted
one harness at a time in idle time, each again only when it changed; a plain count, the same as
`drc --project --to-fill-in`. All values are EXAMPLE data."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.open_values import read_open_values

PROJECT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "project"


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    out = tmp_path / "project"
    shutil.copytree(PROJECT, out)
    return out


def _open(folder: Path, qtbot: object) -> BlockEditor:
    editor = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(editor)  # type: ignore[attr-defined]
    editor.load()
    editor.show()
    QApplication.processEvents()
    return editor


def _show_all(editor: BlockEditor) -> None:
    editor.show_model.setCurrentIndex(editor.show_model.findData(""))
    QApplication.processEvents()


def _counted(editor: BlockEditor, qtbot: object) -> str:
    """The head once the count is made (not while it says how far the count is, PERF-04)."""
    qtbot.waitUntil(  # type: ignore[attr-defined]
        lambda: "to fill in" in editor.counts.text() and "counting" not in editor.counts.text(),
        timeout=20000,
    )
    return editor.counts.text()


def test_the_head_counts_the_values_to_fill_in_as_the_command_does(
    folder: Path, qtbot: object
) -> None:
    editor = _open(folder, qtbot)
    # not counted yet: the plans are counted in idle time, and the head says so (PERF-04)
    assert not re.search(r"\d+ values? to fill in", editor.counts.text())
    _show_all(editor)
    assert editor.verification is not None
    n = read_open_values(folder).values
    want = S.BLK_TO_FILL[1].format(n=n)
    assert _counted(editor, qtbot).endswith(" · " + want)
    assert want == "359 values to fill in"  # where the list is: the tooltip (VIS8-01)


def test_the_count_follows_a_value_given_and_counts_only_the_changed_harness(
    folder: Path, qtbot: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    editor = _open(folder, qtbot)
    _show_all(editor)
    _counted(editor, qtbot)
    import hds.gui.fill_count as fc

    counted: list[str] = []
    real = fc.count_values
    monkeypatch.setattr(fc, "count_values", lambda v: counted.append(v.name) or real(v))
    side = folder / "W001.meta.yaml"
    text = side.read_text(encoding="utf-8")
    side.write_text(
        text.replace('"1": {twisted_group: TP1}', '"1": {twisted_group: TP1, strip_a_mm: 4}'),
        encoding="utf-8",
    )
    editor.read_harnesses()
    editor._update_head()
    assert editor._fill is not None
    editor._fill.finish()
    editor._update_head()
    assert counted == ["W001"]  # read again only the harness that changed (R55)
    assert editor.counts.text().endswith(S.BLK_TO_FILL[1].format(n=357))


def test_the_head_tooltip_says_the_mate_values_are_not_counted(folder: Path, qtbot: object) -> None:
    """R-GAPF-07 (CHK-01): while the head shows the count, its tooltip says that the Expected
    values of the sheet Mate are not counted."""
    editor = _open(folder, qtbot)
    _show_all(editor)
    _counted(editor, qtbot)
    editor._update_head()
    assert S.SYS_TO_FILL_TIP in editor.counts.toolTip()
    assert "Not counted: the Expected values of the sheet Mate" in S.SYS_TO_FILL_TIP


def test_a_harness_whose_plan_fails_is_named_not_counted_as_zero(
    folder: Path, qtbot: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-GAPF-10 (CHK-07): a harness whose plan cannot be built is not a 0 in the head: the
    head names it as not counted."""
    import hds.gui.fill_count as fc

    real = fc.count_values

    def fails(view: object) -> int:
        if getattr(view, "name", "") == "W002":
            raise ValueError("no plan")
        return real(view)  # type: ignore[arg-type]

    monkeypatch.setattr(fc, "count_values", fails)
    editor = _open(folder, qtbot)
    _show_all(editor)
    text = _counted(editor, qtbot)
    assert text.endswith(
        S.BLK_TO_FILL[1].format(n=359 - 89) + " " + S.BLK_TO_FILL_FAILED.format(names="W002.yml")
    )


def test_a_harness_that_cannot_be_read_is_said_in_the_head(folder: Path, qtbot: object) -> None:
    """R-GAPF-10 (CHK-05): while a harness of the folder cannot be read, the head says that the
    values to fill in are not counted and which harness, instead of showing no count."""
    (folder / "W002.yml").write_text("connectors: [x\n", encoding="utf-8")
    editor = _open(folder, qtbot)
    _show_all(editor)
    want = S.BLK_TO_FILL_UNREAD.format(name="W002.yml")
    assert want == "values to fill in: not counted (W002.yml cannot be read)"
    assert editor.counts.text().endswith(" · " + want)


def test_the_head_says_how_far_the_count_is_while_it_counts(folder: Path, qtbot: object) -> None:
    """R-PERF-30 (PERF-04): until every harness is counted, the head says that the values to
    fill in are being counted and how far, so that the count not made yet does not look like
    no value to fill in (the head shows no count for 0)."""
    editor = _open(folder, qtbot)
    _show_all(editor)
    n = len(editor.views or [])
    assert n == 3
    first = editor.counts.text()
    assert any(first.endswith(" · " + S.BLK_TO_FILL_COUNTING.format(k=k, n=n)) for k in range(n))
    assert re.search(r" · values to fill in: counting \([0-2] of 3\)$", first), first
    seen = {first}

    def more() -> bool:
        seen.add(editor.counts.text())
        return bool(re.search(r"\d+ values? to fill in", editor.counts.text()))

    qtbot.waitUntil(more, timeout=20000)  # type: ignore[attr-defined]
    assert all("not counted" not in t for t in seen)
    assert editor.counts.text().endswith(" · " + S.BLK_TO_FILL[1].format(n=359))


def test_the_count_goes_before_the_open_harness(folder: Path, qtbot: object) -> None:
    """R-PERF-30: the count, and how far it is while counting, go before the open harness, which
    stays the end of the head that a narrow window shortens in the middle (VIS7-15)."""
    editor = _open(folder, qtbot)
    editor.set_open_harness("W001.yml")
    _show_all(editor)
    last = " · " + S.BLK_OPEN_HARNESS.format(name="W001.yml")
    text = editor.counts.text()
    assert re.search(r" · values to fill in: counting \([0-2] of 3\)" + re.escape(last), text)
    qtbot.waitUntil(
        lambda: bool(re.search(r"\d+ values? to fill in", editor.counts.text())), timeout=20000
    )  # type: ignore[attr-defined]
    assert editor.counts.text().endswith(" · " + S.BLK_TO_FILL[1].format(n=359) + last)
