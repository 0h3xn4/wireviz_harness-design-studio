# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Harness kinds that take a box connector alone (roadmap R141, HF5-28).

`box-connector-shared` (R85) counts the harness kinds that take a box connector alone: by
default the models (FM, EM, a model of `config/types.json`) and no other kind. A team marks its
own choice in `config/types.json` with `alone_on_box` on a harness kind (or a model): `true` on
its Bench kind gives the warning when two Bench harnesses are planned onto one flight connector;
`false` on a model stops it. The key is set in the Types window (a tick) or with `types
kind-alone`, and a rename of the kind carries it.

The devices and connectors are EXAMPLE data (tests/fixtures/project, the flatsat example), not a
real design."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from test_box_connector_shared import _edit, project  # noqa: F401  (the fixture)

from hds import types_edit
from hds.adapter import load_harness
from hds.block_verify import verify
from hds.blocks import FILE_NAME, load_blocks
from hds.cli import main
from hds.connection_list import load_views
from hds.drc import RULES, run_drc
from hds.vocabulary import (
    SHIPPED,
    TypesError,
    dump_types,
    from_dict,
    load_types,
    types_json_schema,
    with_alone_on_box,
)

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
CODE = "box-connector-shared"


def _types(folder: Path, data: dict[str, object]) -> None:
    (folder / "config").mkdir(exist_ok=True)
    (folder / "config" / "types.json").write_text(json.dumps(data), encoding="utf-8")


def _shared(folder: Path) -> list[tuple[str, str]]:
    d = load_blocks(folder / FILE_NAME)
    result = verify(d, load_views(folder))
    return [(f.target, f.message) for f in result.findings if f.code == CODE]


def _hits(path: Path) -> list[tuple[str, str]]:
    report = run_drc(load_harness(path))
    return [(f.target, f.message) for f in report.findings if f.rule_id == CODE]


@pytest.fixture
def bench(project: Path) -> Path:  # noqa: F811  (the fixture of test_box_connector_shared)
    """W001 and W003 are Bench harnesses on PCDU J3; the project knows the kind Bench."""
    _edit(project, "W001.meta.yaml", "harness: {kind: FM}", "harness: {kind: Bench}")
    _edit(project, "W003.meta.yaml", "harness: {kind: FM}", "harness: {kind: Bench}")
    _types(project, {"harness_kinds": {"Bench": {"name": "bench cable"}}})
    return project


# ---- the defaults -----------------------------------------------------------------------------
def test_by_default_models_count_and_other_kinds_do_not() -> None:
    assert [k for k in SHIPPED.kind_keys() if SHIPPED.alone_on_box(k)] == [
        "FM",
        "EM",
        "QM",
        "Flatsat",
    ]
    assert not SHIPPED.alone_on_box("TVAC")
    assert not SHIPPED.alone_on_box(None)
    t = from_dict({"models": {"PFM": {}}, "harness_kinds": {"Bench": {}}})
    assert t.alone_on_box("PFM") and not t.alone_on_box("Bench")


def test_without_the_key_two_bench_harnesses_on_one_box_connector_pass(bench: Path) -> None:
    assert _shared(bench) == []
    assert _hits(bench / "W003.yml") == []


# ---- a team marks its own kinds -----------------------------------------------------------------
def test_a_kind_marked_alone_on_box_is_counted(bench: Path) -> None:
    _types(bench, {"harness_kinds": {"Bench": {"name": "bench cable", "alone_on_box": True}}})
    message = (
        "PCDU J3 takes W001 and W003, both Bench: a box connector takes one plug, so only one of "
        "them can be mated."
    )
    assert _shared(bench) == [("PCDU J3", message)]
    assert _hits(bench / "W003.yml") == [
        (
            "X9",
            "PCDU J3 takes X9 of this harness and W001 X6, both Bench: a box connector takes one "
            "plug, so only one of them can be mated.",
        )
    ]


def test_a_model_marked_false_is_not_counted(project: Path) -> None:  # noqa: F811
    """A team whose FM harnesses are mated one at a time on purpose turns the warning off."""
    assert _hits(project / "W003.yml")  # FM counts by default
    _types(project, {"harness_kinds": {"FM": {"alone_on_box": False}}})
    assert _shared(project) == []
    assert _hits(project / "W003.yml") == []
    _types(project, {"models": {"FM": {"alone_on_box": False}}})  # on the model works too
    assert _hits(project / "W003.yml") == []


def test_the_kind_entry_wins_over_the_model_entry() -> None:
    t = from_dict(
        {"models": {"FM": {"alone_on_box": False}}, "harness_kinds": {"FM": {"alone_on_box": True}}}
    )
    assert t.alone_on_box("FM")


def test_the_rule_text_names_the_setting() -> None:
    rule = next(r for r in RULES if r.id == CODE)
    assert "Takes a box connector alone" in rule.why and "Takes a box connector alone" in rule.fix
    assert "alone_on_box" in rule.why


def test_the_flatsat_example_with_bench_marked_stays_clean(tmp_path: Path) -> None:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    path = folder / "config" / "types.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["harness_kinds"]["Bench"]["alone_on_box"] = True
    path.write_text(json.dumps(data), encoding="utf-8")
    d = load_blocks(folder / FILE_NAME)
    views = load_views(folder)
    assert not [f for f in verify(d, views).findings if f.code == CODE]


# ---- the file ---------------------------------------------------------------------------------
def test_a_wrong_value_is_refused_with_its_path() -> None:
    with pytest.raises(TypesError, match=r"harness_kinds\.Bench\.alone_on_box"):
        from_dict({"harness_kinds": {"Bench": {"alone_on_box": "yes"}}})
    with pytest.raises(TypesError, match=r"models\.PFM\.alone_on_box"):
        from_dict({"models": {"PFM": {"alone_on_box": 1}}})


def test_the_setter_writes_only_what_differs_from_the_default() -> None:
    t = from_dict({"harness_kinds": {"Bench": {}}})
    on = with_alone_on_box(t, "Bench", True)
    assert on.alone_on_box("Bench")
    assert json.loads(dump_types(on))["harness_kinds"]["Bench"] == {"alone_on_box": True}
    off = with_alone_on_box(on, "Bench", False)  # the default again: nothing written
    assert json.loads(dump_types(off))["harness_kinds"]["Bench"] == {}
    fm = with_alone_on_box(SHIPPED, "FM", False)
    assert json.loads(dump_types(fm)) == {"harness_kinds": {"FM": {"alone_on_box": False}}}
    assert dump_types(with_alone_on_box(fm, "FM", True)) == dump_types(SHIPPED)
    pfm = with_alone_on_box(from_dict({"models": {"PFM": {}}}), "PFM", False)
    assert json.loads(dump_types(pfm))["models"]["PFM"] == {"alone_on_box": False}
    assert from_dict(json.loads(dump_types(pfm))) == pfm  # read back the same
    with pytest.raises(TypesError, match="no harness kind"):
        with_alone_on_box(SHIPPED, "Bench", True)


def test_the_schema_knows_the_key() -> None:
    props = types_json_schema()["properties"]
    for section in ("models", "harness_kinds"):
        named = props[section]["additionalProperties"]["properties"]
        assert named["alone_on_box"]["type"] == "boolean"


def test_a_rename_of_the_kind_carries_it(bench: Path) -> None:
    _types(bench, {"harness_kinds": {"Bench": {"alone_on_box": True}}})
    plan = types_edit.plan_rename(bench, bench / "config", "harness_kinds", "Bench", "TestBench")
    types_edit.apply(plan)
    t = load_types(bench / "config")
    assert t.alone_on_box("TestBench") and t.kind("Bench") is None
    assert "TestBench" in (bench / "W003.meta.yaml").read_text(encoding="utf-8")
    assert _hits(bench / "W003.yml")  # still counted under its new name


# ---- the command line -------------------------------------------------------------------------
def test_types_kind_alone_sets_and_lists_it(
    bench: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["types", "kind-alone", "Bench", "yes", str(bench)]) == 0
    assert load_types(bench / "config").alone_on_box("Bench")
    assert _hits(bench / "W003.yml")
    capsys.readouterr()
    assert main(["types", "list", str(bench)]) == 0
    out = capsys.readouterr().out
    assert "  Bench: bench cable; takes a box connector alone" in out
    assert "  TVAC: thermal vacuum test harness (shipped)" in out
    assert "  FM: flight model harness; takes a box connector alone (shipped)" in out
    assert main(["types", "list", str(bench), "--json"]) == 0
    kinds = {k["key"]: k for k in json.loads(capsys.readouterr().out)["harness_kinds"]}
    assert kinds["Bench"]["alone_on_box"] is True and kinds["TVAC"]["alone_on_box"] is False
    assert main(["types", "kind-alone", "Bench", "no", str(bench)]) == 0
    assert not load_types(bench / "config").alone_on_box("Bench")
    assert main(["types", "add", "harness_kinds", "Rig", "--alone-on-box", str(bench)]) == 0
    assert load_types(bench / "config").alone_on_box("Rig")


def test_types_kind_alone_refuses_an_unknown_kind(
    bench: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["types", "kind-alone", "Bnech", "yes", str(bench)]) != 0
    assert "Bnech" in capsys.readouterr().err
    assert main(["types", "add", "block_types", "rig", "--alone-on-box", str(bench)]) != 0
