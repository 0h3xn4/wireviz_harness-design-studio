# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""What every command of the command line shares: the exit codes, the output and the checks of
its arguments.

The command modules (`harness_commands`, `config_commands`, `wires_commands`,
`library_commands`, `parts_commands`, `signal_commands`, `import_commands`, `blocks_commands`,
`types_commands`, `changes_commands`) import only this module of `hds.cli`; `hds.cli` builds the
parser from them and runs the command (roadmap R77)."""

from __future__ import annotations

import sys
from pathlib import Path

OK, FAIL, USAGE = 0, 1, 2
# `import-tool`: the files are written, but lengths without a unit are not (WireViz would read
# them in metres; HF2-18, HF3-05): a script that checks only the exit code sees it.
BARE_LENGTHS = 3
NOT_ALL_READ = 3  # blocks import-list: a row or a cell of the list was not read

PROG = "harness-design-studio"  # `hds` is a short alias of the same command


class UsageError(Exception):
    """The command was used the wrong way (exit code 2)."""


def _out(text: str) -> None:
    print(text)


def _err(text: str) -> None:
    print(text, file=sys.stderr)


# ---- helpers ------------------------------------------------------------------------------------
def _input(path: str) -> Path:
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"There is no file {p}.")
    return p


def _config_dir(path: str | None) -> Path | None:
    if path is None:
        return None
    p = Path(path)
    if not p.is_dir():
        raise FileNotFoundError(f"There is no config folder {p}.")
    return p


# `--config none`: no config folder, also when `config/` is next to the harness (HF5-10)
NO_CONFIG = "none"


def _harness_config(path: str | None, harness: Path) -> tuple[Path | None, bool]:
    """The config folder of a command on one harness file: `--config DIR`; `none` for none;
    without `--config`, `config/` next to the harness when it exists, as the Workbench, `drc
    --project` and `export --project` take it (HF5-10). Returns the folder and whether it was
    taken by that default (so that the command can say which folder it read)."""
    if path is not None and path.strip().lower() == NO_CONFIG:
        return None, False
    if path is not None:
        return _config_dir(path), False
    folder = harness.parent / "config"
    return (folder, True) if folder.is_dir() else (None, False)


def _count_of(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")
