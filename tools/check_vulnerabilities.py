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

The SBOM of a release package (tools/gen_sbom.py --package) also lists the native parts. A
component is compared by its package URL: pkg:pypi with the PyPI advisories, pkg:deb/ubuntu by its
Ubuntu source package and version with the Ubuntu advisories of osv.dev (ecosystem
"Ubuntu:24.04:LTS", Debian version order). Other components (pkg:generic: Python, the Windows
Graphviz and its DLLs, OpenSSL) have no advisory database here: they are listed as not scanned.
A PyPI advisory that affects a component is a finding. An Ubuntu advisory is a finding when Ubuntu
has a fixed version that the package does not hold (rebuild the package on an updated computer);
an Ubuntu advisory without a fix (Ubuntu has not fixed it, or has decided not to) is listed as
"no fix yet" and is not a finding (AUD-45).

Database format: a JSON file holding one advisory, a list of advisories, or {"advisories": [...]};
a folder of such *.json files; or a .zip of them (the all.zip of osv.dev). Give --db more than
once for more databases. An advisory is either OSV
    {"id", "summary", "affected": [{"package": {"ecosystem": "PyPI", "name"},
                                    "versions": [...],
                                    "ranges": [{"type": "ECOSYSTEM", "events":
                                        [{"introduced": "0"}, {"fixed": "1.2"}]}]}]}
or the short form {"id", "package", "versions": [...], "specifier": "<1.2,>=1.0", "summary"}.

Accepted advisories (ACCEPTED below): an advisory that the maintainer has judged and accepted for
one exact package version, with the reason written down. It is listed as ACCEPTED with its reason
and does not stop the release. Only that advisory (by its id or an alias) on that package at that
version is accepted: a newer or older version, another package or any other advisory is a finding
as before. Remove an entry when the package is updated.

Usage: python tools/check_vulnerabilities.py [--sbom FILE] [--db FILE|DIR|ZIP ...] [--json]
  Without --sbom the SBOM is made from the installed distributions (tools/gen_sbom.py).
Exit code: 0 nothing found (or only accepted advisories), 1 a component is affected, 2 not
checked (no database, or an input is unusable).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote

from gen_sbom import build_sbom
from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.version import InvalidVersion, Version
from runtime_deps import norm

NOT_CHECKED = "not checked: no advisory database given (--db FILE); nothing was compared"
NOT_CHECKED_EXIT = 2

# (advisory id, normalised PyPI name, exact version) -> the reason it is accepted. Keep this list
# short, give each entry its reason and decision date, and remove it when the package moves on.
ACCEPTED: dict[tuple[str, str, str], str] = {
    ("GHSA-rr9w-vmjp-9cg9", "pillow", "13.0.0"): (
        "accepted by the maintainer on 2026-12-26 for release 6.38.0: rated moderate; Pillow's "
        "ImageMath can crash on an integer division or modulo of INT32_MIN by -1, and neither "
        "hds nor src/wireviz uses PIL.ImageMath (tests/test_accepted_advisories.py checks this); "
        "every Pillow version up to 13.0.0 is affected and no fixed version exists yet: update "
        "Pillow and remove this entry when one is published"
    ),
}


def _version(text: str) -> Version | None:
    try:
        return Version(text)
    except InvalidVersion:
        return None


def components(sbom: dict[str, Any]) -> list[tuple[str, str]]:
    """(normalised name, version) of the main component and of every PyPI component."""
    return sorted({(name, version) for eco, name, version in scanned(sbom) if eco == "PyPI"})


def _ecosystem(comp: dict[str, Any]) -> tuple[str, str, str] | None:
    """(OSV ecosystem, package name, version) by which a component is scanned, or None."""
    ref = str(comp.get("purl") or "")
    version = str(comp.get("version") or "")
    if not ref or ref.startswith("pkg:pypi/"):
        return ("PyPI", norm(comp["name"]), version) if comp.get("name") and version else None
    if ref.startswith("pkg:deb/ubuntu/"):
        query = parse_qs(ref.partition("?")[2])
        m = re.fullmatch(r"ubuntu-(\d+\.\d+)", (query.get("distro") or [""])[0])
        props = {p.get("name"): p.get("value") for p in comp.get("properties", [])}
        source = props.get("hds:deb-source") or unquote(ref.split("/")[2].split("@")[0])
        source_version = props.get("hds:deb-source-version") or version
        if m and source and source_version:
            return f"Ubuntu:{m.group(1)}:LTS", str(source), str(source_version)
    return None


def scanned(sbom: dict[str, Any]) -> list[tuple[str, str, str]]:
    """(ecosystem, name, version) of each component that an advisory database covers."""
    out = set()
    main = sbom.get("metadata", {}).get("component")
    for comp in ([main] if main else []) + list(sbom.get("components", [])):
        key = _ecosystem(comp)
        if key:
            out.add(key)
    return sorted(out)


def not_scanned(sbom: dict[str, Any]) -> list[str]:
    """`name version` of each component that no advisory database here covers."""
    return sorted(
        f"{c.get('name')} {c.get('version', '')}".strip()
        for c in sbom.get("components", [])
        if _ecosystem(c) is None
    )


def _json_files(path: Path) -> Iterator[tuple[str, bytes]]:
    if path.is_dir():
        for f in sorted(path.rglob("*.json")):
            yield str(f), f.read_bytes()
    elif zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            for name in sorted(z.namelist()):
                if name.endswith(".json"):
                    yield f"{path}:{name}", z.read(name)
    else:
        yield str(path), path.read_bytes()


def load_db(
    path: Path, wanted: set[tuple[str, str]] | None = None, seen: set[str] | None = None
) -> list[dict[str, Any]]:
    """The advisories of a database. With `wanted` ((ecosystem, name) pairs), only the OSV
    advisories that name one of them (the Ubuntu dump holds about 80,000 advisories). `seen`
    gets the ecosystem of each advisory (a short-form advisory is PyPI)."""
    advisories: list[dict[str, Any]] = []
    total = 0
    for _where, raw in _json_files(path):
        data = json.loads(raw)
        if isinstance(data, dict) and "advisories" in data:
            data = data["advisories"]
        for a in data if isinstance(data, list) else [data]:
            if not isinstance(a, dict) or not a.get("id"):
                raise ValueError(f"an advisory without an id: {str(a)[:120]}")
            total += 1
            if seen is not None:
                seen.update(
                    str(x.get("package", {}).get("ecosystem", "PyPI"))
                    for x in a.get("affected", [])
                )
                if "affected" not in a:
                    seen.add("PyPI")
            if (
                wanted is not None
                and "affected" in a
                and not any(
                    (str(x.get("package", {}).get("ecosystem", "PyPI")), _pkg_name(x)) in wanted
                    for x in a["affected"]
                )
            ):
                continue
            advisories.append(a)
    if not total:
        raise ValueError(f"{path} holds no advisories")
    return [a for a in advisories if not a.get("withdrawn")]


def _pkg_name(aff: dict[str, Any]) -> str:
    pkg = aff.get("package", {})
    eco = str(pkg.get("ecosystem", "PyPI"))
    name = str(pkg.get("name", ""))
    return norm(name) if eco == "PyPI" else name


# ---- Debian version order (deb-version(7)), for the Ubuntu advisories ---------------------------
def _order(c: str) -> int:
    if c == "~":
        return -1
    if c.isdigit():
        return 0
    if c.isalpha():
        return ord(c)
    return ord(c) + 256


def _compare_part(a: str, b: str) -> int:
    while a or b:
        a_text = re.match(r"\D*", a).group()  # type: ignore[union-attr]
        b_text = re.match(r"\D*", b).group()  # type: ignore[union-attr]
        a, b = a[len(a_text) :], b[len(b_text) :]
        for i in range(max(len(a_text), len(b_text))):
            ca = _order(a_text[i]) if i < len(a_text) else 0
            cb = _order(b_text[i]) if i < len(b_text) else 0
            if ca != cb:
                return -1 if ca < cb else 1
        a_num = re.match(r"\d*", a).group()  # type: ignore[union-attr]
        b_num = re.match(r"\d*", b).group()  # type: ignore[union-attr]
        a, b = a[len(a_num) :], b[len(b_num) :]
        if int(a_num or 0) != int(b_num or 0):
            return -1 if int(a_num or 0) < int(b_num or 0) else 1
    return 0


def deb_compare(a: str, b: str) -> int:
    """-1, 0 or 1 as the Debian version a is older than, equal to or newer than b."""

    def split(v: str) -> tuple[int, str, str]:
        epoch, _, rest = v.partition(":") if ":" in v else ("0", "", v)
        upstream, _, revision = rest.rpartition("-") if "-" in rest else (rest, "", "0")
        return int(epoch or 0), upstream, revision

    ea, ua, ra = split(a)
    eb, ub, rb = split(b)
    if ea != eb:
        return -1 if ea < eb else 1
    return _compare_part(ua, ub) or _compare_part(ra, rb)


def _deb_state(version: str, aff: dict[str, Any]) -> str | None:
    """ "fixable", "no fix" or None (not affected) for a Debian version and an OSV entry."""
    affected = version in [str(x) for x in aff.get("versions", [])]
    fixable = False
    for rng in aff.get("ranges", []):
        if rng.get("type") != "ECOSYSTEM":
            continue
        inside, fixed_after = False, False
        for event in rng.get("events", []):
            if "introduced" in event:
                start = str(event["introduced"])
                inside = start == "0" or deb_compare(version, start) >= 0
                fixed_after = False
            elif "fixed" in event and inside:
                if deb_compare(version, str(event["fixed"])) >= 0:
                    inside = False
                else:
                    fixed_after = True
            elif "last_affected" in event and inside:
                if deb_compare(version, str(event["last_affected"])) > 0:
                    inside = False
        if inside:
            affected = True
            fixable = fixable or fixed_after
    if not affected:
        return None
    return "fixable" if fixable else "no fix"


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


def accepted_reason(finding: dict[str, str], adv: dict[str, Any] | None = None) -> str | None:
    """The reason when a finding is an accepted advisory (ACCEPTED), else None. The advisory
    matches by its id or one of its aliases; the package and the version must match exactly."""
    ids = {finding["id"]} | {str(a) for a in (adv or {}).get("aliases", [])}
    for (adv_id, name, version), reason in ACCEPTED.items():
        if adv_id in ids and finding["package"] == name and finding["version"] == version:
            return reason
    return None


def split_accepted(
    found: list[dict[str, str]], advisories: list[dict[str, Any]]
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """(findings that stop the release, accepted findings with their "reason")."""
    by_id = {str(a["id"]): a for a in advisories}
    stop, accepted = [], []
    for f in found:
        reason = accepted_reason(f, by_id.get(f["id"]))
        if reason is None:
            stop.append(f)
        else:
            accepted.append({**f, "reason": reason})
    return stop, accepted


def check(sbom: dict[str, Any], advisories: list[dict[str, Any]]) -> list[dict[str, str]]:
    """The findings: PyPI advisories that affect a component, and Ubuntu advisories with a fixed
    version that the package does not hold."""
    return check_all(sbom, advisories)[0]


def check_all(
    sbom: dict[str, Any], advisories: list[dict[str, Any]]
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """(findings, Ubuntu advisories that affect a component and have no fix yet)."""
    found, unfixed = [], []

    def item(adv: dict[str, Any], name: str, version: str) -> dict[str, str]:
        return {"id": str(adv["id"]), "package": name, "version": version,
                "summary": str(adv.get("summary") or adv.get("details", ""))[:200]}  # fmt: skip

    for eco, name, version in scanned(sbom):
        for adv in advisories:
            if eco == "PyPI":
                if _affects(adv, name, version):
                    found.append(item(adv, name, version))
                continue
            states = {
                _deb_state(version, aff)
                for aff in adv.get("affected", [])
                if aff.get("package", {}).get("ecosystem") == eco
                and aff.get("package", {}).get("name") == name
            }
            if "fixable" in states:
                found.append(item(adv, name, version))
            elif "no fix" in states:
                unfixed.append(item(adv, name, version))

    def key(f: dict[str, str]) -> tuple[str, str]:
        return f["package"], f["id"]

    return sorted(found, key=key), sorted(unfixed, key=key)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Offline check of the SBOM against advisories")
    ap.add_argument("--sbom", type=Path, help="CycloneDX JSON (default: made from this Python)")
    ap.add_argument(
        "--db",
        type=Path,
        action="append",
        help="local advisory database: a JSON file, a "
        "folder or a .zip; give it again for another database",
    )
    ap.add_argument("--json", action="store_true", help="print JSON")
    args = ap.parse_args(argv)
    if not args.db:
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
        keys = scanned(sbom)
        if not keys:
            raise ValueError("the SBOM lists no components")
        wanted = {(eco, name) for eco, name, _v in keys}
        advisories: list[dict[str, Any]] = []
        seen: set[str] = set()
        for db in args.db:
            if not db.exists():
                raise FileNotFoundError(f"advisory database {db} not found")
            advisories += load_db(db, wanted, seen)
        # a component whose ecosystem no database covers is not checked: a failure, not a pass
        uncovered = sorted({eco for eco, _n, _v in keys} - seen)
        if uncovered:
            raise ValueError(f"no database has advisories for {', '.join(uncovered)}")
        found, unfixed = check_all(sbom, advisories)
        found, accepted = split_accepted(found, advisories)
    except (OSError, ValueError) as exc:
        print(f"check_vulnerabilities: not checked: {exc}", file=sys.stderr)
        return NOT_CHECKED_EXIT
    n = len(keys)
    skipped = not_scanned(sbom)
    dbs = ", ".join(str(d) for d in args.db)
    if args.json:
        status = "affected" if found else "no known vulnerabilities"
        print(json.dumps({"status": status, "components": n, "advisories": len(advisories),
                          "found": found, "accepted": accepted, "no_fix_yet": unfixed,
                          "not_scanned": skipped},
                         indent=2))  # fmt: skip
    else:
        for f in found:
            print(f"AFFECTED {f['package']} {f['version']}: {f['id']} {f['summary']}".rstrip())
        for f in accepted:
            print(f"ACCEPTED {f['package']} {f['version']}: {f['id']} ({f['reason']})")
        for f in unfixed:
            print(f"NO FIX YET {f['package']} {f['version']}: {f['id']}")
        for s in skipped:
            print(f"NOT SCANNED {s} (no advisory database for it here)")
        print(
            f"{n} components checked against {len(advisories)} advisories in {dbs}: "
            + (f"{len(found)} known vulnerabilities" if found else "no known vulnerabilities")
            + (f"; {len(accepted)} accepted (see ACCEPTED)" if accepted else "")
            + (f"; {len(unfixed)} without a fix from Ubuntu yet" if unfixed else "")
            + (f"; {len(skipped)} components not scanned" if skipped else "")
        )
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
