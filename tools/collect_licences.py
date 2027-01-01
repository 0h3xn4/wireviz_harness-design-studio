# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The licence of every runtime dependency, read from the metadata of the installed distributions,
and whether it may be combined with this GPL-3.0-only program.

The allow-list holds the licences that the runtime dependencies really declare (checked on the
installed distributions: click BSD-3-Clause, PyYAML MIT, pillow MIT-CMU, graphviz MIT, openpyxl and
et-xmlfile MIT, defusedxml PSFL, PySide6-Essentials and shiboken6 "LGPL-3.0-only OR GPL-2.0-only
OR GPL-3.0-only", colorama on Windows BSD) plus the other common GPL-3.0-compatible licences.
A licence that is not on the list, an empty or unknown licence, and an exception (WITH) are
rejected: a person must check it and extend the list.

The third-party works bundled inside the `hds` package itself (the Inter and JetBrains Mono fonts,
SIL OFL 1.1; the icon geometry of Lucide, ISC, with parts from Feather, MIT) are listed in
`BUNDLED`, with the licence text that ships beside them as package data.

Usage: python tools/collect_licences.py [--json] [--no-extras] [--dest DIR]
  --dest DIR copies the licence files that each distribution ships into DIR/<name>/, and the
  licence texts of the bundled works into DIR/hds-bundled/.
Exit code: 0 every licence is allowed, 1 a licence is rejected, a dependency is not installed or
the licence text of a bundled work is missing.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any

from runtime_deps import DEFAULT_EXTRAS, licence_of, runtime_closure

# SPDX ids that may be combined with GPL-3.0-only (upper case: SPDX ids ignore case)
ALLOWED = frozenset(
    s.upper()
    for s in (
        "MIT", "MIT-CMU", "BSD", "BSD-2-Clause", "BSD-3-Clause", "Apache-2.0", "PSF-2.0",
        "Python-2.0", "ISC", "HPND", "MPL-2.0", "LGPL-3.0-only", "LGPL-3.0-or-later",
        "GPL-3.0-only", "GPL-3.0-or-later", "OFL-1.1",
    )
)  # fmt: skip
# Names that distributions write into the License field instead of an SPDX id
ALIASES = {
    "MIT LICENSE": "MIT",
    "BSD LICENSE": "BSD",
    "PSFL": "PSF-2.0",
    "PSF": "PSF-2.0",
    "PYTHON SOFTWARE FOUNDATION LICENSE": "PSF-2.0",
    "APACHE SOFTWARE LICENSE": "Apache-2.0",
    "APACHE 2.0": "Apache-2.0",
    "APACHE LICENSE 2.0": "Apache-2.0",
    "ISC LICENSE (ISCL)": "ISC",
    "MOZILLA PUBLIC LICENSE 2.0 (MPL 2.0)": "MPL-2.0",
    "GNU GENERAL PUBLIC LICENSE V3 (GPLV3)": "GPL-3.0-only",
    "GNU LESSER GENERAL PUBLIC LICENSE V3 (LGPLV3)": "LGPL-3.0-only",
}
ROOT = Path(__file__).resolve().parents[1]
RESOURCES = ROOT / "src" / "hds" / "gui" / "resources"
FONTS = ROOT / "src" / "hds" / "fonts"
# Third-party works inside the hds package: (name, licence, licence text shipped beside it)
BUNDLED: tuple[tuple[str, str, Path], ...] = (
    ("Inter (font)", "OFL-1.1", FONTS / "OFL-1.1-Inter.txt"),
    ("JetBrains Mono (font)", "OFL-1.1", FONTS / "OFL-1.1-JetBrains-Mono.txt"),
    ("Lucide and Feather (icon geometry)", "ISC AND MIT", RESOURCES / "LICENSE-icons.txt"),
)
LICENCE_FILE = re.compile(r"(^|/)(licen[sc]e|copying|notice)[^/]*$", re.IGNORECASE)
# The Windows wheels of Qt for Python ship the notice of the commercial Qt licence
# (LicenseRef-Qt-Commercial.txt). This program uses Qt under the LGPL-3.0-only (one of the options
# of the licence expression of the wheels) and holds no commercial Qt licence, so that notice is
# not copied: it would read as if the program were under it. LGPL-3.0.txt is in LICENSES/.
NOT_OURS = re.compile(r"(^|/)LicenseRef-Qt-Commercial[^/]*$", re.IGNORECASE)


# Python code whose name looks like a licence file: graphviz/copying.py is the module that copies
# graphs, and pip lists its __pycache__/copying.cpython-314.pyc in RECORD too (VAL3-05: the .deb
# carried that .pyc in LICENSES, lintian package-installs-python-bytecode)
CODE_FILE = re.compile(r"(^|/)__pycache__/|\.(py|pyc|pyo|pyi|pyd|so)$", re.IGNORECASE)


def licence_file(path: str) -> bool:
    """Whether a file of a distribution is a licence file (by its name; no Python code)."""
    return bool(LICENCE_FILE.search(path)) and not CODE_FILE.search(path)


def shipped_licence_file(path: str) -> bool:
    """Whether a file of a distribution is a licence file that the packages carry."""
    return licence_file(path) and not NOT_OURS.search(path)


def _tokens(text: str) -> list[str]:
    return re.findall(r"\(|\)|[^\s()]+", text)


def _parse(tokens: list[str], pos: int) -> tuple[bool, int]:
    """expr := term (OR term)* ; term := factor (AND factor)* ; factor := ( expr ) | ID"""

    def factor(i: int) -> tuple[bool, int]:
        if i >= len(tokens):
            raise ValueError("unexpected end")
        if tokens[i] == "(":
            ok, i = expr(i + 1)
            if i >= len(tokens) or tokens[i] != ")":
                raise ValueError("missing )")
            return ok, i + 1
        if tokens[i].upper() in ("AND", "OR", "WITH", ")"):
            raise ValueError(f"unexpected {tokens[i]}")
        ok = tokens[i].upper() in ALLOWED
        if i + 1 < len(tokens) and tokens[i + 1].upper() == "WITH":
            raise ValueError("licence exceptions need a review")
        return ok, i + 1

    def term(i: int) -> tuple[bool, int]:
        ok, i = factor(i)
        while i < len(tokens) and tokens[i].upper() == "AND":
            more, i = factor(i + 1)
            ok = ok and more
        return ok, i

    def expr(i: int) -> tuple[bool, int]:
        ok, i = term(i)
        while i < len(tokens) and tokens[i].upper() == "OR":
            more, i = term(i + 1)
            ok = ok or more
        return ok, i

    return expr(pos)


def classify(licence: str) -> str:
    """ "allowed" or "rejected" for a licence string (an SPDX expression or a common name)."""
    text = " ".join(licence.split())
    if not text:
        return "rejected"
    text = ALIASES.get(text.upper(), text)
    tokens = _tokens(text)
    try:
        ok, end = _parse(tokens, 0)
    except ValueError:
        return "rejected"
    return "allowed" if ok and end == len(tokens) else "rejected"


def collect(extras: tuple[str, ...] = DEFAULT_EXTRAS) -> tuple[list[dict[str, Any]], list[str]]:
    """One row per runtime distribution (sorted by name), and the ones that are not installed."""
    closure = runtime_closure(extras=extras)
    rows = []
    for key in closure.names():
        dist = closure.dists[key]
        lic = licence_of(dist)
        files = sorted(f.as_posix() for f in (dist.files or []) if licence_file(f.as_posix()))
        rows.append(
            {
                "name": dist.metadata["Name"],
                "version": dist.version,
                "licence": lic or "UNKNOWN",
                "verdict": classify(lic),
                "files": files,
            }
        )
    return rows, closure.missing


def bundled() -> list[dict[str, Any]]:
    """One row per bundled third-party work: its licence, the verdict and the licence text."""
    rows = []
    for name, lic, text in BUNDLED:
        present = text.is_file()
        rows.append(
            {
                "name": name,
                "licence": lic,
                "verdict": classify(lic) if present else "missing licence text",
                "files": [text.relative_to(ROOT).as_posix()],
            }
        )
    return rows


def copy_files(dest: Path, extras: tuple[str, ...] = DEFAULT_EXTRAS) -> None:
    closure = runtime_closure(extras=extras)
    for key in closure.names():
        dist = closure.dists[key]
        for f in dist.files or []:
            if shipped_licence_file(f.as_posix()):
                src = Path(str(dist.locate_file(f)))
                if src.is_file():
                    target = dest / key / src.name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(src, target)
    for _name, _lic, text in BUNDLED:
        if text.is_file():
            target = dest / "hds-bundled" / text.name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(text, target)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Licences of the runtime dependencies")
    ap.add_argument("--json", action="store_true", help="print JSON")
    ap.add_argument("--no-extras", action="store_true", help="without the `gui` extra")
    ap.add_argument("--dest", type=Path, help="copy the licence files into this folder")
    args = ap.parse_args(argv)
    extras = () if args.no_extras else DEFAULT_EXTRAS
    rows, missing = collect(extras)
    if args.dest:
        copy_files(args.dest, extras)
    inside = bundled()
    rejected = [r for r in rows + inside if r["verdict"] != "allowed"]
    if args.json:
        print(json.dumps({"dependencies": rows, "bundled": inside, "missing": missing}, indent=2))
    else:
        for r in rows:
            print(f"{r['verdict']:<9} {r['name']} {r['version']}: {r['licence']}")
        for r in inside:
            print(f"{r['verdict']:<9} bundled {r['name']}: {r['licence']} ({r['files'][0]})")
        for m in missing:
            print(f"missing   {m}: not installed, licence not checked")
        print(
            f"{len(rows)} distributions, {len(inside)} bundled works, {len(rejected)} rejected, "
            f"{len(missing)} not installed"
        )
    return 1 if rejected or missing else 0


if __name__ == "__main__":
    sys.exit(main())
