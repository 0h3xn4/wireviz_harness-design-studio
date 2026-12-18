# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The Export window sees a changed library entry (roadmap R12): its line on the outputs of the
folder compares the library files that the rule library-drift reads, as `export --check` does."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from hds.gui import strings as S
from hds.gui.export_dialog import folder_state
from hds.gui.main_window import MainWindow
from hds.library import add_entry, load_library
from hds.yaml_writer import HarnessDoc

pytestmark = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")

ENTRY_YML = """\
connectors:
  J1:
    type: D38999 (EXAMPLE)
    pn: P-123
    pins: [1, 2, 3]
connections:
- [J1]
"""
ENTRY_META = """\
connectors:
  J1: {part_id: CONN-001}
"""


def _linked_harness(folder: Path) -> tuple[Path, Path]:
    """A harness in `folder` with J1 from the library entry D38 of `folder/lib`, and its config
    folder next to it. Returns the `.yml` and the library folder."""
    lib = folder / "lib"
    lib.mkdir(parents=True)
    (lib / "D38.yml").write_text(ENTRY_YML, encoding="utf-8")
    (lib / "D38.meta.yaml").write_text(ENTRY_META, encoding="utf-8")
    config = folder / "config"
    config.mkdir()
    (config / "library.json").write_text(json.dumps({"folder": "../lib"}), encoding="utf-8")
    doc = HarnessDoc()
    doc.add_connector("X1", "3")
    assert add_entry(doc, load_library(lib).find("D38")) == "J1"
    doc.add_wire(("X1", "1"), ("J1", "1"))
    yml = folder / "linked.yml"
    doc.save(yml)
    return yml, lib


def test_the_export_state_sees_a_changed_library_entry(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    yml, lib = _linked_harness(tmp_path / "lead")
    assert window.open_file(yml)
    dialog = window.show_export()
    out = tmp_path / "out"
    dialog.folder.edit.setText(str(out))
    monkeypatch.setattr(dialog, "confirm", lambda *args: True)  # the harness has open errors
    assert dialog.export(wait=True)
    doc = json.loads((out / "linked.provenance.json").read_text(encoding="utf-8"))
    # named from the folder of the harness, as `hds export FILE -o OUT` names it (HF5-01)
    assert {"file": "lib/D38.yml", "role": "library"}.items() <= next(
        i for i in doc["inputs"] if i["role"] == "library" and i["file"] == "lib/D38.yml"
    ).items()
    current = S.OUTPUTS_CURRENT.split("{")[0]
    assert folder_state(window.store, out, window.config_dir).startswith(current)

    with (lib / "D38.yml").open("a", encoding="utf-8") as fh:
        fh.write("# changed\n")
    state = folder_state(window.store, out, window.config_dir)
    assert state == S.OUTPUTS_OUT_OF_DATE.format(
        first="lib/D38.yml (library): changed since the export"
    )
