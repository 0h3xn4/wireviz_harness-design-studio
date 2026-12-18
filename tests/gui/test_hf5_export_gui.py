# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 5, batch J1: the Export window.

- HF5-01: an export into another folder exports the harness's own file (saved first) and writes
  only the outputs there, so the rule report and the provenance equal `hds export FILE -o OUT`
  (the folder rules read the project, not a copy outside it).
- HF5-04: the window starts in the folder of the last export (`outputs_folder`, as
  `export --project` and `drc --project`), and says where the last export is when another folder
  is chosen.
- HF5-14: the state line hashes the bytes that the export reads: the file on disk for a saved
  harness, so a harness nobody changed is not called out of date."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from hds.adapter import load_harness
from hds.drc import run_drc
from hds.export import export_harness
from hds.gui import strings as S
from hds.gui.export_dialog import folder_state
from hds.gui.main_window import MainWindow
from hds.provenance import check_outputs, provenance_path, view_inputs

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"
needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")
CURRENT = S.OUTPUTS_CURRENT.split("}")[1]  # " outputs in this folder are current."


def _bench(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for name in ("bench.yml", "bench.meta.yaml"):
        shutil.copy(FIXTURES / name, folder / name)
    return folder / "bench.yml"


def _flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


def _codes(report: dict[str, object]) -> list[tuple[str, str, str]]:
    findings = report.get("findings", [])
    assert isinstance(findings, list)
    return sorted((f["severity"], f["rule"], f.get("message", "")) for f in findings)


@needs_dot
def test_an_export_into_another_folder_checks_the_project_not_a_copy(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _flatsat(tmp_path)
    yml = folder / "W101.yml"
    assert window.open_file(yml)
    dialog = window.show_export()
    out = folder / "out"
    dialog.folder.edit.setText(str(out))
    monkeypatch.setattr(dialog, "confirm", lambda *args: True)
    result = dialog.export(wait=True)
    assert result is not None and result.ok
    assert not (out / "W101.yml").exists()  # only the outputs, as `hds export FILE -o OUT`
    assert S.EXPORT_COPIED.format(name="W101.yml") not in dialog.outcome.text()
    view = load_harness(yml, None, folder / "config")
    exported = json.loads((out / "W101.drc.json").read_text(encoding="utf-8"))
    assert _codes(exported) == _codes(run_drc(view).to_dict())
    assert "no block diagram" not in (out / "W101.drc.txt").read_text(encoding="utf-8")
    # `export --project` and `drc --project` read the outputs as current at once
    assert check_outputs(provenance_path(out, "W101"), view_inputs(view)).ok


@needs_dot
def test_an_unsaved_harness_is_saved_before_an_export_into_another_folder(
    window: MainWindow, tmp_path: Path
) -> None:
    yml = _bench(tmp_path / "lead")
    assert window.open_file(yml)
    window.add_splice()
    assert not window.store.is_saved
    dialog = window.show_export()
    out = tmp_path / "out"
    dialog.folder.edit.setText(str(out))
    assert dialog.export(wait=True) is not None
    assert window.store.is_saved
    assert S.EXPORT_SAVED_FIRST.format(name="bench.yml") in dialog.outcome.text()
    view = load_harness(yml, None, None)
    assert check_outputs(provenance_path(out, "bench"), view_inputs(view)).ok


@needs_dot
def test_the_window_starts_in_the_folder_of_the_last_export(
    window: MainWindow, tmp_path: Path
) -> None:
    yml = _bench(tmp_path / "lead")
    out = tmp_path / "lead" / "out"
    export_harness(yml, out)  # as `hds export --project . -o out` did in the morning
    assert window.open_file(yml)
    dialog = window.show_export()
    assert dialog.folder.edit.text() == str(out)
    assert CURRENT in dialog.state.text()
    dialog.folder.edit.setText(str(tmp_path / "lead"))  # another folder: the window says so
    assert S.EXPORT_LAST_ELSEWHERE.format(folder="out", name="bench", n=0) in dialog.state.text()


@needs_dot
def test_a_harness_nobody_changed_is_current_in_the_window(
    window: MainWindow, tmp_path: Path
) -> None:
    yml = _bench(tmp_path / "lead")
    out = tmp_path / "out"
    export_harness(yml, out)
    assert window.open_file(yml)
    assert window.store.is_saved
    assert window.store.doc.to_yaml() != yml.read_text(encoding="utf-8")  # rewritten by the editor
    assert CURRENT in folder_state(window.store, out, window.config_dir)
    window.add_splice()  # an unsaved edit: the export would write another harness
    assert "out of date" in folder_state(window.store, out, window.config_dir)
