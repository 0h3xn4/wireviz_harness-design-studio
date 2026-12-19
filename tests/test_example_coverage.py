# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The examples cover the tool, and a person can make each of them in the Workbench.

`docs/example_coverage.csv` maps each element of the tool to the example file that shows it, the
way to make it in the Workbench and the command that makes or uses it. An element is a key of a
file (`meta:connectors.*.joint`, `derating:ampacity_a_by_mm2`, `wireviz:cables.*.colors`), a
command (`cli:library import-kicad`) or an entry of a menu (`menu:add_splice`,
`system:copies`: tests/gui/test_example_coverage_gui.py) or a value that a key takes and that
the schema does not list as a key: a field or a named format of a connector label
(`label:{mpn}`, `label:mpn_harness_device_connector`, R100), or an option of a command that
makes an output of its own (`option:export --overview-pdf`, R102). These tests fail when:
- a key that the sidecar, the config files, the types or the block diagram may hold (their JSON
  Schemas, `hds.schema`) is not in the flatsat example, the complete one;
- an example holds a key that the list does not name with a way to make it in the Workbench
  (each element of each example must be one that a person makes in the tool);
- a command has no row, or a row names a file that is not there or an element that is gone;
- a `label:` row names no field or format of `hds.config`, or its example file does not hold it."""

from __future__ import annotations

import argparse
import csv
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml

from hds.cli import build_parser
from hds.config import LABEL_FIELDS, LABEL_FORMATS
from hds.example_copy import EXAMPLES
from hds.schema import schemas

ROOT = Path(__file__).resolve().parents[1]
LIST = ROOT / "docs" / "example_coverage.csv"
COMPLETE = "flatsat/"  # the example that shows every element
NONE = "-"  # a command or menu entry that makes no element of an example (Undo, Zoom, ...)
# The config files and the schema of each.
FILES = {
    "meta": "hds-meta.schema.json",
    "blocks": "hds-blocks.schema.json",
    **{
        n: f"hds-config-{n}.schema.json"
        for n in (
            *("derating", "emc", "segregation", "parts", "plan"),
            *("naming", "colours", "library", "types", "workmanship"),
        )
    },
}
# WireViz: the names of connectors, cables, authors and revisions are the person's own.
WV_NAMES = {("connectors",), ("cables",), ("metadata", "authors"), ("metadata", "revisions")}

Path_ = tuple[str, ...]


def rows() -> list[dict[str, str]]:
    return list(csv.DictReader(LIST.read_text(encoding="utf-8").splitlines()))


# ---- the elements of a file ----------------------------------------------------------------


def _resolve(node: Any, root: dict[str, Any]) -> Any:
    while isinstance(node, dict) and "$ref" in node:
        target: Any = root
        for part in node["$ref"].split("/")[1:]:
            target = target[part]
        node = target
    return node


def schema_paths(node: Any, root: dict[str, Any], prefix: Path_ = ()) -> set[Path_]:
    """The key paths that a schema allows; `*` for a name of the person, `[]` for a list item."""
    node = _resolve(node, root)
    out: set[Path_] = set()
    if not isinstance(node, dict) or len(prefix) > 10:
        return out
    for alt in ("anyOf", "oneOf", "allOf"):
        for a in node.get(alt, []):
            out |= schema_paths(a, root, prefix)
    for k, v in node.get("properties", {}).items():
        out.add((*prefix, k))
        out |= schema_paths(v, root, (*prefix, k))
    extra = [node.get("additionalProperties"), *node.get("patternProperties", {}).values()]
    for v in extra:
        if isinstance(v, dict):
            out |= schema_paths(v, root, (*prefix, "*"))
    if isinstance(node.get("items"), dict):
        out |= schema_paths(node["items"], root, (*prefix, "[]"))
    return out


def known_paths(kind: str) -> set[Path_]:
    root = schemas()[FILES[kind]]
    return schema_paths(root, root)


def _general(data: Any, known: set[Path_], prefix: Path_ = ()) -> set[Path_]:
    out: set[Path_] = set()
    if isinstance(data, dict):
        for k, v in data.items():
            p = (*prefix, str(k))
            p = p if p in known else (*prefix, "*")
            out.add(p)
            out |= _general(v, known, p)
    elif isinstance(data, list):
        for v in data:
            out |= _general(v, known, (*prefix, "[]"))
    return out


def _wireviz(data: Any, prefix: Path_ = ()) -> set[Path_]:
    out: set[Path_] = set()
    if isinstance(data, dict):
        for k, v in data.items():
            p = (*prefix, "*" if prefix in WV_NAMES else str(k))
            out.add(p)
            if p != ("connections",):  # the connection sets: names and pins of the person
                out |= _wireviz(v, p)
    elif isinstance(data, list):
        for v in data:
            if isinstance(v, (dict, list)):
                out |= _wireviz(v, (*prefix, "[]"))
    return out


def kind_of(path: Path) -> str | None:
    if path.name.endswith(".meta.yaml"):
        return "meta"
    if path.name == "system.blocks.yaml":
        return "blocks"
    if path.suffix == ".yml":
        return "wireviz"
    if path.name == "requirements.csv":
        return "requirements"
    if path.suffix == ".json" and path.stem in FILES:
        return path.stem
    return None


def elements_of(path: Path) -> set[str]:
    """The elements of an example file: `<kind>:<key path>`."""
    kind = kind_of(path)
    assert kind is not None, path
    text = path.read_text(encoding="utf-8")
    if kind == "requirements":
        return {f"requirements:{h}" for h in next(csv.reader(text.splitlines()))}
    data = json.loads(text) if path.suffix == ".json" else yaml.safe_load(text)
    paths = _wireviz(data) if kind == "wireviz" else _general(data, known_paths(kind))
    return {f"{kind}:" + ".".join(p) for p in paths}


def example_files() -> Iterator[Path]:
    """Every file of every example that holds elements (inputs/ holds files of other tools)."""
    for p in sorted(EXAMPLES.rglob("*")):
        if p.is_file() and "inputs" not in p.relative_to(EXAMPLES).parts and kind_of(p):
            yield p


def schema_elements() -> set[str]:
    return {f"{kind}:" + ".".join(p) for kind in FILES for p in known_paths(kind)}


def covering(element: str, listed: dict[str, dict[str, str]]) -> dict[str, str] | None:
    """The row of the element: the row with the longest element that is the element itself or
    a part of it (`meta:pins` covers `meta:pins.*.*.level`)."""
    kind, _, path = element.partition(":")
    parts = path.split(".") if path else []
    for n in range(len(parts), -1, -1):
        key = kind + (":" + ".".join(parts[:n]) if n else "")
        if key in listed:
            return listed[key]
    return None


def commands() -> list[str]:
    def subs(p: argparse.ArgumentParser) -> dict[str, argparse.ArgumentParser]:
        for a in p._actions:
            if isinstance(a, argparse._SubParsersAction):
                return dict(a.choices)
        return {}

    out = []
    for name, sp in subs(build_parser()).items():
        inner = subs(sp)
        out += [f"cli:{name} {n}" for n in inner] if inner else [f"cli:{name}"]
    return out


# ---- the tests ---------------------------------------------------------------------------------


def test_the_list_is_well_formed() -> None:
    listed = rows()
    assert listed and list(listed[0]) == ["element", "example", "workbench", "command"]
    names = [r["element"] for r in listed]
    assert len(names) == len(set(names)), "an element is listed twice"
    for r in listed:
        assert r["workbench"].strip(), r["element"]
        if r["example"] == NONE:
            assert r["element"].split(":")[0] in ("cli", "menu", "system"), r["element"]
            continue
        assert (EXAMPLES / r["example"]).exists(), r["example"]
        if not r["element"].startswith(("cli:", "option:", "menu:", "system:", "label:")):
            assert r["example"].startswith(COMPLETE), r["element"]


@pytest.mark.parametrize("path", list(example_files()), ids=lambda p: str(p.relative_to(EXAMPLES)))
def test_each_element_of_an_example_is_made_in_the_workbench(path: Path) -> None:
    listed = {r["element"]: r for r in rows()}
    missing = sorted(e for e in elements_of(path) if covering(e, listed) is None)
    assert missing == [], f"add a row to {LIST.name} with the way to make it in the Workbench"


def test_the_complete_example_shows_every_key_of_the_files() -> None:
    """Each key that a file may hold is in the flatsat, in the file that its row names."""
    listed = {r["element"]: r for r in rows()}
    of_file: dict[str, set[str]] = {}
    missing = []
    for element in sorted(schema_elements() | {e for p in example_files() for e in elements_of(p)}):
        row = covering(element, listed)
        if row is None:
            missing.append(f"{element}: no row")
            continue
        name = row["example"]
        if name not in of_file:
            of_file[name] = elements_of(EXAMPLES / name)
        if element not in of_file[name]:
            missing.append(f"{element}: not in {name}")
    assert missing == []


def test_each_command_has_a_row_and_no_row_names_a_gone_element() -> None:
    listed = [r["element"] for r in rows()]
    names = commands()
    assert [n for n in names if n not in listed] == []
    files = schema_elements() | {e for p in example_files() for e in elements_of(p)}
    kinds = {e.split(":")[0] for e in files}
    gone = [
        e
        for e in listed
        if not e.startswith(("menu:", "system:", "label:", "option:"))
        and e not in names
        and e not in kinds
        and not any(f == e or f.startswith(e + ".") for f in files)
    ]
    assert gone == []


def test_each_label_row_names_a_field_or_format_that_its_example_holds() -> None:
    """A field of a label pattern (`label:{mpn}`) or a named label format
    (`label:mpn_harness_device_connector`) is a value, not a key: its row names the flatsat file
    whose `label_format` holds it, so a person sees it at work there."""
    known = {"{" + f + "}" for f in LABEL_FIELDS} | set(LABEL_FORMATS)
    for r in rows():
        kind, _, name = r["element"].partition(":")
        if kind != "label":
            continue
        assert name in known, r["element"]
        assert r["example"].startswith(COMPLETE) and r["example"].endswith("plan.json"), r
        fmt = json.loads((EXAMPLES / r["example"]).read_text(encoding="utf-8"))["label_format"]
        assert name in fmt, (r["element"], fmt)


def options(command: str) -> set[str]:
    """The option strings of a command of the command line (`export`, `blocks export`)."""
    parser: argparse.ArgumentParser = build_parser()
    for word in command.split():
        sub = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
        parser = sub.choices[word]
    return {s for a in parser._actions for s in a.option_strings}


def test_each_option_row_names_an_option_of_its_command() -> None:
    """An `option:` row (`option:export --overview-pdf`) names an option that its command has,
    and its example and its command use it (R102)."""
    found = [r for r in rows() if r["element"].startswith("option:")]
    assert found
    for r in found:
        command, _, option = r["element"].removeprefix("option:").rpartition(" ")
        assert option in options(command), r["element"]
        assert option in r["command"] and r["example"].startswith(COMPLETE), r
