# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""tools/source_archives.py: the source code of the bundled parts as release files (the plan from
a package, the checks that stop the release, the archive). The real downloads run in the release
build and in the CI job `package`; these tests download nothing."""

from __future__ import annotations

import hashlib
import importlib
import io
import json
import re
import sys
import tarfile
import zipfile
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"


def _tool(name: str) -> ModuleType:
    if str(TOOLS) not in sys.path:
        sys.path.insert(0, str(TOOLS))
    return importlib.import_module(name)


S = _tool("source_archives")
TOP = "harness-design-studio-9.1.0"
WIN_QT = [
    "Qt6Core.dll", "Qt6Gui.dll", "Qt6Svg.dll", "Qt6SvgWidgets.dll", "Qt6Widgets.dll",
    "MSVCP140.dll", "VCRUNTIME140_1.dll", "opengl32sw.dll", "pyside6.abi3.dll",
    "plugins/iconengines/qsvgicon.dll", "plugins/imageformats/qgif.dll",
    "plugins/imageformats/qsvg.dll", "plugins/imageformats/qtiff.dll",
    "plugins/imageformats/qwebp.dll", "plugins/platforms/qwindows.dll",
    "plugins/styles/qmodernwindowsstyle.dll",
]  # fmt: skip
LINUX_QT = [
    "Qt/lib/libQt6Core.so.6", "Qt/lib/libQt6DBus.so.6", "Qt/lib/libQt6WaylandClient.so.6",
    "Qt/lib/libQt6WlShellIntegration.so.6", "Qt/lib/libQt6Svg.so.6", "Qt/lib/libicuuc.so.73",
    "Qt/plugins/platforms/libqxcb.so", "Qt/plugins/platforms/libqwayland.so",
    "Qt/plugins/wayland-decoration-client/libadwaita.so",
    "Qt/plugins/wayland-shell-integration/libxdg-shell.so",
    "Qt/plugins/egldeviceintegrations/libqeglfs-kms-integration.so",
    "Qt/plugins/imageformats/libqjpeg.so", "Qt/plugins/imageformats/libqicns.so",
    "QtCore.abi3.so", "libpyside6.abi3.so.6.12",
]  # fmt: skip
SOURCES_TXT = "- Qt for Python 6.12.1 (PySide6, shiboken6): https://download.qt.io/x\n"


def _windows_components(**versions: str) -> dict[str, object]:
    parts = [("Graphviz", "EPL-1.0", versions.get("Graphviz", "16.1.2")),
             ("GLib", "LGPL-2.1-or-later", versions.get("GLib", "2.78.4.0")),
             ("cairo", "LGPL-2.1-only OR MPL-1.1", ""),
             ("FreeType", "FTL OR GPL-2.0-or-later", "2.12.1"),
             ("zlib", "Zlib", "1.3.1"),
             ("MSVC run time", "LicenseRef-MSVC-Redistributable", "14.0"),
             # embedded under its exception: no source owed (LIC-06 put it into the list)
             ("PyInstaller bootloader", "GPL-2.0-or-later WITH Bootloader-exception", "6.22.3"),
             ("Mesa (opengl32sw.dll)", "MIT AND NCSA", "11.2.2")]  # fmt: skip
    comps = [{"kind": "generic", "name": "CPython", "version": "3.14.2", "licence": "PSF-2.0"}]
    comps += [{"kind": "generic", "name": n, "licence": lic, "version": v} for n, lic, v in parts]
    return {"format": "hds-native-components", "platform": "windows", "components": comps}


def _table() -> dict[str, object]:
    def part(name: str, version: str, lic: str, url: str, **check: str) -> dict[str, object]:
        file = url.rsplit("/", 1)[-1]
        return {"part": name, "version": version, "licence": lic,
                "source": {"url": url, "file": file, **check}}  # fmt: skip

    return {
        "graphviz": "16.1.2",
        "not_needed": {"FreeType": "FTL"},
        "parts": [
            part("Graphviz", "16.1.2", "EPL-1.0", "https://example.org/graphviz-16.1.2.tar.xz",
                 sha256="0" * 64),
            part("GLib", "2.78.4", "LGPL-2.1-or-later", "https://example.org/glib-2.78.4.tar.xz",
                 sha512="1" * 128),
            part("cairo", "1.18.0", "LGPL-2.1-only OR MPL-1.1",
                 "https://example.org/cairo-1.18.0.tar.xz",
                 sha256_from="https://example.org/cairo-1.18.0.tar.xz.sha256sum"),
        ],
    }  # fmt: skip


def _zip(path: Path, components: dict[str, object], qt: list[str], sources: bool = True) -> Path:
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(f"{TOP}/LICENSES/components.json", json.dumps(components))
        if sources:
            z.writestr(f"{TOP}/LICENSES/SOURCES.txt", SOURCES_TXT)
        for f in qt:
            z.writestr(f"{TOP}/_internal/PySide6/{f}", b"")
    return path


def _targz(path: Path, components: dict[str, object], qt: list[str]) -> Path:
    with tarfile.open(path, "w:gz") as t:
        files = {"LICENSES/components.json": json.dumps(components), "LICENSES/SOURCES.txt":
                 SOURCES_TXT, **{f"_internal/PySide6/{f}": "" for f in qt}}  # fmt: skip
        for name, text in files.items():
            data = text.encode()
            info = tarfile.TarInfo(f"{TOP}/{name}")
            info.size = len(data)
            t.addfile(info, io.BytesIO(data))
    return path


def _linux_components() -> dict[str, object]:
    debs = [("libglib2.0-0t64", "glib2.0", "2.80.0-6ubuntu3.4"),
            ("libgio-2.0-0", "glib2.0", "2.80.0-6ubuntu3.4"),
            ("libgvc6", "graphviz", "2.42.2-9ubuntu0.1"),
            ("libpango-1.0-0", "pango1.0", "1.52.1+ds-1build1")]  # fmt: skip
    comps: list[dict[str, object]] = [{"kind": "generic", "name": "CPython", "version": "3.14.2"}]
    comps += [{"kind": "deb", "name": n, "version": v, "source": s, "source_version": v}
              for n, s, v in debs]  # fmt: skip
    return {"platform": "linux", "components": comps}


def _write_table(tmp: Path) -> Path:
    path = tmp / "sources-windows.json"
    path.write_text(json.dumps(_table()), encoding="utf-8")
    return path


# ---- the plan ------------------------------------------------------------------------------------
def test_the_windows_plan_holds_the_copyleft_parts_and_the_qt_modules_of_the_package(
    tmp_path: Path,
) -> None:
    pkg = _zip(tmp_path / "w.zip", _windows_components(), WIN_QT)
    p = S.plan(pkg, _write_table(tmp_path))
    assert (p.platform, p.version, p.qt) == ("windows", "9.1.0", "6.12.1")
    assert p.name == "harness-design-studio-9.1.0-source-windows"
    parts = [i.part for i in p.items]
    assert parts == ["Graphviz", "GLib", "cairo", "Qt qtbase", "Qt qtimageformats", "Qt qtsvg",
                     "Qt for Python (PySide6, shiboken6)"]  # fmt: skip
    assert not p.ubuntu
    qtbase = p.items[3]
    assert qtbase.url == ("https://download.qt.io/official_releases/qt/6.12/6.12.1/submodules/"
                          "qtbase-everywhere-src-6.12.1.tar.xz")  # fmt: skip
    assert qtbase.sha256_from == qtbase.url + ".sha256"
    assert p.items[-1].url.endswith(
        "/QtForPython/pyside6/PySide6-6.12.1-src/pyside-setup-everywhere-src-6.12.1.tar.xz"
    )


def test_the_linux_plan_holds_each_ubuntu_source_package_once_and_qtwayland(
    tmp_path: Path,
) -> None:
    pkg = _targz(tmp_path / "l.tar.gz", _linux_components(), LINUX_QT)
    p = S.plan(pkg)
    assert p.platform == "linux"
    assert [i.part for i in p.items] == [
        "Qt qtbase", "Qt qtimageformats", "Qt qtsvg", "Qt qtwayland",
        "Qt for Python (PySide6, shiboken6)",
    ]  # fmt: skip
    assert [(u.source, u.version, u.packages) for u in p.ubuntu] == [
        ("glib2.0", "2.80.0-6ubuntu3.4", ["libglib2.0-0t64", "libgio-2.0-0"]),
        ("graphviz", "2.42.2-9ubuntu0.1", ["libgvc6"]),
        ("pango1.0", "1.52.1+ds-1build1", ["libpango-1.0-0"]),
    ]


@pytest.mark.parametrize(
    ("rel", "module"),
    [
        ("Qt6Core.dll", "qtbase"),
        ("Qt/lib/libQt6XcbQpa.so.6", "qtbase"),
        ("Qt/lib/libQt6EglFsKmsGbmSupport.so.6", "qtbase"),
        ("Qt/plugins/imageformats/libqgif.so", "qtbase"),
        ("plugins/imageformats/qsvg.dll", "qtsvg"),
        ("Qt/lib/libQt6SvgWidgets.so.6", "qtsvg"),
        ("plugins/imageformats/qwbmp.dll", "qtimageformats"),
        ("Qt/plugins/platforms/libqwayland.so", "qtwayland"),
        ("Qt/plugins/wayland-graphics-integration-client/libqt-plugin-wayland-egl.so", "qtwayland"),
        ("Qt/lib/libicudata.so.73", ""),
        ("opengl32sw.dll", ""),
        ("MSVCP140_2.dll", ""),
        ("QtSvgWidgets.abi3.so", ""),
        ("libpyside6.abi3.so.6.12", ""),
        ("Qt/lib/libQt6Quick.so.6", None),
        ("plugins/sqldrivers/qsqlite.dll", None),
        ("Qt/translations/qtbase_de.qm", "qttranslations"),  # Linux; tools/freeze.py drops them
        ("translations/qt_fr.qm", "qttranslations"),  # Windows
        ("Qt/other/x.qm", None),
    ],
)
def test_each_qt_file_has_its_module(rel: str, module: str | None) -> None:
    assert S.qt_module(rel) == module


def test_a_qt_file_of_no_known_module_stops_the_plan(tmp_path: Path) -> None:
    pkg = _zip(tmp_path / "w.zip", _windows_components(), [*WIN_QT, "Qt6Quick.dll"])
    with pytest.raises(S.SourceError, match=r"Qt6Quick\.dll"):
        S.plan(pkg, _write_table(tmp_path))


def test_a_package_without_sources_txt_stops_the_plan(tmp_path: Path) -> None:
    pkg = _zip(tmp_path / "w.zip", _windows_components(), WIN_QT, sources=False)
    with pytest.raises(S.SourceError, match=r"LICENSES/SOURCES\.txt is missing"):
        S.plan(pkg, _write_table(tmp_path))


def test_another_graphviz_than_the_table_stops_with_the_command_to_pin_it(tmp_path: Path) -> None:
    pkg = _zip(tmp_path / "w.zip", _windows_components(Graphviz="16.2.0"), WIN_QT)
    with pytest.raises(S.SourceError, match=r"pin-windows --graphviz 16\.2\.0"):
        S.plan(pkg, _write_table(tmp_path))


def test_a_copyleft_part_without_source_or_of_another_version_stops_the_plan(
    tmp_path: Path,
) -> None:
    comps = _windows_components(GLib="2.80.0.0")
    assert isinstance(comps["components"], list)
    comps["components"].append({"name": "GTS", "licence": "LGPL-2.0-or-later", "version": ""})
    pkg = _zip(tmp_path / "w.zip", comps, WIN_QT)
    with pytest.raises(S.SourceError) as e:
        S.plan(pkg, _write_table(tmp_path))
    assert "GTS (LGPL-2.0-or-later) has no source" in str(e.value)
    assert "GLib: the package holds 2.80.0.0, the table names 2.78.4" in str(e.value)


# ---- the checks ----------------------------------------------------------------------------------
def test_a_download_with_another_hash_stops(tmp_path: Path) -> None:
    f = tmp_path / "a.tar.xz"
    f.write_bytes(b"source")
    good = S.Item("A", "1", "LGPL-2.1-only", "https://x/a.tar.xz", "a.tar.xz",
                  sha512=hashlib.sha512(b"source").hexdigest())  # fmt: skip
    assert S.check_file(f, good).startswith("SHA-512 pinned")
    bad = S.Item("A", "1", "LGPL-2.1-only", "https://x/a.tar.xz", "a.tar.xz", sha256="0" * 64)
    with pytest.raises(S.SourceError, match="SHA-256"):
        S.check_file(f, bad)
    published = S.Item("A", "1", "L", "https://x/a.tar.xz", "a.tar.xz", sha256_from="https://x/s")
    with pytest.raises(S.SourceError, match="no SHA-256"):
        S.check_file(f, published, "")
    digest = hashlib.sha256(b"source").hexdigest()
    assert "published at https://x/s" in S.check_file(f, published, digest)


def test_the_published_sha256_is_read_from_a_checksum_file() -> None:
    h = "a" * 64
    assert S.published_sha256(f"{h}  cairo-1.18.0.tar.xz\n", "cairo-1.18.0.tar.xz") == h
    assert S.published_sha256(f"{'b' * 64}  other.tar.xz\n{h} *p.tar.xz\n", "p.tar.xz") == h
    assert S.published_sha256(f"{h}\n", "x.tar.xz") == h
    assert S.published_sha256("nothing", "x.tar.xz") == ""


def test_fetch_writes_a_reproducible_archive_with_manifest_and_readme(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    blobs = {"https://example.org/a-1.tar.xz": b"aaa", "https://example.org/b-2.tar.xz": b"bbb",
             "https://example.org/b-2.sha256": f"{hashlib.sha256(b'bbb').hexdigest()}  b-2.tar.xz"
             .encode()}  # fmt: skip

    def curl(url: str, out: Path | None = None) -> str:
        if url not in blobs:
            raise S.SourceError("404")
        if out is None:
            return blobs[url].decode()
        out.write_bytes(blobs[url])
        return ""

    monkeypatch.setattr(S, "_curl", curl)
    items = [
        S.Item("A", "1", "LGPL-2.1-only", "https://example.org/a-1.tar.xz", "a-1.tar.xz",
               sha512=hashlib.sha512(b"aaa").hexdigest()),
        S.Item("B", "2", "EPL-1.0", "https://example.org/b-2.tar.xz", "b-2.tar.xz",
               sha256_from="https://example.org/b-2.sha256"),
    ]  # fmt: skip
    plan = S.Plan("9.1.0", "windows", "6.12.1", items, [])
    first = S.fetch(plan, tmp_path / "out1", tmp_path / "w1")
    second = S.fetch(plan, tmp_path / "out2", tmp_path / "w2")
    assert first.name == "harness-design-studio-9.1.0-source-windows.tar"
    assert first.read_bytes() == second.read_bytes()
    with tarfile.open(first) as t:
        members = t.getmembers()
        names = [m.name for m in members]
        manifest = t.extractfile(f"{plan.name}/MANIFEST.tsv").read().decode()  # type: ignore[union-attr]
        readme = t.extractfile(f"{plan.name}/README.txt").read().decode()  # type: ignore[union-attr]
    assert names == sorted(names)
    assert {(m.uid, m.gid, m.uname) for m in members} == {(0, 0, "")}
    assert f"{plan.name}/A-1/a-1.tar.xz" in names and f"{plan.name}/B-2/b-2.tar.xz" in names
    rows = [line.split("\t") for line in manifest.splitlines()]
    assert rows[0] == ["part", "version", "licence", "file", "sha256", "from", "checked"]
    assert rows[1][:5] == ["A", "1", "LGPL-2.1-only", "A-1/a-1.tar.xz",
                           hashlib.sha256(b"aaa").hexdigest()]  # fmt: skip
    assert rows[2][6] == "SHA-256 published at https://example.org/b-2.sha256"
    assert "Qt for Python 6.12.1" in readme and "MANIFEST.tsv" in readme

    blobs["https://example.org/a-1.tar.xz"] = b"changed"
    with pytest.raises(S.SourceError, match="SHA-512"):
        S.fetch(plan, tmp_path / "out3", tmp_path / "w3")
    del blobs["https://example.org/a-1.tar.xz"]
    with pytest.raises(S.SourceError, match=r"A 1: the download of https://example.org/a-1"):
        S.fetch(plan, tmp_path / "out4", tmp_path / "w4")
    assert not (tmp_path / "out4").exists()


def test_a_file_comes_from_its_mirror_when_its_host_does_not_answer_and_keeps_its_hash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    good, mirror = b"cairo source", "http://mirror.example.org/c_1.orig.tar.xz"
    blobs = {mirror: good}
    tried: list[str] = []

    def curl(url: str, out: Path | None = None) -> str:
        tried.append(url)
        if url not in blobs:
            raise S.SourceError("curl: (28) Failed to connect")
        assert out is not None
        out.write_bytes(blobs[url])
        return ""

    monkeypatch.setattr(S, "_curl", curl)
    item = S.Item("C", "1", "LGPL-2.1-only", "https://example.org/c-1.tar.xz", "c-1.tar.xz",
                  sha256=hashlib.sha256(good).hexdigest(), mirrors=(mirror,))  # fmt: skip
    plan = S.Plan("9.1.0", "windows", "6.12.1", [item], [])
    archive = S.fetch(plan, tmp_path / "out", tmp_path / "w")
    assert tried == [item.url, mirror]
    with tarfile.open(archive) as t:
        manifest = t.extractfile(f"{plan.name}/MANIFEST.tsv").read().decode()  # type: ignore[union-attr]
    row = manifest.splitlines()[1].split("\t")
    assert row[5] == mirror and row[6] == "SHA-256 pinned in packaging/sources-windows.json"
    # the mirror's file is checked against the same pinned hash: another file stops the run
    blobs[mirror] = b"something else"
    with pytest.raises(S.SourceError, match="SHA-256"):
        S.fetch(plan, tmp_path / "out2", tmp_path / "w2")
    del blobs[mirror]
    with pytest.raises(S.SourceError, match=r"C 1: the download of https://example.org/c-1"):
        S.fetch(plan, tmp_path / "out3", tmp_path / "w3")


def test_the_mirrors_are_official_places_of_the_same_file_and_need_a_pinned_hash(
    tmp_path: Path,
) -> None:
    assert S.mirrors_of("https://ftp.gnu.org/pub/gnu/gettext/g-1.tar.gz", "g-1.tar.gz", "1") == (
        "https://ftpmirror.gnu.org/gettext/g-1.tar.gz",
        "https://mirrors.kernel.org/gnu/gettext/g-1.tar.gz",
    )
    assert S.mirrors_of("https://ftp.gnu.org/gnu/libiconv/l-1.tar.gz", "l-1.tar.gz", "1")[0] == (
        "https://ftpmirror.gnu.org/libiconv/l-1.tar.gz"
    )
    sf = "https://sourceforge.net/projects/gts/files/gts/0.7.6/gts-0.7.6.tar.gz/download"
    assert S.mirrors_of(sf, "gts-0.7.6.tar.gz", "0.7.6") == (
        "https://downloads.sourceforge.net/project/gts/gts/0.7.6/gts-0.7.6.tar.gz",
    )
    cairo = "https://cairographics.org/releases/cairo-1.18.0.tar.xz"
    assert S.mirrors_of(cairo, "cairo-1.18.0.tar.xz", "1.18.0") == (
        f"{S.UBUNTU_POOL}/c/cairo/cairo_1.18.0.orig.tar.xz",
    )
    www = "https://www.cairographics.org/releases/cairo-1.18.6.tar.xz"
    assert S.mirrors_of(www, "cairo-1.18.6.tar.xz", "1.18.6") == (
        f"{S.UBUNTU_POOL}/c/cairo/cairo_1.18.6.orig.tar.xz",
    )
    # a GNU file already on the mirror network keeps kernel.org as its second place
    assert S.mirrors_of("https://ftpmirror.gnu.org/gnu/libiconv/l-1.tar.gz", "l-1.tar.gz", "1") == (
        "https://mirrors.kernel.org/gnu/libiconv/l-1.tar.gz",
    )
    assert S.mirrors_of("https://example.org/a-1.tar.xz", "a-1.tar.xz", "1") == ()
    # a part whose hash comes only from a checksum file of its own host gets no mirror
    pkg = _zip(tmp_path / "w.zip", _windows_components(), WIN_QT)
    items = {i.part: i for i in S.plan(pkg, _write_table(tmp_path)).items}
    assert items["cairo"].sha256_from and items["cairo"].mirrors == ()


def test_every_windows_part_with_a_second_place_has_a_pinned_hash() -> None:
    table = S.windows_table()
    for name in ("cairo", "Pango"):  # from the vcpkg SBOM (16.1.3) or the projects' checksum files
        src = next(p for p in table["parts"] if p["part"] == name)["source"]
        assert re.fullmatch(r"[0-9a-f]{64}", src.get("sha256", "")) or re.fullmatch(
            r"[0-9a-f]{128}", src.get("sha512", "")
        ), name
    for p in table["parts"]:
        src = p["source"]
        if S.mirrors_of(src["url"], src["file"], p["version"]):
            assert src.get("sha256") or src.get("sha512"), p["part"]


def test_a_qt_archive_and_its_checksum_also_come_from_the_qt_master_server(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pkg = _zip(tmp_path / "w.zip", _windows_components(), WIN_QT)
    qtbase = next(i for i in S.plan(pkg, _write_table(tmp_path)).items if i.part == "Qt qtbase")
    master = qtbase.url.replace(S.QT_BASE, S.QT_MASTER)
    assert qtbase.mirrors == (master,) and qtbase.sha256_mirrors == (master + ".sha256",)
    data = b"qtbase source"
    blobs = {
        master: data,
        master + ".sha256": f"{hashlib.sha256(data).hexdigest()}  {qtbase.file}\n".encode(),
    }

    def curl(url: str, out: Path | None = None) -> str:
        if url not in blobs:
            raise S.SourceError("curl: (28) Failed to connect")
        if out is None:
            return blobs[url].decode()
        out.write_bytes(blobs[url])
        return ""

    monkeypatch.setattr(S, "_curl", curl)
    plan = S.Plan("9.1.0", "windows", "6.12.1", [qtbase], [])
    with tarfile.open(S.fetch(plan, tmp_path / "out", tmp_path / "w")) as t:
        manifest = t.extractfile(f"{plan.name}/MANIFEST.tsv").read().decode()  # type: ignore[union-attr]
    row = manifest.splitlines()[1].split("\t")
    assert row[5] == master and row[6] == f"SHA-256 published at {qtbase.sha256_from}"


def test_a_failed_git_fetch_is_tried_again(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []

    def run(cmd: list[str], cwd: Path | None = None) -> str:
        calls.append(cmd)
        if len(calls) < 3:
            raise S.SourceError("could not resolve host")
        return "ok"

    monkeypatch.setattr(S, "_run", run)
    monkeypatch.setattr(S.time, "sleep", lambda _s: None)
    assert S._retry(["git", "fetch"]) == "ok" and len(calls) == 3

    def fail(cmd: list[str], cwd: Path | None = None) -> str:
        raise S.SourceError("could not resolve host")

    monkeypatch.setattr(S, "_run", fail)
    with pytest.raises(S.SourceError, match="resolve"):
        S._retry(["git", "fetch"], tries=2)


def test_the_command_stops_with_a_clear_message(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pkg = _zip(tmp_path / "w.zip", _windows_components(), WIN_QT, sources=False)
    assert S.main(["plan", "--package", str(pkg)]) == 1
    err = capsys.readouterr().err
    assert err.startswith("::error::The source archive cannot be made:")
    assert "SOURCES.txt is missing" in err


# ---- the table and the workflows -----------------------------------------------------------------
def test_the_windows_table_covers_every_copyleft_part_of_the_windows_graphviz_bundle() -> None:
    freeze = _tool("freeze")
    table = S.windows_table()
    gv = re.search(r"^windows\s+(\S+)", (ROOT / "packaging/graphviz.txt").read_text(), re.M)
    assert gv and table["graphviz"] == gv.group(1)
    assert re.fullmatch(r"[0-9a-f]{40}", table["dependencies_commit"])
    named = {p["part"] for p in table["parts"]} | set(table["not_needed"])
    copyleft = {
        part for _p, part, spdx, _t in freeze.WINDOWS_GV_LICENCES if S.COPYLEFT.search(spdx)
    }
    assert copyleft <= named, copyleft - named
    for p in table["parts"]:
        src = p["source"]
        assert src["url"].startswith("https://"), p["part"]
        assert src.get("sha512") or src.get("sha256") or src.get("sha256_from"), p["part"]
        if p["part"] != "Graphviz":
            port = p["port"]
            assert re.fullmatch(r"[0-9a-f]{40}", port["git_tree"]), p["part"]
            assert "portfile.cmake" in port["files"], p["part"]
            assert all(re.fullmatch(r"[0-9a-f]{64}", h) for h in port["files"].values())


def test_the_release_build_and_the_package_job_make_the_source_archives() -> None:
    release = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
    ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    check = (ROOT / ".github/workflows/release-check.yml").read_text(encoding="utf-8")
    build = release.split("\n  build:", 1)[1].split("\n  release:", 1)[0]
    assert 'source_archives.py fetch --package "${pkgs[0]}" --out dist' in build
    package = ci.split("\n  package:", 1)[1]
    assert "source_archives.py fetch" in package
    for text in (build, package):
        assert "Types: deb deb-src" in text
        assert "--only-upgrade $upgradable" in text
    assert "source-$p\\.tar$" in check
    assert "-source-linux.tar" in (ROOT / "CLAUDE.md").read_text(encoding="utf-8")


def test_the_readme_names_the_tag_with_the_build_scripts() -> None:
    """LIC-12: the sdist holds src/ and tests/, not tools/ and packaging/, which build the frozen
    packages and belong to the corresponding source; the README says where they are."""
    for platform in ("linux", "windows"):
        text = S.readme(S.Plan("9.1.0", platform, "6.12.1", [], []))
        assert "tools/, packaging/" in text
        assert f"{S.PROJECT_URL}/tree/v9.1.0" in text


def test_the_port_files_are_read_from_both_spdx_forms_of_vcpkg() -> None:
    """R-BLD-62: Graphviz 16.1.2's vcpkg names the port files by their build path; 16.1.3's
    names them `SPDXRef-port-file-N` relative to the port and also lists the built binaries."""
    old = {"files": [
        {"SPDXID": "SPDXRef-file-0", "fileName": "./C:/Users/x/vcpkg/ports/pango/portfile.cmake",
         "checksums": [{"algorithm": "SHA256", "checksumValue": "aa"}]},
        {"SPDXID": "SPDXRef-file-1", "fileName": "./C:/Users/x/vcpkg/ports/pango/vcpkg.json",
         "checksums": [{"algorithm": "SHA256", "checksumValue": "bb"}]},
    ]}  # fmt: skip
    new = {"files": [
        {"SPDXID": "SPDXRef-port-file-0", "fileName": "./portfile.cmake",
         "checksums": [{"algorithm": "SHA256", "checksumValue": "aa"}]},
        {"SPDXID": "SPDXRef-port-file-1", "fileName": "./vcpkg.json",
         "checksums": [{"algorithm": "SHA256", "checksumValue": "bb"}]},
        {"SPDXID": "SPDXRef-binary-file-0", "fileName": "./bin/pango-1.0-0.dll",
         "checksums": [{"algorithm": "SHA256", "checksumValue": "cc"}]},
    ]}  # fmt: skip
    want = {"portfile.cmake": "aa", "vcpkg.json": "bb"}
    assert S._port_files(old, "pango") == want
    assert S._port_files(new, "pango") == want
