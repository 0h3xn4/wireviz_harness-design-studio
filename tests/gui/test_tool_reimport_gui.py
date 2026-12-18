# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R67 in the Workbench: File > Import of a tool file over a harness that is there.

The change list comes first (Import / Cancel). Then the harness is open with the import as one
undo step: the new harness, the pin levels and functions of the new file, and every other HDS
key of the sidecar before (links, mates, requirement IDs, check records). Nothing is written
until the person saves. An open harness with unsaved work gets the import on top of that work."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
import yaml
from PySide6.QtWidgets import QMessageBox

from hds.gui import strings as S
from hds.gui import tool_import_gui
from hds.gui.main_window import MainWindow
from hds.tool_import import Reimport, import_tool_files

TOOL = Path(__file__).resolve().parents[1] / "fixtures" / "tool_format"
D9M, D9F, RED = "D9M [EX2; DEV-B]", "uD9F [EX1; DEV-A]", "Socket red [EX-PWR]"


@pytest.fixture
def tool(tmp_path: Path) -> Path:
    """The tool folder with the harness imported once next to it (`EXAMPLE_harness.yml`, the
    file that Save As offers) and HDS data added to its sidecar, then revision B in the tool."""
    root = tmp_path / "tool"
    shutil.copytree(TOOL, root)
    src = root / "EXAMPLE_harness.yaml"
    (result,) = import_tool_files([src], root, length_unit="m")
    assert result.ok, result.problem
    meta_file = root / "EXAMPLE_harness.meta.yaml"
    meta = yaml.safe_load(meta_file.read_text(encoding="utf-8"))
    meta["harness"] = {"implements": ["IF-1"], "reqs": ["REQ-HAR-001"]}
    meta.setdefault("connectors", {})[D9M] = {"mates_device": "DEV-B", "checked_by": "EX"}
    meta["connectors"][RED] = {"mates_device": "PSU"}
    meta_file.write_text(yaml.safe_dump(meta), encoding="utf-8")
    text = src.read_text(encoding="utf-8").replace(
        "  Socket red [EX-PWR]: {<<: *example_banana_red}\n", ""
    )
    src.write_text(text.replace("RS422, RS422, '-'", "LVDS, RS422, '-'"), encoding="utf-8")
    return root


class Asked(list[Reimport]):
    """The change lists shown; each is answered with Import unless `answer` is False."""

    answer = True


@pytest.fixture
def asked(monkeypatch: pytest.MonkeyPatch) -> Asked:
    """The change lists shown (`Asked`). Other message boxes close without a button."""
    shown = Asked()

    def ask(_window: object, plan: Reimport, _name: str) -> bool:
        shown.append(plan)
        return shown.answer

    monkeypatch.setattr(tool_import_gui, "ask_reimport", ask)
    monkeypatch.setattr(QMessageBox, "exec", lambda _box: 0)
    return shown


def _disk(folder: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in folder.iterdir() if p.is_file()}


def _import(window: MainWindow, tool: Path) -> bool:
    return tool_import_gui.import_harness(
        window, tool / "EXAMPLE_harness.yaml", [tool / "templates"], length_unit="m"
    )


def test_an_import_over_a_harness_keeps_its_hds_data_as_one_undo_step(
    window: MainWindow, tool: Path, asked: Asked
) -> None:
    before = _disk(tool)
    assert _import(window, tool)
    (plan,) = asked
    assert any(d.startswith(f"connectors.{RED} (mates_device: PSU)") for d in plan.dropped)
    assert f"pins.{D9F}.4.level: RS422 -> LVDS" in plan.replaced
    store = window.store
    target = tool / "EXAMPLE_harness.yml"
    assert store.path == target and not store.is_saved
    assert store.undo_stack.count() == 1
    assert store.undo_stack.undoText() == S.UNDO_REIMPORT_TOOL.format(
        name="EXAMPLE_harness.yaml", target=target.name
    )
    meta = store.doc.meta
    assert meta.harness.implements == ("IF-1",) and meta.harness.reqs == ("REQ-HAR-001",)
    assert meta.connector(D9M).mates_device == "DEV-B"
    assert meta.connector(D9M).checked_by == "EX"
    assert RED not in meta.connectors and RED not in store.doc.connectors
    assert meta.pin(D9F, "4").level == "LVDS"
    assert _disk(tool) == before  # nothing is written before the save
    assert window.save()
    saved: dict[str, Any] = yaml.safe_load((tool / "EXAMPLE_harness.meta.yaml").read_text("utf-8"))
    assert saved["harness"]["implements"] == ["IF-1"]
    assert saved["connectors"][D9M]["mates_device"] == "DEV-B"


def test_cancel_on_the_change_list_changes_nothing(
    window: MainWindow, tool: Path, asked: Asked
) -> None:
    asked.answer = False
    before = _disk(tool)
    assert not _import(window, tool)
    assert len(asked) == 1
    assert window.store.path is None and window.store.is_empty
    assert _disk(tool) == before
    assert window.statusBar().currentMessage() == S.REIMPORT_CANCELLED.format(
        name="EXAMPLE_harness.yaml", target="EXAMPLE_harness.yml"
    )


def test_an_open_harness_with_unsaved_work_gets_the_import_on_top(
    window: MainWindow, tool: Path, asked: Asked
) -> None:
    target = tool / "EXAMPLE_harness.yml"
    assert window.open_file(target)
    window.store.apply("label", lambda d: d.set_signal(D9M, "1", "EX_SIG"))

    def no_question() -> str:
        raise AssertionError("no question about unsaved work: nothing is lost")

    window.ask_unsaved = no_question  # type: ignore[method-assign]
    assert _import(window, tool)
    store = window.store
    assert store.path == target and store.undo_stack.count() == 2
    assert store.doc.meta.harness.implements == ("IF-1",)
    store.undo_stack.undo()  # the import goes; the work before it stays
    assert RED in store.doc.connectors and store.doc.signals(D9M)["1"] == "EX_SIG"
    window.ask_unsaved = lambda: "discard"  # type: ignore[method-assign]


def test_without_a_harness_there_the_import_opens_as_a_new_harness(
    window: MainWindow, tool: Path, asked: Asked
) -> None:
    (tool / "EXAMPLE_harness.yml").unlink()
    (tool / "EXAMPLE_harness.meta.yaml").unlink()
    assert _import(window, tool)
    assert not asked and window.store.path is None


def test_the_change_list_box_names_what_is_dropped_and_imports_by_default(
    window: MainWindow, tool: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[QMessageBox] = []

    def show(box: QMessageBox) -> int:
        if box.windowTitle() == S.REIMPORT_TITLE:
            seen.append(box)
            assert box.defaultButton().text() == S.REIMPORT_BUTTON
            assert box.icon() == QMessageBox.Icon.Warning  # something is dropped
            assert S.REIMPORT_DROPPED in box.informativeText()
            assert f"connectors.{RED}" in box.informativeText()
            assert "kept     harness.implements: [IF-1]" in box.detailedText()
            assert "EXAMPLE_harness.yml is there already" in box.text()
            box.defaultButton().click()
        return 0

    monkeypatch.setattr(QMessageBox, "exec", show)
    assert _import(window, tool)
    assert len(seen) == 1
    assert window.store.doc.meta.harness.implements == ("IF-1",)
