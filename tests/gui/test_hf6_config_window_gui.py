# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""HF6-13 (D9): the Config window says when a profile made a reviewed file a placeholder."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from hds.gui import strings as S
from hds.gui.config_dialog import ConfigDialog


def _dialog(qtbot: Any, folder: Path, monkeypatch: pytest.MonkeyPatch) -> ConfigDialog:
    d = ConfigDialog(folder)
    qtbot.addWidget(d)
    d.present()
    monkeypatch.setattr(d, "confirm", lambda title, text, go: True)
    d.profile.setCurrentText("mil-dtl-83513")
    return d


def test_the_window_names_a_reviewed_file_made_a_placeholder(
    qtbot: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "parts.json").write_text(
        json.dumps({"placeholder": False, "parts": {"EX-PART-1": {"approved": True}}}),
        encoding="utf-8",
    )
    d = _dialog(qtbot, tmp_path, monkeypatch)
    assert tmp_path / "parts.json" in d.write_profile()
    assert S.PROFILE_UNREVIEWED.format(files="parts.json") in d.outcome.text()


def test_no_note_when_nothing_was_reviewed(
    qtbot: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    d = _dialog(qtbot, tmp_path, monkeypatch)
    assert d.write_profile()
    assert "placeholder again" not in d.outcome.text()
