# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""`harness-design-studio schema`: JSON Schemas (draft 2020-12) of the sidecar and the config
files, made from the code that reads them, and a VS Code settings fragment with relative paths.

The schemas use a small set of keywords. `validate` below checks a value against them, so that
the test needs no network-capable package; with `jsonschema` installed, the schemas are also
checked against the draft itself."""

from __future__ import annotations

import dataclasses
import datetime
import json
import re
from pathlib import Path
from typing import Any

import pytest
import yaml

from hds import config, meta, schema
from hds.cli import main

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "src" / "hds" / "examples"
SIDECARS = sorted(
    [
        *EXAMPLES.glob("*.meta.yaml"),
        *(EXAMPLES / "project").glob("*.meta.yaml"),  # the example project (R32)
        ROOT / "tests" / "fixtures" / "bench.meta.yaml",
    ]
)
CONFIGS = sorted((EXAMPLES / "config").glob("*.json"))
KEYWORDS = {
    "$schema", "title", "description", "type", "enum", "const", "properties",
    "additionalProperties", "required", "items", "minItems", "maxItems", "minProperties",
    "propertyNames", "pattern", "minimum", "maximum", "exclusiveMinimum", "anyOf",
    "uniqueItems",
}  # fmt: skip
TYPES = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "boolean": lambda v: isinstance(v, bool),
    "null": lambda v: v is None,
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "integer": lambda v: (
        isinstance(v, (int, float)) and not isinstance(v, bool) and float(v).is_integer()
    ),
}


def validate(value: Any, s: dict[str, Any], path: str = "$") -> list[str]:
    """The errors of `value` against the schema `s` (the keywords of `KEYWORDS` only)."""
    unknown = set(s) - KEYWORDS
    assert not unknown, f"{path}: keyword {unknown} is not in the small set"
    errors: list[str] = []
    types = s.get("type")
    if types is not None:
        names = types if isinstance(types, list) else [types]
        if not any(TYPES[t](value) for t in names):
            return [f"{path}: not {types}"]
    if "enum" in s and value not in s["enum"]:
        errors.append(f"{path}: not one of {s['enum']}")
    if "const" in s and value != s["const"]:
        errors.append(f"{path}: not {s['const']}")
    if "anyOf" in s and all(validate(value, sub, path) for sub in s["anyOf"]):
        errors.append(f"{path}: no choice of anyOf fits")
    if isinstance(value, str) and "pattern" in s and not re.search(s["pattern"], value):
        errors.append(f"{path}: does not match {s['pattern']}")
    if TYPES["number"](value):
        if "minimum" in s and value < s["minimum"]:
            errors.append(f"{path}: below {s['minimum']}")
        if "maximum" in s and value > s["maximum"]:
            errors.append(f"{path}: above {s['maximum']}")
        if "exclusiveMinimum" in s and value <= s["exclusiveMinimum"]:
            errors.append(f"{path}: not above {s['exclusiveMinimum']}")
    if isinstance(value, list):
        if len(value) < s.get("minItems", 0) or len(value) > s.get("maxItems", len(value)):
            errors.append(f"{path}: wrong count of items")
        distinct = {json.dumps(v, sort_keys=True) for v in value}
        if s.get("uniqueItems") and len(distinct) < len(value):
            errors.append(f"{path}: an item is there twice")
        for i, item in enumerate(value):
            if "items" in s:
                errors += validate(item, s["items"], f"{path}[{i}]")
    if isinstance(value, dict):
        if len(value) < s.get("minProperties", 0):
            errors.append(f"{path}: too few keys")
        errors += [f"{path}: {k} is missing" for k in s.get("required", []) if k not in value]
        props = s.get("properties", {})
        for k, v in value.items():
            if "propertyNames" in s:
                errors += validate(k, s["propertyNames"], f"{path}.{k} (name)")
            if k in props:
                errors += validate(v, props[k], f"{path}.{k}")
            elif s.get("additionalProperties") is False:
                errors.append(f"{path}.{k}: unknown key")
            elif isinstance(s.get("additionalProperties"), dict):
                errors += validate(v, s["additionalProperties"], f"{path}.{k}")
    return errors


def as_editor_sees(value: Any) -> Any:
    """A YAML value as JSON: keys as text, a date as its text (YAML 1.2 has no date type)."""
    if isinstance(value, dict):
        return {str(k): as_editor_sees(v) for k, v in value.items()}
    if isinstance(value, list):
        return [as_editor_sees(v) for v in value]
    if isinstance(value, datetime.date):
        return value.isoformat()
    return value


@pytest.mark.parametrize("path", SIDECARS, ids=lambda p: p.name)
def test_the_sidecar_schema_accepts_the_repository_sidecars(path: Path) -> None:
    data = as_editor_sees(yaml.safe_load(path.read_text(encoding="utf-8")))
    assert validate(data, schema.meta_schema()) == []
    meta.Meta.from_dict(data)  # and the reader agrees


@pytest.mark.parametrize("path", CONFIGS, ids=lambda p: p.name)
def test_the_config_schemas_accept_the_example_config(path: Path) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    assert validate(data, schema.config_schema(path.stem)) == []


def test_the_schemas_reject_an_unknown_key_as_the_readers_do(tmp_path: Path) -> None:
    side = as_editor_sees(yaml.safe_load((EXAMPLES / "power_lead.meta.yaml").read_text()))
    bad = {**side, "connectors": {"J1": {"mating_device": "EXAMPLE"}}}
    assert validate(bad, schema.meta_schema()) == ["$.connectors.J1.mating_device: unknown key"]
    with pytest.raises(meta.MetaError, match="unknown field 'mating_device'"):
        meta.Meta.from_dict(bad)
    assert validate({**side, "notes": "x"}, schema.meta_schema()) == ["$.notes: unknown key"]
    for name in config.CONFIG_FILES:
        data = {"placeholder": True, "colour": "RD"}
        assert validate(data, schema.config_schema(name)) == ["$.colour: unknown key"]
        (tmp_path / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")
        with pytest.raises(config.ConfigError, match="colour: unknown key"):
            config.load_config(tmp_path)
        (tmp_path / f"{name}.json").unlink()
    lib = {"_library": {"name": "EXAMPLE", "owner": "EXAMPLE"}}
    assert validate(lib, schema.config_schema("parts")) == ["$._library.owner: unknown key"]


def test_the_schemas_have_the_keys_of_the_code() -> None:
    s = schema.meta_schema()
    assert list(s["properties"]) == list(meta.TOP_KEYS)
    records = {
        "connectors": meta.ConnectorMeta,
        "pins": meta.PinMeta,
        "wires": meta.WireMeta,
    }
    for key, cls in records.items():
        node = s["properties"][key]["additionalProperties"]
        if key != "connectors":
            node = node["additionalProperties"]
        assert list(node["properties"]) == [f.name for f in dataclasses.fields(cls)]
    for name in config.CONFIG_FILES:
        assert list(schema.config_schema(name)["properties"]) == list(config.file_keys(name))


@pytest.mark.parametrize(
    ("name", "data"),
    [
        ("derating", {"contact_current_factor": 1.5}),
        ("derating", {"max_mating_cycles": 0}),
        ("emc", {"shield_bonding": "pigtail"}),
        ("plan", {"label_format": "standard"}),
        ("naming", {"signal_map": {"A": " B"}}),
        ("parts", {"_library": {"date": "31.12.2026"}}),
        ("parts", {"_imports": [{"file": "p.csv", "sha256": "0" * 63}]}),
        ("parts", {"parts": {"EX-1": {"crimp_tool": ""}}}),
    ],
)
def test_a_value_that_the_code_refuses_is_refused_by_the_schema(
    name: str, data: dict[str, Any]
) -> None:
    assert validate(data, schema.config_schema(name))
    key = next(iter(data))
    check = config.CHECKS.get((name, key))
    if check is not None:
        assert not check.check(data[key])
    else:
        with pytest.raises(config.ConfigError):
            config.check_file(name, data)


def test_the_command_writes_the_schemas_and_a_vscode_fragment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    assert main(["schema", "--out", "editor/schemas"]) == 0
    out = tmp_path / "editor" / "schemas"
    names = sorted(p.name for p in out.iterdir())
    want = [schema.META_FILE, schema.SETTINGS_FILE]
    names_ = (*config.CONFIG_FILES, schema.LIBRARY, schema.TYPES, schema.PROPOSAL)
    want += [schema.config_file(n) for n in names_]
    want.append(schema.BLOCKS_FILE)
    want += [schema.INTERFACES_FILE]  # the JSON of wires --project (roadmap R16)
    assert names == sorted(want)
    assert capsys.readouterr().out.count("wrote ") == len(want)
    for name in want[:1] + want[2:]:
        data = json.loads((out / name).read_text(encoding="utf-8"))
        assert data["$schema"] == "https://json-schema.org/draft/2020-12/schema"
        assert data == schema.schemas()[name]
    settings = json.loads((out / schema.SETTINGS_FILE).read_text(encoding="utf-8"))
    assert settings["yaml.schemas"] == {
        "./editor/schemas/hds-meta.schema.json": ["*.meta.yaml"],
        "./editor/schemas/hds-blocks.schema.json": ["**/system.blocks.yaml"],
    }
    urls = {s["url"]: s["fileMatch"] for s in settings["json.schemas"]}
    assert urls["./editor/schemas/hds-config-naming.schema.json"] == [
        "**/config/naming.json",
        "**/config/kinds/*/naming.json",
    ]
    assert urls["./editor/schemas/hds-config-library.schema.json"] == ["**/config/library.json"]
    assert urls["./editor/schemas/hds-config-types.schema.json"] == ["**/config/types.json"]
    for url in [*urls, *settings["yaml.schemas"]]:
        assert (tmp_path / url).is_file() and not url.startswith(("/", "http"))
    before = {p.name: p.read_bytes() for p in out.iterdir()}
    assert main(["schema", "--out", "editor/schemas"]) == 0
    assert {p.name: p.read_bytes() for p in out.iterdir()} == before  # the same bytes


def test_the_schemas_are_valid_draft_2020_12() -> None:
    jsonschema = pytest.importorskip("jsonschema")  # not a dependency: checked where present
    for name, s in schema.schemas().items():
        jsonschema.Draft202012Validator.check_schema(s)
        for path in CONFIGS:
            if name == schema.config_file(path.stem):
                jsonschema.validate(json.loads(path.read_text(encoding="utf-8")), s)


def test_the_library_schema_agrees_with_the_library_loader(tmp_path: Path) -> None:
    s = schema.schemas()[schema.config_file(schema.LIBRARY)]
    good = {"placeholder": False, "folder": "../library"}
    assert validate(good, s) == []
    (tmp_path / config.LIBRARY_FILE).write_text(json.dumps(good), encoding="utf-8")
    assert config.library_folder(tmp_path) == tmp_path / "../library"
    for bad in ({"folder": "x", "owner": "EXAMPLE"}, {"folder": 3}, {"placeholder": "no"}):
        assert validate(bad, s), bad
        (tmp_path / config.LIBRARY_FILE).write_text(json.dumps(bad), encoding="utf-8")
        with pytest.raises(config.ConfigError):
            config.library_folder(tmp_path)
