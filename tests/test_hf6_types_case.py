# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""HF6-19 (D11): a new type or model key that equals an existing one apart from case is refused,
in the core (Types window and `types add` use it) and by `types rename`; a file that holds such a
pair already still opens. EXAMPLE names only."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from hds.cli import main
from hds.vocabulary import Item, Named, Types, TypesError, item, load_types, put, rename


def test_a_model_that_differs_only_in_case_is_refused() -> None:
    types = load_types(None)
    with pytest.raises(TypesError, match="FM is there already"):
        put(types, "models", Named("fm", "fm"))
    with pytest.raises(TypesError, match="Flatsat is there already"):
        put(types, "harness_kinds", Named("FLATSAT", "FLATSAT"))  # kinds share the models' names
    with pytest.raises(TypesError, match="flight is there already"):
        put(types, "block_types", replace_key(types, "flight", "FLIGHT"))
    assert item(put(types, "models", Named("EQM-EX", "EQM-EX")), "models", "EQM-EX")


def replace_key(types: Types, key: str, new: str) -> Item:
    x = item(types, "block_types", key)
    assert x is not None
    return replace(x, key=new, shipped=False)


def test_a_rename_to_another_name_in_other_case_is_refused() -> None:
    types = put(load_types(None), "models", Named("Ex1", "Ex1"))
    with pytest.raises(TypesError, match="FM is there already"):
        rename(types, "models", "Ex1", "fm")
    assert item(rename(types, "models", "Ex1", "EX1"), "models", "EX1")  # its own case: fine
    assert item(rename(types, "models", "Ex1", "FM"), "models", "Ex1") is None  # merged


def test_types_add_refuses_it_and_an_old_pair_still_opens(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    assert main(["types", "add", "models", "fm"]) != 0
    assert "FM is there already" in capsys.readouterr().err
    assert main(["types", "add", "models", "QUX"]) == 0
    path = tmp_path / "config" / "types.json"
    path.write_text(path.read_text(encoding="utf-8").replace("QUX", "fm"), encoding="utf-8")
    keys = [m.key for m in load_types(tmp_path / "config").models]
    assert "fm" in keys and "FM" in keys
