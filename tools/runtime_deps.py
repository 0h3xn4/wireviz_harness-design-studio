# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The runtime dependency closure of the `harness-design-studio` distribution (with the WireViz
core), read from the metadata of the installed distributions. Shared by gen_sbom.py,
collect_licences.py and check_vulnerabilities.py. Standard library and `packaging` only; no
network."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from importlib import metadata

from packaging.requirements import Requirement

ROOT_DIST = "harness-design-studio"
DEFAULT_EXTRAS = ("gui",)  # the Workbench is part of what is shipped; `dev` never is
# Distributions that a runtime distribution imports without declaring them: PyInstaller follows the
# import and puts them into the frozen program, so they are part of what is shipped (licence text,
# SBOM, SOURCES.txt, CREDITS.md). name -> (the distribution that imports it, where).
# tools/freeze.py (check_python_closure) stops a build that holds any other undeclared one.
IMPORTED_UNDECLARED: dict[str, tuple[str, str]] = {
    "typing_extensions": (
        "click",
        "click/decorators.py, click/types.py, click/shell_completion.py",
    ),
}


def norm(name: str) -> str:
    """The normalised name of a distribution (PEP 503)."""
    return re.sub(r"[-_.]+", "-", name).lower()


@dataclass
class Closure:
    root: metadata.Distribution
    dists: dict[str, metadata.Distribution] = field(default_factory=dict)  # norm name -> dist
    edges: dict[str, list[str]] = field(default_factory=dict)  # norm name -> norm names it needs
    missing: list[str] = field(default_factory=list)  # required but not installed

    def names(self) -> list[str]:
        return sorted(self.dists)


def runtime_closure(root: str = ROOT_DIST, extras: tuple[str, ...] = DEFAULT_EXTRAS) -> Closure:
    """Every installed distribution the root needs at run time (the root itself included), with
    the given extras of the root only. Markers are evaluated for this computer."""
    root_dist = metadata.distribution(root)
    closure = Closure(root_dist)
    todo: list[tuple[str, frozenset[str]]] = [(root, frozenset(extras))]
    seen: set[tuple[str, frozenset[str]]] = set()
    while todo:
        name, wanted = todo.pop()
        key = norm(name)
        if (key, wanted) in seen:
            continue
        seen.add((key, wanted))
        try:
            dist = closure.dists.get(key) or metadata.distribution(name)
        except metadata.PackageNotFoundError:
            if name not in closure.missing:
                closure.missing.append(name)
            continue
        closure.dists[key] = dist
        needs = closure.edges.setdefault(key, [])
        for line in dist.requires or []:
            req = Requirement(line)
            if req.marker is not None and not any(
                req.marker.evaluate({"extra": e}) for e in (*sorted(wanted), "")
            ):
                continue
            if norm(req.name) not in needs:
                needs.append(norm(req.name))
            todo.append((req.name, frozenset(req.extras)))
    if norm(root) == norm(ROOT_DIST):
        for name, (by, _where) in IMPORTED_UNDECLARED.items():
            if norm(by) not in closure.dists:
                continue
            try:
                closure.dists[norm(name)] = metadata.distribution(name)
            except metadata.PackageNotFoundError:
                continue
            closure.edges.setdefault(norm(name), [])
            if norm(name) not in closure.edges.setdefault(norm(by), []):
                closure.edges[norm(by)].append(norm(name))
    closure.missing.sort()
    for key in closure.edges:
        closure.edges[key] = sorted(n for n in closure.edges[key] if n in closure.dists)
    return closure


# Trove classifiers -> SPDX ids, for distributions that declare no License-Expression
CLASSIFIERS = {
    "MIT License": "MIT",
    "BSD License": "BSD",
    "Apache Software License": "Apache-2.0",
    "Python Software Foundation License": "PSF-2.0",
    "ISC License (ISCL)": "ISC",
    "Mozilla Public License 2.0 (MPL 2.0)": "MPL-2.0",
    "GNU General Public License v3 (GPLv3)": "GPL-3.0-only",
    "GNU General Public License v3 or later (GPLv3+)": "GPL-3.0-or-later",
    "GNU Lesser General Public License v3 (LGPLv3)": "LGPL-3.0-only",
    "GNU Lesser General Public License v3 or later (LGPLv3+)": "LGPL-3.0-or-later",
    "Historical Permission Notice and Disclaimer (HPND)": "HPND",
}


def licence_of(dist: metadata.Distribution) -> str:
    """The licence a distribution declares: License-Expression, else a short License field, else
    its licence classifiers (joined with AND). "" when it declares none."""
    meta = dist.metadata
    expr = (meta.get("License-Expression") or "").strip()
    if expr:
        return expr
    text = (meta.get("License") or "").strip()
    if text and "\n" not in text and len(text) <= 100 and text.upper() != "UNKNOWN":
        return text
    found = []
    for c in meta.get_all("Classifier") or []:
        parts = [p.strip() for p in c.split("::")]
        if (
            parts[0] == "License"
            and len(parts) > 1
            and parts[-1] not in ("OSI Approved", "DFSG approved")
        ):
            found.append(CLASSIFIERS.get(parts[-1], parts[-1]))
    return " AND ".join(dict.fromkeys(found))
