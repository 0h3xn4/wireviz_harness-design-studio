# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The release bundle: one archive on the release page for everything but the packages, as in
Harness Design Studio 5.3.0.

    python tools/release_bundle.py build DIST --version VERSION [--out FILE]
    python tools/release_bundle.py check FILE --version VERSION

The release page carries the packages (the .deb, the .tar.gz, the Windows setup .exe and .zip, the
wheel and the sdist), `SHA256SUMS` and one plain tar archive,
`harness-design-studio-<version>-release-bundle.tar`, that holds the rest. `build` takes these
files from the folder DIST that the release workflow fills:

- `DIST/sbom-*.cdx.json` (the CycloneDX SBOM of each platform) -> `sbom/`
- `DIST/*.iss` (the Inno Setup script of the Windows installer) -> `windows/`
- `DIST/docs-pdf/*.pdf` (the documentation as PDF documents, tools/build_pdfs.py) -> `docs/`

and a `README.txt`, all under one top folder named like the archive without `.tar`. The archive is
reproducible: entries sorted by name, one fixed time (`SOURCE_DATE_EPOCH`, else 2026-01-01), owner
and group 0, fixed modes and the GNU tar format. It is not compressed. `build` moves the files it
takes out of DIST, so that the release page does not show them twice.

`check` fails unless the archive holds the README, the two SBOMs and the .iss, and every PDF that
was in DIST when `--docs` is given.
"""

from __future__ import annotations

import argparse
import io
import os
import sys
import tarfile
from pathlib import Path

PRODUCT = "Harness Design Studio"
STEM = "harness-design-studio"
DEFAULT_EPOCH = 1767225600  # 2026-01-01, as tools/build_installer.py
PLATFORMS = ("linux", "windows")


def bundle_name(version: str) -> str:
    return f"{STEM}-{version}-release-bundle"


def _epoch() -> int:
    value = os.environ.get("SOURCE_DATE_EPOCH", "")
    return int(value) if value.isdigit() else DEFAULT_EPOCH


def readme(version: str, members: list[str]) -> str:
    lines = [
        f"{PRODUCT} {version}: release bundle",
        "",
        "This archive holds the files of the release that are not packages:",
        "  docs/     the documentation as PDF documents",
        "  sbom/     the software bill of materials (CycloneDX 1.5) of each platform",
        "  windows/  the Inno Setup script of the Windows installer",
        "",
        "The packages and SHA256SUMS are separate files on the release page.",
        "Check them with: sha256sum -c SHA256SUMS",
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
    for p in sorted((dist / "docs-pdf").glob("*.pdf")):
        files[f"docs/{p.name}"] = p
    return files


def build(dist: Path, version: str, out: Path | None = None) -> Path:
    files = collect(dist)
    top = bundle_name(version)
    out = out or dist / f"{top}.tar"
    epoch = _epoch()
    entries = {name: path.read_bytes() for name, path in files.items()}
    entries["README.txt"] = readme(version, sorted(entries)).encode("utf-8")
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
    for path in files.values():  # the bundle holds them now
        path.unlink()
    docs = dist / "docs-pdf"
    if docs.is_dir() and not any(docs.iterdir()):
        docs.rmdir()
    return out


def check(archive: Path, version: str, docs: list[str] | None = None) -> list[str]:
    top = bundle_name(version)
    if archive.name != f"{top}.tar":
        return [f"the archive must be named {top}.tar"]
    with tarfile.open(archive) as tf:
        names = {m.name.removeprefix(top + "/") for m in tf.getmembers() if m.isfile()}
    problems = []
    if "README.txt" not in names:
        problems.append("README.txt is missing")
    for platform in PLATFORMS:
        if f"sbom/sbom-{platform}.cdx.json" not in names:
            problems.append(f"sbom/sbom-{platform}.cdx.json is missing")
    if not any(n.startswith("windows/") and n.endswith(".iss") for n in names):
        problems.append("windows/*.iss is missing")
    for name in docs or []:
        if f"docs/{name}" not in names:
            problems.append(f"docs/{name} is missing")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("dist", type=Path)
    b.add_argument("--version", required=True)
    b.add_argument("--out", type=Path)
    c = sub.add_parser("check")
    c.add_argument("file", type=Path)
    c.add_argument("--version", required=True)
    c.add_argument("--docs", nargs="*", default=[], help="PDF file names that must be in docs/")
    args = ap.parse_args(argv)
    if args.cmd == "build":
        print(build(args.dist, args.version, args.out))
        return 0
    problems = check(args.file, args.version, args.docs)
    for p in problems:
        print(f"FAIL {p}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
