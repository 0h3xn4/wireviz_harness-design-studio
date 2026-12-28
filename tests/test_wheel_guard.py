# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""No control of the Workbench escapes the wheel guard (AIT-01, `hds.gui.wheel_guard`).

The guard comes from the style, so a new drop-down, number field, date field or slider is
guarded without a call. These checks fail when someone adds a control that the guard would not
catch: a Qt control kind whose wheel changes a value but that `GUARDED` does not hold, a widget
with a style of its own (the theme style then never polishes it), or a `wheelEvent` of its own
on a class that is not one of the zooming views."""

from __future__ import annotations

import ast
from pathlib import Path

from PySide6 import QtWidgets

from hds.gui.wheel_guard import GUARDED, NOT_GUARDED

ROOT = Path(__file__).resolve().parents[1]
GUI = ROOT / "src" / "hds" / "gui"

# Every Qt widget whose wheel changes its value or its choice (the Qt sources: wheelEvent of
# QComboBox, QAbstractSpinBox and its date/time fields, QAbstractSlider, QCalendarWidget's
# month). QScrollBar only scrolls (NOT_GUARDED). QTabBar switches the page shown and changes no
# value, so it is left as Qt has it.
WHEEL_CHANGES_VALUE = (
    "QComboBox",
    "QFontComboBox",
    "QAbstractSpinBox",
    "QSpinBox",
    "QDoubleSpinBox",
    "QDateTimeEdit",
    "QDateEdit",
    "QTimeEdit",
    "QAbstractSlider",
    "QSlider",
    "QDial",
    "QCalendarWidget",
)
# the views whose own wheelEvent zooms with Ctrl or scrolls; none of them holds a value
ZOOMING_VIEWS = {
    "harness_canvas.py": {"HarnessCanvas"},
    "block_canvas_view.py": {"BlockCanvasView"},
    "overview_view.py": {"OverviewView"},
    "preview_pane.py": {"SvgView"},
    "manual_window.py": {"Page"},
}


def _trees() -> list[tuple[Path, ast.Module]]:
    return [(p, ast.parse(p.read_text(encoding="utf-8"))) for p in sorted(GUI.rglob("*.py"))]


def _qt_widget_names(tree: ast.Module) -> set[str]:
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "PySide6.QtWidgets":
            names |= {a.name for a in node.names}
    return names


def test_every_control_kind_whose_wheel_changes_a_value_is_guarded() -> None:
    """Fails when the Workbench uses a control kind that `GUARDED` does not catch (a calendar,
    say): add it to `GUARDED` in `hds.gui.wheel_guard`."""
    used = set().union(*(_qt_widget_names(t) for _p, t in _trees()))
    for name in WHEEL_CHANGES_VALUE:
        kind = getattr(QtWidgets, name)
        if name in used:
            assert issubclass(kind, GUARDED) and not issubclass(kind, NOT_GUARDED), name
    for name in ("QComboBox", "QSpinBox", "QDoubleSpinBox", "QDateEdit", "QSlider", "QDial"):
        assert issubclass(getattr(QtWidgets, name), GUARDED), name
    assert not issubclass(QtWidgets.QScrollBar, GUARDED) or QtWidgets.QScrollBar in NOT_GUARDED


def test_no_widget_has_a_style_of_its_own() -> None:
    """A widget with its own `setStyle` is not polished by the theme style, so it has no wheel
    guard (nor the keyboard rules of `hds.gui.a11y`). Only the application gets the style."""
    found = []
    for path, tree in _trees():
        for node in ast.walk(tree):
            if not (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "setStyle"
            ):
                continue
            arg = ast.unparse(node.args[0]) if node.args else ""
            if arg.startswith(("Qt.PenStyle.", "Qt.BrushStyle.")):
                continue  # a pen or a brush, not a widget
            if path.name == "manager.py" and ast.unparse(node.func.value) == "app":
                continue  # the application style: hds.gui.theme.manager
            found.append(f"{path.relative_to(ROOT)}:{node.lineno}: {ast.unparse(node)}")
    assert not found, found


def test_only_the_zooming_views_handle_the_wheel_themselves() -> None:
    """Fails when a class gets a `wheelEvent` of its own (a drop-down that takes the wheel back,
    say). The guard filters the wheel before such a method, but a new one must be looked at:
    the wheel scrolls and never changes a value; Ctrl+wheel zooms a view."""
    found: dict[str, set[str]] = {}
    for path, tree in _trees():
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and any(
                isinstance(f, ast.FunctionDef) and f.name == "wheelEvent" for f in node.body
            ):
                found.setdefault(path.name, set()).add(node.name)
    assert found == ZOOMING_VIEWS


def test_the_style_polishes_every_widget_with_the_guard() -> None:
    """The one place that guards: the theme style's polish calls `guard` for every widget."""
    source = (GUI / "theme" / "style.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    polish = next(
        n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "polish"
    )
    calls = {ast.unparse(n.func) for n in ast.walk(polish) if isinstance(n, ast.Call)}
    assert "guard" in calls
