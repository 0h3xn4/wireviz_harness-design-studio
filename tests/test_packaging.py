# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The packaging tools: tools/build_installer.py (self test, SHA256SUMS, the .deb control file and
the Inno Setup script), tools/gen_sbom.py (CycloneDX) and tools/check_vulnerabilities.py
(offline). None of them uses the network; nothing heavy is built here."""

from __future__ import annotations

import importlib
import json
import re
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"


def _tool(name: str) -> ModuleType:
    if str(TOOLS) not in sys.path:
        sys.path.insert(0, str(TOOLS))
    return importlib.import_module(name)


def _run(name: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(TOOLS / name), *args],
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )


# ---- build_installer -----------------------------------------------------------------------------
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
    control = bi.deb_control("1.2.3", ["python3 (>= 3.10)", "graphviz"], 100)
    assert bi.check_control(control) == []
    assert bi.check_control(control.replace("Package: harness-design-studio", "Package: Bad_Name"))
    assert bi.check_control(control.replace("Version: 1.2.3\n", ""))
    assert bi.check_control(control.replace("python3 (>= 3.10), ", ""))
    assert bi.check_control(control.rstrip("\n"))


def test_every_runtime_requirement_has_an_ubuntu_package() -> None:
    from importlib import metadata

    from packaging.requirements import Requirement

    bi = _tool("build_installer")
    reqs = [Requirement(r) for r in metadata.distribution("harness-design-studio").requires or []]
    deps = bi.deb_depends(reqs)
    assert "graphviz" in deps and any(d.startswith("python3 ") for d in deps)
    assert "python3-yaml" in deps
    assert not any("pyside" in d.lower() or "pytest" in d for d in deps)  # extras stay out


def test_iss_check_catches_errors(tmp_path: Path) -> None:
    bi = _tool("build_installer")
    stage = tmp_path / "stage"
    (stage / "bin").mkdir(parents=True)
    (stage / "bin" / "hds-gui.pyw").write_text("", encoding="utf-8")
    (stage / "LICENSE").write_text("GPL", encoding="utf-8")
    (stage / "INSTALL.txt").write_text("x", encoding="utf-8")
    iss = bi.inno_script(stage, "1.2.3", tmp_path / "out", "setup")
    assert bi.check_iss(iss) == []
    assert "ArchitecturesAllowed=x64compatible" in iss and "MinVersion=10.0" in iss
    assert bi.check_iss(iss.replace("x64compatible", "x86compatible"))
    assert bi.check_iss(iss + '\n[Run]\nFilename: "x"\n')
    assert bi.check_iss(iss + "; https://example.invalid/\n")
    assert bi.check_iss(iss.replace("[Icons]", "[Other]"))


def test_uninstall_leaves_no_pycache() -> None:
    """Python writes __pycache__ folders after the install. The deb removes them in prerm
    (and compiles in postinst); the Windows uninstaller removes lib\\ completely."""
    bi = _tool("build_installer")
    assert "py3compile -p harness-design-studio" in bi.DEB_POSTINST
    for name in bi.DEB_SITE_DIRS:
        assert name in bi.DEB_PRERM
    assert "__pycache__" in bi.DEB_PRERM and "rm -rf" in bi.DEB_PRERM
    assert bi.DEB_POSTINST.startswith("#!/bin/sh") and bi.DEB_PRERM.startswith("#!/bin/sh")
    # every build has the same file time stamps: old byte code goes before the new compile
    assert bi.DEB_POSTINST.index("__pycache__") < bi.DEB_POSTINST.index("py3compile -p")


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
        assert 'Type: filesandordirs; Name: "{app}\\lib"' in tail, section


def test_launcher_targets_come_from_the_entry_points(tmp_path: Path) -> None:
    bi = _tool("build_installer")
    root = bi.unpack_wheel(bi.fake_wheel(tmp_path, "1.2.3"), tmp_path / "w")
    eps = bi.entry_points(root)
    assert eps["console_scripts"]["harness-design-studio"] == "hds.cli:main"
    assert eps["console_scripts"]["hds"] == "hds.cli:main"  # the short alias
    assert eps["gui_scripts"]["harness-design-studio-gui"] == "hds.gui.app:main"
    assert eps["gui_scripts"]["hds-gui"] == "hds.gui.app:main"
    assert "from hds.cli import main" in bi.posix_launcher("hds", "hds.cli:main", "$HERE/../lib")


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
def test_without_a_database_nothing_is_checked() -> None:
    proc = _run("check_vulnerabilities.py")
    assert proc.returncode == 0
    assert "not checked" in proc.stdout
    assert "no known vulnerabilities" not in proc.stdout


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
    control = bi.deb_control("6.1.0", ["python3 (>= 3.10)"], 1)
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
    for name in ("harness-design-studio-gui.pyw", "hds-gui.pyw"):
        (stage / "bin" / name).write_text("", encoding="utf-8")
    (stage / "LICENSE").write_text("GPL", encoding="utf-8")
    (stage / "INSTALL.txt").write_text("x", encoding="utf-8")
    iss = bi.inno_script(stage, "6.1.0", tmp_path / "out", "setup")
    assert bi.check_iss(iss) == []
    assert "AppId={{6E1F0C52-3B8A-4D7E-9C41-A5D2B7F84E10}" in iss  # the id of 5.3.0
    assert iss.count(".pyw") == 1, "one Start menu entry, not one for the alias"
    assert 'IconFilename: "{app}\\lib\\hds\\gui\\resources\\harness-design-studio.ico"' in iss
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


def test_release_bundle_build_and_check(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rb = _tool("release_bundle")
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1767225600")
    dist = tmp_path / "dist"
    (dist / "docs-pdf").mkdir(parents=True)
    for name in ("sbom-linux.cdx.json", "sbom-windows.cdx.json", "harness-design-studio-6.1.0.iss"):
        (dist / name).write_text("{}", encoding="utf-8")
    (dist / "docs-pdf" / "HDS-IDX_Index.pdf").write_bytes(b"%PDF-1.4")
    (dist / "harness-design-studio_6.1.0_amd64.deb").write_bytes(b"deb")
    out = rb.build(dist, "6.1.0")
    assert out.name == "harness-design-studio-6.1.0-release-bundle.tar"
    assert sorted(p.name for p in dist.iterdir()) == sorted(
        [out.name, "harness-design-studio_6.1.0_amd64.deb"]
    ), "the bundled files leave dist, the packages stay"
    assert rb.check(out, "6.1.0", ["HDS-IDX_Index.pdf"]) == []
    assert rb.check(out, "6.1.0", ["HDS-UM_User-manual.pdf"])
    first = out.read_bytes()
    for name in ("sbom-linux.cdx.json", "sbom-windows.cdx.json", "harness-design-studio-6.1.0.iss"):
        (dist / name).write_text("{}", encoding="utf-8")
    (dist / "docs-pdf").mkdir()
    (dist / "docs-pdf" / "HDS-IDX_Index.pdf").write_bytes(b"%PDF-1.4")
    assert rb.build(dist, "6.1.0", tmp_path / out.name).read_bytes() == first  # reproducible
