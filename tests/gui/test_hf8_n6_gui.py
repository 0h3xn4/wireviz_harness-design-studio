# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 8, batch N6 (R-HFF-51, R-HFF-52): the change register window.

The window opens no taller than the screen, with its buttons in sight (HF8-13); a paste over
filled rows asks first, adds the pasted rows at the end by default and names the rows it pasted
over when the person replaces them (HF8-11); Suggest from Git… with the same changes as the
latest row offers that row instead of a second one (HF8-27); a typed or pasted version that does
not move forward gets the note of `version_order_note` (HF8-02, D2). Each test fails before the
fix. All values are EXAMPLE data (a copy of the flatsat example: W201 has the register SV001,
SV002; and invented harnesses)."""

from __future__ import annotations

import datetime
import shutil
import subprocess
from pathlib import Path

import pytest
from PySide6.QtCore import QRect
from PySide6.QtGui import QScreen
from PySide6.QtWidgets import QApplication, QPushButton

from hds.change_register import version_order_note
from hds.gui import strings as S
from hds.gui.change_register_dialog import ChangeRegisterDialog
from hds.gui.main_window import MainWindow
from hds.meta import Change

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"
DAY = datetime.date(2026, 12, 20)
YML = """\
connectors:
  J1: {pincount: 2}
  J2: {pincount: 2}
cables:
  W1: {wirecount: 1}
connections:
  - [{J1: [1]}, {W1: [1]}, {J2: [1]}]
"""
OLD_ROW = ["", "2024-03-01", "EXAMPLE Old Lead", "Old bench test A (EXAMPLE)"]


def _pump(times: int = 10) -> None:
    for _ in range(times):
        QApplication.processEvents()


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    root = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, root, ignore=shutil.ignore_patterns("inputs"))
    return root


def _harness(folder: Path, texts: list[str]) -> Path:
    """W1 with one register row for each of `texts` (SV001, SV002 …)."""
    folder.mkdir(exist_ok=True)
    (folder / "W1.yml").write_text(YML, encoding="utf-8")
    rows = "".join(
        f"  - {{version: SV{n:03}, date: 2026-12-01, by: EXAMPLE, text: '{text}'}}\n"
        for n, text in enumerate(texts, 1)
    )
    (folder / "W1.meta.yaml").write_text("changes:\n" + rows, encoding="utf-8")
    return folder / "W1.yml"


def _open(window: MainWindow, yml: Path) -> ChangeRegisterDialog:
    assert window.open_file(yml)
    window.actions_["change_register"].trigger()
    QApplication.processEvents()
    dialog = window.dialogs["change_register"]
    assert isinstance(dialog, ChangeRegisterDialog)
    dialog.today = lambda: DAY
    _pump()
    return dialog


def _versions(dialog: ChangeRegisterDialog) -> list[str]:
    return [row[0] for row in dialog.rows()]


# ---- HF8-13: the window fits the screen ---------------------------------------------------------
SENTENCE = "Changed wire W1 colour and strip length B after the bench review of the delivery "
EIGHT = [(SENTENCE * 2)[:150].strip() for _ in range(8)]
LONG = [("word " * 480).strip()]  # one row of 2,400 characters


@pytest.mark.parametrize("texts", [EIGHT, LONG], ids=["eight rows", "one long row"])
@pytest.mark.parametrize("screen", [(1366, 768), (1920, 1080)], ids=["1366x768", "1920x1080"])
def test_the_window_opens_no_taller_than_the_screen(
    window: MainWindow,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    texts: list[str],
    screen: tuple[int, int],
) -> None:
    """HF8-13: 8 rows of 150 characters opened 960 x 912 on a 1366 x 768 laptop, one row of
    2,400 characters 960 x 2,602 on both screens: Add change, Suggest from Git…, Remove change
    and Close lay below the screen edge."""
    room = QRect(0, 0, *screen)
    monkeypatch.setattr(QScreen, "availableGeometry", lambda _self: QRect(room))
    dialog = _open(window, _harness(tmp_path / "project", texts))
    dialog.move(0, 0)
    _pump()
    frame = dialog.frameGeometry()
    assert frame.height() <= room.height(), (frame, room)
    top = dialog.geometry().top()
    buttons = [b for b in dialog.findChildren(QPushButton) if b.isVisible()]
    names = {b.text() for b in buttons}
    assert {S.CHG_ADD, S.CHG_SUGGEST, S.CHG_REMOVE, S.CLOSE} <= names
    for button in buttons:
        bottom = top + button.mapTo(dialog, button.rect().bottomLeft()).y()
        assert bottom <= room.bottom(), (button.text(), bottom, room)
    assert dialog.minimumSizeHint().height() <= room.height()


# ---- HF8-11: a paste over filled rows asks, and never replaces without a word -------------------
def test_a_pasted_old_row_over_a_filled_row_asks_and_goes_to_the_end(
    window: MainWindow, flatsat: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """HF8-11: the old register row pasted at the top replaced the date, by and text of SV001
    and the window said "Pasted 1 row: SV001", as for a new row."""
    dialog = _open(window, flatsat / "W201.yml")
    before = dialog.rows()
    asked: list[tuple[list[str], list[str]]] = []

    def ask(versions: list[str], columns: list[str]) -> str:
        asked.append((versions, columns))
        return "add"

    monkeypatch.setattr(dialog, "ask_paste_over", ask)
    assert dialog.paste(0, 0, [OLD_ROW])
    assert asked == [(["SV001"], ["Date", "By", "What changed"])]
    rows = dialog.rows()
    assert rows[:2] == before  # SV001 and SV002 are as they were
    assert rows[2][:4] == ["SV003", *OLD_ROW[1:]]
    assert dialog.outcome.text() == S.CHG_PASTED_AT_END.format(versions="SV003")
    window.store.undo_stack.undo()
    assert dialog.rows() == before


def test_replace_names_the_rows_pasted_over(
    window: MainWindow, flatsat: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """HF8-11: two rows pasted at the top replaced SV001 and SV002 and the window said
    "Pasted 2 rows: SV001, SV002"; replaced on purpose, the outcome names them as replaced."""
    dialog = _open(window, flatsat / "W201.yml")
    monkeypatch.setattr(dialog, "ask_paste_over", lambda _v, _c: "replace")
    block = [OLD_ROW, ["", "2024-03-02", "EXAMPLE Old Lead", "Old bench test B (EXAMPLE)"]]
    assert dialog.paste(0, 0, block)
    assert _versions(dialog) == ["SV001", "SV002"]  # a paste never removes a row (HF7-02)
    assert dialog.rows()[0][1:4] == OLD_ROW[1:]
    text = dialog.outcome.text()
    assert text.startswith(
        S.CHG_PASTED_OVER.format(versions="SV001, SV002", columns='"Date", "By" and "What changed"')
    ), text
    assert S.CHG_PASTED_NONE_ADDED in text
    assert "Pasted 2 rows" not in text


def test_cancel_pastes_nothing(
    window: MainWindow, flatsat: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dialog = _open(window, flatsat / "W201.yml")
    before = dialog.rows()
    steps = window.store.undo_stack.count()
    monkeypatch.setattr(dialog, "ask_paste_over", lambda _v, _c: "cancel")
    assert not dialog.paste(0, 0, [OLD_ROW])
    assert dialog.rows() == before
    assert window.store.undo_stack.count() == steps
    assert dialog.outcome.text() == S.CHG_PASTE_CANCELLED


def test_one_cell_pasted_over_a_filled_cell_names_it_without_asking(
    window: MainWindow, flatsat: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A single cell pasted into a filled cell is an edit of that cell (as typing it): no
    question, but the outcome says what it replaced."""
    dialog = _open(window, flatsat / "W201.yml")

    def never(_v: list[str], _c: list[str]) -> str:
        raise AssertionError("asked for one cell")

    monkeypatch.setattr(dialog, "ask_paste_over", never)
    assert dialog.paste(0, 3, [["First issue (EXAMPLE)"]])
    text = dialog.outcome.text()
    assert text.startswith(S.CHG_PASTED_OVER.format(versions="SV001", columns='"What changed"'))


def test_a_paste_into_empty_cells_and_the_last_row_asks_nothing(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Filling cells that are empty replaces nothing; the old outcome stays."""
    yml = _harness(tmp_path / "project", ["First issue"])
    meta = yml.with_name("W1.meta.yaml")
    meta.write_text("changes:\n  - {version: SV001, text: First issue}\n", encoding="utf-8")
    dialog = _open(window, yml)

    def never(_v: list[str], _c: list[str]) -> str:
        raise AssertionError("asked without a filled cell")

    monkeypatch.setattr(dialog, "ask_paste_over", never)
    block = [["2026-12-01", "EXAMPLE"], ["2026-12-02", "EXAMPLE"]]
    assert dialog.paste(0, 1, block)
    assert dialog.outcome.text() == S.CHG_PASTED.format(n=2, versions="SV001, SV002")


# ---- HF8-27: Suggest from Git twice -----------------------------------------------------------
def _git(folder: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=EXAMPLE", "-c", "user.email=ex@example.org", *args],
        cwd=folder,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def tagged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    if shutil.which("git") is None:
        pytest.skip("needs Git")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    yml = _harness(tmp_path / "project", ["First issue"])
    _git(yml.parent, "init", "-q")
    _git(yml.parent, "add", ".")
    _git(yml.parent, "commit", "-q", "-m", "first")
    _git(yml.parent, "tag", "delivered-1")
    return yml


def test_suggest_again_with_nothing_new_offers_the_row_there(
    window: MainWindow, tagged: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """HF8-27: Suggest delivered-1 added SV003, Suggest HEAD (nothing committed between) added
    SV004 with the same list and no hint: two sub-versions for one change."""
    dialog = _open(window, tagged)
    window.store.apply("pins", lambda doc: doc.data["connectors"]["J2"].update(pincount=3))
    assert dialog.suggest("delivered-1") == "SV002"
    asked: list[str] = []

    def keep(version: str) -> bool:
        asked.append(version)
        return False

    monkeypatch.setattr(dialog, "ask_same_suggestion", keep)
    assert dialog.suggest("HEAD") is None
    assert asked == ["SV002"]
    assert _versions(dialog) == ["SV001", "SV002"]
    assert dialog.outcome.text() == S.CHG_SUGGEST_KEPT.format(version="SV002")
    assert dialog.table.currentIndex().row() == 1
    # the person may still want a second row
    monkeypatch.setattr(dialog, "ask_same_suggestion", lambda _v: True)
    assert dialog.suggest("HEAD") == "SV003"


def test_suggest_with_new_changes_asks_nothing(
    window: MainWindow, tagged: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dialog = _open(window, tagged)
    window.store.apply("pins", lambda doc: doc.data["connectors"]["J2"].update(pincount=3))
    assert dialog.suggest("delivered-1") == "SV002"

    def never(_v: str) -> bool:
        raise AssertionError("asked for new changes")

    monkeypatch.setattr(dialog, "ask_same_suggestion", never)
    window.store.apply("pins", lambda doc: doc.data["connectors"]["J1"].update(pincount=4))
    assert dialog.suggest("HEAD") == "SV003"


# ---- HF8-02 (D2): a version that does not move forward gets a note ------------------------------
def _note(earlier: list[str], version: str) -> str:
    return version_order_note([Change(v) for v in earlier], version)


def test_a_typed_version_that_does_not_move_forward_gets_the_note(
    window: MainWindow, flatsat: Path
) -> None:
    """HF8-02: `SV000` typed in the empty last row after SV002 was taken without a word; the
    window keeps the row (an old register may be rebuilt in order) and gives the note."""
    dialog = _open(window, flatsat / "W201.yml")
    note = _note(["SV001", "SV002"], "SV000")
    assert note
    assert dialog.edit(2, 0, "SV000")
    assert _versions(dialog) == ["SV001", "SV002", "SV000"]
    assert note in dialog.outcome.text()
    # a version typed over a row is compared with the rows above it
    assert dialog.edit(1, 0, "SV001b")
    assert dialog.edit(2, 0, "SV002")
    assert _note(["SV001", "SV001b"], "SV002") == ""
    assert "not newer" not in dialog.outcome.text()


def test_a_pasted_version_that_does_not_move_forward_gets_the_note(
    window: MainWindow, flatsat: Path
) -> None:
    dialog = _open(window, flatsat / "W201.yml")
    assert dialog.paste(2, 0, [["SV000", "2024-01-01", "EXAMPLE", "Old (EXAMPLE)"]])
    assert _versions(dialog) == ["SV001", "SV002", "SV000"]
    assert _note(["SV001", "SV002"], "SV000") in dialog.outcome.text()


def test_a_version_that_moves_forward_gets_no_note(window: MainWindow, flatsat: Path) -> None:
    dialog = _open(window, flatsat / "W201.yml")
    assert dialog.edit(2, 0, "SV007")
    assert "not newer" not in dialog.outcome.text()
