# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""What the commands on one harness file share (roadmap R183): the config folder of a harness,
the harness read through `hds.adapter` with its sidecar and config, and the lines that name the
config files it used. It imports only `hds.cli.base` of `hds.cli`; `harness_export` and
`harness_commands` are built on it."""

from __future__ import annotations

import argparse
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from hds.cli.base import (
    _harness_config,
    _input,
    _out,
)

if TYPE_CHECKING:
    from hds.adapter import HarnessView


def _config_of(args: argparse.Namespace, say: Callable[[str], None] | None = None) -> Path | None:
    """The config folder of the harness `args.file` (`_harness_config`). With `say`, a folder
    taken by default is named first: "config folder: config (next to the harness; --config
    none for none)"."""
    folder, default = _harness_config(args.config, _input(args.file))
    if default and folder is not None and say is not None:
        say(DEFAULT_CONFIG_LINE.format(folder=folder))
    return folder


DEFAULT_CONFIG_LINE = "config folder: {folder} (next to the harness; --config none for none)"


def _view(args: argparse.Namespace, say: Callable[[str], None] | None = None) -> HarnessView:
    from hds.adapter import load_harness

    meta = args.meta
    if meta is not None and not Path(meta).is_file():
        raise FileNotFoundError(f"There is no meta file {meta}.")
    return load_harness(_input(args.file), meta, _config_of(args, say))


def _config_used(view: HarnessView) -> None:
    """Print which config files the harness used (the base files or those of its kind)."""
    from hds.config import config_lines, config_record

    for line in config_lines(config_record(view.config)):
        _out(line)
