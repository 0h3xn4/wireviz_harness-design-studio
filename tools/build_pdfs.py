# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Build the documentation set as PDF documents: one PDF per document of `catalogue()`, each with a
cover, a document control page, a table of contents with page numbers, numbered sections, a running
header and footer, and bookmarks.

The Markdown files stay the source: this tool only lays them out. A document is one or more
Markdown files in a fixed order (two documents, the index and the installation guide, are made by
this tool from the catalogue, the README and tools/build_installer.py). The tool renders the
Markdown with markdown-it-py to HTML, prints the HTML with the local Chromium of Playwright, reads
the page of each heading from the bookmarks of that first print (pypdf), and prints again with the
page numbers in the table of contents. It reads no remote data: a remote picture (a badge, for
example) is left out.

This is a build tool, not a part of the product. It needs markdown-it-py and pypdf (the `dev`
extra) and Playwright with its Chromium (`python -m playwright install chromium`).

The release workflow builds the set once and gives the folder to tools/build_installer.py
--docs: the PDF documents are in the installer packages (the .deb, the .tar.gz, the .zip and the
Windows setup), not separate files of the release. `--list` and `--check` need only the
standard library: the check of a release uses them on the installed packages.

Usage: python tools/build_pdfs.py [--out DIR] [--only NUMBER ...] [--html]
       (default out: dist/docs-pdf; --html also keeps the HTML of each document)
       python tools/build_pdfs.py --list [--version VERSION]
       (the file names of the set, one per line)
       python tools/build_pdfs.py --check DIR [--version VERSION]
       (DIR holds each PDF of the set and no other PDF; exit code 1 when not)
"""

from __future__ import annotations

import argparse
import datetime as _dt
import html
import os
import re
import subprocess
import sys
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from string import Template
from typing import TYPE_CHECKING

# markdown-it-py is needed to print, not to list the set (the tests list it without it)
if TYPE_CHECKING:
    from markdown_it import MarkdownIt
    from markdown_it.token import Token

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "tools" / "pdf_assets"
FONT_FILES = (
    "Inter-Regular.ttf",
    "Inter-Medium.ttf",
    "Inter-SemiBold.ttf",
    "JetBrainsMono-Regular.ttf",
    "JetBrainsMono-Medium.ttf",
)
# The fonts (package data of hds) and the logo of the Workbench (package data of hds.gui)
RESOURCES = ROOT / "src" / "hds" / "gui" / "resources"
FONT_DIRS = (ROOT / "src" / "hds" / "fonts",)
LOGO = RESOURCES / "harness-design-studio.svg"
STYLE = ASSETS / "style.css"  # a string.Template
PRODUCT = "Harness Design Studio"
ACCENT = "#4a1fb8"  # the colour of the logo
# Headings that list the sections of a page by hand. The PDF has its own table of contents.
CONTENTS_HEADINGS = {"contents", "contents of this page", "on this page", "table of contents"}

# The Markdown files in docs/ that are upstream WireViz files, kept as upstream wrote them. Only
# the ones a user needs to write a harness are in the set (HDS-WVZ). Every other Markdown file in
# docs/ is a document of `hds` and must be in a document of the set or in NOT_IN_SET
# (tests/test_build_pdfs.py checks this, so a new document cannot be forgotten).
UPSTREAM_DOCS = (
    "docs/syntax.md",
    "docs/advanced_image_usage.md",
    "docs/buildscript.md",
    "docs/CONTRIBUTING.md",
    "docs/CHANGELOG.md",
    "docs/upstream/README.upstream.md",
)
NOT_IN_SET = {
    "docs/INDEX.md": "the index of the repository pages; HDS-IDX, made from the catalogue, "
    "is the index of the PDF set",
    "docs/README.md": "the way into the docs folder on GitHub; it only links the documents",
    "docs/videos/README.md": "the list of the tutorial videos beside them on GitHub; the "
    "videos are not in the PDF set",
}


@dataclass(frozen=True)
class Document:
    """One PDF of the set."""

    number: str  # HDS-XXX
    title: str
    purpose: str  # one sentence: what the reader gets
    audience: str
    sources: tuple[str, ...]  # files relative to the repository root, in order
    toc_depth: int = 2
    # Makes the Markdown of the document from (catalogue, version); `sources` are then its inputs.
    generator: Callable[[Sequence[Document], str], str] | None = None
    upstream: bool = False  # the text is upstream WireViz documentation

    @property
    def file_name(self) -> str:
        return f"{self.number}_{re.sub(r'[^A-Za-z0-9]+', '-', self.title).strip('-')}.pdf"


def catalogue(version: str) -> tuple[Document, ...]:
    """Every document of the set, in the order of the documentation index."""
    return (
        Document(
            "HDS-IDX",
            "Documentation Index",
            "Lists every document of the set: its number, its purpose and its readers.",
            "Everyone",
            (),
            generator=_index_markdown,
        ),
        Document(
            "HDS-INS",
            "Installation Guide",
            "Install the tool on Ubuntu and Windows from the source or from a release package, "
            "check the install and remove the tool.",
            "Everyone, IT departments",
            ("README.md", "tools/build_installer.py", "pyproject.toml"),
            generator=_install_markdown,
        ),
        Document(
            "HDS-UM",
            "User Manual",
            "What the tool is and where it keeps its data, the two ways in (plan the system, "
            "build a harness), and the first steps in the Workbench and on the command line: "
            "make a harness, check the rules, waive a warning, export; "
            "the examples, and each command with its Workbench entry; the credits of every "
            "source and the disclaimer.",
            "Systems, electrical and AIT engineers",
            (
                "README.md",
                "docs/QUICK_START.md",
                "docs/GETTING_STARTED.md",
                "docs/EXAMPLES.md",
                "CREDITS.md",
                "DISCLAIMER.md",
            ),
        ),
        Document(
            "HDS-CLI",
            "Command Line Reference",
            "Every command and option of harness-design-studio, the exit codes and the files "
            "that each command writes.",
            "Users who script the tool, CI engineers",
            ("docs/CLI.md",),
        ),
        Document(
            "HDS-FMT",
            "Sidecar and Config Format Specification",
            "Every field of the sidecar file <harness>.meta.yaml, every key of the files of "
            "the config folder, and the block diagram file system.blocks.yaml of a project.",
            "Systems and electrical engineers, integrators, tool developers",
            ("docs/META_FORMAT.md", "docs/BLOCKS_FORMAT.md"),
        ),
        Document(
            "HDS-RUL",
            "Design Rules Reference",
            "Every design rule with its requirement IDs, the checks that are never done, the "
            "opt-in profile of values, the worksheet of family-group codes, and how the tool "
            "was validated against established tools and standards.",
            "Electrical engineers, reviewers",
            ("docs/ECSS_RULES.md", "docs/FAMILY_GROUPS.md", "docs/VALIDATION.md"),
        ),
        Document(
            "HDS-WVZ",
            "WireViz Syntax and Tutorial",
            "The WireViz documentation that you need to write a harness file: the overview, the "
            "syntax of the input file, the use of images, the tutorial and the example gallery.",
            "Everyone who writes or reads a WireViz harness file",
            (
                "docs/upstream/README.upstream.md",
                "docs/syntax.md",
                "docs/advanced_image_usage.md",
                "tutorial/readme.md",
                "examples/readme.md",
            ),
            upstream=True,
        ),
        Document(
            "HDS-DEV",
            "Developer Guide",
            "How to propose a change, the rules of the repository, the tests, how the tool "
            "uses the WireViz code in this repository, the requirement trace, the components "
            "and the metrics.",
            "Tool developers",
            (
                "CONTRIBUTING.md",
                "docs/WIREVIZ_IN_THIS_REPOSITORY.md",
                "docs/TRACEABILITY.md",
                "docs/COMPONENTS.md",
            ),
        ),
        Document(
            "HDS-SEC",
            "Support and Security Policy",
            "What support to expect, how to report a problem or a vulnerability, and what the "
            "tool does about security.",
            "Everyone, IT departments, security officers",
            (".github/SUPPORT.md", ".github/SECURITY.md"),
        ),
        Document(
            "HDS-REQ",
            "Requirements Traceability to 5.3.0",
            "How each of the 187 requirements of Harness Design Studio 5.3.0 maps onto this tool: "
            "met, still to build, or not possible on the WireViz core.",
            "Systems engineers, reviewers, quality assurance",
            ("docs/REQUIREMENTS_5.3.md",),
        ),
        Document(
            "HDS-RN",
            f"Release Notes {version}",
            f"What is new in version {version} and in the versions before it.",
            "Everyone",
            ("CHANGELOG.md",),
        ),
    )


def pdf_names(version: str) -> list[str]:
    """The file names of the PDF documents of a version, in the order of the catalogue."""
    return [d.file_name for d in catalogue(version)]


def check_folder(folder: Path, version: str) -> list[str]:
    """Problems of a folder that must hold the PDF set of a version (an installed package): each
    PDF of the set (not empty, a PDF file) and no other PDF (one of another version)."""
    if not folder.is_dir():
        return [f"{folder}: the folder does not exist"]
    want = pdf_names(version)
    problems = []
    for name in want:
        path = folder / name
        if not path.is_file():
            problems.append(f"{name} is missing")
        elif not path.read_bytes()[:5] == b"%PDF-":
            problems.append(f"{name} is not a PDF file")
    extra = sorted(p.name for p in folder.glob("*.pdf") if p.name not in want)
    problems += [f"{name} is not a document of the set of {version}" for name in extra]
    return problems


# ---------------------------------------------------------------------------------------------
# Generated documents


def section(path: Path, heading: str) -> str:
    """The text under the heading `heading` of a Markdown file, up to the next heading of the
    same or a higher level (outside code blocks)."""
    lines = prepare(path.read_text(encoding="utf-8")).splitlines()
    out: list[str] | None = None
    level = 0
    fence = False
    for line in lines:
        if line.startswith("```"):
            fence = not fence
        m = None if fence else re.match(r"(#{1,6})\s+(.*?)\s*$", line)
        if out is None:
            if m and m.group(2) == heading:
                out, level = [], len(m.group(1))
            continue
        if m and len(m.group(1)) <= level:
            break
        out.append(line)
    if out is None:
        raise SystemExit(f"{path.relative_to(ROOT)}: no heading {heading!r}")
    return "\n".join(out).strip() + "\n"


def _index_markdown(docs: Sequence[Document], version: str) -> str:
    lines = [
        "# Documentation Index",
        "",
        "## How to use this set",
        "",
        f"{PRODUCT} (`harness-design-studio`, short `hds`) is a thin, offline layer over "
        "WireViz. Each document of this set has a number of the form `HDS-XXX`. The issue of "
        f"each document is the version of the tool that it describes, here {version}. Use the "
        "documents of one issue together.",
        "",
        "1. Read the *Installation Guide* (HDS-INS) to install the tool.",
        "2. Read the *User Manual* (HDS-UM) to make your first harness.",
        "3. Use the references (HDS-CLI, HDS-FMT, HDS-RUL) for the details.",
        "4. Use the *WireViz Syntax and Tutorial* (HDS-WVZ) to write a harness file by hand.",
        "",
        "## The documents",
        "",
        "| Number | Title | Purpose | Readers |",
        "| --- | --- | --- | --- |",
    ]
    for d in docs:
        lines.append(f"| `{d.number}` | {d.title} | {d.purpose} | {d.audience} |")
    lines += [
        "",
        "## Documents by task",
        "",
        "| I want to ... | Read |",
        "| --- | --- |",
        "| install the tool, check the install or remove the tool | HDS-INS |",
        "| learn the tool and make a first harness | HDS-UM |",
        "| open an example, or find the Workbench entry of a command | HDS-UM |",
        "| look up a command or an option | HDS-CLI |",
        "| write a sidecar file or a config file | HDS-FMT |",
        "| know what a design rule checks and how to fix a finding | HDS-RUL |",
        "| write or read a WireViz harness file | HDS-WVZ |",
        "| change the tool, or know how it uses WireViz | HDS-DEV |",
        "| trace a requirement to its code and its tests | HDS-DEV |",
        "| get help or report a vulnerability | HDS-SEC |",
        "| see what changed | HDS-RN |",
        "",
        "## The source of the documents",
        "",
        "Each document is made from the Markdown files of the repository by "
        "`tools/build_pdfs.py`. The Markdown files are the master copy. The document control "
        "page of each document names its source files. The text of HDS-WVZ is the WireViz "
        "documentation, as the WireViz project wrote it. Its install steps (`pip3 install "
        "wireviz`) install WireViz alone: to install this tool, use HDS-INS.",
    ]
    return "\n".join(lines) + "\n"


def _table(head: Sequence[str], rows: Iterable[Sequence[str]]) -> str:
    """A Markdown table."""
    lines = ["| " + " | ".join(head) + " |", "|" + " --- |" * len(head)]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return "\n".join(lines)


def _version_of(init: Path) -> str:
    """The `__version__` of a package, read without importing it."""
    m = re.search(r'^__version__\s*=\s*"([^"]+)"', init.read_text(encoding="utf-8"), re.M)
    if not m:
        raise SystemExit(f"{init.relative_to(ROOT)}: no __version__")
    return m.group(1)


def _install_markdown(docs: Sequence[Document], version: str) -> str:
    del docs
    if str(ROOT / "tools") not in sys.path:
        sys.path.insert(0, str(ROOT / "tools"))
    import build_installer as bi

    dist, deb = bi.DIST_NAME, bi.DEB_PACKAGE
    settings = bi.SETTINGS_FOLDER
    wheel = f"{bi.WHEEL_STEM}-{version}-py3-none-any.whl"
    deb_file = f"{deb}_{version}_{bi.DEB_ARCH}.deb"
    unpack = "Unpack the archive. Then read `INSTALL.txt` in the folder (the text is below)."
    tar = f"{bi.release_file(version, 'linux-x86_64')}.tar.gz"
    packages = _table(
        ("Computer", "Package", "How to install"),
        [
            (
                "Ubuntu",
                f"`{deb_file}`",
                f"Type `sudo apt install ./{deb_file}` (or `sudo dpkg -i {deb_file}`). The "
                f"package installs the program in `{bi.INSTALL_DIR_LINUX}`, the commands, a "
                "menu entry and the logo.",
            ),
            (
                "Ubuntu",
                f"`{tar}`",
                f"{unpack} Type `./install.sh` to install it for your user (no administrator "
                "rights).",
            ),
            ("Windows", f"`{bi.release_file(version, 'windows-x86_64')}.zip`", unpack),
            (
                "Windows",
                f"`{bi.release_file(version, 'windows-x86_64-setup')}.exe`",
                "Start the file and follow the steps. It shows the text of `INSTALL.txt` "
                "before it installs.",
            ),
            (
                "Ubuntu, Windows",
                f"`{wheel}`",
                f"For pip users: install Python 3.11 or later and Graphviz, then type `pip install "
                f'"./{wheel}[gui]"`. Without `[gui]`, you get the command line only.',
            ),
        ],
    )
    pdfs = _table(
        ("Package", "The PDF documents are in"),
        [
            ("the `.deb`", f"`{bi.DEB_DOC_DIR}`"),
            (
                "the `.tar.gz`",
                f"`{bi.DOCS_DIR}/` in the program folder; after `install.sh` in "
                f"`~/.local/opt/{deb}/{bi.DOCS_DIR}`",
            ),
            ("the `.zip`", f"`{bi.DOCS_DIR}\\` in the program folder"),
            (
                "the Windows setup",
                f"`{bi.DOCS_DIR}\\` in the program folder. The Start menu has the shortcut "
                "*Documentation* to this folder.",
            ),
        ],
    )
    remove = _table(
        ("You installed", "To remove it"),
        [
            ("from the source or from the wheel", f"Type `pip uninstall {dist}`."),
            ("the `.deb` package", f"Type `sudo apt remove {deb}`."),
            (
                "with `install.sh` of the `.tar.gz`",
                "Type `./uninstall.sh` in the folder. It also removes the settings file of the"
                " Workbench (the list of recent files).",
            ),
            ("an archive (`.tar.gz` or `.zip`)", "Delete the folder."),
            (
                "with the Windows installer",
                f"Remove *{bi.APP_NAME}* in *Settings*, *Apps*, *Installed apps*.",
            ),
        ],
    )
    linux = bi.install_text(version, windows=False, docs=True).rstrip()
    windows = bi.install_text(version, windows=True, docs=True).rstrip()
    wireviz = _version_of(ROOT / "src" / "wireviz" / "__init__.py")
    readme_install = section(ROOT / "README.md", "Install from the source")
    # one level lower: the README section is a chapter of its own here
    readme_install = re.sub(r"^(#{2,5}) ", r"#\1 ", readme_install, flags=re.MULTILINE)
    return f"""# Installation Guide

## Install from the source

{readme_install}
## Install a release package

Each release has these packages. The names below are those of version {version}. The `.deb`,
the `.tar.gz`, the Windows setup and the `.zip` are complete: each holds Python, the Python
packages, Qt and Graphviz. They need no Python and no Graphviz on the computer.

{packages}

If `dpkg -i` stops with "dependency problems" (an older package of version 6.1.0 or before
depended on other packages), type `sudo apt --fix-broken install`. Then install the new package.

The file `SHA256SUMS` of the release holds the SHA-256 checksum of each package. Make sure
that the checksum of your file is the same before you install it.

### The documentation as PDF

The `.deb`, the `.tar.gz`, the `.zip` and the Windows setup hold this set of PDF documents. The
release has no separate PDF files. The wheel and the sdist are Python packages: they do not hold
the PDF documents.

{pdfs}

When you remove the program, the PDF documents go with it.

### INSTALL.txt of the Linux archive

```
{linux}
```

### INSTALL.txt of the Windows archive and the Windows installer

```
{windows}
```

## Check the install

Type this command:

```
{dist} --version
```

It shows the version of the tool and of WireViz, for example
`{dist} {version} (WireViz {wireviz})`. When you installed from the source or the wheel, also
type `dot -V`: it shows the version of Graphviz.

## Update the tool

Install the new package over the old one, in the same way as the first install:

- the `.deb`: type `sudo apt install ./<file>.deb` with the new file;
- the `.tar.gz`: unpack the new archive and type `./install.sh` in the new folder;
- the Windows setup: run the new setup for the same users as before (for you only, or for all
  users). A setup with no option takes the earlier way by itself. When the program is installed
  in the other way, the setup stops and changes nothing; remove that install first.

Save your work and close the Workbench before you update. When the Windows setup or a sign-out
closes a Workbench that has unsaved changes, the Workbench keeps them in an autosave copy first
and then asks whether to save them; the setup waits on *Closing applications* until you answer. A
setup that runs without its windows (`/VERYSILENT`) does not wait: it stops with exit code 5 and
changes nothing, and the Workbench keeps asking; run the setup again after the answer. When
nobody answers and the Workbench is ended, your file is not changed: the start card then says
"unsaved changes kept" on the row of the file, and opening the file offers the copy (*Restore*,
*Delete the copy* or *Not now*).

Do not mix two kinds of install. Before you change from `install.sh` to the `.deb`, type
`~/.local/opt/{deb}/uninstall.sh`. Else the commands in `~/.local/bin` and the menu entry of
the `install.sh` install come first, and you keep starting the old version.

An update keeps the settings folder as it is (see below).

## Remove the tool

{remove}

Your harness files and config folders stay where they are. The Workbench also has a settings
folder: `~/.config/{settings}` on Linux, `%APPDATA%\\{settings}` on Windows. It holds:

- `Workbench.ini`: the list of recent files and the place of the window;
- `standards/`: the team standards that you saved in the default folder;
- `unsaved/`: the autosave copies of harnesses that have no file name yet;
- `workbench-errors.log`: the details of an unexpected error, when there was one.

`./uninstall.sh` removes `Workbench.ini` only. The `.deb`, the Windows setup and `pip uninstall`
remove nothing of it. Copy `standards/` before you move to a new computer, and delete the folder
when you want nothing of the tool to stay on a computer.

The Workbench also keeps the file `to-fill-in-counts.json`, a store of counts of the values to
fill in that makes reopening a project faster: in `~/.cache/{settings}` on Linux
(`$XDG_CACHE_HOME/{settings}` when that is set), in `%LOCALAPPDATA%\\{settings}\\cache` on
Windows. It holds only counts and checksums, no project data. No removal deletes it; delete it
(or its folder) at any time, and the Workbench makes it again when it needs it.
"""


# ---------------------------------------------------------------------------------------------
# Markdown to HTML


def slug(text: str) -> str:
    """GitHub's anchor of a heading."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[`*_]", "", text).strip().lower()
    return re.sub(r"\s", "-", re.sub(r"[^\w\s-]", "", text))


@dataclass
class Heading:
    level: int  # 1 = chapter
    number: str  # "2.3", or "" for a heading without a number
    text: str  # HTML of the heading text
    anchor: str
    in_toc: bool = True


@dataclass
class Built:
    body: str
    headings: list[Heading] = field(default_factory=list)
    figures: int = 0


def _highlight(code: str, lang: str, _attrs: str) -> str:
    try:
        from pygments import highlight
        from pygments.formatters import HtmlFormatter
        from pygments.lexers import get_lexer_by_name
        from pygments.util import ClassNotFound
    except ImportError:  # pragma: no cover - pygments comes with pytest
        return ""
    try:
        lexer = get_lexer_by_name(lang or "text")
    except ClassNotFound:
        return ""
    return str(highlight(code, lexer, HtmlFormatter(nowrap=True)))


def _parser() -> MarkdownIt:
    from markdown_it import MarkdownIt

    md = MarkdownIt("commonmark", {"html": True, "highlight": _highlight, "typographer": False})
    md.enable(["table", "strikethrough"])
    return md


_REMOTE = re.compile(r"^[a-z][a-z0-9+.-]*:", re.IGNORECASE)
# A folded block: on paper it cannot open, so it is left out. The README folds the upstream
# WireViz README, which is in HDS-WVZ.
_DETAILS = re.compile(r"(?:^---[ \t]*\n\s*)?<details>.*?</details>[ \t]*\n?", re.S | re.M)


# The banner at the top of the README: each PDF has its own title band, so it is left out.
_BANNER = re.compile(r"\A!\[[^\]]*\]\(docs/images/banner\.svg\)[ \t]*\n\s*")


def prepare(text: str) -> str:
    """The Markdown of a source as the PDF shows it."""
    return _BANNER.sub("", _DETAILS.sub("", text))


class _Renderer:
    """Renders the sources of one document into one HTML body."""

    def __init__(self, doc: Document, docs: Sequence[Document], root: Path = ROOT) -> None:
        self.doc = doc
        self.docs = docs
        self.root = root
        self.md = _parser()
        self.sources = [(root / s).resolve() for s in doc.sources]
        self.index = {p: i for i, p in enumerate(self.sources)}
        self.other: dict[Path, Document] = {}
        for d in docs:
            if d is doc or d.generator is not None:
                continue
            for s in d.sources:
                self.other.setdefault((root / s).resolve(), d)
        self.counters = [0] * 7
        self.headings: list[Heading] = []
        self.single = len(self.sources) == 1

    # -- links ------------------------------------------------------------------------------
    def _resolve(self, src: Path, path: str) -> Path:
        target = (src.parent / path).resolve()
        if not target.exists():
            # the upstream README is the README at the top of WireViz: its links start there
            alt = (self.root / path).resolve()
            if alt.exists():
                target = alt
        if target.is_dir():
            for name in ("README.md", "readme.md"):
                if (target / name).is_file():
                    return target / name
        return target

    def _target(self, src: Path, href: str) -> tuple[str | None, str | None]:
        """(href inside this PDF, or None; the number of the other document, or None)."""
        if _REMOTE.match(href):
            return href, None
        if href.startswith("#"):
            return f"#f{self.index[src]}-{href[1:]}", None
        path, _, frag = href.partition("#")
        target = self._resolve(src, path)
        if target in self.index:
            i = self.index[target]
            return (f"#f{i}-{frag}" if frag else f"#f{i}"), None
        if target in self.other:
            return None, self.other[target].number
        return None, None

    def _fix_inline(self, src: Path, children: list[Token]) -> list[Token]:
        from markdown_it.token import Token

        out: list[Token] = []
        stack: list[str | None] = []  # per open link: the number of the other document, or ""
        for tok in children:
            if tok.type == "link_open":
                href = str(tok.attrs.get("href", ""))
                inner, other = self._target(src, href)
                if inner is not None:
                    tok.attrs["href"] = inner
                    if not inner.startswith("#"):
                        tok.attrs["class"] = "ext"
                    out.append(tok)
                    stack.append(None)
                else:
                    stack.append(other or "")
                    span = Token("html_inline", "", 0)
                    span.content = '<span class="xref">'
                    out.append(span)
                continue
            if tok.type == "link_close":
                other = stack.pop() if stack else None
                if other is None:
                    out.append(tok)
                else:
                    span = Token("html_inline", "", 0)
                    title = next((d.title for d in self.docs if d.number == other), "")
                    span.content = "</span>" + (
                        f' <span class="docref">({other}, <i>{html.escape(title)}</i>)</span>'
                        if other
                        else ""
                    )
                    out.append(span)
                continue
            if tok.type == "image":
                srcattr = str(tok.attrs.get("src", ""))
                if _REMOTE.match(srcattr):
                    continue  # no remote data: the build works offline and gives the same bytes
                tok.attrs["src"] = self._resolve(src, srcattr).as_uri()
            out.append(tok)
        return out

    # -- headings ---------------------------------------------------------------------------
    def _number(self, level: int) -> str:
        if level > 3:
            return ""
        self.counters[level] += 1
        for deeper in range(level + 1, 7):
            self.counters[deeper] = 0
        return ".".join(str(self.counters[i]) for i in range(1, level + 1))

    def render_file(self, i: int, src: Path) -> str:
        from markdown_it.token import Token

        tokens = self.md.parse(prepare(src.read_text(encoding="utf-8")))
        tokens = self._drop_contents(tokens)
        out: list[Token] = []
        local: set[str] = set()
        skip_title = self.single and any(t.type == "heading_open" and t.tag == "h1" for t in tokens)
        # the highest heading that stays becomes level 1 (a page may start at ## or ###)
        levels = [int(t.tag[1]) for t in tokens if t.type == "heading_open"]
        if skip_title:
            levels.remove(1)
        shift = min(levels) - 1 if levels else 0
        k = 0
        while k < len(tokens):
            tok = tokens[k]
            if tok.type == "heading_open":
                level = int(tok.tag[1])
                inline = tokens[k + 1]
                anchor = slug(inline.content)
                base, n = anchor, 1
                while anchor in local:
                    anchor, n = f"{base}-{n}", n + 1
                local.add(anchor)
                if skip_title and level == 1:
                    skip_title = False
                    k += 3
                    continue
                level = max(1, min(level - shift, 6))
                number = self._number(level)
                inline.children = self._fix_inline(src, inline.children or [])
                if number and inline.children and inline.children[0].type == "text":
                    inline.children[0].content = re.sub(
                        r"^\d+[a-z]?\.\s+", "", inline.children[0].content
                    )
                tok.tag = close_tag = f"h{level}"
                tokens[k + 2].tag = close_tag
                tok.attrs["id"] = f"f{i}-{anchor}"
                html_text = self._inline(inline.children)
                self.headings.append(
                    Heading(level, number, html_text, f"f{i}-{anchor}", level <= self.doc.toc_depth)
                )
                if number:
                    num = Token("html_inline", "", 0)
                    # the space makes the bookmark "1.2 Title", not "1.2Title"
                    num.content = f'<span class="num">{number}</span> '
                    inline.children.insert(0, num)
                out.extend([tok, inline, tokens[k + 2]])
                k += 3
                continue
            if tok.type == "inline" and tok.children is not None:
                tok.children = self._fix_inline(src, tok.children)
            out.append(tok)
            k += 1
        body = self.md.renderer.render(out, self.md.options, {})
        body = _drop_empty(body)
        body = self._figures(body)
        body = _keep_ids_whole(body)
        return f'<section class="source" id="f{i}">\n{body}\n</section>'

    def _inline(self, children: list[Token]) -> str:
        from markdown_it.renderer import RendererHTML

        renderer = self.md.renderer
        assert isinstance(renderer, RendererHTML)
        return renderer.renderInline(children, self.md.options, {})

    @staticmethod
    def _drop_contents(tokens: list[Token]) -> list[Token]:
        """Remove each hand-made list of sections (a heading *Contents* and what follows it, up to
        the next heading of the same or a higher level)."""
        out: list[Token] = []
        k = 0
        while k < len(tokens):
            tok = tokens[k]
            if (
                tok.type == "heading_open"
                and tokens[k + 1].content.strip().lower() in CONTENTS_HEADINGS
            ):
                level = int(tok.tag[1])
                k += 3
                while k < len(tokens) and not (
                    tokens[k].type == "heading_open" and int(tokens[k].tag[1]) <= level
                ):
                    k += 1
                continue
            out.append(tok)
            k += 1
        return out

    _FIG = re.compile(r'<p><img src="([^"]*)" alt="([^"]*)"\s*/?></p>')

    def _figures(self, body: str) -> str:
        def one(m: re.Match[str]) -> str:
            self.counters[0] += 1
            n = self.counters[0]
            caption = m.group(2) or _figure_name(m.group(1))
            return (
                f'<figure><img src="{m.group(1)}" alt="{m.group(2)}"/>'
                f"<figcaption><b>Figure {n}.</b> {caption}</figcaption></figure>"
            )

        return self._FIG.sub(one, body)

    def build(self) -> Built:
        parts = [self.render_file(i, src) for i, src in enumerate(self.sources)]
        return Built("\n".join(parts), self.headings, self.counters[0])


def _figure_name(uri: str) -> str:
    """The caption of a picture without alternative text: its file name."""
    return html.escape(uri.rsplit("/", 1)[-1])


def _drop_empty(body: str) -> str:
    """Remove the links and paragraphs that are empty when their remote pictures are left out."""
    body = re.sub(r"<a [^>]*>\s*</a>", "", body)
    body = re.sub(r'<span class="xref">\s*</span>', "", body)
    return re.sub(r"<p>\s*</p>\n?", "", body)


_ID = re.compile(r"(?<![\w/#.-])((?:HDS|ECSS|ESCC)-[A-Z0-9][A-Za-z0-9]*(?:-[A-Z0-9]+)*)(?![\w-])")


def _keep_ids_whole(body: str) -> str:
    """Keep an ID such as HDS-UM or ECSS-Q-ST-30-11C on one line (the text between the tags
    only), and a short name in code in the first cell of a row (a command or an option)."""
    body = re.sub(
        r"(<tr>\s*<td>)<code>([^<\s]{1,28})</code>", r'\1<code class="nb">\2</code>', body
    )
    return re.sub(
        r">([^<]+)<", lambda m: ">" + _ID.sub(r'<span class="nb">\1</span>', m.group(1)) + "<", body
    )


# ---------------------------------------------------------------------------------------------
# Page layout


@dataclass(frozen=True)
class Edition:
    version: str
    date: str  # ISO date of SOURCE_DATE_EPOCH or of the commit
    commit: str  # short hash, or "" outside Git
    released: bool  # the commit has the tag v<version>
    stamp: str = ""  # the PDF date, so a second build gives the same bytes


def _git(*args: str) -> str:
    try:
        return subprocess.run(
            ["git", *args], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def version() -> str:
    """The version of `hds` (src/hds/__init__.py), read without importing the package."""
    return _version_of(ROOT / "src" / "hds" / "__init__.py")


def edition() -> Edition:
    """The issue data of the set. The date is SOURCE_DATE_EPOCH, else the time of the commit,
    never the time of the build."""
    ver = version()
    commit = _git("rev-parse", "--short=12", "HEAD")
    tags = _git("tag", "--points-at", "HEAD").split()
    epoch = os.environ.get("SOURCE_DATE_EPOCH", "").strip() or _git("log", "-1", "--format=%ct")
    if epoch.isdigit():
        when = _dt.datetime.fromtimestamp(int(epoch), _dt.UTC)
        date = when.date().isoformat()
    else:
        when = _dt.datetime.fromtimestamp(0, _dt.UTC)
        date = "not known"
    stamp = when.strftime("D:%Y%m%d%H%M%S+00'00'")
    return Edition(ver, date, commit, f"v{ver}" in tags, stamp)


def font_dir() -> Path:
    """The first folder that holds all the fonts of the layout."""
    for folder in FONT_DIRS:
        if all((folder / f).is_file() for f in FONT_FILES):
            return folder
    raise SystemExit("the fonts are missing: " + ", ".join(str(d) for d in FONT_DIRS))


def _css(doc: Document, ed: Edition) -> str:
    fonts = font_dir().resolve().as_uri()
    try:
        from pygments.formatters import HtmlFormatter

        code_css = HtmlFormatter(style="default").get_style_defs("pre")
    except ImportError:  # pragma: no cover
        code_css = ""
    head_left = html.escape(f"{PRODUCT} · {doc.title}")
    head_right = html.escape(f"{doc.number} · Issue {ed.version}")
    return Template(STYLE.read_text(encoding="utf-8")).substitute(
        fonts=fonts,
        accent=ACCENT,
        head_left=head_left,
        head_right=head_right,
        foot_left=html.escape(f"{PRODUCT} {ed.version} · Public"),
        code_css=code_css,
    )


def _cover(doc: Document, ed: Edition) -> str:
    logo = LOGO.resolve().as_uri() if LOGO.is_file() else ""
    status = "Released" if ed.released else "Working edition"
    rows = [
        ("Document number", doc.number),
        ("Issue", ed.version),
        ("Date", ed.date),
        ("Status", status),
        ("Readers", doc.audience),
    ]
    meta = "".join(f"<tr><td>{html.escape(a)}</td><td>{html.escape(b)}</td></tr>" for a, b in rows)
    img = f'<img src="{logo}" alt=""/>' if logo else ""
    if doc.upstream:
        origin = (
            "The text of this document is the documentation of WireViz, the core engine of the "
            "tool, as the WireViz project wrote it (GPL-3.0). Only the layout is new. Its "
            "install steps install WireViz alone; to install this tool, see HDS-INS."
        )
    else:
        origin = "Classification: public."
    return f"""<div class="cover">
  <div class="band">{img}<div class="product">{PRODUCT.upper()}</div>
    <div class="title">{html.escape(doc.title)}</div>
    <div class="purpose">{html.escape(doc.purpose)}</div></div>
  <table class="meta">{meta}</table>
  <div class="foot">{PRODUCT} is an offline tool to design and check wiring harnesses, on the
  WireViz core engine. This document is made from the Markdown sources of the repository by
  <code>tools/build_pdfs.py</code>; the sources are the master copy. {origin}</div>
</div>"""


CONVENTIONS = (
    "Text in <code>monospace</code> is a command, a file name, a key or a value. Type it as it "
    "is shown.",
    "Text in <b>bold</b> or <i>italics</i> in a step is a word that the program shows: a button, "
    "a menu, a field or a message.",
    'A reference such as <span class="docref">(HDS-CLI, <i>Command Line Reference</i>)</span> '
    "names another document of this set.",
    "A value marked EXAMPLE is not an engineering value. Do not use it in a design.",
    "The issue of each document is the version of the tool. Use the documents of one issue "
    "together.",
)


def _control(doc: Document, docs: Sequence[Document], ed: Edition) -> str:
    conventions = "".join(f"<li>{c}</li>" for c in CONVENTIONS)
    status = (
        "Released with the version of the tool named in Issue"
        if ed.released
        else "Working edition, made from a commit that has no release tag"
    )
    files = "<br/>".join(f"<code>{html.escape(s)}</code>" for s in doc.sources)
    if doc.generator is not None:
        sources = "Made by <code>tools/build_pdfs.py</code>" + (
            f" from:<br/>{files}" if files else " from the catalogue of the set"
        )
    else:
        sources = files
    if doc.upstream:
        sources += "<br/>(upstream WireViz documentation, not changed)"
    rows = [
        ("Document number", html.escape(doc.number)),
        ("Title", html.escape(doc.title)),
        (
            "Issue",
            html.escape(ed.version) + " (the version of the tool that this document describes)",
        ),
        ("Date", html.escape(ed.date)),
        ("Status", html.escape(status)),
        ("Commit", f"<code>{html.escape(ed.commit)}</code>" if ed.commit else "not known"),
        ("Purpose", html.escape(doc.purpose)),
        ("Readers", html.escape(doc.audience)),
        ("Sources", sources),
    ]
    table = "".join(f"<tr><td>{a}</td><td>{b}</td></tr>" for a, b in rows)
    related = "".join(
        f"<tr><td><code>{d.number}</code></td><td>{html.escape(d.title)}</td>"
        f"<td>{html.escape(d.purpose)}</td></tr>"
        for d in docs
    )
    return f"""<div class="front">
<h1 id="document-control">Document control</h1>
<table class="control"><tbody>{table}</tbody></table>
<h2 id="conventions">Conventions</h2>
<ul>
{conventions}
</ul>
<h2 id="notices">Notices</h2>
{notices()}
<h2 id="the-documentation-set">The documentation set</h2>
<table class="set"><thead><tr><th>Number</th><th>Title</th><th>Purpose</th></tr></thead>
<tbody>{related}</tbody></table>
</div>"""


def notices() -> str:
    """The legal notes, word for word from their one source: the section *Status and licence* of the
    README."""
    text = section(ROOT / "README.md", "Status and licence")
    items = [m.strip() for m in re.split(r"^- ", text, flags=re.MULTILINE) if m.strip()]
    if not items:
        raise SystemExit("README.md: the section 'Status and licence' has no items")
    md = _parser()
    paras = []
    for item in items:
        inline = md.renderInline(" ".join(item.split()))
        inline = re.sub(r"<a [^>]*>(.*?)</a>", r"\1", inline)  # the links point into the repo
        paras.append(f"<p>{inline}</p>")
    return '<div class="notices">' + "".join(paras) + "</div>"


def _toc(headings: Iterable[Heading], pages: dict[str, int] | None) -> str:
    rows = []
    for h in headings:
        if not h.in_toc:
            continue
        page = str(pages.get(h.anchor, "")) if pages else ""
        text = re.sub(r"<a [^>]*>|</a>", "", h.text)
        rows.append(
            f'<div class="entry l{h.level}"><span class="t"><a href="#{h.anchor}">'
            f'<span class="n">{h.number}</span>{text}</a></span>'
            f'<span class="dots"></span><span class="p">{page}</span></div>'
        )
    return f'<div class="front toc"><h1 id="contents">Contents</h1>{"".join(rows)}</div>'


def compose(
    doc: Document,
    docs: Sequence[Document],
    ed: Edition,
    pages: dict[str, int] | None = None,
    work: Path | None = None,
) -> tuple[str, list[Heading]]:
    """The HTML of one document, and its headings in order (front matter first)."""
    shown = doc
    if doc.generator is not None:
        assert work is not None
        path = work / f"{doc.number}.md"
        path.write_text(doc.generator(docs, ed.version), encoding="utf-8")
        shown = Document(doc.number, doc.title, doc.purpose, doc.audience, (str(path),))
    built = _Renderer(shown, docs).build()
    front = [
        Heading(1, "", "Document control", "document-control", False),
        Heading(2, "", "Conventions", "conventions", False),
        Heading(2, "", "Notices", "notices", False),
        Heading(2, "", "The documentation set", "the-documentation-set", False),
        Heading(1, "", "Contents", "contents", False),
    ]
    # Each chapter starts on a new page, unless the chapters are short (release notes, for
    # example): then they follow each other.
    chapters = sum(1 for h in built.headings if h.level == 1) or 1
    words = len(re.sub(r"<[^>]+>", " ", built.body).split())
    flow = "flow" if words / chapters < 400 else ""
    title = html.escape(f"{doc.number} {doc.title}")
    front_html = _cover(doc, ed) + _control(doc, docs, ed) + _toc(built.headings, pages)
    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"/>
<title>{title}</title><style>{_css(doc, ed)}</style></head>
<body>{front_html}<main class="{flow}">{built.body}</main></body></html>"""
    return page, front + built.headings


# ---------------------------------------------------------------------------------------------
# Printing


def outline_pages(pdf: Path) -> list[int]:
    """The page (1-based) of each bookmark of a PDF, in order."""
    import logging

    from pypdf import PdfReader

    logging.getLogger("pypdf").setLevel(logging.ERROR)  # Chromium's trailer size is one short

    reader = PdfReader(pdf)
    out: list[int] = []

    def walk(items: list[object]) -> None:
        for item in items:
            if isinstance(item, list):
                walk(item)
            else:
                page = reader.get_destination_page_number(item)  # type: ignore[arg-type]
                out.append((page or 0) + 1)

    walk(reader.outline)  # type: ignore[arg-type]
    return out


def _finish(pdf: Path, doc: Document, ed: Edition) -> None:
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter(clone_from=PdfReader(pdf))
    writer.add_metadata(
        {
            "/Title": f"{doc.number} {doc.title}",
            "/Subject": doc.purpose,
            "/Author": f"{PRODUCT} project",
            "/Keywords": f"{PRODUCT}; {doc.number}; issue {ed.version}",
            "/Creator": "tools/build_pdfs.py",
            "/CreationDate": ed.stamp,
            "/ModDate": ed.stamp,
        }
    )
    writer.page_mode = "/UseOutlines"
    with pdf.open("wb") as fh:
        writer.write(fh)


def build(
    docs: Sequence[Document], selected: Sequence[Document], out: Path, keep_html: bool
) -> list[Path]:
    """Print each selected document into `out`; return the PDF files."""
    from playwright.sync_api import sync_playwright

    ed = edition()
    out = out.resolve()  # a relative folder (CI passes dist/docs-pdf) has no file URI
    out.mkdir(parents=True, exist_ok=True)
    work = out / ".work"
    work.mkdir(exist_ok=True)
    made: list[Path] = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        for doc in selected:
            target = out / doc.file_name
            pages: dict[str, int] | None = None
            text = ""
            for _ in range(2):  # a first print for the page numbers, then the print with them
                text, headings = compose(doc, docs, ed, pages, work)
                html_file = work / f"{doc.number}.html"
                html_file.write_text(text, encoding="utf-8")
                page.goto(html_file.as_uri())
                page.wait_for_load_state("networkidle")
                page.pdf(
                    path=str(target),
                    outline=True,
                    tagged=True,
                    prefer_css_page_size=True,
                    print_background=True,
                )
                found = outline_pages(target)
                if len(found) != len(headings):
                    raise SystemExit(
                        f"{doc.number}: {len(found)} bookmarks for {len(headings)} headings"
                    )
                pages = {h.anchor: p for h, p in zip(headings, found, strict=True)}
            _finish(target, doc, ed)
            if keep_html:
                (out / f"{doc.number}.html").write_text(text, encoding="utf-8")
            made.append(target)
            print(f"{target.name}: {max(pages.values()) if pages else 0}+ pages")
        browser.close()
    for f in work.iterdir():
        f.unlink()
    work.rmdir()
    return made


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python tools/build_pdfs.py", description=(__doc__ or "").split("\n\n")[0]
    )
    parser.add_argument("--out", type=Path, default=ROOT / "dist" / "docs-pdf")
    parser.add_argument(
        "--only",
        nargs="*",
        default=None,
        metavar="NUMBER",
        help="build only these documents (for example HDS-CLI)",
    )
    parser.add_argument("--html", action="store_true", help="also keep the HTML of each document")
    parser.add_argument(
        "--list", action="store_true", help="print the file names of the set; build nothing"
    )
    parser.add_argument(
        "--check",
        type=Path,
        metavar="DIR",
        help="check that DIR holds each PDF of the set and no other PDF; build nothing",
    )
    parser.add_argument(
        "--version",
        dest="for_version",
        metavar="VERSION",
        help="the version for --list and --check (default: the version in src/hds)",
    )
    args = parser.parse_args(argv)
    if args.list or args.check:
        ver = args.for_version or version()
        if args.list:
            print("\n".join(pdf_names(ver)))
        if args.check:
            problems = check_folder(args.check, ver)
            for problem in problems:
                print(f"FAIL {args.check}: {problem}", file=sys.stderr)
            if problems:
                return 1
            print(f"{args.check}: the {len(pdf_names(ver))} PDF documents of {ver}")
        return 0
    docs = catalogue(version())
    numbers = {d.number for d in docs}
    unknown = sorted(set(args.only or ()) - numbers)
    if unknown:
        print("unknown document numbers: " + ", ".join(unknown), file=sys.stderr)
        return 2
    selected = [d for d in docs if args.only is None or d.number in args.only]
    missing = [s for d in selected for s in d.sources if not (ROOT / s).is_file()]
    if missing:
        print("missing sources: " + ", ".join(missing), file=sys.stderr)
        return 1
    build(docs, selected, args.out, args.html)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
