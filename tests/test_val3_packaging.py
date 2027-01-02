# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""VAL3-05 to VAL3-08 (validation part 3 of 6.45.0): the .deb passes lintian, every component of
the SBOMs has an SPDX licence expression, the packages carry the licence text of the PyInstaller
bootloader, and the repository is REUSE compliant."""

from __future__ import annotations

import gzip
import importlib
import json
import re
import subprocess
import sys
import tarfile
import tomllib
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
TABLE = ROOT / "packaging" / "licences" / "native-licences.toml"

# The Ubuntu packages whose libraries the Linux package of 6.45.0 bundles (its SBOM)
RELEASE_6_45_UBUNTU = (
    "graphviz libblkid1 libbrotli1 libbsd0 libbz2-1.0 libcairo2 libcap2 libcdt5 libcgraph6 "
    "libcom-err2 libdatrie1 libdbus-1-3 libexpat1 libffi8 libfontconfig1 libfreetype6 "
    "libfribidi0 libgbm1 libgcrypt20 libglib2.0-0t64 libgpg-error0 libgraphite2-3 "
    "libgts-0.7-5t64 libgvc6 libharfbuzz0b libjpeg-turbo8 libkeyutils1 libltdl7 liblz4-1 "
    "liblzma5 libmd0 libmount1 libpango-1.0-0 libpangocairo-1.0-0 libpangoft2-1.0-0 "
    "libpathplan4 libpcre2-8-0 libpixman-1-0 libpng16-16t64 libselinux1 libssl3t64 libsystemd0 "
    "libthai0 libuuid1 libx11-6 libx11-xcb1 libxau6 libxcb-cursor0 libxcb-glx0 libxcb-icccm4 "
    "libxcb-image0 libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 libxcb-render0 "
    "libxcb-shape0 libxcb-shm0 libxcb-sync1 libxcb-util1 libxcb-xfixes0 libxcb-xkb1 libxdmcp6 "
    "libxext6 libxkbcommon-x11-0 libxkbcommon0 libxrender1 libzstd1 zlib1g"
).split()
# The libraries in pillow.libs of the Pillow 13.0.0 wheel of that package
RELEASE_6_45_PILLOW = (
    "libXau libavif libbrotlicommon libbrotlidec libfreetype libharfbuzz libjpeg liblcms2 "
    "liblzma libopenjp2 libpng16 libsharpyuv libtiff libwebp libwebpdemux libwebpmux libxcb "
    "libzstd"
).split()


def _tool(name: str) -> ModuleType:
    if str(TOOLS) not in sys.path:
        sys.path.insert(0, str(TOOLS))
    return importlib.import_module(name)


# ---- VAL3-05: lintian ----------------------------------------------------------------------------
def test_the_control_file_has_a_contact_and_a_real_short_description() -> None:
    bi = _tool("build_installer")
    text = bi.deb_control("6.45.0", ["libc6"], 100)
    assert bi.check_control(text) == []
    fields = dict(re.findall(r"^([A-Za-z-]+): (.*)$", text, re.M))
    assert re.fullmatch(r"[^<>]+ <\S+@\S+>", fields["Maintainer"])
    assert "@users.noreply.github.com" in fields["Maintainer"]  # a public address, no person
    assert fields["Bugs"].endswith("/issues")
    assert fields["Description"].strip().lower() not in ("harness design studio",)
    assert all(len(line) <= 80 for line in text.splitlines() if line.startswith(" "))
    bad = text.replace(fields["Maintainer"], "Harness Design Studio contributors")
    assert any("Maintainer" in p for p in bi.check_control(bad))
    bad = text.replace(
        f"Description: {fields['Description']}", "Description: Harness Design Studio"
    )
    assert any("short Description" in p for p in bi.check_control(bad))


def test_the_debian_changelog_is_the_section_of_the_version() -> None:
    bi = _tool("build_installer")
    md = (
        "# Changelog\n\nIntro.\n\n## 2.0.0\n\nOne summary line\nthat goes on.\n\n"
        "- **First change.** Its text with `code` and a long tail of words that the Debian "
        "changelog must wrap before the eightieth column of the line.\n"
        "- **Second change.** Short.\n\n## 1.0.0\n\n- **Old.** Not in it.\n"
    )
    text = bi.deb_changelog("2.0.0", md, when=1767225600)
    lines = text.splitlines()
    assert lines[0] == "harness-design-studio (2.0.0) stable; urgency=medium"
    assert lines[2] == "  * One summary line that goes on."
    assert "  * First change. Its text with code and" in text and "Old." not in text
    assert all(len(line) <= 80 for line in lines[:-1])  # the trailer has no limit
    assert re.fullmatch(r" -- [^<>]+ <\S+@\S+>  Thu, 01 Jan 2026 00:00:00 \+0000", lines[-1]), (
        lines[-1]
    )
    # a pre-release in the Debian form of the control file
    assert bi.deb_changelog("2.1.0rc1", md, when=0).startswith(
        "harness-design-studio (2.1.0~rc1) stable;"
    )


def test_the_debian_changelog_of_this_version_has_no_doubled_word() -> None:
    """lintian spelling-error-in-changelog (a warning, which stops the package job): a doubled
    word in the newest entry, as `config config` (the command and its folder) in the first
    6.47.0 notes. Write `config ./config` instead."""
    bi = _tool("build_installer")
    from hds import __version__

    text = bi.deb_changelog(__version__, (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
    doubled = [m.group(0) for m in re.finditer(r"\b(\w+)\s+\1\b", text, re.IGNORECASE)]
    assert not doubled


@pytest.mark.skipif(sys.platform == "win32", reason="file modes and links of the .deb tree")
def test_the_deb_has_a_changelog_manual_pages_overrides_and_0644_libraries(tmp_path: Path) -> None:
    bi = _tool("build_installer")
    app = bi.fake_frozen(tmp_path / "app", False)
    lib = app / "_internal" / "libfoo.so.1"
    lib.write_bytes(b"\x7fELF")
    lib.chmod(0o755)  # as the wheels and the build copy some libraries
    (app / "_internal" / "libbar.abi3.so.6.12").write_bytes(b"\x7fELF")
    (app / "_internal" / "libbar.abi3.so.6.12").chmod(0o755)
    root = bi.stage_deb(app, tmp_path / "deb", "6.45.0")
    opt = root / "opt" / "harness-design-studio"
    assert oct(lib.stat().st_mode & 0o777) == "0o755"  # the frozen folder is not changed
    assert oct((opt / "_internal" / "libfoo.so.1").stat().st_mode & 0o777) == "0o644"
    assert oct((opt / "_internal" / "libbar.abi3.so.6.12").stat().st_mode & 0o777) == "0o644"
    assert oct((opt / "harness-design-studio").stat().st_mode & 0o777) == "0o755"
    doc = root / "usr" / "share" / "doc" / "harness-design-studio"
    changelog = gzip.decompress((doc / "changelog.gz").read_bytes()).decode("utf-8")
    assert changelog.startswith("harness-design-studio (6.45.0) ")
    assert (doc / "changelog.gz").read_bytes()[4:8] == b"\0\0\0\0"  # no time in the header
    man = root / "usr" / "share" / "man" / "man1"
    for command in bi.COMMANDS:  # every command in /usr/bin has its page
        page = man / f"{command}.1.gz"
        assert page.exists(), command
        text = gzip.decompress(page.read_bytes()).decode("utf-8")
        assert text.startswith('.\\" SPDX-FileCopyrightText') and "\n.SH NAME\n" in text
    assert (man / "hds.1.gz").is_symlink()
    overrides = (root / "usr/share/lintian/overrides/harness-design-studio").read_text("utf-8")
    lines = overrides.splitlines()
    tags = [i for i, line in enumerate(lines) if not line.startswith("#")]
    assert tags, "no overrides"
    for i in tags:  # each override comes with its reason (the comment above it)
        assert lines[i].startswith("harness-design-studio: ")
        assert i > 0 and (lines[i - 1].startswith("#") or lines[i - 1].startswith(lines[i][:40]))
    for fixed in ("description-is-pkg-name", "malformed-contact", "no-changelog",
                  "shared-library-is-executable", "package-installs-python-bytecode",
                  "package-contains-vcs-control-file", "no-manual-page"):  # fmt: skip
        assert fixed not in overrides, fixed


# Hints of lintian 2.117 on the .deb of the CI package job (Python of actions/setup-python).
_DYNLOAD = "opt/harness-design-studio/_internal/python3.14/lib-dynload"
CI_HINTS = [
    "custom-library-search-path RUNPATH /opt/hostedtoolcache/Python/3.14.10/x64/lib"
    f" [{_DYNLOAD}/_json.cpython-314-x86_64-linux-gnu.so]",
    f"shared-library-lacks-prerequisites [{_DYNLOAD}/_heapq.cpython-314-x86_64-linux-gnu.so]",
]


@pytest.mark.parametrize("hint", CI_HINTS)
def test_an_override_matches_each_hint_of_the_ci_package(hint: str) -> None:
    bi = _tool("build_installer")
    tag, context = hint.split(" ", 1)
    patterns = [
        line.split(": ", 1)[1].split(" ", 1)[1]
        for line in bi.LINTIAN_OVERRIDES.splitlines()
        if not line.startswith("#")
        and line.split(": ", 1)[1].split(" ", 1)[0] == tag
        and " " in line.split(": ", 1)[1]
    ]
    # lintian matches the whole context, with * for any text
    rx = [re.compile(re.escape(p).replace(r"\*", ".*") + "$") for p in patterns]
    assert any(r.match(context) for r in rx), (tag, patterns)


def test_no_python_code_is_taken_for_a_licence_file() -> None:
    cl = _tool("collect_licences")
    assert cl.shipped_licence_file("graphviz-0.21.dist-info/licenses/LICENSE.txt")
    assert cl.shipped_licence_file("click-8.5.1.dist-info/licenses/LICENSE.txt")
    # graphviz/copying.py copies graphs; its .pyc made lintian report Python byte code
    assert not cl.shipped_licence_file("graphviz/copying.py")
    assert not cl.shipped_licence_file("graphviz/__pycache__/copying.cpython-314.pyc")


def test_the_freeze_leaves_the_gitignore_of_wireviz_out() -> None:
    fz = _tool("freeze")
    assert 'collect_data_files("wireviz", excludes=["**/.gitignore"])' in fz.spec_text(False)
    assert (ROOT / "src" / "wireviz" / ".gitignore").is_file()  # upstream keeps it


def test_the_ci_runs_lintian_on_the_deb() -> None:
    ci = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    runs = "\n".join(str(s.get("run", "")) for s in ci["jobs"]["package"]["steps"])
    assert "lintian --fail-on error,warning" in runs and "_amd64.deb" in runs


# ---- VAL3-06: SPDX licences in the SBOM ---------------------------------------------------------
def _table() -> dict[str, Any]:
    with TABLE.open("rb") as f:
        return tomllib.load(f)


def test_each_reviewed_licence_is_an_spdx_expression_with_its_basis() -> None:
    sbom = _tool("gen_sbom")
    table = _table()
    for kind in ("ubuntu", "pillow-libs"):
        for name, entry in table[kind].items():
            assert set(entry) <= {"licence", "basis", "note"}, name
            assert entry["basis"].strip(), name
            assert sbom.licences(entry["licence"]) == [{"expression": entry["licence"]}], name


def test_the_table_names_each_native_part_of_the_6_45_package() -> None:
    table = _table()
    assert sorted(RELEASE_6_45_UBUNTU) == sorted(table["ubuntu"])
    assert sorted(RELEASE_6_45_PILLOW, key=str.lower) == sorted(table["pillow-libs"], key=str.lower)
    # the Debian copyright files that do not settle the licence of the library itself say so
    assert {k for k, v in table["ubuntu"].items() if v.get("note")} >= {"libcom-err2", "libltdl7"}


def test_an_ubuntu_library_gets_the_reviewed_licence_and_an_unknown_one_stops_the_build(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fz = _tool("freeze")
    system = tmp_path / "system"
    system.mkdir()
    app = tmp_path / "app"
    (app / "_internal").mkdir(parents=True)
    for so in ("libuuid.so.1", "libnew.so.1"):
        (system / so).write_bytes(b"\x7fELF" + so.encode())
        (app / "_internal" / so).write_bytes(b"\x7fELF" + so.encode())
    owners = {"libuuid.so.1": ("libuuid1", "2.39", "util-linux", "2.39"),
              "libnew.so.1": ("libnew1", "1.0", "new", "1.0")}  # fmt: skip
    monkeypatch.setattr(fz, "LINUX_LIB_DIRS", (str(system),))
    monkeypatch.setattr(fz, "_dpkg_owner", lambda path: owners.get(Path(path).name))
    monkeypatch.setattr(fz, "_ubuntu_release", lambda: "24.04")
    with pytest.raises(SystemExit, match=r"libnew1: no reviewed licence in .*native-licences"):
        fz.native_components(app, False)
    (app / "_internal" / "libnew.so.1").unlink()
    comps = {c["name"]: c for c in fz.native_components(app, False)["components"]}
    uuid = comps["libuuid1"]
    # the Files: paragraph of libuuid/, not the GPL-2+ of util-linux's Files: * (6.45.0)
    assert uuid["licence"] == "BSD-3-Clause" and "libuuid/" in uuid["licence_basis"]
    sbom = _tool("gen_sbom")
    part = sbom.native_component(uuid, "ubuntu-24.04")
    assert part["licenses"] == [{"expression": "BSD-3-Clause"}]
    props = {p["name"]: p["value"] for p in part["properties"]}
    assert props["hds:licence-text"] == "LICENSES/ubuntu/libuuid1.copyright"
    assert "libuuid/" in props["hds:licence-basis"]


def test_the_pillow_libraries_get_one_spdx_expression(tmp_path: Path) -> None:
    fz = _tool("freeze")
    app = tmp_path / "app"
    libs = app / "_internal" / "pillow.libs"
    libs.mkdir(parents=True)
    for name in ("libwebp-51b0b3f7.so.7.2.0", "libjpeg-6dc8d115.so.62.4.0",
                 "libwebpmux-8fb1c9f6.so.3.1.2"):  # fmt: skip
        (libs / name).write_bytes(b"\x7fELF")
    comps = {c["name"]: c for c in fz.extra_components(app, False, "6.22.3")}
    pillow = comps[fz.PILLOW_LIBS]
    assert pillow["licence"] == "BSD-3-Clause AND IJG"  # no repeats, sorted
    assert "libjpeg: IJG AND BSD-3-Clause" in pillow["licence_basis"]
    (libs / "libnew-0123abcd.so.1").write_bytes(b"\x7fELF")
    with pytest.raises(SystemExit, match=r"libnew: no reviewed licence .*\[pillow-libs\]"):
        fz.extra_components(app, False, "6.22.3")
    assert fz.all_of(["MIT", "FTL OR GPL-2.0-or-later", "MIT AND Zlib"]) == (
        "(FTL OR GPL-2.0-or-later) AND MIT AND Zlib"
    )


def _tar(tmp_path: Path, components: list[dict[str, Any]]) -> Path:
    data = {"format": "hds-native-components", "version": 1, "platform": "linux",
            "distro": "ubuntu-24.04", "components": components}  # fmt: skip
    out = tmp_path / "harness-design-studio-1.0.0-linux-x86_64.tar.gz"
    raw = json.dumps(data).encode()
    with tarfile.open(out, "w:gz") as tf:
        info = tarfile.TarInfo("harness-design-studio-1.0.0/LICENSES/components.json")
        info.size = len(raw)
        import io

        tf.addfile(info, io.BytesIO(raw))
    return out


@pytest.mark.parametrize(
    ("licence", "code"), (("GPL-2+", 1), ("", 1), ("LGPL-2.1-or-later", 0))
)  # fmt: skip
def test_the_strict_sbom_stops_on_a_licence_that_is_no_spdx_expression(
    tmp_path: Path, licence: str, code: int
) -> None:
    deb = {"kind": "deb", "name": "libfoo1", "version": "1", "source": "foo",
           "source_version": "1", "licence": licence,
           "files": ["_internal/libfoo.so.1"]}  # fmt: skip
    out = tmp_path / "sbom.json"
    done = subprocess.run(
        [sys.executable, str(TOOLS / "gen_sbom.py"), "-o", str(out), "--strict",
         "--package", str(_tar(tmp_path, [deb]))],
        capture_output=True, text=True, check=False,
    )  # fmt: skip
    assert done.returncode == code, done.stderr
    assert out.is_file()  # written all the same
    if code:
        assert "libfoo1 1: " in done.stderr and "no SPDX licence expression" in done.stderr


def test_the_release_and_the_ci_build_the_sbom_strictly() -> None:
    for name in ("release.yml", "ci.yml"):
        text = (ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")
        steps = [s for s in text.split("- name: ") if "tools/gen_sbom.py" in s]
        assert steps and all("--strict" in s for s in steps), name


# ---- VAL3-07: the licence text of the PyInstaller bootloader ------------------------------------
def test_the_licence_folder_names_the_pyinstaller_bootloader_and_hooks(tmp_path: Path) -> None:
    fz = _tool("freeze")
    app = tmp_path / "app"
    app.mkdir()
    (app / "harness-design-studio").write_bytes(b"\x7fELF")
    text = fz.licences_readme(app, False)
    assert "PyInstaller bootloader in each program (harness-design-studio)" in text
    assert "GPL-2.0-or-later WITH Bootloader-exception" in text
    assert f"{fz.PYINSTALLER_LICENCE} (PyInstaller's COPYING.txt)" in text
    names = [c["name"] for c in fz.extra_components(app, False, "6.22.3")]
    assert names[:2] == [fz.PYINSTALLER_BOOTLOADER, fz.PYINSTALLER_HOOKS]


def test_pyinstallers_own_licence_text_is_what_the_packages_carry() -> None:
    pytest.importorskip("PyInstaller")  # the freeze extra (the package job installs it)
    fz = _tool("freeze")
    text = fz.pyinstaller_licence().read_text(encoding="utf-8")
    assert "Bootloader Exception" in text and "GNU GENERAL PUBLIC LICENSE" in text
    assert "Apache License" in text  # the run-time hooks


# ---- VAL3-08: REUSE ------------------------------------------------------------------------------
def _ids(expression: str) -> set[str]:
    return {t for t in re.findall(r"[A-Za-z0-9.+-]+", expression) if t not in ("AND", "OR", "WITH")}


def test_licenses_holds_a_text_for_each_licence_that_reuse_toml_names() -> None:
    reuse = tomllib.loads((ROOT / "REUSE.toml").read_text(encoding="utf-8"))
    used: set[str] = set()
    for note in reuse["annotations"]:
        assert note["SPDX-License-Identifier"] and note["SPDX-FileCopyrightText"]
        used |= _ids(note["SPDX-License-Identifier"])
    texts = {p.stem for p in (ROOT / "LICENSES").glob("*.txt")}
    # MIT: only in LICENSE-icons.txt, which REUSE leaves out by its name (a LICENSE file)
    assert used - {"MIT"} <= texts, used - texts
    wireviz = next(n for n in reuse["annotations"] if "src/wireviz/**" in n["path"])
    assert "WireViz contributors" in wireviz["SPDX-FileCopyrightText"]


def test_the_ci_runs_reuse_lint() -> None:
    ci = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    runs = "\n".join(str(s.get("run", "")) for s in ci["jobs"]["test"]["steps"])
    assert "reuse lint" in runs


def test_the_repository_is_reuse_compliant() -> None:
    reuse = pytest.importorskip("reuse")  # CI: the REUSE step of the test job installs it
    assert reuse
    done = subprocess.run(
        [sys.executable, "-m", "reuse", "--root", str(ROOT), "lint"],
        capture_output=True, text=True, check=False,
    )  # fmt: skip
    assert done.returncode == 0, done.stdout[-3000:]
