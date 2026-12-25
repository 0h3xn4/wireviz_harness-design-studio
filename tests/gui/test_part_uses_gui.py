# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Where a part is used (R182) in the Workbench: Edit > Go to… lists one row per item of every
harness that holds a part once a word is typed, and Enter opens its harness with the item
selected and says the part and the item. All values are EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from hds.gui import a11y
from hds.gui import strings as S
from hds.gui.go_to import PART, go_to_matches
from hds.gui.main_window import MainWindow

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def fs(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


def _files(folder: Path) -> dict[str, bytes]:
    return {
        p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()
    }


def test_go_to_lists_every_item_with_the_part_once_a_word_is_typed(
    window: MainWindow, fs: Path
) -> None:
    """Human factors (R182): the search for a suspect part from one box covers every harness of
    the folder, not the open one only; the rows name the harness, its kind and the item."""
    assert window.open_file(fs / "W207.yml")
    folder, targets = window.go_to_index()
    assert folder == fs.resolve()
    assert not [t for t in go_to_matches(targets, "") if t.kind == PART]
    found = [t for t in go_to_matches(targets, "ex-ds09s-bs") if t.kind == PART]
    assert [(t.where, t.items) for t in found] == [
        ("W101.yml", ("conn:OBC_J1",)),
        ("W101.yml", ("conn:TRX_J1",)),
        ("W102.yml", ("conn:ADCS_J1",)),
        ("W102.yml", ("conn:RW1_J1",)),
        ("W103.yml", ("conn:CAMERA_J1",)),
        ("W103.yml", ("conn:PCDU_J4",)),
    ]
    assert found[0].text == (
        "Part EX-DS09S-BS · W101 (Flatsat) OBC_J1 (connector) · also FS-DS09-F"
    )
    # the part ID finds the same items; a pattern finds the series
    assert len([t for t in go_to_matches(targets, "FS-DS09-F") if t.kind == PART]) == 6
    series = [t for t in go_to_matches(targets, "EX-DS09*") if t.kind == PART]
    assert {t.name for t in series} == {"EX-DS09S-BS", "EX-DS09P-BS"}
    first = go_to_matches(targets, "EX-W22")[0]
    assert first.kind == PART and first.name == "EX-W22"  # named as typed: first


def test_enter_on_a_part_row_opens_its_harness_with_the_item_selected(
    window: MainWindow, fs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = _files(fs)
    assert window.open_file(fs / "W207.yml")
    folder, targets = window.go_to_index()
    row = next(t for t in targets if t.kind == PART and t.items == ("conn:CAMERA_J1",))
    assert row.said == "EX-DS09S-BS: CAMERA_J1 (connector) in W103"
    shown: list[tuple[str, bool]] = []
    show = window.show_message

    def spy(text: str) -> None:
        shown.append((text, a11y.status_said()))
        show(text)

    monkeypatch.setattr(window, "show_message", spy)
    assert window.go_to_target(folder, row)
    assert window.store.path == fs / "W103.yml"
    assert set(window.store.selection) == {"conn:CAMERA_J1"}
    assert shown[-1] == (row.said, True)  # said aloud, last (as a signal row, A11Y-85)
    # a cable and the wires of a bundle select the cable
    cable = next(
        t
        for t in targets
        if t.kind == PART and t.where == "W104.yml" and t.name.startswith("EX-M-CBL")
    )
    assert window.go_to_target(folder, cable)
    assert window.store.path == fs / "W104.yml"
    assert set(window.store.selection) == {cable.items[0]}
    assert _files(fs) == before  # Go to only reads


def test_a_row_that_names_no_item_opens_the_harness(window: MainWindow, fs: Path) -> None:
    assert window.open_file(fs / "W101.yml")
    folder, targets = window.go_to_index()
    row = next(t for t in targets if t.kind == PART and t.where == "W206.yml" and not t.items)
    assert "(not named in the drawing)" in row.text
    assert window.go_to_target(folder, row)
    QApplication.processEvents()
    assert window.store.path == fs / "W206.yml"


def test_the_system_tab_gives_the_part_rows_too(window: MainWindow, fs: Path) -> None:
    assert window.open_project(fs)
    folder, targets = window.go_to_index()
    assert folder == fs.resolve()
    assert any(t.kind == PART and t.name == "EX-DS09S-BS" for t in targets)


def test_the_go_to_texts_name_the_parts() -> None:
    assert "parts" in S.GO_TO_LIST and "part number" in S.GO_TO_PLACEHOLDER
    assert "part" in S.GO_TO_NONE
