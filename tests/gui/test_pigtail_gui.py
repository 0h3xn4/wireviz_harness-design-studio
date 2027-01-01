# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R-PIG-09, pigtail colour codes in the Workbench (roadmap R94): the Inspector field Pigtail code
(an editable list of the codes of the project), a wire put on a pigtail pin takes the colour of
the pin (canvas, Connect pins, wire table), Apply pigtail colours (Inspector and the menu of the
connector) recolours the wires of a connector in one undo step and says what changed, and the
Types window edits the codes. EXAMPLE data only."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QCheckBox, QComboBox

from hds.gui import strings as S
from hds.gui.commands import DocStore, apply_pigtail_colours, conn_id
from hds.gui.inspector import Inspector
from hds.gui.inspector_fields import label_of
from hds.gui.main_window import MainWindow
from hds.gui.types_dialog import EntryDialog, TypesDialog
from hds.gui.wires_table import WiresTable
from hds.vocabulary import MIL_STD_681, ColourCode, load_types
from hds.yaml_writer import HarnessDoc


def _setup(store: DocStore) -> None:
    def build(d: HarnessDoc) -> None:
        d.add_connector("J1", "1-15")  # EXAMPLE micro-D with a factory pigtail
        d.add_connector("J2", "1-15")

    store.apply("set-up", build)


def _colour(store: DocStore, cable: str, wire: int) -> str:
    return str(store.doc.wire_fields(cable, wire)["colour"] or "")


def _pigtail(store: DocStore, cid: str = "J1") -> Inspector:
    ins = Inspector(store)
    store.select([conn_id(cid)])
    assert ins.set_value("pigtail", "MIL-STD-681")
    return ins


def test_the_inspector_offers_the_pigtail_codes_of_the_project(store: DocStore) -> None:
    _setup(store)
    ins = Inspector(store)
    store.select([conn_id("J1")])
    assert label_of("pigtail") == "Pigtail code"
    box = ins.editors["pigtail"]
    assert isinstance(box, QComboBox) and box.isEditable()
    assert [box.itemText(i) for i in range(box.count())] == ["", "MIL-STD-681", "MIL-DTL-83513/3"]
    count = store.undo_stack.count()
    box.setCurrentIndex(1)
    box.activated.emit(1)
    assert store.doc.meta.connector("J1").pigtail == "MIL-STD-681"
    assert store.undo_stack.count() == count + 1
    assert ins.pigtail_button is not None and ins.pigtail_button.text() == S.APPLY_PIGTAIL
    assert "pigtail:" not in store.doc.to_yaml()  # the WireViz file stays pure (rule 3)


def test_a_wire_drawn_on_a_pigtail_pin_takes_the_colour_of_the_pin(window: MainWindow) -> None:
    store = window.store
    _setup(store)
    _pigtail(store)
    canvas = window.canvas
    count = store.undo_stack.count()
    canvas._begin_wire(canvas.pin_dot("J1", "3"))
    canvas._finish_wire(canvas.pin_dot("J2", "3"))
    (w,) = store.doc.wires()
    assert _colour(store, w.cable, w.wire) == MIL_STD_681[2] == "RD"
    assert store.undo_stack.count() == count + 1  # the wire and its colour: one step
    store.undo_stack.undo()
    assert store.doc.wires() == []
    # a wire on a connector without a pigtail gets no colour
    canvas._begin_wire(canvas.pin_dot("J2", "4"))
    canvas._finish_wire(canvas.pin_dot("J2", "5"))
    (w,) = store.doc.wires()
    assert _colour(store, w.cable, w.wire) == ""


def test_a_typed_colour_stays_and_apply_recolours_in_one_step(store: DocStore) -> None:
    _setup(store)
    ins = _pigtail(store)
    store.apply_wiring("wires", lambda d: d.add_wire(("J1", "1"), ("J2", "1")))
    store.apply_wiring("wires", lambda d: d.add_wire(("J1", "2"), ("J2", "2"), colour="RD"))
    store.apply_wiring("wires", lambda d: d.add_wire(("J1", "10"), ("J2", "3")))
    w1, w2, w3 = store.doc.wires()
    assert _colour(store, w1.cable, w1.wire) == "BK"  # filled: pin 1
    assert _colour(store, w2.cable, w2.wire) == "RD"  # typed in the same action: kept
    assert _colour(store, w3.cable, w3.wire) == "WH"  # pin 10
    messages: list[str] = []
    store.message.connect(messages.append)
    count = store.undo_stack.count()
    store.select([conn_id("J1")])
    assert ins.apply_pigtail() == 1
    assert _colour(store, w2.cable, w2.wire) == "BN"
    assert store.undo_stack.count() == count + 1
    assert store.undo_stack.undoText() == S.UNDO_APPLY_PIGTAIL.format(cid="J1")
    assert messages[-1] == (
        f"Apply pigtail colours (MIL-STD-681) on J1: 1 wires recoloured ({w2.cable}:{w2.wire} "
        "RD -> BN)."
    )
    assert apply_pigtail_colours(store, "J1") is None  # nothing left: no empty undo step
    assert store.undo_stack.count() == count + 1
    assert "already has its colour" in messages[-1]
    store.undo_stack.undo()
    assert _colour(store, w2.cable, w2.wire) == "RD"
    assert apply_pigtail_colours(store, "J2") is None
    assert messages[-1] == S.PIGTAIL_NO_CODE.format(cid="J2")


def test_the_menu_of_a_pigtail_connector_applies_its_colours(window: MainWindow) -> None:
    store = window.store
    _setup(store)
    store.apply("wire", lambda d: d.add_wire(("J1", "4"), ("J2", "4"), colour="GN"))
    canvas = window.canvas
    store.select([conn_id("J1")])
    pos = canvas.mapFromScene(canvas.block("J1").sceneBoundingRect().center())
    menu = canvas.block_menu(pos)
    assert menu is not None and canvas.pigtail_action not in menu.actions()  # no code yet
    canvas.menu_cid = None
    _pigtail(store)
    pos = canvas.mapFromScene(canvas.block("J1").sceneBoundingRect().center())
    menu = canvas.block_menu(pos)
    assert menu is not None and canvas.pigtail_action in menu.actions()
    canvas.pigtail_action.trigger()
    canvas.menu_cid = None
    (w,) = store.doc.wires()
    assert _colour(store, w.cable, w.wire) == "OG"
    assert "1 wires recoloured" in window.statusBar().currentMessage()


def test_the_wire_table_fills_the_colour_of_a_pigtail_pin(qtbot: object, store: DocStore) -> None:
    _setup(store)
    _pigtail(store)
    table = WiresTable(store)
    qtbot.addWidget(table)  # type: ignore[attr-defined]
    assert table.paste_text("From\tTo\tColour\nJ1:5\tJ2:5\t\nJ1:6\tJ2:6\tBK\n")
    a, b = store.doc.wires()
    assert (_colour(store, a.cable, a.wire), _colour(store, b.cable, b.wire)) == ("YE", "BK")


def test_the_types_window_edits_the_pigtail_colour_codes(qtbot: object, tmp_path: Path) -> None:
    folder = tmp_path / "project"
    (folder / "config").mkdir(parents=True)
    dialog = TypesDialog(folder, folder / "config")
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    dialog.section.setCurrentIndex(dialog.section.findData("colour_codes"))
    header = dialog.table.horizontalHeaderItem(2)
    assert header is not None and header.text() == S.TYPES_CODE_COLUMN
    item = dialog.table.item(0, 0)
    assert item is not None and item.text() == "MIL-STD-681"
    entry = EntryDialog("colour_codes", None)
    qtbot.addWidget(entry)  # type: ignore[attr-defined]
    entry.key.setText("EX-MAKER-4")
    entry.text.setText("EXAMPLE maker 4-way")
    entry.code_colours.setText("bk, wh rd;gn")
    entry.code_source.setText("EXAMPLE data sheet")
    code = entry.entry(None)
    assert isinstance(code, ColourCode)
    assert (code.colours, code.source) == (("BK", "WH", "RD", "GN"), "EXAMPLE data sheet")
    dialog.confirm = lambda _lines: True  # type: ignore[method-assign]
    dialog.ask_entry = lambda _e: code  # type: ignore[method-assign]
    assert dialog.add()
    saved = load_types(folder / "config").colour_code("EX-MAKER-4")
    assert saved is not None and saved.colour(3) == "RD"
    again = EntryDialog("colour_codes", saved)  # an edit shows the values it has
    qtbot.addWidget(again)  # type: ignore[attr-defined]
    assert again.code_colours.text() == "BK WH RD GN"


def test_a_spliced_pigtail_keeps_its_wire_colours(store: DocStore) -> None:
    """R104 TPL-04 (R-TPLFIX-62): the check box Pigtail leads spliced next to the Pigtail code;
    Apply pigtail colours then changes no wire and says why."""
    _setup(store)
    ins = _pigtail(store)
    box = ins.editors["pigtail_splice"]
    assert isinstance(box, QCheckBox) and box.text() == label_of("pigtail_splice")
    assert box.toolTip() == S.PIGTAIL_SPLICE_TIP
    box.click()
    assert store.doc.meta.connector("J1").pigtail_splice is True
    store.apply_wiring("wires", lambda d: d.add_wire(("J1", "2"), ("J2", "2"), colour="RD"))
    store.apply_wiring("wires", lambda d: d.add_wire(("J1", "3"), ("J2", "3")))
    w1, w2 = store.doc.wires()
    assert _colour(store, w2.cable, w2.wire) == ""  # no lead colour on the harness wire
    messages: list[str] = []
    store.message.connect(messages.append)
    count = store.undo_stack.count()
    assert apply_pigtail_colours(store, "J1") is None
    assert store.undo_stack.count() == count
    assert _colour(store, w1.cable, w1.wire) == "RD"
    assert messages[-1] == S.PIGTAIL_SPLICED.format(code="MIL-STD-681", cid="J1")
    assert "pigtail_splice" not in store.doc.to_yaml()  # the WireViz file stays pure
