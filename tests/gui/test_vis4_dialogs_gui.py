# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 4, batch Y5 (R-VISF-14 to R-VISF-29): the Config window (Add MPNs to families,
its size, the Import parts question), Paste with columns, the Types window, the grouped Check,
the grammar of two messages, the overview hint on the start card and Parts of the project. Each
test fails on the code before its fix. Every name and part number here is EXAMPLE data."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtWidgets import QApplication, QGroupBox, QWidget

from hds.config import write_profile
from hds.drc.parts import import_parts
from hds.gui import strings as S
from hds.gui.commands import DocStore
from hds.gui.config_dialog import ConfigDialog
from hds.gui.main_window import MainWindow
from hds.gui.pin_table import PinTableDialog
from hds.gui.project_parts_dialog import ProjectPartsDialog
from hds.gui.types_dialog import TypesDialog
from hds.meta import ConnectorMeta
from hds.part_replace import HarnessChange, Replacement, ReplacePlan
from hds.yaml_writer import HarnessDoc

MICRO = "Micro-D (MIL-DTL-83513)"
NANO = "EX-Nano (EXAMPLE)"


def _pump() -> None:
    for _ in range(3):
        QApplication.processEvents()


# ---- VIS4-14: Add MPNs to families asks for each MPN, nothing preselected ----------------------
def _two_families(tmp_path: Path) -> Path:
    folder = tmp_path / "project"
    cfg = folder / "config"
    cfg.mkdir(parents=True)
    d = HarnessDoc()
    d.add_connector("EX_NANO", "1-2")
    d.add_connector("EX_MICRO", "1-2", type="Micro-D 9 socket")
    d.add_connector("EX_UNIT", "1-2")
    d.set_connector("EX_NANO", mpn="EX-NANO-1")
    d.set_connector("EX_MICRO", mpn="EX-MD-25")
    d.meta.connectors["EX_NANO"] = ConnectorMeta(pigtail="EX-CODE")
    d.add_wire(("EX_NANO", "1"), ("EX_UNIT", "1"))
    d.add_wire(("EX_MICRO", "1"), ("EX_UNIT", "2"))
    d.save(folder / "EX_H1.yml")
    write_profile(cfg, "mil-dtl-83513")
    data = json.loads((cfg / "parts.json").read_text(encoding="utf-8"))
    data["families"][NANO] = {"match": ["EX-N9*"], "ratings": {"x": 1}}
    (cfg / "parts.json").write_text(json.dumps(data), encoding="utf-8")
    return cfg


def test_add_mpns_to_families_asks_for_each_mpn_with_nothing_preselected(
    qtbot: Any, tmp_path: Path
) -> None:
    """Fails before VIS4-14: one family for every connector, the first one preselected."""
    from hds.gui.config_dialog import FamilyPickDialog

    cfg = _two_families(tmp_path)
    d = ConfigDialog(cfg)
    qtbot.addWidget(d)
    d.present()
    assert d.add_family_patterns() == []  # nothing is written before Add
    pick = d.family_dialog
    assert isinstance(pick, FamilyPickDialog) and pick.isVisible()
    assert sorted(pick.patterns) == ["EX-MD-25", "EX-NANO-1"]
    assert all(c.currentData() is None for c in pick.choices)  # "leave out" in every row
    assert not pick.add_button.isEnabled()  # Add at once cannot add a family
    assert pick.chosen() == {}
    nano = pick.choices[pick.patterns.index("EX-NANO-1")]
    nano.setCurrentIndex(nano.findData(NANO))
    assert pick.add_button.isEnabled()
    pick.accept()
    data = json.loads((cfg / "parts.json").read_text(encoding="utf-8"))
    assert data["families"][NANO]["match"] == ["EX-N9*", "EX-NANO-1"]
    assert data["families"][MICRO]["match"] == ["M83513/*"]  # left out: not touched
    assert "EX-NANO-1" in d.outcome.text()


# ---- VIS4-15: Paste with columns guesses from the values, not by position ----------------------
@pytest.fixture
def pin_dialog(qtbot: Any, store: DocStore) -> PinTableDialog:
    def harness(doc: HarnessDoc) -> None:
        doc.add_connector("J1", "1-4", type="EXAMPLE plug")
        doc.add_connector("J2", "1-4")
        doc.add_wire(("J1", "1"), ("J2", "1"))

    store.apply("set-up", harness)
    store.undo_stack.clear()
    d = PinTableDialog(store, "J1")
    qtbot.addWidget(d)
    d.present()
    return d


def test_paste_with_columns_leaves_out_what_the_values_do_not_name(
    pin_dialog: PinTableDialog,
) -> None:
    """Fails before VIS4-15: colours were preset to Function and notes to Direction."""
    pin_dialog.paste_with_columns("1\tRD\tPWR-IN\tEX note\n2\tBK\tPWR-RET\tEX other\n")
    pick = pin_dialog.column_dialog
    assert pick is not None
    assert pick.chosen() == ["pin", None, "direction", None]
    assert pick.preview.text() == S.PASTE_PREVIEW.format(cells="Pin 1; Direction PWR-IN")
    assert pick.paste_button.isEnabled()
    pick.choices[1].setCurrentIndex(pick.choices[1].findData("direction"))
    assert not pick.paste_button.isEnabled()  # a column picked twice
    assert "picked twice" in pick.preview.text()
    pick.close()
    pin_dialog.paste_with_columns("RD\tEX note\nBK\tEX other\n")
    pick = pin_dialog.column_dialog
    assert pick is not None and pick.chosen() == [None, None]
    assert pick.preview.text() == S.PASTE_PREVIEW_NONE and not pick.paste_button.isEnabled()


# ---- VIS4-19: the joint prefix in a box of its own ---------------------------------------------
def test_the_joint_prefix_is_in_a_harness_box_above_the_sections(
    qtbot: Any, tmp_path: Path
) -> None:
    """Fails before VIS4-19: the row sat under the table of Block types."""
    cfg = tmp_path / "config"
    cfg.mkdir()
    dialog = TypesDialog(tmp_path, cfg)
    qtbot.addWidget(dialog)
    box: QWidget | None = dialog.joint_prefix.parentWidget()
    while box is not None and not isinstance(box, QGroupBox):
        box = box.parentWidget()
    assert isinstance(box, QGroupBox) and box.title() == "Harness"
    assert dialog.box.indexOf(box) < dialog.box.indexOf(dialog.section)
    assert dialog.box.indexOf(box) < dialog.box.indexOf(dialog.table)


# ---- VIS4-20: the Config window keeps room for its rows ----------------------------------------
def test_the_config_window_rows_do_not_overlap_when_it_is_short(qtbot: Any, tmp_path: Path) -> None:
    """Fails before VIS4-20: Key, Value and Source were drawn over each other."""
    d = ConfigDialog(tmp_path)
    qtbot.addWidget(d)
    d.present()
    d.outcome.setText("Parts: 12 added, 9 updated. Columns read: EXAMPLE A, EXAMPLE B. " * 4)
    _pump()
    d.resize(560, 420)
    _pump()
    layout = d.layout()
    assert layout is not None
    assert d.height() >= layout.totalMinimumHeightForWidth(d.width())
    assert d.key.height() >= d.key.minimumSizeHint().height()
    assert d.key.geometry().bottom() < d.value.geometry().top()
    assert d.value.geometry().bottom() < d.source.geometry().top()


# ---- VIS4-21: the rows of a folded group show the target, the rule is in the group row --------
def test_the_rows_of_a_folded_check_group_show_no_cut_rule_name(
    window: MainWindow, tmp_path: Path
) -> None:
    """Fails before VIS4-21: the indented rows repeated the rule, cut to "warning: part-…"."""
    pins = list(range(1, 9))  # enough cables without a length to fold into one row
    cables = "".join(f"  W{i}: {{wirecount: 1, colors: [WH]}}\n" for i in pins)
    conns = "".join(f"  - [{{J1: [{i}]}}, {{W{i}: [1]}}, {{J2: [{i}]}}]\n" for i in pins)
    yml = tmp_path / "EXAMPLE.yml"
    yml.write_text(
        f"connectors:\n  J1: {{pins: {pins}, pn: EX-1}}\n  J2: {{pins: {pins}, pn: EX-2}}\n"
        f"cables:\n{cables}connections:\n{conns}",
        encoding="utf-8",
    )
    assert window.open_file(yml)
    dialog = window.show_check()
    findings = dialog.tree.topLevelItem(0)
    assert findings is not None
    rows = [findings.child(i) for i in range(findings.childCount())]
    group = next(r for r in rows if r is not None and r.text(0).endswith("length-missing"))
    assert group.childCount() == len(pins)
    group.setExpanded(True)
    child = group.child(0)
    assert child is not None
    assert child.text(0) == "" and child.text(1) == "W1"
    assert child.toolTip(0).endswith("length-missing")


# ---- VIS4-22: plural forms ---------------------------------------------------------------------
def test_the_replace_summary_and_the_messages_use_plural_forms(tmp_path: Path) -> None:
    """Fails before VIS4-22: "1 items in 1 harness(es)", "item(s)", four dots."""
    rep = Replacement("EX-OLD", "EX-NEW")
    one = HarnessChange("A", tmp_path / "A.yml", ["connector J1: pn EX-OLD -> EX-NEW"])
    plan = ReplacePlan(tmp_path, rep, [one])
    assert plan.summary() == "EX-OLD -> EX-NEW: 1 item in 1 harness"
    two = HarnessChange(
        "B",
        tmp_path / "B.yml",
        ["connector J1: pn EX-OLD -> EX-NEW", "connector J2: pn EX-OLD -> EX-NEW"],
        refused=["connector J3: EXAMPLE reason", "connector J4: EXAMPLE reason"],
    )
    plan = ReplacePlan(tmp_path, rep, [one, two], problems=[(tmp_path / "C.yml", "EXAMPLE")])
    assert plan.summary() == (
        "EX-OLD -> EX-NEW: 3 items in 2 harnesses; 2 items left; 1 harness cannot be read"
    )
    assert not S.PASTE_UNKNOWN_HEADING.endswith("….")
    assert "(es)" not in S.UPDATE_PROJECT_DONE


# ---- VIS4-23: no "click a line" on the start card ----------------------------------------------
def test_the_overview_asks_for_a_harness_when_none_is_open(window: MainWindow) -> None:
    """Fails before VIS4-23: the status line asked to click a line that was not there."""
    assert window.store.is_empty
    window.show_overview(True)
    message = window.statusBar().currentMessage()
    assert "click a line" not in message and "harness" in message


# ---- VIS4-27: Parts of the project -------------------------------------------------------------
PARTS_CSV = (
    "Part,Category,Manufacturer,Part number,Description,Generic\n"
    "GEN-MD09-F,connector,,,Micro-D 9 socket generic (EXAMPLE),yes\n"
    "EX-MD09-F,connector,EXAMPLE Co,EX-MD9S-01,Micro-D 9 socket (EXAMPLE),no\n"
)


def test_parts_of_the_project_writes_no_and_keeps_the_table_height(
    window: MainWindow, tmp_path: Path
) -> None:
    """Fails before VIS4-27: Generic was blank for "no"; the table lost rows to the details."""
    root = tmp_path / "proj"
    (root / "config").mkdir(parents=True)
    src = tmp_path / "parts.csv"
    src.write_text(PARTS_CSV, encoding="utf-8")
    assert import_parts(src, root / "config").ok
    (root / "A.yml").write_text(
        "connectors:\n  J1:\n    pn: GEN-MD09-F\n    pins: [1]\n"
        "  J2:\n    mpn: EX-OTHER-9\n    pins: [1]\n"
        "cables:\n  W1:\n    wirecount: 1\n    length: 1\n"
        "connections:\n  - - J1: [1]\n    - W1: [1]\n    - J2: [1]\n",
        encoding="utf-8",
    )
    window.open_file(root / "A.yml")
    window.actions_["project_parts"].trigger()
    _pump()
    dialog = window.dialogs["project_parts"]
    assert isinstance(dialog, ProjectPartsDialog)
    generic = [dialog.table.item(r, 5).text() for r in range(dialog.table.rowCount())]
    assert S.YES in generic and S.NO in generic and "" not in generic
    assert dialog.select_part("GEN-MD09-F")
    _pump()
    dialog.setMaximumHeight(dialog.height())  # as on a small screen: the window cannot grow
    _pump()
    before = dialog.table.height()
    dialog.new.setEditText("EX-MD09-F")
    _pump()
    assert "EXAMPLE Co" in dialog.details.text()
    assert dialog.table.height() == before


# ---- VIS4-29: the Import parts question names the files ----------------------------------------
def test_the_import_question_names_the_files_and_gives_the_paths_in_the_details(
    qtbot: Any, tmp_path: Path
) -> None:
    """Fails before VIS4-29: the full paths in the question broke in the middle of a folder."""
    cfg = tmp_path / "a-rather-long-folder-name-of-the-project" / "config"
    cfg.mkdir(parents=True)
    source = tmp_path / "parts.csv"
    source.write_text("part_id,description\nEX-1,EXAMPLE part\n", encoding="utf-8")
    d = ConfigDialog(cfg)
    qtbot.addWidget(d)
    asked: list[tuple[str, str]] = []

    def no(title: str, text: str, go: str, details: str = "") -> bool:
        asked.append((text, details))
        return False

    d.confirm = no  # type: ignore[method-assign]
    assert d.import_parts(source) is None
    text, details = asked[0]
    assert text == S.CONFIRM_IMPORT_TEXT.format(source="parts.csv", file="config/parts.json")
    assert str(source) in details and str(cfg / "parts.json") in details
