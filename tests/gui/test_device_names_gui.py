# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R107 follow-up (R-BLD-44) in the Workbench: Save As refuses a harness name that Windows keeps
for a device (CON, AUX, NUL...) with a message that says why and offers another name, before it
makes a lock file; nothing is written and the harness stays unsaved. A device made from a board
is not offered such a name. EXAMPLE data only."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from hds.gui.device_window_base import valid_name
from hds.gui.main_window import MainWindow


def test_save_as_refuses_a_windows_device_name(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    errors: list[str] = []
    monkeypatch.setattr(window, "show_error", errors.append)
    window.store.apply("Add", lambda d: d.add_connector("J1", "1-2"))
    assert not window.save_as(tmp_path / "aux")  # .yml is added: aux.yml
    assert len(errors) == 1
    assert errors[0].startswith("Cannot save aux.yml: aux.yml cannot be used as a name.")
    assert "Windows keeps AUX for a device" in errors[0] and "aux_1.yml" in errors[0]
    assert list(tmp_path.iterdir()) == []  # no harness, no sidecar, no lock file
    assert not window.store.is_saved
    assert window.save_as(tmp_path / "aux_1")  # the name it offers is saved
    assert (tmp_path / "aux_1.yml").is_file()


def test_a_device_from_a_board_is_not_offered_a_device_name(qtbot: Any) -> None:
    assert valid_name("AUX", "EX board") == "EX_board"
    assert valid_name("NUL") == ""
    assert valid_name("EX AUX") == "EX_AUX"
