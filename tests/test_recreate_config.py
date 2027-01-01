# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Recreate-from-blank fixes of the config core (audit recreate-6.43, batches A and C): a kind
folder of no kind is refused (REC-01), an emptied kind file goes, the sources of parts keys
(REC-05), one part at a time (REC-06), the project's own workmanship processes (REC-07), the
position of a JSON slip and the nearest name of a misspelt rating (REC-08)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hds.cli import main
from hds.config import (
    ConfigError,
    json_problem,
    kind_folder_problem,
    load_config,
    plan_edits,
    settable,
    source_target,
    split_target,
    workmanship_processes,
)
from hds.drc.parts import part_source, plan_part

TYPES = {
    "harness_kinds": {"Bench": {"name": "EGSE bench cable"}},
    "terminations": {"IDC": {"name": "insulation displacement", "crimped": False}},
}


def _config(tmp_path: Path, types: bool = False) -> Path:
    config = tmp_path / "config"
    config.mkdir()
    if types:
        (config / "types.json").write_text(json.dumps(TYPES), encoding="utf-8")
    return config


# ---- REC-01: a kind folder of a kind that the project does not have ----------------------------
def test_a_kind_folder_of_no_kind_is_refused_and_the_config_keeps_loading(tmp_path: Path) -> None:
    config = _config(tmp_path)
    with pytest.raises(ConfigError, match="Bench is no harness kind of the project"):
        plan_edits(config / "kinds" / "Bench", [("plan.cover_title", "BENCH")])
    assert not (config / "kinds").exists()
    load_config(config)  # before the fix: "kinds/Bench: not a kind folder" for every harness


def test_a_case_slip_of_a_kind_names_the_kind(tmp_path: Path) -> None:
    config = _config(tmp_path)
    problem = kind_folder_problem(config / "kinds" / "flatsat")
    assert "Did you mean kinds/Flatsat?" in problem
    assert kind_folder_problem(config / "kinds" / "Flatsat") == ""
    assert kind_folder_problem(config) == ""


def test_a_kind_made_in_types_gets_its_folder(tmp_path: Path) -> None:
    config = _config(tmp_path, types=True)
    plan_edits(config / "kinds" / "Bench", [("plan.cover_title", "BENCH")]).write()
    plan_edits(config / "kinds" / "Bench", [("plan.placeholder", "false")]).write()
    assert load_config(config, "Bench").file("plan").values()["cover_title"] == "BENCH"


def test_library_json_is_no_file_of_a_kind(tmp_path: Path) -> None:
    config = _config(tmp_path)
    with pytest.raises(ConfigError, match="not a config file of a kind"):
        plan_edits(config / "kinds" / "Flatsat", [("library.folder", "lib")])


def test_unset_removes_the_kind_file_and_folders_it_left_empty(tmp_path: Path) -> None:
    config = _config(tmp_path)
    kind = config / "kinds" / "Flatsat"
    plan_edits(kind, [("plan.cover_title", "X")]).write()
    assert (kind / "plan.json").is_file()
    plan = plan_edits(kind, [("plan.cover_title", None)])
    assert plan.removed() == [kind / "plan.json"]
    assert plan.write() == []
    assert not (config / "kinds").exists()
    # in the base folder an unset keeps the file, as before
    plan_edits(config, [("plan.cover_title", "X")]).write()
    plan_edits(config, [("plan.cover_title", None)]).write()
    assert (config / "plan.json").is_file()


def test_config_set_refuses_a_kind_folder_of_no_kind(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = _config(tmp_path)
    code = main(["config", str(config / "kinds" / "Bench"), "--set", "plan.cover_title", "X"])
    assert code != 0
    assert "no harness kind" in capsys.readouterr().err
    load_config(config)


# ---- REC-05: the sources of the keys of parts.json ----------------------------------------------
def test_the_keys_of_parts_have_a_source(tmp_path: Path) -> None:
    assert source_target("parts.families") == "parts._sources.families"
    assert source_target("parts.generic_without_part_number") is not None
    assert source_target("parts.placeholder") is None
    assert source_target("parts._library.name") is None
    config = _config(tmp_path)
    families = '{"Micro-D": {"match": ["M83513/*"], "ratings": {"contact_current_a": 3}}}'
    plan_edits(
        config, [("parts.families", families), ("parts._sources.families", "EXAMPLE: sheet")]
    ).write()
    data = json.loads((config / "parts.json").read_text(encoding="utf-8"))
    assert data["_sources"] == {"families": "EXAMPLE: sheet"}


# ---- REC-06: one part at a time -----------------------------------------------------------------
def test_a_part_is_added_changed_and_removed_with_the_checks(tmp_path: Path) -> None:
    config = _config(tmp_path)
    record = {
        "category": "connector",
        "part_number": "EX-9S",
        "approval": "approved",
        "ratings": {"contact_current_a": 5.0, "max_temp_c": None},
        "mass_g": 8.5,
        "unverified": True,
    }
    edit = plan_part(config, "EX-CON-9", record, "EXAMPLE: data sheet")
    assert edit.lines == ["add part EX-CON-9", "source of EX-CON-9: EXAMPLE: data sheet"]
    assert edit.placeholder  # typed by hand: not reviewed yet (an import marks its new file)
    edit.write()
    data = json.loads((config / "parts.json").read_text(encoding="utf-8"))
    assert data["parts"]["EX-CON-9"] == {
        "category": "connector",
        "part_number": "EX-9S",
        "approval": "approved",
        "ratings": {"contact_current_a": 5.0},
        "mass_g": 8.5,
        "unverified": True,
    }
    assert part_source(config, "EX-CON-9") == "EXAMPLE: data sheet"
    # a change keeps the keys it does not name (a key of the team's own)
    data["parts"]["EX-CON-9"]["team_key"] = "kept"
    (config / "parts.json").write_text(json.dumps(data), encoding="utf-8")
    edit = plan_part(config, "EX-CON-9", {"unverified": False, "mass_g": None})
    assert edit.lines == ["change mass_g, unverified of part EX-CON-9"]
    edit.write()
    rec = json.loads((config / "parts.json").read_text(encoding="utf-8"))["parts"]["EX-CON-9"]
    assert rec["team_key"] == "kept" and rec["unverified"] is False and "mass_g" not in rec
    # the checks of the loader: a plan number twice is refused, nothing is written
    plan_part(config, "EX-W1", {"category": "wire", "plan_no": 1}).write()
    with pytest.raises(ConfigError, match="plan_no"):
        plan_part(config, "EX-W2", {"category": "wire", "plan_no": 1})
    with pytest.raises(ConfigError, match="give a number of 0 or more"):
        plan_part(config, "EX-W3", {"ratings": {"max_temp_c": -1}})
    edit = plan_part(config, "EX-CON-9", None)
    assert edit.lines == ["remove part EX-CON-9", "remove the source of EX-CON-9"]
    edit.write()
    data = json.loads((config / "parts.json").read_text(encoding="utf-8"))
    assert "EX-CON-9" not in data["parts"] and "_sources" not in data
    with pytest.raises(ConfigError, match="no part"):
        plan_part(config, "EX-CON-9", None)


# ---- REC-07: the project's own workmanship processes ---------------------------------------------
def test_the_processes_of_the_project_are_keys_of_their_own(tmp_path: Path) -> None:
    assert "references.IDC" not in settable("workmanship")
    assert "references.forming" in settable("workmanship")  # the profile writes it
    config = _config(tmp_path, types=True)
    assert "IDC" in workmanship_processes(config)
    assert "references.IDC" in settable("workmanship", config)
    assert source_target("workmanship.references.IDC") == "workmanship._sources.references.IDC"
    plan_edits(
        config,
        [
            ("workmanship.references.IDC", "EXAMPLE work instruction 7"),
            ("workmanship._sources.references.IDC", "EXAMPLE: bench manual"),
        ],
    ).write()
    data = json.loads((config / "workmanship.json").read_text(encoding="utf-8"))
    assert data["references"] == {"IDC": "EXAMPLE work instruction 7"}
    assert data["_sources"] == {"references.IDC": "EXAMPLE: bench manual"}
    (config / "workmanship.json").write_text(
        json.dumps({"placeholder": True, "references": {"lacing": "EX-7"}}), encoding="utf-8"
    )
    assert "lacing" in workmanship_processes(config)  # a process the file has already


# ---- REC-08: JSON slips and misspelt ratings ----------------------------------------------------
def test_a_json_slip_is_named_with_its_line_and_column(tmp_path: Path) -> None:
    check = split_target("colours.signal_colours")[2]
    assert json_problem('{"A": ["RD", "BU"}', check) == (
        " (JSON: Expecting ',' delimiter, line 1, column 18)"
    )
    assert json_problem('{"A": ["RD"]}', check) == ""
    assert json_problem("BENCH", split_target("plan.cover_title")[2]) == ""
    with pytest.raises(ConfigError, match=r"\(JSON: .*line 1, column 12\)"):
        plan_edits(_config(tmp_path), [("emc.conflicting_class_pairs", '[["A", "B"]')])


def test_a_misspelt_family_rating_is_refused_with_the_nearest_name(tmp_path: Path) -> None:
    config = _config(tmp_path)
    wrong = '{"Micro-D": {"match": ["M83513/*"], "ratings": {"contact_current": 3}}}'
    with pytest.raises(ConfigError, match="Did you mean contact_current_a"):
        plan_edits(config, [("parts.families", wrong)])
    assert not (config / "parts.json").exists()
    # a rating of the team's own: named in derating.contact_rating_key first
    plan_edits(config, [("derating.contact_rating_key", "contact_current")]).write()
    plan_edits(config, [("parts.families", wrong)]).write()
    # a name the file has already stays settable (Add MPNs to families writes the whole map)
    (config / "derating.json").unlink()
    again = '{"Micro-D": {"match": ["M83513/*", "X*"], "ratings": {"contact_current": 3}}}'
    plan_edits(config, [("parts.families", again)]).write()
