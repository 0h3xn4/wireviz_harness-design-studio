# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The Workbench side of the documentation audit (roadmap R150, DOCS-nn of the audit report):
texts that said something else than the Workbench does. EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.commands import DocStore
from hds.gui.main_window import MainWindow
from hds.gui.wires_table import WiresTable
from hds.yaml_writer import HarnessDoc

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


# ---- DOCS-03: a pasted length of a cable that is there sets all its wires ---------------------
def test_a_paste_that_sets_the_length_of_a_cable_says_so(qtbot: Any, store: DocStore) -> None:
    def build(d: HarnessDoc) -> None:
        d.add_connector("J1", "1-4")
        d.add_connector("J2", "1-4")

    store.apply("Set up", build)
    table = WiresTable(store)
    qtbot.addWidget(table)
    messages: list[str] = []
    store.message.connect(messages.append)
    rows = "".join(f"J1:{n}\tJ2:{n}\tW1\t0.5 m\n" for n in (1, 2, 3))
    assert table.paste_text("From\tTo\tCable\tLength\n" + rows)
    assert messages[-1] == "3 wires added, 0 changed."  # a new cable: nothing else changed
    assert table.paste_text("From\tTo\tCable\tLength\nJ1:4\tJ2:4\tW1\t450 mm\n")
    assert messages[-1] == "1 wires added, 0 changed. Length of all 4 wires of W1 set to 0.45 m."
    assert table.paste_text("From\tTo\tCable\tLength\nJ1:4\tJ2:4\tW1\t450 mm\n")
    assert "Length of all" not in messages[-1]  # the same length: no word about the cable


# ---- DOCS-22, DOCS-64: window texts -----------------------------------------------------------
def test_the_export_text_says_what_export_does() -> None:
    assert not S.EXPORT_TEXT.startswith("Writes the .yml")
    assert S.EXPORT_TEXT.startswith("Saves the harness")
    # the details are the help of the folder field: NVDA reads the intro again (A11YWIN-03)
    assert "The harness is saved first and exported from its file" in S.EXPORT_FOLDER_HELP
    assert "harness.yml" in S.EXPORT_FOLDER_HELP


def test_the_new_harness_note_is_about_no_tick() -> None:
    note = S.BLK_NEW_NONE_CHOSEN.format(block="PCDU")
    assert note == "If no connector is ticked: one connector PCDU to fill in (one pin)."


# ---- DOCS-65: one warning in the head of the System tab ---------------------------------------
PLAN = """\
format: 1
title: Head test (EXAMPLE)
blocks:
  OBC: {type: flight, models: [FM]}
  PCDU: {type: flight, models: [FM]}
interfaces:
- {id: IF-1, from: PCDU, to: OBC, type: power}
"""


def test_the_head_says_1_warning(qtbot: Any, tmp_path: Path) -> None:
    (tmp_path / "system.blocks.yaml").write_text(PLAN, encoding="utf-8")
    editor = BlockEditor(tmp_path, lock_files=False)
    qtbot.addWidget(editor)
    editor.load()
    head = editor.head_text()
    assert "0 errors · 1 warning" in head and "1 warnings" not in head


# ---- DOCS-66: Save offers the next name of the series of the kind ------------------------------
def test_save_offers_the_next_name_of_the_kind(window: MainWindow, tmp_path: Path) -> None:
    for name, kind in (("W101", "Flatsat"), ("W102", "Flatsat"), ("W201", "Bench")):
        shutil.copy(FIXTURES / "bench.yml", tmp_path / f"{name}.yml")
        (tmp_path / f"{name}.meta.yaml").write_text(f"harness:\n  kind: {kind}\n", encoding="utf-8")
    window.new_file("Flatsat")
    window.new_folder = tmp_path
    assert window.proposed_name() == "W103.yml"  # as New harnesses… names it
    window.new_file("Bench")
    window.new_folder = tmp_path
    assert window.proposed_name() == "W202.yml"
    window.new_file()
    window.new_folder = tmp_path
    assert window.proposed_name() == "W202.yml"  # no kind: the series of the whole folder
