# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Every dialog fits a 1440 x 900 screen at 100, 125 and 150 % scale with 40-character names,
and no label or button is cut off.

The scale is made with the application font (point size x scale): the dialogs have no fixed
pixel sizes, so a larger font is what a higher display scale does to them."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QAbstractButton, QApplication, QLabel

from hds.gui.commands import DocStore
from hds.gui.dialogs import (
    GETTING_STARTED,
    AddConnectorDialog,
    CheckDialog,
    ConfigDialog,
    Dialog,
    ExportDialog,
    TextDialog,
    WaiveDialog,
    about_text,
)
from hds.gui.edit_dialogs import ConnectDialog, ExampleDialog, FindDialog
from hds.gui.library_window import LibraryWindow
from hds.yaml_writer import HarnessDoc

SCREEN_W, SCREEN_H = 1440, 900
NAME = "CONNECTOR_TO_THE_ONBOARD_COMPUTER_J0001"  # 40 characters with the digit below
NAME = NAME + "1"
assert len(NAME) == 40


@pytest.fixture(params=[1.0, 1.25, 1.5], ids=["100%", "125%", "150%"])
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


def _waive(store: DocStore) -> Dialog:
    d = WaiveDialog(store, NAME, f"{NAME}:{NAME}")
    d.present()
    d.reason.setText(NAME)
    d.error.setText(f"{NAME} " * 3)
    return d


def _export(store: DocStore) -> Dialog:
    d = ExportDialog(store)
    d.present()
    d.folder.edit.setText(str(Path("/tmp") / NAME / NAME))
    d.outcome.setText(f"Wrote 9 files to /{NAME}/{NAME}.\nNot done: {NAME}: {NAME}")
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


DIALOGS: dict[str, Callable[[DocStore], Dialog]] = {
    "add_connector_parts": _add_connector_parts,
    "find": _find,
    "open_example": _example,
    "connect": _connect,
    "add_connector": _add_connector,
    "check": _check,
    "waive": _waive,
    "export": _export,
    "config": _config,
    "library": _library,
    "getting_started": _help,
    "about": _about,
}


def _clipped(dialog: Dialog) -> list[str]:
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
        if button.isVisible() and button.text() and button.width() < button.sizeHint().width():
            out.append(f"button {button.text()!r}: {button.width()} < {button.sizeHint()}")
    return out


@pytest.mark.parametrize("name", list(DIALOGS))
def test_dialog_fits_the_screen(name: str, scale: float, qtbot: object) -> None:
    store = _store()
    dialog = DIALOGS[name](store)
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    assert not dialog.isModal()
    dialog.adjustSize()
    QApplication.processEvents()
    hint = dialog.sizeHint()
    assert hint.width() <= SCREEN_W and hint.height() <= SCREEN_H, (name, scale, hint)
    assert dialog.width() <= SCREEN_W and dialog.height() <= SCREEN_H, (name, dialog.size())
    assert dialog.minimumSizeHint().width() <= SCREEN_W
    assert not _clipped(dialog), _clipped(dialog)
    dialog.close()
