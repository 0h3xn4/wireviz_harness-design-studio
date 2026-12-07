# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Bundled resources (the offline user guide, example projects and templates, fonts)."""

import sys
from pathlib import Path


def guide_path() -> Path | None:
    """The bundled user guide (HTML), also inside a PyInstaller build; None if it is missing."""
    roots = [Path(__file__).parent]
    frozen = getattr(sys, "_MEIPASS", None)
    if frozen:
        roots.insert(0, Path(frozen) / "harness_design_studio" / "resources")
    for root in roots:
        candidate = root / "guide" / "index.html"
        if candidate.is_file():
            return candidate
    return None


def examples_path() -> Path | None:
    """The bundled example projects and templates, also inside a PyInstaller build."""
    roots = [Path(__file__).parent]
    frozen = getattr(sys, "_MEIPASS", None)
    if frozen:
        roots.insert(0, Path(frozen) / "harness_design_studio" / "resources")
    for root in roots:
        candidate = root / "examples"
        if (candidate / "projects").is_dir():
            return candidate
    return None


def fonts_path() -> Path | None:
    """The bundled Inter and JetBrains Mono fonts (TrueType, SIL OFL), also when frozen."""
    roots = [Path(__file__).parent]
    frozen = getattr(sys, "_MEIPASS", None)
    if frozen:
        roots.insert(0, Path(frozen) / "harness_design_studio" / "resources")
    for root in roots:
        candidate = root / "fonts"
        if candidate.is_dir() and any(candidate.glob("*.ttf")):
            return candidate
    return None


def licences_path() -> Path | None:
    """The folder with the licence text of this program (GPL-3.0-only), also when frozen."""
    roots = [Path(__file__).parent]
    frozen = getattr(sys, "_MEIPASS", None)
    if frozen:
        roots.insert(0, Path(frozen) / "harness_design_studio" / "resources")
    for root in roots:
        candidate = root / "licences"
        if (candidate / "GPL-3.0-only.txt").is_file():
            return candidate
    return None


def ground_equipment_path() -> Path | None:
    """The ground equipment templates (`NAME.device.json`, design of 5.5.0 section 5), also when
    frozen."""
    roots = [Path(__file__).parent]
    frozen = getattr(sys, "_MEIPASS", None)
    if frozen:
        roots.insert(0, Path(frozen) / "harness_design_studio" / "resources")
    for root in roots:
        candidate = root / "ground_equipment"
        if candidate.is_dir() and any(candidate.glob("*.device.json")):
            return candidate
    return None
