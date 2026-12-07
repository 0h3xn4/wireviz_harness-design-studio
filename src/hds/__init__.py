# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Harness Design Studio on the WireViz core.

`hds` reads and writes pure WireViz YAML, and calls `wireviz.parse()` for every diagram, BOM and
harness object. Engineering data that WireViz does not hold lives in an optional sidecar file
`<harness>.meta.yaml` and a small `config/` folder (see `hds.meta` and `hds.config`)."""

__version__ = "6.0.0.dev0"
