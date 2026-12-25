# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The release bundle: one archive on the release page for everything but the packages, as in
Harness Design Studio 5.3.0.

    python tools/release_bundle.py info --platform linux|windows --out FILE [--commit SHA]
    python tools/release_bundle.py build DIST --version VERSION [--out FILE]
    python tools/release_bundle.py check FILE --version VERSION

The release page carries the packages (the .deb, the .tar.gz, the Windows setup .exe and .zip, the
wheel and the sdist), `SHA256SUMS` and one plain tar archive,
`harness-design-studio-<version>-release-bundle.tar`, that holds the rest. `build` takes these
files from the folder DIST that the release workflow fills:

- `DIST/sbom-*.cdx.json` (the CycloneDX SBOM of each platform) -> `sbom/`
- `DIST/*.iss` (the Inno Setup script of the Windows installer) -> `windows/`
- `DIST/offline-audit-*.json` and `.md` (the report of the offline audit of the installed .deb,
  tools/offline_audit.py --installed, and its Markdown summary) -> `offline-audit/`
- `DIST/build-info-*.json` (written by `info` in the build job of each platform) -> into the
  configuration file

and the usability kit of tools/usability_kit.py -> `usability-kit/`: the task sheet, the moderator
sheet and the table of answers of each set of tasks (the Workbench, the AIT day, the SE day),
written from docs/GETTING_STARTED.md of the checkout, the script itself (for `score`) and a
README, so that a moderator with only the installed program can run a session (roadmap R139),

and a `README.txt` and the software configuration file
`harness-design-studio-<version>-configuration.json`, all under one top folder named like the
archive without `.tar`. The configuration file names the versions of hds, WireViz, Python and the
bundled Graphviz of each build, the installed and the pinned versions of the Python packages
(packaging/constraints.txt), the commit, and the SHA-256 and size of each release file and of each
file of the bundle. `info` writes the build part on the build computer (the Graphviz `dot` on the
PATH is the one that tools/freeze.py bundles). The archive is
reproducible: entries sorted by name, one fixed time (`SOURCE_DATE_EPOCH`, else 2026-01-01), owner
and group 0, fixed modes and the GNU tar format. It is not compressed. `build` moves the files it
takes out of DIST, so that the release page does not show them twice.

The PDF documents (tools/build_pdfs.py) are not in the bundle: they are in the installer
packages (tools/build_installer.py --docs).

`check` fails unless the archive holds the README, the configuration file (valid, with both
platforms and the hashes of the bundle files), the two SBOMs and the .iss, the offline audit
of the installed Linux package (JSON and Markdown, verdict clean) and the usability kit (its
README, the script and the three files of each set). It also fails when the archive
holds a PDF document. It compares the hash of each release file that lies next to the archive
with the configuration file.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import platform as platform_module
import re
import shutil
import subprocess
import sys
import tarfile
from importlib import metadata
from pathlib import Path
from typing import Any

import usability_kit
from pins import read_pins

ROOT = Path(__file__).resolve().parents[1]

PRODUCT = "Harness Design Studio"
STEM = "harness-design-studio"
DEFAULT_EPOCH = 1767225600  # 2026-01-01, as tools/build_installer.py
PLATFORMS = ("linux", "windows")
# The offline audit of the installed .deb (REQ-OFFLINE-02): the report and its summary
OFFLINE_AUDIT = ("offline-audit/offline-audit-linux.json", "offline-audit/offline-audit-linux.md")
# The usability kit (roadmap R139): the sheets of every set, the script that scores and a README
KIT = usability_kit.KIT_FOLDER
KIT_SCRIPT = Path(usability_kit.__file__)
KIT_SHEETS = tuple(kit.file(n) for kit in usability_kit.KITS
                   for n in ("tasks.md", "moderator.md", "answers.csv"))  # fmt: skip


def bundle_name(version: str) -> str:
    return f"{STEM}-{version}-release-bundle"


def configuration_name(version: str) -> str:
    return f"{STEM}-{version}-configuration.json"


# ---- the build part of the configuration (on each build computer) --------------------------------
def _init_version(path: Path) -> str:
    m = re.search(r'^__version__\s*=\s*"([^"]+)"', path.read_text(encoding="utf-8"), re.M)
    if not m:
        raise SystemExit(f"no __version__ in {path}")
    return m.group(1)


def graphviz_version() -> str:
    """The version of the Graphviz `dot` on the PATH (`dot -V`): tools/freeze.py bundles it."""
    dot = shutil.which("dot")
    if not dot:
        raise SystemExit("Graphviz dot is not on the PATH: the build bundles it")
    done = subprocess.run([dot, "-V"], capture_output=True, text=True, check=False)
    m = re.search(r"graphviz version (\S+)", done.stderr + done.stdout)
    if not m:
        raise SystemExit(f"dot -V gave no version: {(done.stderr + done.stdout).strip()!r}")
    return m.group(1)


def build_info(platform: str, commit: str = "") -> dict[str, Any]:
    """What one build computer used: the versions of hds, WireViz, Python, the bundled Graphviz,
    and the installed version of each pinned Python package."""
    packages = {}
    for name in sorted(read_pins()):
        try:
            packages[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            continue
    return {
        "platform": platform,
        "commit": commit,
        "hds": _init_version(ROOT / "src" / "hds" / "__init__.py"),
        "wireviz": _init_version(ROOT / "src" / "wireviz" / "__init__.py"),
        "python": platform_module.python_version(),
        "graphviz": graphviz_version(),
        "packages": packages,
    }


def _json(data: Any) -> bytes:
    return (json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


def _file_entry(data: bytes) -> dict[str, Any]:
    return {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}


def configuration(version: str, infos: dict[str, dict[str, Any]], release_files: dict[str, bytes],
                  bundle_files: dict[str, bytes]) -> dict[str, Any]:  # fmt: skip
    """The software configuration of one release (the content of the configuration file)."""
    for name, info in infos.items():
        if info.get("hds") != version:
            raise SystemExit(f"build-info-{name}.json is of hds {info.get('hds')}, not {version}")
    wireviz = sorted({str(i.get("wireviz")) for i in infos.values()})
    commits = sorted({str(i.get("commit")) for i in infos.values() if i.get("commit")})
    if len(wireviz) > 1 or len(commits) > 1:
        raise SystemExit(f"the builds differ: WireViz {wireviz}, commits {commits}")
    return {
        "product": PRODUCT,
        "version": version,
        "wireviz": wireviz[0] if wireviz else "",
        "commit": commits[0] if commits else "",
        "builds": {
            name: {k: info[k] for k in ("python", "graphviz", "packages") if k in info}
            for name, info in sorted(infos.items())
        },
        "pinned_packages": read_pins(),
        "release_files": {n: _file_entry(d) for n, d in sorted(release_files.items())},
        "bundle_files": {n: _file_entry(d) for n, d in sorted(bundle_files.items())},
    }


def _epoch() -> int:
    value = os.environ.get("SOURCE_DATE_EPOCH", "")
    return int(value) if value.isdigit() else DEFAULT_EPOCH


def readme(version: str, members: list[str]) -> str:
    lines = [
        f"{PRODUCT} {version}: release bundle",
        "",
        "This archive holds the files of the release that are not packages:",
        "  sbom/     the software bill of materials (CycloneDX 1.5) of each platform",
        "  windows/  the Inno Setup script of the Windows installer",
        "  offline-audit/",
        "            the offline audit of the installed .deb (strace, no network, canaries):",
        "            the JSON report and its Markdown summary",
        f"  {KIT}/",
        "            the usability kit: the task sheets, the moderator sheets and the tables of",
        "            answers of a usability test of the Workbench, and the script that scores",
        "            them (see its README.txt)",
        f"  {configuration_name(version)}",
        "            the software configuration: the versions of hds, WireViz, Python, Graphviz",
        "            and the Python packages, and the SHA-256 of each release file",
        "",
        "The packages and SHA256SUMS are separate files on the release page.",
        "Check them with: sha256sum -c SHA256SUMS",
        "The documentation as PDF is in the installer packages (the .deb, the .tar.gz, the .zip",
        "and the Windows setup), not in this archive.",
        "",
        "Files:",
        *[f"  {m}" for m in members],
        "",
    ]
    return "\n".join(lines)


def collect(dist: Path) -> dict[str, Path]:
    """{path in the bundle: file in DIST} of the files that go into the bundle."""
    files: dict[str, Path] = {}
    for p in sorted(dist.glob("sbom-*.cdx.json")):
        files[f"sbom/{p.name}"] = p
    for p in sorted(dist.glob("*.iss")):
        files[f"windows/{p.name}"] = p
    for p in sorted([*dist.glob("offline-audit-*.json"), *dist.glob("offline-audit-*.md")]):
        files[f"offline-audit/{p.name}"] = p
    return files


def kit_entries(version: str, guide: Path = usability_kit.GUIDE) -> dict[str, bytes]:
    """{path in the bundle: bytes} of the usability kit: the sheets of every set written from
    the guide of this checkout, the script (LF line ends, as in git) and its README."""
    if not guide.is_file():
        raise SystemExit(f"{guide} is missing: the usability kit is written from it")
    sheets = usability_kit.bundle_files(guide.read_text(encoding="utf-8"))
    script = KIT_SCRIPT.read_bytes().replace(b"\r\n", b"\n")
    return {
        f"{KIT}/README.txt": usability_kit.bundle_readme(version).encode("utf-8"),
        f"{KIT}/{KIT_SCRIPT.name}": script,
        **{f"{KIT}/{n}": body.encode("utf-8") for n, body in sheets.items()},
    }


def build_infos(dist: Path) -> dict[str, Path]:
    """{platform: DIST/build-info-<platform>.json}; each platform must have one."""
    found = {p.name[len("build-info-") : -len(".json")]: p for p in dist.glob("build-info-*.json")}
    missing = [p for p in PLATFORMS if p not in found]
    if missing:
        raise SystemExit(f"{dist}: build-info-{missing[0]}.json is missing (release_bundle info)")
    return dict(sorted(found.items()))


def build(dist: Path, version: str, out: Path | None = None) -> Path:
    files = collect(dist)
    info_files = build_infos(dist)
    top = bundle_name(version)
    out = out or dist / f"{top}.tar"
    epoch = _epoch()
    entries = {name: path.read_bytes() for name, path in files.items()}
    entries.update(kit_entries(version))
    taken = {*files.values(), *info_files.values()}
    release_files = {p.name: p.read_bytes() for p in sorted(dist.iterdir()) if p.is_file()
                     and p not in taken and p.name not in ("SHA256SUMS", f"{top}.tar")}  # fmt: skip
    infos = {k: json.loads(p.read_text(encoding="utf-8")) for k, p in info_files.items()}
    config = configuration_name(version)
    entries["README.txt"] = readme(version, sorted([*entries, config])).encode("utf-8")
    entries[config] = _json(configuration(version, infos, release_files, dict(entries)))
    with tarfile.open(out, "w", format=tarfile.GNU_FORMAT) as tf:
        dirs = sorted({str(Path(n).parent) for n in entries if "/" in n})
        for d in [""] + dirs:
            info = tarfile.TarInfo(f"{top}/{d}".rstrip("/"))
            info.type, info.mode, info.mtime = tarfile.DIRTYPE, 0o755, epoch
            tf.addfile(info)
        for name in sorted(entries):
            data = entries[name]
            info = tarfile.TarInfo(f"{top}/{name}")
            info.size, info.mode, info.mtime = len(data), 0o644, epoch
            tf.addfile(info, io.BytesIO(data))
    for path in [*files.values(), *info_files.values()]:  # the bundle holds them now
        path.unlink()
    return out


def check(archive: Path, version: str) -> list[str]:
    top = bundle_name(version)
    if archive.name != f"{top}.tar":
        return [f"the archive must be named {top}.tar"]
    with tarfile.open(archive) as tf:
        data = {}
        for m in tf.getmembers():
            fh = tf.extractfile(m) if m.isfile() else None
            if fh is not None:
                data[m.name.removeprefix(top + "/")] = fh.read()
    names = set(data)
    problems = []
    if "README.txt" not in names:
        problems.append("README.txt is missing")
    config = configuration_name(version)
    if config not in data:
        problems.append(f"{config} is missing")
    else:
        problems += check_configuration(json.loads(data[config]), version, data, archive.parent)
    for platform in PLATFORMS:
        if f"sbom/sbom-{platform}.cdx.json" not in names:
            problems.append(f"sbom/sbom-{platform}.cdx.json is missing")
    if not any(n.startswith("windows/") and n.endswith(".iss") for n in names):
        problems.append("windows/*.iss is missing")
    problems += check_offline_audit(data)
    problems += check_kit(data)
    pdfs = sorted(n for n in names if n.lower().endswith(".pdf"))
    problems += [f"{n}: the PDF documents belong in the installer packages" for n in pdfs]
    return problems


def check_offline_audit(members: dict[str, bytes]) -> list[str]:
    """The offline audit of the installed Linux package is in the bundle and clean."""
    report, summary = OFFLINE_AUDIT
    problems = [f"{n} is missing" for n in OFFLINE_AUDIT if n not in members]
    if report in members:
        try:
            rep = json.loads(members[report])
        except ValueError as exc:
            return [*problems, f"{report} is not JSON: {exc}"]
        if rep.get("format") != "hds-offline-audit" or rep.get("verdict") != "clean":
            problems.append(f"{report}: the verdict is {rep.get('verdict')!r}, not 'clean'")
        if not str(rep.get("target", "")).startswith("installed program"):
            problems.append(f"{report}: the audit is not of the installed program")
        if "strace" not in rep.get("lanes", []):
            problems.append(f"{report}: the audit has no strace lane")
    if summary in members and not members[summary].startswith(b"# Offline audit: "):
        problems.append(f"{summary} is not the summary of the audit")
    return problems


def check_kit(members: dict[str, bytes]) -> list[str]:
    """The usability kit is in the bundle: its README, the script and the three files of each
    set, each answers file with the columns `participant` and `sus_1` to `sus_10` first."""
    names = ["README.txt", KIT_SCRIPT.name, *KIT_SHEETS]
    problems = [f"{KIT}/{n} is missing" for n in names if f"{KIT}/{n}" not in members]
    sus = ",".join(["participant", *(f"sus_{n}" for n in range(1, 11))]) + ","
    for n in KIT_SHEETS:
        data = members.get(f"{KIT}/{n}")
        if data is None:
            continue
        if n.endswith("answers.csv") and not data.startswith(sus.encode()):
            problems.append(f"{KIT}/{n} is not a table of answers of the kit")
        if n.endswith(".md") and not data.startswith(b"# Usability test of "):
            problems.append(f"{KIT}/{n} is not a sheet of the kit")
    return problems


def check_configuration(config: dict[str, Any], version: str, members: dict[str, bytes],
                        folder: Path) -> list[str]:  # fmt: skip
    """Problems of a configuration file: version, both builds with their versions, the pins, the
    hashes of the bundle files, and of each release file found in folder."""
    problems = []
    if config.get("version") != version:
        problems.append(f"configuration: version {config.get('version')}, not {version}")
    if not config.get("wireviz"):
        problems.append("configuration: no WireViz version")
    builds = config.get("builds", {})
    for platform in PLATFORMS:
        build = builds.get(platform, {})
        for key in ("python", "graphviz", "packages"):
            if not build.get(key):
                problems.append(f"configuration: builds.{platform}.{key} is missing")
    if not config.get("pinned_packages"):
        problems.append("configuration: no pinned packages")
    if not config.get("release_files"):
        problems.append("configuration: no release files")
    listed = config.get("bundle_files", {})
    for name, data in members.items():
        if name == configuration_name(version):
            continue
        if listed.get(name, {}).get("sha256") != hashlib.sha256(data).hexdigest():
            problems.append(f"configuration: {name} is not listed with its SHA-256")
    for name, entry in config.get("release_files", {}).items():
        path = folder / name
        if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() != entry.get("sha256"):
            problems.append(f"configuration: {name} has another SHA-256")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("info", help="the build part of the configuration file")
    i.add_argument("--platform", required=True, choices=PLATFORMS)
    i.add_argument("--out", type=Path, required=True)
    i.add_argument("--commit", default="")
    b = sub.add_parser("build")
    b.add_argument("dist", type=Path)
    b.add_argument("--version", required=True)
    b.add_argument("--out", type=Path)
    c = sub.add_parser("check")
    c.add_argument("file", type=Path)
    c.add_argument("--version", required=True)
    args = ap.parse_args(argv)
    if args.cmd == "info":
        args.out.write_bytes(_json(build_info(args.platform, args.commit)))
        print(args.out)
        return 0
    if args.cmd == "build":
        print(build(args.dist, args.version, args.out))
        return 0
    problems = check(args.file, args.version)
    for p in problems:
        print(f"FAIL {p}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
