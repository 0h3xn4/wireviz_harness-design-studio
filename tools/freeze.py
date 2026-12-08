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

The start script (packaging/frozen_entry.py) selects the command by the name it is started with,
and puts graphviz/bin first on the PATH. Graphviz comes from the build computer: on Linux the
Ubuntu package `graphviz` (the `dot` program, the plug-ins core, dot_layout, neato_layout and
pango, and each library they load except the C library, the C++ run time and the graphics
drivers, which every Ubuntu has), on Windows the bin folder of the Graphviz installation.

The folder holds no network-capable native file (REQ-OFFLINE-04): Qt Network with its TLS,
network-status, VNC and TUIO plug-ins, Python's `ssl`, OpenSSL libssl and Kerberos are left out
(NETWORK_EXCLUDES, REFUSED_FILES, each with its reason), and the build stops when one is still
there. KEPT_FILES names the files that can use a network but that the program needs, with the
evidence.

Needs PyInstaller (a build tool only). Downloads nothing.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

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
# Qt plug-ins that would load a second toolkit (GTK) from the bundle next to the one of the
# computer; Qt uses its own dialogs (or the desktop portal) without them
QT_PLUGIN_EXCLUDES = ("platformthemes/libqgtk3",)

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


def spec_text(windows: bool) -> str:
    """The PyInstaller spec: one Analysis, one program (Linux) or two (Windows: console and
    window), one folder."""
    gui_exe = (
        f"gui = EXE(pyz, a.scripts, [], exclude_binaries=True, name={GUI!r}, console=False,\n"
        f"          icon={str(ICON_ICO)!r}, strip=False, upx=False)\n"
        if windows
        else ""
    )
    icon = f", icon={str(ICON_ICO)!r}" if windows else ""
    return (
        "# generated by tools/freeze.py\n"
        "from PyInstaller.utils.hooks import collect_data_files, collect_submodules\n"
        'hidden = collect_submodules("hds") + collect_submodules("wireviz") + ["PySide6.QtSvg"]\n'
        'datas = collect_data_files("hds") + collect_data_files("wireviz")\n'
        "import re\n"
        f"refused = re.compile({_refused_pattern()!r})\n"
        f"a = Analysis([{str(ENTRY)!r}], hiddenimports=hidden, datas=datas,\n"
        f"             excludes={['tkinter', 'pytest', 'PyInstaller', *NETWORK_EXCLUDES]!r})\n"
        f"a.binaries = [b for b in a.binaries if not any(x in b[0].replace('\\\\', '/') "
        f"for x in {QT_PLUGIN_EXCLUDES!r})\n"
        "              and not refused.search(b[0].replace('\\\\', '/').lower())]\n"
        "a.datas = [d for d in a.datas if not refused.search(d[0].replace('\\\\', '/').lower())]\n"
        "pyz = PYZ(a.pure)\n"
        f"cli = EXE(pyz, a.scripts, [], exclude_binaries=True, name={APP!r}, console=True,\n"
        f"          strip=False, upx=False{icon})\n"
        + gui_exe
        + f"coll = COLLECT(cli, {'gui, ' if windows else ''}a.binaries, a.datas, strip=False, "
        f"upx=False, name={APP!r})\n"
    )


def run_pyinstaller(work: Path, windows: bool) -> Path:
    work.mkdir(parents=True, exist_ok=True)
    spec = work / f"{APP}.spec"
    spec.write_text(spec_text(windows), encoding="utf-8")
    subprocess.run(
        [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--log-level", "WARN",
         "--distpath", str(work / "dist"), "--workpath", str(work / "build"), str(spec)],
        check=True,
    )  # fmt: skip
    return work / "dist" / APP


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
    # the plug-in list (config6a) of this bundle
    subprocess.run([str(wrapper), "-c"], check=True)
    _check_dot(wrapper)
    return gv


def bundle_graphviz_windows(app: Path) -> Path:
    dot = shutil.which("dot")
    if not dot:
        raise SystemExit("Graphviz is not installed on the build computer (its bin on the PATH)")
    src = Path(dot).resolve().parent
    gv = app / "graphviz"
    shutil.copytree(src, gv / "bin")
    subprocess.run([str(gv / "bin" / "dot.exe"), "-c"], check=True)
    _check_dot(gv / "bin" / "dot.exe")
    return gv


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
    return copied


def _python_licence() -> Path | None:
    base = Path(sys.base_prefix)
    ver = f"python{sys.version_info.major}.{sys.version_info.minor}"
    for cand in (base / "LICENSE.txt", base / "lib" / ver / "LICENSE.txt",
                 Path("/usr/share/doc") / ver / "copyright"):  # fmt: skip
        if cand.is_file():
            return cand
    return None


def collect_licences(app: Path, windows: bool) -> None:
    lic = app / "LICENSES"
    lic.mkdir()
    shutil.copyfile(ROOT / "LICENSE", app / "LICENSE")
    shutil.copyfile(ROOT / "README.md", app / "README.md")
    # Qt for Python (PySide6, shiboken6) and Qt: LGPL-3.0; Graphviz: EPL-1.0
    for text in sorted(LICENCE_TEXTS.glob("*.txt")):
        shutil.copyfile(text, lic / text.name)
    py = _python_licence()
    if py is None:
        raise SystemExit("the licence text of Python was not found")
    shutil.copyfile(py, lic / "Python.txt")
    subprocess.run([sys.executable, str(ROOT / "tools" / "collect_licences.py"),
                    "--dest", str(lic / "python-packages")], check=True)  # fmt: skip
    if not windows:
        _debian_copyrights(app, lic / "ubuntu")
    (lic / "README.txt").write_text(
        "The licences of the parts that this folder holds.\n\n"
        "- Harness Design Studio and WireViz: GPL-3.0-only (../LICENSE).\n"
        "- Python: the PSF licence (Python.txt).\n"
        "- The Python packages: python-packages/<name>/.\n"
        "- Qt and Qt for Python (PySide6, shiboken6): LGPL-3.0-only (LGPL-3.0.txt). The Qt\n"
        "  libraries are separate files in _internal/ and can be replaced.\n"
        "- Graphviz: EPL-1.0 (EPL-1.0.txt).\n"
        + (
            ""
            if windows
            else "- The libraries from Ubuntu: ubuntu/<package>.copyright (Debian copyright).\n"
        )
        + "\nThe source code of this program: https://github.com/0h3xn4/wireviz_harness-design-studio\n",
        encoding="utf-8",
    )


# ---- all ----------------------------------------------------------------------------------------
def freeze(work: Path, windows: bool | None = None) -> Path:
    """The frozen folder in work/dist/harness-design-studio."""
    windows = sys.platform == "win32" if windows is None else windows
    app = run_pyinstaller(work, windows)
    if windows:
        bundle_graphviz_windows(app)
    else:
        bundle_graphviz_linux(app)
    check_no_network_files(app)
    collect_licences(app, windows)
    return app


if __name__ == "__main__":
    import tempfile

    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="hds-freeze-"))
    print(freeze(out))
