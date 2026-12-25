# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Highlight on the System tab (roadmap R57, R156, R170): the names of `hds.block_highlight`,
where the highlight is worked out without Qt, so that `blocks export --highlight` (R140) draws
the same items faint as the canvas."""

from __future__ import annotations

from hds.block_highlight import (
    BOUNDARY,
    CHANGED,
    EMPTY_FIELD,
    FROM_HARNESSES,
    HARNESS_KIND,
    LINK_KINDS,
    NOT_BUILT,
    REDUNDANT,
    REQUIREMENT,
    TYPES,
    Highlight,
    Lit,
    empty_fields,
    kind_links,
    kinds_used,
    lit,
    only_started,
    open_links,
    toggled,
)

__all__ = [
    "BOUNDARY",
    "CHANGED",
    "EMPTY_FIELD",
    "FROM_HARNESSES",
    "HARNESS_KIND",
    "LINK_KINDS",
    "NOT_BUILT",
    "REDUNDANT",
    "REQUIREMENT",
    "TYPES",
    "Highlight",
    "Lit",
    "empty_fields",
    "kind_links",
    "kinds_used",
    "lit",
    "only_started",
    "open_links",
    "toggled",
]
