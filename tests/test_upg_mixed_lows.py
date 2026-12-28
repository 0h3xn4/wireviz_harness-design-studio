# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Mixed versions in one team, the low findings of the R240 audit (R242): the first write of a
key that older seats refuse says so (UPG-11), an unreadable library device is not called unknown
(UPG-12), outputs of a newer version are not to be exported over (UPG-14), and INSTALL.txt says
how to update from the .zip (UPG-15)."""

from __future__ import annotations

import importlib
import shutil
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from hds import types_edit
from hds.blocks import DeviceNames, Diagram, blocks_path, load_blocks
from hds.cli import main
from hds.newer_files import OLDER_CATEGORY, OLDER_GOALS, is_newer, version_numbers
from hds.provenance import OutputCheck
from hds.vocabulary import load_types, with_category

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    folder.mkdir()
    shutil.copy(FLATSAT / "system.blocks.yaml", folder)
    shutil.copytree(FLATSAT / "config", folder / "config")
    shutil.copytree(FLATSAT / "library", folder / "library")
    return folder


def _no_categories(config: Path) -> None:
    types = load_types(config)
    for t in types.interface_types:
        if t.category:
            types = with_category(types, t.key, None)
    types_edit.apply(types_edit.plan_change(config, types))


# ---- UPG-11 -------------------------------------------------------------------------------------
def test_the_first_category_says_that_older_seats_cannot_open_the_project(flatsat: Path) -> None:
    config = flatsat / "config"
    _no_categories(config)
    types = load_types(config)
    key = types.interface_types[0].key
    first = types_edit.plan_change(config, with_category(types, key, "power"))
    assert OLDER_CATEGORY in first.lines
    types_edit.apply(first)
    other = load_types(config).interface_types[1].key
    second = types_edit.plan_change(config, with_category(load_types(config), other, "signal"))
    assert OLDER_CATEGORY not in second.lines  # said once, at the first


def test_the_first_save_of_the_team_goals_says_older_seats_do_not_read_them(
    flatsat: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (flatsat / "config" / "proposal.json").unlink()
    args = ["blocks", "propose", str(flatsat), "--model", "Flatsat", "--goals", "fewest"]
    assert main([*args, "--save-goals"]) == 0
    assert OLDER_GOALS in capsys.readouterr().out
    assert main([*args, "--save-goals"]) == 0
    assert OLDER_GOALS not in capsys.readouterr().out  # a replace: the file was there


# ---- UPG-12 -------------------------------------------------------------------------------------
def test_an_unreadable_library_device_is_named_as_such(flatsat: Path) -> None:
    diagram = load_blocks(blocks_path(flatsat))
    block = next(b for b in diagram.blocks if b.library)
    why = f"{block.library}.meta.yaml, line 5, column 5: give a text, not a list."
    names = DeviceNames(["OTHER"], {block.library: why})
    found = [p for p in diagram.check(names) if p.target == block.name]
    assert found and found[0].code == "unknown-device"
    assert "cannot be read" in found[0].text() and why in found[0].text()
    assert "names no device" not in found[0].text()
    plain = [p for p in diagram.check(["OTHER"]) if p.target == block.name]
    assert "names no device" in plain[0].text()  # a device that is not there at all


def test_blocks_check_names_the_unreadable_device_file(
    flatsat: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    diagram: Diagram = load_blocks(blocks_path(flatsat))
    device = next(b.library for b in diagram.blocks if b.library)
    meta = flatsat / "library" / f"{device}.meta.yaml"
    meta.write_text(meta.read_text(encoding="utf-8") + "future_key: 1\n", encoding="utf-8")
    main(["blocks", "check", str(flatsat)])
    out = capsys.readouterr()
    text = out.out + out.err
    assert "cannot be read" in text and "names no device" not in text, text


# ---- UPG-14 -------------------------------------------------------------------------------------
def test_versions_compare_by_their_numbers() -> None:
    assert version_numbers("6.42.0rc1") == (6, 42, 0)
    assert is_newer("6.42.0", "6.41.10") and not is_newer("6.41.1", "6.41.1")
    assert not is_newer("6.9.0", "6.41.0") and not is_newer(None, "6.41.0")


def test_outputs_of_a_newer_version_are_not_to_be_exported_over() -> None:
    reason = "made by Harness Design Studio 6.99.0 with WireViz 0.4.1; this is ..."
    check = replace(OutputCheck(reasons=[reason], stale=["a.svg"]), newer="6.99.0")
    last = check.lines()[-1]
    assert "made by a newer version (6.99.0)" in last and "Export again" not in last
    older = OutputCheck(reasons=[reason], stale=["a.svg"])
    assert older.lines()[-1].endswith("Export again.")


# ---- UPG-15 -------------------------------------------------------------------------------------
def test_install_txt_says_how_to_update_from_the_zip() -> None:
    sys.path.insert(0, str(ROOT / "tools"))
    try:
        bi = importlib.import_module("build_installer")
    finally:
        sys.path.remove(str(ROOT / "tools"))
    text = bi.install_text("6.42.0", windows=True)
    assert "From the .zip: unpack the new .zip, point your PATH entry at its bin\\ folder" in text
    assert "delete the old folder" in text
