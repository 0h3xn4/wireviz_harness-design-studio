# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 7, batch L1 (R-HFF-20 to R-HFF-22): the change register window.

A paste never removes a row (HF7-02, D2); a paste that worked says so (HF7-15); the window
names the version pattern in use and where it comes from, and says when a typed version does not
follow it (HF7-06); Add change prefills the latest WireViz revision (HF7-05); F1 opens *Record
what changed* (HF7-19). Each test fails before the fix. All values are EXAMPLE data (a copy of
the flatsat example: W201 has the register SV001, SV002 and the kind Bench)."""

from __future__ import annotations

import datetime
import json
import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from hds.gui import strings as S
from hds.gui.change_register_dialog import ChangeRegisterDialog
from hds.gui.main_window import MainWindow
from hds.gui.manual_window import WINDOW_TOPICS, window_topic

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"
DAY = datetime.date(2026, 12, 20)


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    root = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, root, ignore=shutil.ignore_patterns("inputs"))
    return root


def _open(window: MainWindow, yml: Path) -> ChangeRegisterDialog:
    assert window.open_file(yml)
    window.actions_["change_register"].trigger()
    QApplication.processEvents()
    dialog = window.dialogs["change_register"]
    assert isinstance(dialog, ChangeRegisterDialog)
    dialog.today = lambda: DAY
    return dialog


def _versions(dialog: ChangeRegisterDialog) -> list[str]:
    return [row[0] for row in dialog.rows()]


# ---- HF7-02 (D2): a paste never removes a row ----------------------------------------------------
def test_a_pasted_blank_version_keeps_the_row(window: MainWindow, flatsat: Path) -> None:
    dialog = _open(window, flatsat / "W201.yml")
    assert _versions(dialog) == ["SV001", "SV002"]
    # a paste over filled cells asks since HF8-11; replaced on purpose, the row keeps its version
    dialog.ask_paste_over = lambda _v, _c: "replace"  # type: ignore[method-assign]
    assert dialog.paste(0, 0, [["", "2025-01-01", "EXAMPLE Old Name", "Old text"]])
    assert _versions(dialog) == ["SV001", "SV002"]
    assert dialog.rows()[0][1:4] == ["2025-01-01", "EXAMPLE Old Name", "Old text"]


def test_a_blank_version_pasted_over_rows_and_past_the_end(
    window: MainWindow, flatsat: Path
) -> None:
    dialog = _open(window, flatsat / "W201.yml")
    block = [["", f"2025-01-0{n}", "EXAMPLE", f"Old change {n}"] for n in (1, 2, 3)]
    dialog.ask_paste_over = lambda _v, _c: "replace"  # type: ignore[method-assign]  # HF8-11
    assert dialog.paste(1, 0, block)
    assert _versions(dialog) == ["SV001", "SV002", "SV003", "SV004"]


def test_a_typed_clear_still_removes_a_row(window: MainWindow, flatsat: Path) -> None:
    dialog = _open(window, flatsat / "W201.yml")
    assert dialog.edit(0, 0, "")
    assert _versions(dialog) == ["SV002"]


# ---- HF7-15: a paste that worked says so ---------------------------------------------------------
def test_a_paste_after_a_refused_edit_says_what_was_pasted(
    window: MainWindow, flatsat: Path
) -> None:
    dialog = _open(window, flatsat / "W201.yml")
    assert not dialog.edit(0, 1, "19.12.2026")
    assert dialog.outcome.text().startswith("Nothing changed")
    block = [["SV000", "", "", "Old change (EXAMPLE)"], ["", "", "", "Another (EXAMPLE)"]]
    assert dialog.paste(2, 0, block)
    # SV000 after SV002 gets the note of HF8-02 after the line
    assert dialog.outcome.text().startswith("Pasted 2 rows: SV000, SV003. Ctrl+Z takes them back.")
    assert dialog.paste(0, 3, [["First issue (EXAMPLE)"]])
    # a filled cell pasted over is named as replaced since HF8-11
    assert dialog.outcome.text() == (
        'Pasted over SV001: "What changed" replaced. No row added. Ctrl+Z takes the paste back.'
    )


# ---- HF7-06: the version pattern in use ----------------------------------------------------------
def test_the_window_names_the_pattern_and_its_file(window: MainWindow, flatsat: Path) -> None:
    dialog = _open(window, flatsat / "W201.yml")
    # the version a new row gets comes first since VIS6-12
    assert dialog.pattern_label.text() == (
        "A new row gets SV003 (then SV004, …). "
        "New versions: SV{n:03} (the default: plan.json of config/kinds/Bench/ replaces "
        "config/plan.json and gives no change_version)."
    )


def test_an_invalid_pattern_is_said_in_the_window(window: MainWindow, flatsat: Path) -> None:
    plan = flatsat / "config" / "plan.json"
    data = json.loads(plan.read_text(encoding="utf-8"))
    data["change_version"] = "SV-{num}"
    plan.write_text(json.dumps(data), encoding="utf-8")
    dialog = _open(window, flatsat / "W101.yml")
    text = dialog.pattern_label.text()
    assert text.startswith(
        "A new row gets SV001 (then SV002, …). New versions: SV{n:03}, the default, because "
    )
    assert "change_version" in text


def test_a_typed_version_off_the_pattern_is_taken_and_said(
    window: MainWindow, flatsat: Path
) -> None:
    dialog = _open(window, flatsat / "W201.yml")
    assert dialog.edit(1, 0, "SV-3")
    assert _versions(dialog) == ["SV001", "SV-3"]
    assert "SV-3 does not follow the pattern SV{n:03}" in dialog.outcome.text()
    assert dialog.edit(1, 0, "SV003")
    assert "does not follow" not in dialog.outcome.text()


# ---- HF7-05: Add change prefills the revision ----------------------------------------------------
def test_add_change_prefills_the_latest_wireviz_revision(window: MainWindow, flatsat: Path) -> None:
    dialog = _open(window, flatsat / "W201.yml")
    assert dialog.add_change("Pin moved (EXAMPLE)") == "SV003"
    assert dialog.rows()[-1][4] == "A"


# ---- HF7-19: F1 opens Record what changed --------------------------------------------------------
def test_f1_in_the_register_opens_record_what_changed(window: MainWindow, flatsat: Path) -> None:
    dialog = _open(window, flatsat / "W201.yml")
    assert WINDOW_TOPICS["ChangeRegisterDialog"][1] == "record-what-changed"
    assert window_topic(dialog) == WINDOW_TOPICS["ChangeRegisterDialog"]
    assert S.CHG_TITLE == dialog.windowTitle()
