# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R-BLD-30: the Workbench reads the focus of its own window, not the focus of the active window,
so an edit that ends while another program is active (Alt+Tab while typing) keeps the focus in
the Inspector; R-BLD-29: the set-up of an X server per test
process."""

from __future__ import annotations

from typing import Any

import conftest  # the conftest of tests/gui (pytest puts its folder on sys.path)
import pytest
from PySide6.QtWidgets import QApplication, QLineEdit, QWidget

from hds.gui.main_window import MainWindow
from hds.yaml_writer import HarnessDoc


def _two(window: MainWindow) -> None:
    def build(d: HarnessDoc) -> None:
        d.add_connector("J1", "1-4")
        d.add_connector("J2", "1-4")
        d.add_wire(("J1", "1"), ("J2", "1"))

    window.store.apply("Set up", build)
    window.store.undo_stack.clear()


def _other_program(qtbot: Any) -> QWidget:
    """Another active window: the Workbench window is not active any more."""
    other = QWidget()
    qtbot.addWidget(other)
    other.show()
    other.activateWindow()
    qtbot.waitUntil(other.isActiveWindow)
    return other


def test_a_rename_while_the_window_is_not_active_keeps_the_focus_in_the_panel(
    qtbot: Any, window: MainWindow
) -> None:
    _two(window)
    window.store.select(["conn:J1"])
    _other_program(qtbot)
    assert not window.isActiveWindow()
    name = window.inspector.editors["id"]
    assert isinstance(name, QLineEdit)
    name.setFocus()  # the focus of the window that is not active
    assert QApplication.focusWidget() is not name and window.focusWidget() is name
    name.setText("X1")
    assert window.inspector.set_value("id", "X1")  # the field lost the focus to the other window
    assert window.store.selection == ["conn:X1"]
    assert window.focusWidget() is window.inspector.editors["id"]  # the new field, not the canvas


def test_an_x_server_per_test_process_only_when_asked_under_xcb_in_a_worker(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked = {"HDS_XVFB_PER_WORKER": "1", "QT_QPA_PLATFORM": "xcb", "PYTEST_XDIST_WORKER": "gw0"}
    for key in asked:
        env = {k: v for k, v in asked.items() if k != key}
        assert conftest.own_x_server(env) is None and "DISPLAY" not in env
    assert conftest.own_x_server({**asked, "QT_QPA_PLATFORM": "offscreen"}) is None
    monkeypatch.setattr(conftest.shutil, "which", lambda _name: None)
    env = dict(asked)
    assert conftest.own_x_server(env) is None and "DISPLAY" not in env  # no Xvfb: as before
