# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Harness Design Studio on the WireViz core.

`hds` reads and writes pure WireViz YAML, and calls `wireviz.parse()` for every diagram, BOM and
harness object. Engineering data that WireViz does not hold lives in an optional sidecar file
`<harness>.meta.yaml` and a small `config/` folder (see `hds.meta` and `hds.config`)."""

__version__ = "6.42.1"

#: The line at the foot of every PDF that hds draws (the harness print sheet, the connection
#: overview, the block diagram): the short disclaimer of DISCLAIMER.md, so that it stays with the
#: document when it is passed on. Plain ASCII: the PDF standard fonts hold it.
OUTPUT_NOTICE = (
    "Made with Harness Design Studio: no warranty, not certified for any use. "
    "Qualified engineers must check this document before it is used."
)
