# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Helpers of the DRC tests: a real WireViz .yml fixture, parsed through `hds.adapter`, with a
sidecar and a config folder written for the test. All numbers are EXAMPLE values for the tests,
not engineering values."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from hds.adapter import load_harness, parse_harness
from hds.drc import DrcReport, Finding, run_drc

FIX = Path(__file__).parent / "fixtures"
DRC = FIX / "drc"


def check(
    tmp_path: Path,
    yml: str = "lead.yml",
    meta: dict[str, Any] | None = None,
    config: dict[str, dict[str, Any]] | None = None,
) -> DrcReport:
    """Run the DRC on fixture `yml` (in tests/fixtures/drc, or `bench.yml`), with `meta` as its
    sidecar (for `bench.yml`, None means its own `bench.meta.yaml`) and `config` (file name ->
    JSON object) as its config folder (None: no folder)."""
    path = FIX / yml if yml == "bench.yml" else DRC / yml
    meta_path = tmp_path / "harness.meta.yaml"
    meta_path.write_text(yaml.safe_dump(meta or {}), encoding="utf-8")
    if yml == "bench.yml" and meta is None:  # the bench lead's own sidecar
        meta_path = FIX / "bench.meta.yaml"
    config_dir = None
    if config is not None:
        config_dir = tmp_path / "config"
        config_dir.mkdir(exist_ok=True)
        for name, data in config.items():
            (config_dir / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")
    return run_drc(load_harness(path, meta_path=meta_path, config_dir=config_dir))


def check_text(
    tmp_path: Path,
    yml: str,
    meta: dict[str, Any] | None = None,
    config: dict[str, dict[str, Any]] | None = None,
) -> DrcReport:
    """`check` for a harness given as the text of a WireViz .yml (written to `tmp_path`)."""
    path = tmp_path / "harness.yml"
    path.write_text(yml, encoding="utf-8")
    meta_path = tmp_path / "harness.meta.yaml"
    meta_path.write_text(yaml.safe_dump(meta or {}), encoding="utf-8")
    config_dir = None
    if config is not None:
        config_dir = tmp_path / "config"
        config_dir.mkdir(exist_ok=True)
        for name, data in config.items():
            (config_dir / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")
    return run_drc(load_harness(path, meta_path=meta_path, config_dir=config_dir))


def reviewed(**files: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Config files a person has reviewed (`"placeholder": false`)."""
    return {name: {"placeholder": False, **data} for name, data in files.items()}


def hits(report: DrcReport, rule_id: str) -> list[Finding]:
    return [f for f in report.findings if f.rule_id == rule_id]


def targets(report: DrcReport, rule_id: str) -> list[str]:
    return [f.target for f in hits(report, rule_id)]


def skipped(report: DrcReport, rule_id: str) -> list[str]:
    return [n.reason for n in report.not_checked if n.rule_id == rule_id]


def pins(**by_connector: dict[str, dict[str, Any]]) -> dict[str, Any]:
    return {"pins": by_connector}


def test_the_drc_fixtures_are_pure_wireviz() -> None:
    """Each fixture parses with upstream WireViz and holds only WireViz keys at the top."""
    for path in sorted(DRC.glob("*.yml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        assert set(data) <= {"metadata", "connectors", "cables", "connections"}, path
        parse_harness(path)


def test_a_check_without_sidecar_or_config_runs(tmp_path: Path) -> None:
    report = check(tmp_path)
    assert report.harness == "lead"
    assert report.not_checked
