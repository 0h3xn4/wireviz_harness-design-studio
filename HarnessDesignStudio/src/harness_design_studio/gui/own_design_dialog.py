# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""One window for your own device and your own harness (design of 5.4.0, part C; D-278).

A name, then one row for each connector: its name and its pins as you think of them (`12`,
`A1-A8`, `1, 2, GND`; `core.own_design.parse_pins`). *Add connector* adds a row. For a device,
*Start from* can also take a kind of device or a device of the project's libraries instead of
rows, and ground equipment (design of 5.5.0, part E: a power supply, a tester, a chamber flange
...). For a harness, *Start from* offers the inhibit plug and the enable plug: a device connector to plug
into and the jumpers. The window asks the planner (`core.own_design`) while you type, shows its sentence under
the rows and keeps OK off until the design can be made; the window of the program runs it as one
undo step."""

from collections.abc import Sequence
from typing import Literal

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGridLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QWidget,
)

from harness_design_studio.core import edit, own_design
from harness_design_studio.core import ground_equipment as ge
from harness_design_studio.core.edit import EditError
from harness_design_studio.core.model import Project
from harness_design_studio.gui import strings
from harness_design_studio.gui.devices_dialogs import _field, _PlannerDialog
from harness_design_studio.gui.theme import ThemeManager

Kind = Literal["device", "harness"]
MAX_ROWS = 64  # a window, not a spreadsheet: more connectors go in afterwards


class OwnDesignDialog(_PlannerDialog):
    """`kind` "device" or "harness". `values()` gives the name and the connector rows;
    `template_id()`, `ground_id()` and `library_id()` the other starts of a device, `plug_id()`,
    `plug_connector()` and `jumpers()` a plug. `open_start` opens the list *Start from* at the
    first ground equipment (Ctrl+K *Add ground equipment*) or at the first plug."""

    quiet_at_open = True

    def __init__(
        self,
        parent: QWidget | None,
        theme: ThemeManager,
        project: Project,
        kind: Kind,
        library: Sequence[tuple[str, str]] = (),
        open_start: bool = False,
    ) -> None:
        device = kind == "device"
        super().__init__(
            parent,
            theme,
            strings.OWN_DEVICE_TITLE if device else strings.OWN_HARNESS_TITLE,
            f"own-{kind}-dialog",
        )
        self.project, self.kind = project, kind
        self.setMinimumWidth(520)  # the hint of the pins is read whole
        form = QFormLayout()
        self.name = _field(
            QLineEdit(),
            strings.NEWDEV_NAME,
            strings.OWN_DEVICE_NAME_TIP if device else strings.OWN_HARNESS_NAME_TIP,
            strings.OWN_DEVICE_NAME_HINT if device else strings.OWN_HARNESS_NAME_HINT,
        )
        self.name.setObjectName(f"own-{kind}-name")
        form.addRow(strings.NEWDEV_NAME, self.name)
        self.start = QComboBox()
        self.start.setObjectName("own-device-start")
        self.start.setAccessibleName(strings.OWN_START)
        self.start.setToolTip(strings.OWN_START_TIP if device else strings.OWN_START_TIP_HARNESS)
        self.start.addItem(strings.OWN_START_ROWS, "")
        self._auto_name = ""  # the name the window filled in from a template
        first_special = -1
        if device:
            for tid, tpl in edit.TEMPLATES.items():
                self.start.addItem(tpl.label, tid)
            self.start.insertSeparator(self.start.count())
            first_special = self.start.count()
            for gid, gname in ge.template_names():
                self.start.addItem(strings.GSE_ITEM.format(name=gname), f"gse:{gid}")
            if library:
                self.start.insertSeparator(self.start.count())
            for uid, name in library:
                self.start.addItem(
                    strings.QD_FROM_LIBRARY_ITEM.format(id=uid, name=name), f"lib:{uid}"
                )
        else:
            first_special = self.start.count()
            self.start.addItem(strings.GSE_PLUG_INHIBIT, "plug:inhibit")
            self.start.addItem(strings.GSE_PLUG_ENABLE, "plug:enable")
        form.addRow(strings.OWN_START, self.start)
        self.plug_into = QComboBox()
        self.plug_into.setObjectName("own-plug-into")
        self.plug_into.setAccessibleName(strings.GSE_PLUGS_INTO)
        self.plug_into.setToolTip(strings.GSE_PLUGS_INTO_TIP)
        for c in sorted(project.connectors.values(), key=lambda c: c.id):
            if c.role == "box" and c.unit_id in project.units:
                self.plug_into.addItem(f"{c.id} ({project.units[c.unit_id].name})", c.id)
        self.jumper_edit = _field(
            QLineEdit(), strings.GSE_JUMPERS, strings.GSE_JUMPERS_TIP, strings.GSE_JUMPERS_HINT
        )
        self.jumper_edit.setObjectName("own-plug-jumpers")
        if not device:
            form.addRow(strings.GSE_PLUGS_INTO, self.plug_into)
            form.addRow(strings.GSE_JUMPERS, self.jumper_edit)
        self._form = form
        self.lay.addLayout(form)
        self.rows_box = QWidget()
        self.grid = QGridLayout(self.rows_box)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.addWidget(QLabel(strings.OWN_CONNECTOR), 0, 0)
        self.grid.addWidget(QLabel(strings.OWN_PINS), 0, 1)
        self.rows: list[tuple[QLineEdit, QLineEdit]] = []
        self.lay.addWidget(self.rows_box)
        self.add_row_btn = QPushButton(strings.OWN_ADD_CONNECTOR)
        self.add_row_btn.setObjectName(f"own-{kind}-add-connector")
        self.add_row_btn.setToolTip(strings.OWN_ADD_CONNECTOR_TIP)
        self.add_row_btn.clicked.connect(lambda _c=False: self.add_row())
        self.lay.addWidget(self.add_row_btn)
        self.notes = QLabel()
        self.notes.setObjectName(f"own-{kind}-notes")
        self.notes.setProperty("muted", True)
        self.notes.setWordWrap(True)
        self.notes.hide()
        self.lay.addWidget(self.notes)
        self.add_row()
        self.name.textChanged.connect(self.revalidate)
        self.start.currentIndexChanged.connect(self._started)
        self.plug_into.currentIndexChanged.connect(self.revalidate)
        self.jumper_edit.textChanged.connect(self.revalidate)
        self._finish(strings.OWN_DEVICE_OK if device else strings.OWN_HARNESS_OK)
        self._show_plug_fields(False)
        self.name.setFocus()
        if open_start and first_special > 0:
            self.start.setCurrentIndex(first_special)
            QTimer.singleShot(0, self._open_list)

    def _open_list(self) -> None:
        if self.isVisible():
            self.start.setFocus()
            self.start.showPopup()

    def _show_plug_fields(self, on: bool) -> None:
        for w in (self.plug_into, self.jumper_edit):
            label = self._form.labelForField(w)
            for x in (w, label):
                if x is not None:
                    x.setVisible(on)

    def _started(self) -> None:
        """A new choice in *Start from*: the name of a template is filled in (unless the person
        typed one), the plug fields show for a plug."""
        gid = self.ground_id()
        name = self.name.text().strip()
        if gid and (not name or name == self._auto_name):
            self._auto_name = ge.template_name(gid)
            self.name.setText(self._auto_name)
        elif not gid and name and name == self._auto_name:
            self.name.clear()
            self._auto_name = ""
        self._show_plug_fields(bool(self.plug_id()))
        self.revalidate()

    # ---- rows -------------------------------------------------------------------------------
    def _next_name(self) -> str:
        letter = "J" if self.kind == "device" else "P"
        taken = {n.text().strip().casefold() for n, _ in self.rows}
        k = len(self.rows) + 1
        while f"{letter}{k}".casefold() in taken:
            k += 1
        return f"{letter}{k}"

    def add_row(self, name: str | None = None, pins: str = "") -> tuple[QLineEdit, QLineEdit]:
        """A row for one more connector; the name is the next free J1, J2 … (P1 … on a harness)."""
        if len(self.rows) >= MAX_ROWS:
            return self.rows[-1]
        i = len(self.rows)
        cname = _field(QLineEdit(name or self._next_name()), strings.OWN_CONNECTOR, strings.OWN_CONNECTOR_TIP)  # fmt: skip
        cname.setObjectName(f"own-connector-name-{i}")
        cname.setMaximumWidth(140)  # a short name; the pins get the room
        cpins = _field(
            QLineEdit(pins), strings.OWN_PINS, strings.OWN_PINS_TIP, strings.OWN_PINS_HINT
        )
        cpins.setObjectName(f"own-connector-pins-{i}")
        for w in (cname, cpins):
            w.textChanged.connect(self.revalidate)
        self.grid.addWidget(cname, i + 1, 0)
        self.grid.addWidget(cpins, i + 1, 1)
        self.grid.setColumnStretch(1, 1)
        self.rows.append((cname, cpins))
        if i:  # a row the person asked for: type its pins next
            cpins.setFocus()
            self.revalidate()
        return cname, cpins

    # ---- values -----------------------------------------------------------------------------
    def specs(self) -> list[own_design.ConnectorSpec]:
        """The rows with pins typed (a row left empty is no connector)."""
        return [
            own_design.ConnectorSpec(n.text().strip(), p.text())
            for n, p in self.rows
            if p.text().strip()
        ]

    def values(self) -> dict[str, object]:
        return {"name": self.name.text().strip(), "connectors": self.specs()}

    def _data(self) -> str:
        return str(self.start.currentData() or "")

    def template_id(self) -> str:
        data = self._data()
        return "" if data.startswith(("lib:", "gse:", "plug:")) else data

    def ground_id(self) -> str:
        """The ground equipment template chosen (design of 5.5.0, part E), or ""."""
        data = self._data()
        return data[4:] if data.startswith("gse:") else ""

    def plug_id(self) -> str:
        """ "inhibit" or "enable" when a plug is chosen, else ""."""
        data = self._data()
        return data[5:] if data.startswith("plug:") else ""

    def plug_connector(self) -> str:
        return str(self.plug_into.currentData() or "")

    def jumpers(self) -> list[tuple[str, str]]:
        """The jumpers typed (an empty list while they cannot be read)."""
        try:
            return ge.parse_jumpers(self.project, self.plug_connector(), self.jumper_edit.text())
        except EditError:
            return []

    def library_id(self) -> str:
        data = str(self.start.currentData() or "")
        return data[4:] if data.startswith("lib:") else ""

    def _preview(self, gid: str) -> str:
        rows = ge.template_connectors(gid)
        lines = [strings.GSE_PREVIEW.format(name=ge.template_name(gid), count=len(rows))]
        for conn, what, pins in rows:
            shown = ", ".join(pins) if len(pins) <= 9 else f"{pins[0]} to {pins[-1]}"
            lines.append(strings.GSE_PREVIEW_ROW.format(conn=conn, what=what, pins=shown))
        pairs = ge.PASS_THROUGH.get(gid, ())
        if pairs:
            text = "; ".join(f"{a} = {b}" for a, b in pairs)
            lines.append(strings.GSE_PAIRS_TEXT.format(pairs=text))
        return "\n".join(lines)

    def check(self) -> str | None:
        other = bool(self.template_id() or self.library_id() or self.ground_id() or self.plug_id())
        self.rows_box.setVisible(not (self.ground_id() or self.plug_id()))
        self.rows_box.setEnabled(not other)
        self.add_row_btn.setVisible(not (self.ground_id() or self.plug_id()))
        self.add_row_btn.setEnabled(not other)
        self.name.setEnabled(not self.library_id())
        self.notes.hide()
        if self.library_id():
            return None
        if self.ground_id():
            self.notes.setText(self._preview(self.ground_id()))
            self.notes.show()
            return None
        if self.plug_id():
            if not self.plug_connector():
                return strings.GSE_NO_CONNECTOR
            try:
                jumpers = ge.parse_jumpers(
                    self.project, self.plug_connector(), self.jumper_edit.text()
                )
                ge.plan_plug(
                    self.project,
                    self.plug_id(),
                    self.plug_connector(),
                    jumpers,
                    self.name.text().strip(),
                )
            except EditError as exc:
                return str(exc)
            return None
        name = self.name.text().strip()
        if not name:
            return strings.OWN_NEED_NAME
        if other:
            return None
        plan = own_design.plan_own_device if self.kind == "device" else own_design.plan_own_harness
        _ops, _id, notes = plan(self.project, name, self.specs())
        if notes:
            self.notes.setText("\n".join(notes))
            self.notes.show()
        return None
