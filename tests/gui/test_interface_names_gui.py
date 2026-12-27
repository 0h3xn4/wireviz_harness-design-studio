"""Several interface names on one connector in the Workbench (decision D4): typed as "A, B" in
the Inspector and in the device window, shown so, and kept as a list in the sidecar."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from hds.gui.inspector_fields import CONNECTOR_FIELDS, set_connector_meta
from hds.gui.new_device_dialog import NewDeviceDialog
from hds.library import read_device
from hds.yaml_writer import HarnessDoc

ROOT = Path(__file__).resolve().parents[2]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


def test_the_inspector_takes_several_names_separated_by_commas(tmp_path: Path) -> None:
    for suffix in (".yml", ".meta.yaml"):
        shutil.copy(FLATSAT / f"W105{suffix}", tmp_path)
    doc = HarnessDoc.load(tmp_path / "W105.yml")
    field = next(f for f in CONNECTOR_FIELDS if f.key == "interface")
    cid = next(iter(doc.connectors))
    set_connector_meta(doc, cid, "interface", field.value("RS422 TM/TC, RS422 spare"))
    assert doc.meta.connector(cid).interface == ("RS422 TM/TC", "RS422 spare")
    set_connector_meta(doc, cid, "interface", field.value("RS422 TM/TC"))
    assert doc.meta.connector(cid).interface == "RS422 TM/TC"


def test_the_device_window_shows_and_keeps_the_names(qtbot: Any, tmp_path: Path) -> None:
    connectors = read_device(FLATSAT / "library", "PCDU")
    dialog = NewDeviceDialog(lambda: tmp_path)
    qtbot.addWidget(dialog)
    dialog.load(connectors)
    assert dialog.connector_rows[0][:2] == ["J2", "28 V power OBC, 28 V power TRX"]
    typed = dialog.device()
    assert typed[0].interface == ("28 V power OBC", "28 V power TRX")
    assert typed[2].interface == "28 V power camera"
