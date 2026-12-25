# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The tick *Takes a box connector alone* of a harness kind in the Types window (roadmap R141,
HF5-28): the column *Box connector alone* shows it for every kind, the form of a kind has the
tick with its value now, and a change writes `alone_on_box` to `config/types.json` only where it
differs from the default (true for a model, false for another kind). EXAMPLE data (the flatsat
example)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from hds.gui import strings as S
from hds.gui.types_dialog import EntryDialog, TypesDialog
from hds.vocabulary import Named, item, load_types

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    out = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, out)
    return out


def _dialog(folder: Path, qtbot: object) -> TypesDialog:
    dialog = TypesDialog(folder, folder / "config")
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    dialog.confirm = lambda _lines: True  # type: ignore[method-assign]
    dialog.section.setCurrentIndex(dialog.section.findData("harness_kinds"))
    return dialog


def _cells(dialog: TypesDialog) -> dict[str, str]:
    return {
        dialog.table.item(r, 0).text(): dialog.table.item(r, 2).text()
        for r in range(dialog.table.rowCount())
    }


def _own(folder: Path) -> dict[str, object]:
    return json.loads((folder / "config" / "types.json").read_text(encoding="utf-8"))


def test_the_form_of_a_kind_has_the_tick(qtbot: object) -> None:
    form = EntryDialog("harness_kinds", Named("Bench", "bench cable"), alone=True)
    qtbot.addWidget(form)  # type: ignore[attr-defined]
    assert form.alone.isVisibleTo(form) and form.alone.isChecked()
    assert form.alone.text() == S.TYPES_ALONE and form.alone.toolTip() == S.TYPES_ALONE_TIP
    form.alone.setChecked(False)
    got = form.entry(Named("Bench", "bench cable"))
    assert isinstance(got, Named) and got.alone_on_box is False
    other = EntryDialog("terminations", None)  # only a harness kind has it
    qtbot.addWidget(other)  # type: ignore[attr-defined]
    assert not other.alone.isVisibleTo(other)


def test_the_column_shows_it_and_an_edit_writes_it(folder: Path, qtbot: object) -> None:
    dialog = _dialog(folder, qtbot)
    assert dialog.table.horizontalHeaderItem(2).text() == S.TYPES_ALONE_COLUMN
    cells = _cells(dialog)
    assert cells["FM"] == S.YES and cells["Flatsat"] == S.YES
    assert cells["Bench"] == S.YES  # the flatsat ticks it
    assert cells["TVAC"] == S.NO
    dialog.select("Bench")
    old = item(dialog.types, "harness_kinds", "Bench")
    assert isinstance(old, Named)
    from dataclasses import replace

    dialog.ask_entry = lambda _e: replace(old, alone_on_box=False)  # type: ignore[method-assign]
    assert dialog.edit()  # the default of a kind that is no model: the key goes
    assert not load_types(folder / "config").alone_on_box("Bench")
    assert _own(folder)["harness_kinds"]["Bench"] == {"name": "EGSE bench cable"}  # type: ignore[index]
    assert _cells(dialog)["Bench"] == S.NO
    dialog.ask_entry = lambda _e: replace(old, alone_on_box=True)  # type: ignore[method-assign]
    assert dialog.edit()
    assert _own(folder)["harness_kinds"]["Bench"] == {  # type: ignore[index]
        "name": "EGSE bench cable",
        "alone_on_box": True,
    }
    assert _cells(dialog)["Bench"] == S.YES


def test_a_model_kind_without_its_own_entry_is_written_on_the_model(
    folder: Path, qtbot: object
) -> None:
    """EM has a shipped kind entry; a team model PFM has none: unticking it gives it one."""
    config = folder / "config" / "types.json"
    data = _own(folder)
    data["models"]["PFM"] = {}  # type: ignore[index]
    config.write_text(json.dumps(data), encoding="utf-8")
    dialog = _dialog(folder, qtbot)
    assert _cells(dialog)["PFM"] == S.YES
    dialog.select("PFM")
    pfm = next(k for k in dialog.types.harness_kinds if k.key == "PFM")
    from dataclasses import replace

    dialog.ask_entry = lambda _e: replace(pfm, alone_on_box=False)  # type: ignore[method-assign]
    assert dialog.edit()
    assert _own(folder)["models"]["PFM"] == {}  # type: ignore[index]
    assert _own(folder)["harness_kinds"]["PFM"] == {  # type: ignore[index]
        "name": "PFM harness",
        "alone_on_box": False,
    }
    assert _cells(dialog)["PFM"] == S.NO


def test_a_new_kind_can_be_ticked_when_added(folder: Path, qtbot: object) -> None:
    dialog = _dialog(folder, qtbot)
    dialog.ask_entry = lambda _e: Named("Rig", "test rig", alone_on_box=True)  # type: ignore[method-assign]
    assert dialog.add()
    assert _own(folder)["harness_kinds"]["Rig"] == {  # type: ignore[index]
        "name": "test rig",
        "alone_on_box": True,
    }
