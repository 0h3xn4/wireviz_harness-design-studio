# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""HF5 batch J7: the manual, F1, Go to, the project folder rule and the Waive window.

- HF5-15: Go to names a sidecar that cannot be read, and never says "no item names it" then;
- HF5-16: the manual is a window of its own (no parent), and the windows that ask are modal to
  the main window only, so the manual can still be read while they ask;
- HF5-21: F1 finds a part of the manual for every window of the Workbench;
- HF5-24: Go to on the System tab puts the items of the diagram first, and the "unfolded" line
  stays in the status bar;
- HF5-25: Go to finds a connector of a harness by its name;
- HF5-26: Go to, Export project… and Project report… take one project folder;
- HF5-29: a typed waiver reason is not lost without a question;
- HF5-30: the manual search matches at the start of words and ranks the whole phrase first.

All values are EXAMPLE data (the flatsat example), not a real design."""

from __future__ import annotations

import importlib
import inspect
import pkgutil
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog

import hds.gui
from hds import manual
from hds.blocks import FILE_NAME, load_blocks
from hds.gui import strings as S
from hds.gui.block_dialogs import _Ask
from hds.gui.block_fields import FieldForm
from hds.gui.block_harness_commands import ManyHarnessDialog
from hds.gui.check_dialog import WaiveDialog
from hds.gui.commands import DocStore
from hds.gui.dialogs import ReportDialog
from hds.gui.go_to import (
    BLOCK,
    CONNECTOR,
    HARNESS,
    LINK,
    REQUIREMENT,
    go_to_matches,
    project_targets,
)
from hds.gui.main_window import MainWindow
from hds.gui.manual_window import NO_TOPIC, WINDOW_TOPICS, ManualWindow, window_topic
from hds.gui.standards_dialog import SaveForm
from hds.gui.types_dialog import EntryDialog
from hds.reqs import load_requirements

ROOT = Path(__file__).resolve().parents[2]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


def _targets(project: Path):  # type: ignore[no-untyped-def]
    diagram = load_blocks(project / FILE_NAME)
    return project_targets(project, diagram, load_requirements(project / "config"))


# ---- HF5-16 -------------------------------------------------------------------------------------
def test_the_manual_is_a_window_of_its_own(window: MainWindow) -> None:
    m = window.show_manual()
    assert m.parentWidget() is None  # not blocked by a window that asks, not kept above
    assert window.show_manual() is m  # one manual
    window.close()
    assert not m.isVisible()  # the Workbench closes it with its other windows


@pytest.mark.parametrize("cls", [_Ask, ManyHarnessDialog, FieldForm, EntryDialog, SaveForm])
def test_the_windows_that_ask_are_modal_to_the_main_window_only(
    cls: type[QDialog], monkeypatch: pytest.MonkeyPatch, qtbot: object
) -> None:
    seen: list[Qt.WindowModality] = []
    monkeypatch.setattr(QDialog, "exec", lambda self: seen.append(self.windowModality()) or 0)
    bare = type("Bare", (cls,), {"__init__": lambda self: QDialog.__init__(self)})()
    qtbot.addWidget(bare)  # type: ignore[attr-defined]
    bare.exec()
    assert seen == [Qt.WindowModality.WindowModal]


# ---- HF5-21 -------------------------------------------------------------------------------------
def _window_classes() -> list[type]:
    out: list[type] = []
    for info in pkgutil.iter_modules(hds.gui.__path__):
        mod = importlib.import_module(f"hds.gui.{info.name}")
        for _name, c in inspect.getmembers(mod, inspect.isclass):
            if issubclass(c, QDialog) and c.__module__ == mod.__name__ and c not in out:
                out.append(c)
    return out


def test_every_window_of_the_workbench_has_a_part_of_the_manual() -> None:
    missing = [
        c.__name__
        for c in _window_classes()
        if c.__name__ not in NO_TOPIC and not any(k.__name__ in WINDOW_TOPICS for k in c.__mro__)
    ]
    assert missing == []
    anchors = {(s.file, s.anchor) for s in manual.index()} | {(c.file, "") for c in manual.CHAPTERS}
    assert [t for t in WINDOW_TOPICS.values() if t not in anchors] == []


@pytest.mark.parametrize(
    ("name", "anchor"),
    [
        ("ProjectExportDialog", "export-every-harness-of-the-project"),
        ("CopiesDialog", "draw-and-edit-on-the-system-tab"),
        ("LinkHarnessDialog", "build-the-harnesses-from-the-diagram-ait"),
        ("RequirementsDialog", "list-the-requirements-of-the-project"),
        ("GoToDialog", "work-on-a-big-diagram"),
    ],
)
def test_f1_opens_the_part_about_the_window(name: str, anchor: str) -> None:
    assert WINDOW_TOPICS[name][1] == anchor


def test_the_check_of_the_system_tab_opens_its_part(qtbot: object) -> None:
    check = ReportDialog(S.BLK_CHECK_TITLE, "")
    qtbot.addWidget(check)  # type: ignore[attr-defined]
    assert window_topic(check) == ("GETTING_STARTED.md", "see-what-the-harnesses-implement")


# ---- HF5-30 -------------------------------------------------------------------------------------
def test_the_search_matches_word_starts_and_ranks_the_phrase_first() -> None:
    found = manual.index()
    hits = manual.search("go to", found)
    # the how-to of Edit > Go to… (R124) holds the phrase in its title, so it ranks first
    assert hits[0].section.anchor == "go-to-a-harness-block-or-requirement"
    can = manual.search("CAN", found)
    assert "CAN" in can[0].section.text.split() or "CAN" in can[0].section.text
    assert can[0].section.title != "Places on the canvas"
    # a word inside another word is no hit: "ire" is in "wire" but begins no word
    assert all(
        any(w.lower().startswith("ire") for w in h.section.text.split())
        for h in manual.search("ire", found)
    )


def test_the_status_says_all_the_words(window: MainWindow) -> None:
    m = window.show_manual()
    m.search.setText("go to")
    assert "Sections with all the words" in m.status.text()
    assert isinstance(m, ManualWindow)


# ---- HF5-15 -------------------------------------------------------------------------------------
def test_a_broken_sidecar_is_named_and_the_requirement_is_not_called_untraced(
    project: Path,
) -> None:
    csv = project / "config" / "requirements.csv"
    csv.write_text(csv.read_text("utf-8") + "REQ-FS-099,Only W104 names it (EXAMPLE)\n", "utf-8")
    meta = project / "W104.meta.yaml"
    text = meta.read_text("utf-8")
    meta.write_text(
        text.replace("reqs: [REQ-FS-020]", "reqs: [REQ-FS-020, REQ-FS-099]", 1), "utf-8"
    )
    assert any(t.name == "REQ-FS-099" and t.path is not None for t in _targets(project))
    meta.write_text(meta.read_text("utf-8") + "\n  : [broken\n", "utf-8")
    targets = _targets(project)
    w104 = next(t for t in targets if t.kind == HARNESS and t.name == "W104")
    assert "sidecar cannot be read" in w104.text
    row = next(t for t in targets if t.kind == REQUIREMENT and t.name == "REQ-FS-099")
    assert S.GO_TO_NOT_TRACED not in row.text
    assert "not traced in the files that can be read; W104.meta.yaml cannot be read" in row.text


# ---- HF5-25 -------------------------------------------------------------------------------------
def test_a_connector_is_found_by_its_name_and_its_mate(project: Path) -> None:
    targets = _targets(project)
    rows = [t for t in go_to_matches(targets, "PCDU_J2") if t.kind == CONNECTOR]
    w101 = next(t for t in rows if t.where == "W101.yml")
    assert w101.items == ("conn:PCDU_J2",) and w101.path == project / "W101.yml"
    assert "mates PCDU J2" in w101.text
    assert w101 in go_to_matches(targets, "pcdu j2 W101")
    assert go_to_matches(targets, "+28V") == []
    assert "Edit > Find" in S.GO_TO_NONE


def test_enter_on_a_connector_opens_the_harness_with_it_selected(
    window: MainWindow, project: Path
) -> None:
    row = next(t for t in _targets(project) if t.kind == CONNECTOR and t.where == "W101.yml")
    assert window.go_to_target(project.resolve(), row)
    assert window.store.path == project / "W101.yml"
    assert set(window.store.selection) == set(row.items)


# ---- HF5-24 -------------------------------------------------------------------------------------
def test_on_the_system_tab_the_link_comes_before_its_harness(project: Path) -> None:
    targets = _targets(project)
    plain = go_to_matches(targets, "rs422 wheel")
    assert plain[0].kind == HARNESS  # on the Harness tab, as before
    first = go_to_matches(targets, "rs422 wheel", diagram_first=True)
    assert first[0].kind == LINK and first[0].name == "IF-9"
    assert [t.kind for t in go_to_matches(targets, "PCDU", diagram_first=True)][0] == BLOCK


def test_the_unfolded_line_stays_after_go_to(window: MainWindow, project: Path) -> None:
    assert window.open_project(project)
    window.tabs.setCurrentWidget(window.system)
    adcs = next(t for t in _targets(project) if t.kind == BLOCK and t.name == "ADCS")
    assert window.go_to_target(project.resolve(), adcs)
    message = window.statusBar().currentMessage()
    assert message.startswith("Selected ADCS.")
    assert S.BLK_UNFOLDED_TO_SHOW.format(names="AOCS") in message


# ---- HF5-26 -------------------------------------------------------------------------------------
def test_one_project_folder_for_go_to_export_project_and_the_report(
    window: MainWindow, project: Path, tmp_path: Path
) -> None:
    other = tmp_path / "old-copy"
    shutil.copytree(project, other)
    assert window.open_project(project)  # the System tab shows the project
    assert window.open_file(other / "W101.yml")  # a harness of the old copy is open
    window.system.set_folder(project)
    window.tabs.setCurrentWidget(window.system)
    assert window.window_project() == project
    assert window.go_to_folder() == project.resolve()
    assert window.show_project_report().folder.edit.text() == str(project)
    window.tabs.setCurrentWidget(window.harness_page)
    assert window.window_project() == other
    assert window.go_to_folder() == other.resolve()


def test_go_to_says_when_the_system_tab_changes_project(
    window: MainWindow, project: Path, tmp_path: Path
) -> None:
    other = tmp_path / "old-copy"
    shutil.copytree(project, other)
    assert window.open_project(project)
    link = next(t for t in _targets(other) if t.kind == LINK and t.name == "IF-8")
    assert window.go_to_target(other.resolve(), link)
    message = window.statusBar().currentMessage()
    assert "The System tab now shows old-copy (was flatsat)." in message


# ---- HF5-29 -------------------------------------------------------------------------------------
def _waive(qtbot: object) -> WaiveDialog:
    store = DocStore()
    finding = SimpleNamespace(rule_id="R-1", target="J1:1", message="EXAMPLE finding")
    d = WaiveDialog(store, finding)
    qtbot.addWidget(d)  # type: ignore[attr-defined]
    d.present()
    return d


@pytest.mark.parametrize("answer", ["cancel", "discard"])
def test_esc_with_a_typed_reason_asks_first(qtbot: object, answer: str) -> None:
    d = _waive(qtbot)
    asked: list[bool] = []
    d.ask_typed = lambda: asked.append(True) or answer  # type: ignore[method-assign]
    d.reject()  # nothing typed: no question
    assert not asked and not d.isVisible()
    d.present()
    d.reason.setText("Accepted by NCR-0001 (EXAMPLE)")
    d.reject()
    QApplication.processEvents()
    assert asked == [True]
    assert d.isVisible() == (answer == "cancel")
    if answer == "cancel":
        assert d.reason.text() == "Accepted by NCR-0001 (EXAMPLE)"
        d.close()  # the X asks too
        assert asked == [True, True] and d.isVisible()
        d.ask_typed = lambda: "discard"  # type: ignore[method-assign]


def test_waive_of_another_finding_and_closing_the_workbench_ask(window: MainWindow) -> None:
    check = window.show_check()
    finding = SimpleNamespace(rule_id="R-1", target="J1:1", message="EXAMPLE", severity="warning")
    check.selected_finding = lambda: finding  # type: ignore[method-assign]
    first = check.waive_selected()
    assert first is not None
    first.reason.setText("typed reason (EXAMPLE)")
    first.ask_typed = lambda: "cancel"  # type: ignore[method-assign]
    assert check.waive_selected() is first  # the typed reason stays
    assert first.reason.text() == "typed reason (EXAMPLE)"
    assert not window.confirm_drafts()  # closing the Workbench is held too
    first.ask_typed = lambda: "discard"  # type: ignore[method-assign]
    assert window.confirm_drafts()
    second = check.waive_selected()
    assert second is not None and second is not first and second.reason.text() == ""
