# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Compare the SBOM with a LOCAL advisory database. No network: the database is a file (or a
folder of files) that you downloaded yourself, for example the PyPI dump of osv.dev, unzipped.

Without --db nothing is compared: the tool says "not checked" and exits 2. A scan that cannot
run is a failure, never a pass: no database, an unreadable database, a database without
advisories or an unusable SBOM all exit 2. The release workflow (.github/workflows/release.yml)
runs this tool on the SBOM of each platform with the PyPI database of osv.dev, which the workflow
downloads before (the tool itself downloads nothing). Withdrawn advisories (OSV "withdrawn") are
not compared.

Database format: a JSON file holding one advisory, a list of advisories, or {"advisories": [...]};
or a folder of such *.json files. An advisory is either OSV
    {"id", "summary", "affected": [{"package": {"ecosystem": "PyPI", "name"},
                                    "versions": [...],
                                    "ranges": [{"type": "ECOSYSTEM", "events":
                                        [{"introduced": "0"}, {"fixed": "1.2"}]}]}]}
or the short form {"id", "package", "versions": [...], "specifier": "<1.2,>=1.0", "summary"}.

Usage: python tools/check_vulnerabilities.py [--sbom FILE] [--db FILE|DIR] [--json]
  Without --sbom the SBOM is made from the installed distributions (tools/gen_sbom.py).
Exit code: 0 nothing found, 1 a component is affected, 2 not checked (no database, or an
input is unusable).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from gen_sbom import build_sbom
from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.version import InvalidVersion, Version
from runtime_deps import norm

NOT_CHECKED = "not checked: no advisory database given (--db FILE); nothing was compared"
NOT_CHECKED_EXIT = 2


def _version(text: str) -> Version | None:
    try:
        return Version(text)
    except InvalidVersion:
        return None


def components(sbom: dict[str, Any]) -> list[tuple[str, str]]:
    """(normalised name, version) of the main component and of every component."""
    out = []
    main = sbom.get("metadata", {}).get("component")
    for comp in ([main] if main else []) + list(sbom.get("components", [])):
        if comp.get("name") and comp.get("version"):
            out.append((norm(comp["name"]), str(comp["version"])))
    return sorted(set(out))


def load_db(path: Path) -> list[dict[str, Any]]:
    files = sorted(path.rglob("*.json")) if path.is_dir() else [path]
    advisories: list[dict[str, Any]] = []
    for f in files:
        data = json.loads(f.read_text(encoding="utf-8"))
        if isinstance(data, dict) and "advisories" in data:
            data = data["advisories"]
        advisories += data if isinstance(data, list) else [data]
    for a in advisories:
        if not isinstance(a, dict) or not a.get("id"):
            raise ValueError(f"an advisory without an id: {str(a)[:120]}")
    if not advisories:
        raise ValueError(f"{path} holds no advisories")
    return [a for a in advisories if not a.get("withdrawn")]


def _in_ranges(version: str, ranges: list[dict[str, Any]]) -> bool:
    v = _version(version)
    if v is None:
        return False
    for rng in ranges:
        if rng.get("type") not in ("ECOSYSTEM", "SEMVER", "PEP440"):
            continue
        affected = False
        for event in rng.get("events", []):
            if "introduced" in event:
                start = event["introduced"]
                affected = start == "0" or ((sv := _version(start)) is not None and v >= sv)
            elif "fixed" in event and affected:
                fv = _version(event["fixed"])
                if fv is not None and v >= fv:
                    affected = False
            elif "last_affected" in event and affected:
                lv = _version(event["last_affected"])
                if lv is not None and v > lv:
                    affected = False
        if affected:
            return True
    return False


def _affects(adv: dict[str, Any], name: str, version: str) -> bool:
    if "package" in adv and isinstance(adv["package"], str):  # the short form
        if norm(adv["package"]) != name:
            return False
        if version in [str(x) for x in adv.get("versions", [])]:
            return True
        spec = adv.get("specifier")
        v = _version(version)
        if spec and v is not None:
            try:
                return v in SpecifierSet(spec)
            except InvalidSpecifier as exc:
                raise ValueError(f"{adv['id']}: bad specifier {spec!r}") from exc
        return False
    for aff in adv.get("affected", []):  # OSV
        pkg = aff.get("package", {})
        if pkg.get("ecosystem", "PyPI") != "PyPI" or norm(pkg.get("name", "")) != name:
            continue
        if version in [str(x) for x in aff.get("versions", [])]:
            return True
        if _in_ranges(version, aff.get("ranges", [])):
            return True
    return False


def check(sbom: dict[str, Any], advisories: list[dict[str, Any]]) -> list[dict[str, str]]:
    found = []
    for name, version in components(sbom):
        for adv in advisories:
            if _affects(adv, name, version):
                found.append(
                    {
                        "id": str(adv["id"]),
                        "package": name,
                        "version": version,
                        "summary": str(adv.get("summary", "")),
                    }
                )
    return sorted(found, key=lambda f: (f["package"], f["id"]))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Offline check of the SBOM against advisories")
    ap.add_argument("--sbom", type=Path, help="CycloneDX JSON (default: made from this Python)")
    ap.add_argument("--db", type=Path, help="local advisory database: a JSON file or a folder")
    ap.add_argument("--json", action="store_true", help="print JSON")
    args = ap.parse_args(argv)
    if args.db is None:
        print(json.dumps({"status": "not checked", "reason": NOT_CHECKED}) if args.json
              else NOT_CHECKED)  # fmt: skip
        return NOT_CHECKED_EXIT
    try:
        if args.sbom:
            sbom = json.loads(args.sbom.read_text(encoding="utf-8"))
            if sbom.get("bomFormat") != "CycloneDX":
                raise ValueError(f"{args.sbom} is not a CycloneDX SBOM")
        else:
            sbom, _missing = build_sbom()
        if not components(sbom):
            raise ValueError("the SBOM lists no components")
        if not args.db.exists():
            raise FileNotFoundError(f"advisory database {args.db} not found")
        advisories = load_db(args.db)
        found = check(sbom, advisories)
    except (OSError, ValueError) as exc:
        print(f"check_vulnerabilities: not checked: {exc}", file=sys.stderr)
        return NOT_CHECKED_EXIT
    n = len(components(sbom))
    if args.json:
        status = "affected" if found else "no known vulnerabilities"
        print(json.dumps({"status": status, "components": n, "advisories": len(advisories),
                          "found": found}, indent=2))  # fmt: skip
    else:
        for f in found:
            print(f"AFFECTED {f['package']} {f['version']}: {f['id']} {f['summary']}".rstrip())
        print(
            f"{n} components checked against {len(advisories)} advisories in {args.db}: "
            + (f"{len(found)} known vulnerabilities" if found else "no known vulnerabilities")
        )
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
