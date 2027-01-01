# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Every dialog and the areas of the main window (toolbar, tabs, Inspector) fit a 1440 x 900
screen at 100, 125, 150, 175 and 200 % scale with 40-character names, and no label, button,
tab or toolbar action is cut off (REQ-GUI-23).

The scale is made with the application font (point size x scale): the dialogs have no fixed pixel
sizes, so a larger font is what a higher display scale does to them. The dialogs include the Check,
Check against ICD, Project report and library windows (with the Quantity field), the Find, Open
example, Connect and Connect pins windows, the pin table, the New harness and Add solder joint
dialogs and the Devices, New device and Import from KiCad windows. The Inspector is tested with a
connector, a pin, a splice, a wire and nothing selected (the harness: its label, the WireViz
metadata and the tables Authors and Revisions)."""

from __future__ import annotations

import contextlib
from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QAbstractButton, QApplication, QLabel, QToolButton, QWidget

from hds.blocks import Block, Box, Diagram, Subsystem
from hds.config import KicadSettings
from hds.gui.add_connector_dialog import AddConnectorDialog
from hds.gui.block_dialogs import CopiesDialog, InsertSubsystemDialog
from hds.gui.check_dialog import CheckDialog, WaiveDialog
from hds.gui.commands import DocStore
from hds.gui.config_dialog import ConfigDialog
from hds.gui.device_window import DeviceWindow
from hds.gui.dialogs import GETTING_STARTED, Dialog, TextDialog, about_text
from hds.gui.edit_dialogs import (
    ConnectDialog,
    ConnectPinsDialog,
    ExampleDialog,
    FindDialog,
    JointDialog,
    NewHarnessDialog,
)
from hds.gui.export_dialog import ExportDialog
from hds.gui.icd_dialog import IcdDialog
from hds.gui.inspector_widgets import ElidedButton
from hds.gui.kicad_import_dialog import KicadImportDialog
from hds.gui.library_window import LibraryWindow
from hds.gui.main_window import MainWindow
from hds.gui.new_device_dialog import NewDeviceDialog
from hds.gui.pin_table import PinTableDialog
from hds.gui.report_dialog import ProjectReportDialog
from hds.library import (
    DeviceConnector,
    DevicePin,
    KicadBoard,
    KicadConnector,
    KicadPin,
    save_device,
)
from hds.meta import ConnectorMeta, PinMeta
from hds.yaml_writer import HarnessDoc

SCREEN_W, SCREEN_H = 1440, 900
NAME = "CONNECTOR_TO_THE_ONBOARD_COMPUTER_J0001"  # 40 characters with the digit below
NAME = NAME + "1"
assert len(NAME) == 40
SCALES = [1.0, 1.25, 1.5, 1.75, 2.0]


@pytest.fixture(params=SCALES, ids=[f"{round(s * 100)}%" for s in SCALES])
def scale(request: pytest.FixtureRequest, qapp: QApplication) -> Iterator[float]:
    old = qapp.font()
    font = qapp.font()
    font.setPointSizeF(old.pointSizeF() * request.param)
    qapp.setFont(font)
    yield request.param
    qapp.setFont(old)


def _store() -> DocStore:
    store = DocStore()
    store.apply("set-up", lambda d: d.add_connector(NAME, "1-4", type=NAME, subtype=NAME))
    return store


def _add_connector(store: DocStore) -> Dialog:
    d = AddConnectorDialog(store)
    d.present()
    d.name.setText(NAME[:-1] + "2")
    d.pins.setText(f"1, +{NAME[:30]}, RTN_OF_THE_POWER_SUPPLY_LINE_A_000001")
    d.type.setText(NAME)
    d.subtype.setText(NAME)
    assert d.submit() is not None
    d.name.setText(NAME)
    return d


def _check(store: DocStore) -> Dialog:
    finding = SimpleNamespace(
        rule_id=NAME, severity="warning", target=f"{NAME}:1", message=NAME, requirement=NAME
    )
    report = SimpleNamespace(
        findings=[finding, SimpleNamespace(**{**vars(finding), "severity": "error"})],
        waived=[finding],
        not_checked=[SimpleNamespace(rule_id=NAME, requirement=NAME, reason=NAME)],
    )
    d = CheckDialog(store)
    d.show()
    d.report = report
    d._fill(report)
    d.summary.setText(f"{NAME}: " + d.summary.text())
    return d


def _check_icd(store: DocStore) -> Dialog:
    finding = SimpleNamespace(
        kind="miswired",
        message=f"the ICD joins {NAME}:1 to {NAME}:2 (row 2), but the harness joins " * 3,
        icd=("row 2", "row 3"),
        harness=(f"{NAME}:1", f"{NAME}:2"),
    )
    result = SimpleNamespace(
        ok=False,
        connections=40,
        findings=[finding, finding],
        renamed=(f"row 4: signal {NAME} -> {NAME}",),
        counts=lambda: {"miswired": 2},
    )
    d = IcdDialog(store)
    d.show()
    d.icd = Path("/tmp") / NAME / f"{NAME}.ods"
    d.show_file()
    d.result = result
    d._fill(result)
    return d


def _waive(store: DocStore) -> Dialog:
    finding = SimpleNamespace(rule_id=NAME, target=f"{NAME}:{NAME}", message=NAME)
    d = WaiveDialog(store, finding)
    d.present()
    d.reason.setText(NAME)
    d.error.setText(f"{NAME} " * 3)
    d.ask_typed = lambda: "discard"  # type: ignore[method-assign]  # no question at teardown (HF5-29)
    return d


def _export(store: DocStore) -> Dialog:
    d = ExportDialog(store)
    d.present()
    d.folder.edit.setText(str(Path("/tmp") / NAME / NAME))
    d.outcome.setText(
        f"Exported 7 outputs and the provenance file to /{NAME}/{NAME}.\nNot done: {NAME}: {NAME}"
    )
    return d


def _project_report(store: DocStore) -> Dialog:
    d = ProjectReportDialog(store)
    d.present()
    d.folder.edit.setText(str(Path("/tmp") / NAME / NAME))
    d.unsaved.setText(f"{NAME}.yml has changes that are not saved. " * 2)
    d.unsaved.setVisible(True)
    lines = [
        f"{part}: 4 harnesses: 0 without a blocker, 4 with blockers, {NAME}. Outputs: 4 stale."
        for part in ("Harnesses", "Interfaces", "Connections", "Requirements", "Block diagram")
    ]
    d._show(f"Wrote /tmp/{NAME}/{NAME}/{NAME}-project-report.ods.", lines * 2)
    return d


def _config(store: DocStore) -> Dialog:
    d = ConfigDialog(Path("/tmp") / NAME / NAME)
    d.present()
    d.outcome.setText(f"Wrote 4 files with placeholder values to /{NAME}/{NAME}.")
    return d


def _library(store: DocStore) -> Dialog:
    d = LibraryWindow(store)
    d.present()
    d.folder.edit.setText(str(Path("/tmp") / NAME / NAME))
    d.save_name.setText(NAME)
    d.outcome.setText(f"Saved {NAME} to the library as {NAME}.yml.")
    return d


def _help(store: DocStore) -> Dialog:
    d = TextDialog("Getting started", GETTING_STARTED)
    d.present()
    return d


def _about(store: DocStore) -> Dialog:
    d = TextDialog("About hds", about_text())
    d.present()
    return d


def _add_connector_parts(store: DocStore) -> Dialog:
    rec = {
        "description": f"{NAME} {NAME}",
        "manufacturer": NAME,
        "approval": NAME,
        "ratings": {NAME: 1, "rated_voltage_v": 100},
        "unverified": True,
    }
    d = AddConnectorDialog(store, parts=lambda: {NAME: rec, f"{NAME}2": rec})
    d.present()
    d.part.setCurrentIndex(1)
    return d


def _find(store: DocStore) -> Dialog:
    d = FindDialog(store)
    d.present()
    d.text.setText(NAME[:20])
    return d


def _example(store: DocStore) -> Dialog:
    d = ExampleDialog(lambda path, config: True)
    d.present()
    d.folder.edit.setText(str(Path("/tmp") / NAME / NAME))
    d.outcome.setText(f"/{NAME}/{NAME}/power_lead.yml is there already. " * 2)
    return d


def _connect(store: DocStore) -> Dialog:
    other = NAME[:-1] + "9"

    def edit(doc: HarnessDoc) -> None:
        doc.add_connector(other, "1-4")
        for p in ("1", "2"):
            doc.set_signal(NAME, p, f"{NAME[:30]}_{p}")
            doc.set_signal(other, p, f"{NAME[:30]}_{p}")

    store.apply("set-up", edit)
    d = ConnectDialog(store, NAME, other)
    d.present()
    return d


def _connect_pins(store: DocStore) -> Dialog:
    other = NAME[:-1] + "9"
    store.apply("set-up", lambda doc: doc.add_connector(other, "1-4"))
    store.select([f"conn:{NAME}", f"conn:{other}"])
    d = ConnectPinsDialog(store)
    d.present()
    d.from_pins.setText("1-4")
    d.cable.setEditText(NAME[:-1] + "C")
    d.to_pins.setText("4-1")
    assert len(d.links) == 4
    return d


def _pin_table(store: DocStore) -> Dialog:
    def edit(doc: HarnessDoc) -> None:
        for p in ("1", "2"):
            doc.set_signal(NAME, p, f"{NAME[:30]}_{p}")

    store.apply("set-up", edit)
    d = PinTableDialog(store, NAME)
    d.present()
    assert d.paste_cells(0, 2, [[NAME, "bidir", NAME, NAME]])
    d.outcome.setText(f"{NAME}:1, Direction: {NAME} " * 2)
    return d


def _new_harness(store: DocStore) -> Dialog:
    d = NewHarnessDialog(lambda kind: True)
    d.present()
    d.kind.setCurrentIndex(2)
    return d


def _solder_joint(store: DocStore) -> Dialog:
    d = JointDialog(lambda inputs, outputs: None)
    d.present()
    d.inputs.setValue(64)
    d.outputs.setValue(64)
    return d


def _device_connectors() -> list[DeviceConnector]:
    pin = DevicePin("1", function=NAME, direction="bidir", level=NAME, description=NAME)
    return [
        DeviceConnector(NAME, interface=NAME, type=NAME, pins=(pin, DevicePin("2"))),
        DeviceConnector(NAME[:-1] + "2", interface=NAME, type=NAME, pins=(pin,)),
    ]


def _devices(store: DocStore, folder: Path) -> Dialog:
    save_device(folder, NAME, _device_connectors())
    d = DeviceWindow(store)
    d.present()
    d.folder.edit.setText(str(folder))
    d.import_name.setText(NAME)
    d.tick(NAME, False)
    d.outcome.setText(f"Added {NAME}_{NAME}, {NAME}_{NAME}.")
    return d


def _new_device(store: DocStore, folder: Path) -> Dialog:
    d = NewDeviceDialog(lambda: folder)
    d.present()
    d.name.setText(NAME)
    d.load(_device_connectors())
    d.outcome.setText(f"Saved the device {NAME} to the library ({NAME}.yml).")
    return d


def _kicad_import(store: DocStore, folder: Path) -> Dialog:
    pin = KicadPin("1", name=NAME, net=f"/{NAME}", pintype="bidirectional")
    fields = {"Interface": NAME, "Offboard": "yes"}
    parts = tuple(
        KicadConnector(
            ref,
            value=NAME,
            footprint=NAME,
            fields=fields,
            pins=(pin, KicadPin("2", None, None, None)),
        )
        for ref in (NAME, NAME[:-1] + "2", NAME[:-1] + "3")
    )
    board = KicadBoard(title=NAME, source=folder / f"{NAME}.net", connectors=parts)
    settings = KicadSettings(
        references=("CONNECTOR*",),
        exclude_footprints=(NAME,),
        select_field="Offboard",
        interface_field="Interface",
    )
    d = KicadImportDialog(board, settings, (NAME[:-1] + "2",), lambda: folder)
    d.present()
    d.tick(NAME)
    d.outcome.setText(f"Not imported: {NAME}.net, line 12: {NAME} " * 2)
    return d


def _block_diagram() -> Diagram:
    """A frame with two 40-character blocks and a link between them, and a third block outside
    it that both are linked to (left out by Insert subsystem)."""
    names = (NAME, NAME[:-1] + "2", NAME[:-1] + "3")
    frame = "SUBSYSTEM" + NAME[9:]
    d = Diagram(
        NAME,
        (Subsystem(frame, box=Box(0, 0, 600, 200)),),
        tuple(
            Block(
                n, "flight", ("FM",), frame if i < 2 else None, box=Box(30 + 200 * i, 60, 150, 60)
            )
            for i, n in enumerate(names)
        ),
    )
    d, _ = d.add_interface(names[0], names[1], NAME, "data")
    for a in names[:2]:
        for _ in range(3):
            d, _ = d.add_interface(a, names[2], NAME, "power")
    return d


def _copies(store: DocStore) -> Dialog:
    d = CopiesDialog(_block_diagram(), NAME)
    d.count.setValue(9)
    d.following.setText("{name}")  # the error text shows
    d.show()
    return d  # type: ignore[return-value]


def _insert_subsystem(store: DocStore) -> Dialog:
    source = _block_diagram()
    d = InsertSubsystemDialog(source, source, Path("/shared") / NAME / NAME, lambda x: x.check())
    d.show()
    return d  # type: ignore[return-value]


DIALOGS: dict[str, Callable[[DocStore], Dialog]] = {
    "copies": _copies,
    "insert_subsystem": _insert_subsystem,
    "new_harness": _new_harness,
    "solder_joint": _solder_joint,
    "add_connector_parts": _add_connector_parts,
    "find": _find,
    "open_example": _example,
    "connect": _connect,
    "connect_pins": _connect_pins,
    "pin_table": _pin_table,
    "add_connector": _add_connector,
    "check": _check,
    "check_icd": _check_icd,
    "waive": _waive,
    "export": _export,
    "project_report": _project_report,
    "config": _config,
    "library": _library,
    "getting_started": _help,
    "about": _about,
}


def _clipped(dialog: QWidget) -> list[str]:
    out = []
    for label in dialog.findChildren(QLabel):
        if not label.isVisible() or not label.text():
            continue
        if label.wordWrap():
            need = label.heightForWidth(label.width())
            if label.height() < need:
                out.append(f"label {label.text()[:30]!r}: height {label.height()} < {need}")
        else:
            hint = label.sizeHint()
            if label.width() < hint.width() or label.height() < hint.height():
                out.append(f"label {label.text()[:30]!r}: {label.size()} < {hint}")
    for button in dialog.findChildren(QAbstractButton):
        if isinstance(button, ElidedButton) and button.isVisible():
            # it may shorten its text in the middle, but not below its minimum
            shown = button.shown_text()
            if button.width() < button.minimumSizeHint().width() or (
                shown != button.text() and "\u2026" not in shown
            ):
                out.append(f"button {button.text()!r}: {button.width()} shows {shown!r}")
            continue
        if button.isVisible() and button.text() and button.width() < button.sizeHint().width():
            out.append(f"button {button.text()!r}: {button.width()} < {button.sizeHint()}")
    return out


# the windows of a library folder: (store, folder) -> the dialog
FOLDER_DIALOGS: dict[str, Callable[[DocStore, Path], Dialog]] = {
    "devices": _devices,
    "new_device": _new_device,
    "kicad_import": _kicad_import,
}


@pytest.mark.parametrize("name", [*DIALOGS, *FOLDER_DIALOGS])
def test_dialog_fits_the_screen(name: str, scale: float, qtbot: object, tmp_path: Path) -> None:
    store = _store()
    if name in FOLDER_DIALOGS:
        dialog = FOLDER_DIALOGS[name](store, tmp_path / "lib")
    else:
        dialog = DIALOGS[name](store)
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    assert not dialog.isModal()
    dialog.adjustSize()
    QApplication.processEvents()
    hint = dialog.sizeHint()
    assert hint.width() <= SCREEN_W and hint.height() <= SCREEN_H, (name, scale, hint)
    assert dialog.width() <= SCREEN_W and dialog.height() <= SCREEN_H, (name, dialog.size())
    assert dialog.minimumSizeHint().width() <= SCREEN_W
    # on xcb the window manager resizes after the event pass: give the layout time to settle
    with contextlib.suppress(Exception):
        qtbot.waitUntil(lambda: not _clipped(dialog), timeout=2000)  # type: ignore[attr-defined]
    assert not _clipped(dialog), _clipped(dialog)
    dialog.close()


# ---- the main window -----------------------------------------------------------------------------


CABLE = "CABLE_FROM_THE_ONBOARD_COMPUTER_HARNESS1"
assert len(CABLE) == 40


def _window(tmp_path: Path, selection: str) -> MainWindow:
    """The window at 1440 x 900 with a 40-character connector, cable and file name."""
    window = MainWindow()
    window.resize(SCREEN_W, SCREEN_H)
    window.show()

    def edit(doc: HarnessDoc) -> bool:
        doc.add_connector(NAME, "1-4", type=NAME, subtype=NAME)
        doc.set_signal(NAME, "1", NAME)
        doc.add_wire((NAME, "1"), (NAME, "2"), cable=CABLE)
        doc.add_splice("S1", "solder")
        doc.meta.pins[NAME] = {"1": PinMeta(description=NAME, shared=True)}
        doc.meta.connectors[NAME] = ConnectorMeta(interface=NAME)
        return True

    assert window.store.apply("set-up", edit)
    assert window.save_as(tmp_path / f"{NAME}.yml")
    window.store.select([selection] if selection else [])
    QApplication.processEvents()
    return window


@pytest.mark.parametrize(
    "selection",
    [f"conn:{NAME}", f"pin:{NAME}:1", "conn:S1", f"wire:{CABLE}:1", ""],
    ids=["conn", "pin", "splice", "wire", "harness"],
)
def test_the_main_window_fits_the_screen(
    selection: str, scale: float, qtbot: object, tmp_path: Path
) -> None:
    window = _window(tmp_path, selection)
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    hint = window.minimumSizeHint()
    assert hint.width() <= SCREEN_W and hint.height() <= SCREEN_H, (scale, hint)
    assert (window.width(), window.height()) == (SCREEN_W, SCREEN_H)

    # the toolbar: every action has its button, none is in the extension menu, the file name
    # gives way (shortened in the middle, whole in the tooltip and the window title)
    bar = window.toolbar
    for action in bar.actions():
        widget = bar.widgetForAction(action)
        assert widget is not None and widget.isVisible(), (scale, action.text())
        if isinstance(widget, QToolButton):
            assert widget.width() >= widget.sizeHint().width(), (scale, action.text())
    extension = bar.findChild(QToolButton, "qt_toolbar_ext_button")
    assert extension is None or not extension.isVisible(), scale
    label = window.file_label
    assert label.text() == f"{NAME}.yml" and label.shown_text()
    assert label.shown_text() == label.text() or "…" in label.shown_text()
    assert NAME in label.toolTip() and NAME in window.windowTitle()
    if scale == 1.0:
        assert label.shown_text() == label.text()  # nothing is shortened at 100 %

    # the tabs and the Show box at their right
    tabs = window.tabs.tabBar()
    for i in range(tabs.count()):
        assert tabs.tabRect(i).width() >= tabs.tabSizeHint(i).width(), (scale, tabs.tabText(i))
    box = window.filter_box
    assert box.isVisible() and box.width() >= box.sizeHint().width(), scale
    left = box.mapTo(window.tabs, box.rect().topLeft()).x()
    last = tabs.mapTo(window.tabs, tabs.tabRect(tabs.count() - 1).topRight()).x()
    assert left >= last, scale

    # the Inspector: no label, button or field is cut off, nothing scrolls sideways
    inspector = window.inspector
    assert inspector.editors and not _clipped(inspector), (scale, _clipped(inspector))
    title = inspector.title
    assert title.height() >= title.heightForWidth(title.width()), scale
    assert not inspector.scroll_area.horizontalScrollBar().isVisible(), scale
    viewport = inspector.scroll_area.viewport().rect()
    for key, editor in inspector.editors.items():
        left = editor.mapTo(inspector.scroll_area.viewport(), editor.rect().topLeft()).x()
        assert 0 <= left and left + editor.width() <= viewport.width(), (scale, key)
    assert (inspector.cable_button is not None) == selection.startswith("wire:")
    assert (inspector.pin_button is not None) == selection.startswith("conn:")
    assert bool(inspector.tables) == (selection == "")  # the metadata tables of the harness
    for key, table in inspector.tables.items():
        left = table.mapTo(inspector.scroll_area.viewport(), table.rect().topLeft()).x()
        assert 0 <= left and left + table.width() <= viewport.width(), (scale, key)
        rows = table.cells.rowCount()
        bottom = table.rowViewportPosition(rows - 1) + table.rowHeight(rows - 1)
        assert bottom <= table.viewport().height(), (scale, key)  # every row shows
    # the pin table of a connector: as wide as the panel at most (it scrolls inside), its
    # header and first row show
    panel = inspector.pin_panel
    assert (panel is not None) == selection.startswith("conn:"), scale
    if panel is not None:
        left = panel.mapTo(inspector.scroll_area.viewport(), panel.rect().topLeft()).x()
        assert 0 <= left and left + panel.width() <= viewport.width(), scale
        table = panel.table
        assert table.horizontalHeader().height() > 0 and table.rowHeight(0) > 0, scale
        assert table.horizontalHeader().height() + table.rowHeight(0) <= table.height(), scale
    # the Pin matrix tab
    window.tabs.setCurrentWidget(window.pin_matrix)
    QApplication.processEvents()
    assert window.pin_matrix.view.isVisible() and not _clipped(window.pin_matrix), scale
    window.ask_unsaved = lambda: "discard"  # type: ignore[method-assign]
    window.close()
