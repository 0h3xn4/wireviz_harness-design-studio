# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Config folder safety after the 6.45.0 check (audit verify-6.45, batch F1).

V645-R-01: the folder `kinds` itself, or a folder inside a kind folder, was written by
`config --set` and the Config window, and the config of every harness stopped loading (the rest
of REC-01). V645-R-06: a project that already holds a wrong kind folder took new values without
a word (none of them was read), and the loader named no way out."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hds.cli import main
from hds.config import (
    ConfigError,
    kind_folder_problem,
    kinds_folder_problem,
    load_config,
    plan_edits,
)


def _config(tmp_path: Path) -> Path:
    config = tmp_path / "proj" / "config"
    config.mkdir(parents=True)
    (config / "plan.json").write_text(json.dumps({"placeholder": True}), encoding="utf-8")
    return config


def _files(folder: Path) -> list[str]:
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*"))


# ---- V645-R-01 ------------------------------------------------------------------------------
def test_the_folder_kinds_itself_is_refused(tmp_path: Path) -> None:
    config = _config(tmp_path)
    before = _files(config)
    with pytest.raises(ConfigError, match="holds only the folders of the harness kinds"):
        plan_edits(config / "kinds", [("plan.cover_title", "X")])
    assert _files(config) == before
    load_config(config)  # was: "kinds/plan.json: not a kind folder" for every harness


def test_a_folder_inside_a_kind_folder_is_refused(tmp_path: Path) -> None:
    config = _config(tmp_path)
    (config / "kinds" / "Flatsat").mkdir(parents=True)
    for inside in ("extra", "a/b"):
        folder = config / "kinds" / "Flatsat" / inside
        assert "a folder inside the kind folder kinds/Flatsat" in kind_folder_problem(folder)
        with pytest.raises(ConfigError, match="inside the kind folder"):
            plan_edits(folder, [("plan.cover_title", "X")])
    assert _files(config) == ["kinds", "kinds/Flatsat", "plan.json"]
    load_config(config, "Flatsat")  # was: "kinds/Flatsat/extra: not a config file of a kind"


def test_a_kind_folder_and_the_config_folder_may_still_be_written(tmp_path: Path) -> None:
    config = _config(tmp_path)
    assert kinds_folder_problem(config) == ""
    assert kinds_folder_problem(config / "kinds" / "Flatsat") == ""
    plan_edits(config / "kinds" / "Flatsat", [("plan.cover_title", "FLATSAT")]).write()
    plan_edits(config, [("plan.cover_title", "ALL")]).write()
    # the kind file counts once a person reviewed it (6.48.0: a placeholder is not used)
    plan_edits(config / "kinds" / "Flatsat", [("plan.placeholder", "false")]).write()
    assert load_config(config, "Flatsat").file("plan").data["cover_title"] == "FLATSAT"


def test_a_project_below_a_folder_named_kinds_is_no_kind_folder(tmp_path: Path) -> None:
    """A project kept in a folder that happens to be named `kinds`: its config stays writable
    (only a folder inside a kind folder of a config folder is refused)."""
    config = tmp_path / "kinds" / "projA" / "config"
    config.mkdir(parents=True)
    assert kinds_folder_problem(config) == ""
    plan_edits(config, [("plan.cover_title", "X")]).write()


def test_config_set_refuses_the_folder_kinds_and_a_folder_in_a_kind_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = _config(tmp_path)
    before = _files(config)
    assert main(["config", str(config / "kinds"), "--set", "plan.cover_title", "X"]) != 0
    assert "holds only the folders of the harness kinds" in capsys.readouterr().err
    extra = config / "kinds" / "Flatsat" / "extra"
    assert main(["config", str(extra), "--set", "plan.cover_title", "X"]) != 0
    assert "inside the kind folder" in capsys.readouterr().err
    assert _files(config) == before  # was: 7 files in config/kinds, or 6 in kinds/Flatsat/extra
    load_config(config)


# ---- V645-R-06 ------------------------------------------------------------------------------
def test_a_value_for_a_config_that_cannot_be_read_is_refused_with_the_reason(
    tmp_path: Path,
) -> None:
    config = _config(tmp_path)
    (config / "kinds" / "Bench").mkdir(parents=True)  # as 6.43.1 made it (REC-01)
    before = (config / "plan.json").read_bytes()
    for folder in (config, config / "kinds" / "Flatsat"):
        with pytest.raises(ConfigError) as exc:
            plan_edits(folder, [("plan.cover_title", "X")])
        text = str(exc.value)
        assert "Nothing was written" in text and "kinds/Bench: not a kind folder" in text
    assert (config / "plan.json").read_bytes() == before  # was: written, and never read
    assert not (config / "kinds" / "Flatsat").exists()


def test_the_loader_names_the_way_out_of_a_wrong_kind_folder(tmp_path: Path) -> None:
    config = _config(tmp_path)
    bench = config / "kinds" / "Bench"
    bench.mkdir(parents=True)
    with pytest.raises(ConfigError) as exc:
        load_config(config)
    assert "Design > Types of the project" in str(exc.value)
    assert f"rename {bench} to .Bench" in str(exc.value)
    bench.rename(bench.with_name(".Bench"))  # the way out that the message names
    load_config(config)
    extra = config / "kinds" / "Flatsat" / "notes.txt"
    extra.parent.mkdir()
    extra.write_text("x", encoding="utf-8")
    with pytest.raises(ConfigError, match=r"to \.notes\.txt"):
        load_config(config)
