# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A change to one setting of a kind folder writes that one setting (documentation pass of
6.47.0): `config config/kinds/Bench --set derating.contact_current_factor 0.5` also wrote
placeholder files for emc, segregation, parts, naming and colours into the kind folder. Each
replaced the reviewed base file for every Bench harness, and the rules of flatsat W201 went from
8 to 30 not checked. Files that earlier versions wrote so are named, with the command that
removes them; nothing of the person's is removed without that command. Also the refusal of an
unknown kind names a command that exists, and the carried-over results line has no brackets
inside the brackets of `wrote ... (...)`."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from hds.cli import main
from hds.config import ConfigError, init_config, load_config, plan_edits
from hds.export import plan_carried_note

FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"
OLD_PLACEHOLDERS = ("emc", "segregation", "parts", "naming", "colours")


@pytest.fixture
def config(tmp_path: Path) -> Path:
    """The config folder of a copy of flatsat (reviewed base files, the kind Bench with its own
    plan.json)."""
    shutil.copytree(FLATSAT / "config", tmp_path / "config")
    return tmp_path / "config"


def _names(folder: Path) -> list[str]:
    return sorted(p.name for p in folder.iterdir())


def _old_placeholders(kind: Path) -> None:
    """What `config kinds/Bench --set ...` of 6.44.0 to 6.46.0 left next to the file it set."""
    for name in OLD_PLACEHOLDERS:
        (kind / f"{name}.json").write_text('{\n  "placeholder": true\n}\n', encoding="utf-8")


# ---- one setting writes one setting -----------------------------------------------------------
def test_set_in_a_kind_folder_writes_only_the_file_of_the_key(
    config: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    kind = config / "kinds" / "Bench"
    args = ["config", str(kind), "--set", "derating.contact_current_factor", "0.5"]
    assert main(args) == 0
    out = capsys.readouterr().out
    # before the fix: emc, segregation, parts, naming and colours were written too
    assert _names(kind) == ["derating.json", "plan.json"]
    assert out.count("wrote ") == 1
    loaded = load_config(config, "Bench")
    for name in OLD_PLACEHOLDERS:  # the reviewed base files still count for Bench
        assert loaded.file(name).source == f"{name}.json"
    # a kind file that is a placeholder is not used (6.48.0): the base file counts
    assert loaded.file("derating").source == "derating.json"
    assert loaded.file("derating").unused is not None
    # the note says that the base file counts until the kind file is reviewed (6.48.0)
    assert "kinds/Bench/derating.json is a placeholder" in out
    assert "Until then the harnesses of kind Bench use derating.json" in out


def test_init_config_writes_no_placeholder_into_a_kind_folder(config: Path) -> None:
    kind = config / "kinds" / "Bench"
    assert init_config(kind) == []
    assert _names(kind) == ["plan.json"]
    assert init_config(config / "kinds" / "Flatsat") == []
    assert not (config / "kinds" / "Flatsat").exists()


def test_config_of_a_kind_folder_alone_writes_nothing(
    config: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    kind = config / "kinds" / "Bench"
    assert main(["config", str(kind)]) == 0
    assert _names(kind) == ["plan.json"]
    assert "nothing to write" in capsys.readouterr().out


def test_the_base_folder_still_gets_its_placeholder_files(tmp_path: Path) -> None:
    config = tmp_path / "config"
    assert main(["config", str(config), "--set", "derating.contact_current_factor", "0.5"]) == 0
    assert "emc.json" in _names(config) and "derating.json" in _names(config)


def test_an_unset_that_removes_the_kind_file_says_so_and_no_placeholder_line(
    config: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    kind = config / "kinds" / "Bench"
    main(["config", str(kind), "--set", "derating.contact_current_factor", "0.5"])
    capsys.readouterr()
    assert main(["config", str(kind), "--unset", "derating.contact_current_factor"]) == 0
    out = capsys.readouterr().out
    assert f"removed {kind / 'derating.json'}" in out
    assert "is a placeholder" not in out  # was printed about the file just removed
    assert _names(kind) == ["plan.json"]


# ---- files that earlier versions wrote: harmless from 6.48.0 ------------------------------------
def test_placeholders_that_earlier_versions_wrote_no_longer_hide_the_base(config: Path) -> None:
    """6.47.0 named these files (they hid the base files); from 6.48.0 a kind file that is a
    placeholder is not used, so they change nothing, and `config` keeps them as they are."""
    kind = config / "kinds" / "Bench"
    _old_placeholders(kind)
    loaded = load_config(config, "Bench")
    for name in OLD_PLACEHOLDERS:
        assert loaded.file(name).source == f"{name}.json" and loaded.file(name).usable
        assert loaded.file(name).unused is not None
    assert main(["config", str(config)]) == 0
    assert len(_names(kind)) == 6


# ---- the refusal of an unknown kind names a real command --------------------------------------
def test_the_refusal_of_an_unknown_kind_names_the_types_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = tmp_path / "config"
    config.mkdir()
    with pytest.raises(ConfigError) as refused:
        plan_edits(config / "kinds" / "Bench", [("plan.cover_title", "X")])
    assert "types add-kind" not in str(refused.value)
    assert "types add harness_kinds Bench" in str(refused.value)
    # the command it names makes the kind, and the edit then goes through
    assert main(["types", "add", "harness_kinds", "Bench", "--config", str(config)]) == 0
    plan_edits(config / "kinds" / "Bench", [("plan.cover_title", "X")]).write()
    assert json.loads((config / "kinds" / "Bench" / "plan.json").read_text())["cover_title"]


# ---- the carried-over results line ------------------------------------------------------------
def test_the_carried_results_line_has_no_brackets_of_its_own() -> None:
    note = plan_carried_note(3, old="Harness Design Studio 6.43.1")
    assert "(" not in note and ")" not in note
    assert note.startswith("plan rewritten by Harness Design Studio ")
    assert note.endswith(
        "; the filled plan was written by Harness Design Studio 6.43.1; "
        "3 written results carried over"
    )
    assert "(" not in plan_carried_note(1, 2, old="WireViz 0.4.0")
