# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The start script of the frozen program (the .deb, the .tar.gz and the Windows packages).

One program holds Python, the packages, Qt and Graphviz. The name it is started with selects the
command: `harness-design-studio` and `hds` start the command line, `harness-design-studio-gui` and
`hds-gui` the Workbench, `wireviz` the WireViz command line. On Windows the .cmd files in bin\\
set HDS_FROZEN_COMMAND instead (Windows has no links). The Graphviz `dot` of the installation
goes first on the PATH, so WireViz uses it and no Graphviz must be installed."""

from __future__ import annotations

import os
import sys


def _command(argv0: str) -> str:
    name = os.path.basename(argv0).lower()
    if name.endswith(".exe"):
        name = name[:-4]
    if name.endswith("-gui"):
        return "gui"
    if name == "wireviz":
        return "wireviz"
    return "cli"


def _use_bundled_graphviz() -> None:
    home = os.path.dirname(os.path.realpath(sys.executable))
    bin_dir = os.path.join(home, "graphviz", "bin")
    if os.path.isdir(bin_dir):
        os.environ["PATH"] = bin_dir + os.pathsep + os.environ.get("PATH", "")


def main() -> int:
    _use_bundled_graphviz()
    # a program without a console window (Windows) has no stdout and stderr
    for stream in ("stdout", "stderr"):
        if getattr(sys, stream) is None:
            setattr(sys, stream, open(os.devnull, "w", encoding="utf-8"))  # noqa: SIM115
    command = os.environ.pop("HDS_FROZEN_COMMAND", "") or _command(sys.argv[0])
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
