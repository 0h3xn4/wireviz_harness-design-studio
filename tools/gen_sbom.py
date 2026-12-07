# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A CycloneDX 1.5 SBOM (JSON) of the runtime dependencies of `wireviz` (with hds and the `gui`
extra), from the metadata of the installed distributions. No network.

The output is deterministic: components and dependencies are sorted by name, there is no
timestamp unless SOURCE_DATE_EPOCH is set, and the serial number is derived from the content.

Usage: python tools/gen_sbom.py [-o FILE] [--no-extras] [--allow-missing]
Exit code: 0 written, 1 a runtime dependency is not installed (the SBOM would be incomplete).
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
import uuid
from pathlib import Path
from typing import Any

from collect_licences import ALIASES, ALLOWED, _tokens
from runtime_deps import DEFAULT_EXTRAS, licence_of, norm, runtime_closure

SPEC_VERSION = "1.5"
# Valid SPDX ids (upper case): the allowed ones ("BSD", a classifier, is not an SPDX id) and the
# other ids that runtime dependencies use as an alternative (PySide6: ... OR GPL-2.0-only OR ...)
SPDX_IDS = (ALLOWED - {"BSD"}) | {
    s.upper()
    for s in (
        "GPL-2.0-only", "GPL-2.0-or-later", "LGPL-2.1-only", "LGPL-2.1-or-later",
        "AGPL-3.0-only", "AGPL-3.0-or-later", "EPL-2.0", "0BSD", "CC0-1.0", "Unlicense",
    )
}  # fmt: skip
OPERATORS = {"AND", "OR", "(", ")"}


def purl(name: str, version: str) -> str:
    return f"pkg:pypi/{norm(name)}@{version}"


def licences(text: str) -> list[dict[str, Any]]:
    """The CycloneDX licence choice: an SPDX expression when every id is known, else a name."""
    if not text:
        return []
    text = ALIASES.get(" ".join(text.split()).upper(), text)
    ids = [t for t in _tokens(text) if t.upper() not in OPERATORS]
    if ids and all(t.upper() in SPDX_IDS for t in ids):
        return [{"expression": text}]
    return [{"license": {"name": text}}]


def _component(dist: Any) -> dict[str, Any]:
    name, version = dist.metadata["Name"], dist.version
    comp: dict[str, Any] = {
        "type": "library",
        "bom-ref": purl(name, version),
        "name": name,
        "version": version,
        "purl": purl(name, version),
    }
    lic = licences(licence_of(dist))
    if lic:
        comp["licenses"] = lic
    summary = (dist.metadata.get("Summary") or "").strip()
    if summary:
        comp["description"] = summary
    return comp


def build_sbom(extras: tuple[str, ...] = DEFAULT_EXTRAS) -> tuple[dict[str, Any], list[str]]:
    closure = runtime_closure(extras=extras)
    root_key = norm(closure.root.metadata["Name"])
    root = _component(closure.root)
    root["type"] = "application"
    refs = {k: purl(d.metadata["Name"], d.version) for k, d in closure.dists.items()}
    components = [_component(closure.dists[k]) for k in closure.names() if k != root_key]
    dependencies = [
        {"ref": refs[k], "dependsOn": [refs[n] for n in closure.edges.get(k, [])]}
        for k in closure.names()
    ]
    metadata: dict[str, Any] = {
        "tools": {"components": [{"type": "application", "name": "tools/gen_sbom.py"}]},
        "component": root,
        "properties": [{"name": "extras", "value": ",".join(extras) or "none"}],
    }
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    if epoch and epoch.isdigit():
        stamp = datetime.datetime.fromtimestamp(int(epoch), tz=datetime.timezone.utc)
        metadata["timestamp"] = stamp.strftime("%Y-%m-%dT%H:%M:%SZ")
    body = {"metadata": metadata, "components": components, "dependencies": dependencies}
    serial = uuid.uuid5(uuid.NAMESPACE_URL, json.dumps(body, sort_keys=True))
    sbom = {
        "bomFormat": "CycloneDX",
        "specVersion": SPEC_VERSION,
        "serialNumber": f"urn:uuid:{serial}",
        "version": 1,
        **body,
    }
    return sbom, closure.missing


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="CycloneDX SBOM of the runtime dependencies")
    ap.add_argument("-o", "--output", type=Path, help="the JSON file (default: standard output)")
    ap.add_argument("--no-extras", action="store_true", help="without the `gui` extra")
    ap.add_argument(
        "--allow-missing", action="store_true", help="write it even if a dependency is missing"
    )
    args = ap.parse_args(argv)
    sbom, missing = build_sbom(() if args.no_extras else DEFAULT_EXTRAS)
    for m in missing:
        print(f"gen_sbom: {m} is required but not installed", file=sys.stderr)
    if missing and not args.allow_missing:
        return 1
    text = json.dumps(sbom, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {args.output} ({len(sbom['components'])} components)")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
