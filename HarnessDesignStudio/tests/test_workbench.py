# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The Workbench: the default screen since 5.4.0 (design of 5.4.0, part B; decision D-278).

The other GUI tests run the full window (tests/conftest.py sets `workbench_default` to False);
these tests set the value of the program back."""

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import (  # noqa: E402
    QAbstractButton,
    QApplication,
    QComboBox,
    QLineEdit,
    QTabBar,
)

from harness_design_studio.gui import strings  # noqa: E402
from harness_design_studio.gui.main_window import MainWindow  # noqa: E402
from tests.gui_helpers import make_window  # noqa: E402

PROGRAM_DEFAULT = MainWindow.workbench_default  # read at import, before the fixture of conftest
SCREEN_BUDGET = 25  # design of 5.4.0, 3.3 and 9.1: a new control on the Workbench replaces one


@pytest.fixture
def win(qtbot, tmp_path, monkeypatch):  # type: ignore[no-untyped-def]
    monkeypatch.setattr(MainWindow, "workbench_default", PROGRAM_DEFAULT)
    monkeypatch.setattr(MainWindow, "start_with_sample", False)
    w = make_window(tmp_path)
    qtbot.addWidget(w)
    w._show_area("model", tab="diagram")
    QApplication.processEvents()
    return w


def visible_controls(win) -> list[str]:  # type: ignore[no-untyped-def]
    """Every control a person sees and can use: buttons, fields, lists to pick from, each tab of
    a visible tab bar, and each title of the menu bar."""
    names: list[str] = []
    for kind in (QAbstractButton, QLineEdit, QComboBox):
        for w in win.findChildren(kind):
            if w.isVisibleTo(win) and w.isEnabled() and w.window() is win:
                if isinstance(w, QLineEdit) and isinstance(w.parent(), QComboBox):
                    continue  # (the field of an editable list is the list)
                names.append(f"{type(w).__name__}:{w.objectName() or w.text()}")
    for bar in win.findChildren(QTabBar):
        if bar.isVisibleTo(win) and bar.window() is win:
            names += [f"tab:{bar.tabText(i)}" for i in range(bar.count()) if bar.isTabVisible(i)]
    names += [f"menu:{a.text()}" for a in win.menuBar().actions() if a.isVisible()]
    return names


def test_the_workbench_is_the_default_of_the_program() -> None:
    assert PROGRAM_DEFAULT is True


def test_a_new_window_opens_on_the_workbench(win) -> None:  # type: ignore[no-untyped-def]
    assert win.workbench_on()
    assert win.wb_add_btn.isVisibleTo(win) and win.wb_wire_btn.isVisibleTo(win)
    assert win.quick_btn.text() == strings.QUICK_INDICATOR  # "Full tool"
    assert not win.role_btn.isVisibleTo(win)
    assert not win.mode_guided.isVisibleTo(win) and not win.mode_expert.isVisibleTo(win)
    assert [a.text() for a in win.menuBar().actions()] == [
        strings.M_FILE,
        strings.M_EDIT,
        strings.M_VIEW,
        strings.M_HELP,
    ]


def test_the_empty_workbench_keeps_to_the_screen_budget(win) -> None:  # type: ignore[no-untyped-def]
    controls = visible_controls(win)
    assert len(controls) <= SCREEN_BUDGET, "\n".join(controls)


def test_the_workbench_lists_devices_and_harnesses_only(win) -> None:  # type: ignore[no-untyped-def]
    tree = win.project_tree
    assert tree.root_listed("units") and tree.root_listed("harnesses")
    for key in ("links", "interfaces", "parts", "interface_types", "config", "imports"):
        assert not tree.root_listed(key), key


def test_the_empty_diagram_shows_the_three_steps(win) -> None:  # type: ignore[no-untyped-def]
    assert strings.WB_FIRST_TITLE in win.view.empty.text()
    win.ctl.add_device_quick("DUT")
    assert win.view.empty.text() == strings.WB_NO_WIRES


def test_a_device_shows_its_name_and_connectors_only(win) -> None:  # type: ignore[no-untyped-def]
    uid = win.ctl.add_device_quick("Breakout box")
    win.ctl.select("unit", uid)
    QApplication.processEvents()
    assert "id" in win.props.fields and "name" in win.props.fields
    assert win.props.findChild(QComboBox, "unit-side") is None
    assert win.props.findChild(QComboBox, "unit-kind") is None


def test_full_tool_gives_back_the_window_of_5_3_and_the_choice_is_kept(win, tmp_path) -> None:  # type: ignore[no-untyped-def]
    before = len(visible_controls(win))
    win.quick_btn.click()
    QApplication.processEvents()
    assert not win.workbench_on()
    assert win.role_btn.isVisibleTo(win)
    assert not win.wb_add_btn.isVisibleTo(win)
    assert win.quick_btn.text() == strings.WORKBENCH_INDICATOR
    assert strings.M_GO in [a.text() for a in win.menuBar().actions()]
    assert win.project_tree.root_listed("interfaces")
    assert len(visible_controls(win)) > before
    assert win.settings.value("ui/workbench", True, bool) is False
    win.quick_btn.click()  # and back
    QApplication.processEvents()
    assert win.workbench_on() and not win.role_btn.isVisibleTo(win)


def test_every_feature_stays_in_ctrl_k_on_the_workbench(win) -> None:  # type: ignore[no-untyped-def]
    titles = " | ".join(e.label for e in win.palette_entries())
    for act in (win.act_generate, win.act_export, win.act_check, win.act_go_next):
        assert act.text().replace("&", "") in titles, act.text()


def test_the_empty_workbench_offers_two_equal_starts(win) -> None:  # type: ignore[no-untyped-def]
    """The owner's question of 2026-12-07: "what if the user does not want to start with a device
    but rather with a harness?" Both starts are on the empty diagram, side by side, one size."""
    win.resize(1440, 900)
    QApplication.processEvents()
    add, harness = win.view.empty_add, win.view.empty_harness
    assert add.isVisibleTo(win) and harness.isVisibleTo(win)
    assert add.width() == harness.width() and add.y() == harness.y()
    assert add.geometry().right() < harness.x()
    assert win.wb_harness_btn.isVisibleTo(win)  # (and in the top bar, next to Add device)
    assert win.act_new_harness in win.menuBar().actions()[1].menu().actions()  # (Edit)


def test_a_harness_first_needs_no_device(win, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(win, "ask_text", lambda *a, **k: "Test lead A")
    win.view.empty_harness.click()
    QApplication.processEvents()
    p = win.ctl.project
    assert not p.units and [h.name for h in p.harnesses.values()] == ["Test lead A"]
    win._show_area("model", tab="diagram")
    QApplication.processEvents()
    assert win.view.empty.text() == strings.WB_HARNESS_ONLY
    assert not win.view.empty_harness.isVisibleTo(win)  # (one start is enough now)
    assert win.view.empty_add.isVisibleTo(win)  # (a device can still come later)


def test_arrange_waits_for_a_device(win) -> None:  # type: ignore[no-untyped-def]
    assert not win.act_arrange.isEnabled()
    assert win.act_arrange.toolTip() == strings.WHY_NOTHING_TO_ARRANGE  # (a reason, not silence)
    win.ctl.add_device_quick("DUT")
    QApplication.processEvents()
    assert win.act_arrange.isEnabled()
