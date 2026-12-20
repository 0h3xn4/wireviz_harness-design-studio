# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 6, batch W7: the Types window made small (VIS6-10) and the change register
window's pattern line and *By* column (VIS6-12).

All values are EXAMPLE data (the flatsat example and invented harnesses)."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtWidgets import QApplication, QWidget

from hds.gui import strings as S
from hds.gui.change_register_dialog import BY, ChangeRegisterDialog
from hds.gui.main_window import MainWindow
from hds.gui.types_dialog import TypesDialog

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"
YML = """\
connectors:
  J1: {pincount: 2}
  J2: {pincount: 2}
cables:
  W1: {wirecount: 1}
connections:
  - [{J1: [1]}, {W1: [1]}, {J2: [1]}]
"""
META = (
    "changes:\n"
    "  - {version: SV001, date: 2026-12-01, by: EXAMPLE AIT lead, text: First issue}\n"
    "  - {version: SV002, date: 2026-12-02, by: EXAMPLE AIT lead, text: Shield added}\n"
    "  - {version: SV003, date: 2026-12-03, by: EXAMPLE, text: Pin 2 added}\n"
)


def _pump(times: int = 10) -> None:
    for _ in range(times):
        QApplication.processEvents()


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    out = tmp_path / "project"
    out.mkdir()
    (out / "W1.yml").write_text(YML, encoding="utf-8")
    (out / "W1.meta.yaml").write_text(META, encoding="utf-8")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    return out


# ---- VIS6-10 ------------------------------------------------------------------------------------
def _overlaps(widgets: list[QWidget]) -> list[tuple[str, str]]:
    """The pairs of shown widgets whose rectangles (in the window) overlap."""
    shown = [w for w in widgets if w.isVisible()]
    out = []
    for i, a in enumerate(shown):
        ra = a.geometry().translated(a.parentWidget().mapTo(a.window(), a.pos()) - a.pos())
        for b in shown[i + 1 :]:
            rb = b.geometry().translated(b.parentWidget().mapTo(b.window(), b.pos()) - b.pos())
            if ra.intersects(rb):
                out.append((a.objectName() or type(a).__name__, b.objectName() or type(b).__name__))
    return out


def test_the_types_window_made_small_lays_nothing_over_the_table(flatsat: Path, qtbot: Any) -> None:
    """VIS6-10: at 560 x 420 the button row covered the third table row and the two prefix rows
    overlapped by 3 px."""
    dialog = TypesDialog(flatsat, flatsat / "config")
    qtbot.addWidget(dialog)
    dialog.present()
    _pump()
    dialog.resize(560, 420)
    _pump()
    assert dialog.add_button.geometry().top() >= dialog.table.geometry().bottom()
    grid = [
        dialog.joint_prefix,
        dialog.joint_prefix_button,
        dialog.splice_prefix,
        dialog.splice_prefix_button,
    ]
    assert _overlaps(grid) == []
    joint, splice = dialog.joint_prefix.geometry(), dialog.splice_prefix.geometry()
    assert splice.top() > joint.bottom()
    assert dialog.harness_box.geometry().bottom() < dialog.section.geometry().top()


# ---- VIS6-12 ------------------------------------------------------------------------------------
def _open(window: MainWindow, folder: Path) -> ChangeRegisterDialog:
    assert window.open_file(folder / "W1.yml")
    window.actions_["change_register"].trigger()
    QApplication.processEvents()
    dialog = window.dialogs["change_register"]
    assert isinstance(dialog, ChangeRegisterDialog)
    _pump()
    return dialog


def test_the_pattern_line_names_the_next_version_not_only_the_format(
    window: MainWindow, folder: Path
) -> None:
    """VIS6-12: the line showed the raw format "New versions: SV{n:03} (…)", which an AIT
    engineer reads as text to type; it names the version a new row gets."""
    dialog = _open(window, folder)
    text = dialog.pattern_label.text()
    assert text.startswith(S.CHG_NEXT_VERSION.format(version="SV004", then="SV005")), text
    assert "SV{n:03}" in text  # the pattern and where it comes from stay, after it
    dialog.add_change()
    _pump()
    assert dialog.pattern_label.text().startswith(
        S.CHG_NEXT_VERSION.format(version="SV005", then="SV006")
    )


def test_by_is_as_wide_as_its_longest_name(window: MainWindow, folder: Path) -> None:
    """VIS6-12: By wrapped "EXAMPLE AIT lead" into two lines at every size, also at 1,920 px."""
    dialog = _open(window, folder)
    dialog.resize(1200, 600)
    _pump()
    table = dialog.table
    width = table.horizontalHeader().sectionSize(BY)
    need = table.fontMetrics().horizontalAdvance("EXAMPLE AIT lead")  # the name of the audit
    assert width >= need + 8, (width, need)
    assert dialog.table.rowHeight(0) < 2 * table.fontMetrics().lineSpacing()  # one line
