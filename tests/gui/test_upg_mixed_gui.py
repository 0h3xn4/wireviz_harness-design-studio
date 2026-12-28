# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Mixed versions in the Workbench (R242, UPG-08 and UPG-09 of the R240 audit): with a
config/types.json that this version cannot read (a key of a newer HDS), the harness still opens
and edits, but no edit writes a shipped name instead of the team's, and the status line names the
file, not "the parts list". The System tab says to update before it says to fix the file. All
names are invented EXAMPLE values."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from PySide6.QtWidgets import QLabel

from hds.gui.commands import conn_id, wire_id
from hds.gui.inspector import Inspector
from hds.gui.main_window import MainWindow
from hds.newer_files import NEWER_HDS

TEAM = {"splice_prefix": "SP", "joint_prefix": "SJ"}


def _config(tmp_path: Path, future: bool) -> Path:
    cfg = tmp_path / "config"
    cfg.mkdir(exist_ok=True)
    data: dict[str, Any] = dict(TEAM)
    if future:  # what a later HDS writes, as 6.41 wrote `category`
        data["interface_types"] = {"power": {"future_key": "power"}}
    (cfg / "types.json").write_text(json.dumps(data), encoding="utf-8")
    return cfg


def test_new_splices_and_joints_wait_while_types_json_cannot_be_read(
    window: MainWindow, tmp_path: Path
) -> None:
    """Fails before R242: the splice was S1 (the shipped prefix), not refused."""
    window.set_config_dir(_config(tmp_path, future=True))
    status = window.statusBar().currentMessage()
    assert status.startswith("config/types.json cannot be read") and NEWER_HDS in status
    assert "parts list" not in status
    assert window.add_splice() is None
    assert window.add_solder_joint() is None
    assert not window.store.doc.connectors  # nothing written with a shipped name
    assert window.statusBar().currentMessage().startswith("config/types.json cannot be read")
    window.store.apply("set-up", lambda d: d.add_connector("J1", "1"))
    window.store.apply("set-up", lambda d: d.add_connector("J2", "1"))
    window.store.apply("wire", lambda d: d.add_wire(("J1", "1"), ("J2", "1")))
    w = window.store.doc.wires()[0]
    window.store.select([wire_id(w.cable, int(w.wire))])
    assert window.split_wire() is None  # the splice of a split takes the prefix too
    assert sorted(window.store.doc.connectors) == ["J1", "J2"]  # other edits go on


def test_the_team_prefix_comes_back_once_types_json_reads(
    window: MainWindow, tmp_path: Path
) -> None:
    window.set_config_dir(_config(tmp_path, future=True))
    assert window.add_splice() is None
    window.set_config_dir(_config(tmp_path, future=False))  # fixed, or HDS updated
    assert window.types_problem is None
    assert window.add_splice() == "SP1"
    assert window.add_solder_joint() == "SJ1"


def test_the_inspector_refuses_a_kind_or_termination_from_the_shipped_types(
    window: MainWindow, tmp_path: Path
) -> None:
    window.set_config_dir(_config(tmp_path, future=True))
    store = window.store
    ins = Inspector(store)
    store.apply("set-up", lambda d: d.add_connector("J1", "1-3"))
    store.select([conn_id("J1")])
    assert not ins.set_value("pigtail", "MIL-STD-681")
    assert store.doc.meta.connector("J1").pigtail is None
    assert window.statusBar().currentMessage().startswith("config/types.json cannot be read")
    assert ins.set_value("pigtail", "")  # taking a value off writes no name: it goes on
    window.set_config_dir(_config(tmp_path, future=False))
    assert ins.set_value("pigtail", "MIL-STD-681")  # the same edit, with the team's types
    assert store.doc.meta.connector("J1").pigtail == "MIL-STD-681"


def test_the_system_tab_says_to_update_before_it_says_to_fix(
    window: MainWindow, tmp_path: Path
) -> None:
    """Fails before R242: "Fix the file (or undo its last change in Git)" alone, and the status
    line said the System tab shows the block diagram."""
    (tmp_path / "system.blocks.yaml").write_text("format: 1\nfuture: 1\n", encoding="utf-8")
    window.open_project(tmp_path)
    assert NEWER_HDS in (window.system.problem or "")
    texts = [w.text() for w in window.system.findChildren(QLabel) if w.text()]
    assert any(NEWER_HDS in t and "Read it again after the update" in t for t in texts), texts
    status = window.statusBar().currentMessage()
    assert status.endswith("cannot be read: the System tab says why."), status


def _asked(monkeypatch: Any) -> list[str]:
    """The texts of the close questions; each answered with Cancel."""
    from PySide6.QtWidgets import QMessageBox

    from hds.gui import file_commands

    texts: list[str] = []

    def fake_exec(box: QMessageBox) -> int:
        texts.append(box.text())
        return int(QMessageBox.StandardButton.Cancel.value)

    monkeypatch.setattr(file_commands.MessageBox, "exec", fake_exec)
    return texts


def test_the_question_at_a_session_end_says_why_it_comes_now(
    window: MainWindow, monkeypatch: Any
) -> None:
    """UPG-16: a person who comes back to the box after a setup started knows an update waits."""
    from hds.gui import file_commands
    from hds.gui import strings as S

    texts = _asked(monkeypatch)
    window.store.apply("edit", lambda d: d.add_connector("J1", "1"))
    assert not window.session_end(None)  # Cancel calls the session end off
    lead = file_commands.session_end_lead()
    assert lead in (S.SESSION_END_WINDOWS, S.SESSION_END_DESKTOP)
    assert texts and texts[-1].startswith(lead) and "has changes that are not saved" in texts[-1]
    assert not window.session_ending
    assert not window.confirm_discard()  # an ordinary close asks as before
    assert not texts[-1].startswith(lead)


def test_a_connector_that_gets_several_interface_names_says_what_older_seats_do(
    tmp_path: Path,
) -> None:
    """UPG-11 and UPG-13: the first list on a connector, in the device window too."""
    import shutil
    from dataclasses import replace

    from hds.gui import strings as S
    from hds.gui.inspector_fields import became_list
    from hds.gui.new_device_dialog import _interface_notes
    from hds.library import read_device

    assert became_list("A", ("A", "B")) and became_list(None, ("A", "B"))
    assert not became_list(("A", "B"), ("A", "C")) and not became_list("A", "B")
    library = tmp_path / "library"
    flatsat = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"
    shutil.copytree(flatsat / "library", library)
    connectors = read_device(library, "PCDU")
    was = replace(connectors[0], interface="RS422 TM/TC, 2 Mbit/s")
    now = replace(connectors[0], interface=("RS422 TM/TC", "2 Mbit/s"))
    notes = _interface_notes([now], [was])
    assert "Commas separate interface names" in notes
    assert notes.endswith(S.INTERFACE_LIST_OLDER_DEVICE)
    assert _interface_notes([was], [was]) == ""


def test_a_broken_types_json_says_to_fix_it_and_a_fix_takes_effect_on_the_next_try(
    window: MainWindow, tmp_path: Path
) -> None:
    """Fails before the R242 review: the message gave no next step for a file that no newer HDS
    wrote, and a fixed file was only read again after the project was opened again."""
    cfg = _config(tmp_path, future=False)
    (cfg / "types.json").write_text("{ not json", encoding="utf-8")
    window.set_config_dir(cfg)
    status = window.statusBar().currentMessage()
    assert status.startswith("config/types.json cannot be read")
    assert "the other edits and Save work" in status and "Fix the file" in status
    assert NEWER_HDS not in status and "after the update" not in status
    # everything that does not take a name or a choice from the types goes on
    window.store.apply("set-up", lambda d: d.add_connector("J1", "1"))
    window.store.apply("set-up", lambda d: d.add_connector("J2", "1"))
    window.store.apply("wire", lambda d: d.add_wire(("J1", "1"), ("J2", "1")))
    window.store.apply("rename", lambda d: d.rename_connector("J2", "J3"))
    assert window.add_splice() is None
    assert window.save_as(tmp_path / "h.yml") and (tmp_path / "h.yml").is_file()
    assert sorted(window.store.doc.connectors) == ["J1", "J3"]
    # the file fixed in an editor: the next Add splice reads it again and takes the team prefix
    _config(tmp_path, future=False)
    assert window.add_splice() == "SP1"
    assert window.types_problem is None


def test_a_types_json_of_a_newer_hds_says_to_try_again_after_the_update(
    window: MainWindow, tmp_path: Path
) -> None:
    window.set_config_dir(_config(tmp_path, future=True))
    status = window.statusBar().currentMessage()
    assert NEWER_HDS in status and "after the update" in status and "Fix the file" not in status
