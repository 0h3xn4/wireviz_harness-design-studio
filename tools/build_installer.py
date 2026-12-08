# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Build the packages of Harness Design Studio (`harness-design-studio`, with the WireViz core)
into dist/, with the file names of the 5.3.0 releases.
No network, no signing.

1. wheel and sdist: `python -m build --no-isolation` when the `build` module is installed, else
   `pip wheel --no-deps --no-build-isolation` and the sdist hook of setuptools. The build backend
   (setuptools) must be installed: this tool downloads nothing.
2. Linux: a .deb (with dpkg-deb; without it the .deb is skipped with a message) that installs the
   packages into /usr/lib/python3/dist-packages and depends on the Ubuntu packages of the runtime
   dependencies and Graphviz; and a .tar.gz (the packages, launchers in bin/, the licence).
3. Windows: an Inno Setup script (.iss), compiled to a setup .exe only on Windows when ISCC is
   found; and a .zip (the packages, .cmd and .pyw launchers, the licence).
4. SHA256SUMS over the files made by this run.

The .tar.gz, the .zip and the .deb need Python 3.10 or later on the computer (Ubuntu 24.04 has
3.12). The Workbench (harness-design-studio-gui) needs PySide6-Essentials 6.11.2
(`pip install "harness-design-studio[gui]"`).

Usage:
  python tools/build_installer.py [--dist DIR] [--only wheel,deb,tar,iss,zip]
  python tools/build_installer.py --selftest   # check the tool chain; build nothing heavy
Exit code: 0 done, 1 a build step failed.
"""

from __future__ import annotations

import argparse
import configparser
import gzip
import hashlib
import importlib.util
import io
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from email.parser import Parser
from pathlib import Path

from packaging.requirements import Requirement

ROOT = Path(__file__).resolve().parents[1]
DIST_NAME = "harness-design-studio"  # the distribution and the stem of every release file
WHEEL_STEM = "harness_design_studio"  # the same name in the form of wheel and sdist file names
APP_NAME = "Harness Design Studio"
DEB_PACKAGE = "harness-design-studio"
DEB_ARCH = "amd64"  # x86-64 only (Ubuntu 24.04 or later, amd64), as the 5.3.0 package
INSTALL_DIR = "Harness Design Studio"
# The id of the Windows installer of Harness Design Studio 5.3.0 and before: Windows treats this
# setup as an update of that program. Never change it.
APP_ID = "6E1F0C52-3B8A-4D7E-9C41-A5D2B7F84E10"
OLD_DEB_PACKAGES = ("wireviz-hds",)  # the Debian package of 6.0.x; this package replaces it
HOMEPAGE = "https://github.com/0h3xn4/wireviz_harness-design-studio"


def release_file(version: str, kind: str) -> str:
    """The name of a release file, as in 5.3.0: harness-design-studio-<version>-<kind>."""
    return f"{DIST_NAME}-{version}-{kind}"


# Requires-Dist name -> the Ubuntu 24.04 package that provides it
DEB_PACKAGES = {
    "click": "python3-click",
    "pyyaml": "python3-yaml",
    "pillow": "python3-pil",
    "graphviz": "python3-graphviz",
    "openpyxl": "python3-openpyxl",
    "defusedxml": "python3-defusedxml",
}
DEB_EXTRA_DEPENDS = ["python3 (>= 3.10)", "graphviz"]  # the interpreter and Graphviz `dot`
# The default time stamp of the files in the archives (2026-01-01), for reproducible archives
DEFAULT_EPOCH = 1767225600


def _epoch() -> int:
    value = os.environ.get("SOURCE_DATE_EPOCH", "")
    return int(value) if value.isdigit() else DEFAULT_EPOCH


def project_version() -> str:
    text = (ROOT / "src" / "hds" / "__init__.py").read_text(encoding="utf-8")
    m = re.search(r'^__version__\s*=\s*"([^"]+)"', text, re.M)
    if not m:
        raise SystemExit("no __version__ in src/hds/__init__.py")
    return m.group(1)


# ---- the tool chain ------------------------------------------------------------------------------
def find_iscc() -> str | None:
    found = shutil.which("ISCC") or shutil.which("iscc")
    if found:
        return found
    for var in ("ProgramFiles(x86)", "ProgramFiles"):
        base = os.environ.get(var)
        if base and (Path(base) / "Inno Setup 6" / "ISCC.exe").is_file():
            return str(Path(base) / "Inno Setup 6" / "ISCC.exe")
    return None


def toolchain() -> dict[str, str | None]:
    def has(mod: str) -> str | None:
        return "installed" if importlib.util.find_spec(mod) else None

    return {
        "python": sys.version.split()[0],
        "build (module)": has("build"),
        "setuptools (module)": has("setuptools"),
        "pip (module)": has("pip"),
        "dpkg-deb": shutil.which("dpkg-deb"),
        "ISCC (Inno Setup)": find_iscc(),
    }


def _run(cmd: list[str], **kw: object) -> None:
    print("+ " + " ".join(cmd))
    subprocess.run(cmd, check=True, **kw)  # type: ignore[call-overload]


# ---- 1. wheel and sdist --------------------------------------------------------------------------
def build_python(dist: Path) -> list[Path]:
    if not importlib.util.find_spec("setuptools"):
        raise SystemExit(
            "The build backend setuptools is not installed. This tool downloads nothing: "
            "install it first (python -m pip install setuptools build)."
        )
    before = set(dist.glob("*"))
    if importlib.util.find_spec("build"):
        _run([sys.executable, "-m", "build", "--no-isolation", "--sdist", "--wheel",
              "--outdir", str(dist), str(ROOT)])  # fmt: skip
    elif importlib.util.find_spec("pip"):
        _run([sys.executable, "-m", "pip", "wheel", "--no-deps", "--no-build-isolation",
              "--wheel-dir", str(dist), str(ROOT)])  # fmt: skip
        hook = "import sys, setuptools.build_meta as b; print(b.build_sdist(sys.argv[1]))"
        _run([sys.executable, "-c", hook, str(dist)], cwd=ROOT)
    else:
        raise SystemExit("Neither `build` nor `pip` is installed: cannot build the wheel.")
    made = sorted(p for p in set(dist.glob("*")) - before if p.suffix in (".whl", ".gz"))
    if not any(p.suffix == ".whl" for p in made):
        made += sorted(dist.glob(f"{WHEEL_STEM}-{project_version()}-*.whl"))
    return made


# ---- the bundle (the content of the .tar.gz, the .zip and the Windows installer) -----------------
def entry_points(wheel_root: Path) -> dict[str, dict[str, str]]:
    """{"console_scripts": {name: "module:func"}, "gui_scripts": {...}} of the unpacked wheel."""
    files = list(wheel_root.glob("*.dist-info/entry_points.txt"))
    out: dict[str, dict[str, str]] = {"console_scripts": {}, "gui_scripts": {}}
    if files:
        cp = configparser.ConfigParser()
        cp.read(files[0], encoding="utf-8")
        for section in out:
            if cp.has_section(section):
                out[section] = dict(sorted(cp.items(section)))
    return out


def requires(wheel_root: Path) -> list[Requirement]:
    meta = next(wheel_root.glob("*.dist-info/METADATA"))
    msg = Parser().parsestr(meta.read_text(encoding="utf-8"))
    return [Requirement(r) for r in msg.get_all("Requires-Dist") or []]


def unpack_wheel(wheel: Path, dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(wheel) as zf:
        for name in zf.namelist():
            if name.startswith("/") or ".." in Path(name).parts:
                raise SystemExit(f"{wheel}: unsafe path {name}")
        zf.extractall(dest)
    return dest


def _call(target: str) -> str:
    module, func = target.split(":")
    return f"from {module} import {func.strip()}"


def posix_launcher(name: str, target: str, lib: str) -> str:
    module_import = _call(target)
    func = target.split(":")[1].strip()
    return (
        "#!/bin/sh\n"
        f"# {name}: starts {target} with the packages of this folder\n"
        'HERE="$(dirname "$(readlink -f "$0")")"\n'
        f'PYTHONPATH="{lib}${{PYTHONPATH:+:$PYTHONPATH}}" exec python3 -c '
        f'\'import sys; sys.argv[0] = "{name}"; {module_import}; sys.exit({func}())\' "$@"\n'
    )


def windows_cmd(name: str, target: str) -> str:
    module_import = _call(target)
    func = target.split(":")[1].strip()
    return (
        "@echo off\r\n"
        f"rem {name}: starts {target} with the packages of this folder\r\n"
        'set "PYTHONPATH=%~dp0..\\lib;%PYTHONPATH%"\r\n'
        f"python -c \"import sys; sys.argv[0] = '{name}'; {module_import}; "
        f'sys.exit({func}())" %*\r\n'
    )


def windows_pyw(name: str, target: str) -> str:
    func = target.split(":")[1].strip()
    return (
        f"# {name}: starts {target} without a console window (pythonw)\n"
        "import os\nimport sys\n\n"
        "HERE = os.path.dirname(os.path.abspath(__file__))\n"
        'sys.path.insert(0, os.path.join(HERE, "..", "lib"))\n'
        f"{_call(target)}  # noqa: E402\n\n"
        f"sys.exit({func}())\n"
    )


def install_text(version: str, reqs: list[Requirement], windows: bool) -> str:
    base = [
        f"{r.name}{r.specifier}"
        for r in reqs
        if r.marker is None or r.marker.evaluate({"extra": ""})
    ]
    gui = [f"{r.name}{r.specifier}" for r in reqs
           if r.marker is not None and r.marker.evaluate({"extra": "gui"})
           and not r.marker.evaluate({"extra": ""})]  # fmt: skip
    graphviz = "winget install Graphviz.Graphviz" if windows else "sudo apt install graphviz"
    run = (
        "bin\\harness-design-studio.cmd, bin\\wireviz.cmd, bin\\harness-design-studio-gui.pyw"
        if windows
        else "bin/harness-design-studio, bin/wireviz, bin/harness-design-studio-gui"
    )
    return (
        f"{APP_NAME} {version}\n\n"
        "This folder holds the Python packages `wireviz` and `hds` (lib/) and their launchers "
        f"(bin/: {run}).\n"
        "It needs on this computer:\n"
        "  - Python 3.10 or later (64-bit) on the PATH;\n"
        f"  - Graphviz (`dot` on the PATH): {graphviz};\n"
        "  - these Python packages: " + ", ".join(base) + ";\n"
        "  - for the Workbench (harness-design-studio-gui) also: "
        + (", ".join(gui) or "nothing")
        + ".\n"
        "Install the Python packages with pip, or install the wheel instead: "
        f'pip install "{DIST_NAME}[gui]" from the wheel file of the same release.\n\n'
        "Licence: GNU General Public License version 3 only (LICENSE).\n"
    )


def stage_bundle(wheel_root: Path, stage: Path, version: str, *, windows: bool) -> Path:
    """The portable folder: lib/ (the unpacked wheel), bin/ (launchers), LICENSE, INSTALL.txt."""
    shutil.copytree(wheel_root, stage / "lib")
    bin_dir = stage / "bin"
    bin_dir.mkdir(parents=True)
    eps = entry_points(wheel_root)
    scripts = {**eps["console_scripts"], **eps["gui_scripts"]}
    for name, target in scripts.items():
        if windows:
            if name in eps["gui_scripts"]:
                (bin_dir / f"{name}.pyw").write_text(windows_pyw(name, target), encoding="utf-8")
            else:
                (bin_dir / f"{name}.cmd").write_bytes(windows_cmd(name, target).encode("utf-8"))
        else:
            path = bin_dir / name
            path.write_text(posix_launcher(name, target, "$HERE/../lib"), encoding="utf-8")
            path.chmod(0o755)
    for doc in ("LICENSE", "README.md"):
        if (ROOT / doc).is_file():
            shutil.copyfile(ROOT / doc, stage / doc)
    text = install_text(version, requires(wheel_root), windows)
    (stage / "INSTALL.txt").write_bytes(
        (text.replace("\n", "\r\n") if windows else text).encode("utf-8")
    )
    return stage


# ---- reproducible archives -----------------------------------------------------------------------
def _files(folder: Path) -> list[Path]:
    return sorted((p for p in folder.rglob("*") if p.is_file() or p.is_dir()),
                  key=lambda p: p.relative_to(folder).as_posix())  # fmt: skip


def _executable(path: Path) -> bool:
    return bool(path.stat().st_mode & stat.S_IXUSR) or path.parent.name == "bin"


def make_tar(folder: Path, out: Path, top: str) -> Path:
    mtime = _epoch()
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.PAX_FORMAT) as tf:
        for p in [folder, *_files(folder)]:
            rel = p.relative_to(folder).as_posix()
            info = tarfile.TarInfo(top if rel == "." else f"{top}/{rel}")
            info.mtime, info.uid, info.gid, info.uname, info.gname = mtime, 0, 0, "root", "root"
            if p.is_dir():
                info.type, info.mode = tarfile.DIRTYPE, 0o755
                tf.addfile(info)
            else:
                data = p.read_bytes()
                info.size, info.mode = len(data), 0o755 if _executable(p) else 0o644
                tf.addfile(info, io.BytesIO(data))
    with out.open("wb") as fh, gzip.GzipFile(filename="", mode="wb", fileobj=fh, mtime=mtime) as gz:
        gz.write(buf.getvalue())
    return out


def make_zip(folder: Path, out: Path, top: str) -> Path:
    import time

    stamp = time.gmtime(max(_epoch(), 315532800))[:6]  # zip cannot hold dates before 1980
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in _files(folder):
            if p.is_dir():
                continue
            info = zipfile.ZipInfo(f"{top}/{p.relative_to(folder).as_posix()}", stamp)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o755 if _executable(p) else 0o644) << 16
            zf.writestr(info, p.read_bytes())
    return out


def write_sums(files: list[Path], out: Path) -> Path:
    """SHA256SUMS in the format of sha256sum: "<64 hex>  <file name>", sorted by name."""
    lines = []
    for p in sorted(files, key=lambda f: f.name):
        if p.name == out.name:
            continue
        lines.append(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n")
    out.write_text("".join(lines), encoding="utf-8", newline="\n")
    return out


SUMS_LINE = re.compile(r"^[0-9a-f]{64}  [^/\\\s][^/\\]*$")


def check_sums(path: Path) -> list[str]:
    """Problems of a SHA256SUMS file: format and the hash of each file next to it."""
    problems = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not SUMS_LINE.match(line):
            problems.append(f"line {n}: not '<sha256>  <name>': {line!r}")
            continue
        digest, name = line.split("  ", 1)
        f = path.parent / name
        if not f.is_file():
            problems.append(f"line {n}: {name} is missing")
        elif hashlib.sha256(f.read_bytes()).hexdigest() != digest:
            problems.append(f"line {n}: {name} has another hash")
    return problems


# ---- 2. Debian package ---------------------------------------------------------------------------
def deb_depends(reqs: list[Requirement]) -> list[str]:
    out = list(DEB_EXTRA_DEPENDS)
    for r in reqs:
        if r.marker is not None and not r.marker.evaluate({"extra": ""}):
            continue  # an extra (gui, dev): not a dependency of the .deb
        key = re.sub(r"[-_.]+", "-", r.name).lower()
        if key not in DEB_PACKAGES:
            raise SystemExit(f"no Ubuntu package is known for the dependency {r.name}: "
                             "add it to DEB_PACKAGES in tools/build_installer.py")  # fmt: skip
        dep = DEB_PACKAGES[key]
        lower = [s.version for s in r.specifier if s.operator in (">=", "==", "~=")]
        out.append(f"{dep} (>= {lower[0]})" if lower else dep)
    return out


def deb_version(version: str) -> str:
    """The Debian form of a Python version: a pre-release sorts before the release (6.0.0~rc1).
    Only the control file uses it; the file name keeps the Python form, as a release page can
    rename a file name with a "~" in it."""
    return re.sub(r"(?<=\d)\.?(a|b|rc|dev)(\d+)$", r"~\1\2", version)


def deb_control(version: str, depends: list[str], installed_kib: int) -> str:
    return (
        f"Package: {DEB_PACKAGE}\n"
        f"Version: {deb_version(version)}\n"
        f"Architecture: {DEB_ARCH}\n"
        "Maintainer: Harness Design Studio contributors\n"  # no e-mail: none is published
        f"Installed-Size: {installed_kib}\n"
        f"Depends: {', '.join(depends)}\n"
        f"Conflicts: {', '.join(OLD_DEB_PACKAGES)}\n"
        f"Replaces: {', '.join(OLD_DEB_PACKAGES)}\n"
        "Section: electronics\n"
        "Priority: optional\n"
        f"Homepage: {HOMEPAGE}\n"
        f"Description: {APP_NAME}\n"
        " Harness Design Studio (the harness-design-studio command, short alias hds) designs\n"
        " wiring harnesses offline on the WireViz core: diagrams, BOM, design rule checks and\n"
        " the harness plan (.ods). The wireviz command is included.\n"
        " .\n"
        " The Workbench (harness-design-studio-gui) needs PySide6-Essentials 6.11.2:\n"
        ' pip install "harness-design-studio[gui]".\n'
    )


DEB_FIELD = re.compile(r"^([A-Za-z][A-Za-z0-9-]*): ?(.*)$")
DEB_REQUIRED = ("Package", "Version", "Architecture", "Maintainer", "Description")


def check_control(text: str) -> list[str]:
    """Problems of a DEBIAN/control file (the checks of dpkg-deb, and a few more)."""
    problems, fields, last = [], {}, None
    if not text.endswith("\n"):
        problems.append("the file must end with a newline")
    for n, line in enumerate(text.splitlines(), 1):
        if line.startswith(" "):
            if last is None:
                problems.append(f"line {n}: continuation before the first field")
            elif line.strip() == "":
                problems.append(f"line {n}: an empty continuation line must be ' .'")
            continue
        m = DEB_FIELD.match(line)
        if not m:
            problems.append(f"line {n}: not 'Field: value': {line!r}")
            continue
        if m.group(1) in fields:
            problems.append(f"line {n}: {m.group(1)} twice")
        fields[m.group(1)], last = m.group(2), m.group(1)
    for f in DEB_REQUIRED:
        if not fields.get(f):
            problems.append(f"the field {f} is missing")
    if fields.get("Package") and not re.fullmatch(r"[a-z0-9][a-z0-9+.-]+", fields["Package"]):
        problems.append(f"bad package name {fields['Package']!r}")
    if fields.get("Version") and not re.fullmatch(r"[0-9][A-Za-z0-9.+~-]*", fields["Version"]):
        problems.append(f"bad version {fields['Version']!r}")
    if fields.get("Architecture") not in (None, "all", "amd64"):
        problems.append("Architecture must be all or amd64")
    if "python3" not in fields.get("Depends", ""):
        problems.append("Depends must name python3")
    return problems


# The maintainer scripts. Python writes byte code (__pycache__) next to the files of the package;
# dpkg does not know these files, so without prerm `apt remove` leaves the folders behind. The
# files of each build have the same fixed time stamp, so Python can take old byte code for a new
# file of the same size: postinst removes the old byte code before it compiles again.
DEB_SITE_DIRS = ("hds", "wireviz")
_DEB_RM_PYCACHE = (
    "for d in " + " ".join(f"/usr/lib/python3/dist-packages/{d}" for d in DEB_SITE_DIRS) + "; do\n"
    '    if [ -d "$d" ]; then\n'
    '        find "$d" -depth -type d -name __pycache__ -exec rm -rf {} +\n'
    "    fi\n"
    "done\n"
)
DEB_POSTINST = (
    "#!/bin/sh\n"
    "# remove old byte code, then byte-compile the package, as other Debian Python packages do\n"
    "set -e\n"
    'if [ "$1" = configure ]; then\n'
    + _DEB_RM_PYCACHE
    + "    if command -v py3compile >/dev/null 2>&1; then\n"
    f"        py3compile -p {DEB_PACKAGE} || true\n"
    "    fi\n"
    "fi\n"
    "exit 0\n"
)
DEB_PRERM = (
    "#!/bin/sh\n"
    "# remove the byte code (__pycache__) that Python wrote, so that dpkg can remove the folders\n"
    "set -e\n" + _DEB_RM_PYCACHE + "exit 0\n"
)


# The application menu entry of the .deb (from the 5.3.0 desktop file) and the logo of the
# Workbench, which the wheel holds. The .ico is for the Windows Start menu and the setup.
APP_ICON_SVG = "hds/gui/resources/harness-design-studio.svg"
APP_ICON_ICO = "hds/gui/resources/harness-design-studio.ico"
DESKTOP_ENTRY = f"""[Desktop Entry]
Type=Application
Name={APP_NAME}
GenericName=Harness design
Comment=Design electrical harnesses as WireViz files, offline
Exec={DIST_NAME}-gui %f
Icon={DEB_PACKAGE}
Terminal=false
Categories=Engineering;Science;
Keywords=harness;wiring;WireViz;
StartupWMClass={DIST_NAME}-gui
"""


def stage_deb(wheel_root: Path, root: Path, version: str) -> Path:
    site = root / "usr" / "lib" / "python3" / "dist-packages"
    shutil.copytree(wheel_root, site)
    for cache in site.rglob("__pycache__"):
        shutil.rmtree(cache)
    bin_dir = root / "usr" / "bin"
    bin_dir.mkdir(parents=True)
    eps = entry_points(wheel_root)
    for name, target in {**eps["console_scripts"], **eps["gui_scripts"]}.items():
        func = target.split(":")[1].strip()
        script = f"#!/usr/bin/python3\nimport sys\n\n{_call(target)}\n\nsys.exit({func}())\n"
        (bin_dir / name).write_text(script, encoding="utf-8")
        (bin_dir / name).chmod(0o755)
    share = root / "usr" / "share"
    (share / "applications").mkdir(parents=True)
    (share / "applications" / f"{DEB_PACKAGE}.desktop").write_text(
        DESKTOP_ENTRY, encoding="utf-8", newline="\n"
    )
    icon_dir = share / "icons" / "hicolor" / "scalable" / "apps"
    icon_dir.mkdir(parents=True)
    shutil.copyfile(wheel_root / APP_ICON_SVG, icon_dir / f"{DEB_PACKAGE}.svg")
    doc = root / "usr" / "share" / "doc" / DEB_PACKAGE
    doc.mkdir(parents=True)
    (doc / "copyright").write_text(
        "Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/\n"
        f"Upstream-Name: {DIST_NAME}\nSource: {HOMEPAGE}\n\n"
        "Files: *\nCopyright: the WireViz and Harness Design Studio contributors\n"
        "License: GPL-3.0-only\n"
        " On Debian and Ubuntu the full text is in /usr/share/common-licenses/GPL-3.\n",
        encoding="utf-8",
    )
    size = sum(p.stat().st_size for p in root.rglob("*") if p.is_file())
    control = deb_control(version, deb_depends(requires(wheel_root)), (size + 1023) // 1024)
    (root / "DEBIAN").mkdir()
    (root / "DEBIAN" / "control").write_text(control, encoding="utf-8", newline="\n")
    for p in root.rglob("*"):
        if p.is_dir():
            p.chmod(0o755)
        elif p.parent != bin_dir:
            p.chmod(0o644)
    for name, text in (("postinst", DEB_POSTINST), ("prerm", DEB_PRERM)):
        script = root / "DEBIAN" / name
        script.write_text(text, encoding="utf-8", newline="\n")
        script.chmod(0o755)
    return root


def build_deb(root: Path, out: Path) -> Path | None:
    if not shutil.which("dpkg-deb"):
        print("skip .deb: dpkg-deb is not installed (sudo apt install dpkg-dev)")
        return None
    problems = check_control((root / "DEBIAN" / "control").read_text(encoding="utf-8"))
    if problems:
        raise SystemExit("DEBIAN/control: " + "; ".join(problems))
    env = {**os.environ, "SOURCE_DATE_EPOCH": str(_epoch())}
    _run(["dpkg-deb", "--root-owner-group", "-Zxz", "--build", str(root), str(out)], env=env)
    return out


# ---- 3. Windows installer ------------------------------------------------------------------------
# [Code] of the installer: it puts bin\ on the PATH of this user (HKCU\Environment) so that
# `harness-design-studio` is found in a new terminal, and takes it off again on uninstall, as the
# 5.3.0 installer did with its folders. An update of 5.3.0 also takes off the two folders that
# 5.3.0 put there. This code edits the registry value only: it starts no program and downloads
# nothing (check_iss refuses Exec, ShellExec and downloads). The helpers are those of 5.3.0.
ISS_CODE = (
    "// PATH of this user: add {app}\\bin; take off the folders of 5.3.0\n"
    + """function SamePath(const A, B: string): Boolean;
begin
  Result := CompareText(RemoveBackslash(A), RemoveBackslash(B)) = 0;
end;

function HasPathEntry(const Paths, Entry: string): Boolean;
var
  Rest, Item: string;
  P: Integer;
begin
  Result := False;
  Rest := Paths;
  while Rest <> '' do
  begin
    P := Pos(';', Rest);
    if P = 0 then
    begin
      Item := Rest;
      Rest := '';
    end
    else
    begin
      Item := Copy(Rest, 1, P - 1);
      Rest := Copy(Rest, P + 1, Length(Rest));
    end;
    if (Item <> '') and SamePath(Item, Entry) then
    begin
      Result := True;
      Exit;
    end;
  end;
end;

function WithoutPathEntry(const Paths, Entry: string): string;
var
  Rest, Item: string;
  P: Integer;
begin
  Result := '';
  Rest := Paths;
  while Rest <> '' do
  begin
    P := Pos(';', Rest);
    if P = 0 then
    begin
      Item := Rest;
      Rest := '';
    end
    else
    begin
      Item := Copy(Rest, 1, P - 1);
      Rest := Copy(Rest, P + 1, Length(Rest));
    end;
    if (Item <> '') and not SamePath(Item, Entry) then
    begin
      if Result <> '' then
        Result := Result + ';';
      Result := Result + Item;
    end;
  end;
end;

procedure AddToUserPath(const Entry: string);
var
  Paths: string;
begin
  if not RegQueryStringValue(HKCU, 'Environment', 'Path', Paths) then
    Paths := '';
  if HasPathEntry(Paths, Entry) then
    Exit;
  if (Paths <> '') and (Copy(Paths, Length(Paths), 1) <> ';') then
    Paths := Paths + ';';
  RegWriteExpandStringValue(HKCU, 'Environment', 'Path', Paths + Entry);
end;

procedure RemoveFromUserPath(const Entry: string);
var
  Paths: string;
begin
  if RegQueryStringValue(HKCU, 'Environment', 'Path', Paths) and HasPathEntry(Paths, Entry) then
    RegWriteExpandStringValue(HKCU, 'Environment', 'Path', WithoutPathEntry(Paths, Entry));
end;
"""
    + """
procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    RemoveFromUserPath(ExpandConstant('{app}\\cli'));
    RemoveFromUserPath(ExpandConstant('{app}'));
    AddToUserPath(ExpandConstant('{app}\\bin'));
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    RemoveFromUserPath(ExpandConstant('{app}\\bin'));
end;
"""
)
# The files and folders of the 5.3.0 installation (a frozen program) that an update removes
ISS_OLD_53 = ("_internal", "cli", "harness-design-studio-gui.exe", "LICENSES",
              "THIRD_PARTY_NOTICES.txt", "README-windows.txt")  # fmt: skip


def inno_script(stage: Path, version: str, out_dir: Path, base_name: str) -> str:
    gui = sorted(p.name for p in (stage / "bin").glob(f"{DIST_NAME}-gui.pyw"))  # not the alias
    ico = "{app}\\lib\\" + APP_ICON_ICO.replace("/", "\\")
    icons = "".join(
        f'Name: "{{group}}\\{APP_NAME}"; Filename: "{{app}}\\bin\\{name}"; '
        f'WorkingDir: "{{userdocs}}"; IconFilename: "{ico}"\n'
        for name in gui
    )
    return (
        "; Inno Setup 6 script, generated by tools/build_installer.py. Do not edit.\n"
        "[Setup]\n"
        f"AppId={{{{{APP_ID.upper()}}}\n"
        f"AppName={APP_NAME}\n"
        f"AppVersion={version}\n"
        f"AppVerName={APP_NAME} {version}\n"
        f"DefaultDirName={{autopf}}\\{INSTALL_DIR}\n"
        f"DefaultGroupName={APP_NAME}\n"
        "DisableProgramGroupPage=yes\n"
        f"LicenseFile={stage / 'LICENSE'}\n"
        f"InfoBeforeFile={stage / 'INSTALL.txt'}\n"
        f"OutputDir={out_dir}\n"
        f"OutputBaseFilename={base_name}\n"
        "Compression=lzma2\n"
        "SolidCompression=yes\n"
        "ArchitecturesAllowed=x64compatible\n"
        "ArchitecturesInstallIn64BitMode=x64compatible\n"
        "MinVersion=10.0\n"
        "PrivilegesRequired=lowest\n"
        "PrivilegesRequiredOverridesAllowed=dialog\n"
        "UninstallDisplayName=" + APP_NAME + "\n"
        f"UninstallDisplayIcon={ico}\n"
        f"SetupIconFile={stage / 'lib' / APP_ICON_ICO}\n"
        "ChangesEnvironment=yes\n"
        "\n[Files]\n"
        f'Source: "{stage}\\*"; DestDir: "{{app}}"; '
        "Flags: ignoreversion recursesubdirs createallsubdirs\n"
        "\n[Icons]\n"
        f"{icons}"
        f'Name: "{{group}}\\Uninstall {APP_NAME}"; Filename: "{{uninstallexe}}"\n'
        "\n[InstallDelete]\n"
        "; an update removes the old lib\\ first: old byte code must not stay next to new files\n"
        'Type: filesandordirs; Name: "{app}\\lib"\n'
        "; an update of 5.3.0 removes the files of that program\n"
        + "".join(f'Type: filesandordirs; Name: "{{app}}\\{name}"\n' for name in ISS_OLD_53)
        + "\n[UninstallDelete]\n"
        "; Python writes __pycache__ folders into lib\\; the uninstaller does not know them\n"
        'Type: filesandordirs; Name: "{app}\\lib"\n'
        "\n[Code]\n" + ISS_CODE
    )


ISS_REQUIRED = ("AppId", "AppName", "AppVersion", "DefaultDirName", "OutputBaseFilename",
                "LicenseFile", "ArchitecturesAllowed", "ArchitecturesInstallIn64BitMode",
                "MinVersion")  # fmt: skip


def check_iss(text: str) -> list[str]:
    """Problems of a generated Inno Setup script (sections, required keys, files, no downloads)."""
    problems: list[str] = []
    sections: dict[str, list[str]] = {}
    current = None
    for n, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if not s or s.startswith(";"):
            continue
        if s.startswith("[") and s.endswith("]"):
            current = s[1:-1]
            sections.setdefault(current, [])
        elif current is None:
            problems.append(f"line {n}: text before the first section")
        else:
            sections[current].append(s)
    for sec in ("Setup", "Files", "Icons"):
        if sec not in sections:
            problems.append(f"section [{sec}] is missing")
    setup = dict(e.split("=", 1) for e in sections.get("Setup", []) if "=" in e)
    for key in ISS_REQUIRED:
        if not setup.get(key):
            problems.append(f"[Setup] {key} is missing")
    if setup.get("ArchitecturesAllowed") != "x64compatible":
        problems.append("only 64-bit Windows is supported (ArchitecturesAllowed=x64compatible)")
    if setup.get("MinVersion") != "10.0":
        problems.append("MinVersion must be 10.0 (Windows 10 and 11)")
    if not re.fullmatch(r"\{\{[0-9A-F-]{36}\}", setup.get("AppId", "")):
        problems.append("AppId must be a GUID in {{...}")
    for key in ("LicenseFile", "InfoBeforeFile"):
        if setup.get(key) and not Path(setup[key]).is_file():
            problems.append(f"[Setup] {key} {setup[key]} does not exist")
    for e in sections.get("Files", []):
        m = re.match(r'Source: "([^"]+)"', e)
        if not m:
            problems.append(f"[Files] entry without a Source: {e}")
        elif not Path(m.group(1).removesuffix("\\*")).exists():
            problems.append(f"[Files] {m.group(1)} does not exist")
    if "Run" in sections or "UninstallRun" in sections:
        problems.append("no [Run]: the installer starts nothing")
    code = "\n".join(sections.get("Code", []))
    for word in ("Exec", "ShellExec", "CreateOleObject", "Download", "ITD_"):
        if re.search(rf"\b{word}", code):
            problems.append(f"[Code] must not use {word}: setup starts and downloads nothing")
    if re.search(r"https?://", text):
        problems.append("the script must not name a URL")
    return problems


def build_windows(stage: Path, dist: Path, version: str, work: Path) -> list[Path]:
    base = release_file(version, "windows-x86_64-setup")
    iss = work / f"{DIST_NAME}.iss"
    iss.write_text(inno_script(stage, version, dist, base), encoding="utf-8")
    problems = check_iss(iss.read_text(encoding="utf-8"))
    if problems:
        raise SystemExit(f"{iss}: " + "; ".join(problems))
    shutil.copyfile(iss, dist / f"{DIST_NAME}-{version}.iss")
    made = [dist / f"{DIST_NAME}-{version}.iss"]
    iscc = find_iscc()
    if sys.platform == "win32" and iscc:
        _run([iscc, "/Q", str(iss)])
        made.append(dist / f"{base}.exe")
    else:
        print("skip setup .exe: Inno Setup (ISCC) runs on Windows only and was not found here")
    return made


# ---- the build -----------------------------------------------------------------------------------
def build(dist: Path, only: set[str]) -> list[Path]:
    dist.mkdir(parents=True, exist_ok=True)
    version = project_version()
    windows = sys.platform == "win32"
    made: list[Path] = []
    if only & {"wheel", "deb", "tar", "iss", "zip"}:
        made += build_python(dist)
    wheels = [p for p in made if p.suffix == ".whl"]
    if not wheels:
        raise SystemExit("no wheel was made")
    with tempfile.TemporaryDirectory(prefix="hds-build-") as tmp:
        work = Path(tmp)
        wheel_root = unpack_wheel(wheels[0], work / "wheel")
        if not windows:
            if "tar" in only:
                stage = stage_bundle(wheel_root, work / "linux", version, windows=False)
                tar = dist / (release_file(version, "linux-x86_64") + ".tar.gz")
                made.append(make_tar(stage, tar, f"{DIST_NAME}-{version}"))
            if "deb" in only:
                root = stage_deb(wheel_root, work / "deb", version)
                deb = build_deb(root, dist / f"{DEB_PACKAGE}_{version}_{DEB_ARCH}.deb")
                made += [deb] if deb else []
        else:
            stage = stage_bundle(wheel_root, work / "windows", version, windows=True)
            if "zip" in only:
                zip_file = dist / (release_file(version, "windows-x86_64") + ".zip")
                made.append(make_zip(stage, zip_file, f"{DIST_NAME}-{version}"))
            if "iss" in only:
                made += build_windows(stage, dist, version, work)
    made.append(write_sums(made, dist / "SHA256SUMS"))
    return made


# ---- the self test -------------------------------------------------------------------------------
def fake_wheel(folder: Path, version: str) -> Path:
    """A small wheel with the real metadata of pyproject.toml (requirements and scripts)."""
    import tomllib

    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    reqs = list(project.get("dependencies", []))
    for extra, items in project.get("optional-dependencies", {}).items():
        reqs += [f'{r}; extra == "{extra}"' if ";" not in r else f'{r} and extra == "{extra}"'
                 for r in items]  # fmt: skip
    info = f"{WHEEL_STEM}-{version}.dist-info"
    eps = "[console_scripts]\n" + "".join(
        f"{k} = {v}\n" for k, v in project.get("scripts", {}).items()
    )
    eps += "\n[gui_scripts]\n" + "".join(
        f"{k} = {v}\n" for k, v in project.get("gui-scripts", {}).items()
    )
    meta = (f"Metadata-Version: 2.1\nName: {DIST_NAME}\nVersion: {version}\n"
            + "".join(f"Requires-Dist: {r}\n" for r in reqs))  # fmt: skip
    wheel = folder / f"{WHEEL_STEM}-{version}-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w") as zf:
        zf.writestr("hds/__init__.py", f'__version__ = "{version}"\n')
        zf.writestr("wireviz/__init__.py", '__version__ = "0.4.1"\n')
        for icon in (APP_ICON_SVG, APP_ICON_ICO):
            zf.writestr(icon, (ROOT / "src" / icon).read_bytes())
        zf.writestr(f"{info}/METADATA", meta)
        zf.writestr(f"{info}/entry_points.txt", eps)
        zf.writestr(
            f"{info}/WHEEL", "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
        )
    return wheel


def selftest() -> int:
    version = project_version()
    failures: list[str] = []
    print(f"tools/build_installer.py self test ({DIST_NAME} {version})")
    for tool, where in toolchain().items():
        print(f"  {tool:<20} {where or 'not found'}")
    if not importlib.util.find_spec("setuptools"):
        print("  note: a real build needs setuptools (and build or pip) installed")
    with tempfile.TemporaryDirectory(prefix="hds-selftest-") as tmp:
        work = Path(tmp)
        wheel_root = unpack_wheel(fake_wheel(work, version), work / "wheel")
        eps = entry_points(wheel_root)
        for name in ("harness-design-studio", "hds", "wireviz"):
            if name not in eps["console_scripts"]:
                failures.append(f"entry point {name} is missing")
        for name in ("harness-design-studio-gui", "hds-gui"):
            if name not in eps["gui_scripts"]:
                failures.append(f"gui entry point {name} is missing")
        # the Windows installer script
        win = stage_bundle(wheel_root, work / "windows", version, windows=True)
        iss = inno_script(win, version, work / "out", release_file(version, "windows-x86_64-setup"))
        (work / "selftest.iss").write_text(iss, encoding="utf-8")
        failures += [f".iss: {p}" for p in check_iss(iss)]
        bad = check_iss(iss.replace("MinVersion=10.0", "MinVersion=6.1"))
        if not bad:
            failures.append(".iss check accepts a wrong MinVersion")
        if "[UninstallDelete]" not in iss or "[InstallDelete]" not in iss:
            failures.append(
                ".iss: the installer and the uninstaller must remove lib/ with its __pycache__"
            )
        # the Debian control file and maintainer scripts
        root = stage_deb(wheel_root, work / "deb", version)
        for name in ("postinst", "prerm"):
            script = root / "DEBIAN" / name
            # Windows keeps no executable bit; the Linux build checks it
            if not script.is_file() or (os.name != "nt" and not script.stat().st_mode & 0o100):
                failures.append(f"DEBIAN/{name} is missing or not executable")
        if "__pycache__" not in (root / "DEBIAN" / "prerm").read_text(encoding="utf-8"):
            failures.append("DEBIAN/prerm does not remove __pycache__")
        for rel in (f"usr/share/applications/{DEB_PACKAGE}.desktop",
                    f"usr/share/icons/hicolor/scalable/apps/{DEB_PACKAGE}.svg"):  # fmt: skip
            if not (root / rel).is_file():
                failures.append(f".deb: {rel} is missing")
        control = (root / "DEBIAN" / "control").read_text(encoding="utf-8")
        failures += [f"control: {p}" for p in check_control(control)]
        if not check_control(control.replace("Package: ", "Package: Bad_Name ")):
            failures.append("control check accepts a bad package name")
        if shutil.which("dpkg-deb"):
            deb = build_deb(root, work / "selftest.deb")
            info = subprocess.run(["dpkg-deb", "--field", str(deb), "Package", "Version"],
                                  capture_output=True, text=True, check=False)  # fmt: skip
            want = (f"Package: {DEB_PACKAGE}", f"Version: {deb_version(version)}")
            if not all(w in info.stdout for w in want):
                failures.append(f"dpkg-deb --field: {info.stdout} {info.stderr}")
        # the portable archives, reproducible, and SHA256SUMS
        linux = stage_bundle(wheel_root, work / "linux", version, windows=False)
        out = work / "out"
        out.mkdir()
        a = make_tar(linux, out / "a.tar.gz", "x")
        b = make_tar(linux, work / "b.tar.gz", "x")
        if a.read_bytes() != b.read_bytes():
            failures.append(".tar.gz is not reproducible")
        z = make_zip(win, out / "a.zip", "x")
        with tarfile.open(a) as tf:
            names = tf.getnames()
            launcher = "x/bin/harness-design-studio"
            if launcher not in names or not tf.getmember(launcher).mode & 0o111:
                failures.append(".tar.gz: bin/harness-design-studio missing or not executable")
        with zipfile.ZipFile(z) as zf:
            want = {"x/bin/harness-design-studio.cmd", "x/bin/harness-design-studio-gui.pyw"}
            if not want <= set(zf.namelist()):
                failures.append(".zip: launchers missing")
        sums = write_sums([a, z], out / "SHA256SUMS")
        failures += [f"SHA256SUMS: {p}" for p in check_sums(sums)]
    for f in failures:
        print(f"  FAIL {f}")
    print("self test: " + ("FAILED" if failures else "OK"))
    return 1 if failures else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build the packages into dist/")
    ap.add_argument("--dist", type=Path, default=ROOT / "dist", help="output folder")
    ap.add_argument("--only", default="wheel,deb,tar,iss,zip",
                    help="comma list of wheel, deb, tar (Linux), iss, zip (Windows)")  # fmt: skip
    ap.add_argument("--selftest", action="store_true", help="check the tool chain only")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    try:
        made = build(args.dist, {s.strip() for s in args.only.split(",") if s.strip()})
    except subprocess.CalledProcessError as exc:
        print(f"build failed: {exc}", file=sys.stderr)
        return 1
    for p in made:
        print(f"wrote {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
