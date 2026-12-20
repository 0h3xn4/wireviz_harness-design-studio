# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The change register of a harness (roadmap R110, `hds.change_register`).

The sidecar list `changes` (version, date, by, text, revision, sheets) is read strictly and
written back; the next version follows the team pattern of `plan.json` `change_version`; the
plan prints the rows on *Change_Register* and the latest version on the *Cover* (and the plan
check expects the same cells); the PDF title frame shows the latest version only when there is
one; `diff` compares the register; *Suggest from Git* names what changed since a tag; an import
over a harness keeps the register. Each test fails on 6.33.0 (no change register). All values
are EXAMPLE data."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from hds import __version__
from hds.adapter import load_harness, view_of
from hds.change_register import (
    change_rows,
    changes_of_rows,
    next_version,
    suggest_from_git,
    suggest_text,
)
from hds.config import CHANGE_VERSION_DEFAULT, change_version, change_version_ok, load_config
from hds.diff import diff_views, load_file
from hds.meta import Change, Meta, MetaError, dump_meta, load_meta, load_yaml
from hds.ods.layout53 import front_sheets
from hds.ods.verify53 import front_expected
from hds.print_sheet import title_frame
from hds.provenance import TOOL_NAME, wireviz_version
from hds.schema import meta_schema
from hds.tool_import.reimport_merge import merge_sidecar

YML = """\
metadata:
  title: Change register test (EXAMPLE)
  revisions:
    A: {date: 2026-12-01, name: EXAMPLE, changelog: First issue}
connectors:
  J1: {pincount: 2}
  J2: {pincount: 2}
cables:
  W1: {wirecount: 1}
connections:
  - [{J1: [1]}, {W1: [1]}, {J2: [1]}]
"""
REGISTER = """\
changes:
  - {version: SV001, date: 2026-12-01, by: EXAMPLE, text: First issue, revision: A,
     sheets: all}
  - {version: SV002, text: Pin 2 added}
"""


@pytest.fixture
def harness(tmp_path: Path) -> Path:
    yml = tmp_path / "W1.yml"
    yml.write_text(YML, encoding="utf-8")
    (tmp_path / "W1.meta.yaml").write_text(REGISTER, encoding="utf-8")
    return yml


def _cells(sheet: object) -> dict[tuple[int, int], object]:
    rows = sheet.rows  # type: ignore[attr-defined]
    return {
        (r, c): cell.value
        for r, row in enumerate(rows)
        for c, cell in enumerate(row)
        if cell is not None and cell.value not in (None, "")
    }


# ---- the sidecar ------------------------------------------------------------------------------
def test_the_sidecar_holds_the_register_in_its_order(harness: Path) -> None:
    meta = load_meta(harness.with_name("W1.meta.yaml"))
    assert [c.version for c in meta.changes] == ["SV001", "SV002"]
    first = meta.changes[0]
    assert (first.date, first.by, first.text, first.revision, first.sheets) == (
        "2026-12-01", "EXAMPLE", "First issue", "A", "all",
    )  # fmt: skip
    assert meta.latest_change == Change("SV002", text="Pin 2 added")
    again = Meta.from_dict(load_yaml(dump_meta(meta)))
    assert again.changes == meta.changes
    assert Meta().latest_change is None
    assert "changes" not in Meta().to_dict()


@pytest.mark.parametrize(
    ("raw", "words"),
    [
        ({"changes": {"SV001": {}}}, "changes: give a list"),
        ({"changes": [{"date": "2026-12-01"}]}, "changes[0]: a change has a version"),
        ({"changes": [{"version": "SV1"}, {"version": "SV1"}]}, "SV1 is in the list twice"),
        ({"changes": [{"version": "SV1", "colour": "RD"}]}, "changes[0].colour: unknown field"),
        ({"changes": [{"version": "SV1", "date": "19.12.2026"}]}, "changes[0].date: give a day"),
        ({"changes": [{"version": " SV1"}]}, "changes[0].version: give a name"),
        ({"changes": [{"version": None}]}, "changes[0].version: give the version"),
    ],
)
def test_a_wrong_register_is_refused_with_its_path(raw: object, words: str) -> None:
    with pytest.raises(MetaError, match=words.replace("[", r"\[").replace("]", r"\]")):
        Meta.from_dict(raw)


def test_the_schema_of_the_sidecar_holds_the_register() -> None:
    jsonschema = pytest.importorskip("jsonschema")
    schema = meta_schema()
    good = {"changes": [{"version": "SV001", "date": "2026-12-01", "by": "EXAMPLE"}]}
    jsonschema.validate(good, schema)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({"changes": [{"text": "no version"}]}, schema)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({"changes": [{"version": "SV1", "when": "x"}]}, schema)


def test_the_wireviz_file_stays_pure(harness: Path) -> None:
    """The register lives in the sidecar only: the .yml parses with WireViz as it is (rule 3)."""
    view = load_harness(harness)
    assert "changes" not in view.yaml_data
    assert [c.version for c in view.meta.changes] == ["SV001", "SV002"]


# ---- the version of a new row -----------------------------------------------------------------
def test_the_next_version_follows_the_team_pattern() -> None:
    assert next_version([]) == "SV001"
    rows = [Change("SV001"), Change("SV009"), Change("old")]
    assert next_version(rows) == "SV010"
    assert next_version(rows, "C-{n}") == "C-1"
    assert next_version([Change("C-1"), Change("C-2")], "C-{n:02}") == "C-03"
    # a version of another form that the next number would give is skipped
    assert next_version([Change("C-1"), Change("C-02")], "C-{n:02}") == "C-03"
    assert next_version([], "no field") == "SV001"  # a broken pattern: the default


@pytest.mark.parametrize(
    ("pattern", "ok"),
    [
        (CHANGE_VERSION_DEFAULT, True),
        ("{n}", True),
        ("C-{n:02}", True),
        ("{n:03d}", True),
        ("SV", False),
        ("{n}-{n}", False),
        ("{m}", False),
        ("{n:x}", False),
        ("{n!r}", False),
        (" {n}", False),
        ("a\n{n}", False),
    ],
)
def test_the_pattern_of_plan_json_is_checked(pattern: str, ok: bool) -> None:
    assert change_version_ok(pattern) is ok


def test_plan_json_gives_the_pattern(tmp_path: Path) -> None:
    config = tmp_path / "config"
    config.mkdir()
    assert change_version(load_config(config)) == CHANGE_VERSION_DEFAULT
    plan = {"placeholder": False, "change_version": "C-{n}"}
    (config / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    assert change_version(load_config(config)) == "C-{n}"
    plan["change_version"] = "C-{x}"
    (config / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    with pytest.raises(ValueError, match="change_version"):
        load_config(config)


def test_the_rows_of_the_window_read_back_as_the_sidecar() -> None:
    changes = [Change("SV001", "2026-12-01", "EXAMPLE", "First"), Change("SV002")]
    rows = change_rows(changes)
    assert rows[1] == ["SV002", "", "", "", "", ""]
    assert changes_of_rows(rows) == changes
    with pytest.raises(MetaError, match=r"changes\[1\].date"):
        changes_of_rows([["SV001"], ["SV002", "tomorrow"]])


# ---- the plan, the check of the plan and the PDF ----------------------------------------------
def test_the_plan_prints_the_register_after_its_revision(harness: Path) -> None:
    view = load_harness(harness)
    sheets = {s.name: (s, opened) for s, opened in front_sheets(view)}
    register, opened = sheets["Change_Register"]
    cells = _cells(register)
    assert [cells.get((4, c)) for c in range(1, 7)] == [
        "A", None, "2026-12-01", "EXAMPLE", "W1", "First issue",
    ]  # fmt: skip
    assert [cells.get((5, c)) for c in range(1, 7)] == [
        "A", "SV001", "2026-12-01", "EXAMPLE", "all", "First issue",
    ]  # fmt: skip
    # SV002 belongs to no revision: at the end, its date and name to fill in
    assert [cells.get((6, c)) for c in range(1, 7)] == [
        None, "SV002", "to fill in", "to fill in", "W1", "Pin 2 added",
    ]  # fmt: skip
    asked = {what for *_where, what in opened}
    assert {"Date of SV002", "Name of SV002"} <= asked


def test_the_cover_names_the_latest_version(harness: Path) -> None:
    view = load_harness(harness)
    cover = _cells(front_sheets(view)[0][0])
    assert cover[(7, 4)] == "Sub-Version"  # E8, under the harness kind
    assert cover[(7, 5)] == "SV002"
    assert cover[(2, 5)] == "A"  # the Version stays the WireViz revision


def test_the_plan_check_expects_the_same_cells(harness: Path) -> None:
    view = load_harness(harness)
    made = {s.name: _cells(s) for s, _ in front_sheets(view)}
    for want in front_expected(view, f"{TOOL_NAME} {__version__}, WireViz {wireviz_version()}"):
        if want.name not in ("Cover", "Change_Register"):
            continue
        for (r, c), (value, _formula) in want.cells.items():
            assert made[want.name].get((r, c)) == value, (want.name, r, c)


def test_a_cover_text_can_name_the_latest_version(harness: Path) -> None:
    config = harness.parent / "config"
    config.mkdir()
    plan = {"placeholder": False, "cover_release": "Released {change}"}
    (config / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    view = load_harness(harness, config_dir=config)
    assert _cells(front_sheets(view)[0][0])[(3, 5)] == "Released SV002"


def test_without_a_register_the_plan_is_as_before(harness: Path) -> None:
    harness.with_name("W1.meta.yaml").unlink()
    view = load_harness(harness)
    sheets = {s.name: s for s, _ in front_sheets(view)}
    assert "Sub-Version" not in _cells(sheets["Cover"]).values()
    register = _cells(sheets["Change_Register"])
    assert register[(4, 1)] == "A" and (5, 1) not in register


def test_the_pdf_title_frame_shows_the_latest_version_only_when_typed(harness: Path) -> None:
    frame, _ = title_frame(load_harness(harness))
    cells = dict(frame.cells)
    assert cells["Sub-Version"] == "SV002"  # no date typed: the version alone
    meta = harness.with_name("W1.meta.yaml")
    meta.write_text(REGISTER.replace("text: Pin 2 added", "text: x, date: 2026-12-19"))
    assert dict(title_frame(load_harness(harness))[0].cells)["Sub-Version"] == "SV002, 2026-12-19"
    meta.unlink()
    assert "Sub-Version" not in dict(title_frame(load_harness(harness))[0].cells)


# ---- diff, suggestion, import -----------------------------------------------------------------
def test_diff_compares_the_register(harness: Path, tmp_path: Path) -> None:
    old = load_file(harness)
    other = tmp_path / "new"
    other.mkdir()
    shutil.copy(harness, other / "W1.yml")
    (other / "W1.meta.yaml").write_text(
        REGISTER + "  - {version: SV003, text: Shield added}\n", encoding="utf-8"
    )
    diff = diff_views(old, load_file(other / "W1.yml"), "old", "new")
    assert [(c.kind, c.id, c.change) for c in diff.changes] == [("change", "SV003", "added")]
    assert suggest_text(diff, "v1") == ""  # the register itself is no change of the harness


def test_the_suggestion_names_what_was_added_removed_and_changed(harness: Path) -> None:
    old = load_harness(harness)
    data = load_yaml(YML)
    data["connectors"]["J3"] = {"pincount": 1}
    data["cables"]["W2"] = {"wirecount": 1}
    data["connections"].append([{"J1": [2]}, {"W2": [1]}, {"J3": [1]}])
    data["cables"]["W1"]["color"] = "RD"
    now = view_of(data, old.meta)
    text = suggest_text(diff_views(old, now, "old", "now"), "v1.2")
    assert text.startswith("Since v1.2: added ")
    assert "connector J3" in text and "wire W2:1" in text
    assert "changed cable W1 (colour)" in text


def _git(folder: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=EXAMPLE", "-c", "user.email=ex@example.org", *args],
        cwd=folder,
        check=True,
        capture_output=True,
    )


@pytest.mark.skipif(shutil.which("git") is None, reason="needs Git")
def test_suggest_from_git_compares_with_a_tag(harness: Path) -> None:
    folder = harness.parent
    _git(folder, "init", "-q")
    _git(folder, "add", ".")
    _git(folder, "commit", "-q", "-m", "first")
    _git(folder, "tag", "v1")
    harness.write_text(YML.replace("J2: {pincount: 2}", "J2: {pincount: 3}"), encoding="utf-8")
    now = load_harness(harness)
    text = suggest_from_git(harness, "v1", now)
    assert text == "Since v1: added pin J2:3; changed connector J2 (pin count)."
    with pytest.raises(OSError):
        suggest_from_git(harness, "no-such-tag", now)


def test_an_import_over_a_harness_keeps_the_register() -> None:
    old = Meta(changes=[Change("SV001", text="First")])
    merged, kept, _replaced, _dropped = merge_sidecar(old, Meta(), {}, {})
    assert merged.changes == old.changes
    assert "changes: SV001" in kept
