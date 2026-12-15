# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Team standards (`hds.standards`, command `standard`): the config folder of a project saved
under a name, listed, and applied to another config folder; files that the project changed stay
unless the person replaces them."""

from __future__ import annotations

import datetime
import json
import shutil
from pathlib import Path

import pytest

from hds import standards as st
from hds.cli import main
from hds.config import load_config
from hds.vocabulary import load_types

EXAMPLE = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "project" / "config"
DAY = datetime.date(2026, 12, 15)
TYPES = {"terminations": {"IDC": {"crimped": False}}, "models": {"PFM": {}}}


@pytest.fixture
def config(tmp_path: Path) -> Path:
    """The config folder of the example project, with types, a kind folder, an inner library
    and the requirements of the project."""
    out = tmp_path / "project" / "config"
    shutil.copytree(EXAMPLE, out)
    (out / "types.json").write_text(json.dumps(TYPES), encoding="utf-8")
    (out / "kinds" / "PFM").mkdir(parents=True)
    (out / "kinds" / "PFM" / "derating.json").write_text('{"placeholder": true}\n')
    (out / "library").mkdir()
    (out / "library" / "CONN-EX.yml").write_text("type: D-sub\n", encoding="utf-8")
    (out / "library" / "CONN-EX.yml.bak").write_text("old\n", encoding="utf-8")
    (out / "library.json").write_text('{"folder": "library"}\n', encoding="utf-8")
    assert (out / "requirements.csv").is_file()
    return out


def test_a_standard_holds_the_team_files_and_not_the_requirements(
    config: Path, tmp_path: Path
) -> None:
    files = [p.as_posix() for p in st.team_files(config)]
    assert "requirements.csv" not in files and "library/CONN-EX.yml.bak" not in files
    assert {"types.json", "library.json", "kinds/PFM/derating.json", "library/CONN-EX.yml"} <= set(
        files
    )
    std = tmp_path / "standards"
    plan = st.save_plan(config, std, "ACME flight", version="2", description="flight", today=DAY)
    st.apply(plan)
    saved = std / "ACME flight"
    assert json.loads((saved / st.STANDARD_FILE).read_text(encoding="utf-8")) == {
        "format": 1,
        "name": "ACME flight",
        "version": "2",
        "description": "flight",
        "saved_on": "2026-12-15",
        "saved_with": st.__version__,
    }
    for rel in files:
        assert (saved / rel).read_bytes() == (config / rel).read_bytes()
    assert not (saved / "requirements.csv").exists()
    assert [s.name for s in st.standards(std)] == ["ACME flight"]


def test_a_standard_of_the_same_name_is_replaced_only_when_asked(
    config: Path, tmp_path: Path
) -> None:
    std = tmp_path / "standards"
    st.apply(st.save_plan(config, std, "Team", today=DAY))
    with pytest.raises(st.StandardsError, match="There is a standard Team already"):
        st.save_plan(config, std, "Team")
    (config / "kinds" / "PFM" / "derating.json").unlink()
    st.apply(st.save_plan(config, std, "Team", version="3", replace=True))
    assert not (std / "Team" / "kinds" / "PFM" / "derating.json").exists()  # a clean copy
    assert st.find(std, "Team").version == "3"
    assert not [p for p in std.iterdir() if p.name.startswith(".old-")]


def test_a_broken_config_is_not_saved(config: Path, tmp_path: Path) -> None:
    (config / "types.json").write_text('{"terminations": {"IDC": {"crimped": "no"}}}')
    with pytest.raises(st.StandardsError, match="not passed on.*crimped"):
        st.save_plan(config, tmp_path / "standards", "Team")


def test_applying_a_standard_starts_a_new_project(config: Path, tmp_path: Path) -> None:
    std = tmp_path / "standards"
    st.apply(st.save_plan(config, std, "Team", version="2", today=DAY))
    new = tmp_path / "new" / "config"
    plan = st.apply_plan(std, "Team", new, today=DAY)
    assert "types.json: new" in plan.lines and not plan.kept
    st.apply(plan, check=new)
    assert load_types(new).crimped("IDC") is False
    assert load_config(new, "PFM").kind == "PFM"
    record = st.applied(new)
    assert record is not None and record["name"] == "Team" and record["version"] == "2"
    assert set(record["files"]) == {p.as_posix() for p in st.team_files(std / "Team")}
    assert st.apply_plan(std, "Team", new).empty  # nothing new the second time


def test_a_file_the_project_changed_stays_unless_replaced(config: Path, tmp_path: Path) -> None:
    std = tmp_path / "standards"
    st.apply(st.save_plan(config, std, "Team"))
    new = tmp_path / "new" / "config"
    st.apply(st.apply_plan(std, "Team", new), check=new)
    own = '{"placeholder": true}\n'
    (new / "emc.json").write_text(own, encoding="utf-8")
    plan = st.apply_plan(std, "Team", new)
    assert plan.kept == ["emc.json"]
    assert "emc.json: kept (changed in this project since the standard was applied" in plan.lines[0]
    st.apply(plan, check=new)
    assert (new / "emc.json").read_text(encoding="utf-8") == own
    plan = st.apply_plan(std, "Team", new, replace=True)
    assert plan.lines[0].startswith("emc.json: replaced")
    st.apply(plan, check=new)
    assert (new / "emc.json").read_bytes() == (config / "emc.json").read_bytes()
    assert (new / "emc.json.bak").read_text(encoding="utf-8") == own


def test_an_unknown_standard_names_the_ones_there_are(config: Path, tmp_path: Path) -> None:
    std = tmp_path / "standards"
    with pytest.raises(st.StandardsError, match="it has none yet"):
        st.apply_plan(std, "Team", config)
    st.apply(st.save_plan(config, std, "Team"))
    with pytest.raises(st.StandardsError, match="the standards are Team"):
        st.apply_plan(std, "Other", config)
    with pytest.raises(st.StandardsError, match="name of the standard"):
        st.save_plan(config, std, "a/b")


def test_the_standards_folder_comes_from_the_environment(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv(st.ENV, str(tmp_path / "shared"))
    assert st.default_folder() == tmp_path / "shared"
    monkeypatch.delenv(st.ENV)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "xdg"))
    assert st.default_folder() == tmp_path / "xdg" / "harness-design-studio" / "standards"


def test_the_command_saves_lists_and_applies(
    config: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    std = str(tmp_path / "standards")
    new = tmp_path / "new" / "config"
    args = ["--standards", std]
    assert main(["standard", "save", "Team", "--config", str(config), "--version", "2", *args]) == 0
    assert main(["standard", "save", "Team", "--config", str(config), *args]) == 1
    capsys.readouterr()
    assert main(["standard", "list", *args]) == 0
    assert "  Team (version 2), saved " in capsys.readouterr().out
    assert main(["standard", "list", "--json", *args]) == 0
    assert json.loads(capsys.readouterr().out)["standards"][0]["name"] == "Team"
    assert main(["standard", "apply", "Team", "--config", str(new), "--dry-run", *args]) == 0
    assert not new.exists()
    assert main(["standard", "apply", "Team", "--config", str(new), *args]) == 0
    assert (new / "types.json").is_file() and (new / st.STANDARD_FILE).is_file()
    assert main(["standard", "apply", "Team", "--config", str(new), *args]) == 0
    assert "nothing to change" in capsys.readouterr().out
