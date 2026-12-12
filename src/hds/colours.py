# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The colour codes of WireViz with their hex values and names, read in one place.

    COLOUR_HEX["RD"] == "#ff0000"      COLOUR_NAMES["RD"] == "red"

`wireviz.wv_colors` keeps these tables under private names (`_color_hex`, `_color_full`). This
module is the only one of hds that reads them, so a WireViz update that renames them changes one
file (audit AUD-84). The tables are the ones of WireViz, not a copy: read-only views, so no hds
code can change the colours that WireViz draws with."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

from wireviz.wv_colors import _color_full, _color_hex

# The hex colour of each two-letter code (`"RD"` -> `"#ff0000"`), as WireViz draws it.
COLOUR_HEX: Mapping[str, str] = MappingProxyType(_color_hex)
# The name of each two-letter code (`"RD"` -> `"red"`), as WireViz writes it in a BOM.
COLOUR_NAMES: Mapping[str, str] = MappingProxyType(_color_full)

__all__ = ["COLOUR_HEX", "COLOUR_NAMES"]
