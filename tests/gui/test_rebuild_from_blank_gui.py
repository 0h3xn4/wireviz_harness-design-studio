# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The shipped examples, made again from a blank folder through the Workbench (REC-21, REC-18).

Burki's rule (2027-01-01): each example, template, feature and setting can be made by the user
from scratch in a blank project. tests/test_example_coverage.py checks that a row names a way
for each element; these tests take that way. Each test starts in an empty folder, drives the
windows, fields and menus a person uses (the test writes no file of the project itself), and
compares what the Workbench saved with the shipped file: the same elements (`elements_of`) and
the same values, to the last key. Three things may differ, by design: a shipped connection row
may hold several wires (the Workbench writes one row per wire: the same wires); a new block on
the harness canvas gets a place in the sidecar (`layout`) where the shipped file leaves the
places to the automatic arrangement; a waiver carries the day it was made.

- the flatsat types (Types of the project… on the System tab) and its block diagram (the System
  tab: Add, the Properties fields, a drag, a frame round the selected blocks, Link selected,
  Add bend, Fold): the same file, the places and bends too;
- the flatsat config folder (Config and parts…: the kind of the values, Apply profile…,
  Import parts…, Parts list…; Design > Requirements…; Propose harnesses > Save for team);
- the library devices whose files hold every element of the library (Devices…, New device…);
- the harnesses whose elements together are every harness element of the examples: Add
  connector, Add splice, Add solder joint, Devices… Add, Connect pins, Group into a bundle, the
  Inspector fields and tables, Logo…, Change register, Check > Waive…, a drag.

`test_the_rebuilt_files_hold_every_element_of_their_kind` checks that the chosen harnesses,
devices, config folder and block diagram still hold every element of their kind. The types,
the config and the library are made once in their own test; the harness tests start from a copy
of the shipped ones, as a person who made them once uses them for each harness."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import shutil
import sys
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

import pytest
import yaml
from PySide6.QtCore import QPointF, Qt
from PySide6.QtWidgets import QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QLineEdit

from hds.blocks import FILE_NAME
from hds.gui import block_fields, empty_cables, harness_fields
from hds.gui.block_editor import BlockEditor
from hds.gui.commands import cable_id, conn_id, pin_id, wire_id
from hds.gui.config_dialog import ConfigDialog
from hds.gui.device_window_base import CONNECTOR_KEYS, PIN_KEYS
from hds.gui.main_window import MainWindow
from hds.gui.requirements_dialog import RequirementsDialog
from hds.gui.types_dialog import EntryDialog, TypesDialog
from hds.vocabulary import load_types
from hds.yaml_writer.values import ACCESSORY_COLUMN_KEYS

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))
from test_example_coverage import elements_of  # noqa: E402

EXAMPLES = ROOT / "src" / "hds" / "examples"
FLATSAT = EXAMPLES / "flatsat"
SHIPPED_TYPES = FLATSAT / "config" / "types.json"
BREAKOUT_SVG = FLATSAT / "config" / "icons" / "breakout.svg"
# the fewest flatsat harnesses whose elements are every harness element of the examples (the
# small examples hold none that these lack); the last test checks that this stays so
HARNESSES = ("W101", "W104", "W201", "W204", "W205", "W206", "W207")

Fill = Callable[[Any], None]


def pe() -> None:
    QApplication.processEvents()


# ---- the forms of the Types window -----------------------------------------------------------
class Forms:
    """The forms the person fills in, one after the other (each `exec` takes the next)."""

    def __init__(self) -> None:
        self.queue: list[Fill] = []

    def exec_for(self) -> Callable[[Any], int]:
        def run(form: Any) -> int:
            self.queue.pop(0)(form)
            return int(QDialog.DialogCode.Accepted)

        return run


@pytest.fixture
def forms(monkeypatch: pytest.MonkeyPatch) -> Forms:
    f = Forms()
    monkeypatch.setattr(EntryDialog, "exec", f.exec_for())
    monkeypatch.setattr(block_fields.FieldForm, "exec", f.exec_for())
    monkeypatch.setattr(harness_fields.HarnessFieldForm, "exec", f.exec_for())
    # the person clicks Change in the box that shows what will be written
    monkeypatch.setattr(TypesDialog, "confirm", lambda self, lines: True)
    return f


def entry(key: str = "", text: str | None = None, **values: Any) -> Fill:
    """One form of the Types window: the key, the text and the other fields by name."""

    def fill(form: EntryDialog) -> None:
        if key:
            form.key.setText(key)
        if text is not None:
            form.text.setText(text)
        for name, value in values.items():
            if name == "picture":
                i = form.picture.findData(value)
                assert i >= 0, value
                form.picture.setCurrentIndex(i)
                form.picture.activated.emit(i)
            elif name == "shield":
                form.shield_field.setCurrentIndex(form.shield_field.findData(value))
            elif isinstance(value, bool):
                getattr(form, name).setChecked(value)
            else:
                widget = {
                    "width": "width_field",
                    "dashes": "dashes_field",
                    "lines": "lines_field",
                    "category": "category_field",
                    "source": "code_source",
                }.get(name, name)
                getattr(form, widget).setText(value)

    return fill


def field_form(
    name: str,
    unit: str = "",
    number: bool = False,
    sum_: bool = False,
    kinds: tuple[str, ...] | None = None,
) -> Fill:
    def fill(form: Any) -> None:
        form.name.setText(name)
        form.unit.setText(unit)
        form.number.setChecked(number)
        form.sum.setChecked(sum_)
        if kinds is not None:
            form.tick(kinds)

    return fill


def _section(d: TypesDialog, key: str) -> None:
    d.section.setCurrentIndex(d.section.findData(key))
    pe()


def _add(d: TypesDialog, forms: Forms, fill: Fill) -> None:
    forms.queue.append(fill)
    d.add_button.click()
    assert not forms.queue and "efused" not in d.outcome.text(), d.outcome.text()


def _edit(d: TypesDialog, forms: Forms, key: str, fill: Fill) -> None:
    d.select(key)
    forms.queue.append(fill)
    d.edit_button.click()
    assert not forms.queue and "efused" not in d.outcome.text(), d.outcome.text()


def _fields(d: TypesDialog, forms: Forms, fills: list[Fill], key: str | None = None) -> None:
    if key is not None:
        d.select(key)
    d.fields_button.click()
    fd = d.fields_dialog
    assert fd is not None
    for f in fills:
        forms.queue.append(f)
        fd.add_button.click()
        assert not forms.queue and "efused" not in fd.outcome.text(), fd.outcome.text()
    fd.close()


def build_types(window: MainWindow, folder: Path, forms: Forms, svg: Path) -> BlockEditor:
    """flatsat/config/types.json, in Diagram > Types of the project… of a new block diagram."""
    editor = window.create_project_diagram(folder)
    assert editor is not None
    editor.actions_["types"].trigger()
    d = editor.types_dialog
    assert isinstance(d, TypesDialog)
    _section(d, "block_types")
    unit_fields = [
        field_form("Part number"),
        field_form("Supplier"),
        field_form("Power", "W", True, True),
    ]
    for key, text, pic in (
        ("obc", "on-board computer", "computer"),
        ("pcdu", "power unit", "power_unit"),
        ("adcs", "attitude control", "gyro"),
        ("wheel", "reaction wheel", "reaction_wheel"),
        ("radio", "transceiver", "transceiver"),
        ("camera", "camera", "payload"),
    ):
        _add(
            d, forms, entry(key, text, picture=pic, colour="#dbe8f7", border="#2f5d8a", models=True)
        )
        _fields(d, forms, unit_fields, key)
    _add(
        d,
        forms,
        entry(
            "simulator",
            "power simulator",
            colour="#fff4d6",
            border="#a86b00",
            models=False,
            picture="power_supply",
        ),
    )
    _add(
        d,
        forms,
        entry(
            "lab",
            "lab instrument",
            colour="#f6e3ef",
            border="#8a2f5d",
            models=False,
            picture="ground_support",
        ),
    )
    # the picture of the breakout box: an SVG file the person drew (Add an SVG file…)
    ask = EntryDialog.ask_svg_file
    EntryDialog.ask_svg_file = lambda self: str(svg)  # type: ignore[method-assign]
    try:
        _add(
            d,
            forms,
            entry(
                "breakout",
                "breakout box",
                colour="#e8f0e0",
                border="#4f7a28",
                models=False,
                picture=EntryDialog.ADD,
            ),
        )
    finally:
        EntryDialog.ask_svg_file = ask  # type: ignore[method-assign]
    _edit(d, forms, "egse", entry(picture="test_rack"))
    _edit(d, forms, "facility", entry(hidden=True))
    _section(d, "models")
    _edit(d, forms, "Flatsat", entry(text="flatsat (engineering models on the lab table)"))
    _edit(d, forms, "QM", entry(hidden=True))
    _section(d, "interface_types")
    # Dashes left empty: the automatic pattern of a new type, as in the example (REC-18)
    _add(
        d,
        forms,
        entry(
            "can",
            "CAN bus",
            colour="#1c7ed6",
            width="2",
            lines="CAN_H, CAN_L, GND",
            shield="overall",
            category="signal",
        ),
    )
    _fields(d, forms, [field_form("Bit rate", "kbit/s", True)], "can")
    _add(d, forms, entry("spacewire", "SpaceWire", colour="#7048e8", width="2", category="signal"))
    _fields(d, forms, [field_form("Data rate", "Mbit/s", True)], "spacewire")
    _edit(
        d, forms, "data", entry(lines="TX+, TX-, RX+, RX-, GND", shield="pairs", category="signal")
    )
    _fields(d, forms, [field_form("Data rate", "Mbit/s", True), field_form("Protocol")], "data")
    _edit(d, forms, "power", entry(lines="RTN", category="power"))
    _fields(d, forms, [field_form("Power", "W", True, True)], "power")
    _add(d, forms, entry("umbilical", "umbilical", colour="#495057", width="3", dashes="8 3"))
    _add(d, forms, entry("debug", "debug / JTAG", colour="#868e96", width="1", dashes="3 3"))
    _edit(d, forms, "analog", entry(hidden=True))
    _section(d, "harness_kinds")
    _add(d, forms, entry("Bench", "EGSE bench cable", alone=True))
    _edit(d, forms, "TVAC", entry(hidden=True))
    _section(d, "terminations")
    _add(d, forms, entry("IDC", "insulation displacement", crimped=False))
    _add(d, forms, entry("ferrule", "crimped ferrule in a screw terminal", crimped=True))
    _add(
        d,
        forms,
        entry("weld", "resistance weld (older bench cables only)", crimped=False, hidden=True),
    )
    _section(d, "colour_codes")
    _add(
        d,
        forms,
        entry(
            "EX-MAKER-9",
            "EXAMPLE maker 9-way pigtail (older stock)",
            code_colours="BK WH RD GN OG BU WHBK RDBK GNBK",
            source="EXAMPLE: data sheet of a fictitious connector maker",
            hidden=True,
        ),
    )
    _section(d, "harness_kinds")  # Fields… of the harness kinds: the fields of every harness
    _fields(
        d,
        forms,
        [
            field_form("Serial number"),
            field_form("Cable maker", kinds=("Flatsat",)),
            field_form("Mass measured", "g", True, kinds=("Bench",)),
        ],
    )
    d.joint_prefix.setText("SJ")
    d.joint_prefix_button.click()
    d.splice_prefix.setText("SP")
    d.splice_prefix_button.click()
    d.close()
    return editor


# ---- the System tab -------------------------------------------------------------------------
ADD_ACTION = {
    "egse": "add_egse",
    "flight": "add_flight",
    "gse": "add_gse",
    "facility": "add_facility",
}


def type_in(edit: Any, text: str) -> None:
    edit.setFocus()
    edit.setText(text)
    edit.editingFinished.emit()
    pe()


def pick(combo: QComboBox, data: Any) -> None:
    i = combo.findData(data)
    assert i >= 0, (data, [combo.itemData(n) for n in range(combo.count())])
    combo.setCurrentIndex(i)
    combo.activated.emit(i)
    pe()


def add_subsystem(e: BlockEditor, name: str, spec: dict[str, Any], box: dict[str, Any]) -> None:
    """Select what the frame holds, Add > Subsystem (a frame round them), name it, then give
    it its place: the corner dragged to the size, the frame dragged to its place (what it holds
    goes along) and what it holds dragged back (the drop keeps it in the frame)."""
    held = [f"subsystem:{n}" for n, s in WANT_SUBS.items() if s.get("parent") == name]
    held += [f"block:{n}" for n, b in WANT_BLOCKS.items() if b.get("subsystem") == name]
    e.canvas.select(held)
    pe()
    e.actions_["add_subsystem"].trigger()
    pe()
    type_in(e.properties.sub_name, name)
    assert e.diagram.subsystem(name) is not None, (name, e.last_message)
    e.canvas.select([f"subsystem:{name}"])
    pe()
    if "notes" in spec:
        type_in(e.properties.sub_notes, spec["notes"])
    key = f"subsystem:{name}"
    now = e.canvas.box_of(key)
    assert now is not None
    e.canvas.resize_selected(box["width"] - now.width, box["height"] - now.height)
    pe()
    e.canvas.select([key])
    now = e.canvas.box_of(key)
    assert now is not None
    dx, dy = box["x"] - now.x, box["y"] - now.y
    e.canvas.move_selection(dx, dy)
    pe()
    e.canvas.select(held)
    pe()
    e.canvas.move_selection(-dx, -dy)
    pe()


def add_block(e: BlockEditor, name: str, spec: dict[str, Any]) -> None:
    e.canvas.select([])
    kind = spec["type"]
    if kind in ADD_ACTION:
        e.actions_[ADD_ACTION[kind]].trigger()
    else:
        name_ = f"block_action_add_type_{kind}"
        next(a for a in e.type_actions if a.objectName() == name_).trigger()
    pe()
    p = e.properties
    type_in(p.block_name, name)
    assert e.diagram.block(name) is not None, (name, e.last_message)
    e.canvas.select([f"block:{name}"])
    pe()
    for model, tick in p.models.items():
        if tick.isEnabled() and tick.isChecked() != (model in spec.get("models", [])):
            tick.click()
            pe()
    if "library" in spec:
        type_in(p.library.lineEdit(), spec["library"])
    if "reqs" in spec:
        type_in(p.block_reqs, ", ".join(spec["reqs"]))
    for f, v in spec.get("fields", {}).items():
        type_in(p.block_fields.edits[f], str(v))
    if "notes" in spec:
        type_in(p.block_notes, spec["notes"])


def add_link(e: BlockEditor, spec: dict[str, Any]) -> None:
    pick(e.link_type, spec["type"])
    e.canvas.select([f"block:{spec['from']}", f"block:{spec['to']}"])
    pe()
    e.actions_["link_selected"].trigger()
    pe()
    new = e.diagram.interfaces[-1].id
    e.canvas.select([f"interface:{new}"])
    pe()
    p = e.properties
    if new != spec["id"]:  # the ID field of the link (REC-09)
        type_in(p.if_id, spec["id"])
    iid = spec["id"]
    assert e.diagram.interface(iid) is not None, (iid, e.last_message)
    e.canvas.select([f"interface:{iid}"])
    pe()
    if "name" in spec:
        type_in(p.if_name, spec["name"])
    if "reqs" in spec:
        type_in(p.if_reqs, ", ".join(spec["reqs"]))
    for f, v in spec.get("fields", {}).items():
        type_in(p.if_fields.edits[f], str(v))
    if "notes" in spec:
        type_in(p.if_notes, spec["notes"])
    if "redundant_with" in spec:
        pick(p.if_redundant, spec["redundant_with"])


def add_bends(e: BlockEditor, spec: dict[str, Any]) -> None:
    for x, y in spec.get("route", []):
        e.canvas.select([f"interface:{spec['id']}"])
        pe()
        e.canvas.menu_point = (float(x), float(y))  # the right click on the link
        e.actions_["add_bend"].trigger()
        pe()


def place(e: BlockEditor, name: str, box: dict[str, Any]) -> None:
    """Drag the corner of the block to the size, then the block to its place."""
    key = f"block:{name}"
    e.canvas.select([key])
    pe()
    now = e.canvas.box_of(key)
    assert now is not None
    if (now.width, now.height) != (box["width"], box["height"]):
        e.canvas.resize_selected(box["width"] - now.width, box["height"] - now.height)
        pe()
        e.canvas.select([key])
        now = e.canvas.box_of(key)
        assert now is not None
    e.canvas.move_selection(box["x"] - now.x, box["y"] - now.y)
    pe()


WANT: dict[str, Any] = yaml.safe_load((FLATSAT / FILE_NAME).read_text("utf-8"))
WANT_SUBS: dict[str, Any] = WANT["subsystems"]
WANT_BLOCKS: dict[str, Any] = WANT["blocks"]


def _depth(name: str) -> int:
    parent = WANT_SUBS[name].get("parent")
    return 0 if parent is None else 1 + _depth(parent)


def build_blocks(e: BlockEditor) -> None:
    """flatsat/system.blocks.yaml on the System tab: the blocks are added and dragged to their
    places, the frames are put round them (inner frames first), the links are drawn with their
    bends, and the AOCS frame is folded."""
    e.canvas.select([])  # nothing selected: the Properties of the diagram
    pe()
    type_in(e.properties.title, WANT["title"])
    for name, spec in WANT_BLOCKS.items():
        add_block(e, name, spec)
        place(e, name, spec)
    for name in sorted(WANT_SUBS, key=lambda n: -_depth(n)):
        spec = WANT_SUBS[name]
        box = dict(spec)
        if spec.get("folded"):  # open, a frame holds its blocks; it is folded at the end
            inside = [b for b in WANT_BLOCKS.values() if b.get("subsystem") == name]
            box["width"] = max(b["x"] + b["width"] for b in inside) + 30 - spec["x"]
            box["height"] = max(b["y"] + b["height"] for b in inside) + 30 - spec["y"]
        add_subsystem(e, name, spec, box)
    for spec in WANT["interfaces"]:
        add_link(e, spec)
        add_bends(e, spec)
    for name, spec in WANT_SUBS.items():
        if spec.get("folded"):
            e.canvas.select([f"subsystem:{name}"])
            pe()
            e.actions_["fold"].trigger()
            pe()


def test_the_flatsat_types_and_block_diagram_from_blank(
    window: MainWindow, tmp_path: Path, forms: Forms
) -> None:
    folder = tmp_path / "blank"
    folder.mkdir()
    own = tmp_path / "my_drawings"  # a picture the person drew in another program
    own.mkdir()
    svg = own / "breakout.svg"
    shutil.copy(BREAKOUT_SVG, svg)
    editor = build_types(window, folder, forms, svg)
    made = folder / "config" / "types.json"
    assert elements_of(made) == elements_of(SHIPPED_TYPES)
    assert (folder / "config" / "icons" / "breakout.svg").read_bytes() == svg.read_bytes()
    # as types the two files are the same (the JSON leaves a default out: name = key, ...)
    a, b = load_types(folder / "config"), load_types(SHIPPED_TYPES.parent)
    assert a == b
    want = WANT
    build_blocks(editor)
    got_file = folder / FILE_NAME
    assert elements_of(got_file) == elements_of(FLATSAT / FILE_NAME)
    got = yaml.safe_load(got_file.read_text("utf-8"))
    assert got == want  # every value, the places and the bends too (REC-18)


# ---- the config folder ----------------------------------------------------------------------
CONFIG = FLATSAT / "config"


def blank_project(window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A blank project: an empty folder with one new harness saved in it."""
    project = tmp_path / "proj"
    project.mkdir()
    target = project / "W1.yml"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(target), ""))
    window.actions_["save"].trigger()
    assert target.is_file()
    return project


def config_window(window: MainWindow) -> ConfigDialog:
    window.actions_["config"].trigger()
    dialog = window.dialogs["config"]
    assert isinstance(dialog, ConfigDialog)
    dialog.confirm = lambda *a, **k: True  # type: ignore[method-assign]  # Write / Create folder
    return dialog


def set_value(dialog: ConfigDialog, key: str, value: Any, source: str = "") -> None:
    """Key, Value (JSON for a list or mapping) and Source, then Set."""
    dialog.key.setCurrentText(key)
    assert dialog.key.currentText() == key, f"{key} is not in the key list"
    dialog.value.setText(value if isinstance(value, str) else json.dumps(value))
    if source:
        assert dialog.source.isEnabled(), f"{key} has no source field"
    dialog.source.setText(source)
    if not dialog.set_value():  # nothing to write: the file holds it (the final compare says)
        assert " is already " in dialog.outcome.text(), (key, dialog.outcome.text())


def fill_file(dialog: ConfigDialog, name: str, data: dict[str, Any]) -> None:
    """Every key of one shipped config file, with its source."""
    sources = data.get("_sources", {})
    for key, value in data.items():
        if key in ("placeholder", "_sources", "_imports", "parts"):
            continue
        if isinstance(value, dict) and key in ("_library", "kicad", "references"):
            for sub, v in value.items():
                set_value(dialog, f"{name}.{key}.{sub}", v, sources.get(f"{key}.{sub}", ""))
            continue
        set_value(dialog, f"{name}.{key}", value, sources.get(key, ""))
    if data.get("placeholder") is False:
        set_value(dialog, f"{name}.placeholder", "false")


def test_the_flatsat_config_from_blank(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = blank_project(window, tmp_path, monkeypatch)
    config = project / "config"
    config.mkdir()
    shutil.copy(SHIPPED_TYPES, config / "types.json")  # made in the Types window (test above)
    (project / "library").mkdir()  # Insert > Connector library… makes it (test below)
    dialog = config_window(window)
    assert dialog.folder.folder() == config
    # the workmanship processes of a standard, then the project's own ones
    dialog.profile.setCurrentText("nasa-std-8739.4a")
    dialog.profile_button.click()
    for name in (
        "workmanship",
        "derating",
        "emc",
        "segregation",
        "plan",
        "naming",
        "colours",
        "library",
    ):
        fill_file(dialog, name, json.loads((CONFIG / f"{name}.json").read_text("utf-8")))
    dialog.choose_kind("Bench")
    fill_file(dialog, "plan", json.loads((CONFIG / "kinds/Bench/plan.json").read_text("utf-8")))
    dialog.choose_kind(None)
    # parts: Import parts… with the person's own lists, then the rest of parts.json
    inputs = project / "inputs"
    inputs.mkdir()
    for f in ("parts-list.csv", "materials-list.ods"):
        shutil.copy(FLATSAT / "inputs" / f, inputs / f)
        monkeypatch.setattr(
            QFileDialog, "getOpenFileName", lambda *a, _f=f, **k: (str(inputs / _f), "")
        )
        dialog.parts_button.click()
    parts = json.loads((CONFIG / "parts.json").read_text("utf-8"))
    fill_file(dialog, "parts", parts)
    for pid, source in parts["_sources"].items():
        if pid in parts["parts"]:
            parts_list = dialog.show_part_list()
            parts_list.confirm = lambda *a, **k: True  # type: ignore[method-assign]
            assert parts_list.choose(pid)
            parts_list.source.setText(source)
            assert parts_list.save_part(), parts_list.outcome.text()
    # the requirement IDs: rows pasted into Design > Requirements…
    requirements = window.show_requirements()
    assert isinstance(requirements, RequirementsDialog)
    rows = list(csv.reader(io.StringIO((CONFIG / "requirements.csv").read_text("utf-8"))))
    assert requirements.paste(0, 0, rows[1:]), requirements.outcome.text()
    # the ranked goals of Propose harnesses, saved for the team
    editor = window.create_project_diagram(project)
    assert editor is not None
    editor.propose_harnesses()
    panel = editor.proposal_panel
    assert panel is not None
    proposal = json.loads((CONFIG / "proposal.json").read_text("utf-8"))
    panel.set_goals(tuple(proposal["goals"]))
    panel.max_plugs.setValue(proposal["max_plugs"])
    panel.team_source.setText(proposal["_sources"]["goals"])  # REC-22
    panel.confirm_team = lambda _text: True  # type: ignore[method-assign]
    assert panel.save_for_team()
    for ship in sorted(CONFIG.rglob("*")):
        if ship.is_dir() or ship.name in ("types.json",) or ship.parent.name == "icons":
            continue
        made = config / ship.relative_to(CONFIG)
        assert elements_of(made) == elements_of(ship), made
        if ship.suffix == ".json":
            want = json.loads(ship.read_text("utf-8"))
            for imported in want.get("_imports", []):  # the checkout may change line ends
                data = (FLATSAT / "inputs" / imported["file"]).read_bytes()
                imported["sha256"] = hashlib.sha256(data).hexdigest()
            assert json.loads(made.read_text("utf-8")) == want, made
        else:
            assert made.read_text("utf-8") == ship.read_text("utf-8"), made


# ---- the library and the harnesses ----------------------------------------------------------
def new_blank(window: MainWindow, folder: Path, name: str, monkeypatch: pytest.MonkeyPatch) -> Path:
    """File > New, then Save as… `folder`/`name`."""
    window.actions_["new"].trigger()
    window.dialogs["new"].create_button.click()
    pe()
    path = folder / name
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(path), ""))
    assert window.save_as()
    return path


def select(window: MainWindow, *ids: str) -> None:
    window.store.select(list(ids))
    pe()


def field(window: MainWindow, item: str, key: str, value: object) -> None:
    """Select `item` (empty: the harness) and type `value` into its Inspector field `key`."""
    text = str(value).lower() if isinstance(value, bool) else str(value)
    if isinstance(value, list):
        text = ", ".join(str(v) for v in value)
    select(window, *([item] if item else []))
    ed = window.inspector.editors.get(key)
    assert ed is not None, (item, key, sorted(window.inspector.editors))
    if isinstance(ed, QComboBox) and not ed.isEditable():
        i = ed.findData(text)
        i = ed.findText(text) if i < 0 else i
        assert i >= 0, (item, key, text, [ed.itemData(k) for k in range(ed.count())])
        ed.setCurrentIndex(i)
        ed.activated.emit(i)
    elif isinstance(ed, QComboBox):
        i = ed.findText(text)
        if i < 0:
            ed.setEditText(text)
            ed.lineEdit().editingFinished.emit()
        else:
            ed.setCurrentIndex(i)
            ed.activated.emit(i)
    elif isinstance(ed, QCheckBox):
        if ed.isChecked() != (text == "true"):
            ed.click()
    else:
        assert isinstance(ed, QLineEdit), (key, type(ed))
        ed.setText(text)
        ed.setModified(True)
        ed.editingFinished.emit()
    pe()
    assert not window.inspector.refused, (item, key, text, window.inspector.refused)


def cell(window: MainWindow, table: str, row: int, col: int, text: str) -> None:
    model = window.inspector.tables[table].cells
    assert model.setData(model.index(row, col), text, Qt.ItemDataRole.EditRole), (table, row, text)


def device_window(window: MainWindow) -> Any:
    devices = window.show_devices()
    pe()
    assert devices.folder.folder() is not None, devices.outcome.text()
    return devices


def add_from_library(window: MainWindow, cid: str, entry_: str) -> None:
    """Insert > Devices…: the device, its connector ticked, Add."""
    devices = device_window(window)
    device, _, connector = entry_.partition(":")
    connector = connector or cid[len(device) + 1 :]
    assert devices.select_device(device), device
    for ticked in devices.ticked():  # a new device comes with each connector ticked
        devices.tick(ticked, False)
    assert devices.tick(connector), (device, connector)
    assert devices.add_selected() == [cid], devices.outcome.text()


def connect(
    window: MainWindow, a: str, ap: object, cable: str, wire: object, b: str, bp: object
) -> None:
    d = window.connect_pins(a)
    d.from_cid.setCurrentText(a)
    d.to_cid.setCurrentText(b)
    d.from_pins.setText(str(ap))
    d.cable.setEditText(cable)
    d.wires.setText(str(wire))
    d.to_pins.setText(str(bp))
    assert d.add(), (a, ap, cable, wire, b, bp, d.outcome.text())


def build_connectors(window: MainWindow, y: dict[str, Any], m: dict[str, Any]) -> None:
    doc = lambda: window.store.doc  # noqa: E731
    joints = {c for c, r in m.get("connectors", {}).items() if r.get("joint")}
    for cid, c in y["connectors"].items():
        lib = m.get("connectors", {}).get(cid, {}).get("library")
        if lib:
            add_from_library(window, cid, lib)
        elif c.get("style") == "simple":  # Add splice
            before = set(doc().connectors)
            window.actions_["add_splice"].trigger()
            made = (set(doc().connectors) - before).pop()
            if made != cid:
                field(window, conn_id(made), "id", cid)
        elif cid in joints:  # Add solder joint
            pins = [str(p) for p in c["pins"]]
            before = set(doc().connectors)
            d = window.ask_solder_joint()
            d.inputs.setValue(sum(p.startswith("IN") for p in pins))
            d.outputs.setValue(sum(p.startswith("OUT") for p in pins))
            d.add_button.click()
            made = (set(doc().connectors) - before).pop()
            if made != cid:
                field(window, conn_id(made), "id", cid)
        else:  # Add connector
            d = window.add_connector()
            d.present()
            d.name.setText(cid)
            d.pins.setText(", ".join(str(p) for p in c.get("pins", [])))
            d.type.setText(c.get("type", ""))
            d.subtype.setText(c.get("subtype", ""))
            d.add_button.click()
            assert cid in doc().connectors, d.note.text()
        now = doc().connectors[cid]
        if c.get("type") and now.get("type") != c["type"]:
            field(window, conn_id(cid), "type", c["type"])
        for key, fk in (("pn", "bom_pn"), ("manufacturer", "bom_manufacturer"), ("mpn", "bom_mpn")):
            if key in c and now.get(key) != c[key]:
                field(window, conn_id(cid), fk, c[key])
        if "notes" in c and now.get("notes") != c["notes"]:
            field(window, conn_id(cid), "connector_notes", c["notes"])
        labels = now.get("pinlabels", [])
        for k, (pin, lab) in enumerate(
            zip(c.get("pins", []), c.get("pinlabels", []), strict=False)
        ):
            if lab and (k >= len(labels) or labels[k] != lab):
                field(window, pin_id(cid, str(pin)), "signal", lab)


def build_wires(window: MainWindow, y: dict[str, Any]) -> dict[str, str]:
    """One Connect pins per wire; a bundle gets a name of its own first, then Group into a
    bundle makes it (a one-wire cable keeps its name, REC-15). Returns shipped -> made names."""
    bundles = {k for k, c in y.get("cables", {}).items() if c.get("category") == "bundle"}
    for s in y.get("connections", []):
        (a, ap), (cab, wn), (b, bp) = (next(iter(e.items())) for e in s)
        ap, wn, bp = ([v] if not isinstance(v, list) else v for v in (ap, wn, bp))
        for x, n, z in zip(ap, wn, bp, strict=True):
            connect(window, a, x, f"T{cab}" if cab in bundles else cab, n, b, z)
    names = {k: k for k in y.get("cables", {})}
    for cab in sorted(bundles):
        count = y["cables"][cab]["wirecount"]
        select(window, *(wire_id(f"T{cab}", k) for k in range(1, count + 1)))
        before = set(window.store.doc.cables)
        window.actions_["group_bundle"].trigger()
        pe()
        made = (set(window.store.doc.cables) - before) or {f"T{cab}"}
        names[cab] = made.pop()
        if names[cab] != cab:  # the Name field of the cable (REC-10)
            field(window, cable_id(names[cab]), "cable_id", cab)
            names[cab] = cab
    return names


def build_cables(window: MainWindow, y: dict[str, Any]) -> None:
    for cab, c in y.get("cables", {}).items():
        now = window.store.doc.cables[cab]
        if "type" in c and now.get("type") != c["type"]:
            field(window, cable_id(cab), "cable_type", c["type"])
        for key, fk in (("pn", "bom_pn"), ("manufacturer", "bom_manufacturer"), ("mpn", "bom_mpn")):
            if key in c:
                field(window, cable_id(cab), fk, c[key])
        if c.get("shield"):
            field(window, cable_id(cab), "shield", "yes")
        for k, colour in enumerate(c.get("colors", []), 1):
            field(window, wire_id(cab, k), "colour", colour)
        if "gauge" in c:
            field(window, wire_id(cab, 1), "gauge", c["gauge"])
        if "length" in c:
            field(
                window,
                wire_id(cab, 1),
                "length",
                f"{c['length']} {c.get('length_unit', '')}".strip(),
            )
        for r, acc in enumerate(c.get("additional_components", [])):
            select(window, cable_id(cab))
            table = window.inspector.accessories
            assert table is not None
            for key in ("type", *[k for k in acc if k != "type"]):
                index = table.cells.index(r, ACCESSORY_COLUMN_KEYS.index(key))
                assert table.cells.setData(index, str(acc[key]), Qt.ItemDataRole.EditRole), key


def build_metadata(window: MainWindow, y: dict[str, Any], src: Path) -> None:
    md = y.get("metadata", {})
    for key in ("title", "pn", "description", "notes"):
        if key in md:
            field(window, "", key, md[key])
    company = md.get("company", "")
    if company:
        field(window, "", "company", company.split(">", 1)[-1].strip())
    if company.startswith("<img"):  # Logo…: the picture of the company
        logo = src.parent / company.split('src="', 1)[1].split('"', 1)[0]
        window.inspector.ask_logo_file = lambda: logo  # type: ignore[method-assign]
        select(window)
        assert window.inspector.choose_logo()
    template = md.get("template", {})
    if "name" in template:
        field(window, "", "template_name", template["name"])
    if "sheetsize" in template:
        field(window, "", "template_sheetsize", template["sheetsize"])
    for table, cols in (
        ("authors", ("name", "date")),
        ("revisions", ("name", "date", "changelog")),
    ):
        for r, (key, rec) in enumerate(md.get(table, {}).items()):
            select(window)
            cell(window, table, r, 0, str(key))
            for ci, col in enumerate(cols, 1):
                if col in rec:
                    select(window)
                    cell(window, table, r, ci, str(rec[col]))


AUTO = {"library", "library_hash", "library_sections", "joint", "checked_sha256"}


def build_sidecar(window: MainWindow, y: dict[str, Any], m: dict[str, Any]) -> None:
    h = m.get("harness", {})
    for key, fk in (
        ("label", "harness_label"),
        ("kind", "harness_kind"),
        ("implements", "harness_implements"),
        ("reqs", "harness_reqs"),
    ):
        if key in h:
            field(window, "", fk, h[key])
    for name, value in h.get("fields", {}).items():
        select(window)
        rows = window.inspector.harness_rows
        assert rows is not None and name in rows.edits, name
        rows.edits[name].setText(str(value))
        rows.edits[name].editingFinished.emit()
        pe()
    for cid, rec in m.get("connectors", {}).items():
        for key, value in rec.items():
            if key not in AUTO:
                text = ", ".join(str(x) for x in value) if key == "icd_order" else value
                field(window, conn_id(cid), key, text)
    splices = {c for c, r in y["connectors"].items() if r.get("style") == "simple"}
    splices |= {c for c, r in m.get("connectors", {}).items() if r.get("joint")}
    for cid, pins in m.get("pins", {}).items():
        terminations = {p.get("termination") for p in pins.values()}
        for pin, rec in pins.items():
            for key, value in rec.items():
                if cid in splices and key == "termination":
                    assert len(terminations) == 1, cid  # one Splice termination for all pins
                    field(window, conn_id(cid), "splice_termination", value)
                else:
                    field(window, pin_id(cid, str(pin)), key, value)
    for cab, recs in m.get("wires", {}).items():
        for wn, rec in recs.items():
            for key, value in rec.items():
                if wn == "s":  # the shield: its fields and its part on the cable (REC-10)
                    field(
                        window, cable_id(cab), "shield_part_id" if key == "part_id" else key, value
                    )
                else:
                    field(window, wire_id(cab, int(wn)), key, value)
    for owner, rows_ in m.get("accessories", {}).items():
        kind = cable_id(owner) if owner in window.store.doc.cables else conn_id(owner)
        for r, rec in rows_.items():
            select(window, kind)
            cells = window.inspector.accessories.cells
            index = cells.index(int(r) - 1, ACCESSORY_COLUMN_KEYS.index("part_id"))
            assert cells.setData(index, rec["part_id"], Qt.ItemDataRole.EditRole), (owner, r)


def build_checks(window: MainWindow, m: dict[str, Any]) -> None:
    """Copy check hash, pasted into the field; the change register; Check > Waive…; a drag."""
    for cid, rec in m.get("connectors", {}).items():
        if "checked_sha256" in rec:
            select(window, conn_id(cid))
            window.inspector.copy_check_hash(cid)
            field(window, conn_id(cid), "checked_sha256", QApplication.clipboard().text())
    if m.get("changes"):
        register = window.show_change_register()
        pe()
        for r, change in enumerate(m["changes"]):
            for ci, key in enumerate(("version", "date", "by", "text", "revision", "sheets")):
                if key in change:
                    assert register.edit(r, ci, str(change[key])), register.outcome.text()
    for waiver in m.get("waivers", []):
        check = window.show_check()
        check.wait()
        pe()
        hit = None
        for gi in range(check.tree.topLevelItemCount()):
            group = check.tree.topLevelItem(gi)
            for ci in range(group.childCount()):
                item = group.child(ci)
                i = item.data(0, Qt.ItemDataRole.UserRole)
                if isinstance(i, int) and i < len(check._findings):
                    f = check._findings[i]
                    if (f.rule_id, f.target) == (waiver["rule_id"], waiver["target"]):
                        hit = item
        assert hit is not None, waiver
        check.tree.setCurrentItem(hit)
        form = check.waive_selected()
        assert form is not None, waiver
        form.reason.setText(waiver["reason"])
        form.by.setText(waiver["waived_by"])
        assert form.submit(), form.error.text()
    if m.get("layout"):  # the blocks dragged on the canvas
        canvas = window.canvas
        before = {cid: QPointF(b.pos()) for cid, b in canvas.blocks.items()}
        for cid, pt in m["layout"].items():
            canvas.blocks[cid].setPos(pt["x"], pt["y"])
        canvas._save_moves(before)


def rebuild(window: MainWindow, tmp: Path, name: str, monkeypatch: pytest.MonkeyPatch) -> Path:
    src = EXAMPLES / f"{name}.yml"
    y = yaml.safe_load(src.read_text("utf-8"))
    side = src.with_name(src.stem + ".meta.yaml")
    m = yaml.safe_load(side.read_text("utf-8")) if side.exists() else {}
    if (src.parent / "config").is_dir():  # made once (the config test), used for each harness
        shutil.copytree(src.parent / "config", tmp / "config")
        shutil.copytree(src.parent / "library", tmp / "library")  # the library test
    path = new_blank(window, tmp, src.name, monkeypatch)
    if (tmp / "config").is_dir():
        window.set_config_dir(tmp / "config")
    build_connectors(window, y, m)
    build_wires(window, y)
    build_cables(window, y)
    build_metadata(window, y, src)
    build_sidecar(window, y, m)
    build_checks(window, m)
    assert window.save()
    return path


def wires_of(connections: list[list[dict[str, Any]]]) -> list[tuple[str, ...]]:
    """The wires of the connection rows (end, pin, cable, wire, end, pin), in a fixed order: a
    row of the Workbench holds one wire, a shipped row may hold several."""
    out = []
    for row in connections:
        (a, ap), (c, wn), (b, bp) = (next(iter(e.items())) for e in row)
        ap, wn, bp = ([v] if not isinstance(v, list) else v for v in (ap, wn, bp))
        out += [(a, str(x), c, str(n), b, str(z)) for x, n, z in zip(ap, wn, bp, strict=True)]
    return sorted(out)


def assert_same(made: Path, shipped: Path) -> None:
    """The same elements and values; a library hash only as the library gave it."""
    for suffix in (".yml", ".meta.yaml"):
        a, b = made.with_name(made.stem + suffix), shipped.with_name(shipped.stem + suffix)
        if not b.exists():
            assert not a.exists() or not yaml.safe_load(a.read_text("utf-8"))
            continue
        got, want = yaml.safe_load(a.read_text("utf-8")), yaml.safe_load(b.read_text("utf-8"))
        made_elements = elements_of(a)
        if suffix == ".meta.yaml" and "layout" not in want:
            # the places the Workbench gave the new blocks on the canvas; the shipped file
            # leaves them to the automatic arrangement
            made_elements = {e for e in made_elements if not e.startswith("meta:layout")}
            got.pop("layout", None)
        assert made_elements == elements_of(b), (suffix, made_elements ^ elements_of(b))
        for waiver in got.get("waivers", []) if suffix == ".meta.yaml" else []:
            assert waiver.pop("waived_on") == date.today().isoformat()  # the day it was waived
        for waiver in want.get("waivers", []) if suffix == ".meta.yaml" else []:
            waiver.pop("waived_on")
        if suffix == ".yml":  # a shipped row may hold several wires: the same wires
            got["connections"] = wires_of(got["connections"])
            want["connections"] = wires_of(want["connections"])
        for key in set(got) | set(want):
            assert got.get(key) == want.get(key), (suffix, key, got.get(key), want.get(key))


@pytest.mark.parametrize("name", HARNESSES)
def test_a_flatsat_harness_from_blank(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    monkeypatch.setattr(empty_cables, "ask_remove", lambda *a, **k: False)
    made = rebuild(window, tmp_path, f"flatsat/{name}", monkeypatch)
    assert_same(made, FLATSAT / f"{name}.yml")


# the fewest library devices whose files hold every element of the flatsat library
DEVICES = ("ADCS", "SAS")


@pytest.mark.parametrize("name", DEVICES)
def test_a_library_device_from_blank(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    """Insert > Devices…, Choose… an empty library folder, New device…: the connectors and
    then the pins of each connector pasted in as rows, Save."""
    new_blank(window, tmp_path, "W1.yml", monkeypatch)
    library = tmp_path / "library"
    library.mkdir()
    devices = window.show_devices()
    pe()
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a, **k: str(library))
    monkeypatch.setattr(devices, "ask_use_library", lambda text: True)
    devices.folder.button.click()
    pe()
    y = yaml.safe_load((FLATSAT / "library" / f"{name}.yml").read_text("utf-8"))
    m = yaml.safe_load((FLATSAT / "library" / f"{name}.meta.yaml").read_text("utf-8"))
    new = devices.new_device()
    new.name.setText(name)
    rows = []
    for cid, c in y["connectors"].items():
        cm = m.get("connectors", {}).get(cid, {})
        values = {"id": cid, **{k: c.get(k) for k in ("type", "subtype", "pn", "mpn")}, **cm}
        values["manufacturer"] = c.get("manufacturer") or cm.get("manufacturer")
        rows.append(["" if values.get(k) is None else str(values[k]) for k in CONNECTOR_KEYS])
    assert new.paste_connectors(0, 0, rows), new.outcome.text()
    for r, (cid, c) in enumerate(y["connectors"].items()):
        new.select_connector(r)
        pins = m.get("pins", {}).get(cid, {})
        cells = []
        for pin, label in zip(c["pins"], c["pinlabels"], strict=True):
            rec = {"pin": str(pin), "signal": label, **pins.get(str(pin), {})}
            cells.append(["" if rec.get(k) is None else str(rec[k]) for k in PIN_KEYS])
        assert new.paste_pins(0, 0, cells), new.outcome.text()
    assert new.save() is not None, new.outcome.text()
    for suffix in (".yml", ".meta.yaml"):
        made, shipped = library / f"{name}{suffix}", FLATSAT / "library" / f"{name}{suffix}"
        assert elements_of(made) == elements_of(shipped)
        assert yaml.safe_load(made.read_text("utf-8")) == yaml.safe_load(shipped.read_text("utf-8"))


def test_the_rebuilt_files_hold_every_element_of_their_kind() -> None:
    """The harnesses of `HARNESSES` hold every harness element of the examples, the devices of
    `DEVICES` every element of the library, the flatsat config and block diagram every element
    of the other config folders and block diagrams: the tests above make each one."""

    def of(paths: list[Path]) -> set[str]:
        out: set[str] = set()
        for p in paths:
            out |= elements_of(p)
            side = p.with_name(p.stem + ".meta.yaml")
            if side.exists():
                out |= elements_of(side)
        return out

    every = of([p for p in EXAMPLES.rglob("*.yml") if p.parent.name != "library"])
    assert every - of([FLATSAT / f"{n}.yml" for n in HARNESSES]) == set()
    library = of(sorted((FLATSAT / "library").glob("*.yml")))
    assert library - of([FLATSAT / "library" / f"{n}.yml" for n in DEVICES]) == set()
    for other in EXAMPLES.rglob("*"):
        if other.parent.name == "config" and other.suffix in (".json", ".csv"):
            assert elements_of(other) <= elements_of(CONFIG / other.name), other
        elif other.name == FILE_NAME:
            assert elements_of(other) <= elements_of(FLATSAT / FILE_NAME), other
