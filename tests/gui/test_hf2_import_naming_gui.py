# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 2, batch F3 (import and naming), in the Workbench.

- HF2-07: an import opens with the config folder next to it (else none), never the one of the
  harness open before, and Save As of an import takes the config folder of its new place. Task:
  import a tool harness, save it into the project, Check. Likely error: trusting that the saved
  harness uses the project's config/. Consequence: another project's approved parts and limits.
- HF2-06: the templates files of a single import are named in the main text of the notes box.
- HF2-17: two templates files that differ: the person chooses, Cancel is the default.
- HF2-16: a batch with lengths without a unit in several files can be answered per file.
- HF2-05: Connect by signal names leaves a partner name that reads both ways unticked.
- HF2-23: New harness from a link says that two connectors have the interface."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
import yaml
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog, QLabel, QMessageBox

from hds.block_harness import EndChoice
from hds.gui import strings as S
from hds.gui import tool_import_gui
from hds.gui.block_harness_commands import LinkHarnessDialog
from hds.gui.commands import DocStore
from hds.gui.edit_dialogs import ConnectDialog
from hds.gui.main_window import MainWindow
from hds.meta import ConnectorMeta
from hds.yaml_writer import HarnessDoc

AIT = Path(__file__).resolve().parents[1] / "fixtures" / "tool_format" / "ait"
HTV = "EXAMPLE_HTV32-inside.yaml"
SAT = "EXAMPLE_SAT_RW-D01-P02-H101.yaml"
TH1 = "EXAMPLE_TH1-VRW_StandAlone.yaml"

Shown = list[tuple[str, str, str]]


def _answer(monkeypatch: pytest.MonkeyPatch, labels: dict[str, str]) -> Shown:
    """Each message box is recorded and answered with the button `labels[title]`."""
    shown: Shown = []

    def answer(box: QMessageBox) -> int:
        shown.append((box.windowTitle(), box.text(), box.informativeText()))
        for b in box.buttons():
            if b.text() == labels.get(box.windowTitle()):
                b.click()
        return 0

    monkeypatch.setattr(QMessageBox, "exec", answer)
    return shown


def _config(folder: Path) -> Path:
    (folder / "config").mkdir(parents=True)
    return folder / "config"


# ---- HF2-07 ------------------------------------------------------------------------------------
def test_an_import_never_keeps_the_config_of_the_harness_open_before(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _answer(monkeypatch, {S.LENGTH_UNIT_TITLE: S.LENGTH_IN_M})
    window.set_config_dir(_config(tmp_path / "A"))  # the project open before
    proj = tmp_path / "B"
    shutil.copytree(AIT, proj)
    assert tool_import_gui.import_harness(window, proj / HTV, confirmed=True)
    assert window.config_dir is None  # B has no config folder
    target = tmp_path / "C"
    config_c = _config(target)
    assert window.save_as(target / "HTV32.yml")
    assert window.config_dir == config_c
    assert S.CONFIG_NEXT_TO in window.config_text()  # in words (R216 PATHS-07)
    # an import next to a config folder takes it at once
    config_b = _config(proj)
    assert tool_import_gui.import_harness(window, proj / SAT, confirmed=True)
    assert window.config_dir == config_b


# ---- HF2-06 / HF2-17 ---------------------------------------------------------------------------
def test_the_templates_file_is_named_in_the_main_text_and_beats_a_remembered_one(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    old = tmp_path / "old_parts.yaml"
    text = (AIT / "templates" / "EXAMPLE_parts.yaml").read_text(encoding="utf-8")
    old.write_text(text.replace("EXAMPLE D-sub 9 plug", "OLD D-sub 9 plug"), encoding="utf-8")
    tool_import_gui.settings().setValue(tool_import_gui.TEMPLATES_KEY, [str(old)])
    proj = tmp_path / "B"
    shutil.copytree(AIT, proj)
    shown = _answer(monkeypatch, {S.LENGTH_UNIT_TITLE: S.LENGTH_IN_M})
    assert tool_import_gui.import_harness(window, proj / HTV, confirmed=True)
    plug = window.store.doc.data["connectors"]["Dsub9_1"]["type"]
    assert plug == "EXAMPLE D-sub 9 plug"
    notes = next(s for s in shown if s[0] == S.IMPORT_NOTES_TITLE)
    assert S.TEMPLATES_USED.format(files="templates/EXAMPLE_parts.yaml") in notes[1]


def test_two_templates_files_that_differ_are_asked_and_cancel_opens_nothing(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    proj = tmp_path / "B"
    shutil.copytree(AIT, proj)
    text = (AIT / "templates" / "EXAMPLE_parts.yaml").read_text(encoding="utf-8")
    rev = proj / "templates" / "EXAMPLE_parts-rev1.yaml"
    rev.write_text(text.replace("EXAMPLE D-sub 9 plug", "OLD REV plug"), encoding="utf-8")
    boxes: list[QMessageBox] = []

    def look(box: QMessageBox) -> int:
        boxes.append(box)
        return 0

    monkeypatch.setattr(QMessageBox, "exec", look)
    assert not tool_import_gui.import_harness(window, proj / HTV, confirmed=True)
    box = boxes[-1]
    assert box.windowTitle() == S.TEMPLATES_CONFLICT_TITLE
    assert "EXAMPLE_parts-rev1.yaml" in box.informativeText()
    assert box.defaultButton() is box.button(QMessageBox.StandardButton.Cancel)
    # the person chooses the file: it is used
    chosen = proj / "templates" / "EXAMPLE_parts.yaml"
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *a, **k: ([str(chosen)], ""))
    _answer(
        monkeypatch,
        {S.TEMPLATES_CONFLICT_TITLE: S.CHOOSE_TEMPLATES, S.LENGTH_UNIT_TITLE: S.LENGTH_IN_M},
    )
    assert tool_import_gui.import_harness(window, proj / HTV, confirmed=True)
    assert window.store.doc.data["connectors"]["Dsub9_1"]["type"] == "EXAMPLE D-sub 9 plug"


# ---- HF2-16 ------------------------------------------------------------------------------------
def test_lengths_without_a_unit_can_be_given_per_file(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    answers = iter([S.LENGTH_PER_FILE, S.LENGTH_IN_MM, S.LENGTH_IN_M])
    titles: list[str] = []

    def answer(box: QMessageBox) -> int:
        titles.append(box.windowTitle())
        label = next(answers)
        for b in box.buttons():
            if b.text() == label:
                b.click()
        return 0

    monkeypatch.setattr(QMessageBox, "exec", answer)
    bare = [("a.yaml", "W1", "450"), ("b.yaml", "W9", "2.5")]
    assert tool_import_gui.ask_length_units(window, bare) == {"a.yaml": "mm", "b.yaml": "m"}
    assert titles[1:] == [
        S.LENGTH_UNIT_FILE_TITLE.format(name="a.yaml"),
        S.LENGTH_UNIT_FILE_TITLE.format(name="b.yaml"),
    ]
    # one file: no per-file button
    boxes: list[QMessageBox] = []
    monkeypatch.setattr(QMessageBox, "exec", lambda box: boxes.append(box) or 0)
    tool_import_gui.ask_length_unit(window, bare[:1])
    assert S.LENGTH_PER_FILE not in [b.text() for b in boxes[-1].buttons()]


def test_a_batch_writes_the_unit_chosen_for_each_file(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    proj = tmp_path / "B"
    shutil.copytree(AIT, proj)
    monkeypatch.setattr(
        tool_import_gui, "ask_length_units", lambda _w, bare: {b[0]: "mm" for b in bare}
    )
    _answer(monkeypatch, {})
    out = tmp_path / "out"
    results = tool_import_gui.import_many(window, [proj], out)
    assert results and all(r.ok for r in results)
    data = yaml.safe_load((out / Path(SAT).with_suffix(".yml")).read_text(encoding="utf-8"))
    units = {c.get("length_unit") for c in data["cables"].values() if "length" in c}
    assert units == {"mm"}


# ---- HF2-05 ------------------------------------------------------------------------------------
def test_connect_leaves_a_partner_name_that_reads_both_ways_unticked(
    qtbot: Any, store: DocStore
) -> None:
    def build(d: HarnessDoc) -> None:
        for cid, names, dev in (
            ("J1", ["PL_TX", "PL_RX", "GND"], "OBC"),
            ("P1", ["TX", "RX", "GND"], "PL"),
        ):
            d.add_connector(cid, "1-3")
            for i, name in enumerate(names, start=1):
                d.set_signal(cid, str(i), name)
            d.meta.connectors[cid] = ConnectorMeta(mates_device=dev)

    store.apply("Set up", build)
    d = ConnectDialog(store, "J1", "P1")
    qtbot.addWidget(d)
    states = [d.tree.topLevelItem(i).checkState(0) for i in range(d.tree.topLevelItemCount())]
    assert states.count(Qt.CheckState.Checked) == 1  # GND only
    assert states.count(Qt.CheckState.Unchecked) == 4
    assert S.MATCH_CHOOSE.format(n=4) in d.outcome.text()
    d.add()
    assert len(store.doc.wires()) == 1


# ---- HF2-23 ------------------------------------------------------------------------------------
def test_new_harness_says_that_two_connectors_have_the_interface(qtbot: Any) -> None:
    end = EndChoice("PCDU", "PCDU", (), (("J5", "CAN bus"), ("J6", "CAN bus")), choose=("J5", "J6"))
    dialog = LinkHarnessDialog(["IF-6"], [], None, [end])
    qtbot.addWidget(dialog)
    assert not any(t.isChecked() for t in dialog.ticks["PCDU"].values())
    labels = [w.text() for w in dialog.findChildren(QLabel)]
    assert S.BLK_NEW_CHOOSE_ONE.format(n=2, device="PCDU") in labels
