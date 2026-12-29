# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The source code of the bundled parts of a release package, as one release file per platform:
`harness-design-studio-<version>-source-linux.tar` and `...-source-windows.tar`.

    python tools/source_archives.py plan --package PKG
    python tools/source_archives.py fetch --package PKG --out DIR [--work DIR]
    python tools/source_archives.py pin-windows --graphviz VERSION

The packages hold binaries under copyleft licences (Qt and Qt for Python LGPL-3.0, Graphviz
EPL-1.0, GLib, Pango, cairo and others LGPL-2.x). The release page offers their source code from
the same place as the packages, in the exact versions that the packages hold:

- Qt for Python (pyside-setup) and the Qt modules whose libraries and plug-ins the package holds
  (qtbase, qtsvg, qtimageformats; qtwayland on Linux), from download.qt.io, each checked with the
  SHA-256 that download.qt.io publishes beside it (`.sha256`). The Qt version is the one that
  LICENSES/SOURCES.txt of the package names. A Qt file of the package that no module of QT_FILES
  covers stops the fetch.
- Linux: the Ubuntu source package of each bundled Ubuntu library and of Graphviz, in the version
  of LICENSES/components.json (`apt-get source --download-only`, which checks each file against
  the signed Ubuntu archive; the build computer needs `deb-src` entries).
- Windows: each copyleft part of the Windows Graphviz bundle (Graphviz itself, GTS, cairo, Pango,
  GLib, gettext, libiconv, FriBidi) as packaging/sources-windows.json pins it: the source archive
  that the Graphviz project built it from, checked with its SHA-512 or SHA-256, and the vcpkg port
  (the build recipe and the patches) checked file by file with the SHA-256 of the vcpkg SBOM of
  the Graphviz build. `pin-windows` writes that file for a Graphviz version from the Graphviz
  repository (its pinned `graphviz-windows-dependencies` commit and the `vcpkg.spdx.json` of each
  port there); a part of the package whose version differs from the file stops the fetch.

A host that does not answer is tried again (curl `--retry 5 --retry-delay 10`, apt
`Acquire::Retries=5`, the vcpkg `git fetch` four times), then the next official place of the same
file (`mirrors_of`): the GNU mirror network for gettext and libiconv, SourceForge's download host
for GTS, the Ubuntu archive for cairo (its orig tarball is the release file), and Qt's master
server for the Qt archives and their `.sha256`. A mirror is used only for a file whose hash is
pinned (or, for Qt, published by Qt's own servers), so its file is checked against the same hash.

Each file is checked; a missing download, a wrong hash or a part without source stops `fetch`
with a clear message (exit 1), so that the release stops. The archive is a plain tar (its members
are compressed already) with a README.txt and MANIFEST.tsv (part, version, licence, file, SHA-256,
where it came from, how it was checked), entries sorted, one fixed time, owner 0.

A build tool for the release workflow only: it downloads with `curl`, `git` and `apt-get`. The
program itself never downloads anything (rule 6). `plan` works offline.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
WINDOWS_TABLE = ROOT / "packaging" / "sources-windows.json"
QT_BASE = "https://download.qt.io/official_releases"
# Qt's own master server holds the same files and .sha256 files as download.qt.io (which sends a
# download to a mirror): the second place of a Qt source archive and of its published SHA-256.
QT_MASTER = "https://master.qt.io/official_releases"
# The Ubuntu archive keeps the cairo release file unchanged as the orig tarball of its source
# package (`apt-get source` checks it against the signed archive).
UBUNTU_POOL = "http://archive.ubuntu.com/ubuntu/pool/main"
VCPKG_GIT = "https://github.com/microsoft/vcpkg"
# the repository of this program: the build scripts of a release are at its tag (LIC-12)
PROJECT_URL = "https://github.com/0h3xn4/wireviz_harness-design-studio"
GITLAB_API = "https://gitlab.com/api/v4/projects"
# A licence whose terms ask for the source code of a binary that is passed on
COPYLEFT = re.compile(r"\b(A?GPL|LGPL|EPL|MPL)-", re.IGNORECASE)
# The PyInstaller bootloader is GPL-2.0-or-later WITH Bootloader-exception: the exception gives
# "unlimited permission to link or embed compiled bootloader and related files into combinations
# with other programs, and to distribute those combinations without any restriction coming from
# the use of those files", so a frozen program owes no source of it (SOURCES.txt still names it).
EMBEDDED_FREELY = re.compile(r"\bWITH Bootloader-exception\b")
# The Qt module of the Qt libraries and plug-ins that a package may hold, by the plug-in folder or
# the library name (without `lib`, the extension and the version, in lower case). A Qt file that
# none of these covers stops the fetch.
QT_PLUGIN_FOLDERS: tuple[tuple[str, str], ...] = (
    (r"wayland-.*", "qtwayland"),
    (r"imageformats/q(svg)", "qtsvg"),
    (r"iconengines/qsvgicon", "qtsvg"),
    (r"imageformats/q(icns|tga|tiff|wbmp|webp|mng|jp2)", "qtimageformats"),
    (r"platforms/qwayland.*", "qtwayland"),
    (r"imageformats/q(gif|ico|jpeg)", "qtbase"),
    (r"(platforms|egldeviceintegrations|generic|platforminputcontexts|platformthemes"
     r"|xcbglintegrations|styles|tls|networkinformation)/.*", "qtbase"),
)  # fmt: skip
QT_LIBRARIES: tuple[tuple[str, str], ...] = (
    (r"qt6(wayland|wlshell)\w*", "qtwayland"),
    (r"qt6svg\w*", "qtsvg"),
    (r"qt6(core|gui|widgets|dbus|opengl\w*|xcbqpa|eglfs\w*|printsupport|network)", "qtbase"),
)
# Files of the Qt folder that are no Qt module: ICU (Unicode licence) and Mesa llvmpipe (MIT), both
# permissive, whose licences ask for no source code; the C++ run time of Microsoft; the bindings
# of pyside-setup (always in the archive)
QT_NOT_MODULES = re.compile(
    r"icu(data|i18n|uc)\w*|opengl32sw|(msvcp|vcruntime|concrt)\d+\w*|(py)?side6[\w.]*|shiboken6[\w.]*"
    r"|qt\w+\.abi3"
)


class SourceError(Exception):
    """A part without source code, a download that failed or a wrong hash: the fetch stops."""


@dataclass
class Item:
    """One source archive to download and check."""

    part: str
    version: str
    licence: str
    url: str
    file: str
    sha512: str = ""
    sha256: str = ""
    sha256_from: str = ""  # a checksum file (`<hash>  <file>`) that the project publishes
    # other official places of the same file, tried in turn when `url` fails (`mirrors_of`, Qt's
    # master server); the file from any of them is checked against the same hash
    mirrors: tuple[str, ...] = ()
    sha256_mirrors: tuple[str, ...] = ()  # other places of the checksum file of `sha256_from`
    port: dict[str, Any] | None = None  # the vcpkg port: name, version, git_tree, files


@dataclass
class Ubuntu:
    """One Ubuntu source package."""

    source: str
    version: str
    packages: list[str] = field(default_factory=list)


@dataclass
class Plan:
    version: str
    platform: str
    qt: str
    items: list[Item]
    ubuntu: list[Ubuntu]

    @property
    def name(self) -> str:
        return f"harness-design-studio-{self.version}-source-{self.platform}"


# ---- the package --------------------------------------------------------------------------------
class Package:
    """The member names and a few files of a .tar.gz or .zip release package."""

    def __init__(self, path: Path) -> None:
        self.path = path
        if path.suffix == ".zip":
            with zipfile.ZipFile(path) as z:
                self.names = z.namelist()
                self._read = {n: z.read(n) for n in self.names if self._wanted(n)}
            self.platform = "windows"
        elif path.name.endswith(".tar.gz"):
            with tarfile.open(path, "r:gz") as t:
                self.names = t.getnames()
                self._read = {}
                for member in t.getmembers():
                    if member.isfile() and self._wanted(member.name):
                        f = t.extractfile(member)
                        if f is not None:
                            self._read[member.name] = f.read()
            self.platform = "linux"
        else:
            raise SourceError(f"{path.name}: a package is a .tar.gz (Linux) or a .zip (Windows)")
        tops = {n.split("/", 1)[0] for n in self.names if n.strip("/")}
        m = re.fullmatch(r"harness-design-studio-(.+)", tops.pop() if len(tops) == 1 else "")
        if not m:
            raise SourceError(f"{path.name}: no top folder harness-design-studio-<version>")
        self.version = m.group(1)
        self.top = m.group(0)

    @staticmethod
    def _wanted(name: str) -> bool:
        return name.endswith(("LICENSES/components.json", "LICENSES/SOURCES.txt"))

    def text(self, rel: str) -> str:
        data = self._read.get(f"{self.top}/{rel}")
        if data is None:
            raise SourceError(f"{self.path.name}: {rel} is missing (tools/freeze.py writes it)")
        return data.decode("utf-8")

    def components(self) -> dict[str, Any]:
        data = json.loads(self.text("LICENSES/components.json"))
        assert isinstance(data, dict)
        return data

    def qt_version(self) -> str:
        m = re.search(r"^- Qt for Python (\S+) \(PySide6", self.text("LICENSES/SOURCES.txt"), re.M)
        if not m:
            raise SourceError(f"{self.path.name}: LICENSES/SOURCES.txt names no Qt for Python")
        return m.group(1)

    def qt_files(self) -> list[str]:
        """The libraries, plug-ins and translations of the Qt folder of the package (paths below
        PySide6/)."""
        out = set()
        for n in self.names:
            _head, sep, rel = n.partition("/PySide6/")
            if sep and re.search(r"\.(dll|so(\.\d+)*|qm)$", rel):
                out.add(rel.removeprefix("Qt/"))
        return sorted(out)


def qt_module(rel: str) -> str | None:
    """The Qt module of a file of the Qt folder of a package (its path below PySide6/, without
    Qt/): "" for a file that is no Qt module, None for an unknown file."""
    path = PurePosixPath(rel.lower())
    if path.suffix == ".qm":  # translations of Qt's texts (tools/freeze.py leaves them out)
        return "qttranslations" if "translations" in path.parts else None
    stem = re.sub(r"\.(dll|so(\.\d+)*)$", "", path.name).removeprefix("lib")
    if QT_NOT_MODULES.fullmatch(stem):
        return ""
    if "plugins" in path.parts:
        below = "/".join(path.parts[path.parts.index("plugins") + 1 : -1] + (stem,))
        table = QT_PLUGIN_FOLDERS
    else:
        below, table = stem, QT_LIBRARIES
    for pattern, module in table:
        if re.fullmatch(pattern, below):
            return module
    return None


def qt_items(version: str, files: list[str], platform: str) -> list[Item]:
    modules = {"qtbase"}
    unknown = []
    for f in files:
        module = qt_module(f)
        if module is None:
            unknown.append(f)
        elif module:
            modules.add(module)
    if unknown:
        raise SourceError(
            "Qt files without a Qt module in tools/source_archives.py QT_FILES: "
            + ", ".join(unknown)
        )
    mm = ".".join(version.split(".")[:2])
    items = []
    for module in sorted(modules):
        file = f"{module}-everywhere-src-{version}.tar.xz"
        url = f"{QT_BASE}/qt/{mm}/{version}/submodules/{file}"
        items.append(_qt_item(f"Qt {module}", version, url, file))
    file = f"pyside-setup-everywhere-src-{version}.tar.xz"
    url = f"{QT_BASE}/QtForPython/pyside6/PySide6-{version}-src/{file}"
    items.append(_qt_item("Qt for Python (PySide6, shiboken6)", version, url, file))
    return items


def _qt_item(part: str, version: str, url: str, file: str) -> Item:
    master = QT_MASTER + url.removeprefix(QT_BASE)
    return Item(part, version, "LGPL-3.0-only", url, file, sha256_from=url + ".sha256",
                mirrors=(master,), sha256_mirrors=(master + ".sha256",))  # fmt: skip


# ---- Windows: packaging/sources-windows.json -----------------------------------------------------
def windows_table(path: Path = WINDOWS_TABLE) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def mirrors_of(url: str, file: str, version: str) -> tuple[str, ...]:
    """Other official places of the file at `url`, tried in turn when `url` fails. Only for a file
    with a pinned hash, so a file from a mirror is checked against the same hash."""
    gnu = re.fullmatch(r"https://(?:ftp|ftpmirror)\.gnu\.org/(?:pub/)?gnu/(.+)", url)
    if gnu:  # the GNU mirror network (ftpmirror.gnu.org sends to a nearby GNU mirror)
        places = (f"https://ftpmirror.gnu.org/{gnu.group(1)}",
                  f"https://mirrors.kernel.org/gnu/{gnu.group(1)}")  # fmt: skip
        return places[1:] if url.startswith("https://ftpmirror.") else places
    sf = re.fullmatch(r"https://sourceforge\.net/projects/([^/]+)/files/(.+)/download", url)
    if sf:  # SourceForge's own download host
        return (f"https://downloads.sourceforge.net/project/{sf.group(1)}/{sf.group(2)}",)
    cairo = ("https://cairographics.org/releases/", "https://www.cairographics.org/releases/")
    if url.startswith(cairo) and file.startswith("cairo-"):
        return (f"{UBUNTU_POOL}/c/cairo/cairo_{version}.orig.tar.xz",)
    return ()


def windows_items(components: dict[str, Any], table: dict[str, Any]) -> list[Item]:
    """The source archives of the copyleft parts of the Windows Graphviz bundle. Stops when the
    package holds another Graphviz than the table, a copyleft part that the table does not name,
    or a part whose file version differs from the table."""
    comps = [c for c in components.get("components", []) if isinstance(c, dict)]
    graphviz = next((c for c in comps if c.get("name") == "Graphviz"), None)
    if graphviz is None:
        raise SourceError("components.json names no Graphviz")
    if str(graphviz.get("version")) != table["graphviz"]:
        raise SourceError(
            f"The package holds Graphviz {graphviz.get('version')}, packaging/sources-windows.json "
            f"is for Graphviz {table['graphviz']}: type python tools/source_archives.py "
            f"pin-windows --graphviz {graphviz.get('version')}"
        )
    parts = {p["part"]: p for p in table["parts"]}
    not_needed = table.get("not_needed", {})
    problems = []
    for c in comps:
        name, lic, ver = str(c.get("name")), str(c.get("licence", "")), str(c.get("version") or "")
        if not COPYLEFT.search(lic) or EMBEDDED_FREELY.search(lic) or name in not_needed:
            continue
        entry = parts.get(name)
        if entry is None:
            problems.append(f"{name} ({lic}) has no source in packaging/sources-windows.json")
        elif ver and not (ver == entry["version"] or ver.startswith(entry["version"] + ".")):
            problems.append(f"{name}: the package holds {ver}, the table names {entry['version']}")
    if problems:
        raise SourceError("; ".join(problems))
    items = []
    for p in table["parts"]:
        src = p["source"]
        pinned = bool(src.get("sha512") or src.get("sha256"))
        mirrors = mirrors_of(src["url"], src["file"], p["version"]) if pinned else ()
        items.append(Item(p["part"], p["version"], p["licence"], src["url"], src["file"],
                          sha512=src.get("sha512", ""), sha256=src.get("sha256", ""),
                          sha256_from=src.get("sha256_from", ""), mirrors=mirrors,
                          port=p.get("port")))  # fmt: skip
    return items


def ubuntu_sources(components: dict[str, Any]) -> list[Ubuntu]:
    out: dict[tuple[str, str], Ubuntu] = {}
    for c in components.get("components", []):
        if not isinstance(c, dict) or c.get("kind") != "deb":
            continue
        src = str(c.get("source") or c.get("name"))
        ver = str(c.get("source_version") or c.get("version"))
        out.setdefault((src, ver), Ubuntu(src, ver)).packages.append(str(c.get("name")))
    if not out:
        raise SourceError("components.json names no Ubuntu package")
    return [out[k] for k in sorted(out)]


def plan(package: Path, table: Path = WINDOWS_TABLE) -> Plan:
    pkg = Package(package)
    comps = pkg.components()
    qt = pkg.qt_version()
    items = qt_items(qt, pkg.qt_files(), pkg.platform)
    ubuntu: list[Ubuntu] = []
    if pkg.platform == "windows":
        items = windows_items(comps, windows_table(table)) + items
    else:
        ubuntu = ubuntu_sources(comps)
    return Plan(pkg.version, pkg.platform, qt, items, ubuntu)


# ---- fetch ---------------------------------------------------------------------------------------
def _run(cmd: list[str], cwd: Path | None = None) -> str:
    done = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise SourceError(f"{' '.join(cmd[:3])} ... failed: {done.stderr.strip()[-400:]}")
    return done.stdout


def _retry(cmd: list[str], tries: int = 4, wait: float = 15) -> str:
    """`_run`, tried again after a wait when it fails (a host that does not answer for a while)."""
    for n in range(tries):
        try:
            return _run(cmd)
        except SourceError:
            if n == tries - 1:
                raise
            time.sleep(wait * (n + 1))
    raise AssertionError("unreachable")


def _curl(url: str, out: Path | None = None) -> str:
    # a host that does not answer is tried again for about two minutes before a mirror is tried
    cmd = ["curl", "-fsSL", "--retry", "5", "--retry-delay", "10", "--connect-timeout", "30"]
    if out is not None:
        _run([*cmd, "-o", str(out), url])
        return ""
    return _run([*cmd, url])


def published_sha256(text: str, file: str) -> str:
    """The SHA-256 of `file` in a checksum file (`<hash>  <file>`, or the hash alone)."""
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 2 and re.fullmatch(r"[0-9a-f]{64}", parts[0]):
            if parts[-1].lstrip("*") in (file, f"./{file}"):
                return parts[0]
    if re.fullmatch(r"\s*[0-9a-f]{64}\s*", text):
        return text.strip()
    return ""


def check_file(path: Path, item: Item, published: str = "") -> str:
    """How `path` was checked; raises SourceError when its hash is not the expected one."""
    data = path.read_bytes()
    if item.sha512:
        if hashlib.sha512(data).hexdigest() != item.sha512:
            raise SourceError(f"{item.file}: the SHA-512 is not the pinned one")
        return "SHA-512 pinned in packaging/sources-windows.json"
    want = item.sha256 or published
    if not want:
        raise SourceError(f"{item.file}: no SHA-256 to check it against ({item.sha256_from})")
    if hashlib.sha256(data).hexdigest() != want:
        raise SourceError(
            f"{item.file}: the SHA-256 is not the one published at {item.sha256_from}"
        )
    return (
        "SHA-256 pinned in packaging/sources-windows.json"
        if item.sha256
        else f"SHA-256 published at {item.sha256_from}"
    )


def _vcpkg(work: Path) -> Path:
    """A partial clone of vcpkg: its trees and files come on demand, by their hash."""
    repo = work / "vcpkg.git"
    if not repo.exists():
        _run(["git", "init", "-q", "--bare", str(repo)])
        _run(["git", "-C", str(repo), "remote", "add", "origin", VCPKG_GIT])
        _run(["git", "-C", str(repo), "config", "remote.origin.promisor", "true"])
        _run(["git", "-C", str(repo), "config", "remote.origin.partialclonefilter", "tree:0"])
        _retry(["git", "-C", str(repo), "fetch", "-q", "--depth=1", "--filter=tree:0",
                "origin", "master"])  # fmt: skip
    return repo


def fetch_port(port: dict[str, Any], dest: Path, work: Path) -> str:
    """The files of a vcpkg port (its git tree), each checked with the SHA-256 of the vcpkg SBOM of
    the Graphviz build."""
    repo = _vcpkg(work)
    tree = port["git_tree"]
    listing = _run(["git", "-C", str(repo), "ls-tree", "-r", "--name-only", tree]).split()
    want: dict[str, str] = port["files"]
    if sorted(listing) != sorted(want):
        raise SourceError(f"vcpkg port {port['name']} {port['version']}: its files {listing} are "
                          f"not those of the Graphviz build {sorted(want)}")  # fmt: skip
    dest.mkdir(parents=True, exist_ok=True)
    for name in listing:
        data = subprocess.run(["git", "-C", str(repo), "show", f"{tree}:{name}"],
                              capture_output=True, check=True).stdout  # fmt: skip
        if hashlib.sha256(data).hexdigest() != want[name]:
            raise SourceError(f"vcpkg port {port['name']}: {name} is not the file of the build")
        (dest / name).parent.mkdir(parents=True, exist_ok=True)
        (dest / name).write_bytes(data)
    return f"vcpkg port {port['name']} {port['version']} (git tree {tree}), files by SHA-256"


@dataclass
class Row:
    part: str
    version: str
    licence: str
    file: str
    sha256: str
    origin: str
    checked: str


def _first(part: str, urls: tuple[str, ...]) -> str:
    """The text at the first of `urls` that answers."""
    failed: list[str] = []
    for url in urls:
        try:
            return _curl(url)
        except SourceError as e:
            failed.append(f"{url}: {e}")
    raise SourceError(f"{part}: no checksum file could be read ({'; '.join(failed)})")


def download(item: Item, target: Path) -> str:
    """Download `item` into `target` from its URL, else from each of its mirrors in turn (same
    file, pinned hash); the URL that served it. Raises SourceError when every place fails."""
    failed: list[str] = []
    for url in (item.url, *item.mirrors):
        try:
            _curl(url, target)
            return url
        except SourceError as e:
            failed.append(f"{url}: {e}")
    places = "; ".join(failed)
    raise SourceError(f"{item.part} {item.version}: the download of {item.url} failed ({places})")


def fetch(p: Plan, out: Path, work: Path) -> Path:
    """Download and check every source of the plan and write the archive into `out`."""
    root = work / p.name
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    rows: list[Row] = []
    for item in p.items:
        folder = root / _slug(f"{item.part}-{item.version}")
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / item.file
        origin = download(item, target)
        published = ""
        if item.sha256_from and not item.sha256 and not item.sha512:
            published = published_sha256(
                _first(item.part, (item.sha256_from, *item.sha256_mirrors)), item.file
            )
        how = check_file(target, item, published)
        rows.append(_row(item.part, item.version, item.licence, target, root, origin, how))
        if item.port:
            how = fetch_port(item.port, folder / f"vcpkg-port-{item.port['name']}", work)
            for f in sorted((folder / f"vcpkg-port-{item.port['name']}").rglob("*")):
                if f.is_file():
                    rows.append(_row(item.part, item.version, item.licence, f, root,
                                     f"{VCPKG_GIT} ports/{item.port['name']}", how))  # fmt: skip
    for u in p.ubuntu:
        folder = root / "ubuntu" / _slug(f"{u.source}-{u.version}")
        folder.mkdir(parents=True, exist_ok=True)
        try:
            spec = f"{u.source}={u.version}"
            _run(["apt-get", "-o", "Acquire::Retries=5", "source", "--download-only",
                  "--only-source", spec], cwd=folder)  # fmt: skip
        except SourceError as e:
            raise SourceError(
                f"Ubuntu source package {u.source} {u.version} (of {', '.join(u.packages)}): {e}. "
                "The build computer needs deb-src entries and the archive must still hold that "
                "version (take the Ubuntu updates before the build)."
            ) from e
        files = sorted(f for f in folder.iterdir() if f.is_file())
        if not any(f.suffix == ".dsc" for f in files):
            raise SourceError(f"Ubuntu source package {u.source} {u.version}: no .dsc downloaded")
        for f in files:
            rows.append(_row(f"Ubuntu {u.source}", u.version, "see debian/copyright", f, root,
                             f"Ubuntu archive ({', '.join(u.packages)})",
                             "apt-get: the signed Ubuntu archive"))  # fmt: skip
    (root / "MANIFEST.tsv").write_text(_manifest(rows), encoding="utf-8")
    (root / "README.txt").write_text(readme(p), encoding="utf-8")
    out.mkdir(parents=True, exist_ok=True)
    archive = out / f"{p.name}.tar"
    write_tar(root, archive)
    return archive


def _slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9.+_-]+", "-", text).strip("-")


def _row(part: str, ver: str, lic: str, f: Path, root: Path, origin: str, how: str) -> Row:
    rel = f.relative_to(root).as_posix()
    return Row(part, ver, lic, rel, hashlib.sha256(f.read_bytes()).hexdigest(), origin, how)


def _manifest(rows: list[Row]) -> str:
    head = "part\tversion\tlicence\tfile\tsha256\tfrom\tchecked\n"
    return head + "".join(
        "\t".join((r.part, r.version, r.licence, r.file, r.sha256, r.origin, r.checked)) + "\n"
        for r in rows
    )


def readme(p: Plan) -> str:
    what = (
        "the Ubuntu source package of each bundled Ubuntu library and of Graphviz (ubuntu/)"
        if p.platform == "linux"
        else "Graphviz and each copyleft library of its Windows bundle, with the vcpkg port (the "
        "build recipe and the patches) that the Graphviz project built it with"
    )
    return (
        f"Harness Design Studio {p.version}: the source code of the bundled parts "
        f"({p.platform})\n\n"
        f"This archive holds, in the versions that the {p.platform} packages of this release\n"
        "hold:\n"
        f"- Qt for Python {p.qt} (pyside-setup) and the Qt {p.qt} modules of the package;\n"
        f"- {what}.\n\n"
        "MANIFEST.tsv names each file with its part, version, licence, SHA-256, where it came\n"
        "from and how it was checked. The licence texts are in the folder LICENSES of the\n"
        "installed program, and LICENSES/SOURCES.txt names the source of every part, also of the\n"
        "parts under permissive licences that are not in this archive. The source code of\n"
        "Harness Design Studio and WireViz is the source distribution of this release; the\n"
        "scripts that build the release packages from it (tools/, packaging/) are in the\n"
        f"repository at the tag v{p.version}: {PROJECT_URL}/tree/v{p.version}\n"
    )


def write_tar(folder: Path, archive: Path) -> None:
    """A reproducible plain tar of `folder` under its own name."""
    epoch = int(os.environ.get("SOURCE_DATE_EPOCH", "1767225600"))  # 2026-01-01
    files = sorted(f for f in folder.rglob("*") if f.is_file())
    with tarfile.open(archive, "w", format=tarfile.GNU_FORMAT) as t:
        for f in files:
            info = tarfile.TarInfo(f"{folder.name}/{f.relative_to(folder).as_posix()}")
            info.size, info.mtime, info.mode = f.stat().st_size, epoch, 0o644
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            with f.open("rb") as fh:
                t.addfile(info, fh)


# ---- pin-windows (a maintainer step, with network) -----------------------------------------------
# The copyleft parts of the Windows Graphviz bundle (tools/freeze.py WINDOWS_GV_LICENCES) and their
# vcpkg ports. The source archives of cairo and Pango are their official release files (vcpkg took
# a GitLab archive of the same tag, whose bytes GitLab does not keep stable), checked with the
# SHA-256 that the project publishes beside them.
PORTS = {
    "GTS": "gts",
    "cairo": "cairo",
    "Pango": "pango",
    "GLib": "glib",
    "gettext (libintl)": "gettext-libintl",
    "GNU libiconv": "libiconv",
    "GNU FriBidi": "fribidi",
}
NOT_NEEDED = {"FreeType": "FTL OR GPL-2.0-or-later: distributed under the FTL, which asks for no "
              "source code (CREDITS.md has the credit that the FTL asks for)"}  # fmt: skip


def _official(port: str, version: str) -> dict[str, Any]:
    mm = ".".join(version.split(".")[:2])
    if port == "cairo":
        file = f"cairo-{version}.tar.xz"
        url = f"https://cairographics.org/releases/{file}"
        return _pinned(url, file, url + ".sha256sum")
    if port == "pango":
        file = f"pango-{version}.tar.xz"
        base = f"https://download.gnome.org/sources/pango/{mm}"
        return _pinned(f"{base}/{file}", file, f"{base}/pango-{version}.sha256sum")
    raise KeyError(port)


def _pinned(url: str, file: str, sums: str) -> dict[str, str]:
    """A source with the SHA-256 that its project publishes, pinned now: the release build then
    checks the file without that checksum file, and may take it from a mirror (`mirrors_of`)."""
    sha256 = published_sha256(_curl(sums), file)
    if not sha256:
        raise SourceError(f"{sums} names no SHA-256 of {file}")
    return {"url": url, "file": file, "sha256": sha256, "sha256_from": sums}


def _spdx_source(spdx: dict[str, Any], port: str, version: str) -> dict[str, str] | None:
    """The source archive of a vcpkg SBOM with its SHA-512 (None: the port took a GitLab
    archive, whose SBOM entry has none)."""
    mm = ".".join(version.split(".")[:2])
    for pk in spdx.get("packages", []):
        sums = {c["algorithm"]: c["checksumValue"] for c in pk.get("checksums") or []}
        loc = str(pk.get("downloadLocation", ""))
        if "SHA512" not in sums or loc in ("NONE", "NOASSERTION"):
            continue
        loc = loc.replace("${VERSION}", version).replace("${GLIB_MAJOR_MINOR}", mm)
        loc = loc.replace("${FT_VERSION}", version)
        m = re.match(r"git\+https://github\.com/([^@]+)@(.+)", loc)
        if m:  # vcpkg_from_github: the archive of the tag
            repo, ref = m.groups()
            name = repo.split("/")[-1]
            return {"url": f"https://github.com/{repo}/archive/{ref}.tar.gz",
                    "file": f"{name}-{ref}.tar.gz", "sha512": sums["SHA512"]}  # fmt: skip
        m = re.match(r"https://sourceforge\.net/projects/([^/]+)/([^/]+)/files/([^/]+)/(.+)", loc)
        if m:  # vcpkg_from_sourceforge
            project, sub, ref, file = m.groups()
            url = f"https://sourceforge.net/projects/{project}/files/{sub}/{ref}/{file}/download"
            return {"url": url, "file": file, "sha512": sums["SHA512"]}
        return {"url": loc, "file": loc.rsplit("/", 1)[-1], "sha512": sums["SHA512"]}
    return None


def _port_files(spdx: dict[str, Any], port: str) -> dict[str, str]:
    """The files of the vcpkg port (name in the port folder: SHA-256) of a vcpkg.spdx.json.

    Older vcpkg (Graphviz 16.1.2) lists only the port files, by their path on the build machine
    (`./C:/Users/.../ports/pango/portfile.cmake`). Newer vcpkg (Graphviz 16.1.3) lists the port
    files as `SPDXRef-port-file-N` with a name relative to the port (`./portfile.cmake`), and also
    the files of the built binary, which are not part of the port."""
    files: dict[str, str] = {}
    for f in spdx["files"]:
        name, sha = str(f["fileName"]), f["checksums"][0]["checksumValue"]
        if f"/ports/{port}/" in name:
            files[name.rsplit(f"/ports/{port}/", 1)[1]] = sha
        elif str(f.get("SPDXID", "")).startswith("SPDXRef-port-file-"):
            files[name.removeprefix("./")] = sha
    return files


def pin_windows(graphviz: str, licences: dict[str, str]) -> dict[str, Any]:
    """packaging/sources-windows.json for a Graphviz version (needs the network: curl, git)."""
    gv = f"{GITLAB_API}/graphviz%2Fgraphviz"
    deps = f"{GITLAB_API}/graphviz%2Fgraphviz-windows-dependencies"
    tree = json.loads(_curl(f"{gv}/repository/tree?ref={graphviz}&path=windows/dependencies"))
    commit = next(t["id"] for t in tree if t["name"] == "libraries")
    tarball = f"graphviz-{graphviz}.tar.xz"
    release = f"{gv}/packages/generic/graphviz-releases/{graphviz}/{tarball}"
    sha256 = published_sha256(_curl(release + ".sha256"), tarball)
    parts: list[dict[str, Any]] = [{
        "part": "Graphviz", "version": graphviz, "licence": licences["Graphviz"],
        "source": {"url": release, "file": tarball, "sha256": sha256},
    }]  # fmt: skip
    with tempfile.TemporaryDirectory() as tmp:
        repo = _vcpkg(Path(tmp))
        for part, port in PORTS.items():
            path = f"vcpkg%2Finstalled%2Fx64-windows%2Fshare%2F{port}%2Fvcpkg.spdx.json"
            spdx = json.loads(_curl(f"{deps}/repository/files/{path}/raw?ref={commit}"))
            info = next(p for p in spdx["packages"] if p["SPDXID"] == "SPDXRef-port")
            version, _, port_version = str(info["versionInfo"]).partition("#")
            files = _port_files(spdx, port)
            db = json.loads(_curl(
                f"https://raw.githubusercontent.com/microsoft/vcpkg/master/versions/{port[0]}-/{port}.json"
            ))  # fmt: skip
            git_tree = next(
                v["git-tree"] for v in db["versions"]
                if next(v[k] for k in v if k.startswith("version")) == version
                and int(v.get("port-version", 0)) == int(port_version or 0)
            )  # fmt: skip
            listing = _run(
                ["git", "-C", str(repo), "ls-tree", "-r", "--name-only", git_tree]
            ).split()
            if sorted(listing) != sorted(files):
                raise SourceError(f"vcpkg port {port}: the git tree is not the build's port")
            source = _spdx_source(spdx, port, version) or _official(port, version)
            parts.append({
                "part": part, "version": version, "licence": licences[part], "source": source,
                "port": {"name": port, "version": str(info["versionInfo"]), "git_tree": git_tree,
                         "files": dict(sorted(files.items()))},
            })  # fmt: skip
    return {
        "about": "The source of each copyleft part of the Windows Graphviz bundle: written by "
        "python tools/source_archives.py pin-windows --graphviz VERSION, from the "
        "graphviz-windows-dependencies commit of that Graphviz tag and the vcpkg.spdx.json of "
        "each port there. Do not edit by hand.",
        "graphviz": graphviz,
        "dependencies_commit": commit,
        "not_needed": NOT_NEEDED,
        "parts": parts,
    }


def _freeze_licences() -> dict[str, str]:
    sys.path.insert(0, str(ROOT / "tools"))
    import freeze

    return {part: spdx for _p, part, spdx, _t in freeze.WINDOWS_GV_LICENCES}


# ---- command line --------------------------------------------------------------------------------
def _describe(p: Plan) -> str:
    lines = [
        f"{p.name}.tar: {len(p.items)} source archives, {len(p.ubuntu)} Ubuntu source packages"
    ]
    lines += [f"  {i.part} {i.version}: {i.url}" for i in p.items]
    lines += [f"  Ubuntu {u.source} {u.version} ({', '.join(u.packages)})" for u in p.ubuntu]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("plan", help="list what fetch would download (offline)")
    a.add_argument("--package", type=Path, required=True)
    b = sub.add_parser("fetch", help="download, check and write the source archive")
    b.add_argument("--package", type=Path, required=True)
    b.add_argument("--out", type=Path, required=True)
    b.add_argument("--work", type=Path)
    c = sub.add_parser("pin-windows", help="write packaging/sources-windows.json (network)")
    c.add_argument("--graphviz", required=True)
    args = ap.parse_args(argv)
    try:
        if args.cmd == "pin-windows":
            data = pin_windows(args.graphviz, _freeze_licences())
            text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
            WINDOWS_TABLE.write_text(text, encoding="utf-8")
            print(f"wrote {WINDOWS_TABLE.relative_to(ROOT)} for Graphviz {args.graphviz}")
            return 0
        p = plan(args.package)
        print(_describe(p))
        if args.cmd == "fetch":
            with tempfile.TemporaryDirectory() as tmp:
                archive = fetch(p, args.out, args.work or Path(tmp))
            size = archive.stat().st_size / 1e6
            print(f"wrote {archive} ({size:.0f} MB)")
    except SourceError as e:
        print(f"::error::The source archive cannot be made: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
