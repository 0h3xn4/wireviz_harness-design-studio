# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 6, batch K8 (questions and typed work).

HF6-14: message and question boxes are modal to their own window only, so the manual (a window
of its own) can still be read while they wait. HF6-22: F1 in such a box opens the part about the
window it asks for. HF6-15: Ctrl+S on the System tab with nothing to save writes no empty
harness. HF6-16: Ctrl+S, Ctrl+P and Ctrl+F work in the Check window (Ctrl+S and Ctrl+P in the
Library window), and a waiver says it is not saved yet. HF6-17: a value typed in the Config
window and not set is not dropped without a word. HF6-19: the Types window refuses a name that
differs from another one only in case. EXAMPLE data only."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QWidget

from hds.gui import strings as S
from hds.gui.config_dialog import ConfigDialog
from hds.gui.dialogs import MessageBox
from hds.gui.main_window import MainWindow
from hds.gui.manual_window import HelpKey, window_topic
from hds.gui.types_dialog import TypesDialog
from hds.vocabulary import Named, load_types


def _modality_seen(monkeypatch: pytest.MonkeyPatch) -> list[Qt.WindowModality]:
    seen: list[Qt.WindowModality] = []
    monkeypatch.setattr(QMessageBox, "exec", lambda box: seen.append(box.windowModality()) or 0)
    return seen


# ---- HF6-14 -------------------------------------------------------------------------------------
def test_a_box_is_modal_to_its_window_only(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    seen = _modality_seen(monkeypatch)
    d = ConfigDialog(tmp_path)
    qtbot.addWidget(d)
    d.present()
    d.confirm(S.CONFIRM_CONFIG_TITLE, "EXAMPLE", S.WRITE)  # "Change the config files?"
    MessageBox().exec()  # no parent: modal to the program, as before
    assert seen == [Qt.WindowModality.WindowModal, Qt.WindowModality.ApplicationModal]


def test_the_unsaved_changes_question_is_modal_to_the_main_window_only(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = _modality_seen(monkeypatch)
    window.store.apply("EXAMPLE", lambda doc: doc.add_connector("J1", "1-2") or True)
    window.confirm_discard()
    assert seen == [Qt.WindowModality.WindowModal]


# ---- HF6-22 (boxes) -----------------------------------------------------------------------------
def test_f1_in_a_box_opens_the_part_of_its_window(window: MainWindow, tmp_path: Path) -> None:
    keys = window.findChild(HelpKey)
    assert isinstance(keys, HelpKey)
    config = window.show_config()
    on_config = MessageBox(config)
    assert keys.topic_of(on_config) == window_topic(config) != window_topic(on_config)
    assert keys.topic_of(MessageBox(window)) is None  # the main window: the tab that shows


# ---- HF6-15 -------------------------------------------------------------------------------------
def test_ctrl_s_on_the_system_tab_with_nothing_to_save_writes_nothing(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_dialog(*_a: object) -> tuple[str, str]:
        raise AssertionError("a file dialog was opened")

    monkeypatch.setattr(QFileDialog, "getSaveFileName", no_dialog)
    window.tabs.setCurrentWidget(window.system)
    assert not window.save()
    assert S.SYSTEM_SAVES_ITSELF.split(" (")[0] in window.statusBar().currentMessage()


def test_ctrl_s_on_the_system_tab_still_saves_a_changed_harness(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    target = tmp_path / "W1.yml"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_a: (str(target), ""))
    window.store.apply("EXAMPLE", lambda doc: doc.add_connector("J1", "1-2") or True)
    window.tabs.setCurrentWidget(window.system)
    assert window.save() and target.is_file()


# ---- HF6-16 -------------------------------------------------------------------------------------
def _keys(widget: QWidget) -> set[str]:
    return {
        s.key().toString()
        for s in widget.findChildren(QShortcut)
        if s.parent() is widget and s.isEnabled()
    }


def test_save_go_to_and_find_keys_work_in_the_check_and_library_windows(
    window: MainWindow, tmp_path: Path
) -> None:
    save = QKeySequence(QKeySequence.StandardKey.Save).toString()
    find = QKeySequence(QKeySequence.StandardKey.Find).toString()
    check = window.show_check()
    assert {save, "Ctrl+P", find} <= _keys(check)
    library = window.show_library()
    assert {save, "Ctrl+P"} <= _keys(library) and find not in _keys(library)
    assert window.save_as(tmp_path / "W1.yml")
    window.store.apply("EXAMPLE", lambda doc: doc.add_connector("J1", "1-2") or True)
    assert not window.store.is_saved
    shortcut = next(s for s in check.findChildren(QShortcut) if s.key().toString() == save)
    shortcut.activated.emit()
    assert window.store.is_saved  # Ctrl+S in the Check window saved the harness
    assert "Ctrl+S" in S.WAIVED_DONE and "Not saved yet" in S.WAIVED_REPLACED


# ---- HF6-17 -------------------------------------------------------------------------------------
@pytest.fixture
def config(qtbot: Any, tmp_path: Path) -> ConfigDialog:
    (tmp_path / "plan.json").write_text(
        json.dumps({"placeholder": True, "pdf_min_text_mm": 2.0}), encoding="utf-8"
    )
    # as the Workbench makes it: with the folder in use now, which `present()` shows again
    # (HF8-03: without `current` the reload that dropped the typed text never ran here)
    d = ConfigDialog(tmp_path, current=lambda: tmp_path)
    qtbot.addWidget(d)
    d.present()
    d.key.setCurrentText("plan.pdf_min_text_mm")
    assert d.value.text() == "2.0" and not d.typed
    d.value.setText("1.8")
    return d


def test_another_key_with_a_typed_value_asks_and_cancel_keeps_it(config: ConfigDialog) -> None:
    asked: list[str] = []
    config.ask_typed = lambda key: asked.append(key) or "cancel"  # type: ignore[method-assign]
    other = next(
        config.key.itemText(i)
        for i in range(config.key.count())
        if config.key.itemText(i) != "plan.pdf_min_text_mm"
    )
    config.key.setCurrentText(other)
    assert asked == ["plan.pdf_min_text_mm"]
    assert config.key.currentText() == "plan.pdf_min_text_mm" and config.value.text() == "1.8"


def test_discard_shows_the_other_key_and_set_writes_first(
    config: ConfigDialog, tmp_path: Path
) -> None:
    keys = [config.key.itemText(i) for i in range(config.key.count())]
    other = next(k for k in keys if k != "plan.pdf_min_text_mm")
    config.ask_typed = lambda _key: "discard"  # type: ignore[method-assign]
    config.key.setCurrentText(other)
    assert config.key.currentText() == other and not config.typed
    config.key.setCurrentText("plan.pdf_min_text_mm")
    assert config.value.text() == "2.0"  # nothing was written
    config.value.setText("1.8")
    config.ask_typed = lambda _key: "set"  # type: ignore[method-assign]
    config.confirm = lambda *_a: True  # type: ignore[method-assign]
    config.key.setCurrentText(other)
    assert config.key.currentText() == other
    plan = json.loads((tmp_path / "plan.json").read_text(encoding="utf-8"))
    assert plan["pdf_min_text_mm"] == 1.8


def test_esc_and_close_with_a_typed_value_ask(config: ConfigDialog) -> None:
    config.ask_typed = lambda _key: "cancel"  # type: ignore[method-assign]
    config.reject()
    config.close()
    assert config.isVisible() and config.value.text() == "1.8"
    config.reject()  # a second Esc asks again: the typed text is still there (HF8-03)
    assert config.isVisible() and config.value.text() == "1.8"
    config.ask_typed = lambda _key: "discard"  # type: ignore[method-assign]
    config.close()
    assert not config.isVisible()


# ---- HF8-03 -------------------------------------------------------------------------------------
def test_the_close_question_names_the_typed_value_and_cancel_keeps_it(
    config: ConfigDialog, monkeypatch: pytest.MonkeyPatch
) -> None:
    import hds.gui.config_dialog as config_dialog

    texts: list[str] = []
    monkeypatch.setattr(
        config_dialog, "ask_typed", lambda _parent, _title, text: texts.append(text) or "cancel"
    )
    config.reject()
    assert texts and "'1.8'" in texts[0] and "'2.0'" not in texts[0]
    assert config.isVisible() and config.value.text() == "1.8" and config.typed


def test_set_on_close_writes_the_typed_value(config: ConfigDialog, tmp_path: Path) -> None:
    config.ask_typed = lambda _key: "set"  # type: ignore[method-assign]
    config.confirm = lambda *_a: True  # type: ignore[method-assign]
    config.close()
    assert not config.isVisible()
    plan = json.loads((tmp_path / "plan.json").read_text(encoding="utf-8"))
    assert plan["pdf_min_text_mm"] == 1.8


def test_closing_the_workbench_with_a_typed_config_value_keeps_it_on_cancel(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / "plan.json").write_text(json.dumps({"pdf_min_text_mm": 2.0}), encoding="utf-8")
    window.config_dir = tmp_path
    config = window.show_config()
    assert isinstance(config, ConfigDialog)
    config.key.setCurrentText("plan.pdf_min_text_mm")
    assert config.value.text() == "2.0"
    config.value.setText("1.8")
    config.ask_typed = lambda _key: "cancel"  # type: ignore[method-assign]
    assert not window.confirm_drafts()
    assert config.isVisible() and config.value.text() == "1.8"


# ---- HF6-19 -------------------------------------------------------------------------------------
def test_the_types_window_refuses_a_name_in_other_case(qtbot: Any, tmp_path: Path) -> None:
    (tmp_path / "config").mkdir()
    d = TypesDialog(tmp_path, tmp_path / "config")
    qtbot.addWidget(d)
    d.present()
    d.section.setCurrentIndex(d.section.findData("models"))
    d.ask_entry = lambda _e: Named("fm", "fm")  # type: ignore[method-assign]
    d.confirm = lambda _lines: True  # type: ignore[method-assign]
    assert not d.add()
    assert "FM is there already" in d.outcome.text()
    assert "fm" not in [m.key for m in load_types(tmp_path / "config").models]
    QApplication.processEvents()
