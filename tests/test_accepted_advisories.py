# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The accepted advisories of the release scan (tools/check_vulnerabilities.py ACCEPTED,
R-BLD-60, R-BLD-61): only the exact advisory, package and version is accepted, with its reason;
anything else still stops the release. The one accepted today (GHSA-rr9w-vmjp-9cg9, Pillow
ImageMath) is only safe while neither hds nor WireViz uses PIL.ImageMath."""

from __future__ import annotations

import ast
import importlib
import json
import re
import subprocess
import sys
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
PILLOW_ID = "GHSA-rr9w-vmjp-9cg9"


def _tool() -> ModuleType:
    if str(TOOLS) not in sys.path:
        sys.path.insert(0, str(TOOLS))
    return importlib.import_module("check_vulnerabilities")


def _sbom(tmp_path: Path, pillow: str) -> Path:
    path = tmp_path / f"sbom-{pillow}.json"
    path.write_text(
        json.dumps(
            {
                "bomFormat": "CycloneDX",
                "metadata": {"component": {"name": "harness-design-studio", "version": "6.38.0"}},
                "components": [
                    {"name": "pillow", "version": pillow, "purl": f"pkg:pypi/pillow@{pillow}"},
                    {"name": "PyYAML", "version": "6.0.3", "purl": "pkg:pypi/pyyaml@6.0.3"},
                ],
            }
        ),
        encoding="utf-8",
    )
    return path


def _osv(adv_id: str, package: str = "pillow", aliases: list[str] | None = None) -> dict:
    return {
        "id": adv_id,
        "aliases": aliases or [],
        "summary": "Pillow: ImageMath integer division and modulo can trigger a hardware exception",
        "affected": [
            {
                "package": {"ecosystem": "PyPI", "name": package},
                "ranges": [{"type": "ECOSYSTEM", "events": [{"introduced": "0"}]}],
            }
        ],
    }


def _scan(sbom: Path, db: list[dict], tmp_path: Path) -> subprocess.CompletedProcess[str]:
    path = tmp_path / "db.json"
    path.write_text(json.dumps(db), encoding="utf-8")
    return subprocess.run(
        [sys.executable, str(TOOLS / "check_vulnerabilities.py"), "--sbom", str(sbom),
         "--db", str(path), "--json"],
        capture_output=True, text=True, timeout=120, check=False,
    )  # fmt: skip


def test_the_pillow_advisory_on_13_0_0_is_accepted_with_its_reason(tmp_path: Path) -> None:
    proc = _scan(_sbom(tmp_path, "13.0.0"), [_osv(PILLOW_ID)], tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    out = json.loads(proc.stdout)
    assert out["status"] == "no known vulnerabilities" and out["found"] == []
    [acc] = out["accepted"]
    assert (acc["id"], acc["package"], acc["version"]) == (PILLOW_ID, "pillow", "13.0.0")
    assert "ImageMath" in acc["reason"] and "2026-12-26" in acc["reason"]


def test_the_text_output_names_the_accepted_advisory_and_its_reason(tmp_path: Path) -> None:
    db = tmp_path / "db.json"
    db.write_text(json.dumps([_osv(PILLOW_ID)]), encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, str(TOOLS / "check_vulnerabilities.py"),
         "--sbom", str(_sbom(tmp_path, "13.0.0")), "--db", str(db)],
        capture_output=True, text=True, timeout=120, check=False,
    )  # fmt: skip
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert re.search(rf"^ACCEPTED pillow 13\.0\.0: {PILLOW_ID} \(.*ImageMath", proc.stdout, re.M)
    assert "1 accepted" in proc.stdout and "AFFECTED" not in proc.stdout


def test_an_alias_of_the_accepted_advisory_is_accepted_too(tmp_path: Path) -> None:
    proc = _scan(_sbom(tmp_path, "13.0.0"), [_osv("PYSEC-2026-1", aliases=[PILLOW_ID])], tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert [a["id"] for a in json.loads(proc.stdout)["accepted"]] == ["PYSEC-2026-1"]


def test_the_same_advisory_on_another_pillow_version_still_stops(tmp_path: Path) -> None:
    for version in ("12.2.0", "13.0.1"):
        proc = _scan(_sbom(tmp_path, version), [_osv(PILLOW_ID)], tmp_path)
        assert proc.returncode == 1, (version, proc.stdout)
        out = json.loads(proc.stdout)
        assert [f["id"] for f in out["found"]] == [PILLOW_ID] and out["accepted"] == []


def test_another_advisory_on_pillow_or_another_package_still_stops(tmp_path: Path) -> None:
    db = [_osv(PILLOW_ID), _osv("GHSA-0000-0000-0000"), _osv(PILLOW_ID, package="pyyaml")]
    proc = _scan(_sbom(tmp_path, "13.0.0"), db, tmp_path)
    assert proc.returncode == 1, proc.stdout + proc.stderr
    out = json.loads(proc.stdout)
    assert out["status"] == "affected"
    assert sorted((f["package"], f["id"]) for f in out["found"]) == [
        ("pillow", "GHSA-0000-0000-0000"),
        ("pyyaml", PILLOW_ID),
    ]
    assert [(a["package"], a["id"]) for a in out["accepted"]] == [("pillow", PILLOW_ID)]


def test_each_accepted_entry_has_a_reason_and_names_a_pinned_version() -> None:
    """An entry ends with the pin: when packaging/constraints.txt moves the package on, this test
    fails until the entry is removed, so no acceptance outlives its version."""
    pins = dict(
        re.findall(r"^([A-Za-z0-9_.-]+)==(\S+)", (ROOT / "packaging" / "constraints.txt")
                   .read_text(encoding="utf-8"), re.M)
    )  # fmt: skip
    pins = {k.lower().replace("_", "-").replace(".", "-"): v for k, v in pins.items()}
    accepted = _tool().ACCEPTED
    assert accepted, "remove this test with the last accepted advisory"
    for (adv_id, name, version), reason in accepted.items():
        assert re.fullmatch(r"[A-Z]+-[\w-]+", adv_id) and len(reason) > 60, adv_id
        assert pins.get(name) == version, f"{adv_id}: {name} is pinned at {pins.get(name)}"


def test_neither_hds_nor_wireviz_uses_pil_imagemath() -> None:
    """GHSA-rr9w-vmjp-9cg9 can only crash a program that evaluates ImageMath expressions; it is
    accepted on that ground, so an ImageMath import or use anywhere in src/ fails here."""
    users = []
    for path in sorted((ROOT / "src").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, ast.ImportFrom):
                names = [f"{node.module}.{a.name}" for a in node.names]
            elif isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.Attribute):
                names = [node.attr]
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                names = [node.value]
            if any("ImageMath" in n for n in names):
                users.append(f"{path.relative_to(ROOT)}:{getattr(node, 'lineno', '?')}")
    assert users == []
