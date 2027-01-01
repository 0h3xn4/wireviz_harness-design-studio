"""The goals of the team (decision D7 of the harness proposer): the ranked goals of Propose
harnesses saved in `config/proposal.json`, so that a team ranks once and everyone starts from
the same list. A folder without the file works as before.

The devices and connectors are EXAMPLE data (the flatsat example), not a real design."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from hds import standards as st
from hds.cli import main
from hds.proposal import (
    TEAM_GOALS_FILE,
    TeamGoals,
    check_team_goals,
    read_team_goals,
    write_team_goals,
)

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def plan(tmp_path: Path) -> Path:
    """The flatsat block diagram, config (with the team's goals) and library, no harness."""
    folder = tmp_path / "flatsat"
    folder.mkdir()
    shutil.copy(FLATSAT / "system.blocks.yaml", folder)
    shutil.copytree(FLATSAT / "config", folder / "config")
    shutil.copytree(FLATSAT / "library", folder / "library")
    return folder


def test_the_flatsat_team_ranks_apart_one_type_plugs_fewest() -> None:
    team = read_team_goals(FLATSAT / "config")
    assert team is not None
    assert (team.goals, team.max_plugs) == (("apart", "one-type", "plugs", "fewest"), 4)
    assert dict(team.sources).keys() == {"goals", "max_plugs"}  # REC-22: the example holds them
    assert read_team_goals(None) is None


def test_the_file_is_strict(tmp_path: Path) -> None:
    for raw, message in (
        ([], "give an object"),
        ({"goals": ["fewest"], "weights": 1}, "unknown key 'weights'"),
        ({"goals": "fewest"}, "goals: give a list"),
        ({"goals": ["shortest"]}, r"goals\[0\]: give one of fewest, apart"),
        ({"goals": ["fewest", "fewest"]}, r"goals\[1\]: the goal fewest is in the list twice"),
        ({"goals": ["plugs"]}, "the goal plugs needs max_plugs"),
        ({"goals": [], "max_plugs": 0}, "max_plugs: give a whole number"),
        ({"goals": [], "max_plugs": True}, "max_plugs: give a whole number"),
    ):
        with pytest.raises(ValueError, match=message):
            check_team_goals(raw)
    (tmp_path / TEAM_GOALS_FILE).write_text('{"goals": [], "goals": []}', encoding="utf-8")
    with pytest.raises(ValueError, match="config/proposal.json: cannot be read: .*twice"):
        read_team_goals(tmp_path)


def test_write_and_read_again(tmp_path: Path) -> None:
    config = tmp_path / "config"
    path = write_team_goals(config, TeamGoals(("apart", "fewest")))
    assert json.loads(path.read_text(encoding="utf-8")) == {"goals": ["apart", "fewest"]}
    assert read_team_goals(config) == TeamGoals(("apart", "fewest"))
    with pytest.raises(ValueError, match="max_plugs"):
        write_team_goals(config, TeamGoals(("plugs",)))
    assert read_team_goals(config) == TeamGoals(("apart", "fewest"))  # unchanged


def test_blocks_propose_starts_from_the_team_goals(
    plan: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = ["blocks", "propose", str(plan), "--model", "Flatsat"]
    assert main([*args, "--port", "IF-6:PCDU=J5", "--port", "IF-7:PCDU=J6"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("The goals of config/proposal.json (the team's order)")
    assert "Power and signals apart first, then one link type per harness" in out
    assert "Score: 7 harnesses" in out  # W101 to W107 of the flatsat
    assert main([*args, "--goals", ""]) == 0  # none: one harness per link, as without the file
    out = capsys.readouterr().out
    assert "The goals of config/proposal.json" not in out and "Score: 8 harnesses" in out


def test_blocks_propose_saves_the_team_goals(
    plan: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (plan / "config" / TEAM_GOALS_FILE).unlink()
    args = ["blocks", "propose", str(plan), "--model", "Flatsat"]
    assert main([*args, "--goals", "fewest,apart", "--save-goals"]) == 0
    assert "wrote " in capsys.readouterr().out
    assert read_team_goals(plan / "config") == TeamGoals(("fewest", "apart"))
    (plan / "config" / TEAM_GOALS_FILE).write_text('{"goals": ["best"]}', encoding="utf-8")
    assert main(args) == 1
    assert "config/proposal.json: goals[0]: give one of" in capsys.readouterr().err


def test_a_team_standard_takes_the_goals_along() -> None:
    files = [p.as_posix() for p in st.team_files(FLATSAT / "config")]
    assert TEAM_GOALS_FILE in files
