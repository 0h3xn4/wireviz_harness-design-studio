# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The second first-time walk of Propose harnesses (roadmap R233, findings PRW-14 to PRW-24):
a category that config/segregation.json does not keep apart, a link type without a category,
the links of a shared box connector, the team file on the command line, `types` and `library
list`.

The devices and connectors are EXAMPLE data (the flatsat example), not a real design."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from hds import schema
from hds.blocks import blocks_path, load_blocks, project_types
from hds.cli import main
from hds.connection_list import load_views
from hds.proposal import (
    GOALS,
    Proposal,
    Settings,
    category_note,
    kept_categories,
    propose_for,
    read_facts,
    read_team_goals,
)

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
PCDU_PORTS = {("IF-6", "PCDU"): "J5", ("IF-7", "PCDU"): "J6"}


@pytest.fixture
def plan(tmp_path: Path) -> Path:
    """The flatsat block diagram, config (with the team's goals) and library, no harness."""
    folder = tmp_path / "flatsat"
    folder.mkdir()
    shutil.copy(FLATSAT / "system.blocks.yaml", folder)
    shutil.copytree(FLATSAT / "config", folder / "config")
    shutil.copytree(FLATSAT / "library", folder / "library")
    return folder


def _propose(folder: Path, **kw: object) -> Proposal:
    d = load_blocks(blocks_path(folder), project_types(folder / "config"))
    views = load_views(folder) if any(folder.glob("*.yml")) else []
    settings = Settings(**{"model": "Flatsat", "ports": PCDU_PORTS, **kw})  # type: ignore[arg-type]
    return propose_for(d, read_facts(folder, d, views), settings)


def _category(folder: Path, key: str, old: str, new: str | None) -> None:
    """Set the category of the interface type `key` in `folder/config/types.json`."""
    path = folder / "config" / "types.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["interface_types"][key]["category"] == old
    if new is None:
        del data["interface_types"][key]["category"]
    else:
        data["interface_types"][key]["category"] = new
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


# ---- PRW-14: a category that config/segregation.json does not keep apart ----
def test_a_category_that_the_file_does_not_keep_apart_is_named_not_met(plan: Path) -> None:
    _category(plan, "can", "signal", "sgnal")  # a typo
    p = _propose(plan, goals=("apart", "fewest"))
    apart = next(r for r in p.results if r.goal == "apart")
    assert apart.text.startswith("Power and signals apart: met as far as known (not judged: ")
    assert "IF-6 (can): category sgnal is not in config/segregation.json" in apart.text
    note = next(n for n in p.notes if "sgnal" in n)
    assert "The category sgnal of the link type can (IF-6, IF-7" in note
    assert "types category can" in note


def test_the_category_note_of_a_type(plan: Path, tmp_path: Path) -> None:
    config = plan / "config"
    assert kept_categories(config) == (("power", "signal"), "")
    assert category_note(config, "signal") == ""
    assert category_note(config, "Power") == ""  # case is ignored, as the proposal does
    assert category_note(config, "") == ""
    assert "sgnal is not a category that config/segregation.json keeps apart (power, signal)" in (
        category_note(config, "sgnal")
    )
    bare = tmp_path / "bare"
    bare.mkdir()
    assert kept_categories(bare)[0] is None
    assert category_note(bare, "power").startswith("No category is kept apart yet (")


def test_types_category_warns_about_a_category_that_is_not_kept_apart(
    plan: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["types", "category", "debug", "sgnal", str(plan)]) == 0
    err = capsys.readouterr().err
    assert "types category: warning: sgnal is not a category that config/segregation.json" in err
    assert main(["types", "category", "debug", "signal", str(plan)]) == 0
    assert "warning" not in capsys.readouterr().err


# ---- PRW-18: a link type without a category and a box connector not known ----
def test_a_link_without_category_or_known_connector_is_named(plan: Path) -> None:
    _category(plan, "can", "signal", None)
    shutil.rmtree(plan / "library")  # planned before any library device exists (D5)
    p = _propose(plan, goals=("apart", "fewest"), ports={})
    apart = next(r for r in p.results if r.goal == "apart")
    assert "IF-6 (can): no category, and a box connector to choose or to fill in" in apart.text
    note = next(n for n in p.notes if n.startswith("Power and signals apart cannot judge"))
    assert "can (IF-6, IF-7" in note and "types category TYPE power or signal" in note


# ---- PRW-23: the links of a shared box connector ----
def test_a_connector_named_for_several_links_names_them_all(plan: Path) -> None:
    p = _propose(plan, goals=(), ports={})
    ask = next(a for a in p.asks if a.link == "IF-6" and a.block == "PCDU")
    assert ask.choice_text("J2") == "J2: 28 V power OBC, 28 V power TRX (named for IF-1, IF-2)"


def test_library_list_shows_and_finds_the_interface_names(
    capsys: pytest.CaptureFixture[str],
) -> None:
    library = str(FLATSAT / "library")
    assert main(["library", "list", "--dir", library, "power TRX"]) == 0
    out = capsys.readouterr().out
    assert "interface 28 V power OBC, 28 V power TRX" in out
    assert "no entry matches" not in out


# ---- PRW-22 and PRW-24: types list and the first types.json ----
def test_types_list_says_which_shipped_types_the_project_changed(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["types", "list", str(FLATSAT)]) == 0
    lines = capsys.readouterr().out.splitlines()
    data = next(x for x in lines if x.startswith("  data: "))
    assert data.endswith("category signal (shipped, changed in config/types.json)")
    assert next(x for x in lines if x.startswith("  rf: ")).endswith("(shipped)")
    assert next(x for x in lines if x.startswith("  analog: ")).endswith("(shipped) (hidden)")


def test_the_first_types_json_lists_only_the_change(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "config").mkdir()
    assert main(["types", "category", "power", "power", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert ": {} ->" not in out
    assert 'interface_types.power.category: (not set) -> "power"' in out


# ---- PRW-16 and PRW-17: the team file on the command line ----
def test_given_goals_go_on_past_a_broken_team_file(
    plan: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = plan / "config" / "proposal.json"
    team.write_text('{"goals": ["apart",', encoding="utf-8")
    args = ["blocks", "propose", str(plan), "--model", "Flatsat"]
    assert main(args) == 1
    err = capsys.readouterr().err
    assert "config/proposal.json: cannot be read" in err and "Give --goals" in err
    assert main([*args, "--goals", "fewest"]) == 0
    captured = capsys.readouterr()
    assert "warning: config/proposal.json: cannot be read" in captured.err
    assert "Not used: --goals gives the goals." in captured.err
    assert "Score: 1 harness" in captured.out
    assert main([*args, "--goals", "apart,fewest", "--save-goals"]) == 0  # repairs it
    saved = read_team_goals(plan / "config")
    assert saved is not None and saved.goals == ("apart", "fewest")


def test_save_goals_writes_only_when_the_options_are_right(
    plan: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = plan / "config" / "proposal.json"
    before = team.read_text(encoding="utf-8")
    args = ["blocks", "propose", str(plan), "--save-goals"]
    assert main([*args, "--goals", "apart", "--model", "EM"]) == 2
    assert team.read_text(encoding="utf-8") == before  # not written over (PRW-16)
    assert main([*args, "--goals", "fewest", "--first-name", "FS"]) == 2
    assert team.read_text(encoding="utf-8") == before
    capsys.readouterr()
    assert main([*args, "--goals", "fewest", "--model", "Flatsat"]) == 0
    out = capsys.readouterr().out
    assert "(before: apart, one-type, plugs, fewest; max_plugs 4;" in out
    assert "the old file is proposal.json.bak" in out
    assert "max_plugs 4 is not kept (give --max-plugs to keep it)" in out
    assert (plan / "config" / "proposal.json.bak").read_text(encoding="utf-8") == before


def test_the_team_file_has_a_schema() -> None:
    s = schema.schemas()[schema.config_file(schema.PROPOSAL)]
    assert schema.PROPOSAL_GOALS == GOALS  # the schema module sits below hds.proposal
    assert s["properties"]["goals"]["items"]["enum"] == list(GOALS)
    assert s["additionalProperties"] is False
    data = json.loads((FLATSAT / "config" / "proposal.json").read_text(encoding="utf-8"))
    assert set(data) <= set(s["properties"]) and set(s["required"]) <= set(data)
    jsonschema = pytest.importorskip("jsonschema")
    jsonschema.validate(data, s)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({"goals": ["shortest"]}, s)


def test_the_team_file_may_say_where_its_goals_come_from(
    plan: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`_sources`, as in the other config files (Burki 12-27): read, kept on a save, not used."""
    team = plan / "config" / "proposal.json"
    note = {"goals": "team meeting 2026-11"}
    team.write_text(json.dumps({"_sources": note, "goals": ["apart"]}), encoding="utf-8")
    read = read_team_goals(plan / "config")
    assert read is not None and read.goals == ("apart",) and dict(read.sources) == note
    args = ["blocks", "propose", str(plan), "--model", "Flatsat"]
    assert main([*args, "--goals", "fewest", "--save-goals"]) == 0
    saved = json.loads(team.read_text(encoding="utf-8"))
    assert saved == {"_sources": note, "goals": ["fewest"]}
    s = schema.schemas()[schema.config_file(schema.PROPOSAL)]
    assert s["properties"]["_sources"]["additionalProperties"] == {"type": "string"}
    team.write_text(json.dumps({"_sources": {"goals": 3}, "goals": []}), encoding="utf-8")
    capsys.readouterr()
    assert main(args) == 1
    assert "config/proposal.json: _sources: give an object of texts" in capsys.readouterr().err
