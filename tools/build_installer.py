# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Build the packages of Harness Design Studio (`harness-design-studio`, with the WireViz core)
into dist/, with the file names of the 5.3.0 releases.
No network, no signing.

1. wheel and sdist: `python -m build --no-isolation` when the `build` module is installed, else
   `pip wheel --no-deps --no-build-isolation` and the sdist hook of setuptools. The build backend
   (setuptools) must be installed: this tool downloads nothing. They are for pip users.
2. The frozen program (tools/freeze.py, PyInstaller): one folder with Python, the packages, Qt and
   Graphviz `dot`. Every installer below holds it, so it works without anything else on the
   computer (no Python, no PySide6, no Graphviz). It holds no network-capable native file (Qt
   Network and its plug-ins, TLS, Kerberos): the build stops when one is there
   (freeze.REFUSED_FILES).
3. Linux: a .deb (with dpkg-deb; without it the .deb is skipped with a message) that installs the
   folder into /opt/harness-design-studio, with the commands in /usr/bin, a menu entry and the
   logo; and a .tar.gz (the folder, bin/ with the commands, install.sh and uninstall.sh).
4. Windows: an Inno Setup script (.iss), compiled to a setup .exe only on Windows when ISCC is
   found; and a .zip (the folder, bin\\ with the commands as .cmd files).
5. SHA256SUMS over the files made by this run.

`--docs DIR` puts the PDF documents of DIR (tools/build_pdfs.py --out DIR) into each installer
package: the .deb has them in /usr/share/doc/harness-design-studio/ (next to `copyright`), the
.tar.gz, the .zip and the Windows setup in the folder docs/ of the program folder (the setup also
makes the Start menu shortcut "Documentation" to that folder). The build stops when DIR holds no
PDF. The release workflow always gives `--docs`. Without it, the packages hold no PDF (the
package job of CI). The wheel and the sdist never hold the PDFs: they are Python packages.

The build is reproducible from pinned versions: the installed versions of the Python packages
must be those of packaging/constraints.txt (install with `pip install -c
packaging/constraints.txt ...`), else the build stops. Every archive has one fixed time
(SOURCE_DATE_EPOCH, else 2026-01-01), sorted entries and owner root; the self test builds the
.tar.gz, the .zip and (with dpkg-deb) the .deb twice and compares the bytes.

Usage:
  python tools/build_installer.py [--dist DIR] [--only wheel,deb,tar,iss,zip] [--docs DIR]
  python tools/build_installer.py --selftest   # check the tool chain; build nothing heavy
Exit code: 0 done, 1 a build step failed.
"""

from __future__ import annotations

import argparse
import configparser
import contextlib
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
import time
import zipfile
from collections.abc import Callable, Iterator
from email.parser import Parser
from importlib import metadata
from pathlib import Path, PurePosixPath

from packaging.requirements import Requirement
from packaging.version import InvalidVersion, Version

sys.path.insert(0, str(Path(__file__).resolve().parent))
import freeze  # noqa: E402  (tools/freeze.py)
from pins import CONSTRAINTS, norm, read_pins  # noqa: E402  (tools/pins.py)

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


# The default time stamp of the files in the archives (2026-01-01), for reproducible archives
DEFAULT_EPOCH = 1767225600

# The PDF documents (tools/build_pdfs.py): the folder in the program folder of the .tar.gz, the
# .zip and the Windows setup, and the folder of the .deb (the Debian place of the documentation).
DOCS_DIR = "docs"
DEB_DOC_DIR = f"/usr/share/doc/{DEB_PACKAGE}"


def collect_docs(folder: Path) -> list[Path]:
    """The PDF documents in folder, sorted by name. The build stops when there is none, or when
    two names differ only in case (Windows treats them as one file)."""
    if not folder.is_dir():
        raise SystemExit(f"--docs {folder}: the folder does not exist")
    docs = sorted((p for p in folder.iterdir() if p.is_file() and p.suffix == ".pdf"),
                  key=lambda p: p.name)  # fmt: skip
    if not docs:
        raise SystemExit(f"--docs {folder}: no PDF document (make them with tools/build_pdfs.py)")
    seen: dict[str, str] = {}
    for p in docs:
        other = seen.setdefault(p.name.lower(), p.name)
        if other != p.name:
            raise SystemExit(f"--docs {folder}: {other} and {p.name} are one file on Windows")
    return docs


def copy_docs(docs: list[Path], dest: Path) -> None:
    """Copy the PDF documents into dest (the content only: the archives set the times)."""
    dest.mkdir(parents=True, exist_ok=True)
    for p in docs:
        shutil.copyfile(p, dest / p.name)


def _epoch() -> int:
    value = os.environ.get("SOURCE_DATE_EPOCH", "")
    return int(value) if value.isdigit() else DEFAULT_EPOCH


# ---- pinned versions -----------------------------------------------------------------------------
def _same_version(a: str, b: str) -> bool:
    try:
        return Version(a) == Version(b)
    except InvalidVersion:
        return a == b


def pin_problems(pins: dict[str, str]) -> list[str]:
    """The installed distributions whose version is not the pinned one (not installed is OK:
    each platform needs only a part of the list)."""
    problems = []
    for name, want in sorted(pins.items()):
        try:
            have = metadata.version(name)
        except metadata.PackageNotFoundError:
            continue
        if not _same_version(have, want):
            problems.append(f"{name} {have} is installed, {CONSTRAINTS.name} pins {want}")
    return problems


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
        "PyInstaller (module)": has("PyInstaller"),
        "Graphviz dot": shutil.which("dot"),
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


COMMANDS = (freeze.APP, freeze.GUI, "hds", "hds-gui", "wireviz")  # the names in bin/ and /usr/bin
INSTALL_DIR_LINUX = f"/opt/{DEB_PACKAGE}"


def windows_cmd(name: str) -> str:
    """bin\\<name>.cmd of the Windows packages: it starts the program in the folder above."""
    if name in (freeze.GUI, "hds-gui"):
        return (
            "@echo off\r\n"
            f"rem {name}: starts the Workbench\r\n"
            f'start "" "%~dp0..\\{freeze.GUI}.exe" %*\r\n'
        )
    command = 'set "HDS_FROZEN_COMMAND=wireviz"\r\n' if name == "wireviz" else ""
    return (
        "@echo off\r\n"
        f"rem {name}: starts the command line of Harness Design Studio\r\n"
        "setlocal\r\n"
        f"{command}"
        f'"%~dp0..\\{freeze.APP}.exe" %*\r\n'
        "exit /b %ERRORLEVEL%\r\n"
    )


def install_text(version: str, windows: bool, docs: bool = False) -> str:
    """INSTALL.txt of the portable folder; docs: the folder holds the PDF documents in docs/."""
    if windows:
        how = (
            "The setup puts bin\\ on the PATH: of your user, or of the computer for an install\n"
            "for all users. From the .zip: unpack it, then start harness-design-studio-gui.exe,\n"
            "or add its bin\\ folder to the PATH.\n"
            "Commands (bin\\): harness-design-studio, harness-design-studio-gui, hds, hds-gui,\n"
            "wireviz.\n"
            "\nTo update: save your work and close the Workbench, then run the new setup in the\n"
            "same way as the first one (for you only, or for all users). The setup stops when\n"
            "the program is installed in the other way, and changes nothing. The settings, team\n"
            "standards and copies of unsaved work stay.\n"
            "From the .zip: unpack the new .zip, point your PATH entry at its bin\\ folder and\n"
            "your shortcuts at the new folder, then delete the old folder. Each .zip unpacks\n"
            "into a folder of its own, so a PATH entry of the old one keeps starting the old\n"
            "version.\n"
        )
    else:
        how = (
            "Start it in this folder: ./harness-design-studio-gui (Workbench) or\n"
            "./bin/harness-design-studio (command line). To install it for your user (the\n"
            "commands in ~/.local/bin, a menu entry and the logo): ./install.sh. To remove it\n"
            "again, with the settings of the Workbench: ./uninstall.sh. Or install the .deb:\n"
            "sudo apt install ./<file>.deb.\n"
            "\nTo update: install the new version in the same way (./install.sh of the new\n"
            "folder, or the new .deb). Before you change from ./install.sh to the .deb, type\n"
            "~/.local/opt/harness-design-studio/uninstall.sh: else its commands in ~/.local/bin\n"
            "and its menu entry stay first, and you keep starting the old version.\n"
        )
    if docs and windows:
        how += (
            "\nThe documentation (PDF documents) is in the docs\\ folder. The setup also puts\n"
            'the shortcut "Documentation" to this folder into the Start menu.\n'
        )
    elif docs:
        how += (
            "\nThe documentation (PDF documents) is in the docs/ folder. install.sh copies it\n"
            f"with the program into ~/.local/opt/{DEB_PACKAGE}/docs. The .deb puts it into\n"
            f"{DEB_DOC_DIR}.\n"
        )
    return (
        f"{APP_NAME} {version}\n\n"
        "This folder holds the complete program: Python, the Python packages (wireviz, hds),\n"
        "Qt and Graphviz. It needs nothing else on the computer: no Python, no Graphviz.\n\n"
        + how
        + "\nLicence: GNU General Public License version 3 only (LICENSE). The licences of the\n"
        "bundled parts are in LICENSES/.\n" + CREDITS_LINES
    )


#: After the licence in INSTALL.txt and on the Information page of the Windows setup: where the
#: credits and the disclaimer are, and that there is no warranty (documentation pass of 6.47.0)
CREDITS_LINES = (
    "CREDITS.md names the authors of each part and the sources that the program refers to.\n"
    "DISCLAIMER.md says what the program does not promise: it comes with no warranty, and\n"
    "qualified engineers check each output before it is used.\n"
)


INSTALL_SH = f"""#!/bin/sh
# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
# Install {APP_NAME} for the current user (no administrator rights): the program goes to
# ~/.local/opt/{DEB_PACKAGE}, the commands to ~/.local/bin, the menu entry and the logo to
# ~/.local/share. ./uninstall.sh removes them again.
set -eu
here=$(cd "$(dirname "$0")" && pwd -P)
dest="$HOME/.local/opt/{DEB_PACKAGE}"
bindir="$HOME/.local/bin"
share="${{XDG_DATA_HOME:-$HOME/.local/share}}"
if [ ! -x "$here/{freeze.APP}" ] || [ ! -d "$here/_internal" ]; then
  echo "Run install.sh from the unpacked {DEB_PACKAGE}-<version>-linux-x86_64.tar.gz." >&2
  exit 1
fi
case "$here/" in "$dest/"*) echo "This folder is the install folder already." >&2; exit 2 ;; esac
mkdir -p "$dest" "$bindir" "$share/applications" "$share/icons/hicolor/scalable/apps"
rm -rf "$dest.new"
cp -a "$here" "$dest.new"
rm -rf "$dest"
mv "$dest.new" "$dest"
for name in {" ".join(COMMANDS)}; do
  link="$bindir/$name"
  if [ -e "$link" ] && [ ! -L "$link" ]; then
    echo "skip $link: a file that is not a link of this program" >&2; continue
  fi
  ln -sfn "$dest/{freeze.APP}" "$link"
done
sed "s|^Exec=.*|Exec=$dest/{freeze.GUI} %f|" "$dest/share/{DEB_PACKAGE}.desktop" \
  > "$share/applications/{DEB_PACKAGE}.desktop"
cp "$dest/share/{DEB_PACKAGE}.svg" "$share/icons/hicolor/scalable/apps/{DEB_PACKAGE}.svg"
echo "Installed in $dest. The commands are in $bindir (add it to the PATH if needed)."
if [ -d "$dest/{DOCS_DIR}" ]; then echo "The documentation (PDF) is in $dest/{DOCS_DIR}."; fi
# INST-04: two installs side by side: this one comes first (~/.local/bin, the user's menu entry)
if [ -e "/usr/bin/{DIST_NAME}" ] || [ -d "{INSTALL_DIR_LINUX}" ]; then
  echo "Note: the .deb of {APP_NAME} is installed too ({INSTALL_DIR_LINUX})." >&2
  echo "The commands and the menu entry of this install come first for your user." >&2
  echo "To use the .deb only, type $dest/uninstall.sh" >&2
fi
"""

#: The settings of the Workbench (QSettings, INI format, user scope): the folder and the file
#: name under ~/.config. They follow hds.gui.recent (ORGANISATION and APPLICATION).
SETTINGS_FOLDER = "harness-design-studio"
SETTINGS_FILE = "Workbench.ini"

UNINSTALL_SH = f"""#!/bin/sh
# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
# Remove what install.sh installed for the current user, and the settings file of the
# Workbench (the list of recent files). Other files in the settings folder stay.
set -eu
dest="$HOME/.local/opt/{DEB_PACKAGE}"
bindir="$HOME/.local/bin"
share="${{XDG_DATA_HOME:-$HOME/.local/share}}"
config="${{XDG_CONFIG_HOME:-$HOME/.config}}/{SETTINGS_FOLDER}"
for name in {" ".join(COMMANDS)}; do
  link="$bindir/$name"
  if [ -L "$link" ] && [ "$(readlink "$link")" = "$dest/{freeze.APP}" ]; then rm -f "$link"; fi
done
rm -f "$share/applications/{DEB_PACKAGE}.desktop" \
  "$share/icons/hicolor/scalable/apps/{DEB_PACKAGE}.svg"
rm -rf "$dest"
rm -f "$config/{SETTINGS_FILE}" "$config/{SETTINGS_FILE}.lck"
rmdir "$config" 2>/dev/null || true
echo "Removed {APP_NAME} from $dest, and its settings file from $config."
"""


def _icon_svg(app: Path) -> Path:
    return app / "_internal" / APP_ICON_SVG


def stage_bundle(app: Path, stage: Path, version: str, *, windows: bool,
                 docs: list[Path] | None = None) -> Path:  # fmt: skip
    """The portable folder: the frozen program, bin/ with the commands, INSTALL.txt, and docs/
    with the PDF documents when there are; on Linux also install.sh, uninstall.sh and share/ (the
    menu entry and the logo for install.sh)."""
    shutil.copytree(app, stage, symlinks=True)
    if docs:
        copy_docs(docs, stage / DOCS_DIR)
    bin_dir = stage / "bin"
    bin_dir.mkdir()
    for name in COMMANDS:
        if windows:
            (bin_dir / f"{name}.cmd").write_bytes(windows_cmd(name).encode("utf-8"))
        else:
            (bin_dir / name).symlink_to(f"../{freeze.APP}")
    if not windows:
        (stage / freeze.GUI).symlink_to(freeze.APP)
        share = stage / "share"
        share.mkdir()
        (share / f"{DEB_PACKAGE}.desktop").write_text(DESKTOP_ENTRY, encoding="utf-8",
                                                      newline="\n")  # fmt: skip
        shutil.copyfile(_icon_svg(app), share / f"{DEB_PACKAGE}.svg")
        for name, text in (("install.sh", INSTALL_SH), ("uninstall.sh", UNINSTALL_SH)):
            (stage / name).write_text(text, encoding="utf-8", newline="\n")
            (stage / name).chmod(0o755)
    text = install_text(version, windows, docs=bool(docs))
    (stage / "INSTALL.txt").write_bytes(
        (text.replace("\n", "\r\n") if windows else text).encode("utf-8")
    )
    return stage


# ---- reproducible archives -----------------------------------------------------------------------
def _files(folder: Path) -> list[Path]:
    """Every file, folder and link below folder (links are not followed)."""
    found = []
    for base, dirs, files in os.walk(folder):
        for name in dirs + files:
            found.append(Path(base) / name)
    return sorted(found,
                  key=lambda p: p.relative_to(folder).as_posix())  # fmt: skip


# A shared library (libfoo.so, libfoo.so.6.12): the loader maps it without the x bit, and Debian
# wants it 0644 (lintian shared-library-is-executable, VAL3-05). The wheels and the build copy
# some with the x bit set.
SHARED_LIBRARY = re.compile(r"\.so(\.\d+)*$")


def _executable(path: Path) -> bool:
    return bool(path.stat().st_mode & stat.S_IXUSR) and not SHARED_LIBRARY.search(path.name)


def make_tar(folder: Path, out: Path, top: str) -> Path:
    mtime = _epoch()
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.PAX_FORMAT) as tf:
        for p in [folder, *_files(folder)]:
            rel = p.relative_to(folder).as_posix()
            info = tarfile.TarInfo(top if rel == "." else f"{top}/{rel}")
            info.mtime, info.uid, info.gid, info.uname, info.gname = mtime, 0, 0, "root", "root"
            if p.is_symlink():
                info.type, info.mode = tarfile.SYMTYPE, 0o777
                info.linkname = os.readlink(p)
                tf.addfile(info)
            elif p.is_dir():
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
            if p.is_dir() or p.is_symlink():
                continue
            info = zipfile.ZipInfo(f"{top}/{p.relative_to(folder).as_posix()}", stamp)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3  # the same bytes from Linux and Windows (the modes are Unix)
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
def deb_version(version: str) -> str:
    """The Debian form of a Python version: a pre-release sorts before the release (6.0.0~rc1).
    Only the control file uses it; the file name keeps the Python form, as a release page can
    rename a file name with a "~" in it."""
    return re.sub(r"(?<=\d)\.?(a|b|rc|dev)(\d+)$", r"~\1\2", version)


#: The Maintainer of the .deb (VAL3-05, lintian malformed-contact: the field needs an address).
#: The project publishes no mail address, so this is the GitHub noreply form of the account that
#: owns the repository: mail to it is not read. Reports go to the issues page (the Bugs field).
MAINTAINER = "Harness Design Studio contributors <291340596+0h3xn4@users.noreply.github.com>"
BUGS = f"{HOMEPAGE}/issues"
#: The short description (one line; lintian description-is-pkg-name: not the name itself)
SHORT_DESCRIPTION = "offline wiring harness design on the WireViz core"


def deb_control(version: str, depends: list[str], installed_kib: int) -> str:
    return (
        f"Package: {DEB_PACKAGE}\n"
        f"Version: {deb_version(version)}\n"
        f"Architecture: {DEB_ARCH}\n"
        f"Maintainer: {MAINTAINER}\n"
        f"Installed-Size: {installed_kib}\n"
        f"Depends: {', '.join(depends)}\n"
        f"Conflicts: {', '.join(OLD_DEB_PACKAGES)}\n"
        f"Replaces: {', '.join(OLD_DEB_PACKAGES)}\n"
        "Section: electronics\n"
        "Priority: optional\n"
        f"Homepage: {HOMEPAGE}\n"
        f"Bugs: {BUGS}\n"
        f"Description: {SHORT_DESCRIPTION}\n"
        " Harness Design Studio (the harness-design-studio command, short alias\n"
        " hds) designs wiring harnesses offline on the WireViz core: diagrams,\n"
        " BOM, design rule checks and the harness plan (.ods). The wireviz\n"
        " command is included.\n"
        " .\n"
        " The package is complete: it holds Python, the Python packages, Qt and\n"
        f" Graphviz in {INSTALL_DIR_LINUX}, and needs no Python and no Graphviz\n"
        " of the computer.\n"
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
    for dep in re.split(r",\s*", fields.get("Depends", "")):
        if re.match(r"(python3|graphviz|pyside)", dep.strip(), re.I):
            problems.append(f"Depends must not name {dep.strip()}: the package holds it")
    if "libc6" not in fields.get("Depends", ""):
        problems.append("Depends must name libc6 (the C library of the program)")
    # the checks of lintian that the 6.45.0 package failed (VAL3-05)
    if fields.get("Maintainer") and not re.fullmatch(r"[^<>]+ <[^<>@\s]+@[^<>@\s]+>",
                                                     fields["Maintainer"]):  # fmt: skip
        problems.append("Maintainer must be 'Name <address>'")
    short = fields.get("Description", "")
    if short and short.strip().lower() in (fields.get("Package", ""), APP_NAME.lower()):
        problems.append("the short Description must say what the package is, not its name")
    for n, line in enumerate(text.splitlines(), 1):
        if line.startswith(" ") and len(line) > 80:
            problems.append(f"line {n}: a description line longer than 80 characters")
    return problems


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


#: The copyright holders of the program, in the .deb copyright file; the same line as in About
#: (`hds.gui.strings.ABOUT`). Burki chose it on 2026-12-28 (LIC-09, LIC-11).
COPYRIGHT = "2020-2026 Daniel Rojas and the WireViz contributors; 2026 0h3xn4"


#: The fonts of the program (package data of hds, in the Workbench, the pictures and embedded in
#: every PDF): (file pattern, copyright holder), each under the SIL Open Font License 1.1
FONTS = (
    ("Inter-*.ttf", "2016 The Inter Project Authors (https://github.com/rsms/inter)"),
    (
        "JetBrainsMono-*.ttf",
        "2020 The JetBrains Mono Project Authors (https://github.com/JetBrains/JetBrainsMono)",
    ),
)


def font_copyright() -> str:
    """The paragraphs of the .deb copyright file for the fonts: one for the files of each font,
    and the text of the SIL Open Font License 1.1, which /usr/share/common-licenses does not
    hold (documentation pass of 6.47.0: the file named no OFL although the PDF documents in
    /usr/share/doc/harness-design-studio embed the fonts)."""
    fonts = f"{INSTALL_DIR_LINUX.lstrip('/')}/_internal/hds/fonts"
    out = ""
    for pattern, holder in FONTS:
        out += (
            f"\nFiles: {fonts}/{pattern}\nCopyright: {holder}\nLicense: OFL-1.1\n"
            f"Comment: The PDF documents in {DEB_DOC_DIR} and the PDF files that the\n"
            " program writes embed the letters of these fonts that they use.\n"
        )
    # the licence as the font project ships it (wrapped), from the line of its title on
    shipped = (ROOT / "src" / "hds" / "fonts" / "OFL-1.1-Inter.txt").read_text(encoding="utf-8")
    text = shipped[shipped.index("SIL OPEN FONT LICENSE") :].strip("\n")
    body = "\n".join(f" {line}" if line.strip() else " ." for line in text.splitlines())
    return out + f"\nLicense: OFL-1.1\n{body}\n"


def _gzip(data: bytes) -> bytes:
    """gzip -9n: no name and no time in the header, so the same input gives the same bytes."""
    buf = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=buf, compresslevel=9, mtime=0) as gz:
        gz.write(data)
    return buf.getvalue()


def changelog_section(text: str, version: str) -> list[str]:
    """The lines of the section `## <version>` of CHANGELOG.md (empty if there is none)."""
    lines, inside = [], False
    for line in text.splitlines():
        if line.startswith("## "):
            if inside:
                break
            inside = line[3:].strip() == version
            continue
        if inside:
            lines.append(line)
    return lines


def deb_changelog(version: str, changelog_md: str, when: int | None = None) -> str:
    """/usr/share/doc/<package>/changelog (gzipped) of the .deb, a native package: one entry in
    the Debian changelog format for this version, from its section of CHANGELOG.md (the summary
    and one item per change, without the Markdown marks), with the time of the build."""
    import datetime
    import email.utils
    import textwrap

    items: list[str] = []
    paragraph: list[str] = []
    for line in [*changelog_section(changelog_md, version), ""]:
        if line.startswith("- ") or not line.strip():
            if paragraph:
                items.append(" ".join(paragraph))
            paragraph = [line[2:].strip()] if line.startswith("- ") else []
        else:
            paragraph.append(line.strip())
    items = [re.sub(r"\*\*|`", "", item) for item in items if item]
    if not items:
        items = [f"{APP_NAME} {version}."]
    items.append("All changes: CHANGELOG.md in the repository (the Homepage of the package).")
    body = [
        textwrap.fill(
            item,
            width=78,
            initial_indent="  * ",
            subsequent_indent="    ",
            break_on_hyphens=False,
            break_long_words=False,
        )  # fmt: skip
        for item in items
    ]
    stamp = datetime.datetime.fromtimestamp(_epoch() if when is None else when, datetime.UTC)
    return (
        f"{DEB_PACKAGE} ({deb_version(version)}) stable; urgency=medium\n\n"
        + "\n".join(body)
        + f"\n\n -- {MAINTAINER}  {email.utils.format_datetime(stamp)}\n"
    )


MAN_SOURCES = ROOT / "packaging" / "man"
#: The manual page of each command in /usr/bin: the page, and the aliases that link to it
MAN_PAGES: dict[str, tuple[str, ...]] = {
    freeze.APP: ("hds",),
    freeze.GUI: ("hds-gui",),
    "wireviz": (),
}
#: The lintian tags that the design of the package brings (VAL3-05), each with its reason (the
#: comment lines above a tag are its reason in the lintian output). Every other tag is fixed.
_PKG, _OPT = DEB_PACKAGE, f"opt/{DEB_PACKAGE}"
LINTIAN_OVERRIDES = f"""\
# The program is one folder in /{_OPT} (a third-party package, as the FHS allows),
# with its own Python, Qt and Graphviz, so that it needs none of the computer.
{_PKG}: dir-or-file-in-opt
# The copies of the libraries that the folder holds (Ubuntu libraries, and the libraries of the
# Python wheels): their versions and licences are in LICENSES/components.json and the SBOM.
{_PKG}: embedded-library
# The files of the Python build and of the Python wheels are kept as they are published, so that
# each can be checked against its published file and replaced (LGPL); they are not stripped.
{_PKG}: unstripped-binary-or-object [{_OPT}/_internal/*]
# The Python build keeps the library path of its build computer (actions/setup-python, a folder
# that only the build computer has); the program finds its libraries in its own folder.
{_PKG}: custom-library-search-path *[{_OPT}/_internal/*]
# A module of the Python build that needs only the maths library.
{_PKG}: library-not-linked-against-libc [{_OPT}/_internal/python3.*/lib-dynload/*]
# The ICU data library of the Qt wheel holds data only, libX11-xcb is the file of Ubuntu's
# package libx11-xcb1 as it is, and some modules of the Python build (_heapq) call no other
# library: none of them needs another library.
{_PKG}: shared-library-lacks-prerequisites [{_OPT}/_internal/python3.*/lib-dynload/*]
{_PKG}: shared-library-lacks-prerequisites [{_OPT}/_internal/PySide6/Qt/lib/libicudata.so.*]
{_PKG}: shared-library-lacks-prerequisites [{_OPT}/_internal/libX11-xcb.so.1]
# The bootloader of the programs is the one that PyInstaller publishes, built without PIE.
{_PKG}: hardening-no-pie [{_OPT}/{freeze.APP}]
# The Workbench draws with its own copy of the font, so that it looks the same on every computer
# (the copy in the package fonts-jetbrains-mono may be another version or not installed).
{_PKG}: duplicate-font-file *[{_OPT}/_internal/hds/fonts/*]
"""


def stage_deb(app: Path, root: Path, version: str, docs: list[Path] | None = None) -> Path:
    """The tree of the .deb: the frozen program in /opt/harness-design-studio, the commands in
    /usr/bin (links), the menu entry, the logo, the copyright file and the PDF documents (in
    /usr/share/doc/harness-design-studio, when there are). No maintainer scripts: the program
    writes nothing into its folder."""
    opt = root / INSTALL_DIR_LINUX.lstrip("/")
    shutil.copytree(app, opt, symlinks=True)
    bin_dir = root / "usr" / "bin"
    bin_dir.mkdir(parents=True)
    for name in COMMANDS:
        (bin_dir / name).symlink_to(f"{INSTALL_DIR_LINUX}/{freeze.APP}")
    share = root / "usr" / "share"
    (share / "applications").mkdir(parents=True)
    (share / "applications" / f"{DEB_PACKAGE}.desktop").write_text(
        DESKTOP_ENTRY, encoding="utf-8", newline="\n"
    )
    icon_dir = share / "icons" / "hicolor" / "scalable" / "apps"
    icon_dir.mkdir(parents=True)
    shutil.copyfile(_icon_svg(app), icon_dir / f"{DEB_PACKAGE}.svg")
    doc = root / DEB_DOC_DIR.lstrip("/")
    doc.mkdir(parents=True)
    if docs:
        copy_docs(docs, doc)
    (doc / "copyright").write_text(
        "Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/\n"
        f"Upstream-Name: {DIST_NAME}\nSource: {HOMEPAGE}\n\n"
        f"Files: *\nCopyright: {COPYRIGHT}\n"
        "License: GPL-3.0-only\n"
        " On Debian and Ubuntu the full text is in /usr/share/common-licenses/GPL-3.\n\n"
        f"Files: {INSTALL_DIR_LINUX.lstrip('/')}/_internal/* "
        f"{INSTALL_DIR_LINUX.lstrip('/')}/graphviz/*\n"
        "Copyright: the authors of Python, the Python packages, Qt and Graphviz\n"
        "License: various\n"
        f" The licence of each bundled part is in {INSTALL_DIR_LINUX}/LICENSES/.\n"
        + font_copyright(),
        encoding="utf-8",
    )
    # VAL3-05: the changelog of a native package, a manual page for each command, and the
    # lintian tags that the design of the package brings, each with its reason
    changelog = deb_changelog(version, (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
    (doc / "changelog.gz").write_bytes(_gzip(changelog.encode("utf-8")))
    man = share / "man" / "man1"
    man.mkdir(parents=True)
    for page, links in MAN_PAGES.items():
        (man / f"{page}.1.gz").write_bytes(_gzip((MAN_SOURCES / f"{page}.1").read_bytes()))
        for link in links:
            (man / f"{link}.1.gz").symlink_to(f"{page}.1.gz")
    overrides = share / "lintian" / "overrides"
    overrides.mkdir(parents=True)
    (overrides / DEB_PACKAGE).write_text(LINTIAN_OVERRIDES, encoding="utf-8", newline="\n")
    size = sum(p.stat().st_size for p in root.rglob("*") if p.is_file() and not p.is_symlink())
    control = deb_control(version, list(freeze.DEB_DEPENDS), (size + 1023) // 1024)
    (root / "DEBIAN").mkdir()
    (root / "DEBIAN" / "control").write_text(control, encoding="utf-8", newline="\n")
    # fixed modes and times, whatever the umask and the times of the files of the build computer
    for p in [root, *root.rglob("*")]:
        if p.is_symlink():
            continue
        if p.is_dir():
            p.chmod(0o755)
        else:
            p.chmod(0o755 if _executable(p) else 0o644)
    set_times(root)
    return root


def _utime(path: Path, when: int) -> None:
    """Set the time of path; of a link itself where the platform can (not on Windows)."""
    if os.utime in os.supports_follow_symlinks:
        os.utime(path, (when, when), follow_symlinks=False)
    elif not path.is_symlink():
        os.utime(path, (when, when))


def set_times(root: Path) -> None:
    """Give every file, folder and link below root (and root) the fixed time of the archives:
    dpkg-deb takes the times of the files (it only lowers those after SOURCE_DATE_EPOCH)."""
    epoch = _epoch()
    for p in [*_files(root), root]:
        _utime(p, epoch)


def build_deb(root: Path, out: Path) -> Path | None:
    if not shutil.which("dpkg-deb"):
        print("skip .deb: dpkg-deb is not installed (sudo apt install dpkg-dev)")
        return None
    problems = check_control((root / "DEBIAN" / "control").read_text(encoding="utf-8"))
    if problems:
        raise SystemExit("DEBIAN/control: " + "; ".join(problems))
    env = {**os.environ, "SOURCE_DATE_EPOCH": str(_epoch())}
    # reproducible: owner root, the fixed time, and one xz thread (the xz output of several
    # threads depends on their number, that is on the build computer)
    _run(["dpkg-deb", "--root-owner-group", "-Zxz", "--threads-max=1", "--build", str(root),
          str(out)], env=env)  # fmt: skip
    return out


# ---- 3. Windows installer ------------------------------------------------------------------------
# [Code] of the installer: it puts bin\ on the PATH so that `harness-design-studio` is found in a
# new terminal, and takes it off again on uninstall, as the 5.3.0 installer did with its folders:
# the PATH of this user (HKCU\Environment) for an install for this user, the PATH of the computer
# for an install for all users (INST-05: every account finds the commands). An update of 5.3.0
# also takes off the two folders that 5.3.0 put there. Before anything is changed, the setup
# stops when this program is installed in the other install mode (INST-01): it never changes or
# removes that install, it names it. This code reads and edits registry values only: it starts
# no program and downloads nothing (check_iss refuses Exec, ShellExec and downloads). The PATH
# helpers are those of 5.3.0.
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

// INST-05: an install for all users puts bin\\ on the PATH of the computer, for every account.
// A PATH that could not be read is never written: it holds the folders of Windows.
const
  MachineEnvironment = 'SYSTEM\\CurrentControlSet\\Control\\Session Manager\\Environment';

procedure AddToMachinePath(const Entry: string);
var
  Paths: string;
begin
  if not RegQueryStringValue(HKLM, MachineEnvironment, 'Path', Paths) then
    Exit;
  if (Paths = '') or HasPathEntry(Paths, Entry) then
    Exit;
  if Copy(Paths, Length(Paths), 1) <> ';' then
    Paths := Paths + ';';
  RegWriteExpandStringValue(HKLM, MachineEnvironment, 'Path', Paths + Entry);
end;

procedure RemoveFromMachinePath(const Entry: string);
var
  Paths: string;
begin
  if RegQueryStringValue(HKLM, MachineEnvironment, 'Path', Paths) and HasPathEntry(Paths, Entry)
  then
    RegWriteExpandStringValue(HKLM, MachineEnvironment, 'Path', WithoutPathEntry(Paths, Entry));
end;
"""
    + """
// AUD-71: the [InstallDelete] entries run only over an earlier install of this program: the
// uninstall entry of this AppId names the folder, or the folder holds the program (5.3.0 and 6.x)
function UninstallKey(): string;
begin
  Result := 'Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\"""
    + "{"
    + APP_ID.upper()
    + "}"
    + """_is1';
end;

function PreviousInstallLocation(): string;
var
  Key: string;
begin
  Key := UninstallKey();
  if not RegQueryStringValue(HKCU, Key, 'InstallLocation', Result) then
    if not RegQueryStringValue(HKLM, Key, 'InstallLocation', Result) then
      Result := '';
end;

// INST-01: an install of this program in the other install mode would stay beside the new one,
// first on the PATH and with a second, equal Start menu entry. The setup does not change or
// remove it: it stops on the Preparing to Install page (exit code 7 for a silent setup, the text
// in the log) before it closes a program or copies a file, and says what to do. An install for
// all users looks at the installs for one user of every account that is signed in (HKU).
function InstallText(const Root: Integer; const Key, Mode: string): string;
var
  Folder, Version: string;
begin
  Result := '';
  if not RegQueryStringValue(Root, Key, 'InstallLocation', Folder) then
    Exit;
  if not RegQueryStringValue(Root, Key, 'DisplayVersion', Version) then
    Version := '(version not known)';
  Result := '"""
    + APP_NAME
    + """ ' + Version + ' is installed ' + Mode + ' in '
    + RemoveBackslash(Folder) + '.';
end;

function OtherInstall(): string;
var
  Users: TArrayOfString;
  I: Integer;
begin
  Result := '';
  if IsAdminInstallMode() then
  begin
    if RegGetSubkeyNames(HKU, '', Users) then
      for I := 0 to GetArrayLength(Users) - 1 do
        if (Result = '') and (Pos('_Classes', Users[I]) = 0) then
          Result := InstallText(HKU, Users[I] + '\\' + UninstallKey(), 'for one user');
    if Result <> '' then
      Result := Result + ' This setup installs for all users. Two installs side by side would'
        + ' keep the old one first on the PATH and in the Start menu. Setup changed nothing.'
        + ' Remove the install for one user first (signed in as that user, in Settings > Apps),'
        + ' then run this setup again.';
  end
  else
  begin
    Result := InstallText(HKLM, UninstallKey(), 'for all users');
    if Result <> '' then
      Result := Result + ' This setup installs for you only. Two installs side by side would'
        + ' show two equal entries in the Start menu. Setup changed nothing. Run this setup'
        + ' for all users (as an administrator) to update that install, or ask your'
        + ' administrator to remove it first.';
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): string;
begin
  Result := OtherInstall();
  if Result <> '' then
    Log('Stopped: ' + Result);
end;

// The answer is taken once, before any file is copied (the [UninstallDelete] check runs later,
// when the folder holds the new program)
var
  EarlierKnown, Earlier: Boolean;

function IsEarlierInstall(): Boolean;
var
  Dir: string;
begin
  if not EarlierKnown then
  begin
    Dir := ExpandConstant('{app}');
    Earlier := ((PreviousInstallLocation() <> '') and SamePath(PreviousInstallLocation(), Dir))
      or FileExists(Dir + '\\"""
    + "harness-design-studio-gui.exe"
    + """')
      or FileExists(Dir + '\\"""
    + "harness-design-studio.exe"
    + """');
    EarlierKnown := True;
  end;
  Result := Earlier;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssInstall then
    IsEarlierInstall();
  if CurStep = ssPostInstall then
  begin
    RemoveFromUserPath(ExpandConstant('{app}\\cli'));
    RemoveFromUserPath(ExpandConstant('{app}'));
    if IsAdminInstallMode() then
    begin
      // 6.37.0 and earlier put it on the PATH of the installing user only (INST-05)
      RemoveFromUserPath(ExpandConstant('{app}\\bin'));
      AddToMachinePath(ExpandConstant('{app}\\bin'));
    end
    else
      AddToUserPath(ExpandConstant('{app}\\bin'));
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
  begin
    RemoveFromUserPath(ExpandConstant('{app}\\bin'));
    if IsAdminInstallMode() then
      RemoveFromMachinePath(ExpandConstant('{app}\\bin'));
  end;
end;
"""
)
# The files and folders of the 5.3.0 installation (a frozen program) that an update removes
ISS_OLD_53 = ("_internal", "cli", "harness-design-studio-gui.exe", "LICENSES",
              "THIRD_PARTY_NOTICES.txt", "README-windows.txt")  # fmt: skip


def setup_info_text(version: str, docs: bool = False) -> str:
    """The Information page of the Windows setup (WALKWIN-06): what is installed and where, and
    how to start it after Finish. INSTALL.txt is the text of the .zip folder: it spoke of "this
    folder" and of unpacking, before any folder was there."""
    text = (
        f"{APP_NAME} {version}\n\n"
        "The setup installs the complete program: Python, the Python packages (wireviz, hds),\n"
        "Qt and Graphviz. It needs nothing else on the computer: no Python, no Graphviz.\n\n"
        "Where: the folder of the next pages. For you only, it is in your user folder\n"
        f"(AppData\\Local\\Programs\\{INSTALL_DIR}); for all users, in Program Files. The setup\n"
        "puts its bin\\ folder on the PATH, so the commands harness-design-studio and hds work\n"
        "in a new terminal.\n\n"
        f"After Finish: start the Workbench from the Start menu: {APP_NAME}. The setup\n"
        "starts nothing itself. In the Workbench, F1 opens the user manual.\n"
    )
    if docs:
        text += "The PDF documents are in the Start menu too: Documentation.\n"
    return (
        text
        + "\nTo update: save your work and close the Workbench, then run the new setup in the\n"
        "same way as the first one (for you only, or for all users). The setup stops when the\n"
        "program is installed in the other way, and changes nothing. The settings, team\n"
        "standards and copies of unsaved work stay.\n"
        "\nLicence: GNU General Public License version 3 only. LICENSE, CREDITS.md and\n"
        "DISCLAIMER.md are in the program folder.\n" + CREDITS_LINES
    )


def inno_script(
    stage: Path, version: str, out_dir: Path, base_name: str, info: Path | None = None
) -> str:
    """The Inno Setup script. `info`: the text of the Information page (`setup_info_text`);
    without it, INSTALL.txt of the folder."""
    # one Start menu entry (not one for the alias): the Workbench program, with its own icon;
    # and with the PDF documents a second one: Documentation, the docs folder
    gui = f"{{app}}\\{freeze.GUI}.exe"
    icons = (
        f'Name: "{{group}}\\{APP_NAME}"; Filename: "{gui}"; '
        f'WorkingDir: "{{userdocs}}"; IconFilename: "{gui}"\n'
    )
    if (stage / DOCS_DIR).is_dir():  # the PDF documents: a shortcut to their folder
        icons += f'Name: "{{group}}\\Documentation"; Filename: "{{app}}\\{DOCS_DIR}"\n'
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
        f"InfoBeforeFile={info or stage / 'INSTALL.txt'}\n"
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
        f"UninstallDisplayIcon={gui}\n"
        f"SetupIconFile={ROOT / 'src' / APP_ICON_ICO}\n"
        "ChangesEnvironment=yes\n"
        "; the Workbench registers no restart: the Preparing page must not promise one (INST-06)\n"
        "RestartApplications=no\n"
        "\n[Messages]\n"
        "; the Finish page says where the program is (WALKWIN-06); the setup starts nothing\n"
        "FinishedLabel=Setup has finished installing [name] on your computer. Start it from the "
        f"Start menu: {APP_NAME}. In the Workbench, F1 opens the user manual.\n"
        "\n[Files]\n"
        f'Source: "{stage}\\*"; DestDir: "{{app}}"; '
        "Flags: ignoreversion recursesubdirs createallsubdirs\n"
        "\n[Icons]\n"
        f"{icons}"
        f'Name: "{{group}}\\Uninstall {APP_NAME}"; Filename: "{{uninstallexe}}"\n'
        "\n[InstallDelete]\n"
        "; an update removes the old program first: no old file stays next to the new ones\n"
        "; (lib\\ is the folder of 6.0 and 6.1, which needed Python on the computer). Only when\n"
        "; the folder holds an earlier install of this program (IsEarlierInstall): a folder that\n"
        "; the user chose, such as C:\\Tools, keeps its own bin\\, lib\\ and docs\\ (AUD-71)\n"
        + "".join(
            f'Type: filesandordirs; Name: "{{app}}\\{name}"; Check: IsEarlierInstall\n'
            for name in ("lib", "bin", "graphviz")
        )
        + "; and the PDF documents: the names change with the version (the release notes)\n"
        f'Type: filesandordirs; Name: "{{app}}\\{DOCS_DIR}"; Check: IsEarlierInstall\n'
        "; an update of 5.3.0 removes the files of that program\n"
        + "".join(
            f'Type: filesandordirs; Name: "{{app}}\\{name}"; Check: IsEarlierInstall\n'
            for name in ISS_OLD_53
        )
        + "\n[UninstallDelete]\n"
        "; the lib\\ folder of a 6.0 or 6.1 install, with the __pycache__ that Python wrote (the\n"
        "; check runs at install time: only over an earlier install of this program)\n"
        'Type: filesandordirs; Name: "{app}\\lib"; Check: IsEarlierInstall\n'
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
    info = work / "setup-info.txt"
    info.write_text(setup_info_text(version, (stage / DOCS_DIR).is_dir()), encoding="utf-8")
    iss.write_text(inno_script(stage, version, dist, base, info), encoding="utf-8")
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


def remove_tree(
    path: Path, tries: int = 20, pause: float = 0.5, sleep: Callable[[float], None] = time.sleep
) -> bool:
    """Remove the folder `path`; False (with a warning) when it stays.

    On Windows a virus scanner may still hold a file that the build has just written (WinError 32
    on `freetype.dll` stopped the package job of 6.11.0 after the setup was built). The removal
    tries again for a few seconds and then leaves the temporary folder instead of failing a
    finished build (R9)."""
    last: OSError | None = None
    for _ in range(tries):
        try:
            shutil.rmtree(path)
            return True
        except FileNotFoundError:
            return True
        except PermissionError as exc:
            last = exc
            sleep(pause)
    print(f"warning: left the temporary folder {path}: {last}", file=sys.stderr)
    return False


@contextlib.contextmanager
def build_folder(prefix: str) -> Iterator[Path]:
    """A temporary work folder that `remove_tree` removes at the end."""
    path = Path(tempfile.mkdtemp(prefix=prefix))
    try:
        yield path
    finally:
        remove_tree(path)


def build(dist: Path, only: set[str], docs: list[Path] | None = None) -> list[Path]:
    problems = pin_problems(read_pins())
    if problems:
        raise SystemExit(
            "The installed Python packages are not the pinned ones (install with\n"
            '  python -m pip install -c packaging/constraints.txt -e ".[dev,gui,freeze]"):\n  '
            + "\n  ".join(problems)
        )
    dist.mkdir(parents=True, exist_ok=True)
    version = project_version()
    windows = sys.platform == "win32"
    made: list[Path] = []
    if "wheel" in only:
        made += build_python(dist)
    with build_folder("hds-build-") as work:
        if only & {"deb", "tar", "iss", "zip"}:
            app = freeze.freeze(work / "freeze", windows)
        if not windows:
            if "tar" in only:
                stage = stage_bundle(app, work / "linux", version, windows=False, docs=docs)
                tar = dist / (release_file(version, "linux-x86_64") + ".tar.gz")
                made.append(make_tar(stage, tar, f"{DIST_NAME}-{version}"))
            if "deb" in only:
                root = stage_deb(app, work / "deb", version, docs)
                deb = build_deb(root, dist / f"{DEB_PACKAGE}_{version}_{DEB_ARCH}.deb")
                made += [deb] if deb else []
        elif only & {"zip", "iss"}:
            stage = stage_bundle(app, work / "windows", version, windows=True, docs=docs)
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


def fake_frozen(folder: Path, windows: bool) -> Path:
    """A small stand-in for the frozen folder of tools/freeze.py (no PyInstaller run)."""
    suffix = ".exe" if windows else ""
    folder.mkdir(parents=True)
    for name in (freeze.APP, *((freeze.GUI,) if windows else ())):
        exe = folder / f"{name}{suffix}"
        exe.write_bytes(b"#!/bin/sh\necho fake\n")
        exe.chmod(0o755)
    res = folder / "_internal" / "hds" / "gui" / "resources"
    res.mkdir(parents=True)
    for icon in (APP_ICON_SVG, APP_ICON_ICO):
        shutil.copyfile(ROOT / "src" / icon, folder / "_internal" / icon)
    (folder / "graphviz" / "bin").mkdir(parents=True)
    (folder / "graphviz" / "bin" / f"dot{suffix}").write_bytes(b"fake")
    (folder / "LICENSES").mkdir()
    (folder / "LICENSES" / "README.txt").write_text("licences", encoding="utf-8")
    for doc in ("LICENSE", "README.md"):
        shutil.copyfile(ROOT / doc, folder / doc)
    return folder


# Small stand-ins for the PDF documents of tools/build_pdfs.py (the self test prints nothing)
FAKE_DOCS = ("HDS-IDX_Documentation-Index.pdf", "HDS-UM_User-Manual.pdf",
             "HDS-RN_Release-Notes-1-2-3.pdf")  # fmt: skip


def fake_docs(folder: Path) -> list[Path]:
    """A folder as tools/build_pdfs.py --out writes it, with small fake PDF files."""
    folder.mkdir(parents=True)
    for name in FAKE_DOCS:
        (folder / name).write_bytes(b"%PDF-1.4\n% " + name.encode("ascii") + b"\n%%EOF\n")
    (folder / "notes.txt").write_text("not a PDF: the packages do not get it", encoding="utf-8")
    return collect_docs(folder)


def docs_problems(work: Path) -> list[str]:
    """collect_docs refuses a folder with no PDF, and two names that are one file on Windows."""
    problems = []
    empty = work / "no-pdf"
    empty.mkdir()
    (empty / "a.txt").write_text("x", encoding="utf-8")
    cases = [empty, work / "not-there"]
    if os.name != "nt":  # the file system of Windows cannot hold the two names
        twice = work / "case"
        twice.mkdir()
        for name in ("HDS-UM_User-Manual.pdf", "HDS-UM_user-manual.pdf"):
            (twice / name).write_bytes(b"%PDF-1.4\n")
        cases.append(twice)
    for folder in cases:
        try:
            collect_docs(folder)
        except SystemExit:
            continue
        problems.append(f"--docs accepts {folder.name}")
    return problems


def touch(folder: Path, when: int) -> None:
    """Give every file and folder below folder (and folder) another time."""
    for p in [*_files(folder), folder]:
        _utime(p, when)


# The user manual inside the program (hds.manual, roadmap R75): Markdown pages and their pictures
# in src/hds/help/, package data of the wheel, the sdist and the frozen folder (collect_data_files).
HELP_DIR = ROOT / "src" / "hds" / "help"
HELP_GLOBS = ("help/*.md", "help/images/*.png")


def help_problems() -> list[str]:
    """The pages of the user manual are in src/hds/help/ (the Quick start first) and the package
    data of pyproject.toml takes each of them, so a package cannot leave the manual out."""
    import tomllib

    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    globs = data["tool"]["setuptools"]["package-data"].get("hds", [])
    problems = [f"pyproject.toml: the package data of hds lacks {g}" for g in HELP_GLOBS]
    problems = [p for p, g in zip(problems, HELP_GLOBS, strict=True) if g not in globs]
    if not (HELP_DIR / "QUICK_START.md").is_file():
        problems.append("src/hds/help/QUICK_START.md is missing: python tools/components.py")
    for path in sorted(p for p in HELP_DIR.rglob("*") if p.is_file()):
        rel = path.relative_to(HELP_DIR.parent).as_posix()
        if not any(PurePosixPath(rel).match(g) for g in HELP_GLOBS):
            problems.append(f"src/hds/{rel} is not package data (only .md pages and .png pictures)")
    return problems


def check_pinned_extras() -> list[str]:
    """The constraints file is valid, and the pins of pyproject.toml (the gui and freeze extras)
    are the versions of the constraints file."""
    import tomllib

    try:
        pins = read_pins()
    except (OSError, ValueError) as exc:
        return [str(exc)]
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    problems = []
    for extra in ("gui", "freeze"):
        for line in project.get("optional-dependencies", {}).get(extra, []):
            req = Requirement(line)
            exact = [s.version for s in req.specifier if s.operator == "=="]
            if not exact:
                problems.append(f"pyproject.toml [{extra}] {req.name} is not pinned with ==")
            elif norm(req.name) not in pins or not _same_version(pins[norm(req.name)], exact[0]):
                problems.append(f"pyproject.toml [{extra}] {req} is not the pin in "
                                f"{CONSTRAINTS.name}")  # fmt: skip
    return problems


def selftest() -> int:
    version = project_version()
    failures: list[str] = []
    print(f"tools/build_installer.py self test ({DIST_NAME} {version})")
    for tool, where in toolchain().items():
        print(f"  {tool:<20} {where or 'not found'}")
    if not importlib.util.find_spec("setuptools"):
        print("  note: a real build needs setuptools (and build or pip) installed")
    if not importlib.util.find_spec("PyInstaller"):
        print("  note: a real build needs PyInstaller (pip install -e .[freeze]) and Graphviz")
    failures += [f"pins: {p}" for p in check_pinned_extras()]
    failures += [f"manual: {p}" for p in help_problems()]
    with tempfile.TemporaryDirectory(prefix="hds-selftest-") as tmp:
        work = Path(tmp)
        docs = fake_docs(work / "docs-pdf")
        if [p.name for p in docs] != sorted(FAKE_DOCS):
            failures.append(f"--docs takes {[p.name for p in docs]}, not the PDF files only")
        failures += docs_problems(work)
        wheel_root = unpack_wheel(fake_wheel(work, version), work / "wheel")
        eps = entry_points(wheel_root)
        scripts = {**eps["console_scripts"], **eps["gui_scripts"]}
        if set(scripts) != set(COMMANDS):
            failures.append(f"the entry points {sorted(scripts)} are not the commands {COMMANDS}")
        # the Windows packages
        frozen_win = fake_frozen(work / "frozen-win", True)
        win = stage_bundle(frozen_win, work / "windows", version, windows=True, docs=docs)
        for name in COMMANDS:
            if not (win / "bin" / f"{name}.cmd").is_file():
                failures.append(f"windows: bin/{name}.cmd is missing")
        for name in FAKE_DOCS:
            got = win / DOCS_DIR / name
            if not got.is_file() or got.read_bytes() != (work / "docs-pdf" / name).read_bytes():
                failures.append(f"windows: {DOCS_DIR}/{name} is not the PDF document")
        if "docs\\ folder" not in (win / "INSTALL.txt").read_text(encoding="utf-8"):
            failures.append("windows: INSTALL.txt does not say where the PDF documents are")
        # no network-capable native file in a package (REQ-OFFLINE-04), and the check works
        failures += [f"network-capable file: {rel}" for rel, _ in freeze.network_files(win)]
        probe = work / "network-probe" / "_internal" / "PySide6"
        probe.mkdir(parents=True)
        for name in ("Qt6Network.dll", "QtNetwork.pyd"):
            (probe / name).write_bytes(b"x")
        if len(freeze.network_files(probe.parent.parent)) != 2:
            failures.append("the package check accepts Qt6Network.dll or QtNetwork.pyd")
        setup_info = work / "setup-info.txt"
        setup_info.write_text(setup_info_text(version, docs=True), encoding="utf-8")
        setup = release_file(version, "windows-x86_64-setup")
        iss = inno_script(win, version, work / "out", setup, setup_info)
        (work / "selftest.iss").write_text(iss, encoding="utf-8")
        if f"InfoBeforeFile={setup_info}" not in iss or "Start menu" not in setup_info.read_text(
            "utf-8"
        ):
            failures.append(".iss: the Information page is not the text of the setup")
        failures += [f".iss: {p}" for p in check_iss(iss)]
        if not check_iss(iss.replace("MinVersion=10.0", "MinVersion=6.1")):
            failures.append(".iss check accepts a wrong MinVersion")
        shortcut = f'Name: "{{group}}\\Documentation"; Filename: "{{app}}\\{DOCS_DIR}"'
        if shortcut not in iss.split("[Icons]", 1)[1].split("\n[", 1)[0]:
            failures.append(".iss: no Start menu shortcut Documentation to the PDF documents")
        if f'Name: "{{app}}\\{DOCS_DIR}"' not in iss.split("[InstallDelete]", 1)[1]:
            failures.append(".iss: an update keeps the PDF documents of the old version")
        bare = stage_bundle(frozen_win, work / "windows-no-docs", version, windows=True)
        if (bare / DOCS_DIR).exists() or "Documentation" in inno_script(bare, version, work, "s"):
            failures.append("windows: a build without --docs has a docs folder or shortcut")
        out = work / "out"
        out.mkdir()
        made = []
        # the Linux packages hold links: they are built (and checked) on Linux only
        if os.name != "nt":
            # the Debian package
            app = fake_frozen(work / "frozen-linux", False)
            root = stage_deb(app, work / "deb", version, docs)
            deb_docs = [f"{DEB_DOC_DIR.lstrip('/')}/{name}" for name in FAKE_DOCS]
            for rel in (f"usr/share/applications/{DEB_PACKAGE}.desktop",
                        f"usr/share/icons/hicolor/scalable/apps/{DEB_PACKAGE}.svg",
                        f"opt/{DEB_PACKAGE}/{freeze.APP}", f"opt/{DEB_PACKAGE}/LICENSES/README.txt",
                        f"opt/{DEB_PACKAGE}/graphviz/bin/dot",
                        f"{DEB_DOC_DIR.lstrip('/')}/copyright", *deb_docs):  # fmt: skip
                if not (root / rel).is_file():
                    failures.append(f".deb: {rel} is missing")
            if (root / INSTALL_DIR_LINUX.lstrip("/") / DOCS_DIR).exists():
                failures.append(f".deb: the PDF documents belong in {DEB_DOC_DIR} only")
            target = f"{INSTALL_DIR_LINUX}/{freeze.APP}"
            for name in COMMANDS:
                link = root / "usr" / "bin" / name
                if not link.is_symlink() or os.readlink(link) != target:
                    failures.append(f".deb: /usr/bin/{name} is not a link to the program")
            if list((root / "DEBIAN").glob("p*")):
                failures.append(".deb: no maintainer scripts are needed")
            control = (root / "DEBIAN" / "control").read_text(encoding="utf-8")
            failures += [f"control: {p}" for p in check_control(control)]
            if not check_control(control.replace("Package: ", "Package: Bad_Name ")):
                failures.append("control check accepts a bad package name")
            if not check_control(control.replace("Depends: ", "Depends: python3, ")):
                failures.append("control check accepts a dependency on python3")
            if shutil.which("dpkg-deb"):
                deb = build_deb(root, work / "selftest.deb")
                info = subprocess.run(["dpkg-deb", "--field", str(deb), "Package", "Version"],
                                      capture_output=True, text=True, check=False)  # fmt: skip
                want = (f"Package: {DEB_PACKAGE}", f"Version: {deb_version(version)}")
                if not all(w in info.stdout for w in want):
                    failures.append(f"dpkg-deb --field: {info.stdout} {info.stderr}")
                listing = subprocess.run(
                    ["dpkg-deb", "--contents", str(deb)], capture_output=True, text=True,
                    check=False,
                ).stdout  # fmt: skip
                for rel in deb_docs:
                    if f" ./{rel}\n" not in listing:
                        failures.append(f".deb: dpkg-deb --contents does not list /{rel}")
                # reproducible: a second .deb from files with other times (older than the fixed
                # time: dpkg-deb only lowers newer times to SOURCE_DATE_EPOCH)
                touch(app, _epoch() - 86400)
                touch(work / "docs-pdf", _epoch() - 86400)
                again = build_deb(stage_deb(app, work / "deb2", version, docs), work / "again.deb")
                if again is None or deb is None or again.read_bytes() != deb.read_bytes():
                    failures.append(".deb is not reproducible")
            # the portable archives, reproducible, and SHA256SUMS
            linux = stage_bundle(app, work / "linux", version, windows=False, docs=docs)
            a = make_tar(linux, out / "a.tar.gz", "x")
            b = make_tar(linux, work / "b.tar.gz", "x")
            if a.read_bytes() != b.read_bytes():
                failures.append(".tar.gz is not reproducible")
            with tarfile.open(a) as tf:
                names = tf.getnames()
                for member in (f"x/{freeze.APP}", "x/install.sh", "x/uninstall.sh"):
                    if member not in names or not tf.getmember(member).mode & 0o111:
                        failures.append(f".tar.gz: {member} missing or not executable")
                tar_link = "x/bin/harness-design-studio"
                if tar_link not in names or not tf.getmember(tar_link).issym():
                    failures.append(".tar.gz: bin/harness-design-studio is not a link")
                for name in FAKE_DOCS:
                    doc = f"x/{DOCS_DIR}/{name}"
                    if doc not in names or tf.getmember(doc).mode != 0o644:
                        failures.append(f".tar.gz: {doc} is missing or not mode 644")
            made.append(a)
        z = make_zip(win, out / "a.zip", "x")
        if make_zip(win, work / "b.zip", "x").read_bytes() != z.read_bytes():
            failures.append(".zip is not reproducible")
        with zipfile.ZipFile(z) as zf:
            want_zip = {f"x/{freeze.APP}.exe", f"x/{freeze.GUI}.exe",
                        "x/bin/harness-design-studio.cmd", "x/bin/wireviz.cmd"}  # fmt: skip
            if not want_zip <= set(zf.namelist()):
                failures.append(".zip: programs or commands missing")
            if not {f"x/{DOCS_DIR}/{name}" for name in FAKE_DOCS} <= set(zf.namelist()):
                failures.append(f".zip: the PDF documents are not in {DOCS_DIR}/")
        sums = write_sums([*made, z], out / "SHA256SUMS")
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
    ap.add_argument("--docs", type=Path, metavar="DIR",
                    help="folder of the PDF documents (tools/build_pdfs.py --out DIR) for the "
                         "installer packages; the build stops when it holds no PDF")  # fmt: skip
    ap.add_argument("--selftest", action="store_true", help="check the tool chain only")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    docs = collect_docs(args.docs) if args.docs else None
    if docs:
        print(f"PDF documents for the installer packages: {', '.join(p.name for p in docs)}")
    else:
        print("no --docs: the installer packages hold no PDF document")
    try:
        made = build(args.dist, {s.strip() for s in args.only.split(",") if s.strip()}, docs)
    except subprocess.CalledProcessError as exc:
        print(f"build failed: {exc}", file=sys.stderr)
        return 1
    for p in made:
        print(f"wrote {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
