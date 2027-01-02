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
from hds.config import (
    ConfigError,
    empty_kind_files,
    empty_kind_lines,
    init_config,
    load_config,
    plan_edits,
)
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
    assert loaded.file("derating").source == "kinds/Bench/derating.json"
    # the note says that the kind file replaces the base file whole
    assert "kinds/Bench/derating.json is a placeholder" in out
    assert "replaces derating.json whole for harness kind Bench" in out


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


# ---- files that earlier versions wrote: named, not removed -------------------------------------
def test_placeholders_without_a_value_in_a_kind_folder_are_found(config: Path) -> None:
    kind = config / "kinds" / "Bench"
    assert empty_kind_files(config) == []
    _old_placeholders(kind)
    (kind / "derating.json").write_text(
        '{"placeholder": true, "contact_current_factor": 0.5}', encoding="utf-8"
    )
    found = [p.stem for p in empty_kind_files(config)]
    assert sorted(found) == sorted(OLD_PLACEHOLDERS)  # not derating (a value), not plan
    assert [p.stem for p in empty_kind_files(kind)] == found
    # a file that a person marked as reviewed is left alone, even without a value
    (kind / "emc.json").write_text('{"placeholder": false}', encoding="utf-8")
    assert "emc" not in [p.stem for p in empty_kind_files(config)]
    # the base placeholders are no concern here: they hide nothing
    (config / "colours.json").write_text('{"placeholder": true}', encoding="utf-8")
    assert all(p.parent == kind for p in empty_kind_files(config))


def test_config_warns_with_the_command_and_removes_nothing(
    config: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    kind = config / "kinds" / "Bench"
    _old_placeholders(kind)
    assert main(["config", str(config)]) == 0
    out = capsys.readouterr().out
    warning = [line for line in out.splitlines() if line.startswith("warning: kinds/Bench")]
    assert len(warning) == 1
    assert "emc.json, segregation.json, parts.json, naming.json and colours.json" in warning[0]
    unsets = " ".join(f"--unset {n}.placeholder" for n in OLD_PLACEHOLDERS)
    assert warning[0].endswith(f"harness-design-studio config {kind} {unsets}")
    assert len(_names(kind)) == 6  # nothing was removed
    # the command of the warning removes them, and the base files count again
    assert main(["config", str(kind), *unsets.split()]) == 0
    out = capsys.readouterr().out
    assert _names(kind) == ["plan.json"]
    assert out.count("removed ") == 5 and "warning:" not in out
    assert load_config(config, "Bench").file("emc").source == "emc.json"


def test_a_set_in_the_kind_folder_names_the_placeholders_left_there(
    config: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    kind = config / "kinds" / "Bench"
    _old_placeholders(kind)
    main(["config", str(kind), "--set", "derating.contact_current_factor", "0.5"])
    assert "warning: kinds/Bench: emc.json," in capsys.readouterr().out


def test_one_file_reads_as_one_file(config: Path) -> None:
    kind = config / "kinds" / "Bench"
    (kind / "emc.json").write_text('{"placeholder": true}', encoding="utf-8")
    (line,) = empty_kind_lines(config, "hds config")
    assert line.startswith("kinds/Bench: emc.json holds no value, and it replaces the base file")
    assert line.endswith("--unset emc.placeholder")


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
