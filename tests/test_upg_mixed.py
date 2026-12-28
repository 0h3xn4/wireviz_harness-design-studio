# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Mixed versions in one team (R242, findings UPG-08 and UPG-10 of the R240 audit): a file that a
newer HDS wrote is refused with words that say to update HDS, not to change the file, and a team
standard keeps the files that this version does not know."""

from __future__ import annotations

import datetime
import json
import shutil
from pathlib import Path

import pytest

from hds import standards as st
from hds.blocks import BlocksError, Diagram
from hds.config import ConfigError, check_file
from hds.meta import Meta, MetaError
from hds.newer_files import NEWER_HDS, newer
from hds.proposal import read_team_goals
from hds.vocabulary import TypesError, load_types

EXAMPLE = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "project" / "config"
DAY = datetime.date(2026, 12, 28)


def _error(exc: pytest.ExceptionInfo[Exception]) -> str:
    return str(exc.value)


# ---- UPG-08: the words of a refusal --------------------------------------------------------------
def test_newer_adds_the_sentence_once() -> None:
    once = newer("a: unknown key; the keys are b, c.")
    assert once.endswith(NEWER_HDS) and once.count(NEWER_HDS) == 1
    assert newer(once) == once
    assert newer("no full stop").startswith("no full stop. ")


def test_an_unknown_key_of_types_json_says_to_update(tmp_path: Path) -> None:
    (tmp_path / "types.json").write_text(
        json.dumps({"interface_types": {"power": {"future_key": "x"}}}), encoding="utf-8"
    )
    with pytest.raises(TypesError) as exc:
        load_types(tmp_path)
    assert "unknown key" in _error(exc) and _error(exc).endswith(NEWER_HDS)


@pytest.mark.parametrize(
    "raw",
    [
        {"future": {}},  # a top key
        {"connectors": {"J1": {"future_field": "x"}}},  # a field of a connector
        {"harness": {"future_field": "x"}},  # a field of the harness
        {"connectors": {"J1": {"icd_doc": ["a", "b"]}}},  # a list where this version reads a text
    ],
)
def test_a_sidecar_from_a_newer_version_says_to_update(raw: dict[str, object]) -> None:
    with pytest.raises(MetaError) as exc:
        Meta.from_dict(raw)
    assert _error(exc).endswith(NEWER_HDS), _error(exc)


def test_a_typing_mistake_in_a_sidecar_keeps_its_plain_message() -> None:
    """true or false where a text is meant is a typing mistake, not a newer file: no sentence."""
    with pytest.raises(MetaError) as exc:
        Meta.from_dict({"connectors": {"J1": {"icd_doc": True}}})
    assert NEWER_HDS not in _error(exc)


def test_an_unknown_key_of_the_block_diagram_says_to_update() -> None:
    with pytest.raises(BlocksError) as exc:
        Diagram.from_dict({"format": 1, "future": 1})
    assert _error(exc).endswith(NEWER_HDS)


@pytest.mark.parametrize(
    ("name", "data"),
    [
        ("parts", {"future": 1}),
        ("library", {"future": 1}),
        ("parts", {"_library": {"future": 1}}),
    ],
)
def test_an_unknown_key_of_a_config_file_says_to_update(name: str, data: object) -> None:
    with pytest.raises(ConfigError) as exc:
        check_file(name, data)
    assert _error(exc).endswith(NEWER_HDS), _error(exc)


def test_an_unknown_key_of_the_team_goals_says_to_update(tmp_path: Path) -> None:
    (tmp_path / "proposal.json").write_text('{"goals": ["apart"], "future": 1}', encoding="utf-8")
    with pytest.raises(ValueError) as exc:
        read_team_goals(tmp_path)
    assert _error(exc).endswith(NEWER_HDS)


def test_an_unknown_key_of_a_standard_says_to_update(tmp_path: Path) -> None:
    (tmp_path / st.STANDARD_FILE).write_text(
        '{"format": 1, "name": "Team", "future": 1}', encoding="utf-8"
    )
    with pytest.raises(st.StandardsError) as exc:
        st.read_standard(tmp_path)
    assert _error(exc).endswith(NEWER_HDS)


# ---- UPG-10: a team standard keeps what this version does not know ------------------------------
@pytest.fixture
def config(tmp_path: Path) -> Path:
    out = tmp_path / "project" / "config"
    shutil.copytree(EXAMPLE, out)
    return out


def _newer_standard(config: Path, std: Path) -> Path:
    """A standard saved here, then given a file of a later version and its `saved_with`."""
    st.apply(st.save_plan(config, std, "Team", today=DAY))
    folder = std / "Team"
    (folder / "routing.json").write_text('{"future": true}\n', encoding="utf-8")
    manifest = json.loads((folder / st.STANDARD_FILE).read_text(encoding="utf-8"))
    manifest["saved_with"] = "99.0.0"
    (folder / st.STANDARD_FILE).write_text(json.dumps(manifest), encoding="utf-8")
    return folder


def test_save_with_replace_keeps_a_file_this_version_does_not_know(
    config: Path, tmp_path: Path
) -> None:
    std = tmp_path / "standards"
    folder = _newer_standard(config, std)
    plan = st.save_plan(config, std, "Team", replace=True, today=DAY)
    st.apply(plan)
    assert (folder / "routing.json").read_text(encoding="utf-8") == '{"future": true}\n'
    text = "\n".join(plan.lines)
    assert "Team/routing.json: kept from the old standard" in text
    assert "saved with HDS 99.0.0" in text and "update HDS on this PC" in text


def test_save_with_replace_names_a_known_file_it_leaves_out(config: Path, tmp_path: Path) -> None:
    std = tmp_path / "standards"
    st.apply(st.save_plan(config, std, "Team", today=DAY))
    gone = st.team_files(config)[0]
    (config / gone).unlink()
    plan = st.save_plan(config, std, "Team", replace=True, today=DAY)
    assert f"Team/{gone.as_posix()}: removed (not in the config folder)" in plan.lines


def test_apply_names_a_file_it_does_not_take(config: Path, tmp_path: Path) -> None:
    std = tmp_path / "standards"
    _newer_standard(config, std)
    target = tmp_path / "other" / "config"
    plan = st.apply_plan(std, "Team", target, today=DAY)
    text = "\n".join(plan.lines)
    assert "routing.json: not taken" in text and "update HDS on this PC" in text
    assert target / "routing.json" not in plan.writes


def test_apply_of_a_standard_saved_before_the_team_goals_says_so(
    config: Path, tmp_path: Path
) -> None:
    std = tmp_path / "standards"
    st.apply(st.save_plan(config, std, "Team", today=DAY))
    manifest_path = std / "Team" / st.STANDARD_FILE
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["saved_with"] = "6.40.1"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    plan = st.apply_plan(std, "Team", tmp_path / "other" / "config", today=DAY)
    assert any("6.40.1" in line and "proposal.json" in line for line in plan.lines)
