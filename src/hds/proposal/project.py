# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""What a proposal reads from a project folder (roadmap R222): the harnesses against the block
diagram, their kinds and the box connectors they take, the connector library and the category
pairs of `config/segregation.json`. The command line and the Workbench read it the same way."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from hds.adapter import HarnessView
from hds.block_harness import kinds_of_harnesses, project_library
from hds.block_verify import Verification, verify
from hds.blocks import Diagram
from hds.config import CHECKS, ConfigError, load_config
from hds.drc import box_uses
from hds.library import Library
from hds.proposal.links import BoxUse

SEGREGATION_KEY = "category_pairs_to_separate"


@dataclass(frozen=True)
class ProjectFacts:
    """The facts of a folder that `hds.proposal.propose` takes."""

    result: Verification
    library: Library | None
    harness_kinds: dict[str, str | None]
    uses: tuple[tuple[str, str | None, Sequence[BoxUse]], ...]
    pairs: tuple[tuple[str, str], ...] | None
    pairs_why: str


def category_pairs(config_dir: Path | None) -> tuple[tuple[tuple[str, str], ...] | None, str]:
    """`config/segregation.json` `category_pairs_to_separate`, and why it is not used (None:
    no file, a placeholder that no person reviewed, no such key or a broken value), as the
    rule `category-mixed` reads it."""
    try:
        config = load_config(config_dir)
    except ConfigError as exc:
        return None, str(exc).rstrip(".")
    f = config.file("segregation")
    if not f.present:
        return None, "config/segregation.json does not exist"
    if f.placeholder:
        return None, f"{f.label} is a placeholder (not reviewed by a person yet)"
    value: Any = f.values().get(SEGREGATION_KEY)
    if value is None:
        return None, f"{f.label}: {SEGREGATION_KEY} is not set"
    check = CHECKS.get(("segregation", SEGREGATION_KEY))
    if check is not None and not check.check(value):
        return None, f"{f.label}: {SEGREGATION_KEY} must be {check.what}"
    return tuple((str(a), str(b)) for a, b in value), ""


def read_facts(
    folder: Path,
    diagram: Diagram,
    views: Sequence[tuple[str, HarnessView]],
    config_dir: Path | None = None,
    library: Library | None = None,
    result: Verification | None = None,
) -> ProjectFacts:
    """The facts of `folder` (`views`: its harnesses, `hds.connection_list.load_views`;
    `config_dir`: its config folder, default `folder/config`). `library` and `result` skip
    reading them again when the caller has them."""
    config = config_dir if config_dir is not None else folder / "config"
    lib = library if library is not None else project_library(folder, config)
    pairs, why = category_pairs(config if config.is_dir() else None)
    return ProjectFacts(
        result if result is not None else verify(diagram, views),
        lib,
        kinds_of_harnesses(views),
        tuple(
            (name.removesuffix(".yml"), view.meta.harness.kind, box_uses(view))
            for name, view in views
        ),
        pairs,
        why,
    )
