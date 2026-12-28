# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The packaging tools: tools/build_installer.py (self test, SHA256SUMS, the .deb control file and
the Inno Setup script, reproducible archives, the pinned versions of packaging/constraints.txt),
tools/gen_sbom.py (CycloneDX), tools/check_vulnerabilities.py (offline), tools/release_bundle.py
(the bundle and the configuration file) and the start script packaging/frozen_entry.py. None of
them uses the network; nothing heavy is built here."""

from __future__ import annotations

import collections
import hashlib
import importlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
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


def _entry() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "frozen_entry", ROOT / "packaging" / "frozen_entry.py"
    )
    assert spec and spec.loader
    entry = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(entry)
    return entry


def _run(name: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(TOOLS / name), *args],
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )


# ---- build_installer -----------------------------------------------------------------------------
def test_a_held_file_does_not_fail_a_finished_build(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """R9: WinError 32 on the temporary folder (a virus scanner holds a file that was just
    written) stopped the package job of 6.11.0 after the setup was built. The removal tries
    again, then leaves the folder with a warning."""
    bi = _tool("build_installer")
    real = shutil.rmtree
    held = {"times": 2}

    def rmtree(path: object) -> None:
        if held["times"]:
            held["times"] -= 1
            raise PermissionError(32, "being used by another process", "freetype.dll")
        real(path)  # type: ignore[arg-type]

    monkeypatch.setattr(bi.shutil, "rmtree", rmtree)
    pauses: list[float] = []
    folder = tmp_path / "work"
    (folder / "bin").mkdir(parents=True)
    assert bi.remove_tree(folder, sleep=pauses.append)
    assert not folder.exists() and len(pauses) == 2
    held["times"] = 100
    folder.mkdir()
    assert not bi.remove_tree(folder, tries=3, sleep=pauses.append)
    assert folder.exists() and "warning: left the temporary folder" in capsys.readouterr().err
    held["times"] = 0
    with bi.build_folder("hds-test-") as work:
        (work / "a.txt").write_text("x", encoding="utf-8")
    assert not work.exists()


def test_build_installer_selftest_passes() -> None:
    proc = _run("build_installer.py", "--selftest")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "self test: OK" in proc.stdout
    assert "dpkg-deb" in proc.stdout and "ISCC" in proc.stdout  # the tool chain is reported


def test_sha256sums_format_and_check(tmp_path: Path) -> None:
    bi = _tool("build_installer")
    a = tmp_path / "b-file.whl"
    b = tmp_path / "a-file.tar.gz"
    a.write_bytes(b"wheel")
    b.write_bytes(b"archive")
    sums = bi.write_sums([a, b], tmp_path / "SHA256SUMS")
    lines = sums.read_text(encoding="utf-8").splitlines()
    assert [ln.split("  ")[1] for ln in lines] == ["a-file.tar.gz", "b-file.whl"]  # sorted
    assert all(re.fullmatch(r"[0-9a-f]{64}  \S+", ln) for ln in lines)
    assert sums.read_bytes().endswith(b"\n") and b"\r" not in sums.read_bytes()
    assert bi.check_sums(sums) == []
    a.write_bytes(b"changed")
    assert any("another hash" in p for p in bi.check_sums(sums))
    sums.write_text("not a hash line\n", encoding="utf-8")
    assert bi.check_sums(sums)


def test_the_sums_file_does_not_list_itself(tmp_path: Path) -> None:
    bi = _tool("build_installer")
    out = tmp_path / "SHA256SUMS"
    out.write_text("", encoding="utf-8")
    f = tmp_path / "x.zip"
    f.write_bytes(b"x")
    bi.write_sums([f, out], out)
    assert "SHA256SUMS" not in out.read_text(encoding="utf-8")


def test_deb_control_is_valid_and_the_check_catches_errors() -> None:
    bi = _tool("build_installer")
    control = bi.deb_control("1.2.3", ["libc6 (>= 2.39)", "libgl1"], 100)
    assert bi.check_control(control) == []
    assert bi.check_control(control.replace("Package: harness-design-studio", "Package: Bad_Name"))
    assert bi.check_control(control.replace("Version: 1.2.3\n", ""))
    assert bi.check_control(control.replace("libc6 (>= 2.39), ", ""))
    assert bi.check_control(control.replace("Depends: ", "Depends: python3, "))
    assert bi.check_control(control.replace("Depends: ", "Depends: graphviz, "))
    assert bi.check_control(control.rstrip("\n"))


def test_the_deb_needs_nothing_but_the_base_libraries_of_ubuntu() -> None:
    """The .deb holds Python, the packages, Qt and Graphviz: `dpkg -i` must work on a desktop
    without Python packages, PySide6 or Graphviz (the 6.1.0 package depended on universe
    packages and had no Qt)."""
    fz = _tool("freeze")
    deps = " ".join(fz.DEB_DEPENDS)
    assert "libc6 (>= 2.39)" in fz.DEB_DEPENDS
    for word in ("python", "graphviz", "pyside", "qt6", "xcb-cursor"):
        assert word not in deps.lower(), word
    for lib in ("libc.so.6", "libstdc++.so.6", "libGL.so.1", "libEGL.so.1", "libxcb.so.1"):
        assert fz.SYSTEM_LIB.match(lib), lib
    for lib in ("libgvc.so.6", "libcairo.so.2", "libpango-1.0.so.0", "libxcb-cursor.so.0",
                "libQt6Core.so.6", "libfontconfig.so.1"):  # fmt: skip
        assert not fz.SYSTEM_LIB.match(lib), lib


def test_the_package_refuses_network_capable_files(tmp_path: Path) -> None:
    """REQ-OFFLINE-04: the frozen program holds no network-capable native file. The spec of
    PyInstaller leaves them out, and the build stops when one is still in the folder."""
    fz = _tool("freeze")
    refused = [
        "_internal/PySide6/Qt/lib/libQt6Network.so.6",
        "_internal/libQt6Network.so.6",
        "_internal/PySide6/QtNetwork.abi3.so",
        "_internal/PySide6/Qt/plugins/tls/libqopensslbackend.so",
        "_internal/PySide6/Qt/plugins/networkinformation/libqnetworkmanager.so",
        "_internal/PySide6/Qt/plugins/platforms/libqvnc.so",
        "_internal/PySide6/Qt/plugins/generic/libqtuiotouchplugin.so",
        "_internal/libssl.so.3",
        "_internal/libgssapi_krb5.so.2",
        "_internal\\PySide6\\Qt6Network.dll",
        "_internal\\PySide6\\QtNetwork.pyd",
        "_internal\\PySide6\\plugins\\tls\\qschannelbackend.dll",
        "_internal\\_ssl.pyd",
        "_internal\\libssl-3.dll",
        "_internal\\libssl-3-x64.dll",
        "_internal/python3.14/lib-dynload/_ssl.cpython-314-x86_64-linux-gnu.so",
    ]
    kept = [
        "_internal/PySide6/Qt/lib/libQt6Core.so.6",
        "_internal/PySide6/Qt/lib/libQt6DBus.so.6",
        "_internal/PySide6/Qt/plugins/platforms/libqoffscreen.so",
        "_internal/PySide6/Qt/plugins/platforms/libqxcb.so",
        "_internal/libcrypto.so.3",
        "_internal\\libcrypto-3.dll",
        "_internal\\_socket.pyd",
        "_internal\\_hashlib.pyd",
        "_internal/python3.14/lib-dynload/_socket.cpython-314-x86_64-linux-gnu.so",
        "graphviz/bin/dot",
        "graphviz/lib/libgvc.so.6",
    ]
    for rel in refused:
        assert fz.refused_reason(rel), rel
    for rel in kept:
        assert fz.refused_reason(rel) is None, rel
    # every decision has a reason
    assert all(reason for _, reason in (*fz.REFUSED_FILES, *fz.KEPT_FILES))
    for module in ("ssl", "_ssl", "PySide6.QtNetwork", "PySide6.QtWebEngineCore"):
        assert module in fz.NETWORK_EXCLUDES
    spec = fz.spec_text(windows=False)
    assert "refused = re.compile(" in spec and "'PySide6.QtNetwork'" in spec
    assert "a.binaries = [b for b in a.binaries" in spec and "a.datas = [d for d in a.datas" in spec
    # the check of the frozen folder
    app = tmp_path / "app"
    (app / "_internal" / "PySide6" / "Qt" / "lib").mkdir(parents=True)
    (app / "_internal" / "PySide6" / "Qt" / "lib" / "libQt6Core.so.6").write_bytes(b"x")
    fz.check_no_network_files(app)
    (app / "_internal" / "libQt6Network.so.6").symlink_to("PySide6/Qt/lib/libQt6Network.so.6")
    with pytest.raises(SystemExit, match="libQt6Network"):
        fz.check_no_network_files(app)
    assert fz.network_files(app) == [
        ("_internal/libQt6Network.so.6", fz.refused_reason("libQt6Network.so.6"))
    ]


def test_the_freeze_leaves_out_the_qt_translations_that_hds_never_loads() -> None:
    """Qt reads its *.qm translations only through a QTranslator; hds installs none, so the
    packages leave them out and the source archives need no qttranslations."""
    fz = _tool("freeze")
    spec = fz.spec_text(windows=False)
    compile(spec, "spec", "exec")
    for folder in ("PySide6/Qt/translations/", "PySide6/translations/"):  # Linux, Windows
        assert folder in fz.QT_DATA_EXCLUDES and repr(folder) in spec
    for path in (ROOT / "src").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "QTranslator" not in text and "QLibraryInfo" not in text, path


def test_the_freeze_stops_on_a_python_distribution_without_licence_and_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fz = _tool("freeze")
    deps = _tool("runtime_deps")
    spec = fz.spec_text(windows=True)
    assert f"os.path.join(SPECPATH, {fz.PYTHON_MODULES!r})" in spec and "a.pure" in spec
    # click imports typing_extensions without declaring it: the closure names it all the same
    assert deps.IMPORTED_UNDECLARED["typing_extensions"][0] == "click"
    assert "typing-extensions" in deps.runtime_closure().dists
    owners = {"click": ["click"], "typing_extensions": ["typing_extensions"], "json": [],
              "bs4": ["beautifulsoup4"], "numpy": ["numpy"]}  # fmt: skip
    monkeypatch.setattr(
        fz, "python_distributions",
        lambda mods: {deps.norm(d): [m] for m in mods for d in owners.get(m, [])},
    )  # fmt: skip
    (tmp_path / fz.PYTHON_MODULES).write_text("click\njson\ntyping_extensions\n", "utf-8")
    fz.check_python_closure(tmp_path)
    (tmp_path / fz.PYTHON_MODULES).write_text("click\nbs4\nnumpy\n", "utf-8")
    with pytest.raises(SystemExit, match=r"beautifulsoup4 \(bs4\); numpy \(numpy\)"):
        fz.check_python_closure(tmp_path)


def test_the_ssl_importers_of_the_standard_library_guard_the_import() -> None:
    """The evidence for leaving `ssl` out of the package: each module of the standard library
    that imports it does so in a `try` block, so it still loads without it."""
    import ast
    import sysconfig

    stdlib = Path(sysconfig.get_paths()["stdlib"])
    unguarded = []
    for path in sorted(stdlib.glob("*.py")) + sorted(stdlib.glob("*/*.py")):
        if path.name == "ssl.py" or "test" in path.parts[-2:-1] or path.parent.name == "test":
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        except SyntaxError:
            continue
        guarded = {id(n) for t in ast.walk(tree) if isinstance(t, ast.Try) for b in t.body
                   for n in ast.walk(b)}  # fmt: skip
        for node in tree.body:
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                names = [node.module or ""]
            if any(n in ("ssl", "_ssl") for n in names) and id(node) not in guarded:
                unguarded.append(str(path.relative_to(stdlib)))
    assert unguarded == [], unguarded


def test_iss_check_catches_errors(tmp_path: Path) -> None:
    bi = _tool("build_installer")
    stage = tmp_path / "stage"
    (stage / "bin").mkdir(parents=True)
    (stage / "bin" / "hds-gui.cmd").write_text("", encoding="utf-8")
    (stage / "LICENSE").write_text("GPL", encoding="utf-8")
    (stage / "INSTALL.txt").write_text("x", encoding="utf-8")
    iss = bi.inno_script(stage, "1.2.3", tmp_path / "out", "setup")
    assert bi.check_iss(iss) == []
    assert "ArchitecturesAllowed=x64compatible" in iss and "MinVersion=10.0" in iss
    assert bi.check_iss(iss.replace("x64compatible", "x86compatible"))
    assert bi.check_iss(iss + '\n[Run]\nFilename: "x"\n')
    assert bi.check_iss(iss + "; https://example.invalid/\n")
    assert bi.check_iss(iss.replace("[Icons]", "[Other]"))


@pytest.mark.skipif(sys.platform == "win32", reason="the .deb is built on Linux (links)")
def test_the_deb_holds_the_frozen_program_and_links_the_commands(tmp_path: Path) -> None:
    import os

    bi = _tool("build_installer")
    app = bi.fake_frozen(tmp_path / "app", False)
    root = bi.stage_deb(app, tmp_path / "deb", "1.2.3")
    assert (root / "opt/harness-design-studio/harness-design-studio").is_file()
    assert (root / "opt/harness-design-studio/LICENSES").is_dir()
    for name in ("harness-design-studio", "harness-design-studio-gui", "hds", "hds-gui", "wireviz"):
        link = root / "usr" / "bin" / name
        assert os.readlink(link) == "/opt/harness-design-studio/harness-design-studio", name
    assert not list((root / "DEBIAN").glob("p*")), "no maintainer scripts"
    assert (root / "opt/harness-design-studio/harness-design-studio").stat().st_mode & 0o111


@pytest.mark.skipif(sys.platform == "win32", reason="the .tar.gz is built on Linux (links)")
def test_the_tar_has_the_commands_and_the_user_install_scripts(tmp_path: Path) -> None:
    bi = _tool("build_installer")
    app = bi.fake_frozen(tmp_path / "app", False)
    stage = bi.stage_bundle(app, tmp_path / "stage", "1.2.3", windows=False)
    tar = bi.make_tar(stage, tmp_path / "a.tar.gz", "x")
    import tarfile

    with tarfile.open(tar) as tf:
        assert tf.getmember("x/bin/hds-gui").linkname == "../harness-design-studio"
        assert tf.getmember("x/harness-design-studio-gui").issym()
        assert tf.getmember("x/install.sh").mode & 0o111
    assert "~/.local/opt/harness-design-studio" in bi.INSTALL_SH.replace("$HOME", "~")
    assert "is not a link of this program" in bi.INSTALL_SH  # never replaces a user's file
    assert "nothing else on the computer" in (stage / "INSTALL.txt").read_text(encoding="utf-8")


@pytest.mark.skipif(sys.platform == "win32", reason="uninstall.sh is a Linux shell script")
def test_uninstall_sh_removes_the_settings_file_of_the_workbench(tmp_path: Path) -> None:
    bi = _tool("build_installer")
    home = tmp_path / "home"
    config = home / ".config" / bi.SETTINGS_FOLDER
    config.mkdir(parents=True)
    (config / bi.SETTINGS_FILE).write_text("[General]\nrecent_files=/a.yml\n", encoding="utf-8")
    script = tmp_path / "uninstall.sh"
    script.write_text(bi.UNINSTALL_SH, encoding="utf-8")
    env = {"HOME": str(home), "PATH": os.environ.get("PATH", "/usr/bin:/bin")}
    done = subprocess.run(["sh", str(script)], env=env, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert not config.exists()  # the file is gone, and the folder with it when it is empty
    assert str(config) in done.stdout

    # another file in the settings folder stays, and so does the folder
    config.mkdir()
    (config / bi.SETTINGS_FILE).write_text("", encoding="utf-8")
    (config / "other.txt").write_text("keep", encoding="utf-8")
    done = subprocess.run(["sh", str(script)], env=env, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert sorted(p.name for p in config.iterdir()) == ["other.txt"]

    # XDG_CONFIG_HOME wins over ~/.config, as in Qt
    xdg = tmp_path / "xdg" / bi.SETTINGS_FOLDER
    xdg.mkdir(parents=True)
    (xdg / bi.SETTINGS_FILE).write_text("", encoding="utf-8")
    env["XDG_CONFIG_HOME"] = str(xdg.parent)
    assert subprocess.run(["sh", str(script)], env=env, capture_output=True).returncode == 0
    assert not xdg.exists() and (config / "other.txt").exists()


def test_uninstall_sh_names_the_settings_file_of_the_workbench() -> None:
    """The settings file in uninstall.sh is the one that the Workbench writes."""
    pytest.importorskip("PySide6")
    from hds.gui import recent

    bi = _tool("build_installer")
    assert (bi.SETTINGS_FOLDER, bi.SETTINGS_FILE) == (
        recent.ORGANISATION,
        f"{recent.APPLICATION}.ini",
    )


def test_the_windows_commands_start_the_frozen_programs() -> None:
    bi = _tool("build_installer")
    assert '"%~dp0..\\harness-design-studio.exe" %*' in bi.windows_cmd("hds")
    assert 'start "" "%~dp0..\\harness-design-studio-gui.exe"' in bi.windows_cmd("hds-gui")
    wv = bi.windows_cmd("wireviz")
    assert 'set "HDS_FROZEN_COMMAND=wireviz"' in wv and "setlocal" in wv
    assert "exit /b %ERRORLEVEL%" in bi.windows_cmd("harness-design-studio")


def test_the_frozen_program_selects_the_command_by_its_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entry = _entry()
    assert entry._command("/usr/bin/hds") == "cli"
    assert entry._command("/usr/bin/harness-design-studio") == "cli"
    assert entry._command("/usr/bin/hds-gui") == "gui"
    assert entry._command(r"C:\x\harness-design-studio-gui.exe") == "gui"
    assert entry._command("/usr/bin/wireviz") == "wireviz"


# ---- the PDF documents in the installer packages (tools/build_installer.py --docs) ---------------
def test_the_docs_folder_must_hold_pdf_documents(tmp_path: Path) -> None:
    """--docs takes the PDF files of the folder only, and stops the build (a release) when the
    folder is missing or holds no PDF."""
    bi = _tool("build_installer")
    docs = bi.fake_docs(tmp_path / "pdf")
    assert [p.name for p in docs] == sorted(bi.FAKE_DOCS)  # notes.txt is left out
    empty = tmp_path / "empty"
    empty.mkdir()
    for folder in (empty, tmp_path / "not-there"):
        with pytest.raises(SystemExit, match="--docs"):
            bi.collect_docs(folder)
        with pytest.raises(SystemExit, match="--docs"):  # before the build starts
            bi.main(["--docs", str(folder), "--dist", str(tmp_path / "dist"), "--only", "wheel"])
    assert not (tmp_path / "dist").exists()


@pytest.mark.skipif(sys.platform == "win32", reason="two names that differ in case only")
def test_two_pdf_names_that_are_one_file_on_windows_stop_the_build(tmp_path: Path) -> None:
    bi = _tool("build_installer")
    for name in ("HDS-UM_User-Manual.pdf", "HDS-UM_USER-Manual.pdf"):
        (tmp_path / name).write_bytes(b"%PDF-1.4\n")
    with pytest.raises(SystemExit, match="one file on Windows"):
        bi.collect_docs(tmp_path)


@pytest.mark.skipif(sys.platform == "win32", reason="the .deb and the .tar.gz are built on Linux")
def test_the_linux_packages_hold_the_pdf_documents(tmp_path: Path) -> None:
    """The .deb: /usr/share/doc/harness-design-studio/ next to copyright (dpkg removes them with
    the package). The .tar.gz: docs/ in the program folder (install.sh copies the folder,
    uninstall.sh removes it)."""
    bi = _tool("build_installer")
    bi.fake_docs(tmp_path / "pdf")
    (tmp_path / "pdf" / "HDS-BIG_Big.pdf").write_bytes(b"%PDF-1.4\n" + b"0" * 64 * 1024)
    docs = bi.collect_docs(tmp_path / "pdf")
    names = [p.name for p in docs]
    app = bi.fake_frozen(tmp_path / "app", False)
    root = bi.stage_deb(app, tmp_path / "deb", "1.2.3", docs)
    doc = root / "usr" / "share" / "doc" / "harness-design-studio"
    assert sorted(p.name for p in doc.iterdir()) == sorted(["copyright", *names])
    for name in names:
        assert (doc / name).read_bytes() == (tmp_path / "pdf" / name).read_bytes()
        assert (doc / name).stat().st_mode & 0o777 == 0o644
    assert not (root / "opt" / "harness-design-studio" / "docs").exists()

    def installed_kib(deb_root: Path) -> int:
        control = (deb_root / "DEBIAN" / "control").read_text(encoding="utf-8")
        return int(re.findall(r"^Installed-Size: (\d+)$", control, re.M)[0])

    bare = bi.stage_deb(app, tmp_path / "deb0", "1.2.3")
    assert installed_kib(root) >= installed_kib(bare) + 64  # the PDF documents are counted

    stage = bi.stage_bundle(app, tmp_path / "linux", "1.2.3", windows=False, docs=docs)
    with tarfile.open(bi.make_tar(stage, tmp_path / "a.tar.gz", "x")) as tf:
        for name in names:
            member = tf.getmember(f"x/docs/{name}")
            assert member.isfile() and member.mode == 0o644
    text = (stage / "INSTALL.txt").read_text(encoding="utf-8")
    assert "docs/ folder" in text and "~/.local/opt/harness-design-studio/docs" in text
    assert "/usr/share/doc/harness-design-studio" in text
    assert 'cp -a "$here" "$dest.new"' in bi.INSTALL_SH  # docs/ goes with the folder
    assert 'rm -rf "$dest"' in bi.UNINSTALL_SH


def test_the_windows_packages_hold_the_pdf_documents(tmp_path: Path) -> None:
    """The .zip and the setup: docs\\ in the program folder; the setup makes the Start menu
    shortcut Documentation to it, and an update first removes the PDFs of the old version."""
    bi = _tool("build_installer")
    docs = bi.fake_docs(tmp_path / "pdf")
    stage = bi.stage_bundle(bi.fake_frozen(tmp_path / "app", True), tmp_path / "s", "1.2.3",
                            windows=True, docs=docs)  # fmt: skip
    with zipfile.ZipFile(bi.make_zip(stage, tmp_path / "a.zip", "x")) as zf:
        assert {f"x/docs/{n}" for n in bi.FAKE_DOCS} <= set(zf.namelist())
    assert "docs\\ folder" in (stage / "INSTALL.txt").read_text(encoding="utf-8")
    iss = bi.inno_script(stage, "1.2.3", tmp_path / "out", "setup")
    assert bi.check_iss(iss) == []
    icons = iss.split("[Icons]", 1)[1].split("\n[", 1)[0]
    assert 'Name: "{group}\\Documentation"; Filename: "{app}\\docs"' in icons
    delete = iss.split("[InstallDelete]", 1)[1].split("\n[", 1)[0]
    assert 'Type: filesandordirs; Name: "{app}\\docs"' in delete
    # the files of [Files] (docs\\ too) and the shortcuts go with the uninstall of Inno Setup
    assert f'Source: "{stage}\\*"' in iss and "recursesubdirs" in iss


def test_without_docs_the_packages_hold_no_pdf(tmp_path: Path) -> None:
    """The package job of CI builds without --docs: no docs folder, no shortcut, no PDF words."""
    bi = _tool("build_installer")
    stage = bi.stage_bundle(bi.fake_frozen(tmp_path / "app", True), tmp_path / "s", "1.2.3",
                            windows=True)  # fmt: skip
    assert not (stage / "docs").exists()
    assert "PDF" not in (stage / "INSTALL.txt").read_text(encoding="utf-8")
    assert "Documentation" not in bi.inno_script(stage, "1.2.3", tmp_path, "setup")


def test_iss_removes_the_lib_folder_on_update_and_uninstall(tmp_path: Path) -> None:
    bi = _tool("build_installer")
    stage = tmp_path / "stage"
    (stage / "bin").mkdir(parents=True)
    (stage / "bin" / "hds-gui.pyw").write_text("", encoding="utf-8")
    (stage / "LICENSE").write_text("GPL", encoding="utf-8")
    (stage / "INSTALL.txt").write_text("x", encoding="utf-8")
    iss = bi.inno_script(stage, "1.2.3", tmp_path / "out", "setup")
    for section in ("[InstallDelete]", "[UninstallDelete]"):
        tail = iss.split(section, 1)[1].split("\n[", 1)[0]
        assert 'Type: filesandordirs; Name: "{app}\\lib"; Check: IsEarlierInstall' in tail, section


def test_setup_deletes_folders_only_over_an_earlier_install(tmp_path: Path) -> None:
    """AUD-71: setup into a folder that the user chose (C:\\Tools) keeps its bin, lib and docs:
    each delete runs only when the folder holds an earlier install of this program, and that is
    decided before the new files are copied."""
    bi = _tool("build_installer")
    stage = tmp_path / "stage"
    (stage / "bin").mkdir(parents=True)
    (stage / "LICENSE").write_text("GPL", encoding="utf-8")
    (stage / "INSTALL.txt").write_text("x", encoding="utf-8")
    iss = bi.inno_script(stage, "1.2.3", tmp_path / "out", "setup")
    for section in ("[InstallDelete]", "[UninstallDelete]"):
        entries = [
            ln
            for ln in iss.split(section, 1)[1].split("\n[", 1)[0].splitlines()
            if ln.startswith("Type:")
        ]
        assert entries and all(ln.endswith("; Check: IsEarlierInstall") for ln in entries)
    code = iss.split("[Code]", 1)[1]
    assert "function IsEarlierInstall(): Boolean;" in code
    assert f"Uninstall\\{{{bi.APP_ID.upper()}}}_is1" in code
    assert "'InstallLocation'" in code and "EarlierKnown := True" in code
    assert "if CurStep = ssInstall then\n    IsEarlierInstall();" in code
    assert bi.check_iss(iss) == []


def test_launcher_targets_come_from_the_entry_points(tmp_path: Path) -> None:
    bi = _tool("build_installer")
    root = bi.unpack_wheel(bi.fake_wheel(tmp_path, "1.2.3"), tmp_path / "w")
    eps = bi.entry_points(root)
    assert eps["console_scripts"]["harness-design-studio"] == "hds.cli:main"
    assert eps["console_scripts"]["hds"] == "hds.cli:main"  # the short alias
    assert eps["gui_scripts"]["harness-design-studio-gui"] == "hds.gui.app:main"
    assert eps["gui_scripts"]["hds-gui"] == "hds.gui.app:main"


# ---- gen_sbom ------------------------------------------------------------------------------------
def test_gen_sbom_is_valid_cyclonedx_and_deterministic(tmp_path: Path) -> None:
    out1, out2 = tmp_path / "a.json", tmp_path / "b.json"
    for out in (out1, out2):
        proc = _run("gen_sbom.py", "-o", str(out))
        assert proc.returncode == 0, proc.stderr
    assert out1.read_bytes() == out2.read_bytes()
    sbom = json.loads(out1.read_text(encoding="utf-8"))
    assert sbom["bomFormat"] == "CycloneDX"
    assert sbom["specVersion"] == "1.5"
    assert re.fullmatch(r"urn:uuid:[0-9a-f-]{36}", sbom["serialNumber"])
    assert sbom["metadata"]["component"]["name"] == "harness-design-studio"
    names = [c["name"].lower() for c in sbom["components"]]
    assert "pyyaml" in names and "click" in names
    assert names == sorted(names)
    assert not {"pytest", "ruff", "mypy"} & set(names)  # the dev extra is not shipped
    refs = {c["bom-ref"] for c in sbom["components"]} | {sbom["metadata"]["component"]["bom-ref"]}
    for dep in sbom["dependencies"]:
        assert dep["ref"] in refs and set(dep["dependsOn"]) <= refs
    for c in sbom["components"]:
        assert c["purl"].startswith("pkg:pypi/") and c["licenses"], c


# ---- check_vulnerabilities -----------------------------------------------------------------------
def test_without_a_database_nothing_is_checked_and_that_is_a_failure() -> None:
    """A scan that cannot run is not a pass (REQ-SEC-01): exit 2, never "no known ..."."""
    proc = _run("check_vulnerabilities.py")
    assert proc.returncode == 2
    assert "not checked" in proc.stdout
    assert "no known vulnerabilities" not in proc.stdout
    proc = _run("check_vulnerabilities.py", "--json")
    assert proc.returncode == 2 and json.loads(proc.stdout)["status"] == "not checked"


def test_an_empty_database_or_sbom_is_not_a_pass(sbom_file: Path, tmp_path: Path) -> None:
    empty = tmp_path / "empty"
    empty.mkdir()
    proc = _run("check_vulnerabilities.py", "--sbom", str(sbom_file), "--db", str(empty))
    assert proc.returncode == 2 and "no advisories" in proc.stderr
    db = tmp_path / "db.json"
    db.write_text(json.dumps([{"id": "EXAMPLE-1", "package": "x", "versions": ["1"]}]), "utf-8")
    bare = tmp_path / "bare.json"
    bare.write_text(json.dumps({"bomFormat": "CycloneDX", "components": []}), encoding="utf-8")
    proc = _run("check_vulnerabilities.py", "--sbom", str(bare), "--db", str(db))
    assert proc.returncode == 2 and "no components" in proc.stderr


def test_a_withdrawn_advisory_is_not_reported(sbom_file: Path, tmp_path: Path) -> None:
    db = tmp_path / "db.json"
    db.write_text(
        json.dumps(
            [
                {
                    "id": "EXAMPLE-W",
                    "package": "PyYAML",
                    "specifier": ">=0",
                    "withdrawn": "2026-01-01T00:00:00Z",
                }
            ]
        ),  # fmt: skip
        encoding="utf-8",
    )
    proc = _run("check_vulnerabilities.py", "--sbom", str(sbom_file), "--db", str(db))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "no known vulnerabilities" in proc.stdout


@pytest.fixture(scope="module")
def sbom_file(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("sbom") / "sbom.json"
    assert _run("gen_sbom.py", "-o", str(out)).returncode == 0
    return out


def test_an_affected_component_is_reported(sbom_file: Path, tmp_path: Path) -> None:
    db = tmp_path / "db.json"
    db.write_text(
        json.dumps(
            [
                {"id": "EXAMPLE-1", "package": "PyYAML", "specifier": ">=0", "summary": "x"},
                {
                    "id": "EXAMPLE-OSV-2",
                    "affected": [
                        {
                            "package": {"ecosystem": "PyPI", "name": "click"},
                            "ranges": [{"type": "ECOSYSTEM", "events": [{"introduced": "0"}]}],
                        }
                    ],
                },
            ]
        ),
        encoding="utf-8",
    )
    proc = _run("check_vulnerabilities.py", "--sbom", str(sbom_file), "--db", str(db), "--json")
    assert proc.returncode == 1, proc.stdout + proc.stderr
    found = json.loads(proc.stdout)["found"]
    assert {f["id"] for f in found} == {"EXAMPLE-1", "EXAMPLE-OSV-2"}


def test_a_fixed_version_is_not_reported(sbom_file: Path, tmp_path: Path) -> None:
    db = tmp_path / "db"
    db.mkdir()
    (db / "a.json").write_text(
        json.dumps(
            {
                "id": "EXAMPLE-OSV-3",
                "affected": [
                    {
                        "package": {"ecosystem": "PyPI", "name": "pyyaml"},
                        "ranges": [
                            {"type": "ECOSYSTEM", "events": [{"introduced": "0"}, {"fixed": "1.0"}]}
                        ],
                        "versions": ["0.9"],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    proc = _run("check_vulnerabilities.py", "--sbom", str(sbom_file), "--db", str(db))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "no known vulnerabilities" in proc.stdout


def test_an_unusable_database_is_not_a_pass(sbom_file: Path, tmp_path: Path) -> None:
    proc = _run("check_vulnerabilities.py", "--sbom", str(sbom_file), "--db", str(tmp_path / "x"))
    assert proc.returncode == 2
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert _run("check_vulnerabilities.py", "--db", str(bad)).returncode == 2


# ---- the 5.3.0 names (from 6.1.0) ---------------------------------------------------------------
def test_release_files_have_the_names_of_5_3_0() -> None:
    bi = _tool("build_installer")
    assert bi.release_file("6.1.0", "linux-x86_64") == "harness-design-studio-6.1.0-linux-x86_64"
    assert bi.DEB_PACKAGE == "harness-design-studio" and bi.DEB_ARCH == "amd64"
    assert bi.APP_NAME == "Harness Design Studio"
    control = bi.deb_control("6.1.0", ["libc6 (>= 2.39)"], 1)
    assert "Architecture: amd64" in control
    assert "Conflicts: wireviz-hds" in control and "Replaces: wireviz-hds" in control
    # The workflows look for the release files by these names.
    for wf in ("ci.yml", "release.yml", "release-check.yml"):
        text = (ROOT / ".github" / "workflows" / wf).read_text(encoding="utf-8")
        for old_name in ("windows-x64", "-linux.tar.gz", "wireviz_hds-", "wireviz-hds_"):
            assert old_name not in text, f"{wf}: {old_name}"


def test_deb_has_a_menu_entry_with_the_logo(tmp_path: Path) -> None:
    bi = _tool("build_installer")
    entry = bi.DESKTOP_ENTRY
    assert "Name=Harness Design Studio" in entry and "Icon=harness-design-studio" in entry
    assert "Exec=harness-design-studio-gui %f" in entry
    for rel in (bi.APP_ICON_SVG, bi.APP_ICON_ICO):
        assert (ROOT / "src" / rel).is_file(), rel
    ico = (ROOT / "src" / bi.APP_ICON_ICO).read_bytes()
    assert ico[:4] == b"\x00\x00\x01\x00" and int.from_bytes(ico[4:6], "little") >= 4


def test_setup_updates_5_3_0_and_puts_bin_on_the_path(tmp_path: Path) -> None:
    bi = _tool("build_installer")
    stage = tmp_path / "stage"
    (stage / "bin").mkdir(parents=True)
    for name in ("harness-design-studio-gui.cmd", "hds-gui.cmd"):
        (stage / "bin" / name).write_text("", encoding="utf-8")
    (stage / "LICENSE").write_text("GPL", encoding="utf-8")
    (stage / "INSTALL.txt").write_text("x", encoding="utf-8")
    iss = bi.inno_script(stage, "6.1.0", tmp_path / "out", "setup")
    assert bi.check_iss(iss) == []
    assert "AppId={{6E1F0C52-3B8A-4D7E-9C41-A5D2B7F84E10}" in iss  # the id of 5.3.0
    assert iss.count('Name: "{group}\\Harness Design Studio"') == 1, "one entry, not the alias"
    assert 'Filename: "{app}\\harness-design-studio-gui.exe"' in iss
    assert 'IconFilename: "{app}\\harness-design-studio-gui.exe"' in iss
    assert "SetupIconFile=" in iss and "UninstallDisplayIcon=" in iss
    delete = iss.split("[InstallDelete]", 1)[1].split("\n[", 1)[0]
    for name in ("_internal", "cli", "harness-design-studio-gui.exe"):
        assert f'Name: "{{app}}\\{name}"' in delete
    code = iss.split("[Code]", 1)[1]
    assert "AddToUserPath(ExpandConstant('{app}\\bin'))" in code
    assert "RemoveFromUserPath(ExpandConstant('{app}\\cli'))" in code
    assert "ChangesEnvironment=yes" in iss
    assert bi.check_iss(iss + "\nprocedure X; begin Exec('a', '', '', 0, 0, R); end;\n")
    assert bi.check_iss(iss + '\n[Run]\nFilename: "x"\n')


def _build_info(version: str, platform: str) -> dict[str, object]:
    """EXAMPLE build part of the configuration file (the versions are not those of a release)."""
    return {"platform": platform, "commit": "0" * 40, "hds": version, "wireviz": "0.4.1",
            "python": "3.14.0", "graphviz": "9.0.0", "packages": {"pyyaml": "6.0.4"}}  # fmt: skip


def _fill_dist(dist: Path, version: str) -> None:
    dist.mkdir(parents=True, exist_ok=True)
    for name in (
        "sbom-linux.cdx.json",
        "sbom-windows.cdx.json",
        f"harness-design-studio-{version}.iss",
    ):
        (dist / name).write_text("{}", encoding="utf-8")
    for platform in ("linux", "windows"):
        (dist / f"build-info-{platform}.json").write_text(
            json.dumps(_build_info(version, platform)), encoding="utf-8"
        )
    (dist / "offline-audit-linux.json").write_text(json.dumps(_audit_report()), encoding="utf-8")
    (dist / "offline-audit-linux.md").write_text("# Offline audit: clean\n", encoding="utf-8")


def _audit_report(verdict: str = "clean") -> dict[str, object]:
    """EXAMPLE report of tools/offline_audit.py --installed (only the keys that check reads)."""
    return {"format": "hds-offline-audit", "version": 2, "verdict": verdict,
            "target": "installed program /usr/bin/harness-design-studio",
            "lanes": ["installed program", "strace", "canaries"]}  # fmt: skip


def test_release_bundle_build_and_check(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rb = _tool("release_bundle")
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1767225600")
    dist = tmp_path / "dist"
    _fill_dist(dist, "6.1.0")
    (dist / "harness-design-studio_6.1.0_amd64.deb").write_bytes(b"deb")
    out = rb.build(dist, "6.1.0")
    assert out.name == "harness-design-studio-6.1.0-release-bundle.tar"
    assert sorted(p.name for p in dist.iterdir()) == sorted(
        [out.name, "harness-design-studio_6.1.0_amd64.deb"]
    ), "the bundled files leave dist, the packages stay"
    assert rb.check(out, "6.1.0") == []
    first = out.read_bytes()
    _fill_dist(dist, "6.1.0")
    assert rb.build(dist, "6.1.0", tmp_path / out.name).read_bytes() == first  # reproducible


def test_the_bundle_holds_no_pdf_document(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The PDF documents are in the installer packages, not in the release bundle: build takes
    no PDF, the README says where they are, and check fails on a bundle with a PDF."""
    rb = _tool("release_bundle")
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1767225600")
    dist = tmp_path / "dist"
    _fill_dist(dist, "6.8.0")
    (dist / "docs-pdf").mkdir()
    (dist / "docs-pdf" / "HDS-IDX_Documentation-Index.pdf").write_bytes(b"%PDF-1.4")
    (dist / "harness-design-studio_6.8.0_amd64.deb").write_bytes(b"deb")
    out = rb.build(dist, "6.8.0")
    top = "harness-design-studio-6.8.0-release-bundle"
    with tarfile.open(out) as tf:
        names = tf.getnames()
        readme = tf.extractfile(f"{top}/README.txt")
        assert readme is not None
        text = readme.read().decode("utf-8")
    assert not [n for n in names if n.endswith(".pdf") or n.startswith(f"{top}/docs")]
    assert "documentation as PDF is in the installer packages" in text
    assert "docs/" not in text
    assert rb.check(out, "6.8.0") == []
    with tarfile.open(out, "a") as tf:  # a bundle of an older release, with docs/
        info = tarfile.TarInfo(f"{top}/docs/HDS-IDX_Documentation-Index.pdf")
        info.size = 8
        tf.addfile(info, io.BytesIO(b"%PDF-1.4"))
    problems = rb.check(out, "6.8.0")
    assert (
        "docs/HDS-IDX_Documentation-Index.pdf: the PDF documents belong in the installer packages"
        in problems
    )
    proc = _run("release_bundle.py", "check", str(out), "--version", "6.8.0", "--docs", "x.pdf")
    assert proc.returncode == 2 and "--docs" in proc.stderr  # the option is gone


def test_the_bundle_holds_the_offline_audit_of_the_installed_deb(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """REQ-OFFLINE-02: the release bundle holds the report of the offline audit of the installed
    .deb and its Markdown summary (not a separate release file), and its verdict is clean."""
    rb = _tool("release_bundle")
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1767225600")
    dist = tmp_path / "dist"
    _fill_dist(dist, "6.5.0")
    (dist / "harness-design-studio_6.5.0_amd64.deb").write_bytes(b"deb")
    out = rb.build(dist, "6.5.0")
    assert not list(dist.glob("offline-audit-*")), "the report is in the bundle, not a release file"
    top = "harness-design-studio-6.5.0-release-bundle"
    with tarfile.open(out) as tf:
        names = tf.getnames()
        readme = tf.extractfile(f"{top}/README.txt")
        assert readme is not None and b"offline-audit/" in readme.read()
    assert f"{top}/offline-audit/offline-audit-linux.json" in names
    assert f"{top}/offline-audit/offline-audit-linux.md" in names
    assert rb.check(out, "6.5.0") == []
    members = {"offline-audit/offline-audit-linux.md": b"# Offline audit: clean\n"}
    assert rb.check_offline_audit(members) == ["offline-audit/offline-audit-linux.json is missing"]
    for bad in (_audit_report("network attempt"), {**_audit_report(), "target": "source"},
                {**_audit_report(), "lanes": ["installed program"]}):  # fmt: skip
        members["offline-audit/offline-audit-linux.json"] = json.dumps(bad).encode()
        assert rb.check_offline_audit(members), bad


def _python(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, *args], capture_output=True, text=True, check=False)


def test_the_bundle_holds_the_usability_kit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-USE-07, R-USE-09: the release bundle holds the usability kit in `usability-kit/` (the
    sheets of every set as `sheets` writes them, the script for `score` and a README), listed in
    the configuration file; check fails when a file of the kit is missing or is not one (FU-04)."""
    rb = _tool("release_bundle")
    kit = _tool("usability_kit")
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1767225600")
    dist = tmp_path / "dist"
    _fill_dist(dist, "6.9.0")
    (dist / "harness-design-studio_6.9.0_amd64.deb").write_bytes(b"deb")
    out = rb.build(dist, "6.9.0")
    top = "harness-design-studio-6.9.0-release-bundle"
    with tarfile.open(out) as tf:
        data = {m.name.removeprefix(top + "/"): tf.extractfile(m).read()  # type: ignore[union-attr]
                for m in tf.getmembers() if m.isfile()}  # fmt: skip
    guide = (ROOT / "docs" / "GETTING_STARTED.md").read_text(encoding="utf-8")
    sheets = kit.bundle_files(guide)
    assert len(sheets) == 9
    for name, body in sheets.items():
        assert data[f"usability-kit/{name}"] == body.encode("utf-8"), name
    script = (ROOT / "tools" / "usability_kit.py").read_bytes().replace(b"\r\n", b"\n")
    assert data["usability-kit/usability_kit.py"] == script
    assert data["usability-kit/README.txt"].startswith(b"Harness Design Studio 6.9.0: usability")
    assert b"usability-kit/" in data["README.txt"]
    config = json.loads(data["harness-design-studio-6.9.0-configuration.json"])
    assert "usability-kit/ait-day-moderator.md" in config["bundle_files"]
    assert rb.check(out, "6.9.0") == []

    # The script of the bundle scores a table of answers on its own, outside the repository
    alone = tmp_path / "alone"
    alone.mkdir()
    (alone / "usability_kit.py").write_bytes(data["usability-kit/usability_kit.py"])
    answers = alone / "se-day-answers.csv"
    head = data["usability-kit/se-day-answers.csv"].decode()
    tasks = len(head.strip().split(",")) - 11
    answers.write_text(head + "P01," + "4,2," * 5 + "1," * (tasks - 1) + "1\n", encoding="utf-8")
    script_alone = str(alone / "usability_kit.py")
    proc = _python("-I", script_alone, "score", str(answers), "--json")
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout)["kit"] == "se-day"
    proc = _python("-I", script_alone, "sheets", str(alone / "out"))
    assert proc.returncode == 2 and "written already" in proc.stderr

    members = {k: v for k, v in data.items() if k != "usability-kit/se-day-tasks.md"}
    members["usability-kit/answers.csv"] = b"name,score\n"
    assert rb.check_kit(members) == [
        "usability-kit/se-day-tasks.md is missing",
        "usability-kit/answers.csv is not a table of answers of the kit",
    ]


def test_each_release_has_a_configuration_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """REQ-SCF-01: the bundle holds harness-design-studio-<version>-configuration.json with the
    versions of hds, WireViz, Python, Graphviz and the Python packages (installed and pinned),
    and the SHA-256 of each release file and of each bundle file."""
    rb = _tool("release_bundle")
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1767225600")
    dist = tmp_path / "dist"
    _fill_dist(dist, "6.4.0")
    deb = dist / "harness-design-studio_6.4.0_amd64.deb"
    deb.write_bytes(b"deb")
    (dist / "SHA256SUMS").write_text("", encoding="utf-8")  # not a file of the configuration
    out = rb.build(dist, "6.4.0")
    assert not list(dist.glob("build-info-*.json")), "the build parts are in the bundle now"
    top = "harness-design-studio-6.4.0-release-bundle"
    with tarfile.open(out) as tf:
        fh = tf.extractfile(f"{top}/harness-design-studio-6.4.0-configuration.json")
        assert fh is not None
        config = json.loads(fh.read())
        readme = tf.extractfile(f"{top}/README.txt")
        assert readme is not None and b"configuration.json" in readme.read()
    assert config["product"] == "Harness Design Studio" and config["version"] == "6.4.0"
    assert config["wireviz"] == "0.4.1" and config["commit"] == "0" * 40
    assert set(config["builds"]) == {"linux", "windows"}
    for build in config["builds"].values():
        assert build["python"] and build["graphviz"] and build["packages"]
    assert config["pinned_packages"]["pyside6-essentials"] == "6.12.1"
    assert config["release_files"] == {
        deb.name: {"sha256": hashlib.sha256(b"deb").hexdigest(), "size": 3}
    }
    assert {"README.txt", "sbom/sbom-linux.cdx.json"} <= set(config["bundle_files"])
    assert not [n for n in config["bundle_files"] if n.endswith(".pdf")]
    assert rb.check(out, "6.4.0") == []
    deb.write_bytes(b"another deb")
    assert any("another SHA-256" in p for p in rb.check(out, "6.4.0"))


def test_the_configuration_needs_both_builds_of_the_same_version(tmp_path: Path) -> None:
    rb = _tool("release_bundle")
    dist = tmp_path / "dist"
    _fill_dist(dist, "6.4.0")
    (dist / "build-info-windows.json").unlink()
    with pytest.raises(SystemExit, match="build-info-windows.json is missing"):
        rb.build(dist, "6.4.0")
    _fill_dist(dist, "6.3.0")
    with pytest.raises(SystemExit, match="not 6.4.0"):
        rb.build(dist, "6.4.0")


@pytest.mark.skipif(shutil.which("dot") is None, reason="needs Graphviz dot")
def test_the_build_part_names_python_graphviz_and_the_packages(tmp_path: Path) -> None:
    out = tmp_path / "build-info-linux.json"
    proc = _run("release_bundle.py", "info", "--platform", "linux", "--out", str(out))
    assert proc.returncode == 0, proc.stderr
    info = json.loads(out.read_text(encoding="utf-8"))
    rb = _tool("release_bundle")
    assert info["hds"] == rb._init_version(ROOT / "src" / "hds" / "__init__.py")
    assert info["wireviz"] == rb._init_version(ROOT / "src" / "wireviz" / "__init__.py")
    assert info["python"] == ".".join(map(str, sys.version_info[:3]))
    assert re.match(r"\d+\.\d+", info["graphviz"])
    assert "pyyaml" in info["packages"]


# ---- pinned versions and reproducible packages (REQ-BUILD-01, REQ-M7-04) -------------------------
# The dependencies of the freeze extra (PyInstaller) on Linux and Windows: the test computers do
# not install it, so its closure is listed here.
FREEZE_CLOSURE = ("pyinstaller", "pyinstaller-hooks-contrib", "altgraph", "packaging",
                  "setuptools", "pefile", "pywin32-ctypes")  # fmt: skip


def test_every_dependency_of_the_frozen_program_is_pinned_exactly() -> None:
    import tomllib

    pins_mod = _tool("pins")
    text = (ROOT / "packaging" / "constraints.txt").read_text(encoding="utf-8")
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.startswith("#")]
    assert lines and all(re.fullmatch(r"[a-z0-9-]+==[0-9][A-Za-z0-9.]*", ln) for ln in lines)
    pins = pins_mod.read_pins()
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    extras = project["optional-dependencies"]
    from packaging.requirements import Requirement

    for line in [*project["dependencies"], *extras["gui"], *extras["freeze"], *extras["dev"]]:
        assert pins_mod.norm(Requirement(line).name) in pins, line
    for line in [*extras["gui"], *extras["freeze"]]:
        req = Requirement(line)
        assert [sp.operator for sp in req.specifier] == ["=="], line
        assert pins[pins_mod.norm(req.name)] == next(iter(req.specifier)).version, line
    for name in FREEZE_CLOSURE:
        assert name in pins, name
    # the runtime closure that is installed here (hds, wireviz and the gui extra)
    deps = _tool("runtime_deps")
    closure = deps.runtime_closure()
    for name in closure.names():
        assert name == "harness-design-studio" or name in pins, name
    assert _tool("build_installer").check_pinned_extras() == []


def test_a_bad_constraints_line_or_another_version_is_found(tmp_path: Path) -> None:
    pins_mod = _tool("pins")
    bad = tmp_path / "c.txt"
    for text in ("pyyaml>=6\n", "pyyaml==6.0.4\nPyYAML==6.0.4\n"):
        bad.write_text(text, encoding="utf-8")
        with pytest.raises(ValueError):
            pins_mod.read_pins(bad)
    bi = _tool("build_installer")
    import yaml

    installed = getattr(yaml, "__version__", "6")
    assert bi.pin_problems({"pyyaml": installed}) == []
    assert bi.pin_problems({"pyyaml": "0.0.1"}) == [
        f"pyyaml {installed} is installed, constraints.txt pins 0.0.1"
    ]
    assert bi.pin_problems({"example-not-installed": "1.0"}) == []


@pytest.mark.skipif(sys.platform == "win32", reason="the .deb is built on Linux (links)")
@pytest.mark.skipif(shutil.which("dpkg-deb") is None, reason="needs dpkg-deb")
def test_the_deb_is_reproducible(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Two builds of the .deb with the same SOURCE_DATE_EPOCH have the same bytes, also when the
    files have other times (older than SOURCE_DATE_EPOCH: dpkg-deb keeps those)."""
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1767225600")
    bi = _tool("build_installer")
    app = bi.fake_frozen(tmp_path / "app", False)
    docs = bi.fake_docs(tmp_path / "pdf")  # with the PDF documents
    a = bi.build_deb(bi.stage_deb(app, tmp_path / "a", "1.2.3", docs), tmp_path / "a.deb")
    bi.touch(app, 1767225600 - 7 * 86400)
    bi.touch(tmp_path / "pdf", 1767225600 - 7 * 86400)
    old = os.umask(0o077)  # another umask: stage_deb sets the modes
    try:
        b = bi.build_deb(bi.stage_deb(app, tmp_path / "b", "1.2.3", docs), tmp_path / "b.deb")
    finally:
        os.umask(old)
    assert a is not None and b is not None
    assert a.read_bytes() == b.read_bytes()


def test_the_zip_is_reproducible(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1767225600")
    bi = _tool("build_installer")
    docs = bi.fake_docs(tmp_path / "pdf")
    stage = bi.stage_bundle(bi.fake_frozen(tmp_path / "app", True), tmp_path / "s", "1.2.3",
                            windows=True, docs=docs)  # fmt: skip
    a = bi.make_zip(stage, tmp_path / "a.zip", "x")
    bi.touch(stage, 1767225600 - 86400)
    assert bi.make_zip(stage, tmp_path / "b.zip", "x").read_bytes() == a.read_bytes()


# ---- the start check of the Linux packages (REQ-START-01) ----------------------------------------
def test_the_libraries_of_the_computer_are_those_the_package_does_not_hold() -> None:
    entry, fz = _entry(), _tool("freeze")
    for soname, _package in entry.HOST_LIBRARIES:
        assert fz.SYSTEM_LIB.match(soname), soname  # never bundled
    packages = {package for _, package in entry.HOST_LIBRARIES}
    depends = {d.split()[0] for d in fz.DEB_DEPENDS}
    assert {"libgl1", "libegl1", "libxcb1"} <= packages & depends


def test_a_missing_library_names_the_apt_line(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    entry = _entry()

    def load(soname: str) -> object:
        if soname in ("libEGL.so.1", "libxcb.so.1"):
            raise OSError(f"{soname}: cannot open shared object file")  # EXAMPLE: not installed
        return object()

    assert entry.missing_libraries(load) == [("libEGL.so.1", "libegl1"), ("libxcb.so.1", "libxcb1")]
    assert entry.missing_libraries(lambda s: object()) == []

    class NoWorkbench:
        @staticmethod
        def main() -> int:
            raise AssertionError("Qt must not start")

    monkeypatch.setitem(sys.modules, "hds.gui.app", NoWorkbench)
    monkeypatch.setattr(entry, "_load", load)
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("PATH", os.environ.get("PATH", ""))
    monkeypatch.setenv("NoDefaultCurrentDirectoryInExePath", "")  # main() sets it; restored after
    monkeypatch.delenv("HDS_FROZEN_COMMAND", raising=False)
    for argv in (["/usr/bin/hds-gui"], ["/usr/bin/harness-design-studio", "gui"]):
        monkeypatch.setattr(sys, "argv", argv)
        assert entry.main() == 2
        err = capsys.readouterr().err
        assert "sudo apt install libegl1 libxcb1\n" in err
        assert "libEGL.so.1, libxcb.so.1" in err


def test_the_library_check_is_for_the_linux_workbench_only(monkeypatch: pytest.MonkeyPatch) -> None:
    entry = _entry()
    started = []

    class Workbench:
        @staticmethod
        def main() -> int:
            started.append(True)
            return 0

    def load(soname: str) -> object:
        raise OSError(soname)

    monkeypatch.setitem(sys.modules, "hds.gui.app", Workbench)
    monkeypatch.setattr(entry, "_load", load)
    monkeypatch.setenv("PATH", os.environ.get("PATH", ""))
    monkeypatch.setenv("NoDefaultCurrentDirectoryInExePath", "")  # main() sets it; restored after
    monkeypatch.delenv("HDS_FROZEN_COMMAND", raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "argv", [r"C:\x\harness-design-studio-gui.exe"])
    assert entry.main() == 0 and started == [True]
    assert not entry._wants_gui("cli", ["hds", "render", "gui.yml"])
    assert not entry._wants_gui("wireviz", ["wireviz", "gui"])


# ---- the wheel metadata and the test options (AUD-40, AUD-66, AUD-67, AUD-69) ------------------


def _pyproject() -> dict[str, object]:
    import tomllib

    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def test_the_wheel_needs_the_python_that_hds_needs() -> None:
    """AUD-66, R-BLD-20: hds needs Python 3.11 (3.10 is end of life); the wheel must not install
    on 3.10, and ruff writes code for 3.11."""
    data = _pyproject()
    project = data["project"]
    assert isinstance(project, dict)
    assert project["requires-python"] == ">=3.11"
    classifiers = project["classifiers"]
    for minor in range(11, 15):
        assert f"Programming Language :: Python :: 3.{minor}" in classifiers
    assert "Programming Language :: Python :: 3.10" not in classifiers
    assert data["tool"]["ruff"]["target-version"] == "py311"
    assert not [d for d in project["dependencies"] if "python_version" in d]


def test_the_wheel_names_this_project_not_only_upstream() -> None:
    """AUD-69: `pip show` points to this repository; WireViz keeps its credit."""
    project = _pyproject()["project"]
    assert isinstance(project, dict)
    urls = project["urls"]
    assert urls["Homepage"] == "https://github.com/0h3xn4/wireviz_harness-design-studio"
    assert urls["Issues"].startswith(urls["Homepage"])
    assert urls["Upstream WireViz"] == "https://github.com/wireviz/WireViz"
    assert project["maintainers"] == [{"name": "0h3xn4"}]
    assert any("WireViz" in a["name"] for a in project["authors"])


def test_a_hanging_test_fails_after_a_timeout() -> None:
    """AUD-40: pytest-timeout stops a hanging test (a modal box) after 120 s."""
    tool = _pyproject()["tool"]
    assert isinstance(tool, dict)
    assert tool["pytest"]["ini_options"]["timeout"] == 120
    dev = _pyproject()["project"]["optional-dependencies"]["dev"]  # type: ignore[index]
    assert "pytest-timeout" in dev


def test_a_hanging_test_writes_its_stacks_before_the_timeout() -> None:
    """R-BLD-55: a test that hangs writes the stacks of its threads to the log (faulthandler)
    before pytest-timeout ends it: on Windows the timeout ends the whole xdist worker, and the
    log said only "node down: Not properly terminated" (PR 807, a Windows GUI worker)."""
    ini = _pyproject()["tool"]["pytest"]["ini_options"]  # type: ignore[index]
    assert 0 < ini["faulthandler_timeout"] < ini["timeout"]


def test_the_schema_test_and_coverage_have_their_tools() -> None:
    """AUD-67: tests/test_schema.py skips without jsonschema; CI measures coverage."""
    dev = _pyproject()["project"]["optional-dependencies"]["dev"]  # type: ignore[index]
    assert "jsonschema" in dev and "pytest-cov" in dev


# ---- the bundled Graphviz is started by its full path (AUD-43) ----------------------------------


def _fake_install(tmp_path: Path) -> tuple[Path, Path]:
    home = tmp_path / "app"
    name = "dot.exe" if sys.platform == "win32" else "dot"
    dot = home / "graphviz" / "bin" / name
    dot.parent.mkdir(parents=True)
    dot.write_text("", encoding="utf-8")
    return home, dot


def test_the_frozen_program_starts_the_bundled_dot_by_its_full_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from graphviz.backend import dot_command

    entry = _entry()
    home, dot = _fake_install(tmp_path)
    monkeypatch.setattr(dot_command, "DOT_BINARY", dot_command.DOT_BINARY)
    monkeypatch.setenv("PATH", "")
    monkeypatch.setenv("NoDefaultCurrentDirectoryInExePath", "")  # set again below; restored after
    entry._use_bundled_graphviz(str(home))
    assert Path(dot_command.DOT_BINARY) == dot and Path(dot_command.DOT_BINARY).is_absolute()
    assert dot_command.command("dot", "svg")[0] == dot_command.DOT_BINARY
    # no empty PATH entry (the current folder) after the Graphviz folder
    assert os.environ["PATH"] == str(dot.parent)
    assert os.environ["NoDefaultCurrentDirectoryInExePath"] == "1"


def test_the_path_keeps_its_entries_after_the_bundled_graphviz(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from graphviz.backend import dot_command

    entry = _entry()
    home, dot = _fake_install(tmp_path)
    monkeypatch.setattr(dot_command, "DOT_BINARY", dot_command.DOT_BINARY)
    monkeypatch.setenv("PATH", "a" + os.pathsep + "b")
    monkeypatch.setenv("NoDefaultCurrentDirectoryInExePath", "")
    entry._use_bundled_graphviz(str(home))
    assert os.environ["PATH"].split(os.pathsep) == [str(dot.parent), "a", "b"]


def test_a_program_folder_that_graphviz_cannot_read_goes_by_its_short_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R217 (R216 finding): installed in `C:\\Alati Č Ω\\HDS` (or a per-user setup under an
    account name such as Łukasz), the bundled dot found no plug-ins. The frozen program starts
    it by the short (8.3) name of its folder and points GVBINDIR there."""
    from graphviz.backend import dot_command

    from hds import dot_names

    entry = _entry()
    home, dot = _fake_install(tmp_path / "Alati Č Ω")
    short = tmp_path / "ALATI~1" / "app" / "graphviz" / "bin" / dot.name
    monkeypatch.setattr(dot_names, "codepage", lambda: "cp1252")
    monkeypatch.setattr(dot_names, "short_name", lambda p: str(short) if p == str(dot) else None)
    monkeypatch.setattr(dot_command, "DOT_BINARY", dot_command.DOT_BINARY)
    monkeypatch.setenv("PATH", "")
    monkeypatch.setenv("NoDefaultCurrentDirectoryInExePath", "")
    monkeypatch.setenv("GVBINDIR", "")
    entry._use_bundled_graphviz(str(home))
    assert Path(dot_command.DOT_BINARY) == short
    assert os.environ["PATH"] == str(short.parent)
    assert os.environ["GVBINDIR"] == str(short.parent)


def test_without_a_bundled_graphviz_nothing_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from graphviz.backend import dot_command

    entry = _entry()
    monkeypatch.setattr(dot_command, "DOT_BINARY", dot_command.DOT_BINARY)
    monkeypatch.setenv("PATH", "a")
    monkeypatch.setenv("NoDefaultCurrentDirectoryInExePath", "")
    before = dot_command.DOT_BINARY
    entry._use_bundled_graphviz(str(tmp_path))
    assert dot_command.DOT_BINARY == before and os.environ["PATH"] == "a"


# ---- the Windows Graphviz: only what dot needs, each file with its licence (AUD-46) -------------

# The files that the Windows Graphviz 16.1.2 bundle needs: dot.exe, the plug-ins core,
# dot_layout, neato_layout and pango, and the DLLs that they load (read from their import tables
# in the 6.11.0 .zip). The other ~65 files of its bin folder are left out.
GRAPHVIZ_16_CLOSURE = (
    "brotlicommon.dll", "brotlidec.dll", "bz2.dll", "cairo-2.dll", "cdt.dll", "cgraph.dll",
    "dot.exe", "ffi-8.dll", "fontconfig-1.dll", "freetype.dll", "fribidi-0.dll",
    "gio-2.0-0.dll", "glib-2.0-0.dll", "gmodule-2.0-0.dll", "gobject-2.0-0.dll", "gts.dll",
    "gvc.dll", "gvplugin_core.dll", "gvplugin_dot_layout.dll", "gvplugin_neato_layout.dll",
    "gvplugin_pango.dll", "harfbuzz.dll", "iconv-2.dll", "intl-8.dll", "libexpat.dll",
    "libpng16.dll", "msvcp140.dll", "pango-1.0-0.dll", "pangocairo-1.0-0.dll",
    "pangoft2-1.0-0.dll", "pangowin32-1.0-0.dll", "pathplan.dll", "pcre2-8.dll",
    "pixman-1-0.dll", "vcruntime140.dll", "vcruntime140_1.dll", "xdot.dll", "zlib1.dll",
)  # fmt: skip


def test_each_file_of_the_windows_graphviz_has_a_licence_text() -> None:
    fz = _tool("freeze")
    texts = ROOT / "packaging" / "licences" / "windows"
    for name in GRAPHVIZ_16_CLOSURE:
        entry = fz.windows_licence(name)
        assert entry is not None, name
        part, spdx, files = entry
        assert part and spdx and files, name
        for text in files:
            assert (texts / text).is_file(), f"{name}: {text}"
    # a file that nobody has named stops the build
    assert fz.windows_licence("gvpr.dll") is None and fz.windows_licence("tcl86t.dll") is None


def test_the_windows_graphviz_holds_only_what_dot_loads(tmp_path: Path) -> None:
    fz = _tool("freeze")
    imports = {
        "dot.exe": ["gvc.dll", "kernel32.dll"],
        "gvc.dll": ["cgraph.dll", "zlib1.dll"],
        "gvplugin_core.dll": ["gvc.dll"],
        "gvplugin_dot_layout.dll": ["gvc.dll"],
        "gvplugin_neato_layout.dll": ["gvc.dll", "gts.dll"],
        "gvplugin_pango.dll": ["Cairo-2.dll".lower()],
        "cairo-2.dll": ["pixman-1-0.dll"],
    }
    names = [*imports, "cgraph.dll", "zlib1.dll", "gts.dll", "pixman-1-0.dll", "gvpr.exe",
             "tcl86t.dll", "gvplugin_gd.dll", "config8"]  # fmt: skip
    for name in names:
        (tmp_path / name).write_bytes(b"MZ")
    closure = fz.dll_closure(
        tmp_path,
        ["dot.exe", *(f"gvplugin_{n}.dll" for n in fz.WINDOWS_GV_PLUGINS)],
        imports=lambda p: imports.get(p.name.lower(), []),
    )
    assert "gvpr.exe" not in closure and "tcl86t.dll" not in closure
    assert "gvplugin_gd.dll" not in closure and "config8" not in closure
    assert closure == sorted(
        [*imports, "cgraph.dll", "zlib1.dll", "gts.dll", "pixman-1-0.dll"], key=str.lower
    )
    with pytest.raises(SystemExit):
        fz.dll_closure(tmp_path, ["missing.exe"], imports=lambda p: [])


def test_the_windows_licence_folder_names_each_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fz = _tool("freeze")
    app = tmp_path / "app"
    (app / "graphviz" / "bin").mkdir(parents=True)
    for name in ("dot.exe", "cairo-2.dll", "vcruntime140.dll", "config8"):
        (app / "graphviz" / "bin" / name).write_bytes(b"MZ")
    rows = fz.windows_licences(app, app / "LICENSES" / "graphviz-windows")
    assert rows == [
        "cairo-2.dll: cairo; LGPL-2.1-only OR MPL-1.1; cairo.txt, LGPL-2.1.txt, MPL-1.1.txt",
        "dot.exe: Graphviz; EPL-1.0; ../EPL-1.0.txt",
        "vcruntime140.dll: Microsoft Visual C++ run time; LicenseRef-MSVC-Redistributable; "
        "msvc-runtime.txt",
    ]
    out = app / "LICENSES" / "graphviz-windows"
    assert (out / "LGPL-2.1.txt").is_file() and (out / "cairo.txt").is_file()
    assert "cairo-2.dll: cairo" in (out / "README.txt").read_text(encoding="utf-8")
    (app / "graphviz" / "bin" / "unknown.dll").write_bytes(b"MZ")
    with pytest.raises(SystemExit):
        fz.windows_licences(app, tmp_path / "again")


# ---- the Linux bundle: no C++ run time, no GTK (AUD-70) -----------------------------------------


def test_the_linux_bundle_leaves_out_the_cxx_run_time_and_gtk() -> None:
    fz = _tool("freeze")
    for name in ("libstdc++.so.6", "libgcc_s.so.1", "libgtk-3.so.0", "libgdk-3.so.0",
                 "libatk-bridge-2.0.so.0", "libgdk_pixbuf-2.0.so.0", "libXi.so.6"):  # fmt: skip
        assert fz.LINUX_DROPPED.match(name), name
    for name in ("libQt6Gui.so.6", "libxcb.so.1", "libXinerama-x.so.1", "libXext.so.6",
                 "libdbus-1.so.3", "libcairo.so.2", "libX11.so.6"):  # fmt: skip
        assert not fz.LINUX_DROPPED.match(name), name
    spec = fz.spec_text(windows=False)
    assert "dropped = re.compile(" in spec and "libstdc" in spec
    compile(spec, "spec", "exec")
    assert "dropped" not in fz.spec_text(windows=True)
    assert "libstdc++6" in fz.DEB_DEPENDS and "libgcc-s1" in fz.DEB_DEPENDS


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="reads an ELF file")
def test_the_build_finds_a_file_that_needs_a_left_out_library(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fz = _tool("freeze")
    python = Path(os.path.realpath(sys.executable))
    assert "libc.so.6" in fz._elf_needed(python)  # the DT_NEEDED entries of a real ELF file
    assert fz._elf_needed(Path(__file__)) == []  # not an ELF file
    app = tmp_path / "app"
    (app / "_internal").mkdir(parents=True)
    (app / "_internal" / "libQt6Gui.so.6").write_bytes(b"x")
    needs = {"libQt6Gui.so.6": ["libstdc++.so.6", "libX11.so.6"]}
    monkeypatch.setattr(fz, "_elf_needed", lambda p: needs.get(p.name, []))
    fz.check_dropped_libraries(app)  # the C++ run time comes from the computer
    needs["libQt6Gui.so.6"].append("libgtk-3.so.0")
    with pytest.raises(SystemExit, match="libQt6Gui.so.6 needs libgtk-3.so.0"):
        fz.check_dropped_libraries(app)


# ---- the Graphviz version of each platform (AUD-44) ---------------------------------------------


def test_the_graphviz_of_each_platform_is_pinned(tmp_path: Path) -> None:
    pins_mod = _tool("pins")
    pins = pins_mod.read_graphviz_pins()
    assert set(pins) == {"linux", "windows"}
    assert pins_mod.graphviz_problem("linux", pins["linux"]) is None
    problem = pins_mod.graphviz_problem("windows", "0.1.0")
    assert problem and "pins " + pins["windows"] in problem
    bad = tmp_path / "graphviz.txt"
    for text in ("linux 2.43.0\n", "linux 2.43.0\nwindows x\n",
                 "linux 1.0\nlinux 1.0\nwindows 1.0\n",
                 "macos 1.0\nlinux 1.0\nwindows 1.0\n"):  # fmt: skip
        bad.write_text(text, encoding="utf-8")
        with pytest.raises(ValueError):
            pins_mod.read_graphviz_pins(bad)


def test_every_workflow_installs_the_pinned_windows_graphviz() -> None:
    """D18: each `choco install graphviz` takes the version of packaging/graphviz.txt."""
    found = 0
    for wf in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
        for line in wf.read_text(encoding="utf-8").splitlines():
            if "choco install graphviz" in line:
                found += 1
                assert "--version $gv" in line, f"{wf.name}: {line.strip()}"
    assert found >= 6


@pytest.mark.parametrize("reader", ["pe_imports", "_pe_version"])
def test_the_build_closes_each_dll_that_it_reads(
    reader: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Windows cannot delete a DLL that pefile still maps, so the build's temporary folder
    could not be removed (WinError 32 on graphviz/bin/freetype.dll)."""
    freeze = _tool("freeze")
    opened: list[str] = []
    closed: list[str] = []

    class PE:
        def __init__(self, name: str, fast_load: bool = False) -> None:
            opened.append(name)
            self.name = name

        def parse_data_directories(self, directories: object = None) -> None:
            pass

        def close(self) -> None:
            closed.append(self.name)

    fake = ModuleType("pefile")
    fake.PE = PE  # type: ignore[attr-defined]
    fake.DIRECTORY_ENTRY = collections.defaultdict(int)  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "pefile", fake)
    dll = tmp_path / "freetype.dll"
    dll.write_bytes(b"MZ")
    getattr(freeze, reader)(dll)
    assert opened and opened == closed


QT_BINDING = "6.12.1"  # R15: the Qt binding of the Workbench and of every package


def test_the_qt_binding_is_pinned_to_one_version_everywhere() -> None:
    """R-BLD-24: the `gui` extra, the build constraints (PySide6-Essentials and Shiboken6), the
    message of a missing Qt and the installed binding all name the same PySide6 version."""
    import tomllib

    from hds.gui import QT_MISSING

    extra = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"][
        "optional-dependencies"
    ]["gui"]
    assert extra == [f"PySide6-Essentials=={QT_BINDING}"]
    pins = dict(
        line.split("==", 1)
        for line in (ROOT / "packaging" / "constraints.txt").read_text(encoding="utf-8").split()
        if "==" in line
    )
    assert pins["pyside6-essentials"] == pins["shiboken6"] == QT_BINDING
    assert f"PySide6-Essentials {QT_BINDING}." in QT_MISSING
    assert f"PySide6-Essentials=={QT_BINDING})" in QT_MISSING
    if importlib.util.find_spec("PySide6") is not None:
        import PySide6
        import shiboken6

        assert PySide6.__version__ == shiboken6.__version__ == QT_BINDING


def test_the_common_licence_texts_that_ubuntu_copyrights_name_are_copied(tmp_path: Path) -> None:
    """LIC-08: 37 Debian copyright files gave the GPL-2 and LGPL-2.1 texts only as a path of
    Ubuntu's base-files; a LICENSES folder copied elsewhere lost them."""
    fz = _tool("freeze")
    source = tmp_path / "common-licenses"
    source.mkdir()
    for name in ("GPL-2", "LGPL-2.1"):
        (source / name).write_text(f"the text of {name}\n", encoding="utf-8")
    dest = tmp_path / "ubuntu"
    dest.mkdir()
    (dest / "libfoo.copyright").write_text(
        "License: LGPL-2.1\n On Debian systems, see /usr/share/common-licenses/LGPL-2.1.\n"
        "License: GPL-2\n see `/usr/share/common-licenses/GPL-2'\n",
        encoding="utf-8",
    )
    assert fz.common_licences(dest, source) == ["GPL-2", "LGPL-2.1"]
    assert (dest / "common-licenses" / "LGPL-2.1").read_text(encoding="utf-8").startswith("the")
    (dest / "libbar.copyright").write_text("/usr/share/common-licenses/MPL-1.1\n", "utf-8")
    with pytest.raises(SystemExit, match="MPL-1.1"):  # not on the build computer: no package
        fz.common_licences(dest, source)


def test_python_txt_gets_the_notices_of_the_code_compiled_into_python() -> None:
    """LIC-04: libmpdec (BSD-2-Clause, in _decimal) asks for its notice with binaries; neither
    Python.txt of the frozen programs held it, nor the MIT notice of HACL* (the hash modules)."""
    fz = _tool("freeze")
    added = fz.python_incorporated("PSF LICENSE AGREEMENT FOR PYTHON ...", (3, 14))
    assert "Copyright (c) 2008-2020 Stefan Krah" in added  # libmpdec
    assert "HACL* Contributors" in added and "expat" in added
    assert fz.python_incorporated(f"PSF ...\n{added}", (3, 14)) == ""  # there already
    with pytest.raises(SystemExit, match="incorporated-9.9.txt"):
        fz.python_incorporated("PSF ...", (9, 9))


def test_the_windows_components_list_each_part_once_with_a_real_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """LIC-03 and LIC-05: OpenSSL was listed as 3.5.0 (the DLL is 3.5.10), Expat as
    VER_FILEVERSION, GLib four times, cairo with no version although sources-windows.json pins
    it, libcrypto without its folder, and the Microsoft run time of _internal/ not at all."""
    fz = _tool("freeze")
    app = tmp_path / "app"
    gv = app / "graphviz" / "bin"
    gv.mkdir(parents=True)
    for name in ("dot.exe", "cdt.dll", "glib-2.0-0.dll", "gobject-2.0-0.dll", "gio-2.0-0.dll",
                 "cairo-2.dll", "libexpat.dll", "vcruntime140.dll"):  # fmt: skip
        (gv / name).write_bytes(b"MZ")
    internal = app / "_internal"
    (internal / "PySide6").mkdir(parents=True)
    (internal / "libcrypto-3.dll").write_bytes(b"MZ\x00OpenSSL 3.5.10 1 Dec 2026\x00")
    for name in ("ucrtbase.dll", "api-ms-win-crt-runtime-l1-1-0.dll", "VCRUNTIME140.dll"):
        (internal / name).write_bytes(b"MZ")
    (internal / "PySide6" / "MSVCP140.dll").write_bytes(b"MZ")
    versions = {"glib-2.0-0.dll": "2.78.4", "libexpat.dll": "VER_FILEVERSION"}
    monkeypatch.setattr(fz, "_pe_version", lambda f: versions.get(f.name, ""))
    monkeypatch.setattr(fz, "dot_version", lambda f: "16.1.2")
    comps = {str(c["name"]): c for c in fz.windows_components(app)}
    names = [str(c["name"]) for c in fz.windows_components(app)]
    assert len(names) == len(set(names))  # one entry per part
    assert comps["GLib"]["version"] == "2.78.4" and len(comps["GLib"]["files"]) == 3
    assert comps["Expat"]["version"] == ""  # not the placeholder
    assert comps["cairo"]["version"] == fz.pinned_windows_versions()["cairo"]
    assert comps["OpenSSL"]["version"] == "3.5.10"
    assert comps["OpenSSL"]["files"] == ["_internal/libcrypto-3.dll"]
    ucrt = comps[fz.UCRT]["files"]
    assert set(ucrt) == {"_internal/ucrtbase.dll", "_internal/api-ms-win-crt-runtime-l1-1-0.dll"}
    assert set(comps[fz.MSVC]["files"]) == {
        "graphviz/bin/vcruntime140.dll", "_internal/VCRUNTIME140.dll",
        "_internal/PySide6/MSVCP140.dll",
    }  # fmt: skip
    text = fz.sources_text("9.1.0", "3.14.2", [], {"platform": "windows", "components": list(
        comps.values())})  # fmt: skip
    assert "- OpenSSL 3.5.10:" in text and f"- {fz.UCRT}" in text
    assert text.count("- GLib ") == 1
    assert fz.clean_version("VER_FILEVERSION") == "" and fz.clean_version("2, 78, 4") == "2.78.4"


def test_the_lists_name_the_native_parts_of_the_wheels_and_the_freeze(tmp_path: Path) -> None:
    """LIC-06: the SBOMs and SOURCES.txt left out ICU, Mesa with LLVM, the libraries of
    pillow.libs and the PyInstaller bootloader, and the SBOM gave the Ubuntu parts no licence."""
    fz = _tool("freeze")
    linux = tmp_path / "linux"
    (linux / "_internal" / "pillow.libs").mkdir(parents=True)
    (linux / "_internal" / "PySide6" / "Qt" / "lib").mkdir(parents=True)
    (linux / "harness-design-studio").write_bytes(b"\x7fELF")
    (linux / "_internal" / "pillow.libs" / "libwebp-1a2b.so.7").write_bytes(b"\x7fELF")
    lib = linux / "_internal" / "PySide6" / "Qt" / "lib"
    (lib / "libicuuc.so.73").write_bytes(b"\x7fELF\x0073.2\x00")
    (lib / "libicudata.so.73").write_bytes(b"\x7fELF")
    comps = {c["name"]: c for c in fz.extra_components(linux, False, "6.22.3")}
    assert comps[fz.PYINSTALLER_BOOTLOADER]["version"] == "6.22.3"
    assert comps[fz.PYINSTALLER_BOOTLOADER]["files"] == ["harness-design-studio"]
    assert comps[fz.PILLOW_LIBS]["files"] == ["_internal/pillow.libs/libwebp-1a2b.so.7"]
    assert comps[fz.ICU]["version"] == "73.2" and len(comps[fz.ICU]["files"]) == 2
    windows = tmp_path / "windows"
    (windows / "_internal" / "PySide6").mkdir(parents=True)
    (windows / "harness-design-studio.exe").write_bytes(b"MZ")
    (windows / "_internal" / "PySide6" / "opengl32sw.dll").write_bytes(b"MZ")
    names = [c["name"] for c in fz.extra_components(windows, True, "6.22.3")]
    assert names == [fz.PYINSTALLER_BOOTLOADER, fz.MESA]
    text = fz.sources_text("9.1.0", "3.14.2", [], {"platform": "linux", "components": list(
        comps.values())}, "6.22.3")  # fmt: skip
    assert f"- {fz.ICU} 73.2: https://github.com/unicode-org/icu" in text
    assert f"- {fz.PILLOW_LIBS}:" in text
    doc = tmp_path / "doc"
    (doc / "libfoo1").mkdir(parents=True)
    (doc / "libfoo1" / "copyright").write_text(
        "Format: ...\n\nFiles: *\nCopyright: someone\nLicense: LGPL-2.1+\n", encoding="utf-8"
    )
    assert fz._deb_licence("libfoo1", doc) == "LGPL-2.1+"
    assert fz._deb_licence("libbar1", doc) == ""
    sbom = _tool("gen_sbom")
    boot = sbom.native_component(comps[fz.PYINSTALLER_BOOTLOADER], "ubuntu-24.04")
    assert boot["licenses"] == [{"expression": "GPL-2.0-or-later WITH Bootloader-exception"}]
    deb = {"kind": "deb", "name": "libfoo1", "version": "1", "licence": "LGPL-2.1+", "files": []}
    assert sbom.native_component(deb, "ubuntu-24.04")["licenses"]
