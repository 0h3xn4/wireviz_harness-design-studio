"""The program starts with an empty project, never with an example (feedback of 2026-12-07).

The other GUI tests start their windows with the built-in sample (tests/conftest.py); this one
sets `MainWindow.start_with_sample` back to the value of the program."""

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from harness_design_studio.gui.main_window import MainWindow  # noqa: E402
from tests.gui_helpers import make_window  # noqa: E402

PROGRAM_VALUE = MainWindow.start_with_sample  # read at import, before the fixture of conftest


@pytest.fixture
def win(qtbot, tmp_path, monkeypatch):  # type: ignore[no-untyped-def]
    monkeypatch.setattr(MainWindow, "start_with_sample", PROGRAM_VALUE)
    w = make_window(tmp_path, first_run=True)
    qtbot.addWidget(w)
    return w


def test_the_program_does_not_start_with_an_example() -> None:
    assert PROGRAM_VALUE is False


def test_a_new_window_holds_an_empty_project_that_is_not_saved(win) -> None:  # type: ignore[no-untyped-def]
    win.show_landing()  # the start of the program (`app.main`)
    QApplication.processEvents()
    c = win.ctl
    assert not c.project.units and not c.project.interfaces
    assert c.sample is False and c.root is None and not c.read_only
    assert not win.banner.isVisible()  # no "this is the sample" notice


def test_the_empty_project_takes_a_first_device_at_once(win) -> None:  # type: ignore[no-untyped-def]
    win.show_landing()
    win._show_area("model", tab="diagram")  # the person goes to the diagram without opening
    QApplication.processEvents()
    assert not win.landing()
    uid = win.ctl.add_device_quick("Test box")
    assert uid is not None and list(win.ctl.project.units) == [uid]


def test_the_sample_is_still_one_click_away(win) -> None:  # type: ignore[no-untyped-def]
    win.ctl.open_sample()
    assert win.ctl.sample and win.ctl.project.units
