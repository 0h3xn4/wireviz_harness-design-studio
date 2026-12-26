# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The start script of the frozen program (the .deb, the .tar.gz and the Windows packages).

One program holds Python, the packages, Qt and Graphviz. The name it is started with selects the
command: `harness-design-studio` and `hds` start the command line, `harness-design-studio-gui` and
`hds-gui` the Workbench, `wireviz` the WireViz command line. On Windows the .cmd files in bin\\
set HDS_FROZEN_COMMAND instead (Windows has no links). The Graphviz `dot` of the installation
goes first on the PATH, so WireViz uses it and no Graphviz must be installed, and the graphviz
package gets its full path (AUD-43): Windows looks for a program in the current folder before the
PATH, so a `dot.exe` in a folder of received harness files would run instead. For the same reason
NoDefaultCurrentDirectoryInExePath is set, and an empty PATH gives no empty entry (the current
folder) after the Graphviz folder. When the folder of the program has a letter that Graphviz
cannot read on Windows (outside the ANSI code page, for example in the account name of a per-user
setup), Graphviz goes by the short (8.3) name of the folder (`hds.dot_names`, R217).

On Linux the Workbench needs a few libraries of the computer that the package does not hold (the
OpenGL and X11 libraries that match its graphics drivers; the .deb depends on their packages).
Before Qt starts, the program loads each of them (ctypes, no other program is started). When one
is missing, it names the library and the `sudo apt install` line, and stops with exit code 2."""

from __future__ import annotations

import os
import pathlib
import sys
from collections.abc import Callable

# The libraries that Qt (PySide6) loads from a Linux computer, and their Ubuntu packages. The
# package holds every other library (tools/freeze.py: SYSTEM_LIB, DEB_DEPENDS).
HOST_LIBRARIES = (
    ("libGLdispatch.so.0", "libglvnd0"),
    ("libGLX.so.0", "libglx0"),
    ("libGL.so.1", "libgl1"),
    ("libEGL.so.1", "libegl1"),
    ("libxcb.so.1", "libxcb1"),
)
MISSING_LIBRARIES = 2  # the exit code when a library of the computer is missing (as no Qt)


def _command(argv0: str) -> str:
    name = os.path.basename(argv0).lower()
    if name.endswith(".exe"):
        name = name[:-4]
    if name.endswith("-gui"):
        return "gui"
    if name == "wireviz":
        return "wireviz"
    return "cli"


def _load(soname: str) -> object:
    import ctypes

    return ctypes.CDLL(soname)


def missing_libraries(load: Callable[[str], object] | None = None) -> list[tuple[str, str]]:
    """(library, Ubuntu package) of each library of HOST_LIBRARIES that cannot be loaded."""
    missing = []
    for soname, package in HOST_LIBRARIES:
        try:
            (load or _load)(soname)
        except OSError:
            missing.append((soname, package))
    return missing


def missing_libraries_text(missing: list[tuple[str, str]]) -> str:
    packages = " ".join(dict.fromkeys(package for _, package in missing))
    return (
        "Harness Design Studio cannot start the Workbench: these libraries of the computer are "
        "missing: " + ", ".join(soname for soname, _ in missing) + ".\n"
        "Install them, then start the Workbench again:\n"
        f"  sudo apt install {packages}\n"
        "The command line works without them.\n"
    )


def _wants_gui(command: str, argv: list[str]) -> bool:
    """The Workbench: the -gui programs, and `harness-design-studio gui`."""
    return command == "gui" or (command == "cli" and argv[1:2] == ["gui"])


def bundled_dot(home: str) -> str | None:
    """The full path of the `dot` of the installation in the folder `home`, or None."""
    dot = os.path.join(home, "graphviz", "bin", "dot.exe" if sys.platform == "win32" else "dot")
    return dot if os.path.isfile(dot) else None


def _use_bundled_graphviz(home: str | None = None) -> None:
    home = home or os.path.dirname(os.path.realpath(sys.executable))
    # Windows: a program name without a folder is not looked up in the current folder (this
    # process and the programs that it starts; shutil.which honours it too)
    os.environ["NoDefaultCurrentDirectoryInExePath"] = "1"
    dot = bundled_dot(home)
    if dot is None:
        return
    # Windows: Graphviz reads its own folder in the ANSI code page; a folder with a letter outside
    # it (a per-user setup under an account name such as Łukasz) goes by its short name (R217)
    from hds.dot_names import readable_dot

    dot = readable_dot(dot)
    rest = os.environ.get("PATH", "")
    os.environ["PATH"] = os.path.dirname(dot) + (os.pathsep + rest if rest else "")
    # WireViz draws through the graphviz package, which starts DOT_BINARY: the full path, so that
    # no other `dot` (current folder, PATH) can run. This does not change src/wireviz.
    from graphviz.backend import dot_command

    dot_command.DOT_BINARY = pathlib.Path(dot)


def main() -> int:
    _use_bundled_graphviz()
    # a program without a console window (Windows) has no stdout and stderr
    for stream in ("stdout", "stderr"):
        if getattr(sys, stream) is None:
            setattr(sys, stream, open(os.devnull, "w", encoding="utf-8"))  # noqa: SIM115
    command = os.environ.pop("HDS_FROZEN_COMMAND", "") or _command(sys.argv[0])
    if sys.platform.startswith("linux") and _wants_gui(command, sys.argv):
        missing = missing_libraries()
        if missing:
            sys.stderr.write(missing_libraries_text(missing))
            return MISSING_LIBRARIES
    if command == "gui":
        from hds.gui.app import main as gui_main

        return int(gui_main() or 0)
    if command == "wireviz":
        from wireviz.wv_cli import wireviz

        return int(wireviz() or 0)
    from hds.cli import main as cli_main

    return int(cli_main() or 0)


if __name__ == "__main__":
    sys.exit(main())
