# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The panel on the right: it edits what is selected.

- one connector: name, type, subtype, its notes (the WireViz `notes`, drawn below it), then its
  pin table at once (`hds.gui.pin_table.PinTablePanel`: pin, pin label, the sidecar pin fields
  and the pin notes; edit a cell or paste a block from a spreadsheet, one undo step each), then
  the sidecar fields (`ConnectorMeta`, with the interface name of a device connector); a splice
  also has its termination (crimp splice, solder joint, a termination of the project or not
  set: the sidecar `termination` of its pin 1), and a joint the termination of all its pins; a
  solder joint (pins IN… and OUT…) also has the buttons "Add input" and "Add output" under its
  pin table (`hds.gui.commands.change_joint_pins`, one undo step each);
- one pin: signal and the sidecar fields (`PinMeta`, with the description); the field `shared`
  is the check box "Shared by design" (ticked: `shared: true`; not ticked: no key);
- one or more wires: cable, signal, colour, gauge, length and the sidecar fields (`WireMeta`).
  With more than one wire, a value goes to all of them; a new cable name moves the wires into
  that cable. "Edit cable" selects the cable of the wires;
- one cable: the WireViz `shield` (yes or no) and the sidecar data of the shield ends
  (`wires.<cable>.s`);
- one connector (after its pins) or one cable (after its shield): its accessories (the
  WireViz `additional_components`: backshells, sleeving, heat shrink, labels), one row each:
  type, subtype, quantity, unit, multiplier (a choice of the words that WireViz knows for a
  connector or a cable) and the part fields. Type a type in the empty last row to add one;
  clear its type to remove it; paste a block from a spreadsheet. WireViz lists each one in its
  BOM (roadmap R6, REQ-ACC-01);
- nothing (and the harness is not empty): the label of the harness (sidecar `harness.label`,
  REQ-LABEL-01), its kind (sidecar `harness.kind`: FM, EM, QM, Flatsat, TVAC or not set), the
  interfaces of the block diagram that it implements (sidecar `harness.implements`, ids
  separated by commas, with what each one is: "IF-3: OBC ↔ Payload, RS422 data", and the button
  "Show in block diagram", signal `diagram_requested`; roadmap R26),
  the requirement IDs of the harness (sidecar `harness.reqs`), the own fields of the harness
  (sidecar `harness.fields`, roadmap R74: one row per field of `harness_fields` of
  `config/types.json` that its kind has, and a marked row for a value of a field it does not
  have; `hds.gui.harness_fields`), and
  the WireViz `metadata` of the `.yml` (`hds.gui.metadata`): title, part
  number, company, description, notes, the HTML template and its sheet size, and the tables
  Authors and Revisions. An empty field removes the key;
- a connector also has the button "Pin table…": it opens the same pin table in a larger window
  (`hds.gui.pin_table`, signal `pin_table_requested`);
- one connector (after its notes, not a splice or a joint) and the pins of one connector with
  rows (on top): the pin face (`hds.gui.pin_face_view.FacePanel`, roadmap R101): the picture of
  its face from the sidecar `rows`, always titled with the side it shows, or "No face rows
  given" and "Set rows…", which goes to the field Pin rows.

When the panel is narrower than a label and its field (a large text size), the field goes
below its label (`QFormLayout.WrapLongRows`), so the panel never needs more width than that.

The requirement IDs (`reqs`, roadmap R20) of the harness, a connector and a wire are one text
field each: the IDs with a comma between them (`REQ-PWR-010, REQ-EMC-020`), copied from the
requirement tool; nothing is looked up.

Every edit is one `store.apply` (one undo step). An empty field means "not given": the panel
never fills in a default. Two read-only helps:
- with a reviewed `parts.json` (`hds.config.reviewed_parts`), the Part field lists its parts and
  tells what the chosen one is (description, maker, approval, ratings); a part ID that is not
  in the list can still be typed;
- for a pin with no stated direction, the empty choice of Direction shows the direction that
  the rules read from the signal name, as `out (auto)`. It is not written to the sidecar: choose
  `out` to state it;
- for a pin with no stated role, the empty Role field shows the role that the reviewed
  `role_map` of `config/naming.json` gives its signal name, as `return (auto)`
  (`hds.config.role_map`, REQ-GUI-19). It is not written to the sidecar, and the rules and the
  outputs do not read it: type the role to state it."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFormLayout, QLineEdit, QWidget

from hds.blocks import Diagram
from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.commands import DocStore, conn_id
from hds.gui.dialogs import breakable, parts_for
from hds.gui.inspector_fields import (
    CABLE_FIELDS,
    CONNECTOR_FIELDS,
    HARNESS_FIELDS,
    PIN_FIELDS,
    SPLICE_FIELDS,
    WIRE_FIELDS,
    Field,
)
from hds.gui.inspector_sections import InspectorSections
from hds.gui.inspector_widgets import _wrap_labels
from hds.gui.theme import current_theme, mark
from hds.vocabulary import SHIPPED, Types


class Inspector(InspectorSections):
    """Edits the selection of the store. See the module text."""

    def __init__(
        self,
        store: DocStore,
        parent: QWidget | None = None,
        parts: Callable[[], dict[str, dict[str, Any]]] = dict,
        roles: Callable[[], dict[str, str]] = dict,
        diagram: Callable[[], tuple[Diagram | None, str | None]] = lambda: (None, None),
        types: Callable[[], Types] = lambda: SHIPPED,
        words: Callable[[], Any] | None = None,
    ) -> None:
        super().__init__(store, parent, parts, roles, diagram, types, words)
        store.selection_changed.connect(self.rebuild)
        store.changed.connect(self._changed)
        self.rebuild()

    def rebuild(self, *_: object) -> None:
        if self._renaming:  # the new name is selected next, and rebuilds then (LAG2-03)
            return
        focus_key = self._focused_key()
        self._kind, self._targets = self._read_selection()
        self._keep_refusals()  # a refused text stays while the same items are shown (HF8-30)
        self.editors = {}
        self.tables = {}
        self._fields = {}
        host = QWidget()
        form = QFormLayout(host)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        form.setContentsMargins(0, 0, 0, 0)
        form.setVerticalSpacing(current_theme().space(8))
        # a label in the middle of its field, on the line of its text (it sat 2 to 3 px above
        # it: VIS10-08)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.part_notes = {}
        self.implements_note = None
        self.diagram_button = None
        self.logo_button = None
        self.no_logo_button = None
        self.logo_note = None
        self.hash_button = None
        self.pigtail_button = None
        self.cable_button = None
        self.pin_button = None
        self.joint_buttons = {}
        self._spare_pins = self.pin_panel  # shown again when it is of the same connector
        self.pin_panel = None
        self.face_panel = None
        self.accessories = None
        self.bom_items = None
        self.harness_rows = None
        specs = self._title_and_fields()
        # the area is a Tab stop of its own: it says what the fields below are for (A11Y2-12)
        self.scroll_area.setAccessibleDescription(self.title.text())
        self.title.setText(breakable(self.title.text()))  # a long name wraps in the panel
        heading = bool(specs) and self._kind != "harness"  # the harness: the hint stays
        kind = {"conn": "connector", "wire": "wire", "cable": "shield"}.get(self._kind, "")
        parts = self.parts() if kind else {}
        key = "shield_part_id" if self._kind == "cable" else "part_id"
        self._part_lists = {key: parts_for(parts, kind)} if kind else {}
        mark(self.title, "muted", not heading)
        self.title.setFont(
            current_theme().font("section" if heading else "base", weight=600 if heading else 400)
        )
        if self._kind == "pin" and len({t[1] for t in self._targets}) == 1:
            self._add_face(form, self._targets[0][1], only_rows=True)
        for spec in specs:
            self._add_field(form, spec)
        if self._kind == "cable":
            self._add_accessories(form, "cable", self._targets[0][1])
        self._add_cable_button(form)
        if self._kind == "harness":
            self._add_harness_tables(form)
        _wrap_labels(form)
        self._spare_pins = None  # not shown again: it goes with the old fields
        old = self.scroll_area.takeWidget()
        if old is not None:
            old.deleteLater()
        self.scroll_area.setWidget(host)
        name_controls(host)  # each field has the name of its label
        self.updateGeometry()  # the splitter gives the panel the width of its fields
        self.refresh()
        for editor in self.editors.values():
            editor.installEventFilter(self._keys)
            editor.installEventFilter(self._cut_tip)  # a cut value shows whole (VIS10-08)
        self._restore_focus(focus_key)

    def _renamed_in_place(self, cid: str) -> bool:
        """After Enter in the name of one connector: select it under its new name `cid` and keep
        the fields, the pin face, the pin table and the accessories; only what names it is
        changed, and the values are read again. The panel is the one that `rebuild` makes for
        it (the test compares them), without making some fifty widgets again, which took most
        of the time of each Enter on a big connector (LAG3-03). False when the new name needs
        other fields (then the panel is built again)."""
        from hds.gui.pin_table import built_in_words  # it imports this module: not at the top

        targets, focus_key = self._targets, self._focused_key()
        if self._kind != "conn" or len(targets) != 1 or cid not in self.store.doc.connectors:
            return False
        self._targets = [("conn", cid)]
        words = self.words or built_in_words
        self._spare_pins = self.pin_panel
        same = (
            [f.key for f in self._title_and_fields()] == list(self._fields)
            and (self.face_panel is not None) == (not self._splice_like())
            and bool(self.joint_buttons) == (self.store.doc.joint_sides(cid) is not None)
            and self.accessories is not None
            and self.pin_panel is not None
            and self._spare_pins_of(cid, words) is self.pin_panel
        )
        self._spare_pins = None
        if not same:
            self._targets = targets
            return False
        new_id = conn_id(cid)
        if self.store.selection != [new_id]:
            self._renaming = True  # the fields stay: no rebuild for the new selection
            try:
                self.store.select([new_id])
            finally:
                self._renaming = False
        self._keep_refusals()
        self.scroll_area.setAccessibleDescription(self.title.text())
        self.title.setText(breakable(self.title.text()))
        if self.face_panel is not None:
            self.face_panel.rename(cid)
        self._accessory_target = ("connector", cid)
        if self.accessories is not None:
            self.accessories.setAccessibleName(S.ACCESSORIES_NAME.format(name=cid))
        self.updateGeometry()
        self.refresh()
        editor = self.editors.get(focus_key or "")
        if isinstance(editor, QLineEdit) and editor.hasFocus():
            # the cursor at the end of the name, nothing selected: a key typed to mend a typo
            # seen after Enter adds to the name and does not replace it (WA-05)
            editor.end(False)
        return True

    def _title_and_fields(self) -> list[Field]:
        """Set the title for the selection; return the fields that the panel shows for it."""
        n = len(self._targets)
        if self._kind == "harness":
            self.title.setText(S.INSPECTOR_EMPTY)
            return HARNESS_FIELDS
        if self._kind == "mixed":
            self.title.setText(S.INSPECTOR_MIXED.format(n=n))
            return []
        if self._kind == "conn":
            cid = self._targets[0][1]
            specs = SPLICE_FIELDS if self._splice_like() else CONNECTOR_FIELDS
            if n == 1:
                self.title.setText(S.INSPECTOR_CONNECTOR.format(cid=cid))
                return specs
            # one name cannot go to several connectors
            self.title.setText(S.INSPECTOR_CONNECTORS.format(n=n))
            return [f for f in specs if f.key != "id"]
        if self._kind == "pin":
            cid, pin = self._targets[0][1], self._targets[0][2]
            self.title.setText(
                S.INSPECTOR_PIN.format(cid=cid, pin=pin) if n == 1 else S.INSPECTOR_PINS.format(n=n)
            )
            return PIN_FIELDS
        if self._kind == "cable":
            self.title.setText(S.INSPECTOR_CABLE.format(cable=self._targets[0][1]))
            return CABLE_FIELDS
        if self._kind == "":
            self.title.setText(S.INSPECTOR_EMPTY)
            return []
        cable, wire = self._targets[0][1], self._targets[0][2]
        self.title.setText(
            S.INSPECTOR_WIRE.format(cable=cable, wire=wire)
            if n == 1
            else S.INSPECTOR_WIRES.format(n=n)
        )
        return WIRE_FIELDS

    def _changed(self) -> None:
        """The document changed: show its values (and the fields of the harness when it became
        empty or not empty)."""
        if self._renaming:
            return
        if self._kind in ("", "harness") and self._read_selection()[0] != self._kind:
            self.rebuild()
        elif self._kind == "conn" and self._splice_like() != ("splice_termination" in self.editors):
            self.rebuild()  # it became a joint, or no longer is one
        else:
            self.refresh()
