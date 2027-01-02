# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A file of a harness kind changes only the keys that it holds; the other keys come from the base
file of the same name (6.48.0, Burki's choice of 2027-01-02). Before, a kind file replaced the
base file as a whole: the flatsat Bench plan.json leaves out the base `release_blockers`
(`part-generic`), so a Bench harness with a generic part passed that release blocker without a
word, while the same harness as Flatsat did not. A key set to `null` in a kind file has no value
for the kind; a kind file that is still a placeholder is not used (the base file is)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from hds.adapter import load_harness
from hds.cli import main
from hds.config import config_lines, config_record, load_config, plan_edits
from hds.provenance import input_files

FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"
needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")


@pytest.fixture
def fs(tmp_path: Path) -> Path:
    shutil.copytree(FLATSAT, tmp_path / "fs")
    return tmp_path / "fs"


def write(path: Path, data: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def _generic_part(fs: Path, kind: str) -> None:
    """W201 with the generic part FS-GEN-MD09-F on its splice S1, of the kind `kind`."""
    side = fs / "W201.meta.yaml"
    text = side.read_text(encoding="utf-8").replace(
        "    part_id: FS-SJ\n", "    part_id: FS-GEN-MD09-F\n", 1
    )
    side.write_text(text.replace("  kind: Bench\n", f"  kind: {kind}\n", 1), encoding="utf-8")


def _blockers(fs: Path, capsys: pytest.CaptureFixture[str]) -> list[str]:
    main(["drc", "--release", str(fs / "W201.yml")])
    out = capsys.readouterr().out
    rows = out.split("Blockers (fix them", 1)[1].splitlines()[1:] if "Blockers (fix" in out else []
    return [r.split()[1] for r in rows if r.startswith("  WARNING") or r.startswith("  ERROR")]


# ---- the finding: a base release blocker did not hold for the kind -----------------------------
def test_a_base_release_blocker_holds_for_a_harness_of_a_kind(
    fs: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _generic_part(fs, "Flatsat")  # no plan.json of its own: the base file
    assert "part-generic" in _blockers(fs, capsys)
    _generic_part(fs, "Bench")  # its own plan.json, without release_blockers
    # before 6.48.0: only part-unapproved, the generic part passed without a word
    assert "part-generic" in _blockers(fs, capsys)
    plan = load_config(fs / "config", "Bench").file("plan")
    assert plan.values()["release_blockers"] == ["part-generic"]
    assert not plan.from_kind("release_blockers") and plan.from_kind("cover_title")


def test_null_in_a_kind_file_drops_the_base_value_for_the_kind(
    fs: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _generic_part(fs, "Bench")
    kind = fs / "config" / "kinds" / "Bench"
    assert main(["config", str(kind), "--set", "plan.release_blockers", "null"]) == 0
    out = capsys.readouterr().out
    assert "set plan.release_blockers = null (no value for this kind, was not set)" in out
    assert json.loads((kind / "plan.json").read_text(encoding="utf-8"))["release_blockers"] is None
    assert "part-generic" not in _blockers(fs, capsys)
    # Unset takes the null out again: the base value counts again
    assert main(["config", str(kind), "--unset", "plan.release_blockers"]) == 0
    assert "unset plan.release_blockers (was null)" in capsys.readouterr().out
    assert "release_blockers" not in json.loads((kind / "plan.json").read_text(encoding="utf-8"))
    assert "part-generic" in _blockers(fs, capsys)


def test_null_is_refused_in_the_base_folder_and_a_file_of_nulls_stays(fs: Path) -> None:
    config = fs / "config"
    with pytest.raises(ValueError, match="not null"):
        plan_edits(config, [("derating.max_mating_cycles", "null")])
    kind = config / "kinds" / "Bench"
    plan = plan_edits(kind, [("derating.max_mating_cycles", "null")])
    assert [e.changed for e in plan.edits] == [True] and plan.removed() == []
    plan.write()
    plan_edits(kind, [("derating.placeholder", "false")]).write()
    d = load_config(config, "Bench").file("derating")
    assert d.values()["max_mating_cycles"] is None  # no value for Bench
    assert d.values()["contact_current_factor"] == 0.5  # the base value


# ---- how the files are put together -----------------------------------------------------------
def test_the_kind_value_wins_key_by_key_and_sources_follow(tmp_path: Path) -> None:
    config = tmp_path / "config"
    write(config / "derating.json", {"placeholder": False, "contact_current_factor": 0.5,
                                     "max_mating_cycles": 50, "_sources": {
                                         "contact_current_factor": "EXAMPLE base",
                                         "max_mating_cycles": "EXAMPLE base"}})  # fmt: skip
    fm = {"placeholder": False, "contact_current_factor": 0.4}
    write(config / "kinds" / "FM" / "derating.json",
          {**fm, "_sources": {"contact_current_factor": "EXAMPLE FM"}})  # fmt: skip
    d = load_config(config, "FM").file("derating")
    assert d.values()["contact_current_factor"] == 0.4 and d.values()["max_mating_cycles"] == 50
    assert d.data["_sources"] == {
        "contact_current_factor": "EXAMPLE FM",
        "max_mating_cycles": "EXAMPLE base",
    }
    assert d.under is not None and d.under.source == "derating.json" and d.usable


def test_a_top_level_key_is_taken_whole(tmp_path: Path) -> None:
    config = tmp_path / "config"
    write(config / "derating.json", {"placeholder": False,
                                     "ampacity_a_by_awg": {"20": 7.5, "22": 5}})  # fmt: skip
    write(config / "kinds" / "FM" / "derating.json", {"placeholder": False,
                                                      "ampacity_a_by_awg": {"22": 4}})  # fmt: skip
    assert load_config(config, "FM").file("derating").values()["ampacity_a_by_awg"] == {"22": 4}


def test_a_placeholder_kind_file_is_not_used_and_is_named(tmp_path: Path) -> None:
    config = tmp_path / "config"
    write(config / "derating.json", {"placeholder": False, "contact_current_factor": 0.5})
    write(config / "kinds" / "FM" / "derating.json",
          {"placeholder": True, "contact_current_factor": 0.4})  # fmt: skip
    cfg = load_config(config, "FM")
    d = cfg.file("derating")
    assert d.source == "derating.json" and d.values()["contact_current_factor"] == 0.5
    record = config_record(cfg)
    assert record is not None and record["unused"] == {"derating.json": "kinds/FM/derating.json"}
    assert any(
        "kinds/FM/derating.json is a placeholder and not used" in line
        for line in config_lines(record)
    )


def test_a_base_placeholder_gives_no_value_under_a_reviewed_kind_file(tmp_path: Path) -> None:
    config = tmp_path / "config"
    write(config / "derating.json", {"placeholder": True, "max_mating_cycles": 50})
    write(config / "kinds" / "FM" / "derating.json",
          {"placeholder": False, "contact_current_factor": 0.4})  # fmt: skip
    d = load_config(config, "FM").file("derating")
    assert d.values() == {"contact_current_factor": 0.4}  # the base values are not reviewed
    assert d.label == "config/kinds/FM/derating.json"
    assert "over" not in (config_record(load_config(config, "FM")) or {})


# ---- both files are inputs ---------------------------------------------------------------------
def test_the_base_file_under_a_kind_file_is_an_input(fs: Path) -> None:
    view = load_harness(fs / "W201.yml", None, fs / "config")
    files = [i.file for i in input_files(fs / "W201.yml", None, view.config)]
    assert "config/kinds/Bench/plan.json" in files
    assert "config/plan.json" in files  # before 6.48.0 only the kind file


@needs_dot
def test_export_check_sees_a_change_of_the_base_file_of_a_kind_harness(
    fs: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    args = ["export", str(fs / "W201.yml"), "-o", str(out)]
    assert main(args) == 0
    assert main([*args, "--check"]) == 0
    base = fs / "config" / "plan.json"
    data = json.loads(base.read_text(encoding="utf-8"))
    base.write_text(json.dumps({**data, "notes": ["Changed (EXAMPLE)."]}), encoding="utf-8")
    capsys.readouterr()
    assert main([*args, "--check"]) == 1
    assert "config/plan.json: changed since the export" in capsys.readouterr().out
