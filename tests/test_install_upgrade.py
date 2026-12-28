# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Installing over an earlier version (R201 findings INST-01, INST-04 to INST-07, fixed by R206).

- INST-01: a Windows setup in the other install mode (for all users over an install for one user,
  or the other way round) stops on the Preparing to Install page and changes nothing; it never
  changes or removes the other install.
- INST-05: an install for all users puts bin\\ on the PATH of the computer, not only on the PATH of
  the installing user.
- INST-06: the setup promises no restart of the Workbench, and the Windows programs carry a
  version resource (Windows names them "Harness Design Studio").
- INST-04: install.sh says when the .deb is installed too; INSTALL.txt says how to update.
- INST-07: the Installation Guide has an update part and lists what the settings folder keeps.

The [Code] of the setup runs on Windows only (Inno Setup); here the generated script is read.
The package jobs of CI compile it with ISCC."""

from __future__ import annotations

import importlib
import os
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


def _iss(tmp_path: Path) -> str:
    bi = _tool("build_installer")
    stage = tmp_path / "stage"
    (stage / "bin").mkdir(parents=True)
    (stage / "LICENSE").write_text("GPL", encoding="utf-8")
    (stage / "INSTALL.txt").write_text("x", encoding="utf-8")
    iss = bi.inno_script(stage, "6.38.0", tmp_path / "out", "setup")
    assert bi.check_iss(iss) == []
    return iss


def _routine(code: str, head: str) -> str:
    """The text of the Pascal routine that starts with `head`, up to its last `end;`."""
    start = code.index(head)
    nxt = min(
        (i for w in ("\nfunction ", "\nprocedure ", "\n// ", "\nvar\n  Earlier")
         if (i := code.find(w, start + len(head))) != -1),
        default=len(code),
    )  # fmt: skip
    return code[start:nxt]


# ---- INST-01 ---------------------------------------------------------------------------------
def test_inst01_the_setup_stops_over_an_install_in_the_other_mode(tmp_path: Path) -> None:
    code = _iss(tmp_path).split("[Code]", 1)[1]
    prepare = _routine(code, "function PrepareToInstall(var NeedsRestart: Boolean): string;")
    assert "Result := OtherInstall();" in prepare  # a text stops the setup (exit code 7)
    other = _routine(code, "function OtherInstall(): string;")
    # an install for all users looks at the installs for one user of every signed-in account,
    # an install for one user at the install for all users
    assert "if IsAdminInstallMode() then" in other
    assert "RegGetSubkeyNames(HKU, '', Users)" in other
    assert "InstallText(HKU, Users[I] + '\\' + UninstallKey(), 'for one user')" in other
    assert "InstallText(HKLM, UninstallKey(), 'for all users')" in other
    assert other.count("Setup changed nothing.") == 2
    assert "Settings > Apps" in other
    text = _routine(code, "function InstallText(")
    for value in ("'InstallLocation'", "'DisplayVersion'"):
        assert value in text  # the message names the version and the folder
    assert "Harness Design Studio ' + Version + ' is installed ' + Mode + ' in '" in text


def test_inst01_the_check_never_changes_the_other_install(tmp_path: Path) -> None:
    """The setup never removes or changes another install without the person choosing it."""
    code = _iss(tmp_path).split("[Code]", 1)[1]
    check = "".join(
        _routine(code, head)
        for head in ("function InstallText(", "function OtherInstall(): string;",
                     "function PrepareToInstall(", "function UninstallKey(): string;")
    )  # fmt: skip
    for word in ("RegWrite", "RegDelete", "DeleteFile", "DelTree", "RemoveDir", "RenameFile",
                 "Uninstall(", "unins000", "Exec"):  # fmt: skip
        assert word not in check, word


# ---- INST-05 ---------------------------------------------------------------------------------
def test_inst05_an_install_for_all_users_uses_the_path_of_the_computer(tmp_path: Path) -> None:
    code = _iss(tmp_path).split("[Code]", 1)[1]
    assert (
        "MachineEnvironment = 'SYSTEM\\CurrentControlSet\\Control\\Session Manager\\Environment';"
        in code
    )
    add = _routine(code, "procedure AddToMachinePath(const Entry: string);")
    # a PATH that was not read (or is empty) is never written: it holds the folders of Windows
    assert (
        "if not RegQueryStringValue(HKLM, MachineEnvironment, 'Path', Paths) then\n    Exit;" in add
    )
    assert "if (Paths = '') or HasPathEntry(Paths, Entry) then\n    Exit;" in add
    assert "RegWriteExpandStringValue(HKLM, MachineEnvironment, 'Path', Paths + Entry);" in add
    step = _routine(code, "procedure CurStepChanged(CurStep: TSetupStep);")
    assert (
        "    if IsAdminInstallMode() then\n    begin\n"
        "      // 6.37.0 and earlier put it on the PATH of the installing user only (INST-05)\n"
        "      RemoveFromUserPath(ExpandConstant('{app}\\bin'));\n"
        "      AddToMachinePath(ExpandConstant('{app}\\bin'));\n"
        "    end\n    else\n      AddToUserPath(ExpandConstant('{app}\\bin'));"
    ) in step
    gone = _routine(code, "procedure CurUninstallStepChanged(")
    assert "RemoveFromUserPath(ExpandConstant('{app}\\bin'));" in gone
    assert (
        "if IsAdminInstallMode() then\n      RemoveFromMachinePath(ExpandConstant('{app}\\bin'));"
    ) in gone


# ---- INST-06 ---------------------------------------------------------------------------------
def test_inst06_the_setup_promises_no_restart(tmp_path: Path) -> None:
    setup = _iss(tmp_path).split("[Setup]", 1)[1].split("\n[", 1)[0]
    assert "\nRestartApplications=no\n" in setup


def test_inst06_the_windows_programs_carry_a_version_resource(tmp_path: Path) -> None:
    fz = _tool("freeze")
    assert fz.version_numbers("6.38.0") == (6, 38, 0, 0)
    assert fz.version_numbers("6.38.0rc1") == (6, 38, 0, 0)
    assert fz.version_numbers("7.1") == (7, 1, 0, 0)
    gui = fz.version_info_text("6.38.0rc1", fz.GUI)
    assert "StringStruct('FileDescription', 'Harness Design Studio')" in gui
    assert "StringStruct('ProductVersion', '6.38.0rc1')" in gui
    assert "filevers=(6, 38, 0, 0)" in gui
    assert "StringStruct('OriginalFilename', 'harness-design-studio-gui.exe')" in gui
    cli = fz.version_info_text("6.38.0", fz.APP)
    assert "StringStruct('FileDescription', 'Harness Design Studio (command line)')" in cli
    files = {fz.APP: tmp_path / "a.txt", fz.GUI: tmp_path / "g.txt"}
    spec = fz.spec_text(True, files)
    assert spec.count(", version=") == 2
    assert f"version={str(files[fz.GUI])!r})" in spec.split("gui = EXE(", 1)[1]
    assert ", version=" not in fz.spec_text(False, files)  # Linux programs have none
    assert fz.project_version() == _tool("build_installer").project_version()


# ---- INST-04 ---------------------------------------------------------------------------------
@pytest.mark.skipif(os.name == "nt", reason="install.sh is a Linux script")
@pytest.mark.parametrize("deb", [True, False])
def test_inst04_install_sh_says_when_the_deb_is_installed_too(tmp_path: Path, deb: bool) -> None:
    bi = _tool("build_installer")
    fake_deb = tmp_path / "usr-bin" / bi.DIST_NAME  # stands for /usr/bin/harness-design-studio
    if deb:
        fake_deb.parent.mkdir()
        fake_deb.write_text("", encoding="utf-8")
    script = bi.INSTALL_SH.replace(f"/usr/bin/{bi.DIST_NAME}", str(fake_deb)).replace(
        f'[ -d "{bi.INSTALL_DIR_LINUX}" ]', f'[ -d "{tmp_path / "no-opt"}" ]'
    )
    assert script != bi.INSTALL_SH
    pkg = tmp_path / "pkg"
    (pkg / "_internal").mkdir(parents=True)
    (pkg / "share").mkdir()
    (pkg / bi.freeze.APP).write_text("#!/bin/sh\n", encoding="utf-8")
    (pkg / bi.freeze.APP).chmod(0o755)
    (pkg / "share" / f"{bi.DEB_PACKAGE}.desktop").write_text("Exec=x\n", encoding="utf-8")
    (pkg / "share" / f"{bi.DEB_PACKAGE}.svg").write_text("<svg/>", encoding="utf-8")
    (pkg / "install.sh").write_text(script, encoding="utf-8")
    home = tmp_path / "home"
    home.mkdir()
    env = {"HOME": str(home), "PATH": os.environ.get("PATH", "/usr/bin:/bin")}
    done = subprocess.run(["sh", str(pkg / "install.sh")], env=env, capture_output=True,
                          text=True, timeout=60, check=False)  # fmt: skip
    assert done.returncode == 0, done.stderr
    assert (home / ".local" / "opt" / bi.DEB_PACKAGE / bi.freeze.APP).is_file()
    if deb:
        assert "the .deb of Harness Design Studio is installed too" in done.stderr
        assert f"{home}/.local/opt/{bi.DEB_PACKAGE}/uninstall.sh" in done.stderr
    else:
        assert "Note:" not in done.stderr


def test_inst04_install_txt_says_how_to_update() -> None:
    bi = _tool("build_installer")
    linux = bi.install_text("6.38.0", windows=False)
    assert "To update: install the new version in the same way" in linux
    assert "~/.local/opt/harness-design-studio/uninstall.sh" in linux
    windows = bi.install_text("6.38.0", windows=True)
    assert "of the computer for an install\nfor all users" in windows  # INST-05
    assert "save your work and close the Workbench" in windows  # INST-02, INST-03
    assert "same way as the first one (for you only, or for all users)" in windows  # INST-01


# ---- INST-07 ---------------------------------------------------------------------------------
def test_inst07_the_installation_guide_has_an_update_part() -> None:
    bp = _tool("build_pdfs")
    version = bp.version()
    install = bp._install_markdown(tuple(bp.catalogue(version)), version)
    assert "keeps no data" not in install
    update = install.split("## Update the tool\n", 1)[1].split("\n## ", 1)[0]
    for words in ("in the same way as the first install", "close the Workbench before you update",
                  "unsaved changes kept", "~/.local/opt/harness-design-studio/uninstall.sh",
                  "the setup stops and changes nothing"):  # fmt: skip
        assert words in update, words
    remove = install.split("## Remove the tool\n", 1)[1]
    for words in ("`~/.config/harness-design-studio`", "`%APPDATA%\\harness-design-studio`",
                  "`Workbench.ini`", "`standards/`", "`unsaved/`", "`workbench-errors.log`",
                  "`./uninstall.sh` removes `Workbench.ini` only"):  # fmt: skip
        assert words in remove, words
    # UPG-17: the count cache lives in another folder, and no removal deletes it
    for words in ("`to-fill-in-counts.json`", "`~/.cache/harness-design-studio`",
                  "`%LOCALAPPDATA%\\harness-design-studio\\cache`",
                  "No removal deletes it"):  # fmt: skip
        assert words in remove, words
