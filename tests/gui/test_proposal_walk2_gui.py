# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The second first-time walk of Propose harnesses in the Workbench (roadmap R233, findings
PRW-14 to PRW-22): interface names with a comma, the goals of the team, the score line on a
laptop screen and the Category of a link type.

The devices and connectors are EXAMPLE data (the flatsat example), not a real design."""

from __future__ import annotations

import json
import shutil
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.commands import DocStore, conn_id
from hds.gui.inspector import Inspector
from hds.gui.new_device_dialog import NewDeviceDialog
from hds.gui.proposal_dialog import ProposePanel
from hds.gui.types_dialog import EntryDialog, TypesDialog
from hds.library import read_device, save_device
from hds.proposal import Proposal, read_team_goals
from hds.vocabulary import load_types

ROOT = Path(__file__).resolve().parents[2]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
COMMA = "RS422 TM/TC, 2 Mbit/s"  # one name with a comma, valid before decision D4


@pytest.fixture
def plan(tmp_path: Path) -> Path:
    """The flatsat with its block diagram, config (with the team's goals), library, no harness."""
    folder = tmp_path / "flatsat"
    folder.mkdir()
    shutil.copy(FLATSAT / "system.blocks.yaml", folder)
    shutil.copytree(FLATSAT / "config", folder / "config")
    shutil.copytree(FLATSAT / "library", folder / "library")
    return folder


def _settled(qtbot: Any, dialog: ProposePanel) -> Proposal:
    dialog.jobs.wait()
    qtbot.waitUntil(lambda: not dialog.working.text())
    assert dialog.proposal is not None
    return dialog.proposal


def _dialog(qtbot: Any, folder: Path) -> ProposePanel:
    blocks = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(blocks)
    blocks.load()
    blocks.read_harnesses()
    facts = blocks.proposal_facts()
    assert facts is not None
    dialog = ProposePanel(folder, blocks.diagram, facts, ["Flatsat", "Bench"], "Flatsat")
    qtbot.addWidget(dialog)
    return dialog


# ---- PRW-15: interface names with a comma ----
def test_the_device_window_keeps_a_name_with_a_comma_that_was_not_edited(
    qtbot: Any, tmp_path: Path
) -> None:
    library = tmp_path / "library"
    shutil.copytree(FLATSAT / "library", library)
    connectors = read_device(library, "PCDU")
    one = replace(connectors[0], interface=COMMA)
    save_device(library, "PCDU", [one, *connectors[1:]], replace_device=True)
    dialog = NewDeviceDialog(lambda: library)
    qtbot.addWidget(dialog)
    dialog.load(read_device(library, "PCDU"))
    assert dialog.device()[0].interface == COMMA  # not split: its cell was not edited
    assert dialog.device()[1].interface == ("28 V power ADCS", "28 V power wheel")
    column = 1  # the interface column
    dialog.connector_rows[0][column] = "RS422 TM/TC, 2 Mbit/s, RS422 spare"
    assert dialog.device()[0].interface == ("RS422 TM/TC", "2 Mbit/s", "RS422 spare")
    dialog.connector_rows[1][column] = "28 V power ADCS, 28 V power ADCS"
    dialog.name.setText("PCDU")
    assert dialog.save() is None  # refused as the Inspector refuses it, not dropped
    assert dialog.outcome.text() == S.CANNOT_SAVE_DEVICE.format(
        error=S.INTERFACE_NAME_TWICE.format(connector="J3", name="28 V power ADCS")
    )


def test_the_inspector_says_when_a_name_with_a_comma_becomes_several(store: DocStore) -> None:
    store.apply("set-up", lambda doc: doc.add_connector("J1", "2"))
    inspector = Inspector(store)
    store.select([conn_id("J1")])
    assert inspector.editors["interface"].toolTip() == S.INTERFACE_FIELD_TIP
    messages: list[str] = []
    store.message.connect(messages.append)
    assert inspector.set_value("interface", COMMA)  # a new name: commas separate names
    assert store.doc.meta.connector("J1").interface == ("RS422 TM/TC", "2 Mbit/s")
    assert not any("Commas separate" in m for m in messages)
    store.apply("one name", lambda doc: _one_name(doc, COMMA))
    store.select([conn_id("J1")])
    assert inspector.set_value("interface", COMMA + " ")
    split = S.INTERFACE_NAME_SPLIT.format(name=COMMA, n=2, names="RS422 TM/TC; 2 Mbit/s")
    assert messages[-1] == f"{split} {S.INTERFACE_LIST_OLDER}"  # and what 6.40 does (UPG-13)


def _one_name(doc: Any, name: str) -> None:
    doc.meta.connectors["J1"] = replace(doc.meta.connector("J1"), interface=name)


# ---- PRW-16 and PRW-21: the goals of the team ----
def test_save_for_team_asks_before_it_replaces_the_goals_of_the_team(
    qtbot: Any, plan: Path
) -> None:
    team = plan / "config" / "proposal.json"
    before = team.read_text(encoding="utf-8")
    dialog = _dialog(qtbot, plan)
    _settled(qtbot, dialog)
    assert dialog.team_note.text() == S.PROP_TEAM_FROM
    dialog.set_goals(("fewest",))
    _settled(qtbot, dialog)
    assert dialog.team_note.text() == S.PROP_TEAM_DIFFERS.format(
        goals="Power and signals apart, One link type per harness, At most 4 plugs per harness, "
        "Fewest harnesses"
    )
    asked: list[str] = []
    dialog.confirm_team = lambda text: asked.append(text) or False  # type: ignore[method-assign]
    assert not dialog.save_for_team()
    assert team.read_text(encoding="utf-8") == before and len(asked) == 1
    assert "with these: Fewest harnesses?" in asked[0]
    dialog.confirm_team = lambda _text: True  # type: ignore[method-assign]
    assert dialog.save_for_team()
    saved = read_team_goals(plan / "config")
    assert saved is not None and saved.goals == ("fewest",)
    assert dialog.team_note.text().startswith("Saved for the team in config/proposal.json")
    dialog.set_goals(("apart", "fewest"))
    _settled(qtbot, dialog)
    assert dialog.team_note.text().startswith("Not the goals of the team")


def test_save_for_team_is_off_while_the_team_file_cannot_be_read(qtbot: Any, plan: Path) -> None:
    team = plan / "config" / "proposal.json"
    team.write_text("{", encoding="utf-8")
    dialog = _dialog(qtbot, plan)
    _settled(qtbot, dialog)
    assert not dialog.save_team.isEnabled()
    assert dialog.save_team.toolTip() == S.PROP_SAVE_TEAM_OFF
    assert dialog.team_note.text().startswith("The goals of the team are not used:")
    assert not dialog.save_for_team()
    assert team.read_text(encoding="utf-8") == "{"


# ---- PRW-20: the score line on a laptop screen ----
def test_the_score_line_is_not_drawn_over_the_table(qtbot: Any, plan: Path) -> None:
    dialog = _dialog(qtbot, plan)
    dialog.resize(1100, 690)
    dialog.show()
    _settled(qtbot, dialog)
    qtbot.waitUntil(lambda: dialog.score.text() != "")
    dialog.layout().activate()
    # in the panel's own coordinates: the table and the score lines are in parts of their own
    table = dialog.table.mapTo(dialog, dialog.table.rect().bottomLeft()).y()
    score = dialog.score.mapTo(dialog, dialog.score.rect().topLeft()).y()
    assert score >= table
    assert dialog.score.height() >= dialog.score.heightForWidth(dialog.score.width())


# ---- PRW-14 and PRW-22: the Category of a link type ----
def test_the_category_field_offers_the_kept_categories_and_warns_about_others(
    qtbot: Any, plan: Path
) -> None:
    config = plan / "config"
    can = next(i for i in load_types(config).interface_types if i.key == "can")
    entry = EntryDialog("interface_types", can, config_dir=config)
    qtbot.addWidget(entry)
    completer = entry.category_field.completer()
    assert completer is not None
    assert completer.model().index(0, 0).data() == "power"
    assert entry.category_note.isHidden()
    entry.category_field.setText("sgnal")
    assert not entry.category_note.isHidden()
    assert entry.category_note.text().startswith("sgnal is not a category that")
    assert entry.category_field.accessibleDescription() == entry.category_note.text()
    entry.category_field.setText("signal")
    assert entry.category_note.isHidden()


def test_the_category_comes_first_in_its_column(qtbot: Any, plan: Path) -> None:
    dialog = TypesDialog(plan, plan / "config")
    qtbot.addWidget(dialog)
    dialog.section.setCurrentIndex(dialog.section.findData("interface_types"))
    assert dialog.table.horizontalHeaderItem(2).text() == "Category, lines, shield"
    rows = {dialog.table.item(r, 0).text(): r for r in range(dialog.table.rowCount())}
    assert dialog.table.item(rows["data"], 2).text().startswith("category signal; TX+")
    data = json.loads((plan / "config" / "types.json").read_text(encoding="utf-8"))
    assert data["interface_types"]["data"]["category"] == "signal"


def test_save_for_team_keeps_where_the_goals_come_from(qtbot: Any, plan: Path) -> None:
    team = plan / "config" / "proposal.json"
    note = {"goals": "team meeting 2026-11"}
    team.write_text(json.dumps({"_sources": note, "goals": ["apart"]}), encoding="utf-8")
    dialog = _dialog(qtbot, plan)
    _settled(qtbot, dialog)
    assert dialog.team_note.text() == S.PROP_TEAM_FROM
    dialog.set_goals(("apart", "fewest"))
    _settled(qtbot, dialog)
    dialog.confirm_team = lambda _text: True  # type: ignore[method-assign]
    assert dialog.save_for_team()
    assert json.loads(team.read_text(encoding="utf-8")) == {
        "_sources": note,
        "goals": ["apart", "fewest"],
    }
