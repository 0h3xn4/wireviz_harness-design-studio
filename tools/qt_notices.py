# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The notices of the third-party code inside the Qt libraries that the packages hold:
packaging/licences/qt/qt-third-party-<platform>.txt, from the Qt sources of the exact version.

    python tools/qt_notices.py --qt 6.12.1

Qt names the third-party code of each module in `qt_attribution.json` files (name, version,
licence, copyright, licence file). This tool reads them from the release tag `v<version>` of the
Qt modules whose libraries the packages hold (qtbase, qtsvg, qtimageformats, qtwayland; the Qt
mirrors on GitHub, by a partial git clone) and writes one text per platform with each entry, its
copyright lines and its licence texts. Entries for parts that the packages do not hold are left
out, each with its reason (NOT_SHIPPED, ONLY_ON); the text says so. tools/freeze.py copies the
text of its platform into LICENSES/ and stops when its Qt version is not the Qt version of the
build.

A maintainer step with network (git); the program never downloads anything (rule 6).
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import posixpath
import re
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path, PurePosixPath
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "packaging" / "licences" / "qt"
MODULES = ("qtbase", "qtsvg", "qtimageformats", "qtwayland")
MIRROR = "https://github.com/qt/{module}"
PLATFORMS = ("linux", "windows")
# Entries of those modules whose code is in no file of the packages, by their Id
NOT_SHIPPED: dict[str, str] = {
    **dict.fromkeys(("extra-cmake-modules", "kwin", "android-gradle-wrapper",
                     "cmake-runcmake-test-modules"), "build system only"),
    "android-native-style": "Android only",
    "dejayvu": "WebAssembly only",
    **dict.fromkeys(("qeventdispatcher_cf", "cocoa-platform-plugin"), "macOS only"),
    **dict.fromkeys(("catch2", "cycle", "linuxperf", "valgrind"), "Qt Test (not in the packages)"),
    "sqlite": "Qt SQL (not in the packages)",
    **dict.fromkeys(("psl-data", "libpsl"), "Qt Network (not in the packages)"),
    **dict.fromkeys(("wayland-linux-dmabuf-v1", "wayland-linux-dmabuf-unstable-v1",
                     "presentation-time.xml", "wayland-scaler-protocol",
                     "wayland-viewporter-protocol", "wayland-eglstream-controller"),
                    "Qt Wayland Compositor (not in the packages)"),
    "pixman": "ARM NEON only",
}  # fmt: skip
# Entries that are in the files of one platform only
ONLY_ON: dict[str, str] = {
    **dict.fromkeys(("d3d12memoryallocator", "rhi-miniengine-d3d12-mipmap", "wintab"), "windows"),
    **dict.fromkeys(("forkfd", "xcb-xinput", "libdbus-1-headers"), "linux"),
}


# The other libraries in the Qt folder of the PySide6 wheels (not Qt modules): (platform, name,
# version, licence, git repository or release archive, tag or "sha256:<hash>" of the archive,
# licence file, the file of the package whose version it is)
OTHERS: tuple[tuple[str, str, str, str, str, str, str, str], ...] = (
    ("linux", "ICU (International Components for Unicode)", "73.2", "Unicode-DFS-2016 and others",
     "https://github.com/unicode-org/icu", "release-73-2", "icu4c/LICENSE",
     "PySide6/Qt/lib/libicuuc.so.73 (version string 73.2)"),
    ("windows", "Mesa, the llvmpipe software OpenGL (opengl32sw.dll)", "11.2.2", "MIT and others",
     "https://archive.mesa3d.org/older-versions/11.x/11.2.2/mesa-11.2.2.tar.xz",
     # the SHA-256 of the release notes of Mesa (docs/relnotes/11.2.2.html of Mesa 12.0.0)
     "sha256:40e148812388ec7c6d7b6657d5a16e2e8dabba8b97ddfceea5197947647bdfb4",
     "mesa-11.2.2/docs/license.html", "PySide6/opengl32sw.dll (version string \"Mesa 11.2.2\")"),
    ("windows", "LLVM, in the Mesa llvmpipe software OpenGL (opengl32sw.dll)", "3.6.2", "NCSA",
     "https://github.com/llvm/llvm-project", "llvmorg-3.6.2", "llvm/LICENSE.TXT",
     "PySide6/opengl32sw.dll (version string \"based on LLVM 3.6.2\")"),
)  # fmt: skip


def _git(repo: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                          encoding="utf-8", check=False)  # fmt: skip
    if done.returncode != 0:
        raise SystemExit(f"git {' '.join(args[:2])} failed: {done.stderr.strip()[-300:]}")
    return done.stdout


def _clone(module: str, version: str, work: Path) -> Path:
    repo = work / module
    subprocess.run(["git", "init", "-q", "--bare", str(repo)], check=True)
    _git(repo, "remote", "add", "origin", MIRROR.format(module=module))
    _git(repo, "fetch", "-q", "--depth=1", "--filter=blob:none", "origin", "tag", f"v{version}")
    return repo


def _platform_of(entry: dict[str, Any], folder: str) -> str:
    if entry["Id"] in ONLY_ON:
        return ONLY_ON[entry["Id"]]
    if "/wayland/" in f"/{folder}/" or folder.startswith("src/3rdparty/protocol"):
        return "linux"  # the Wayland platform plugin
    return ""


def entries(version: str, work: Path) -> list[dict[str, Any]]:
    """Each attribution entry of the modules, with its module, folder and licence texts."""
    out = []
    for module in MODULES:
        repo = _clone(module, version, work)
        tag = f"v{version}"
        for path in _git(repo, "ls-tree", "-r", "--name-only", tag).split():
            if not path.endswith("qt_attribution.json") or path.startswith("tests/"):
                continue
            folder = str(PurePosixPath(path).parent)
            data = json.loads(_git(repo, "show", f"{tag}:{path}"), strict=False)
            for e in data if isinstance(data, list) else [data]:
                files = e.get("LicenseFiles") or (
                    [e["LicenseFile"]] if e.get("LicenseFile") else []
                )
                texts = [(f, _git(repo, "show", f"{tag}:{posixpath.normpath(f'{folder}/{f}')}"))
                         for f in files]  # fmt: skip
                out.append({**e, "module": module, "folder": folder, "texts": texts})
    return out


def _from_archive(url: str, sha256: str, member: str, work: Path) -> str:
    """A file of a release archive, as text (an HTML page without its tags)."""
    archive = work / url.rsplit("/", 1)[-1]
    subprocess.run(["curl", "-fsSL", "--retry", "3", "-o", str(archive), url], check=True)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != sha256:
        raise SystemExit(f"{archive.name}: the SHA-256 is not the pinned one")
    with tarfile.open(archive) as t:
        f = t.extractfile(member)
        if f is None:
            raise SystemExit(f"{archive.name}: {member} is missing")
        text = f.read().decode("utf-8")
    if member.endswith(".html"):
        text = html.unescape(re.sub(r"<[^>]*>", "", text))
        text = "\n".join(line.rstrip() for line in text.splitlines())
        text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text


def others(work: Path) -> list[tuple[str, str, str, str, str, str, str]]:
    """(platform, name, version, licence, where from, the version found in, licence text)."""
    out = []
    for platform, name, version, lic, url, tag, file, found in OTHERS:
        if tag.startswith("sha256:"):
            text = _from_archive(url, tag.removeprefix("sha256:"), file, work)
            origin = f"{url} (SHA-256 checked), {file}"
        else:
            repo = work / f"other-{tag}"
            subprocess.run(["git", "init", "-q", "--bare", str(repo)], check=True)
            _git(repo, "remote", "add", "origin", url)
            _git(repo, "fetch", "-q", "--depth=1", "--filter=blob:none", "origin", "tag", tag)
            text = _git(repo, "show", f"{tag}:{file}")
            origin = f"{url}, tag {tag}, {file}"
        out.append((platform, name, version, lic, origin, found, text))
    return out


def _lines(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(v).strip() for v in value]
    return [line.strip() for line in str(value or "").splitlines() if line.strip()]


def notice(
    version: str,
    platform: str,
    all_entries: list[dict[str, Any]],
    other: list[tuple[str, str, str, str, str, str, str]] = [],  # noqa: B006
) -> str:
    kept = [
        e for e in all_entries
        if e["Id"] not in NOT_SHIPPED and _platform_of(e, e["folder"]) in ("", platform)
    ]  # fmt: skip
    left = sorted({f"{e['Id']} ({NOT_SHIPPED[e['Id']]})" for e in all_entries
                   if e["Id"] in NOT_SHIPPED})  # fmt: skip
    out = [
        f"Qt {version}: the third-party code inside the Qt libraries of this package ({platform})",
        "",
        "Qt is used under the GNU Lesser General Public License v3 (LGPL-3.0-only, LGPL-3.0.txt).",
        "The Qt libraries hold code of other authors. Qt names it in the qt_attribution.json",
        f"files of its sources; this text lists those of the Qt modules {', '.join(MODULES)}",
        f"at the tag v{version} ({MIRROR.format(module='<module>')}), with their copyright",
        "lines and licence texts, as Qt states them. Some entries are optional in Qt and may not",
        "be built into these files. Left out, because no file of the package holds them:",
        *[f"  {x}" for x in left],
        f"Left out as well: the entries of the other platform than {platform}.",
        "Written by tools/qt_notices.py; not checked by a lawyer.",
        "",
    ]
    for e in sorted(kept, key=lambda x: (x["module"], x["folder"], x["Id"])):
        out += ["=" * 78, f"{e.get('Name', e['Id'])} (Id {e['Id']})"]
        if e.get("Version"):
            out.append(f"Version: {e['Version']}")
        out += [
            f"Qt module: {e['module']} ({e['folder']})",
            f"Use in Qt: {' '.join(_lines(e.get('QtUsage')))}",
            f"Licence: {e.get('License', '')} ({e.get('LicenseId', '')})",
            "Copyright:",
        ]
        out += [f"  {c}" for c in _lines(e.get("Copyright"))]
        for name, text in e["texts"]:
            out += ["", f"--- {name} ---", text.rstrip()]
        out.append("")
    mine = [o for o in other if o[0] == platform]
    if mine:
        out += ["=" * 78, "Other libraries in the Qt folder of this package (not Qt modules)", ""]
    for _p, name, ver, lic, origin, found, text in mine:
        out += ["=" * 78, f"{name} {ver}", f"Licence: {lic}", f"Version from: {found}",
                f"Licence text from: {origin}", "", text.rstrip(), ""]  # fmt: skip
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--qt", required=True, help="the Qt version of the packages (PySide6)")
    args = ap.parse_args(argv)
    with tempfile.TemporaryDirectory() as tmp:
        found = entries(args.qt, Path(tmp))
        other = others(Path(tmp))
    OUT.mkdir(parents=True, exist_ok=True)
    for platform in PLATFORMS:
        path = OUT / f"qt-third-party-{platform}.txt"
        path.write_text(notice(args.qt, platform, found, other), encoding="utf-8", newline="\n")
        print(f"wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
