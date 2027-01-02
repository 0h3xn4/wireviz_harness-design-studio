# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Your own types (`hds.vocabulary`, `hds.types_edit`, command `types`): the shipped block types,
models, interface types and harness kinds are defaults, not a closed list. A project adds new
ones in `config/types.json`, a file may use a name that no list has (the check warns), and a
rename or a removal goes through the block diagram, the sidecars and the kind folders."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import yaml

from hds import schema, vocabulary
from hds.adapter import load_harness
from hds.block_outputs import list_rows, list_text, svg
from hds.blocks import FILE_NAME, BlocksError, Diagram, load_blocks
from hds.cli import main
from hds.config import ConfigError, check_config, load_config
from hds.meta import load_meta
from hds.ods.plan import harness_kind
from hds.types_edit import (
    TypesEditError,
    apply,
    plan_remove,
    plan_rename,
    rekind_text,
    uses,
)
from hds.vocabulary import (
    SHIPPED,
    TypesError,
    dump_types,
    from_dict,
    load_types,
    own_entries,
)

FIX = Path(__file__).parent / "fixtures"

DIAGRAM = """\
format: 1
title: New things (EXAMPLE)
blocks:
  Star tracker: {type: flight, models: [PFM, EM]}
  OBC: {type: flight, models: [PFM, EM]}
  Optical bench: {type: lab}
  Launcher adapter: {type: launcher, models: [PFM]}
interfaces:
- {id: IF-1, from: Star tracker, to: OBC, name: SpaceWire nominal, type: spacewire}
- {id: IF-2, from: Star tracker, to: Optical bench, name: Stimulus, type: optical}
- {id: IF-3, from: OBC, to: Launcher adapter, name: Separation, type: pyro}
"""

TYPES = {
    "block_types": {
        "lab": {"name": "lab instrument", "fill": "#f6e3ef", "stroke": "#8a2f5d"},
        "launcher": {"name": "launcher item", "models": True},
        "gse": {"hidden": True},
    },
    "models": {"PFM": {"name": "protoflight model"}},
    "interface_types": {
        "spacewire": {"name": "SpaceWire", "colour": "#0b7285", "width": 2.5, "dashes": []},
        "optical": {},
        "pyro": {"dashes": [2, 2]},
    },
    "harness_kinds": {"Vibration": {"name": "vibration test harness"}},
}


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A project folder with a block diagram of new names, a harness of the new kind PFM with
    a commented sidecar, and a config folder with config/types.json and a kind folder."""
    folder = tmp_path / "project"
    folder.mkdir()
    (folder / FILE_NAME).write_text(DIAGRAM, encoding="utf-8")
    shutil.copy(FIX / "bench.yml", folder / "W001.yml")
    side = yaml.safe_load((FIX / "bench.meta.yaml").read_text(encoding="utf-8")) or {}
    side.pop("harness", None)
    text = "# EXAMPLE sidecar: the comment must stay\nharness:\n  kind: PFM  # the model\n"
    rest = yaml.safe_dump(side, sort_keys=False)
    (folder / "W001.meta.yaml").write_text(text + rest, encoding="utf-8")
    config = folder / "config"
    config.mkdir()
    (config / "types.json").write_text(json.dumps(TYPES), encoding="utf-8")
    (config / "kinds" / "PFM").mkdir(parents=True)
    (config / "kinds" / "PFM" / "emc.json").write_text('{"placeholder": false}', "utf-8")
    return folder


# ---- the file format --------------------------------------------------------------------------


def test_a_diagram_may_use_names_that_no_list_has(tmp_path: Path) -> None:
    """Fails on 6.18: a block type, a model or an interface type that is not shipped was a read
    error ("give one of flight, egse, gse, facility")."""
    path = tmp_path / FILE_NAME
    path.write_text(DIAGRAM, encoding="utf-8")
    d = load_blocks(path)
    assert [b.type for b in d.blocks] == ["flight", "flight", "lab", "launcher"]
    codes = [(p.code, p.target) for p in d.check()]
    assert ("unknown-type", "Optical bench") in codes
    assert ("unknown-type", "Launcher adapter") in codes
    assert ("unknown-model", "Star tracker") in codes
    assert ("unknown-interface-type", "IF-1") in codes
    assert not [p for p in d.check() if p.severity == "error"]
    # a block of a type that no list has: models when it lists some
    assert d.needed_models(d.interface("IF-3")) == ("PFM",)  # type: ignore[arg-type]
    assert d.needed_models(d.interface("IF-2")) is None  # type: ignore[arg-type]
    picture = svg(d)  # drawn, with a colour of its own for each new type
    assert "lab" in picture and "spacewire" in picture
    assert vocabulary.fallback_block("lab").fill in picture


def test_the_types_of_the_project_name_colour_and_mean(project: Path) -> None:
    d = load_blocks(project / FILE_NAME)
    assert d.types.source == project / "config" / "types.json"
    assert not [p for p in d.check() if p.code.startswith("unknown")]
    assert d.needed_models(d.interface("IF-1")) == ("EM", "PFM")  # type: ignore[arg-type]
    assert d.needed_models(d.interface("IF-3")) == ("PFM",)  # type: ignore[arg-type]
    picture = svg(d)
    assert "lab instrument" in picture and "#f6e3ef" in picture and "#0b7285" in picture
    assert "SpaceWire" in picture  # the legend gives the text of the interface type
    rows = list_rows(d)
    assert rows[1][5] == "lab instrument"
    assert "launcher item; PFM" in list_text(d)
    # a type with models: false serves every model, so models there are an error
    bad = DIAGRAM.replace("Optical bench: {type: lab}", "Optical bench: {type: lab, models: [EM]}")
    (project / FILE_NAME).write_text(bad, encoding="utf-8")
    problems = load_blocks(project / FILE_NAME).check()
    assert [(p.code, p.message) for p in problems if p.severity == "error"] == [
        ("models-not-flight", "a lab instrument block serves every model; leave its models out.")
    ]


def test_a_type_with_models_and_none_listed_warns(project: Path) -> None:
    text = DIAGRAM.replace("{type: launcher, models: [PFM]}", "{type: launcher}")
    (project / FILE_NAME).write_text(text, encoding="utf-8")
    problems = load_blocks(project / FILE_NAME).check()
    msg = next(p.message for p in problems if p.code == "no-models")
    assert "(FM, EM, QM, Flatsat, PFM)" in msg


def test_hidden_names_are_not_offered_but_still_read(project: Path) -> None:
    types = load_types(project / "config")
    assert "gse" not in [t.key for t in types.offered_block_types()]
    assert "gse" in [t.key for t in types.offered_block_types(["gse"])]
    assert types.is_block_type("gse")
    (project / FILE_NAME).write_text(DIAGRAM.replace("{type: lab}", "{type: gse}"), "utf-8")
    d = load_blocks(project / FILE_NAME)
    assert not [p for p in d.check() if p.code == "unknown-type"]


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        ({"colours": {}}, "types.json.colours: unknown key"),
        ({"block_types": []}, "block_types: give an object of names"),
        ({"block_types": {"lab": {"fill": "red"}}}, "block_types.lab.fill: give a colour"),
        ({"block_types": {"lab": {"models": "yes"}}}, "block_types.lab.models: give true"),
        ({"block_types": {" lab": {}}}, "give a name that is not empty"),
        ({"block_types": {"lab": {"size": 3}}}, "block_types.lab.size: unknown key"),
        ({"models": {"P/FM": {}}}, "models.P/FM: give a name .*folder name"),
        ({"models": {".PFM": {}}}, "does not start with a dot"),
        ({"interface_types": {"x": {"width": 0}}}, "width: give a number above 0"),
        ({"interface_types": {"x": {"dashes": 3}}}, "dashes: give a list of lengths"),
        ({"harness_kinds": {"V": {"name": ""}}}, "harness_kinds.V.name: give a text"),
    ],
)
def test_the_types_file_is_strict(raw: object, message: str) -> None:
    with pytest.raises(TypesError, match=message):
        from_dict(raw)


def test_a_broken_types_file_names_itself(project: Path) -> None:
    (project / "config" / "types.json").write_text("{", encoding="utf-8")
    with pytest.raises(BlocksError, match=r"^config/types.json, line 1"):
        load_blocks(project / FILE_NAME)
    with pytest.raises(ConfigError, match=r"^types.json, line 1"):
        load_config(project / "config")


def test_the_file_of_the_types_reads_back_the_same() -> None:
    types = from_dict(TYPES)
    assert from_dict(json.loads(dump_types(types))) == types
    assert own_entries(SHIPPED) == {}
    assert own_entries(types)["block_types"]["gse"] == {"hidden": True}
    assert own_entries(types)["interface_types"]["optical"] == {}
    assert "PFM" in types.kind_keys() and "Vibration" in types.kind_keys()
    assert types.kind_name("PFM") == "protoflight model harness"
    assert types.kind_name("TVAC") == "thermal vacuum test harness"


def test_the_schemas_follow_the_reader() -> None:
    jsonschema = pytest.importorskip("jsonschema")
    s = vocabulary.types_json_schema()
    jsonschema.Draft202012Validator.check_schema(s)
    v = jsonschema.Draft202012Validator(s)
    assert list(v.iter_errors(TYPES)) == []
    for bad in ({"colours": {}}, {"block_types": {"lab": {"fill": "red"}}}):
        assert list(v.iter_errors(bad))
    blocks = jsonschema.Draft202012Validator(schema.blocks_schema())
    assert list(blocks.iter_errors(yaml.safe_load(DIAGRAM))) == []
    assert schema.config_file(schema.TYPES) in schema.schemas()


# ---- harness kinds ----------------------------------------------------------------------------


def test_a_harness_may_have_a_kind_of_the_project(project: Path) -> None:
    """Fails on 6.18: the sidecar refused every kind but FM, EM, QM, Flatsat and TVAC."""
    assert load_meta(project / "W001.meta.yaml").harness.kind == "PFM"
    view = load_harness(project / "W001.yml", config_dir=project / "config")
    assert view.config.kind == "PFM"
    assert view.config.files["emc"].source == "kinds/PFM/emc.json"
    assert harness_kind(view) == "PFM (protoflight model harness)"
    assert check_config(project / "config") == [project / "config" / "kinds" / "PFM" / "emc.json"]


def test_a_kind_that_the_project_does_not_know_is_refused(project: Path) -> None:
    (project / "config" / "types.json").unlink()
    with pytest.raises(ConfigError, match="PFM: unknown harness kind; the kinds are FM, EM"):
        load_config(project / "config", "PFM")
    with pytest.raises(ConfigError, match="kinds/PFM: not a kind folder"):
        check_config(project / "config")
    with pytest.raises(ConfigError, match="A new kind goes into config/types.json"):
        load_config(project / "config", "fm")


def test_the_project_views_read_a_harness_of_a_project_kind(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Fails on 6.19.0: the readers that take no config folder (the project views of `blocks
    verify`, `wires --project` and the project report, `diff`, and the harnesses of an inline
    chain) checked the kind against the shipped kinds only, so a harness of a kind of
    config/types.json ("PFM") stopped them with "PFM: unknown harness kind". Without a config
    folder there is no project to know the kinds from: the kind is read as it is, and a config
    folder still refuses a kind it does not know."""
    from hds.connection_list import load_views

    view = load_harness(project / "W001.yml")  # no config folder
    assert view.meta.harness.kind == "PFM" and view.config.kind == "PFM"
    assert [name for name, _ in load_views(project)] == ["W001.yml"]
    assert main(["blocks", "verify", str(project)]) in (0, 1)
    assert "unknown harness kind" not in capsys.readouterr().err
    assert main(["wires", "--project", str(project)]) == 0
    assert main(["diff", str(project / "W001.yml"), str(project / "W001.yml")]) == 0
    assert "unknown harness kind" not in capsys.readouterr().err
    (project / "config" / "types.json").unlink()
    with pytest.raises(ConfigError, match="PFM: unknown harness kind"):
        load_harness(project / "W001.yml", config_dir=project / "config")


# ---- rename and remove ------------------------------------------------------------------------


def test_a_rename_of_a_model_goes_through_every_file(project: Path) -> None:
    config = project / "config"
    side_before = (project / "W001.meta.yaml").read_text(encoding="utf-8")
    plan = plan_rename(project, config, "models", "PFM", "PFM2")
    assert plan.lines[:3] == [
        "config/types.json: written",
        f"{FILE_NAME}: 3 items changed",
        "W001.meta.yaml: harness.kind PFM -> PFM2",
    ]
    assert plan.lines[3] == "config/kinds/PFM/ -> config/kinds/PFM2/"
    apply(plan)
    types = load_types(config)
    assert types.model("PFM") is None and types.model("PFM2").name == "protoflight model"  # type: ignore[union-attr]
    d = load_blocks(project / FILE_NAME)
    assert d.block("OBC").models == ("PFM2", "EM")  # type: ignore[union-attr]
    assert not [p for p in d.check() if p.code.startswith("unknown")]
    side = (project / "W001.meta.yaml").read_text(encoding="utf-8")
    assert side == side_before.replace("kind: PFM  #", "kind: PFM2  #")  # only the value
    assert (config / "kinds" / "PFM2" / "emc.json").is_file()
    assert not (config / "kinds" / "PFM").exists()
    view = load_harness(project / "W001.yml", config_dir=config)
    assert view.config.kind == "PFM2" and view.config.files["emc"].kind == "PFM2"
    assert (project / f"{FILE_NAME}.bak").is_file()  # the old diagram is kept


def test_a_rename_of_a_shipped_name_hides_it_and_copies_it(project: Path) -> None:
    config = project / "config"
    apply(plan_rename(project, config, "block_types", "flight", "spacecraft"))
    types = load_types(config)
    flight = types.block_type("flight")
    new = types.block_type("spacecraft")
    assert flight.hidden and flight.shipped
    assert (new.name, new.models, new.fill, new.shipped) == (
        "flight unit",
        True,
        flight.fill,
        False,
    )
    d = load_blocks(project / FILE_NAME)
    assert d.block("OBC").type == "spacecraft"  # type: ignore[union-attr]
    assert d.needed_models(d.interface("IF-1")) == ("EM", "PFM")  # type: ignore[arg-type]
    apply(plan_rename(project, config, "interface_types", "data", "bus"))
    assert load_types(config).interface_type("bus").name == "bus"


def test_a_rename_onto_a_name_that_is_there_makes_one(project: Path) -> None:
    config = project / "config"
    apply(plan_rename(project, config, "interface_types", "pyro", "discrete"))
    d = load_blocks(project / FILE_NAME)
    assert d.interface("IF-3").type == "discrete"  # type: ignore[union-attr]
    assert load_types(config).is_interface_type("pyro") is False


def test_a_rename_back_onto_a_shipped_name_shows_it_again(project: Path) -> None:
    """REC-14: a shipped type renamed and then renamed back is the shipped type again, shown in
    the Add menu, not a hidden entry that the person has to find under Edit… > Hidden."""
    config = project / "config"
    apply(plan_rename(project, config, "block_types", "flight", "spacecraft"))
    assert load_types(config).block_type("flight").hidden
    plan = plan_rename(project, config, "block_types", "spacecraft", "flight")
    apply(plan)
    types = load_types(config)
    assert not types.block_type("flight").hidden
    assert not types.is_block_type("spacecraft")
    own = json.loads((config / "types.json").read_text(encoding="utf-8"))["block_types"]
    assert "flight" not in own and "spacecraft" not in own  # as before the first rename
    assert load_blocks(project / FILE_NAME).block("OBC").type == "flight"  # type: ignore[union-attr]


def test_a_rename_of_a_kind_folder_onto_another_is_refused(project: Path) -> None:
    (project / "config" / "kinds" / "EM").mkdir()
    with pytest.raises(TypesEditError, match="both exist; merge their files by hand"):
        plan_rename(project, project / "config", "models", "PFM", "EM")


def test_a_name_in_use_is_removed_only_with_a_replacement(project: Path) -> None:
    config = project / "config"
    assert uses(project, config, "block_types", "lab") == [f"{FILE_NAME}: block Optical bench"]
    with pytest.raises(TypesEditError, match="lab is still used .*Optical bench"):
        plan_remove(project, config, "block_types", "lab")
    apply(plan_remove(project, config, "block_types", "lab", "egse"))
    assert load_blocks(project / FILE_NAME).block("Optical bench").type == "egse"  # type: ignore[union-attr]
    assert load_types(config).is_block_type("lab") is False
    apply(plan_remove(project, config, "harness_kinds", "Vibration"))  # used nowhere
    assert load_types(config).kind("Vibration") is None
    apply(plan_remove(project, config, "block_types", "facility"))  # shipped: hidden
    assert load_types(config).block_type("facility").hidden


def test_the_sidecar_rewrite_keeps_everything_else() -> None:
    text = 'harness: {label: "W1 (EXAMPLE)", kind: FM, implements: [IF-1]}\n# end\n'
    assert rekind_text(text, "FM", "PFM") == text.replace("kind: FM", "kind: PFM")
    assert rekind_text(text, "EM", "PFM") is None
    assert rekind_text(text, "FM", "Model: 2") == text.replace("kind: FM", 'kind: "Model: 2"')
    assert yaml.safe_load(rekind_text(text, "FM", "Model: 2") or "")["harness"]["kind"] == (
        "Model: 2"
    )


# ---- the command ------------------------------------------------------------------------------


def test_the_command_lists_adds_renames_and_removes(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["types", "list", str(project)]) == 0
    out = capsys.readouterr().out
    assert "  lab: lab instrument; serves every model" in out
    assert "  PFM: protoflight model harness" in out
    assert main(["types", "list", str(project), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["own"] == own_entries(load_types(project / "config"))
    assert main(["types", "add", "models", "STM", str(project), "--name", "structural model"]) == 0
    assert load_types(project / "config").model("STM").name == "structural model"  # type: ignore[union-attr]
    assert main(["types", "add", "block_types", "rover", str(project), "--models"]) == 0
    assert load_types(project / "config").block_type("rover").models
    assert main(["types", "rename", "models", "PFM", "PFM2", str(project), "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "W001.meta.yaml: harness.kind PFM -> PFM2" in out and "dry run" in out
    assert load_meta(project / "W001.meta.yaml").harness.kind == "PFM"
    assert main(["types", "remove", "block_types", "lab", str(project)]) == 1
    assert "lab is still used" in capsys.readouterr().err
    code = main(["types", "remove", "block_types", "lab", str(project), "--replace-with", "gse"])
    assert code == 0
    assert load_blocks(project / FILE_NAME).block("Optical bench").type == "gse"  # type: ignore[union-attr]


def test_blocks_verify_takes_a_model_of_the_project(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["blocks", "verify", str(project), "--model", "PFM"]) in (0, 1)
    assert "--model" not in capsys.readouterr().err
    assert main(["blocks", "verify", str(project), "--model", "XM"]) == 2
    assert "--model: give one of FM, EM, QM, Flatsat, PFM" in capsys.readouterr().err


def test_an_empty_diagram_keeps_its_types() -> None:
    types = from_dict(TYPES)
    d = Diagram(types=types)
    assert d.part([]).types is types
