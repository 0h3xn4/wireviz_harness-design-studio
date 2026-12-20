# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Workbench follow-ups of the audit (batch B8): the Config window asks before it writes, the
Preview says what it does and zooms, unsaved work without a file name is kept, notices for a
second wire on the same pins, wording, toolbar, canvas keys, the selection look, the folder in
the title, the waiver record, the error log and the WireViz warnings."""

from __future__ import annotations

import json
import os
import sys
import threading
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox, QToolButton

from hds.drc.report import Finding
from hds.gui import graphviz_check, untitled
from hds.gui import strings as S
from hds.gui.add_connector_dialog import AddConnectorDialog
from hds.gui.check_dialog import CheckDialog
from hds.gui.commands import DocStore, cable_id, wire_id
from hds.gui.config_dialog import ConfigDialog
from hds.gui.harness_canvas import HarnessCanvas
from hds.gui.icons import ICONS
from hds.gui.inspector_fields import label_of
from hds.gui.main_window import MainWindow
from hds.gui.preview_pane import PreviewPane
from hds.gui.theme import current_theme
from hds.gui.window_actions import ACTION_ICONS, COMPACT_TOOLS
from hds.meta import Waiver
from wireviz import wireviz


class Answers:
    """Stands in for a `confirm` method: records the questions and gives the answers."""

    def __init__(self, *answers: bool) -> None:
        self.answers = list(answers)
        self.asked: list[tuple[str, str, str]] = []
        self.details: list[str] = []

    def __call__(self, title: str, text: str, go: str, details: str = "") -> bool:
        self.asked.append((title, text, go))
        self.details.append(details)
        return self.answers.pop(0) if self.answers else False


def _config(qtbot: Any, folder: Path | None) -> ConfigDialog:
    d = ConfigDialog(folder)
    qtbot.addWidget(d)
    d.present()
    return d


# ---- AUD-32: the Config window asks before it writes -------------------------------------------
def test_set_asks_first_and_names_the_file_and_the_old_and_new_value(
    qtbot: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "emc.json").write_text(json.dumps({"placeholder": True, "shield_end_a": "x"}))
    d = _config(qtbot, tmp_path)
    no = Answers(False)
    monkeypatch.setattr(d, "confirm", no)
    d.key.setCurrentText("emc.shield_end_a")
    d.value.setText("pigtail")
    assert d.set_value() == []
    assert json.loads((tmp_path / "emc.json").read_text())["shield_end_a"] == "x"
    (_title, text, _go) = no.asked[0]
    assert str(tmp_path / "emc.json") in text and "pigtail" in text and 'was "x"' in text
    monkeypatch.setattr(d, "confirm", Answers(True))
    assert d.set_value() == [tmp_path / "emc.json"]
    assert json.loads((tmp_path / "emc.json").read_text())["shield_end_a"] == "pigtail"


def test_a_review_mark_is_named_in_the_question(
    qtbot: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    d = _config(qtbot, tmp_path)
    ask = Answers(False)
    monkeypatch.setattr(d, "confirm", ask)
    d.key.setCurrentText("emc.placeholder")
    d.value.setText("false")
    d.set_value()
    assert S.MARKS_REVIEWED.format(file="emc.json") in ask.asked[0][1]


def test_no_folder_is_made_from_the_field_without_asking(
    qtbot: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    typo = tmp_path / "confgi"
    d = _config(qtbot, None)
    d.folder.edit.setText(str(typo))
    ask = Answers(False)
    monkeypatch.setattr(d, "confirm", ask)
    d.key.setCurrentText("emc.shield_end_a")
    d.value.setText("pigtail")
    assert d.set_value() == [] and not typo.exists()
    assert str(typo) in ask.asked[0][1]
    assert d.write_profile() == [] and not typo.exists()
    assert d.import_parts(tmp_path / "parts.csv") is None and not typo.exists()


def test_an_edit_does_not_switch_the_folder_of_the_rules(
    qtbot: Any, window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    used = tmp_path / "used"
    other = tmp_path / "other"
    used.mkdir()
    other.mkdir()
    window.set_config_dir(used)
    d = window.show_config()
    monkeypatch.setattr(d, "confirm", Answers(True, True))
    d.folder.edit.setText(str(other))
    d.key.setCurrentText("emc.shield_end_a")
    d.value.setText("pigtail")
    assert d.set_value() == [other / "emc.json"]
    assert window.config_dir == used
    assert S.FOLDER_NOT_IN_USE.format(folder=used) in d.outcome.text()
    assert d.write_profile()
    assert window.config_dir == used
    assert d.use_folder() == other and window.config_dir == other


def test_profile_and_parts_import_ask_first(
    qtbot: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    d = _config(qtbot, tmp_path)
    no = Answers(False)
    monkeypatch.setattr(d, "confirm", no)
    assert d.write_profile() == []
    assert not list(tmp_path.iterdir())
    source = tmp_path / "parts.csv"
    source.write_text("part_id,description\nP1,a part\n")
    assert d.import_parts(source) is None
    assert not (tmp_path / "parts.json").exists()
    # the file names in the question, the full paths in its details (VIS4-29)
    assert len(no.asked) == 2 and "parts.csv" in no.asked[1][1]
    assert str(source) in no.details[1]


# ---- AUD-33, AUD-23: the Preview ---------------------------------------------------------------
SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="400" height="200">'
    '<rect width="400" height="200"/></svg>'
)


@pytest.fixture
def pane(qtbot: Any, store: DocStore) -> PreviewPane:
    p = PreviewPane(store)
    qtbot.addWidget(p)
    p.resize(600, 400)
    p.show()
    return p


def test_the_preview_says_drawing_while_it_draws(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch, store: DocStore, pane: PreviewPane
) -> None:
    gate = threading.Event()

    def slow(_inp: dict[str, Any], **_kw: Any) -> str:
        gate.wait(5)
        return SVG

    monkeypatch.setattr(wireviz, "parse", slow)
    monkeypatch.setattr(graphviz_check, "dot_available", lambda **_kw: True)
    store.apply("add", lambda d: d.add_connector("J1", "1-3"))
    pane.refresh()
    assert pane.message_label.text() == S.PREVIEW_DRAWING
    with qtbot.waitSignal(pane.rendered, timeout=5000):
        gate.set()
    assert pane.svg_widget.isVisibleTo(pane)


def test_an_old_diagram_is_marked_until_it_is_drawn_again(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch, store: DocStore, pane: PreviewPane
) -> None:
    monkeypatch.setattr(wireviz, "parse", lambda _i, **_k: SVG)
    monkeypatch.setattr(graphviz_check, "dot_available", lambda **_kw: True)
    store.apply("add", lambda d: d.add_connector("J1", "1-3"))
    with qtbot.waitSignal(pane.rendered, timeout=5000):
        pane.refresh()
    assert not pane.stale and not pane.state_label.isVisibleTo(pane)
    store.apply("add", lambda d: d.add_connector("J2", "1-3"))
    assert pane.stale and pane.state_label.text() == S.PREVIEW_STALE
    assert pane.state_label.isVisibleTo(pane)
    with qtbot.waitSignal(pane.rendered, timeout=5000):
        pane.refresh()
    assert not pane.stale and not pane.state_label.isVisibleTo(pane)


def test_the_diagram_zooms(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch, store: DocStore, pane: PreviewPane
) -> None:
    monkeypatch.setattr(wireviz, "parse", lambda _i, **_k: SVG)
    monkeypatch.setattr(graphviz_check, "dot_available", lambda **_kw: True)
    store.apply("add", lambda d: d.add_connector("J1", "1-3"))
    with qtbot.waitSignal(pane.rendered, timeout=5000):
        pane.refresh()
    view = pane.svg_widget
    fitted = view.zoom
    view.zoom_in()
    assert view.zoom > fitted
    view.zoom_out()
    view.zoom_out()
    assert view.zoom < fitted
    view.fit()
    assert view.zoom == pytest.approx(fitted)
    assert view.renderer().isValid()


def test_wireviz_warnings_are_shown_under_the_diagram(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch, store: DocStore, pane: PreviewPane
) -> None:
    def warns(_inp: dict[str, Any], **_kw: Any) -> str:
        print("Warning: unknown color QQ")
        return SVG

    monkeypatch.setattr(wireviz, "parse", warns)
    monkeypatch.setattr(graphviz_check, "dot_available", lambda **_kw: True)
    store.apply("add", lambda d: d.add_connector("J1", "1-3"))
    with qtbot.waitSignal(pane.rendered, timeout=5000):
        pane.refresh()
    assert pane.warnings == ["Warning: unknown color QQ"]
    assert "unknown color QQ" in pane.warnings_label.text()
    assert pane.warnings_label.isVisibleTo(pane)


# ---- AUD-34: unsaved work without a file name is kept ------------------------------------------
def _one_connector(window: MainWindow) -> None:
    window.store.apply("add", lambda d: d.add_connector("J1", "1-3"))


def test_untitled_work_gets_an_autosave_copy(window: MainWindow) -> None:
    _one_connector(window)
    assert window.autosave_timer.isActive()
    assert window.autosave_now()
    copies = list(untitled.folder().glob("untitled-*"))
    assert copies, "no autosave copy of the untitled harness"


def test_the_next_start_offers_the_copy_and_stays_empty(qtbot: Any, window: MainWindow) -> None:
    _one_connector(window)
    assert window.autosave_now()
    window.untitled.release()  # as after a crash: the copy stays, its holder is gone
    second = MainWindow()
    qtbot.addWidget(second)
    second.show()
    assert second.store.is_empty  # rule 7: the window starts empty
    assert second.start_card.kept_box.isVisibleTo(second)
    assert second.restore_untitled()
    assert "J1" in second.store.doc.connectors and not second.store.is_saved
    assert second.store.path is None
    assert not second.start_card.kept_box.isVisibleTo(second)
    second.ask_unsaved = lambda: "discard"  # type: ignore[method-assign]
    second.close()


def test_a_kept_copy_can_be_deleted(qtbot: Any, window: MainWindow) -> None:
    _one_connector(window)
    assert window.autosave_now()
    window.untitled.release()
    assert untitled.kept_copies()
    second = MainWindow()
    qtbot.addWidget(second)
    second.ask_delete_kept = lambda _kept: True  # type: ignore[method-assign]
    assert second.delete_untitled()
    assert untitled.kept_copies() == []
    assert not second.start_card.kept_box.isVisibleTo(second)


def test_the_copy_of_a_running_window_is_not_offered(qtbot: Any, window: MainWindow) -> None:
    _one_connector(window)
    assert window.autosave_now()
    assert untitled.kept_copies() == []  # this window holds it


def test_a_save_removes_the_untitled_copy(window: MainWindow, tmp_path: Path) -> None:
    _one_connector(window)
    assert window.autosave_now()
    assert window.save_as(tmp_path / "lead.yml")
    assert list(untitled.folder().glob("untitled-*.autosave")) == []


# ---- AUD-55: a second wire between the same pins -----------------------------------------------
def test_a_second_wire_on_the_same_pins_is_named(window: MainWindow) -> None:
    window.store.apply(
        "add", lambda d: (d.add_connector("J1", "1-2"), d.add_connector("J2", "1-2"))
    )
    first = window.store.apply("wire", lambda d: d.add_wire(("J1", "1"), ("J2", "1")))
    assert first is not None
    canvas: HarnessCanvas = window.canvas
    canvas._begin_wire(canvas.pin_dot("J1", "1"))
    canvas._finish_wire(canvas.pin_dot("J2", "1"))
    message = window.statusBar().currentMessage()
    assert S.WIRE_PARALLEL.split("{")[0].strip() in message
    assert f"{first[0]}" in message and "J1:1" in message and "J2:1" in message


# ---- AUD-56: the connector name message keeps its quotes ---------------------------------------
def test_a_refused_name_keeps_its_quotes(qtbot: Any, store: DocStore) -> None:
    d = AddConnectorDialog(store)
    qtbot.addWidget(d)
    d.present()
    d.name.setText("J 8")
    d.pins.setText("1-2")
    assert d.submit() is None
    text = d.note.text()
    assert text.count("'") % 2 == 0 and "J 8'" not in text.replace("'J 8'", ""), text


# ---- AUD-58: actions that can do nothing; Delete of a cable ------------------------------------
def test_connect_pins_needs_a_connector(window: MainWindow) -> None:
    assert not window.actions_["connect_pins"].isEnabled()
    _one_connector(window)
    assert window.actions_["connect_pins"].isEnabled()


def test_delete_takes_a_selected_cable(window: MainWindow, bench_yml: Path) -> None:
    assert window.open_file(bench_yml)
    window.store.select([cable_id("C1")])
    assert window.delete_selection()
    assert "C1" not in window.store.doc.cables
    window.store.undo_stack.undo()
    assert "C1" in window.store.doc.cables


# ---- AUD-59: toolbar -----------------------------------------------------------------------------
def test_connect_pins_has_its_own_icon() -> None:
    assert ACTION_ICONS["connect_pins"] != ACTION_ICONS["wire"]
    assert ACTION_ICONS["connect_pins"] in ICONS


def test_undo_and_redo_always_show_their_icon_only(window: MainWindow) -> None:
    """POL-02 (was AUD-59): Undo and Redo are a pair with their icon only at every width; the
    texts of the other buttons go first by `COMPACT_TOOLS`."""
    assert "undo" not in COMPACT_TOOLS and "redo" not in COMPACT_TOOLS
    bar = window.toolbar
    for width in range(1440, 500, -40):
        window.resize(width, 800)
        QApplication.processEvents()
        window._fit_file_label()
        for key in ("undo", "redo"):
            button = bar.widgetForAction(window.actions_[key])
            assert isinstance(button, QToolButton)
            assert button.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonIconOnly, width


# ---- AUD-60: canvas keys and cable names -------------------------------------------------------
def test_zoom_and_fit_are_in_the_edit_menu(window: MainWindow, bench_yml: Path) -> None:
    assert window.open_file(bench_yml)
    for key, keys in (("zoom_in", "Ctrl++"), ("zoom_out", "Ctrl+-"), ("fit", "Ctrl+0")):
        assert window.actions_[key].shortcut().toString() == keys
    before = window.canvas.transform().m11()
    window.actions_["zoom_in"].trigger()
    assert window.canvas.transform().m11() > before
    window.actions_["zoom_out"].trigger()
    window.actions_["zoom_out"].trigger()
    assert window.canvas.transform().m11() < before


def test_a_cable_of_several_wires_shows_its_name(window: MainWindow, bench_yml: Path) -> None:
    assert window.open_file(bench_yml)
    labels = window.canvas.cable_labels
    assert "C1" in labels and labels["C1"].text() == "C1"
    assert "W1" not in labels  # a one-wire cable: the wire tooltip names it


# ---- AUD-61: Inspector wording -------------------------------------------------------------------
def test_inspector_labels_are_plain_words() -> None:
    assert label_of("shield_end_a") == "Shield end A"
    assert label_of("shield_pin_b") == "Shield pin B"


def test_empty_choices_say_not_given(window: MainWindow, bench_yml: Path) -> None:
    assert window.open_file(bench_yml)
    window.store.select([])
    editors = window.inspector.editors
    for key in ("template_name", "template_sheetsize"):
        assert editors[key].itemText(0) == S.NOT_GIVEN


def test_the_wire_label_field_is_named_as_in_the_wire_list(
    window: MainWindow, bench_yml: Path
) -> None:
    assert window.open_file(bench_yml)
    window.store.select([wire_id("C1", 1)])
    form = window.inspector.scroll_area.widget().layout()
    labels = [
        w.text()
        for i in range(form.rowCount())
        if (it := form.itemAt(i, form.ItemRole.LabelRole)) is not None
        and (w := it.widget()) is not None
    ]
    assert S.WIRE_LABEL in labels and "Signal" not in labels


# ---- AUD-22: the Wires tab header ----------------------------------------------------------------
def test_the_wires_tab_says_wire_label(window: MainWindow) -> None:
    model = window.wires.model
    headers = [model.headerData(i, Qt.Orientation.Horizontal) for i in range(model.columnCount())]
    assert "Wire label" in headers and "Signal" not in headers


# ---- AUD-63: the selection does not look like a blue wire ---------------------------------------
def test_a_selected_wire_has_a_dashed_outline_and_its_colour_in_words(
    window: MainWindow, bench_yml: Path
) -> None:
    assert window.open_file(bench_yml)
    item = window.canvas.wire_item("C1", 1)
    halo = item.pens()[0]
    assert halo.style() != Qt.PenStyle.SolidLine
    assert "WH" in item.toolTip()


# ---- AUD-64: the folder of the file in the title -------------------------------------------------
def test_the_title_names_the_folder(window: MainWindow, bench_yml: Path, tmp_path: Path) -> None:
    rev = tmp_path / "projB" / "rev_B"
    rev.mkdir(parents=True)
    path = rev / "bench.yml"
    path.write_text(bench_yml.read_text())
    assert window.open_file(path)
    assert "rev_B" in window.windowTitle() and window.windowTitle().startswith("bench.yml")
    assert str(path) in window.file_label.toolTip()  # the toolbar: the name, the path on hover


# ---- AUD-79: dead code ---------------------------------------------------------------------------
def test_unused_names_are_gone() -> None:
    from hds.gui import icons, inspector
    from hds.gui.theme import fonts, tokens

    assert not hasattr(fonts, "LICENCE_FILES")
    assert not hasattr(icons, "ICON_NAMES")
    assert not hasattr(tokens, "ROW_HEIGHT") and not hasattr(tokens, "RADIUS_PANEL")
    assert "_form_host" not in inspector.Inspector.__init__.__code__.co_names


# ---- AUD-83: an unexpected error is logged and shown ---------------------------------------------
def test_an_unexpected_error_is_logged_and_shown(qtbot: Any, window: MainWindow) -> None:
    from hds.gui import app

    shown: list[QMessageBox] = []
    app.install_error_handler(shown.append)
    try:
        try:
            raise TypeError("a bug in a slot")
        except TypeError:
            sys.excepthook(*sys.exc_info())
    finally:
        sys.excepthook = sys.__excepthook__
    log = app.error_log()
    assert log.parent == untitled.settings_folder()
    text = log.read_text(encoding="utf-8")
    assert "TypeError: a bug in a slot" in text and "Traceback" in text
    assert shown and str(log) in shown[0].text() + shown[0].informativeText()
    for box in shown:
        box.close()


# ---- handoffs: the waiver record and the look of an old check ----------------------------------
def _warning_window(window: MainWindow, bench_yml: Path) -> tuple[CheckDialog, Finding]:
    assert window.open_file(bench_yml)
    dialog = window.show_check()
    warnings = [f for f in dialog._findings if f.severity == "warning"]
    assert warnings, "bench.yml has no warning to waive"
    return dialog, warnings[0]


def test_a_waiver_records_the_finding_who_and_when(window: MainWindow, bench_yml: Path) -> None:
    dialog, finding = _warning_window(window, bench_yml)
    index = dialog._findings.index(finding)
    group = dialog.tree.topLevelItem(0)
    dialog.tree.setCurrentItem(group.child(index))
    waive = dialog.waive_selected()
    assert waive is not None
    waive.reason.setText("accepted for the bench")
    waive.by.setText("A. Person")
    assert waive.submit()
    w: Waiver = window.store.doc.meta.waivers[-1]
    assert (w.finding, w.waived_by, w.waived_on) == (
        finding.message,
        "A. Person",
        date.today().isoformat(),
    )
    texts = [
        dialog.tree.topLevelItem(1).child(i).text(2)
        for i in range(dialog.tree.topLevelItem(1).childCount())
    ]
    assert any("A. Person" in t and date.today().isoformat() in t for t in texts), texts


def test_a_waiver_whose_finding_changed_is_listed(window: MainWindow, bench_yml: Path) -> None:
    dialog, finding = _warning_window(window, bench_yml)
    old = Waiver(finding.rule_id, finding.target, "ok", "an older text", "A. Person", "2026-01-01")
    window.store.apply("waive", lambda d: d.meta.waivers.append(old))
    dialog.run()
    groups = [dialog.tree.topLevelItem(i).text(0) for i in range(dialog.tree.topLevelItemCount())]
    assert any(g.startswith(S.GROUP_NO_LONGER.split("(")[0].strip()) for g in groups), groups


def test_an_old_check_looks_grey(window: MainWindow, bench_yml: Path) -> None:
    """The list fades, the column header stays as it is (VIS-07: the effect is on the
    viewport; on the tree it turned the header into a dark block)."""
    dialog, _finding = _warning_window(window, bench_yml)
    assert dialog.tree.graphicsEffect() is None
    viewport = dialog.tree.viewport()
    assert viewport.graphicsEffect() is None or not viewport.graphicsEffect().isEnabled()
    window.store.apply("add", lambda d: d.add_connector("J9", "1-2"))
    assert dialog.stale
    effect = viewport.graphicsEffect()
    assert effect is not None and effect.isEnabled()
    assert dialog.tree.graphicsEffect() is None  # the header is not faded
    header = dialog.tree.header()
    image = header.grab().toImage()
    background = current_theme().color("bg.surface")
    corner = image.pixelColor(image.width() - 3, image.height() // 2)
    assert abs(corner.lightness() - background.lightness()) < 40, corner.name()
    dialog.run()
    assert not viewport.graphicsEffect().isEnabled()


def test_settings_folder_is_the_test_folder(tmp_path: Path) -> None:
    """The copies and the log go next to the settings file (here the folder of the test)."""
    assert untitled.settings_folder() == tmp_path
    assert untitled.folder().parent == tmp_path
    assert os.path.basename(untitled.folder()) == untitled.FOLDER_NAME


def test_the_config_window_writes_the_chosen_profile_and_keeps_a_family(
    qtbot: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R95: the profile list holds each opt-in profile; mil-dtl-83513 writes its family into
    parts.json, keeps a family of the same name that a person wrote and says so."""
    from hds.config import PROFILES

    d = _config(qtbot, tmp_path)
    assert [d.profile.itemText(i) for i in range(d.profile.count())] == list(PROFILES)
    asked = Answers(True, True)
    monkeypatch.setattr(d, "confirm", asked)
    d.profile.setCurrentText("mil-dtl-83513")
    written = d.write_profile()
    assert tmp_path / "parts.json" in written
    assert "mil-dtl-83513" in asked.asked[0][1]
    parts = json.loads((tmp_path / "parts.json").read_text(encoding="utf-8"))
    assert parts["families"]["Micro-D (MIL-DTL-83513)"]["ratings"] == {"contact_current_a": 3}
    assert not (tmp_path / "derating.json").read_text(encoding="utf-8").count("factor")
    own = {"match": ["EX-MICRO-*"], "ratings": {"contact_current_a": 1}}
    parts["families"]["Micro-D (MIL-DTL-83513)"] = own
    (tmp_path / "parts.json").write_text(json.dumps(parts), encoding="utf-8")
    d.write_profile()
    assert "Kept 1 value" in d.outcome.text()
    again = json.loads((tmp_path / "parts.json").read_text(encoding="utf-8"))
    assert again["families"]["Micro-D (MIL-DTL-83513)"] == own


def test_families_are_a_key_of_the_config_window(
    qtbot: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R95: parts.families is set in the Config window as one JSON value, with the checks of
    config --set; a bad family is refused and nothing is written."""
    d = _config(qtbot, tmp_path)
    monkeypatch.setattr(d, "confirm", Answers(True, True))
    d.key.setCurrentText("parts.families")
    assert d.key.currentText() == "parts.families"
    d.value.setText('{"EXAMPLE micro": {"match": "M83513/*", "ratings": {"x": 1}}}')
    assert d.set_value() == [] and not (tmp_path / "parts.json").exists()
    assert "parts.families" in d.outcome.text()
    family = {"EXAMPLE micro": {"match": ["M83513/*"], "ratings": {"contact_current_a": 3}}}
    d.value.setText(json.dumps(family))
    assert d.set_value() == [tmp_path / "parts.json"]
    assert json.loads((tmp_path / "parts.json").read_text())["families"] == family
