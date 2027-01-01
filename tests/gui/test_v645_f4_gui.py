# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Check of 6.45.0, fix batch F4 in the Workbench (harness file and input robustness):

- V645-E-02: a connector or cable of a hand-written file that holds `&`, `<` or `>` could not be
  renamed (Inspector ID, cable Name).
- V645-E-03: a parts list line with `<`, `>` or `&` was kept without a word; the HTML BOM of
  WireViz then dropped or broke it. It is kept, with a note.
- V645-E-04: the crash copy of work on a read-only file (or on a file whose copy waits) did not
  record the file: after a second crash it came back as an untitled harness with no config.
- V645-E-06: the first save into a folder without config said "The rules now use the config of
  the new folder. Config: no config folder in use".
- E2E-H-11 (the rest): the Save question for a removed sidecar said "another program changed
  the change register… What the other program wrote goes".
- V645-B-04: in a blank project, Save offered `harness.yml`, not a numbered name.
- V645-U-03: an orphan record of a copy made 6.45 call a newer copy of 6.43.1 "older than the
  file".

Each test fails before the fix. All values are EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from hds.files import FileLock, autosave_paths, disk_state, write_autosave
from hds.gui import commands, untitled
from hds.gui import strings as S
from hds.gui.main_window import MainWindow
from hds.yaml_writer import HarnessDoc

FIX = Path(__file__).resolve().parents[1] / "fixtures"
EXAMPLES = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples"

HAND = """connectors:
  X1:
    type: D-sub
    pincount: 2
    supplier: Smith & Sons
  X2:
    type: D-sub
    pincount: 2
cables:
  W1:
    wirecount: 2
    notes: keep > 5 mm
connections:
  - - X1: [1, 2]
    - W1: [1, 2]
    - X2: [1, 2]
"""


@pytest.fixture
def bench(tmp_path: Path) -> Path:
    shutil.copy(FIX / "bench.yml", tmp_path / "bench.yml")
    shutil.copy(FIX / "bench.meta.yaml", tmp_path / "bench.meta.yaml")
    return tmp_path / "bench.yml"


# ---- V645-E-02 ----------------------------------------------------------------------------------
def test_a_hand_written_part_with_an_undrawable_text_can_be_renamed(
    window: MainWindow, tmp_path: Path
) -> None:
    """Fails before: "Rename X1 to X9: Connector X9, supplier: the text “Smith & Sons” holds
    “&”…", and the same for the cable."""
    path = tmp_path / "amp.yml"
    path.write_text(HAND, encoding="utf-8")
    assert window.open_file(path)
    assert window.store.apply("Rename", lambda d: d.rename_connector("X1", "X9") or True)
    assert window.store.apply("Rename", lambda d: d.rename_cable("W1", "W7") or True)
    assert set(window.store.doc.connectors) == {"X9", "X2"}
    assert window.store.doc.connectors["X9"]["supplier"] == "Smith & Sons"
    assert set(window.store.doc.data["cables"]) == {"W7"}
    # a new text that cannot be drawn is still refused
    assert window.store.apply("Set", lambda d: d.set_connector("X2", supplier="A & B")) is None


# ---- V645-E-03 ----------------------------------------------------------------------------------
def test_a_parts_list_text_with_markup_is_kept_with_a_note(window: MainWindow) -> None:
    """Fails before: kept without a word, and the HTML BOM dropped "<black>"."""
    assert window.store.apply("add", lambda d: d.add_connector("J1", "1-2") or True)
    window.tabs.setCurrentWidget(window.harness_page)
    window.store.select([])
    QApplication.processEvents()
    assert window.inspector.set_bom_item_cell(0, 0, "Tape <black> & glue")
    assert window.store.doc.bom_items()[0]["description"] == "Tape <black> & glue"
    message = window.statusBar().currentMessage()
    assert "Parts list line 1, description: the text “Tape <black> & glue” holds “<”" in message
    assert "bom-text-markup" in message
    said: list[str] = []
    window.store.message.connect(said.append)
    assert window.inspector.set_bom_item_cell(0, 0, "Tape, black")
    assert not [m for m in said if "bom-text-markup" in m]


# ---- V645-E-04 ----------------------------------------------------------------------------------
def test_the_copy_of_a_read_only_file_names_its_file_and_restores_to_it(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Fails before: the start card named no file, and Restore gave `path: None` and no
    config."""
    folder = tmp_path / "flatsat"
    shutil.copytree(EXAMPLES / "flatsat", folder)
    path = folder / "W204.yml"
    can_write = commands.can_write
    monkeypatch.setattr(commands, "can_write", lambda *_p: False)
    assert window.open_file(path)
    assert window.store.read_only and window.config_dir is not None
    window.store.apply("Rename", lambda d: d.rename_connector("P2", "P2X"))
    assert window.autosave_now()
    window.untitled.release()  # as a crash: the copy stays for the next Workbench
    [kept] = untitled.kept_copies()
    assert kept.origin == path
    # the next Workbench has a copy of its own
    window.untitled = untitled.UntitledAutosave()
    window.untitled.yml = window.untitled.yml.with_name("untitled-next.yml")
    window.untitled.meta = window.untitled.yml.with_name("untitled-next.meta.yaml")
    window.untitled.lock = FileLock(window.untitled.yml)
    window.ask_unsaved = lambda: "discard"  # type: ignore[method-assign]
    window.start_card.set_kept([kept])
    assert "work on W204.yml in" in window.start_card.kept_label.text()
    monkeypatch.setattr(commands, "can_write", can_write)
    assert window.restore_untitled()
    assert window.store.path is None and "P2X" in window.store.doc.connectors
    assert window.save_hint == path
    assert window.config_dir == window.config_next_to(path)
    assert "Restored the work on W204.yml" in window.statusBar().currentMessage()
    # the window keeps the copy now, still with its file
    assert window.autosave_now()
    assert untitled.read_origin(window.untitled.yml) == path
    offered: list[str] = []

    def save_name(*args: object, **_k: object) -> tuple[str, str]:
        offered.append(str(args[2]))
        return "", ""

    from PySide6.QtWidgets import QFileDialog

    monkeypatch.setattr(QFileDialog, "getSaveFileName", save_name)
    window.save()
    assert offered == [str(path)]


def test_a_new_harness_copy_names_no_file(window: MainWindow) -> None:
    window.store.apply("add", lambda d: d.add_connector("J1", "1-2") or True)
    assert window.autosave_now()
    assert untitled.read_origin(window.untitled.yml) is None
    window.untitled.drop()
    assert not untitled.origin_path(window.untitled.yml).exists()


# ---- V645-E-06 ----------------------------------------------------------------------------------
def test_a_save_into_a_folder_without_config_says_none_is_used(
    window: MainWindow, tmp_path: Path
) -> None:
    """Fails before: "The rules now use the config of the new folder. Config: no config folder
    in use"."""
    folder = tmp_path / "flatsat"
    shutil.copytree(EXAMPLES / "flatsat", folder)
    assert window.open_file(folder / "W204.yml")
    assert window.config_dir is not None
    assert window.save_as(tmp_path / "W204.yml")  # a folder of its own, with no config
    message = window.statusBar().currentMessage()
    assert window.config_dir is None
    assert S.SAVED_CONFIG_NONE in message and "config of the new folder" not in message


# ---- E2E-H-11 (the rest) ------------------------------------------------------------------------
def test_the_save_question_words_a_removed_sidecar_as_removed(
    window: MainWindow, bench: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Fails before: "bench.meta.yaml changed on disk since you opened bench.yml: another program
    changed the change register… What the other program wrote goes"."""
    assert window.open_file(bench)
    bench.with_name("bench.meta.yaml").unlink()
    shown: list[str] = []

    def answer(box: QMessageBox) -> int:
        shown.append(box.text())
        return 0

    monkeypatch.setattr(QMessageBox, "exec", answer)
    window.ask_overwrite(bench)
    assert "bench.meta.yaml was removed from the disk since you opened bench.yml" in shown[0]
    assert "another program" not in shown[0] and "What the other program wrote" not in shown[0]


# ---- V645-B-04 ----------------------------------------------------------------------------------
def test_save_offers_w001_in_a_blank_project(window: MainWindow, tmp_path: Path) -> None:
    """Fails before: `harness.yml`, so the project had no series."""
    project = tmp_path / "camproj"
    project.mkdir()
    (project / "system.blocks.yaml").write_text("blocks: {}\n", encoding="utf-8")
    window.new_file()
    window.new_folder = project
    assert window.proposed_name() == "W001.yml"
    (project / "W001.meta.yaml").write_text("harness: {}\n", encoding="utf-8")
    assert window.proposed_name() == S.DEFAULT_FILE_NAME  # W001 taken by a left sidecar


# ---- V645-U-03 ----------------------------------------------------------------------------------
def test_a_copy_of_an_older_hds_beside_an_orphan_record_is_not_called_older(
    window: MainWindow, bench: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Fails before: 6.45 asked "changed on disk after this copy" (Not now the default) for the
    newer copy that 6.43.1 wrote after it saved the file."""
    meta = bench.with_name("bench.meta.yaml")
    doc = HarnessDoc.load(bench)
    doc.rename_connector("J1", "J10")
    # 6.45 wrote a copy with its record, then 6.43.1 saved the file and wrote its own copy
    write_autosave(bench, meta, doc.to_yaml(), doc.to_meta(), disk_state([bench, meta]))
    bench.write_text(bench.read_text() + "# saved by 6.43.1\n")
    doc.rename_connector("J2", "J20")
    a_yml, a_meta = autosave_paths(bench, meta)  # 6.43.1 knows no record: it stays
    a_yml.write_text(doc.to_yaml(), encoding="utf-8")
    a_meta.write_text(doc.to_meta() or "", encoding="utf-8")
    asked: list[str] = []
    window.ask_restore = lambda path, when, newer="": asked.append(newer) or "keep"  # type: ignore[method-assign]
    assert window.open_file(bench)
    assert asked == [""]  # the copy is the newer work: no "older" question
