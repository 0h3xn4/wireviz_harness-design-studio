# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A CycloneDX 1.5 SBOM (JSON) of the runtime dependencies of `hds` (with WireViz and the `gui`
extra), from the metadata of the installed distributions; with --package also the native parts
that a release package holds (AUD-45): Python, Graphviz, and on Linux each Ubuntu package whose
library the package bundles (from LICENSES/components.json, which tools/freeze.py writes). No
network.

The output is deterministic: components and dependencies are sorted by name, there is no
timestamp unless SOURCE_DATE_EPOCH is set, and the serial number is derived from the content.

Usage: python tools/gen_sbom.py [-o FILE] [--no-extras] [--allow-missing] [--package FILE]
                                [--strict]
  --package: a .tar.gz, .zip or .deb release package, or the frozen folder itself
  --strict: every component must have an SPDX licence expression (the release uses it)
Exit code: 0 written, 1 a runtime dependency is not installed (the SBOM would be incomplete) or,
with --strict, a component has no SPDX licence expression (the SBOM is written all the same).
"""

from __future__ import annotations

import argparse
import datetime
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import uuid
import zipfile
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
        # the native parts of the packages (tools/freeze.py WINDOWS_GV_LICENCES, components.json)
        "EPL-1.0", "MPL-1.1", "LGPL-2.0-or-later", "FTL", "Zlib", "libpng-2.0", "bzip2-1.0.6",
        "HPND-sell-variant", "PCRE2-exception",
        # the native parts of the wheels and the freeze (LIC-06: ICU, Mesa with LLVM, the
        # PyInstaller bootloader)
        "Unicode-3.0", "NCSA", "Bootloader-exception",
        # the Ubuntu packages and the pillow.libs libraries (VAL3-06:
        # packaging/licences/native-licences.toml, each id checked on the SPDX list 3.28)
        "AFL-2.1", "BSD-1-Clause", "GPL-2.0-only", "HPND-sell-variant", "IJG", "LGPL-2.1-only",
        "Libpng", "libpng-1.6.35", "libpng-2.0", "libselinux-1.0", "libtiff", "MIT-Modern-Variant",
        "MIT-open-group", "NTP", "TCL", "TekHVC", "X11", "X11-no-permit-persons", "bzip2-1.0.6",
    )
}  # fmt: skip
OPERATORS = {"AND", "OR", "WITH", "(", ")"}


def purl(name: str, version: str) -> str:
    return f"pkg:pypi/{norm(name)}@{version}"


def licences(text: str) -> list[dict[str, Any]]:
    """The CycloneDX licence choice: an SPDX expression when every id is known, else a name."""
    if not text:
        return []
    text = ALIASES.get(" ".join(text.split()).upper(), text)
    ids = [t for t in _tokens(text) if t.upper() not in OPERATORS]
    if ids and all(t.upper() in SPDX_IDS or t.startswith("LicenseRef-") for t in ids):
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


COMPONENTS_JSON = "LICENSES/components.json"


def read_components(package: Path) -> dict[str, Any]:
    """LICENSES/components.json of a release package (.tar.gz, .zip, .deb) or frozen folder."""
    name = package.name
    data: bytes | None = None
    if package.is_dir():
        data = (package / COMPONENTS_JSON).read_bytes()
    elif name.endswith(".zip"):
        with zipfile.ZipFile(package) as z:
            member = next((n for n in z.namelist() if n.endswith("/" + COMPONENTS_JSON)), None)
            data = z.read(member) if member else None
    elif name.endswith((".tar.gz", ".tar")):
        with tarfile.open(package) as tf:
            m = next((m for m in tf.getmembers() if m.name.endswith("/" + COMPONENTS_JSON)), None)
            f = tf.extractfile(m) if m else None
            data = f.read() if f else None
    elif name.endswith(".deb"):
        raw = subprocess.run(["dpkg-deb", "--fsys-tarfile", str(package)], capture_output=True,
                             check=True).stdout  # fmt: skip
        with tarfile.open(fileobj=io.BytesIO(raw)) as tf:
            m = next((m for m in tf.getmembers() if m.name.endswith("/" + COMPONENTS_JSON)), None)
            f = tf.extractfile(m) if m else None
            data = f.read() if f else None
    if data is None:
        raise ValueError(f"{package} holds no {COMPONENTS_JSON}")
    parsed = json.loads(data)
    if not isinstance(parsed, dict) or parsed.get("format") != "hds-native-components":
        raise ValueError(f"{package}: {COMPONENTS_JSON} is not an hds-native-components file")
    return parsed


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9.+-]+", "-", name.lower()).strip("-")


def native_component(comp: dict[str, Any], distro: str) -> dict[str, Any]:
    """The CycloneDX component of one entry of components.json."""
    name, version = str(comp["name"]), str(comp.get("version") or "")
    if comp.get("kind") == "deb":
        ref = f"pkg:deb/ubuntu/{name}@{version}?arch=amd64&distro={distro}"
        props = [{"name": "hds:deb-source", "value": str(comp.get("source", name))},
                 {"name": "hds:deb-source-version", "value": str(comp.get("source_version",
                                                                         version))}]  # fmt: skip
    else:
        ref = f"pkg:generic/{_slug(name)}" + (f"@{version}" if version else "")
        props = []
    out: dict[str, Any] = {"type": "library", "bom-ref": ref, "name": name, "purl": ref}
    if version:
        out["version"] = version
    lic = licences(str(comp.get("licence", "")))
    if lic:
        out["licenses"] = lic
    files = [str(f) for f in comp.get("files", [])]
    if files:
        props.append({"name": "hds:files", "value": ", ".join(files)})
    # where the licence was read, and what that source does not settle (VAL3-06)
    for key, prop in (("licence_basis", "hds:licence-basis"), ("licence_note", "hds:licence-note")):
        if comp.get(key):
            props.append({"name": prop, "value": str(comp[key])})
    if comp.get("kind") == "deb":
        props.append({"name": "hds:licence-text", "value": f"LICENSES/ubuntu/{name}.copyright"})
    if props:
        out["properties"] = props
    return out


def build_sbom(
    extras: tuple[str, ...] = DEFAULT_EXTRAS, native: dict[str, Any] | None = None
) -> tuple[dict[str, Any], list[str]]:
    closure = runtime_closure(extras=extras)
    root_key = norm(closure.root.metadata["Name"])
    root = _component(closure.root)
    root["type"] = "application"
    refs = {k: purl(d.metadata["Name"], d.version) for k, d in closure.dists.items()}
    components = [_component(closure.dists[k]) for k in closure.names() if k != root_key]
    dependencies: list[dict[str, Any]] = [
        {"ref": refs[k], "dependsOn": [refs[n] for n in closure.edges.get(k, [])]}
        for k in closure.names()
    ]
    if native is not None:
        distro = str(native.get("distro") or "ubuntu")
        parts = sorted(
            (native_component(c, distro) for c in native.get("components", [])),
            key=lambda c: (c["purl"].split("/", 1)[0], c["name"].lower()),
        )
        components += parts
        for dep in dependencies:
            if dep["ref"] == refs[root_key]:
                dep["dependsOn"] = dep["dependsOn"] + [c["bom-ref"] for c in parts]
        dependencies += [{"ref": c["bom-ref"], "dependsOn": []} for c in parts]
    metadata: dict[str, Any] = {
        "tools": {"components": [{"type": "application", "name": "tools/gen_sbom.py"}]},
        "component": root,
        "properties": [{"name": "extras", "value": ",".join(extras) or "none"}],
    }
    if native is not None:
        metadata["properties"].append({"name": "platform", "value": str(native.get("platform"))})
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    if epoch and epoch.isdigit():
        stamp = datetime.datetime.fromtimestamp(int(epoch), tz=datetime.UTC)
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


def not_spdx(sbom: dict[str, Any]) -> list[str]:
    """The components whose licence is empty or a name, not an SPDX expression (VAL3-06): the
    release stops on them (--strict), as a tool that reads the SBOM would report them as unknown."""
    bad = []
    for comp in [sbom["metadata"]["component"], *sbom["components"]]:
        lic = comp.get("licenses") or []
        if not lic or any("expression" not in entry for entry in lic):
            shown = lic[0]["license"].get("name", "") if lic and "license" in lic[0] else ""
            bad.append(f"{comp['name']} {comp.get('version', '')}".strip() + f": {shown or 'none'}")
    return bad


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="CycloneDX SBOM of the runtime dependencies")
    ap.add_argument("-o", "--output", type=Path, help="the JSON file (default: standard output)")
    ap.add_argument("--no-extras", action="store_true", help="without the `gui` extra")
    ap.add_argument(
        "--allow-missing", action="store_true", help="write it even if a dependency is missing"
    )
    ap.add_argument("--package", type=Path, help="add the native parts of this release package")
    ap.add_argument(
        "--strict", action="store_true", help="exit 1 when a licence is not an SPDX expression"
    )
    args = ap.parse_args(argv)
    native = None
    if args.package:
        try:
            native = read_components(args.package)
        except (OSError, ValueError, subprocess.CalledProcessError) as exc:
            print(f"gen_sbom: {exc}", file=sys.stderr)
            return 1
    sbom, missing = build_sbom(() if args.no_extras else DEFAULT_EXTRAS, native)
    for m in missing:
        print(f"gen_sbom: {m} is required but not installed", file=sys.stderr)
    if missing and not args.allow_missing:
        return 1
    bad = not_spdx(sbom) if args.strict else []
    for line in bad:
        print(f"gen_sbom: no SPDX licence expression: {line}", file=sys.stderr)
    text = json.dumps(sbom, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {args.output} ({len(sbom['components'])} components)")
    else:
        sys.stdout.write(text)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
