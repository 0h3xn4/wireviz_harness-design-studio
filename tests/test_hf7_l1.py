# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 7, batch L1 (R-HFF-20 to R-HFF-22, R-HFF-39), the parts outside the
window: the text of Suggest from Git… in Workbench words (HF7-18), the version pattern in use and
where it comes from, shared by the window and `changes` (HF7-06), and the manual on how to review
a saved harness (HF7-14). Each test fails before the fix. All values are EXAMPLE data (a copy of
the flatsat example, invented harnesses)."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest

from hds import cli
from hds.change_register import field_words, follows_pattern, suggest_text, version_pattern
from hds.config import CHANGE_VERSION_DEFAULT, ConfigError, load_config
from hds.diff import FieldChange, HarnessDiff, ObjectChange

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    root = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, root, ignore=shutil.ignore_patterns("inputs"))
    return root


def _changed(kind: str, oid: str, *names: str) -> ObjectChange:
    return ObjectChange(kind, oid, "changed", tuple(FieldChange(n, 1, 2) for n in names))


# ---- HF7-18: the suggestion in Workbench words -----------------------------------------------
def test_the_suggestion_names_fields_as_the_workbench_does() -> None:
    diff = HarnessDiff(
        "old",
        "now",
        [_changed("wire", "W1:3", "colour"), _changed("sidecar wire", "W2:2", "strip_b_mm")],
    )
    text = suggest_text(diff, "delivered-1")
    assert text == "Since delivered-1: changed wire W1:3 (colour), wire W2:2 (strip length B)."
    assert "sidecar" not in text and "_" not in text


def test_the_suggestion_keeps_what_changed() -> None:
    """The same objects as before, one entry for a wire whose drawing and sidecar both changed;
    added and removed objects name no field."""
    diff = HarnessDiff(
        "old",
        "now",
        [
            ObjectChange("connector", "J3", "added"),
            ObjectChange("sidecar connector", "J3", "added"),
            _changed("connector", "J2", "pincount", "mpn"),
            _changed("cable", "W1", "color"),
            _changed("wire", "W2:1", "colour"),
            _changed("sidecar wire", "W2:1", "strip_a_mm", "part_id"),
            _changed("sidecar harness", "harness", "kind"),
            ObjectChange("sidecar pin", "J1:4", "removed"),
        ],
    )
    text = suggest_text(diff, "v1")
    assert text == (
        "Since v1: added connector J3; removed pin J1:4; changed connector J2 (pin count, MPN), "
        "cable W1 (colour), wire W2:1 (colour, strip length A, part), harness (kind)."
    )


# ---- HF7-06: the version pattern and where it comes from ----------------------------------------
def test_a_kind_folder_takes_the_pattern_of_the_base_plan(flatsat: Path) -> None:
    """The flatsat kind Bench has its own plan.json without change_version. Before 6.48.0 it
    replaced the base file whole, so the base pattern did not hold for W201; now the keys that
    it does not hold come from the base file, and the line says so."""
    got = version_pattern(lambda: load_config(flatsat / "config", "Bench"))
    assert got.pattern == "SV{n:03}"
    assert got.note == (
        "New versions: SV{n:03} (config/plan.json; plan.json of config/kinds/Bench/ holds none)."
    )
    bench = flatsat / "config" / "kinds" / "Bench" / "plan.json"
    data = json.loads(bench.read_text(encoding="utf-8"))
    bench.write_text(json.dumps({**data, "change_version": "B-{n:02}"}), encoding="utf-8")
    got = version_pattern(lambda: load_config(flatsat / "config", "Bench"))
    assert got.note == "New versions: B-{n:02} (plan.json of config/kinds/Bench/)."
    base = version_pattern(lambda: load_config(flatsat / "config", "Flatsat"))
    assert base.note == "New versions: SV{n:03} (config/plan.json)."


def test_an_invalid_pattern_says_why_the_default_is_used(flatsat: Path) -> None:
    plan = flatsat / "config" / "plan.json"
    data = json.loads(plan.read_text(encoding="utf-8"))
    data["change_version"] = "SV-{num}"
    plan.write_text(json.dumps(data), encoding="utf-8")
    got = version_pattern(lambda: load_config(flatsat / "config", "Flatsat"))
    assert got.pattern == CHANGE_VERSION_DEFAULT
    assert got.note.startswith(f"New versions: {CHANGE_VERSION_DEFAULT}, the default, because ")
    assert "change_version" in got.note and got.error
    with pytest.raises(ConfigError):  # the config itself stays strict
        load_config(flatsat / "config", "Flatsat")


def test_without_a_plan_the_default_says_where_to_set_another(tmp_path: Path) -> None:
    got = version_pattern(lambda: load_config(None))
    assert got.note == (
        f"New versions: {CHANGE_VERSION_DEFAULT} (the default; plan.json change_version of the "
        "config folder gives another)."
    )


@pytest.mark.parametrize(
    ("key", "words"),
    [("shield_end_a", "shield end A"), ("checked_" + "sha256", "checked hash"), ("label", "label")],
)
def test_a_field_not_named_reads_as_words(key: str, words: str) -> None:
    assert field_words(key) == words


@pytest.mark.parametrize(
    ("version", "ok"),
    [("SV003", True), ("SV1", True), ("SV-3", False), ("Rev-A", False), ("sv1", False)],
)
def test_a_version_follows_the_pattern_or_not(version: str, ok: bool) -> None:
    assert follows_pattern(version, "SV{n:03}") is ok


def test_the_changes_command_names_the_pattern_and_an_off_pattern_version(
    flatsat: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    yml = flatsat / "W201.yml"
    assert cli.main(["changes", str(yml)]) == 0
    out = capsys.readouterr().out
    assert "New versions: SV{n:03} (config/plan.json; plan.json of config/kinds/Bench/" in out
    assert cli.main(["changes", str(yml), "--add", "SV-3", "--text", "Pin moved (EXAMPLE)"]) == 0
    got = capsys.readouterr()
    assert "added SV-3" in got.out
    assert "SV-3 does not follow the pattern SV{n:03}" in got.err


# ---- HF7-14 (cheap part, D9): review a saved harness ---------------------------------------------
def test_the_manual_says_how_to_review_a_saved_harness() -> None:
    text = (ROOT / "docs" / "GETTING_STARTED.md").read_text(encoding="utf-8")
    section = re.search(r"### Record what changed\n(.*?)\n### ", text, re.S)
    assert section is not None
    body = section.group(1)
    assert "hds diff" in body and "REV:" in body
    assert "*.bak" in body and ".gitignore" in body
