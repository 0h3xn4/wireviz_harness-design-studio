# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Freeze Harness Design Studio into one folder that needs nothing else on the computer: Python,
the Python packages (wireviz, hds and their dependencies), Qt (PySide6) and Graphviz `dot`.
The .deb, the Linux .tar.gz, the Windows setup and the Windows .zip all hold this folder.

The folder (PyInstaller, one folder, as the 5.3.0 packages):
  harness-design-studio[.exe]       the program (command line; Linux: also the Workbench)
  harness-design-studio-gui.exe     Windows only: the Workbench, without a console window
  _internal/                        Python, the packages and Qt
  graphviz/                         Graphviz `dot` with its plug-ins and libraries
  LICENSE, README.md, LICENSES/     the licence of this program and of each bundled part
  CREDITS.md, DISCLAIMER.md         the authors of each part; what the program does not promise

The start script (packaging/frozen_entry.py) selects the command by the name it is started with,
puts graphviz/bin first on the PATH and gives the graphviz package the full path of the bundled
`dot`. Graphviz comes from the build computer, in the version that packaging/graphviz.txt pins for
the platform (the build stops on another one): on Linux the Ubuntu package `graphviz` (the `dot`
program, the plug-ins core, dot_layout, neato_layout and pango, and each library they load except
the C library, the C++ run time and the graphics drivers, which every Ubuntu has), on Windows the
same plug-ins of the Graphviz installation with `dot.exe` and the DLLs that they load (read from
their import tables), each with its licence text (WINDOWS_GV_LICENCES).

On Linux the C++ run time (libstdc++, libgcc_s) and GTK 3 are left out of _internal too
(LINUX_DROPPED): the computer has the C++ run time (the .deb depends on it), and a bundled older
copy next to newer graphics drivers can stop Mesa from loading.

LICENSES/components.json lists the native parts of the folder (Python, Graphviz, and on Linux the
Ubuntu package and version of each bundled library) for the SBOM (tools/gen_sbom.py --package).

The folder holds no network-capable native file (REQ-OFFLINE-04): Qt Network with its TLS,
network-status, VNC and TUIO plug-ins, Python's `ssl`, OpenSSL libssl and Kerberos are left out
(NETWORK_EXCLUDES, REFUSED_FILES, each with its reason), and the build stops when one is still
there. KEPT_FILES names the files that can use a network but that the program needs, with the
evidence.

Needs PyInstaller (a build tool only). Downloads nothing.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pins import graphviz_problem  # noqa: E402  (tools/pins.py)

ROOT = Path(__file__).resolve().parents[1]
APP = "harness-design-studio"
GUI = f"{APP}-gui"
ALIASES = {"hds": APP, "hds-gui": GUI, "wireviz": "wireviz", GUI: GUI}  # name -> command
ENTRY = ROOT / "packaging" / "frozen_entry.py"
LICENCE_TEXTS = ROOT / "packaging" / "licences"
ICON_ICO = ROOT / "src" / "hds" / "gui" / "resources" / "harness-design-studio.ico"

# Graphviz plug-ins in the Linux bundle: the layouts WireViz uses (dot; neato for `dot -K`), the
# core output formats (svg, dot) and cairo/pango (png)
LINUX_GV_PLUGINS = ("core", "dot_layout", "neato_layout", "pango")
# The same plug-ins in the Windows bundle (gvplugin_<name>.dll): dot.exe, these and the DLLs that
# they load. The other programs and plug-ins of Graphviz (gvpr, gd, gdiplus, webp, Tcl, ...) are
# left out (AUD-46).
WINDOWS_GV_PLUGINS = LINUX_GV_PLUGINS
# The licence of each program and DLL of the Windows Graphviz bundle (AUD-46): (pattern on the
# file name in lower case, part, SPDX licence, licence texts). The texts are in
# packaging/licences/windows/ (EPL-1.0.txt one folder up, in LICENSES/) and go to
# LICENSES/graphviz-windows/. The build stops when a bundled file matches no entry.
WINDOWS_GV_LICENCES: tuple[tuple[str, str, str, tuple[str, ...]], ...] = (
    (r"dot\.exe|(cdt|cgraph|gvc|pathplan|xdot|gvplugin_[a-z_]+)\.dll",
     "Graphviz", "EPL-1.0", ("../EPL-1.0.txt",)),
    (r"gts\.dll", "GTS", "LGPL-2.0-or-later", ("gts.txt", "LGPL-2.0.txt")),
    (r"cairo-2\.dll", "cairo", "LGPL-2.1-only OR MPL-1.1",
     ("cairo.txt", "LGPL-2.1.txt", "MPL-1.1.txt")),
    (r"pixman-1-0\.dll", "pixman", "MIT", ("pixman.txt",)),
    (r"pango(cairo|ft2|win32)?-1\.0-0\.dll", "Pango", "LGPL-2.0-or-later",
     ("pango.txt", "LGPL-2.0.txt")),
    (r"(glib|gobject|gmodule|gio)-2\.0-0\.dll", "GLib", "LGPL-2.1-or-later",
     ("glib.txt", "LGPL-2.1.txt")),
    (r"ffi-\d+\.dll", "libffi", "MIT", ("libffi.txt",)),
    (r"intl-\d+\.dll", "gettext (libintl)", "LGPL-2.1-or-later", ("gettext.txt", "LGPL-2.1.txt")),
    (r"iconv-\d+\.dll", "GNU libiconv", "LGPL-2.1-or-later", ("libiconv.txt", "LGPL-2.1.txt")),
    (r"pcre2-8\.dll", "PCRE2", "BSD-3-Clause WITH PCRE2-exception", ("pcre2.txt",)),
    (r"harfbuzz\.dll", "HarfBuzz", "MIT", ("harfbuzz.txt",)),
    (r"fribidi-0\.dll", "GNU FriBidi", "LGPL-2.1-or-later", ("fribidi.txt", "LGPL-2.1.txt")),
    (r"freetype\.dll", "FreeType", "FTL OR GPL-2.0-or-later", ("freetype.txt", "GPL-2.0.txt")),
    (r"fontconfig-1\.dll", "Fontconfig", "HPND-sell-variant", ("fontconfig.txt",)),
    (r"libexpat\.dll", "Expat", "MIT", ("expat.txt",)),
    (r"libpng16\.dll", "libpng", "libpng-2.0", ("libpng.txt",)),
    (r"zlib1\.dll", "zlib", "Zlib", ("zlib.txt",)),
    (r"bz2\.dll", "bzip2", "bzip2-1.0.6", ("bzip2.txt",)),
    (r"brotli(common|dec|enc)\.dll", "Brotli", "MIT", ("brotli.txt",)),
    (r"(vcruntime140(_1)?|msvcp140(_[a-z0-9_]+)?|concrt140)\.dll",
     "Microsoft Visual C++ run time", "LicenseRef-MSVC-Redistributable", ("msvc-runtime.txt",)),
)  # fmt: skip
# Libraries that every Ubuntu 24.04 has and that must come from the computer: the C library, the
# C++ run time, and the graphics drivers and display protocol libraries that match its hardware.
# The .deb depends on their packages (DEB_DEPENDS).
SYSTEM_LIB = re.compile(
    r"^(ld-linux.*|lib(c|m|dl|pthread|rt|util|resolv|nsl|anl|mvec|BrokenLocale|thread_db)\.so.*"
    r"|libstdc\+\+\.so.*|libgcc_s\.so.*"
    r"|libE?(Open)?GLX?(ESv1_CM|ESv2)?(dispatch)?\.so.*|libdrm\.so.*"
    r"|libxcb\.so.*|libwayland-(client|cursor|egl|server)\.so.*)$"
)
DEB_DEPENDS = ["libc6 (>= 2.39)", "libstdc++6", "libgcc-s1", "libgl1", "libegl1", "libxcb1"]
# Linux libraries that PyInstaller collects into _internal but that the package must not hold
# (AUD-70): the C++ run time, which comes from the computer (see SYSTEM_LIB; a bundled older copy
# makes newer Mesa drivers fail to load), and GTK 3 with the libraries that only it loads (the
# accessibility bridge, gdk-pixbuf, epoxy and the X extensions of GDK). Only the GTK theme plug-in
# of Qt loads GTK, and it is left out (QT_PLUGIN_EXCLUDES). The build stops when a file left in the
# folder still needs one of the GTK libraries (check_dropped_libraries).
LINUX_CXX_RUNTIME = r"libstdc\+\+|libgcc_s"
LINUX_GTK = (
    r"libgtk-3|libgdk-3|libatk-1\.0|libatk-bridge-2\.0|libatspi|libgdk_pixbuf-2\.0|libepoxy"
    r"|libcairo-gobject|libXcomposite|libXcursor|libXdamage|libXinerama|libXrandr|libXi|libXfixes"
)
LINUX_DROPPED = re.compile(rf"^({LINUX_CXX_RUNTIME}|{LINUX_GTK})\.so")
# Qt plug-ins that would load a second toolkit (GTK) from the bundle next to the one of the
# computer; Qt uses its own dialogs (or the desktop portal) without them
QT_PLUGIN_EXCLUDES = ("platformthemes/libqgtk3",)
# Qt data files that PySide6's PyInstaller hook collects but that hds never uses: the translations
# of Qt's own texts (qttranslations, *.qm). Qt reads them only through a QTranslator, and hds
# installs none (its texts are English). Left out, so the source archives need no qttranslations.
QT_DATA_EXCLUDES = ("PySide6/Qt/translations/", "PySide6/translations/")  # Linux, Windows
# The top-level Python modules of the frozen program, one per line, written by the spec beside
# itself; check_python_closure() maps them to their distributions.
PYTHON_MODULES = "python-modules.txt"

# ---- no network-capable native files (REQ-OFFLINE-04) --------------------------------------------
# The program works offline (rule 6). The package must not hold a native file whose purpose is the
# network. PyInstaller does not collect these Python modules (each importer of `ssl` in the
# standard library guards the import with `try`, so nothing else breaks):
NETWORK_EXCLUDES = (
    "ssl", "_ssl", "PySide6.QtNetwork", "PySide6.QtNetworkAuth", "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick", "PySide6.QtWebSockets",
    "PySide6.QtWebChannel", "PySide6.QtWebView", "PySide6.QtHttpServer",
    "PySide6.QtRemoteObjects", "PySide6.QtMqtt", "PySide6.QtCoap",
)  # fmt: skip
# The native files that the build refuses: (pattern on the path in the folder, reason). The
# pattern is searched in the path with "/" and in lower case. The spec drops them from the
# PyInstaller output, and check_no_network_files() stops the build when one is still there.
REFUSED_FILES: tuple[tuple[str, str], ...] = (
    (r"(^|/)(lib)?qt6network[^/]*\.(so[.\d]*|dll)$",
     "Qt Network: TCP, UDP, HTTP, DNS and TLS of Qt. hds uses none of it."),
    (r"(^|/)qtnetwork(auth)?[^/]*\.(so|pyd)$",
     "PySide6.QtNetwork, the Python module of Qt Network."),
    (r"(^|/)(lib)?qt6?(webengine|websockets|webchannel|webview|httpserver|remoteobjects|mqtt"
     r"|coap)[^/]*\.(so[.\d]*|dll|pyd)$",
     "Qt web, web socket, HTTP server and remote object modules: they open network connections."),
    (r"(^|/)plugins/tls/", "The TLS back ends of Qt Network (OpenSSL, certificates only)."),
    (r"(^|/)plugins/networkinformation/",
     "The network status back ends of Qt Network (NetworkManager, connman, GLib)."),
    (r"(^|/)plugins/platforms/(lib)?qvnc[^/]*$",
     "The VNC platform plug-in of Qt: it opens a TCP server for a remote screen."),
    (r"(^|/)plugins/generic/(lib)?qtuiotouchplugin[^/]*$",
     "The TUIO touch plug-in of Qt: it reads touch input from UDP packets."),
    (r"(^|/)_ssl[^/]*\.(so|pyd)$", "The TLS module of Python (`ssl`). hds uses no TLS."),
    (r"(^|/)lib(ssl)(-[\d_]+)?(-x64)?\.(so[.\d]*|dll)$",
     "OpenSSL libssl, the TLS protocol library. Only Qt Network and `ssl` load it."),
    (r"(^|/)lib(gssapi_krb5|krb5|k5crypto|krb5support)\.so[.\d]*$",
     "Kerberos, the network authentication of Qt Network. Nothing else loads it."),
    (r"(^|/)lib(curl|nghttp2|nghttp3|ngtcp2|ssh|ssh2|psl|ldap|lber)[-.\d]*\.(so[.\d]*|dll)$",
     "Network client libraries (HTTP, SSH, LDAP). hds and Graphviz use none of them."),
)  # fmt: skip
# Native files that can use the network but that the program needs, with the evidence. The
# run-time audit (tools/offline_audit.py: audit hook, strace, firewall) watches them.
KEPT_FILES: tuple[tuple[str, str], ...] = (
    (r"(^|/)_socket[^/]*\.(so|pyd)$",
     "Python `socket`: the standard library loads it on import (importlib.metadata loads "
     "email.utils, which imports socket; platform.system() loads it on Windows). Without it "
     "Python cannot start hds (tests/test_offline.py::"
     "test_importing_hds_loads_no_network_module)."),
    (r"(^|/)lib(crypto)(-[\d_]+)?(-x64)?\.(so[.\d]*|dll)$",
     "OpenSSL libcrypto: the hash functions of `hashlib` (_hashlib), for the SHA-256 of hds. "
     "It holds no network code."),
    (r"(^|/)(lib)?qt6dbus[^/]*\.(so[.\d]*|dll)$|(^|/)libdbus-1\.so[.\d]*$",
     "D-Bus: local messages to the desktop session (a local socket), for the Linux platform "
     "plug-in of Qt. It cannot reach another computer."),
    (r"(^|/)libgio-2\.0\.so[.\d]*$",
     "GLib GIO, the file and stream library of pango and gdk-pixbuf (drawing of text and "
     "images). hds starts none of its network functions."),
)  # fmt: skip


def _refused_pattern() -> str:
    return "|".join(f"(?:{p})" for p, _ in REFUSED_FILES)


def refused_reason(path: str) -> str | None:
    """The reason why the build refuses the file `path` (relative, any separator), else None."""
    rel = path.replace("\\", "/").lower()
    for pattern, reason in REFUSED_FILES:
        if re.search(pattern, rel):
            return reason
    return None


def network_files(app: Path) -> list[tuple[str, str]]:
    """(path in the folder, reason) of each network-capable native file in the frozen folder."""
    found = []
    for p in sorted(app.rglob("*")):
        if p.is_file() or p.is_symlink():
            rel = p.relative_to(app).as_posix()
            reason = refused_reason(rel)
            if reason:
                found.append((rel, reason))
    return found


def check_no_network_files(app: Path) -> None:
    """Stop the build when the frozen folder holds a network-capable native file."""
    found = network_files(app)
    if found:
        raise SystemExit(
            "The package must not hold network-capable files (REQ-OFFLINE-04; tools/freeze.py "
            "REFUSED_FILES):\n  " + "\n  ".join(f"{rel}: {why}" for rel, why in found)
        )


# INST-06: the Windows programs carry a version resource. Windows and the Restart Manager of the
# setup name a program by its FileDescription ("Harness Design Studio", not the file name
# harness-design-studio-gui), and Properties > Details shows the version. No signature (never).
PRODUCT = "Harness Design Studio"
DESCRIPTIONS = {GUI: PRODUCT, APP: f"{PRODUCT} (command line)"}


def project_version() -> str:
    """__version__ of src/hds/__init__.py, the only version file."""
    text = (ROOT / "src" / "hds" / "__init__.py").read_text(encoding="utf-8")
    m = re.search(r'^__version__\s*=\s*"([^"]+)"', text, re.M)
    if not m:
        raise SystemExit("no __version__ in src/hds/__init__.py")
    return m.group(1)


def version_numbers(version: str) -> tuple[int, int, int, int]:
    """The four numbers of a Windows file version: 6.38.0 is (6, 38, 0, 0) and the pre-release
    6.38.0rc1 is (6, 38, 0, 0) too (its text keeps rc1)."""
    m = re.match(r"(\d+)\.(\d+)(?:\.(\d+))?", version)
    if not m:
        raise SystemExit(f"the version {version!r} has no numbers")
    major, minor, patch = (int(g or 0) for g in m.groups())
    return major, minor, patch, 0


def version_info_text(version: str, program: str) -> str:
    """The PyInstaller version file (VSVersionInfo) of `program` (APP or GUI)."""
    nums = version_numbers(version)
    strings = [
        ("CompanyName", PRODUCT),
        ("FileDescription", DESCRIPTIONS[program]),
        ("FileVersion", version),
        ("InternalName", program),
        ("LegalCopyright", "GNU General Public License version 3 only"),
        ("OriginalFilename", f"{program}.exe"),
        ("ProductName", PRODUCT),
        ("ProductVersion", version),
    ]
    table = ",\n".join(f"        StringStruct({k!r}, {v!r})" for k, v in strings)
    return (
        "# generated by tools/freeze.py\n"
        "VSVersionInfo(\n"
        f"  ffi=FixedFileInfo(filevers={nums!r}, prodvers={nums!r}, mask=0x3f, flags=0x0,\n"
        "                    OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),\n"
        "  kids=[\n"
        "    StringFileInfo([StringTable('040904B0', [\n"
        f"{table}\n"
        "    ])]),\n"
        "    VarFileInfo([VarStruct('Translation', [1033, 1200])]),\n"
        "  ],\n"
        ")\n"
    )


# Python UTF-8 mode for the frozen programs (WALKWIN-01): text written to a file or a pipe is
# UTF-8, as on Linux and in every CI job (PYTHONUTF8=1, which a frozen program ignores). Without
# it a Windows console redirected to a file uses code page 1252, and a `↔` ended the command with
# exit 1. A PyInstaller run-time option of the EXE.
UTF8_MODE = [("X utf8_mode=1", None, "OPTION")]


def spec_text(windows: bool, versions: dict[str, Path] | None = None) -> str:
    """The PyInstaller spec: one Analysis, one program (Linux) or two (Windows: console and
    window), one folder. `versions`: the version file of each Windows program (INST-06)."""
    versions = versions or {}

    def version_arg(program: str) -> str:
        return f", version={str(versions[program])!r}" if windows and program in versions else ""

    gui_exe = (
        f"gui = EXE(pyz, a.scripts, {UTF8_MODE!r}, exclude_binaries=True, name={GUI!r}, "
        "console=False,\n"
        f"          icon={str(ICON_ICO)!r}, strip=False, upx=False{version_arg(GUI)})\n"
        if windows
        else ""
    )
    icon = f", icon={str(ICON_ICO)!r}{version_arg(APP)}" if windows else ""
    return (
        "# generated by tools/freeze.py\n"
        "from PyInstaller.utils.hooks import collect_data_files, collect_submodules\n"
        'hidden = collect_submodules("hds") + collect_submodules("wireviz") + ["PySide6.QtSvg"]\n'
        # no .gitignore of src/wireviz in the package (lintian package-contains-vcs-control-file)
        'datas = collect_data_files("hds") + collect_data_files("wireviz", '
        'excludes=["**/.gitignore"])\n'
        "import re\n"
        f"refused = re.compile({_refused_pattern()!r})\n"
        f"a = Analysis([{str(ENTRY)!r}], hiddenimports=hidden, datas=datas,\n"
        f"             excludes={['tkinter', 'pytest', 'PyInstaller', *NETWORK_EXCLUDES]!r})\n"
        f"a.binaries = [b for b in a.binaries if not any(x in b[0].replace('\\\\', '/') "
        f"for x in {QT_PLUGIN_EXCLUDES!r})\n"
        "              and not refused.search(b[0].replace('\\\\', '/').lower())]\n"
        + (
            ""
            if windows
            else f"dropped = re.compile({LINUX_DROPPED.pattern!r})\n"
            "a.binaries = [b for b in a.binaries if not dropped.match(b[0].split('/')[-1])]\n"
        )
        + "a.datas = [d for d in a.datas\n"
        "           if not refused.search(d[0].replace('\\\\', '/').lower())\n"
        f"           and not any(x in d[0].replace('\\\\', '/') for x in {QT_DATA_EXCLUDES!r})]\n"
        "import os\n"
        f"with open(os.path.join(SPECPATH, {PYTHON_MODULES!r}), 'w', encoding='utf-8') as f:\n"
        "    f.write('\\n'.join(sorted({n.split('.')[0] for n, *_ in a.pure})) + '\\n')\n"
        "pyz = PYZ(a.pure)\n"
        f"cli = EXE(pyz, a.scripts, {UTF8_MODE!r}, exclude_binaries=True, name={APP!r}, "
        "console=True,\n"
        f"          strip=False, upx=False{icon})\n"
        + gui_exe
        + f"coll = COLLECT(cli, {'gui, ' if windows else ''}a.binaries, a.datas, strip=False, "
        f"upx=False, name={APP!r})\n"
    )


def run_pyinstaller(work: Path, windows: bool) -> Path:
    work.mkdir(parents=True, exist_ok=True)
    versions: dict[str, Path] = {}
    if windows:
        version = project_version()
        for program in (APP, GUI):
            versions[program] = work / f"{program}.version.txt"
            versions[program].write_text(version_info_text(version, program), encoding="utf-8")
    spec = work / f"{APP}.spec"
    spec.write_text(spec_text(windows, versions), encoding="utf-8")
    subprocess.run(
        [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--log-level", "WARN",
         "--distpath", str(work / "dist"), "--workpath", str(work / "build"), str(spec)],
        check=True,
    )  # fmt: skip
    return work / "dist" / APP


def python_distributions(modules: list[str]) -> dict[str, list[str]]:
    """The installed distributions (normalised names) that the given top-level modules come from,
    each with its modules. A module of no distribution (the standard library) is left out."""
    from importlib import metadata

    from runtime_deps import norm

    owners = metadata.packages_distributions()
    out: dict[str, list[str]] = {}
    for module in modules:
        for dist in owners.get(module, []):
            out.setdefault(norm(dist), []).append(module)
    return out


def undeclared_distributions(modules: list[str]) -> dict[str, list[str]]:
    """The distributions in the frozen program that the runtime closure (and so the licence
    texts, the SBOM, SOURCES.txt and CREDITS.md) does not name."""
    from runtime_deps import runtime_closure

    known = set(runtime_closure().dists)
    return {d: m for d, m in python_distributions(modules).items() if d not in known}


def check_python_closure(work: Path) -> None:
    """Stop the build when the frozen program holds a Python distribution without its licence
    text and source entry (runtime_deps.IMPORTED_UNDECLARED names the known ones)."""
    modules = (work / PYTHON_MODULES).read_text(encoding="utf-8").split()
    extra = undeclared_distributions(modules)
    if extra:
        names = "; ".join(f"{d} ({', '.join(m)})" for d, m in sorted(extra.items()))
        raise SystemExit(
            f"::error::The frozen program holds Python distributions with no licence text, SBOM "
            f"entry or SOURCES.txt line: {names}. Add each to IMPORTED_UNDECLARED in "
            "tools/runtime_deps.py and to CREDITS.md, or keep it out of the freeze."
        )


# ---- Graphviz -----------------------------------------------------------------------------------
def _ldd(paths: list[Path]) -> dict[str, Path]:
    """The shared libraries that the given programs and libraries load (name -> path)."""
    found: dict[str, Path] = {}
    for p in paths:
        out = subprocess.run(["ldd", str(p)], capture_output=True, text=True, check=True).stdout
        for line in out.splitlines():
            m = re.match(r"\s*(\S+) => (/\S+)", line)
            if m:
                found.setdefault(m.group(1), Path(m.group(2)))
    return found


GV_WRAPPER = """#!/bin/sh
# Graphviz dot of Harness Design Studio, with its own plug-ins and libraries
# only shell built-ins: this works with any PATH
case "$0" in */*) HERE="${0%/*}" ;; *) HERE=. ;; esac
LD_LIBRARY_PATH="$HERE/../lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" \\
GVBINDIR="$HERE/../lib/graphviz" exec "$HERE/../libexec/dot" "$@"
"""


def bundle_graphviz_linux(app: Path) -> Path:
    dot = shutil.which("dot")
    if not dot:
        raise SystemExit(
            "Graphviz is not installed on the build computer (sudo apt install graphviz)"
        )
    dot_path = Path(dot).resolve()
    gvc = _ldd([dot_path]).get("libgvc.so.6")
    if gvc is None:
        raise SystemExit(f"{dot_path} does not load libgvc.so.6")
    plugin_dir = gvc.resolve().parent / "graphviz"
    gv = app / "graphviz"
    (gv / "libexec").mkdir(parents=True)
    (gv / "bin").mkdir()
    (gv / "lib" / "graphviz").mkdir(parents=True)
    shutil.copy2(dot_path, gv / "libexec" / "dot")
    plugins = []
    for name in LINUX_GV_PLUGINS:
        src = plugin_dir / f"libgvplugin_{name}.so.6"
        if not src.exists():
            raise SystemExit(f"the Graphviz plug-in {src} is missing")
        shutil.copy2(src.resolve(), gv / "lib" / "graphviz" / src.name)
        plugins.append(src)
    for name, path in sorted(_ldd([dot_path, *plugins]).items()):
        if not SYSTEM_LIB.match(name):
            shutil.copy2(path.resolve(), gv / "lib" / name)
    wrapper = gv / "bin" / "dot"
    wrapper.write_text(GV_WRAPPER, encoding="utf-8", newline="\n")
    wrapper.chmod(0o755)
    check_graphviz_version(wrapper, "linux")
    # the plug-in list (config6a) of this bundle
    subprocess.run([str(wrapper), "-c"], check=True)
    _check_dot(wrapper)
    return gv


def pe_imports(path: Path) -> list[str]:
    """The DLL names (lower case) in the import and delay-import tables of a Windows program or
    DLL. pefile comes with PyInstaller (a build tool only)."""
    import pefile

    pe = pefile.PE(str(path), fast_load=True)
    try:
        pe.parse_data_directories(
            directories=[
                pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"],
                pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT"],
            ]
        )
        names = [
            entry.dll.decode("ascii", "replace").lower()
            for table in ("DIRECTORY_ENTRY_IMPORT", "DIRECTORY_ENTRY_DELAY_IMPORT")
            for entry in getattr(pe, table, [])
        ]
    finally:
        pe.close()
    return names


def dll_closure(
    folder: Path, roots: list[str], imports: Callable[[Path], list[str]] = pe_imports
) -> list[str]:
    """The roots and every DLL of `folder` that they load, directly or through another one (the
    names as in the folder, sorted). A DLL that is not in the folder comes from Windows."""
    have = {p.name.lower(): p.name for p in folder.iterdir() if p.is_file()}
    todo = [r.lower() for r in roots]
    seen: set[str] = set()
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        if name not in have:
            raise SystemExit(f"{folder / name} is missing")
        seen.add(name)
        todo += [dll for dll in imports(folder / have[name]) if dll in have and dll not in seen]
    return sorted((have[n] for n in seen), key=str.lower)


def windows_licence(name: str) -> tuple[str, str, tuple[str, ...]] | None:
    """(part, SPDX licence, licence texts) of a file of the Windows Graphviz bundle."""
    for pattern, part, spdx, texts in WINDOWS_GV_LICENCES:
        if re.fullmatch(pattern, name.lower()):
            return part, spdx, texts
    return None


def bundle_graphviz_windows(app: Path) -> Path:
    dot = shutil.which("dot")
    if not dot:
        raise SystemExit("Graphviz is not installed on the build computer (its bin on the PATH)")
    src = Path(dot).resolve().parent
    roots = ["dot.exe", *(f"gvplugin_{name}.dll" for name in WINDOWS_GV_PLUGINS)]
    names = dll_closure(src, roots)
    unknown = [n for n in names if windows_licence(n) is None]
    if unknown:
        raise SystemExit(
            "These files of the Windows Graphviz have no licence entry (tools/freeze.py "
            "WINDOWS_GV_LICENCES): " + ", ".join(unknown)
        )
    gv = app / "graphviz"
    (gv / "bin").mkdir(parents=True)
    for name in names:
        shutil.copy2(src / name, gv / "bin" / name)
    dot_exe = gv / "bin" / "dot.exe"
    check_graphviz_version(dot_exe, "windows")
    # the plug-in list (config<N>) of the plug-ins that this bundle holds
    subprocess.run([str(dot_exe), "-c"], check=True)
    _check_dot(dot_exe)
    return gv


def dot_version(dot: Path) -> str:
    """The Graphviz version that `dot -V` prints, for example 2.43.0."""
    done = subprocess.run([str(dot), "-V"], capture_output=True, text=True, check=False)
    m = re.search(r"graphviz version (\S+)", done.stderr + done.stdout)
    if not m:
        raise SystemExit(f"{dot} -V gave no version: {(done.stderr + done.stdout).strip()!r}")
    return m.group(1)


def check_graphviz_version(dot: Path, platform: str) -> None:
    """Stop the build when the Graphviz is not the version that packaging/graphviz.txt pins."""
    problem = graphviz_problem(platform, dot_version(dot))
    if problem:
        raise SystemExit(problem)


def _check_dot(dot: Path) -> None:
    """The bundled dot draws SVG and PNG with only its own files (an empty PATH)."""
    env = {k: v for k, v in os.environ.items() if k not in ("GVBINDIR", "LD_LIBRARY_PATH")}
    env["PATH"] = os.path.dirname(dot)
    for fmt in ("svg", "png"):
        done = subprocess.run([str(dot), f"-T{fmt}"], input=b"digraph { a -> b }",
                              capture_output=True, env=env, check=False)  # fmt: skip
        if done.returncode != 0 or not done.stdout:
            raise SystemExit(f"the bundled dot cannot draw {fmt}: {done.stderr.decode()[-400:]}")


# ---- licences -----------------------------------------------------------------------------------
def _debian_copyrights(app: Path, dest: Path) -> list[str]:
    """The Debian copyright file of the Ubuntu package of each bundled system library."""
    pkgs: set[str] = set()
    for so in app.rglob("*.so*"):
        if not so.is_file():
            continue
        for cand in (f"/usr/lib/x86_64-linux-gnu/{so.name}", f"/lib/x86_64-linux-gnu/{so.name}"):
            if Path(cand).exists():
                out = subprocess.run(["dpkg", "-S", cand], capture_output=True, text=True,
                                     check=False).stdout  # fmt: skip
                if out:
                    pkgs.add(out.split(":")[0])
                    break
    for exe in ("graphviz/libexec/dot",):
        if (app / exe).exists():
            pkgs.add("graphviz")
    dest.mkdir(parents=True, exist_ok=True)
    copied = []
    for pkg in sorted(pkgs):
        src = Path("/usr/share/doc") / pkg / "copyright"
        if src.is_file():
            shutil.copyfile(src, dest / f"{pkg}.copyright")
            copied.append(pkg)
    common_licences(dest)
    return copied


COMMON_LICENCES = Path("/usr/share/common-licenses")
_COMMON_REF = re.compile(r"/usr/share/common-licenses/([A-Za-z0-9][A-Za-z0-9.+_-]*[A-Za-z0-9+])")


def common_licences(dest: Path, source: Path = COMMON_LICENCES) -> list[str]:
    """Copy each licence text that a Debian copyright file of `dest` gives only by its path on
    Ubuntu (`/usr/share/common-licenses/GPL-2`) into `dest/common-licenses/` (LIC-08): base-files
    holds them on Ubuntu, but a LICENSES folder that is copied elsewhere would lose the LGPL-2.1
    and GPL-2 texts. A text that the build computer lacks stops the build. Returns the names."""
    names = sorted(
        {m for f in dest.glob("*.copyright") for m in _COMMON_REF.findall(f.read_text("utf-8"))}
    )
    if not names:
        return []
    out = dest / "common-licenses"
    out.mkdir(parents=True, exist_ok=True)
    for name in names:
        text = source / name
        if not text.is_file():
            raise SystemExit(f"{text} is named by a Debian copyright file but is not there")
        shutil.copyfile(text, out / name)
    return names


WINDOWS_LICENCE_TEXTS = LICENCE_TEXTS / "windows"


def windows_licences(app: Path, dest: Path) -> list[str]:
    """Copy the licence texts of the Windows Graphviz bundle to `dest` and write its README.txt:
    one line per program and DLL with its project, licence and texts (AUD-46)."""
    rows = []
    for f in sorted((app / "graphviz" / "bin").iterdir(), key=lambda x: x.name.lower()):
        if f.suffix.lower() not in (".exe", ".dll"):
            continue
        entry = windows_licence(f.name)
        if entry is None:
            raise SystemExit(f"{f.name} has no licence entry (tools/freeze.py WINDOWS_GV_LICENCES)")
        part, spdx, texts = entry
        for text in texts:
            if not (WINDOWS_LICENCE_TEXTS / text).is_file():
                raise SystemExit(f"the licence text {text} of {f.name} is missing")
        rows.append(f"{f.name}: {part}; {spdx}; " + ", ".join(texts))
    dest.mkdir(parents=True, exist_ok=True)
    for text_file in sorted(WINDOWS_LICENCE_TEXTS.glob("*.txt")):
        shutil.copyfile(text_file, dest / text_file.name)
    (dest / "README.txt").write_text(
        "The programs and libraries in graphviz/bin and their licences: file: project; SPDX\n"
        "licence; the licence texts (in this folder; ../EPL-1.0.txt is in LICENSES). The texts of\n"
        "the open source projects come from the Debian copyright files of the same projects.\n\n"
        + "\n".join(rows)
        + "\n",
        encoding="utf-8",
    )
    return rows


def _elf_needed(path: Path) -> list[str]:
    """The DT_NEEDED names of an ELF file (64-bit little endian, as on x86-64 Linux)."""
    import struct

    data = path.read_bytes()
    if data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1:
        return []
    shoff, shentsize, shnum = (
        struct.unpack_from("<Q", data, 0x28)[0],
        *struct.unpack_from("<HH", data, 0x3A),
    )
    sections = [
        struct.unpack_from("<IIQQQQIIQQ", data, shoff + i * shentsize) for i in range(shnum)
    ]
    names = []
    for _name, kind, _flags, _addr, offset, size, link, _info, _align, entsize in sections:
        if kind != 6:  # SHT_DYNAMIC
            continue
        strtab = sections[link]
        for at in range(offset, offset + size, entsize or 16):
            tag, value = struct.unpack_from("<qQ", data, at)
            if tag == 0:
                break
            if tag == 1:  # DT_NEEDED
                start = strtab[4] + value
                names.append(data[start : data.index(b"\0", start)].decode())
    return names


def check_dropped_libraries(app: Path) -> None:
    """Stop the build when a file of the folder needs a GTK library that LINUX_DROPPED left out
    (the C++ run time comes from the computer)."""
    gtk = re.compile(rf"^({LINUX_GTK})\.so")
    found = []
    for f in sorted(app.rglob("*")):
        if f.is_file() and not f.is_symlink() and (".so" in f.name or os.access(f, os.X_OK)):
            for name in _elf_needed(f):
                if gtk.match(name) and not (app / "_internal" / name).exists():
                    found.append(f"{f.relative_to(app).as_posix()} needs {name}")
    if found:
        raise SystemExit("The package left out libraries that it needs:\n  " + "\n  ".join(found))


# ---- the native parts (for the SBOM) ------------------------------------------------------------
LINUX_LIB_DIRS = ("/usr/lib/x86_64-linux-gnu", "/lib/x86_64-linux-gnu",
                  "/usr/lib/x86_64-linux-gnu/graphviz")  # fmt: skip


def _dpkg_owner(path: str) -> tuple[str, str, str, str] | None:
    """(package, version, source package, source version) of the Ubuntu package of a file."""
    out = subprocess.run(["dpkg", "-S", path], capture_output=True, text=True, check=False).stdout
    if not out or ":" not in out:
        return None
    pkg = out.split(":")[0].strip()
    fmt = "${Package}\t${Version}\t${source:Package}\t${source:Version}"
    q = subprocess.run(["dpkg-query", "-W", "-f", fmt, pkg], capture_output=True, text=True,
                       check=False).stdout.split("\t")  # fmt: skip
    return (q[0], q[1], q[2], q[3]) if len(q) == 4 else None


def _same_file(a: Path, b: Path) -> bool:
    try:
        return a.stat().st_size == b.stat().st_size and a.read_bytes() == b.read_bytes()
    except OSError:
        return False


def _ubuntu_release() -> str:
    try:
        text = Path("/etc/os-release").read_text(encoding="utf-8")
    except OSError:
        return ""
    m = re.search(r'^VERSION_ID="?([^"\n]+)"?', text, re.M)
    return m.group(1) if m else ""


def _pe_version(path: Path) -> str:
    """The FileVersion of a Windows DLL, or "" (pefile, a build tool only)."""
    try:
        import pefile

        pe = pefile.PE(str(path), fast_load=True)
        try:  # close it: Windows cannot delete a file that is still mapped
            pe.parse_data_directories(
                directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]]
            )
            for info in getattr(pe, "FileInfo", None) or []:
                for entry in info:
                    for table in getattr(entry, "StringTable", []):
                        v = table.entries.get(b"FileVersion") or table.entries.get(
                            b"ProductVersion"
                        )
                        if v:
                            return str(v.decode("utf-8", "replace").strip())
        finally:
            pe.close()
    except Exception:  # noqa: BLE001  (a DLL without version information)
        return ""
    return ""


# The Microsoft run time in _internal/ (beside python3.dll, and in PySide6/ and shiboken6/): the
# Universal C Runtime that PyInstaller collects, and the Visual C++ run time (LIC-03)
UCRT_FILES = re.compile(r"(api-ms-win-[a-z0-9-]+|ucrtbase)\.dll", re.IGNORECASE)
UCRT = "Microsoft Universal C Runtime (UCRT)"
MSVC = "Microsoft Visual C++ run time"
MSVC_FILES = re.compile(r"(vcruntime140(_1)?|msvcp140(_[a-z0-9_]+)?|concrt140)\.dll", re.I)


def clean_version(text: str) -> str:
    """`text` when it is a version (it holds a digit), else "": a version resource may hold a
    placeholder such as VER_FILEVERSION (LIC-05: Expat)."""
    text = text.strip().replace(", ", ".").replace(",", ".")
    return text if re.search(r"\d", text) else ""


def openssl_version(path: Path) -> str:
    """The version that the OpenSSL library `path` names in its text (`OpenSSL 3.5.10 1 Dec
    2026`), else "". `ssl.OPENSSL_VERSION_INFO[:3]` is (3, 5, 0) for 3.5.10: in OpenSSL 3 the
    patch is the fourth number (LIC-05)."""
    try:
        data = path.read_bytes()
    except OSError:
        return ""
    m = re.search(rb"OpenSSL (\d+\.\d+\.\d+[a-z]?)[ \x00]", data)
    return m.group(1).decode() if m else ""


def pinned_windows_versions(table: Path | None = None) -> dict[str, str]:
    """The version of each part that packaging/sources-windows.json pins (the copyleft parts
    of the Windows Graphviz bundle), by part name."""
    path = table or ROOT / "packaging" / "sources-windows.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {str(p["part"]): str(p["version"]) for p in data.get("parts", []) if p.get("version")}


def windows_components(app: Path) -> list[dict[str, object]]:
    """The native parts of a Windows folder besides Python, one entry per part with its files
    (LIC-05: GLib was listed four times): Graphviz with the version of dot, each library of
    its bundle with the file version of its DLLs (else the version that sources-windows.json
    pins), OpenSSL with the version in libcrypto, and the Microsoft run time files anywhere in
    the folder (LIC-03). Paths are relative to the folder."""
    bin_dir = app / "graphviz" / "bin"
    pinned = pinned_windows_versions()
    parts: dict[str, dict[str, object]] = {}

    def add(name: str, licence: str, rel: str, version: str = "") -> None:
        comp = parts.setdefault(
            name,
            {
                "kind": "generic",
                "name": name,
                "version": "",
                "licence": licence,
                "files": [],
            },  # fmt: skip
        )
        files = comp["files"]
        assert isinstance(files, list)
        if rel not in files:
            files.append(rel)
        if version and not comp["version"]:
            comp["version"] = version

    add("Graphviz", "EPL-1.0", "graphviz/bin/dot.exe", dot_version(bin_dir / "dot.exe"))
    for f in sorted(bin_dir.iterdir(), key=lambda x: x.name.lower()):
        entry = windows_licence(f.name)
        if entry is None:
            continue
        part, spdx, _texts = entry
        version = "" if part == "Graphviz" else clean_version(_pe_version(f))
        add(part, spdx, f"graphviz/bin/{f.name}", version)
    for f in sorted(app.rglob("*.dll"), key=lambda x: x.relative_to(app).as_posix().lower()):
        rel = f.relative_to(app).as_posix()
        if rel.startswith("graphviz/"):
            continue
        if f.name.lower().startswith("libcrypto"):
            add("OpenSSL", "Apache-2.0", rel, openssl_version(f))
        elif UCRT_FILES.fullmatch(f.name):
            add(UCRT, "LicenseRef-MSVC-Redistributable", rel, clean_version(_pe_version(f)))
        elif MSVC_FILES.fullmatch(f.name):
            add(MSVC, "LicenseRef-MSVC-Redistributable", rel)
    for name, comp in parts.items():
        if not comp["version"] and name in pinned:
            comp["version"] = pinned[name]
    if "OpenSSL" in parts and not parts["OpenSSL"]["version"]:
        import ssl

        m = re.search(r"OpenSSL (\S+)", ssl.OPENSSL_VERSION)
        parts["OpenSSL"]["version"] = m.group(1) if m else ""
    return list(parts.values())


PYINSTALLER_BOOTLOADER = "PyInstaller bootloader"
# The run-time hooks and modules that PyInstaller embeds in each program (pyi_rth_*, its
# fake-modules): Apache-2.0, as PyInstaller's COPYING.txt states (LICENSES/pyinstaller.txt)
PYINSTALLER_HOOKS = "PyInstaller run-time hooks"
PILLOW_LIBS = "Pillow bundled libraries (pillow.libs)"
ICU = "ICU (International Components for Unicode)"
MESA = "Mesa llvmpipe with LLVM (opengl32sw.dll)"


def _icu_version(lib: Path) -> str:
    """The version of the ICU library `lib` (libicuuc.so.73 holds `73.2`), else its major."""
    major = lib.name.split(".so.", 1)[-1].split(".")[0]
    try:
        m = re.search(rb"(?<![0-9.])" + re.escape(major.encode()) + rb"\.\d+(?:\.\d+)?\x00",
                      lib.read_bytes())  # fmt: skip
    except OSError:
        m = None
    return m.group(0)[:-1].decode() if m else major


# The reviewed licence of each bundled Ubuntu package and pillow.libs library (VAL3-06): the
# Debian copyright files give Debian short names or no machine-readable licence at all, so the
# SBOM had names that are no SPDX ids and empty fields. How each entry was read is in the file.
NATIVE_LICENCES = LICENCE_TEXTS / "native-licences.toml"


def native_licences(path: Path = NATIVE_LICENCES) -> dict[str, dict[str, dict[str, str]]]:
    """The tables `ubuntu` (by binary package) and `pillow-libs` (by library name) of
    packaging/licences/native-licences.toml: licence (SPDX), basis, note."""
    import tomllib

    with path.open("rb") as f:
        data = tomllib.load(f)
    return {k: data.get(k, {}) for k in ("ubuntu", "pillow-libs")}


def licence_fields(entry: dict[str, str] | None) -> dict[str, str]:
    """The licence keys of a components.json entry from a table entry (empty if none)."""
    if not entry:
        return {}
    out = {"licence": entry["licence"], "licence_basis": entry.get("basis", "")}
    if entry.get("note"):
        out["licence_note"] = entry["note"]
    return out


def missing_licences(kind: str, names: list[str]) -> SystemExit:
    """The stop of a build that bundles a part with no reviewed licence."""
    rel = NATIVE_LICENCES.relative_to(ROOT).as_posix()
    how = ("read /usr/share/doc/<package>/copyright" if kind == "ubuntu"
           else "read Pillow's SBOM and LICENSE in its dist-info")  # fmt: skip
    return SystemExit(
        f"{', '.join(sorted(names))}: no reviewed licence in {rel} [{kind}]; {how} and add it"
    )


def pillow_lib_name(file_name: str) -> str:
    """The library of a pillow.libs file: libwebp-51b0b3f7.so.7.2.0 -> libwebp."""
    return re.sub(r"-[0-9a-f]{4,}$", "", file_name.split(".so", 1)[0])


def all_of(expressions: list[str]) -> str:
    """One SPDX expression for a part that holds every one of `expressions` (AND): a plain
    A AND B is split into its ids, one with an OR or a WITH stays whole in brackets; sorted and
    without repeats, so the same parts give the same text."""
    parts: set[str] = set()
    for e in expressions:
        if re.search(r"\b(OR|WITH)\b|[()]", e):
            parts.add(f"({e})")
        else:
            parts.update(x.strip() for x in e.split(" AND "))
    return " AND ".join(sorted(parts, key=lambda x: (x.lower(), x)))


def extra_components(app: Path, windows: bool, pyinstaller: str = "") -> list[dict[str, object]]:
    """The native parts of the folder that come with the Python packages and the freeze, which
    the lists did not name (LIC-06): the PyInstaller bootloader and run-time hooks of each
    program, the libraries of Pillow's wheel (pillow.libs, with the licence of each from
    native-licences.toml), ICU of the Qt wheel (Linux) and Mesa with LLVM (opengl32sw.dll,
    Windows). Paths are relative to the folder."""
    out: list[dict[str, object]] = []
    exes = programs(app, windows)
    if exes:
        basis = "PyInstaller's COPYING.txt (LICENSES/pyinstaller.txt)"
        out.append({"kind": "generic", "name": PYINSTALLER_BOOTLOADER, "version": pyinstaller,
                    "licence": "GPL-2.0-or-later WITH Bootloader-exception",
                    "licence_basis": basis, "files": exes})  # fmt: skip
        out.append({"kind": "generic", "name": PYINSTALLER_HOOKS, "version": pyinstaller,
                    "licence": "Apache-2.0", "licence_basis": basis,
                    "files": exes})  # fmt: skip
    table = native_licences()["pillow-libs"]
    for folder in sorted(app.rglob("pillow.libs")):
        files = sorted(f.relative_to(app).as_posix() for f in folder.iterdir() if f.is_file())
        if files:
            libs = sorted({pillow_lib_name(Path(f).name) for f in files}, key=str.lower)
            missing = [lib for lib in libs if lib not in table]
            if missing:
                raise missing_licences("pillow-libs", missing)
            out.append({"kind": "generic", "name": PILLOW_LIBS, "version": "",
                        "licence": all_of([table[lib]["licence"] for lib in libs]),
                        "licence_basis": "; ".join(
                            f"{lib}: {table[lib]['licence']}" for lib in libs)
                        + f" (from {NATIVE_LICENCES.relative_to(ROOT).as_posix()})",
                        "files": files})  # fmt: skip
    icu = sorted(app.rglob("libicu*.so.*"))
    if icu:
        uc = next((f for f in icu if f.name.startswith("libicuuc.so.")), icu[0])
        out.append({"kind": "generic", "name": ICU, "version": _icu_version(uc),
                    "licence": "Unicode-3.0",
                    "files": [f.relative_to(app).as_posix() for f in icu]})  # fmt: skip
    for gl in sorted(app.rglob("opengl32sw.dll")):
        out.append({"kind": "generic", "name": MESA, "version": clean_version(_pe_version(gl)),
                    "licence": "MIT AND NCSA",
                    "files": [gl.relative_to(app).as_posix()]})  # fmt: skip
    return out


def native_components(app: Path, windows: bool) -> dict[str, object]:
    """The native parts of the frozen folder, for LICENSES/components.json and the SBOM (AUD-45):
    Python; on Linux the Ubuntu package and version of each bundled library and of Graphviz (a
    file counts when it is the same as the file of that package); on Windows Graphviz with the
    project, licence and file version of each DLL, OpenSSL libcrypto and the Microsoft run time
    (`windows_components`)."""
    import platform

    comps: list[dict[str, object]] = [
        {"kind": "generic", "name": "CPython", "version": platform.python_version(),
         "licence": "PSF-2.0", "files": ["_internal (the Python run time)"]},
    ]  # fmt: skip
    try:
        from importlib import metadata

        pyinstaller = metadata.version("pyinstaller")
    except Exception:  # noqa: BLE001  (not installed: a test of the lists)
        pyinstaller = ""
    comps += extra_components(app, windows, pyinstaller)
    if windows:
        comps += windows_components(app)
        return {"format": "hds-native-components", "version": 1, "platform": "windows",
                "components": comps}  # fmt: skip
    packages: dict[str, dict[str, object]] = {}
    table = native_licences()["ubuntu"]
    files = [p for p in sorted(app.rglob("*")) if p.is_file() and not p.is_symlink()]
    dot = shutil.which("dot")
    for f in files:
        rel = f.relative_to(app).as_posix()
        cands = [Path(d) / f.name for d in LINUX_LIB_DIRS]
        if rel == "graphviz/libexec/dot" and dot:
            cands = [Path(dot)]  # /usr/bin/dot of the package graphviz (a link on Ubuntu)
        src = next((c for c in cands if c.is_file() and _same_file(c, f)), None)
        if src is None:
            continue
        owner = _dpkg_owner(str(src)) or _dpkg_owner(str(src.resolve()))
        if owner is None:
            continue
        pkg, ver, source, source_ver = owner
        comp = packages.setdefault(pkg, {"kind": "deb", "name": pkg, "version": ver,
                                         "source": source, "source_version": source_ver,
                                         **licence_fields(table.get(pkg)),
                                         "files": []})  # fmt: skip
        listed = comp["files"]
        assert isinstance(listed, list)
        listed.append(rel)
    missing = [k for k, c in packages.items() if not c.get("licence")]
    if missing:
        raise missing_licences("ubuntu", missing)
    return {"format": "hds-native-components", "version": 1, "platform": "linux",
            "distro": f"ubuntu-{_ubuntu_release()}", "components": comps + [
                packages[k] for k in sorted(packages)]}  # fmt: skip


def write_components(app: Path, windows: bool) -> Path:
    out = app / "LICENSES" / "components.json"
    data = native_components(app, windows)
    out.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


# ---- where the source code of each part is (LICENSES/SOURCES.txt) ------------------------------
PROJECT_URL = "https://github.com/0h3xn4/wireviz_harness-design-studio"
# The upstream home of the source code of each part of the Windows Graphviz bundle, by its part
# name in WINDOWS_GV_LICENCES, as the Debian copyright file of the same project names it (the
# licence texts in packaging/licences/windows/ come from those files). The Graphviz project builds
# these files for its Windows release; the exact build is not recorded in the files, so the
# version is the file version of the DLL.
WINDOWS_SOURCES: dict[str, str] = {
    "Graphviz": "https://gitlab.com/graphviz/graphviz (the release tag of the version)",
    "GTS": "http://gts.sourceforge.net/tarballs/",
    "cairo": "https://cairographics.org/snapshots/",
    "pixman": "https://xorg.freedesktop.org/releases/individual/lib/",
    "Pango": "https://download.gnome.org/sources/pango/",
    "GLib": "https://download.gnome.org/sources/glib/",
    "libffi": "https://github.com/libffi/libffi/releases",
    "gettext (libintl)": "https://www.gnu.org/software/gettext/",
    "GNU libiconv": "https://www.gnu.org/software/libiconv/",
    "PCRE2": "https://github.com/PCRE2Project/pcre2/releases",
    "HarfBuzz": "https://www.freedesktop.org/wiki/Software/HarfBuzz",
    "GNU FriBidi": "http://www.fribidi.org",
    "FreeType": "https://freetype.org/download.html",
    "Fontconfig": "http://www.fontconfig.org/",
    "Expat": "https://github.com/libexpat/libexpat",
    "libpng": "http://www.libpng.org/pub/png/",
    "zlib": "http://zlib.net/",
    "bzip2": "http://www.bzip.org/",
    "Brotli": "https://github.com/google/brotli",
    "OpenSSL": "https://github.com/openssl/openssl (the tag openssl-<version>)",
    "Microsoft Visual C++ run time": "no source code (Microsoft redistributable files)",
    UCRT: "no source code (Microsoft redistributable files; part of Windows 10 and 11)",
}
# The source code of the native parts that come with the Python wheels (`extra_components`)
WHEEL_SOURCES: dict[str, str] = {
    PILLOW_LIBS: "the Pillow wheel and its build scripts: https://github.com/python-pillow/Pillow",
    ICU: "https://github.com/unicode-org/icu/releases (the release of the version)",
    MESA: "https://archive.mesa3d.org/ and https://releases.llvm.org/ (the versions that "
    "qt-third-party.txt names)",
}
# The Qt for Python wheels hold the Qt libraries of their own version.
QT_DISTS = frozenset({"pyside6-essentials", "pyside6", "shiboken6"})


def _qt_sources(version: str) -> list[str]:
    major_minor = ".".join(version.split(".")[:2])
    base = "https://download.qt.io/official_releases"
    return [
        f"- Qt {version}: {base}/qt/{major_minor}/{version}/single/ (qt-everywhere-src-{version})",
        f"- Qt for Python {version} (PySide6, shiboken6): "
        f"{base}/QtForPython/pyside6/PySide6-{version}-src/ "
        f"(pyside-setup-everywhere-src-{version})",
    ]


def sources_text(
    version: str,
    python_version: str,
    packages: list[tuple[str, str]],
    components: dict[str, object],
    pyinstaller_version: str = "",
) -> str:
    """The text of LICENSES/SOURCES.txt: the version of each part of the folder and where its
    source code is. `packages`: (name, version) of each Python distribution of the folder;
    `components`: the data of components.json (`native_components`)."""
    lines = [
        "Where the source code of each part of this folder is.",
        "",
        "Each line names a part, the version that this folder holds and where its source code",
        "is published by its project. The licence of each part is in this folder (README.txt).",
        "The source code of the parts under the LGPL, the GPL and the EPL, in the versions of this",
        f"folder, is also a file of the release on {PROJECT_URL}/releases:",
        f"harness-design-studio-{version}-source-linux.tar and -source-windows.tar.",
        "",
        "This program",
        f"- Harness Design Studio {version} and WireViz (src/wireviz): {PROJECT_URL}",
        f"  (the tag v{version})",
        "",
        "Python and the Python packages",
        f"- Python {python_version}: https://www.python.org/ftp/python/{python_version}/",
    ]
    qt_version = ""
    for name, ver in sorted(packages, key=lambda p: p[0].lower()):
        key = re.sub(r"[-_.]+", "-", name).lower()
        if key == "harness-design-studio":
            continue
        if key in QT_DISTS:
            qt_version = qt_version or ver
            continue
        lines.append(f"- {name} {ver}: https://pypi.org/project/{key}/{ver}/#files")
    if qt_version:
        lines += _qt_sources(qt_version)
    if pyinstaller_version:
        lines.append(
            f"- PyInstaller {pyinstaller_version} (its bootloader starts the program): "
            f"https://pypi.org/project/pyinstaller/{pyinstaller_version}/#files"
        )
    comps = components.get("components", [])
    assert isinstance(comps, list)
    wheel = [c for c in comps if str(c.get("name")) in WHEEL_SOURCES]
    if wheel:
        lines += ["", "Native libraries of the Python wheels"]
        for comp in wheel:
            ver = str(comp.get("version") or "")
            name = str(comp["name"])
            lines.append(f"- {name}{' ' + ver if ver else ''}: {WHEEL_SOURCES[name]}")
    if components.get("platform") == "windows":
        lines += ["", "Graphviz and the libraries of its Windows release (graphviz/bin)"]
        for comp in comps:
            name = str(comp.get("name", ""))
            if name in ("CPython", PYINSTALLER_BOOTLOADER, PYINSTALLER_HOOKS) or (
                name in WHEEL_SOURCES
            ):
                continue
            home = WINDOWS_SOURCES.get(name, "")
            if not home:
                raise SystemExit(f"{name} has no source entry (tools/freeze.py WINDOWS_SOURCES)")
            ver = str(comp.get("version") or "version not recorded in the file")
            lines.append(f"- {name} {ver}: {home}")
    else:
        lines += [
            "",
            f"Graphviz and the libraries from Ubuntu ({components.get('distro', 'ubuntu')})",
            "Each Ubuntu package names its source package; `apt-get source <source>=<version>`",
            "gets the same source code.",
        ]
        for comp in comps:
            if comp.get("kind") != "deb":
                continue
            src, src_ver = comp.get("source") or comp.get("name"), comp.get("source_version")
            lines.append(
                f"- {comp.get('name')} {comp.get('version')} (source {src} {src_ver}): "
                f"https://launchpad.net/ubuntu/+source/{src}/{src_ver}"
            )
    return "\n".join(lines) + "\n"


def write_sources(app: Path, windows: bool) -> Path:
    """LICENSES/SOURCES.txt from components.json and the Python distributions of this build."""
    import platform
    from importlib import metadata

    from runtime_deps import runtime_closure

    import hds

    closure = runtime_closure()
    packages = [(d.metadata["Name"], d.version) for d in closure.dists.values()]
    try:
        pyinstaller = metadata.version("pyinstaller")
    except metadata.PackageNotFoundError:
        pyinstaller = ""
    data = json.loads((app / "LICENSES" / "components.json").read_text(encoding="utf-8"))
    out = app / "LICENSES" / "SOURCES.txt"
    text = sources_text(hds.__version__, platform.python_version(), packages, data, pyinstaller)
    out.write_text(text, encoding="utf-8")
    return out


def _python_licence() -> Path | None:
    base = Path(sys.base_prefix)
    ver = f"python{sys.version_info.major}.{sys.version_info.minor}"
    for cand in (base / "LICENSE.txt", base / "lib" / ver / "LICENSE.txt",
                 Path("/usr/share/doc") / ver / "copyright"):  # fmt: skip
        if cand.is_file():
            return cand
    return None


PYTHON_NOTICES = LICENCE_TEXTS / "python"


def python_incorporated(licence: str, version: tuple[int, int] | None = None) -> str:
    """The notices of the code compiled into Python (libmpdec, HACL*, expat, ...: the chapter
    "Licenses and Acknowledgements for Incorporated Software" of CPython) to append to its
    licence text `licence`, which lacks them in both builds that are frozen (LIC-04); "" when
    `licence` holds them already. A Python with no such file in packaging/licences/python/
    stops the build: copy the chapter of its Doc/license.rst there first."""
    if "libmpdec" in licence:
        return ""
    major, minor = version or sys.version_info[:2]
    path = PYTHON_NOTICES / f"incorporated-{major}.{minor}.txt"
    if not path.is_file():
        raise SystemExit(f"{path} is missing: the notices of the code compiled into Python")
    return "\n\n" + path.read_text(encoding="utf-8")


QT_NOTICES = LICENCE_TEXTS / "qt"


def qt_notice(app: Path, windows: bool, qt_version: str) -> str:
    """The notices of the third-party code in the Qt libraries of this build
    (packaging/licences/qt/qt-third-party-<platform>.txt, tools/qt_notices.py). Stops when the
    text is for another Qt version, or when the ICU (Linux) or the LLVM
    and Mesa of opengl32sw.dll (Windows) of the folder are other ones than the text names."""
    platform = "windows" if windows else "linux"
    path = QT_NOTICES / f"qt-third-party-{platform}.txt"
    redo = f"type python tools/qt_notices.py --qt {qt_version}"
    if not path.is_file():
        raise SystemExit(f"{path.relative_to(ROOT)} is missing: {redo}")
    text = path.read_text(encoding="utf-8")
    if not text.startswith(f"Qt {qt_version}:"):
        raise SystemExit(f"{path.name} is not for Qt {qt_version}: {redo}")
    if windows:
        for dll in app.rglob("opengl32sw.dll"):
            data = dll.read_bytes()
            for part, pattern in (("Mesa", rb"Mesa (\d+\.\d+\.\d+)"),
                                  ("LLVM", rb"based on LLVM (\d+\.\d+\.\d+)")):  # fmt: skip
                m = re.search(pattern, data)
                if not m or not re.search(
                    rf"^{part}, .*\(opengl32sw\.dll\) {re.escape(m.group(1).decode())}$", text, re.M
                ):
                    raise SystemExit(
                        f"{dll.name}: its {part} is not the one of {path.name}: {redo}"
                    )
    else:
        for lib in app.rglob("libicuuc.so.*"):
            major = lib.name.removeprefix("libicuuc.so.").split(".")[0]
            if not re.search(
                rf"^ICU \(International Components for Unicode\) {major}\.", text, re.M
            ):
                raise SystemExit(f"{lib.name}: its ICU is not the one of {path.name}: {redo}")
    return text


PYINSTALLER_LICENCE = "pyinstaller.txt"


def pyinstaller_licence() -> Path:
    """PyInstaller's COPYING.txt: the GPL-2.0 with its bootloader exception and the Apache-2.0 of
    its run-time hooks. Stops when the installed PyInstaller has none."""
    from importlib import metadata

    try:
        dist = metadata.distribution("pyinstaller")
    except metadata.PackageNotFoundError:
        raise SystemExit("PyInstaller is not installed: its licence text is missing") from None
    for f in dist.files or []:
        if f.name == "COPYING.txt":
            path = Path(str(dist.locate_file(f)))
            if path.is_file() and "Bootloader Exception" in path.read_text("utf-8", "replace"):
                return path
    raise SystemExit("PyInstaller's COPYING.txt (with the bootloader exception) was not found")


def programs(app: Path, windows: bool) -> list[str]:
    """The programs of the frozen folder (the files that hold the PyInstaller bootloader)."""
    suffix = ".exe" if windows else ""
    found = sorted(p.name for p in app.glob(f"harness-design-studio*{suffix}") if p.is_file())
    return [e for e in found if e.endswith(".exe")] if windows else found


def licences_readme(app: Path, windows: bool) -> str:
    """LICENSES/README.txt: which file holds the licence of each part of the folder."""
    return (
        "The licences of the parts that this folder holds.\n\n"
        "- Harness Design Studio and WireViz: GPL-3.0-only (../LICENSE).\n"
        "- Python: the PSF licence (Python.txt).\n"
        "- The Python packages: python-packages/<name>/.\n"
        "- Qt and Qt for Python (PySide6, shiboken6): LGPL-3.0-only (LGPL-3.0.txt). The Qt\n"
        "  libraries are separate files in _internal/ and can be replaced. Qt for Python is\n"
        "  offered under the LGPL-3.0-only, the GPL-2.0-only, the GPL-3.0-only or a commercial\n"
        "  licence of The Qt Company; this program uses it under the LGPL-3.0-only and holds no\n"
        "  commercial Qt licence.\n"
        "- The third-party code inside the Qt libraries (and ICU or the LLVM of opengl32sw.dll):\n"
        "  qt-third-party.txt, with the copyright lines and licence texts that Qt names.\n"
        "- Graphviz: EPL-1.0 (EPL-1.0.txt).\n"
        f"- The PyInstaller bootloader in each program ({', '.join(programs(app, windows))}):\n"
        "  GPL-2.0-or-later WITH Bootloader-exception; the run-time hooks of PyInstaller in the\n"
        f"  programs: Apache-2.0. Both texts: {PYINSTALLER_LICENCE} (PyInstaller's COPYING.txt).\n"
        + (
            "- Graphviz for Windows and the libraries that it loads (cairo, pango, GLib, ...):\n"
            "  graphviz-windows/README.txt names each program and DLL, its project, its licence\n"
            "  and the licence texts in graphviz-windows/.\n"
            "- The Microsoft run time files (Visual C++ and the Universal C Runtime) in\n"
            "  graphviz/bin/ and _internal/: graphviz-windows/msvc-runtime.txt.\n"
            if windows
            else "- The libraries from Ubuntu: ubuntu/<package>.copyright (Debian copyright); the\n"
            "  licence texts that they name as /usr/share/common-licenses/<name> are in\n"
            "  ubuntu/common-licenses/.\n"
        )
        + "- components.json: the native parts of this folder with their versions and SPDX\n"
        + "  licences (for the SBOM).\n"
        + "- SOURCES.txt: the version of each part and where its source code is.\n"
        + "- ../CREDITS.md: the authors of each part; ../DISCLAIMER.md: what the program does not\n"
        + "  promise.\n"
        + "\nThe source code of this program: https://github.com/0h3xn4/wireviz_harness-design-studio\n"
    )


def collect_licences(app: Path, windows: bool) -> None:
    lic = app / "LICENSES"
    lic.mkdir()
    shutil.copyfile(ROOT / "LICENSE", app / "LICENSE")
    shutil.copyfile(ROOT / "README.md", app / "README.md")
    # whose work the program uses, and what it does not promise
    for page in ("CREDITS.md", "DISCLAIMER.md"):
        shutil.copyfile(ROOT / page, app / page)
    # Qt for Python (PySide6, shiboken6) and Qt: LGPL-3.0; Graphviz: EPL-1.0
    for text in sorted(LICENCE_TEXTS.glob("*.txt")):
        shutil.copyfile(text, lic / text.name)
    py = _python_licence()
    if py is None:
        raise SystemExit("the licence text of Python was not found")
    shutil.copyfile(py, lic / "Python.txt")
    with (lic / "Python.txt").open("a", encoding="utf-8") as out:
        out.write(python_incorporated(py.read_text(encoding="utf-8", errors="replace")))
    subprocess.run([sys.executable, str(ROOT / "tools" / "collect_licences.py"),
                    "--dest", str(lic / "python-packages")], check=True)  # fmt: skip
    # the third-party code inside the Qt libraries, as Qt names it for the version of this build
    from importlib import metadata

    qt_version = metadata.version("pyside6-essentials")
    (lic / "qt-third-party.txt").write_text(qt_notice(app, windows, qt_version), encoding="utf-8")
    # the bootloader and run-time hooks that PyInstaller puts into each program (VAL3-07)
    shutil.copyfile(pyinstaller_licence(), lic / PYINSTALLER_LICENCE)
    if windows:
        windows_licences(app, lic / "graphviz-windows")
    else:
        _debian_copyrights(app, lic / "ubuntu")
    (lic / "README.txt").write_text(licences_readme(app, windows), encoding="utf-8")


# ---- all ----------------------------------------------------------------------------------------
def freeze(work: Path, windows: bool | None = None) -> Path:
    """The frozen folder in work/dist/harness-design-studio."""
    windows = sys.platform == "win32" if windows is None else windows
    app = run_pyinstaller(work, windows)
    check_python_closure(work)
    if windows:
        bundle_graphviz_windows(app)
    else:
        bundle_graphviz_linux(app)
    if not windows:
        check_dropped_libraries(app)
    check_no_network_files(app)
    collect_licences(app, windows)
    write_components(app, windows)
    write_sources(app, windows)
    return app


if __name__ == "__main__":
    import tempfile

    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="hds-freeze-"))
    print(freeze(out))
