# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""What the actions of the command `blocks` share (roadmap R183): the project folder, its block
diagram, the harnesses of the folder against it, the note on a Workbench that holds the diagram
open and the write of the files of a change as one step. It imports only `hds.cli.base` of
`hds.cli`; `blocks_drawing`, `blocks_edits` and `blocks_commands` are built on it."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from hds.cli.base import FAIL, OK, PROG, _err, _out

FOLDER_HELP = "the project folder that holds system.blocks.yaml (default: this folder)"


def _blocks_folder(args: argparse.Namespace) -> Path:
    if getattr(args, "items", None) is not None:  # new-harness: IF ... [DIR]
        args.ids, args.folder = _ids_and_folder(args.items)
    folder = Path(args.folder)
    if not folder.is_dir():
        raise FileNotFoundError(f"There is no folder {folder}.")
    return folder


def _ids_and_folder(items: list[str]) -> tuple[list[str], str]:
    """`blocks new-harness [IF ...] [DIR]`: the last word is the project folder when it is a
    folder, else the folder is this one."""
    if items and Path(items[-1]).is_dir():
        return items[:-1], items[-1]
    return list(items), "."


def _diagram(folder: Path, config_arg: str | None = None) -> Any:
    """The block diagram of the folder, with the types of its config folder (`--config`, else
    `DIR/config`; `config/types.json`)."""
    from hds.blocks import FILE_NAME, blocks_path, load_blocks, project_types

    path = blocks_path(folder)
    if not path.is_file():
        raise FileNotFoundError(
            f"There is no block diagram {FILE_NAME} in {folder}; a project has one, next to its "
            "harnesses (docs/BLOCKS_FORMAT.md)."
        )
    config_dir = Path(config_arg) if config_arg is not None else folder / "config"
    return load_blocks(path, project_types(config_dir if config_dir.is_dir() else None))


def _verification(folder: Path, diagram: Any) -> Any:
    """The harnesses of `folder` against `diagram` (`blocks verify`), for a highlight that the
    harnesses decide. Raises OSError or ValueError when a harness cannot be read."""
    from hds.block_verify import verify
    from hds.connection_list import load_views

    views = load_views(folder) if any(folder.glob("*.yml")) else []
    return verify(diagram, views)


def _lock_note(folder: Path, harnesses: bool = False) -> None:
    """Say when a Workbench holds the block diagram of `folder` open (its lock file names it),
    as `changes` does for a harness (R175, CHKF-12): it reads the new files when it comes to
    the front, and a save there puts its change on the new file (CHKF-11)."""
    from hds.blocks import FILE_NAME, blocks_path
    from hds.files import FileLock

    holder = FileLock(blocks_path(folder)).holder()
    if holder is None:
        return
    what = "the new harnesses" if harnesses else "the new file"
    _err(
        f"note: {FILE_NAME} is open in a Workbench ({holder.describe()}); it reads {what} when "
        "it comes to the front, and a change saved there is put on the new file."
    )


def _write_all(writes: dict[Path, str]) -> int:
    """Write the files of a change that runs through the project as one step
    (`hds.files.write_files`) and say which were written; after a failure, say why and that
    nothing was changed (or which old contents are in their `.bak`). Code 0 or 1."""
    from hds.files import PairError, files_message, write_files

    try:
        written = write_files(writes)
    except PairError as exc:
        _err(f"{PROG} blocks: {files_message(exc)}")
        return FAIL
    for path in written:
        _out(f"wrote {path} (the old file is in {path.name}.bak)")
    return OK
