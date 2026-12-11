# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The pinned versions of packaging/constraints.txt: the exact versions of the Python packages
that make the release packages. Shared by build_installer.py (the build stops when an installed
version is another one) and release_bundle.py (the configuration file of a release); and the
Graphviz version of each platform in packaging/graphviz.txt (freeze.py stops the build on another
one). Standard library only; no network."""

from __future__ import annotations

import re
from pathlib import Path

CONSTRAINTS = Path(__file__).resolve().parents[1] / "packaging" / "constraints.txt"
GRAPHVIZ = CONSTRAINTS.with_name("graphviz.txt")
PLATFORMS = ("linux", "windows")
PIN_LINE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([0-9][A-Za-z0-9.+!-]*)$")


def norm(name: str) -> str:
    """The normalised name of a distribution (PEP 503)."""
    return re.sub(r"[-_.]+", "-", name).lower()


def read_pins(path: Path = CONSTRAINTS) -> dict[str, str]:
    """{normalised name: version} of a constraints file. Each line that is not empty and not a
    comment must be `name==version`; a name must not come twice."""
    pins: dict[str, str] = {}
    for n, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = PIN_LINE.match(line)
        if not m:
            raise ValueError(f"{path.name} line {n}: not 'name==version': {line!r}")
        name = norm(m.group(1))
        if name in pins:
            raise ValueError(f"{path.name} line {n}: {name} twice")
        pins[name] = m.group(2)
    return pins


def read_graphviz_pins(path: Path = GRAPHVIZ) -> dict[str, str]:
    """{platform: Graphviz version} of packaging/graphviz.txt: one `platform version` per line,
    for each of PLATFORMS exactly once."""
    pins: dict[str, str] = {}
    for n, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if (
            len(parts) != 2
            or parts[0] not in PLATFORMS
            or not re.fullmatch(r"\d+(\.\d+)+", parts[1])
        ):
            raise ValueError(f"{path.name} line {n}: not '<linux|windows> <version>': {line!r}")
        if parts[0] in pins:
            raise ValueError(f"{path.name} line {n}: {parts[0]} twice")
        pins[parts[0]] = parts[1]
    missing = [p for p in PLATFORMS if p not in pins]
    if missing:
        raise ValueError(f"{path.name}: no version for {', '.join(missing)}")
    return pins


def graphviz_problem(platform: str, found: str, path: Path = GRAPHVIZ) -> str | None:
    """Why the Graphviz version `found` (dot -V) cannot go into the package of `platform`."""
    want = read_graphviz_pins(path)[platform]
    if found != want:
        return (
            f"Graphviz {found} is installed, packaging/graphviz.txt pins {want} for {platform} "
            "(install that version, or change the pin together with a green package build)"
        )
    return None
