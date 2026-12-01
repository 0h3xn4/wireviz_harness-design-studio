# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
# mypy: disable-error-code="no-untyped-def,no-untyped-call"
"""REQ-REACH-02 (5.2.0, pull request 9; `docs/ait/DESIGN_5.2_EVERY_FEATURE_REACHABLE.md` section 8):
*a role hides tools, never places*. For each of the three roles, with Quick mode off and on, on a
copy of `full-connectors`:

1. every area of `areas.AREAS` is on the rail or has a visible Go entry, and triggering each Go
   entry shows its area;
2. every Go entry is in the command palette (Ctrl+K);
3. every action a role leaves out of its menus is an action of the window, so the palette lists it
   as soon as the state that enables it is made (checked here for the ones enabled after a device
   is selected);
4. no Go entry of an area is in the hidden list of any role.

`tests/test_ui_role_pages.py` keeps the check that every Go entry is shown in every role."""

from pathlib import Path

import pytest

pytest.importorskip("PySide6")
pytestmark = pytest.mark.gui

from PySide6.QtGui import QAction  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from harness_design_studio.core import templates  # noqa: E402
from harness_design_studio.gui import areas  # noqa: E402
from harness_design_studio.gui.roles import ROLES  # noqa: E402
from tests.gui_helpers import hold_drc, make_window  # noqa: E402


@pytest.fixture
def win(qtbot, tmp_path: Path):
    folder = tmp_path / "fc"
    templates.create_project(folder, "full-connectors")
    w = make_window(tmp_path)
    qtbot.addWidget(w)
    assert w.open_project(folder)
    hold_drc(w)
    QApplication.processEvents()
    return w


def _action(win, name: str) -> QAction:
    act = next((a for a in win.findChildren(QAction) if a.objectName() == name), None)
    assert isinstance(act, QAction), name
    return act


def test_no_go_entry_is_hidden_by_any_role() -> None:
    go = {name for names in areas.GO_ACTIONS.values() for name in names}
    for role, hidden in areas.HIDDEN_ACTIONS.items():
        assert not go & set(hidden), (role, sorted(go & set(hidden)))
    assert set(areas.GO_ACTIONS) == set(areas.KEYS)


def test_every_go_entry_opens_its_area_in_every_role_quick_or_not(win) -> None:
    for role in ROLES:
        for quick in (False, True):
            win.set_role(role)
            if win.quick_on() != quick:
                win.act_quick.trigger()
            QApplication.processEvents()
            labels = {e.label for e in win.palette_entries()}
            for key, names in areas.GO_ACTIONS.items():
                for name in names:
                    act = _action(win, name)
                    assert act.isEnabled(), (role, quick, name)
                    assert act.text().replace("&", "") in labels, (role, quick, name)
                    win.set_area("settings" if key != "settings" else "home")
                    act.trigger()
                    QApplication.processEvents()
                    assert win.area() == key, (role, quick, name, win.area())


def test_every_action_a_role_hides_is_in_the_palette_once_it_is_enabled(win) -> None:
    window_actions = {a.objectName() for a in win.actions()}
    unit = next(iter(sorted(win.ctl.project.units)))
    for role in ROLES:
        win.set_role(role)
        win.set_area("model")
        win.ctl.select("unit", unit)
        QApplication.processEvents()
        labels = {e.label for e in win.palette_entries()}
        for name in areas.HIDDEN_ACTIONS[role]:
            if not name.startswith("act-"):
                continue  # a submenu: its actions are listed one by one
            assert name in window_actions, (role, name)
            act = _action(win, name)
            if act.isEnabled() and act.text():
                assert act.text().replace("&", "") in labels, (role, name)
