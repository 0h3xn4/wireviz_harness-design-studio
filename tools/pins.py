# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The pinned versions of packaging/constraints.txt: the exact versions of the Python packages
that make the release packages. Shared by build_installer.py (the build stops when an installed
version is another one) and release_bundle.py (the configuration file of a release). Standard
library only; no network."""

from __future__ import annotations

import re
from pathlib import Path

CONSTRAINTS = Path(__file__).resolve().parents[1] / "packaging" / "constraints.txt"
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
