# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""What the sheets of the 5.3 layout of a harness plan must hold, worked out again from the view.

    for want in front_expected(view, tool_line):   # Cover, Change_Register, ..., CON_...
        want.name, want.cells, want.opened, want.conditions, ...

`hds.ods.verify` reads the file and compares it with these. This package imports neither the
writer (`hds.ods.odf`) nor the layouts (`hds.ods.plan`, `hds.ods.layout53`): the words, the
places and the formulas of the sheets are stated here a second time. It works from the wires: the
groups of wires joined at splices (a splice or a solder joint is one node), the two ends of the
harness (a colouring in two by a walk in breadth, the inputs of a solder joint near, the sidecar
plan_side first: `_two_ends`), the row of each near pin and
the wire it takes, and then the cells. Each cell is a value and, for a formula cell, its formula
(OpenFormula, as the file stores it without `of:=`); a copy of an empty cell is no cell.

The package (roadmap R120, the way of R82 and R108) is a chain of modules, each built only on the
ones before it: `base` (the words, places and legend stated again, `Expect`), `ends_and_labels`
(the `CON_` sheets, the groups of joined wires, the two ends, `label_of`), `harness_rows` (the
harness sheet) and `cover_notes` (*Cover*, *Change_Register*, *Notes* and `front_expected`). The
package only re-exports their public names (and the two helpers that `hds.ods.verify` shares):
import from `hds.ods.verify53`."""

from __future__ import annotations

# the helpers that hds.ods.verify shares (not public names of the package)
from hds.ods.verify53.base import (
    A3_LANDSCAPE_MM,
    A3_PAGE_HEIGHT_MM,
    CHAR_MM,
    CON_HEAD,
    DEVICE_HEAD,
    DIRECTION,
    FIXED_SHEETS,
    K2_COLOR,
    K2_LENGTH,
    K2_SHIELD,
    K2_TYPE,
    K_COLOR,
    K_FAR_COLOR,
    K_FAR_DIR,
    K_FAR_FN,
    K_FAR_PINS,
    K_FAR_TYPE,
    K_JOINT,
    K_LENGTH,
    K_LEVEL,
    K_SHIELD,
    K_TYPE,
    LANDSCAPE_MM,
    LEAD_AFTER,
    LEAD_AT,
    LEAD_LINE,
    LEGEND,
    LENGTH_HEAD,
    LENGTH_NOTE,
    LINE_MM,
    MM,
    OVERVIEW_LINE,
    PAD_MM,
    PAGE_HEIGHT_MM,
    PORTRAIT_MM,
    POWER,
    ROLE,
    SEP,
    SIDE_HEAD,
    TO_FILL,
    WORK_SHEETS,
    Cells,
    Expect,
    Value,
    harness_sheet,
)

# the helpers that hds.ods.verify shares (not public names of the package)
from hds.ods.verify53.base import _lead as _lead
from hds.ods.verify53.base import _spliced as _spliced
from hds.ods.verify53.cover_notes import (
    COVER_FIELDS,
    front_expected,
)
from hds.ods.verify53.ends_and_labels import (
    LABEL_FIELDS,
    LABEL_FORMATS,
    Node,
    label_of,
)

__all__ = [
    "CHAR_MM",
    "CON_HEAD",
    "COVER_FIELDS",
    "Cells",
    "DEVICE_HEAD",
    "DIRECTION",
    "Expect",
    "FIXED_SHEETS",
    "K2_COLOR",
    "K2_LENGTH",
    "K2_SHIELD",
    "K2_TYPE",
    "K_COLOR",
    "K_FAR_COLOR",
    "K_FAR_DIR",
    "K_FAR_FN",
    "K_FAR_PINS",
    "K_FAR_TYPE",
    "K_JOINT",
    "K_LENGTH",
    "K_LEVEL",
    "K_SHIELD",
    "K_TYPE",
    "LABEL_FIELDS",
    "LABEL_FORMATS",
    "LANDSCAPE_MM",
    "LEAD_AFTER",
    "LEAD_AT",
    "LEAD_LINE",
    "LEGEND",
    "LENGTH_HEAD",
    "LENGTH_NOTE",
    "LINE_MM",
    "MM",
    "Node",
    "OVERVIEW_LINE",
    "PAD_MM",
    "A3_LANDSCAPE_MM",
    "A3_PAGE_HEIGHT_MM",
    "PAGE_HEIGHT_MM",
    "PORTRAIT_MM",
    "POWER",
    "ROLE",
    "SEP",
    "SIDE_HEAD",
    "TO_FILL",
    "Value",
    "WORK_SHEETS",
    "front_expected",
    "harness_sheet",
    "label_of",
]
