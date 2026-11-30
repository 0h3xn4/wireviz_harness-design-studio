# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The Interface Control Document (docs/ICD.md, D-273) names what the program has: every command,
every environment variable of the tool, the version numbers of its formats and the counts it
gives. A change of an interface that leaves the ICD behind fails here."""

import re
from pathlib import Path

from harness_design_studio import api
from harness_design_studio.cli.main import build_parser
from harness_design_studio.core.extensions import registry
from harness_design_studio.core.extensions import schema as ext_schema
from harness_design_studio.core.model.project import SCHEMA_VERSION
from harness_design_studio.core.outputs import build, exports, provenance

ROOT = Path(__file__).resolve().parents[1]
ICD = (ROOT / "docs" / "ICD.md").read_text(encoding="utf-8")


def _commands() -> set[str]:
    parser = build_parser()
    sub = next(a for a in parser._actions if a.__class__.__name__ == "_SubParsersAction")
    return {str(name) for name in sub.choices or {}}


def test_every_command_is_in_the_icd_and_the_count_is_right() -> None:
    commands = _commands()
    missing = [c for c in sorted(commands) if f"`{c}`" not in ICD]
    assert not missing, f"commands not in docs/ICD.md: {missing}"
    assert f"The command line has {len(commands)} commands." in ICD


def test_every_environment_variable_of_the_tool_is_in_the_icd() -> None:
    names: set[str] = set()
    for folder in (ROOT / "src" / "harness_design_studio", ROOT / "packaging"):
        for path in folder.rglob("*.py"):
            names |= set(re.findall(r'"(HARNESS_[A-Z_]+)"', path.read_text(encoding="utf-8")))
    assert names, "no environment variable found"
    missing = sorted(n for n in names if f"`{n}`" not in ICD)
    assert not missing, f"environment variables not in docs/ICD.md: {missing}"


def test_the_version_numbers_in_the_icd_are_those_of_the_code() -> None:
    assert f'`"schema_version": {SCHEMA_VERSION}`' in ICD
    assert f"format {SCHEMA_VERSION}" in ICD
    assert f"`API_VERSION` = {api.API_VERSION}" in ICD
    assert f"`PLUGIN_API_VERSION` {registry.PLUGIN_API_VERSION}" in ICD
    assert f"`FORMAT_VERSION` {ext_schema.FORMAT_VERSION}" in ICD
    assert f'`"format": "{exports.JSON_FORMAT}"` and `"version": {exports.JSON_VERSION}`' in ICD
    assert (
        f'`"format": "{provenance.FORMAT}"` and `"format_version": {provenance.FORMAT_VERSION}`'
        in ICD
    )
    assert f'`"format": "{build.FORMAT}"`, `"format_version": {build.FORMAT_VERSION}`' in ICD


def test_the_count_of_api_functions_is_right() -> None:
    functions = [
        n
        for n in api.__all__
        if callable(getattr(api, n)) and getattr(api, n).__class__.__name__ == "function"
    ]
    assert f"The module has {len(functions)} functions." in ICD
    missing = [f for f in functions if f"`{f}`" not in ICD]
    assert not missing, f"functions not in docs/ICD.md: {missing}"
