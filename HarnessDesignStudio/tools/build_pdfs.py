# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Build the documentation set as PDF documents: one PDF per document of `CATALOGUE`, each with a
cover, a document control page, a table of contents with page numbers, numbered sections, a running
header and footer, and bookmarks.

The Markdown files stay the source: this tool only lays them out. A document is one or more
Markdown files in a fixed order. The tool renders them with markdown-it-py to HTML, prints the HTML
with the Chromium of Playwright, reads the page of each heading from the bookmarks of that first
print (pypdf), and prints again with the page numbers in the table of contents.

Usage: python -m tools.build_pdfs [--out DIR] [--only NUMBER ...] [--html]
       (default out: dist/docs-pdf; --html also keeps the HTML of each document)
"""

from __future__ import annotations

import argparse
import datetime as _dt
import html
import os
import re
import subprocess
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

# markdown-it-py is needed to print, not to list the set (tools/release_bundle.py lists it)
if TYPE_CHECKING:
    from markdown_it import MarkdownIt
    from markdown_it.token import Token

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
FONTS = ROOT / "src" / "harness_design_studio" / "resources" / "fonts"
LOGO = DOCS / "img" / "logo.svg"
PRODUCT = "Harness Design Studio"
ACCENT = "#4a1fb8"  # the colour of the logo
# Headings that list the sections of a page by hand. The PDF has its own table of contents.
CONTENTS_HEADINGS = {"contents", "contents of this page", "on this page", "table of contents"}


@dataclass(frozen=True)
class Document:
    """One PDF of the set."""

    number: str  # HDS-XXX
    title: str
    purpose: str  # one sentence: what the reader gets
    audience: str
    sources: tuple[str, ...]  # Markdown files relative to HarnessDesignStudio/, in order
    toc_depth: int = 2

    @property
    def file_name(self) -> str:
        return f"{self.number}_{re.sub(r'[^A-Za-z0-9]+', '-', self.title).strip('-')}.pdf"


def _manual_pages() -> tuple[str, ...]:
    """The pages of the user manual in the order of its list *The pages*."""
    text = (DOCS / "user-manual" / "README.md").read_text(encoding="utf-8")
    part = text.split("## The pages", 1)[1].split("\n## ", 1)[0]
    pages: list[str] = ["docs/user-manual/README.md"]
    for name in re.findall(r"\]\(([a-z0-9-]+\.md)\)", part):
        path = f"docs/user-manual/{name}"
        if path not in pages:
            pages.append(path)
    rest = sorted(p.name for p in (DOCS / "user-manual").glob("*.md"))
    pages += [f"docs/user-manual/{n}" for n in rest if f"docs/user-manual/{n}" not in pages]
    return tuple(pages)


def _model_pages() -> tuple[str, ...]:
    text = (DOCS / "models" / "README.md").read_text(encoding="utf-8")
    pages: list[str] = ["docs/models/README.md"]
    for name in re.findall(r"\]\(([a-z0-9-]+\.md)(?:#[^)]*)?\)", text):
        path = f"docs/models/{name}"
        if path not in pages and (ROOT / path).is_file():
            pages.append(path)
    rest = sorted(p.name for p in (DOCS / "models").glob("*.md"))
    pages += [f"docs/models/{n}" for n in rest if f"docs/models/{n}" not in pages]
    return tuple(pages)


def catalogue(version: str) -> tuple[Document, ...]:
    """Every document of the set, in the order of the documentation index."""
    dev = "docs/developer/"
    return (
        Document(
            "HDS-IDX",
            "Documentation Index",
            "Lists every document of the set: its number, its purpose and its readers.",
            "Everyone",
            (),
        ),
        Document(
            "HDS-ICD",
            "Interface Control Document",
            "Defines every external interface of the tool: the user, the command line, the Python interface, the files it reads and writes, the extensions and the operating system.",
            "Integrators, IT departments, tool developers, quality engineers",
            ("docs/ICD.md",),
            toc_depth=3,
        ),
        Document(
            "HDS-INS",
            "Installation Guide",
            "Install, check and remove the tool on Ubuntu and Windows, and verify that it works offline.",
            "Everyone, IT departments",
            ("docs/INSTALL.md", "docs/VERIFY_OFFLINE.md"),
        ),
        Document(
            "HDS-GSG",
            "Getting Started Guide",
            "Make a first harness with the example project, learn the route in nine steps and the words of the tool.",
            "New users",
            ("docs/GETTING_STARTED.md", "docs/LEARNING_PATH.md", "docs/CONCEPTS.md"),
        ),
        Document(
            "HDS-UM",
            "User Manual",
            "One chapter for each task: the steps in the app, the commands and the output that you see.",
            "Systems, electrical and AIT engineers",
            _manual_pages(),
        ),
        Document(
            "HDS-UG",
            "User Guide",
            "The window, the modes, the checks, export and import, the menus and the shortcuts (the help that opens with F1).",
            "Users of the editor",
            ("docs/guide/USER_GUIDE.md",),
        ),
        Document(
            "HDS-HTG",
            "How-to Guide and Tips",
            "The tasks in short form, the shortcuts, the workflows of experienced users and a one-page summary.",
            "Users who know the basics",
            ("docs/HOWTO.md", "docs/TIPS.md", "docs/CHEATSHEET.md"),
        ),
        Document(
            "HDS-TRB",
            "Troubleshooting Guide and FAQ",
            "Find the cause of a problem and its fix, and the answers to frequent questions.",
            "Everyone",
            ("docs/TROUBLESHOOTING.md", "docs/FAQ.md"),
        ),
        Document(
            "HDS-EXG",
            "Examples Guide",
            "The example projects, the template files and the example scripts and extensions: what each is and how to use it.",
            "Everyone",
            (
                "docs/examples/README.md",
                "docs/FLATSAT_EXAMPLE.md",
                "docs/examples/scripting/README.md",
                "docs/examples/extensions/README.md",
                "src/harness_design_studio/resources/examples/templates/README.md",
            ),
        ),
        Document(
            "HDS-CLI",
            "Command Line Reference",
            "Every command of harness-design-studio, its options, its examples and the keys of its JSON output.",
            "Users who script the tool, CI engineers",
            ("docs/CLI.md",),
        ),
        Document(
            "HDS-CFG",
            "Configuration Reference",
            "Every key of the configuration files of a project, and the placeholder values that an engineer must fill in.",
            "Electrical engineers, project leads",
            ("docs/CONFIG.md", "docs/PLACEHOLDERS.md"),
        ),
        Document(
            "HDS-FMT",
            "Project File Format Specification",
            "The files and folders of a project, the rules of their content, the versions of the format and the migration.",
            "Integrators, tool developers",
            ("docs/FILE_FORMAT.md",),
        ),
        Document(
            "HDS-IMP",
            "Import Reference",
            "The data that the tool imports: interfaces, parts, lengths, engineering values, pinouts, build data and KiCad netlists.",
            "Users who bring in data",
            ("docs/IMPORTS.md", "docs/KICAD.md"),
        ),
        Document(
            "HDS-OUT",
            "Output Reference",
            "Every output file, its content and its limits, and the build workbook.",
            "Users of the outputs, production",
            ("docs/OUTPUTS.md",),
        ),
        Document(
            "HDS-RUL",
            "Design Rules Reference",
            "Every design rule: what it checks, why, how to fix a finding and its severity.",
            "Electrical engineers, reviewers",
            ("docs/RULES.md",),
        ),
        Document(
            "HDS-MOD",
            "Engineering Models",
            "The models behind each number: the equation, the inputs and their sources, the assumptions and a worked example.",
            "Electrical engineers, reviewers",
            _model_pages(),
        ),
        Document(
            "HDS-GLO",
            "Glossary",
            "Every term and abbreviation of the tool, in plain words.",
            "Everyone",
            ("docs/GLOSSARY.md",),
        ),
        Document(
            "HDS-SRS",
            "Software Requirements Specification",
            "The specification of the tool and its requirements, traceable to the tests.",
            "Quality engineers, reviewers, tool developers",
            ("docs/SPEC.md", "docs/REQUIREMENTS.md"),
        ),
        Document(
            "HDS-ARC",
            "Architecture Description",
            "The parts of the program, their tasks and how data flows between them.",
            "Tool developers, reviewers",
            ("docs/ARCHITECTURE.md",),
        ),
        Document(
            "HDS-DEV",
            "Developer Guide",
            "Set up a development environment, run the tests, understand the code, write extensions, keep the documents correct and release the tool.",
            "Tool developers",
            (
                f"{dev}README.md",
                f"{dev}setup-and-tests.md",
                f"{dev}architecture.md",
                f"{dev}extensions.md",
                f"{dev}api-stability.md",
                f"{dev}tools.md",
                f"{dev}docs-maintenance.md",
                f"{dev}gui-layout.md",
                f"{dev}release.md",
                f"{dev}upstream-sync.md",
            ),
        ),
        Document(
            "HDS-SEC",
            "Security Description",
            "The security review of the tool: what it protects, the threats, the measures and how to verify them.",
            "IT departments, security officers",
            ("docs/SECURITY.md",),
        ),
        Document(
            "HDS-RN",
            f"Release Notes {version}",
            f"What is new in version {version}, how to upgrade and what is fixed.",
            "Everyone",
            (f"docs/releases/{version}.md",),
        ),
    )


# ---------------------------------------------------------------------------------------------
# Markdown to HTML


def slug(text: str) -> str:
    """GitHub's anchor of a heading (the rule of tests/test_docs_links.py)."""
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
        from pygments import highlight  # type: ignore[import-untyped]
        from pygments.formatters import HtmlFormatter  # type: ignore[import-untyped]
        from pygments.lexers import get_lexer_by_name  # type: ignore[import-untyped]
        from pygments.util import ClassNotFound  # type: ignore[import-untyped]
    except ImportError:  # pragma: no cover - pygments comes with rich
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


class _Renderer:
    """Renders the sources of one document into one HTML body."""

    def __init__(self, doc: Document, docs: Sequence[Document]) -> None:
        self.doc = doc
        self.md = _parser()
        self.sources = [(ROOT / s).resolve() for s in doc.sources]
        self.index = {p: i for i, p in enumerate(self.sources)}
        self.other: dict[Path, Document] = {}
        for d in docs:
            if d is doc:
                continue
            for s in d.sources:
                self.other.setdefault((ROOT / s).resolve(), d)
        self.counters = [0] * 7
        self.figures = 0
        self.headings: list[Heading] = []
        self.used: set[str] = set()
        self.single = len(self.sources) == 1

    # -- links ------------------------------------------------------------------------------
    def _target(self, src: Path, href: str) -> tuple[str | None, str | None]:
        """(href inside this PDF, or None; the number of the other document, or None)."""
        if re.match(r"^[a-z]+:", href):
            return href, None
        if href.startswith("#"):
            return f"#f{self.index[src]}-{href[1:]}", None
        path, _, frag = href.partition("#")
        target = (src.parent / path).resolve()
        if target.is_dir():
            target = target / "README.md"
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
                    title = next((d.title for d in _ALL if d.number == other), "")
                    span.content = "</span>" + (
                        f' <span class="docref">({other}, <i>{html.escape(title)}</i>)</span>'
                        if other
                        else ""
                    )
                    out.append(span)
                continue
            if tok.type == "image":
                srcattr = str(tok.attrs.get("src", ""))
                if not re.match(r"^[a-z]+:", srcattr):
                    tok.attrs["src"] = (src.parent / srcattr).resolve().as_uri()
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

        text = src.read_text(encoding="utf-8")
        tokens = self.md.parse(text)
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
                raw = inline.content
                anchor = slug(raw)
                base, n = anchor, 1
                while anchor in local:
                    anchor, n = f"{base}-{n}", n + 1
                local.add(anchor)
                if skip_title and level == 1:
                    skip_title = False
                    k += 3
                    continue
                level -= shift
                level = max(1, min(level, 6))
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
                    num.content = f'<span class="num">{number}</span>'
                    inline.children.insert(0, num)
                out.extend([tok, inline, tokens[k + 2]])
                k += 3
                continue
            if tok.type == "inline" and tok.children is not None:
                tok.children = self._fix_inline(src, tok.children)
                for child in tok.children:
                    if child.type == "image":
                        self.figures += 1
            out.append(tok)
            k += 1
        body = self.md.renderer.render(out, self.md.options, {})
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
            return (
                f'<figure><img src="{m.group(1)}" alt="{m.group(2)}"/>'
                f"<figcaption><b>Figure {n}.</b> {m.group(2)}</figcaption></figure>"
            )

        return self._FIG.sub(one, body)

    def build(self) -> Built:
        parts = [self.render_file(i, src) for i, src in enumerate(self.sources)]
        return Built("\n".join(parts), self.headings, self.counters[0])


_ALL: tuple[Document, ...] = ()
_ID = re.compile(
    r"(?<![\w/#.-])((?:IF|HDS|REQ|D|ICD)-[A-Z0-9][A-Za-z0-9]*(?:-[A-Z0-9]+)*)(?![\w-])"
)


def _keep_ids_whole(body: str) -> str:
    """Keep an ID such as IF-01 or HDS-UM on one line (the text between the tags only), and a
    short name in code in the first cell of a row (a command such as `import-connections`)."""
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
    date: str  # ISO date of the commit
    commit: str  # short hash, or "" outside Git
    released: bool  # the commit has the tag v<version>
    stamp: str = ""  # the PDF date of the commit, so a second build gives the same bytes


def _git(*args: str) -> str:
    try:
        return subprocess.run(
            ["git", *args], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()
    except OSError, subprocess.CalledProcessError:
        return ""


def edition() -> Edition:
    sys.path.insert(0, str(ROOT / "src"))
    from harness_design_studio import __version__

    commit = _git("rev-parse", "--short=12", "HEAD")
    date = _git("log", "-1", "--format=%cs") or _dt.date.today().isoformat()
    tags = _git("tag", "--points-at", "HEAD").split()
    epoch = os.environ.get("SOURCE_DATE_EPOCH") or _git("log", "-1", "--format=%ct")
    when = _dt.datetime.fromtimestamp(int(epoch) if epoch.isdigit() else 0, _dt.UTC)
    stamp = when.strftime("D:%Y%m%d%H%M%S+00'00'")
    return Edition(__version__, date, commit, f"v{__version__}" in tags, stamp)


def _css(doc: Document, ed: Edition) -> str:
    fonts = FONTS.resolve().as_uri()
    try:
        from pygments.formatters import HtmlFormatter

        code_css = HtmlFormatter(style="default").get_style_defs("pre")
    except ImportError:  # pragma: no cover
        code_css = ""
    head_left = html.escape(f"{PRODUCT} · {doc.title}")
    head_right = html.escape(f"{doc.number} · Issue {ed.version}")
    return f"""
@font-face {{ font-family: "Inter"; src: url("{fonts}/Inter-Regular.ttf"); font-weight: 400; }}
@font-face {{ font-family: "Inter"; src: url("{fonts}/Inter-Medium.ttf"); font-weight: 500; }}
@font-face {{ font-family: "Inter"; src: url("{fonts}/Inter-SemiBold.ttf"); font-weight: 600 700; }}
@font-face {{ font-family: "JetBrains Mono"; src: url("{fonts}/JetBrainsMono-Regular.ttf"); font-weight: 400; }}
@font-face {{ font-family: "JetBrains Mono"; src: url("{fonts}/JetBrainsMono-Medium.ttf"); font-weight: 500 700; }}
@page {{
  size: A4; margin: 24mm 18mm 20mm 20mm;
  @top-left {{ content: "{head_left}"; font: 500 7.5pt "Inter", sans-serif; color: #555; vertical-align: bottom; padding-bottom: 3mm; }}
  @top-right {{ content: "{head_right}"; font: 500 7.5pt "Inter", sans-serif; color: #555; vertical-align: bottom; padding-bottom: 3mm; }}
  @bottom-left {{ content: "{html.escape(PRODUCT)} {ed.version} · Public"; font: 7.5pt "Inter", sans-serif; color: #777; vertical-align: top; padding-top: 3mm; }}
  @bottom-right {{ content: "Page " counter(page) " of " counter(pages); font: 7.5pt "Inter", sans-serif; color: #777; vertical-align: top; padding-top: 3mm; }}
}}
@page :first {{ margin: 0; @top-left {{ content: none; }} @top-right {{ content: none; }} @bottom-left {{ content: none; }} @bottom-right {{ content: none; }} }}
/* no contextual alternates or ligatures: their glyphs have no Unicode value, so a copied
   command or number would come out wrong (Inter's hyphen between capitals, for example) */
* {{ font-feature-settings: "calt" 0, "case" 0, "liga" 0, "dlig" 0; font-variant-ligatures: none; }}
html {{ font-family: "Inter", "DejaVu Sans", sans-serif; font-size: 9.6pt; line-height: 1.45; color: #1d1d24; }}
body {{ margin: 0; }}
a {{ color: {ACCENT}; text-decoration: none; }}
a.ext {{ text-decoration: underline; text-decoration-color: #b9a8ee; }}
.docref {{ color: #555; font-size: 0.92em; }}
p, li {{ orphans: 3; widows: 3; }}
h1, h2, h3, h4, h5, h6 {{ font-weight: 600; line-height: 1.25; break-after: avoid; color: #14141c; }}
h1 {{ break-before: page; font-size: 19pt; color: {ACCENT}; margin: 0 0 6mm; padding-bottom: 2.5mm; border-bottom: 1.5pt solid {ACCENT}; }}
h2 {{ font-size: 13.5pt; margin: 7mm 0 2.5mm; }}
h3 {{ font-size: 11.2pt; margin: 5.5mm 0 2mm; }}
h4 {{ font-size: 10pt; margin: 4.5mm 0 1.5mm; }}
h5, h6 {{ font-size: 9.6pt; margin: 4mm 0 1.5mm; color: #333; }}
.num {{ display: inline-block; min-width: 2.2em; margin-right: 0.4em; color: {ACCENT}; }}
h1 .num {{ min-width: 1.4em; }}
code {{ font-family: "JetBrains Mono", "DejaVu Sans Mono", monospace; font-size: 0.86em; background: #f2f0f8; padding: 0.05em 0.25em; border-radius: 2px; overflow-wrap: anywhere; }}
pre {{ font-family: "JetBrains Mono", "DejaVu Sans Mono", monospace; font-size: 7.8pt; line-height: 1.4; background: #f7f6fb; border: 0.5pt solid #ddd8ee; border-left: 2pt solid {ACCENT}; padding: 2.5mm 3mm; white-space: pre-wrap; overflow-wrap: anywhere; break-inside: auto; }}
pre code {{ background: none; padding: 0; font-size: inherit; }}
table {{ border-collapse: collapse; width: 100%; margin: 2.5mm 0 4mm; font-size: 8.4pt; line-height: 1.35; }}
thead {{ display: table-header-group; }}
tr {{ break-inside: avoid; }}
th {{ background: #ece8f8; color: #14141c; font-weight: 600; text-align: left; }}
th, td {{ border: 0.5pt solid #cfc9e2; padding: 1.3mm 1.8mm; vertical-align: top; overflow-wrap: anywhere; }}
td:first-child, th:first-child, td:first-child code {{ overflow-wrap: normal; }}
.nb {{ white-space: nowrap; }}
tbody tr:nth-child(even) td {{ background: #faf9fd; }}
blockquote {{ margin: 3mm 0; padding: 2mm 4mm; border-left: 2.5pt solid #9a86de; background: #f6f4fc; color: #2a2a35; }}
blockquote p {{ margin: 1mm 0; }}
hr {{ border: none; border-top: 0.5pt solid #ccc; margin: 5mm 0; }}
ul, ol {{ padding-left: 6mm; }}
li {{ margin: 0.6mm 0; }}
figure {{ margin: 4mm 0; break-inside: avoid; text-align: center; }}
figure img {{ max-width: 100%; max-height: 150mm; border: 0.5pt solid #ddd; }}
figcaption {{ font-size: 8pt; color: #444; text-align: left; margin-top: 1.5mm; }}
img {{ max-width: 100%; }}
main {{ break-before: page; }}
main.flow h1 {{ break-before: auto; margin-top: 9mm; }}
main.flow > section:first-child h1:first-child {{ margin-top: 0; }}

/* cover */
.cover {{ height: 297mm; width: 210mm; position: relative; overflow: hidden; break-after: page; }}
.cover .band {{ background: {ACCENT}; color: white; padding: 26mm 22mm 14mm; }}
.cover .band img {{ width: 22mm; height: 22mm; float: right; border-radius: 4mm; background: white; padding: 1.5mm; }}
.cover .product {{ font-size: 13pt; font-weight: 500; letter-spacing: 0.04em; opacity: 0.92; }}
.cover .title {{ font-size: 30pt; font-weight: 700; line-height: 1.12; margin-top: 18mm; }}
.cover .purpose {{ font-size: 11pt; line-height: 1.45; margin-top: 6mm; max-width: 150mm; opacity: 0.95; }}
.cover .meta {{ margin: 14mm 22mm 0; font-size: 10pt; border-collapse: collapse; width: auto; }}
.cover .meta td {{ border: none; padding: 1.6mm 8mm 1.6mm 0; background: none !important; }}
.cover .meta td:first-child {{ color: #666; }}
.cover .foot {{ position: absolute; bottom: 16mm; left: 22mm; right: 22mm; font-size: 8pt; color: #666; border-top: 0.5pt solid #ccc; padding-top: 3mm; line-height: 1.5; }}

/* front matter */
.front h1 {{ }}
.set td:first-child, .set th:first-child {{ white-space: nowrap; width: 18mm; }}
.set td:first-child code {{ overflow-wrap: normal; }}
.control td:first-child {{ width: 42mm; color: #444; font-weight: 500; }}
.notices p {{ font-size: 8.2pt; color: #333; margin: 1.2mm 0; }}
.toc {{ font-size: 9.4pt; }}
.toc .entry {{ display: flex; align-items: baseline; margin: 0.9mm 0; }}
.toc .entry .t {{ flex: 0 1 auto; }}
.toc .entry .dots {{ flex: 1 1 auto; border-bottom: 0.8pt dotted #aaa; margin: 0 1.5mm; min-width: 6mm; transform: translateY(-0.8mm); }}
.toc .entry .p {{ flex: 0 0 10mm; text-align: right; }}
.toc .l1 {{ font-weight: 600; margin-top: 2.6mm; }}
.toc .l2 {{ padding-left: 7mm; }}
.toc .l3 {{ padding-left: 14mm; font-size: 8.8pt; color: #333; }}
.toc .n {{ display: inline-block; min-width: 9mm; color: {ACCENT}; }}
.toc .l3 .n {{ min-width: 11mm; }}
{code_css}
"""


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
    return f"""<div class="cover">
  <div class="band">{img}<div class="product">{PRODUCT.upper()}</div>
    <div class="title">{html.escape(doc.title)}</div>
    <div class="purpose">{html.escape(doc.purpose)}</div></div>
  <table class="meta">{meta}</table>
  <div class="foot">{PRODUCT} is an offline tool for the design of spacecraft wiring harnesses.
  This document is made from the Markdown sources of the tool by <code>tools/build_pdfs.py</code>; the
  sources are the master copy. Classification: public.</div>
</div>"""


def _control(doc: Document, docs: Sequence[Document], ed: Edition) -> str:
    status = (
        "Released with the version of the tool named in Issue"
        if ed.released
        else "Working edition, made from a commit that has no release tag"
    )
    if len(doc.sources) > 8:
        folder = str(Path(doc.sources[0]).parent)
        sources = f"The {len(doc.sources)} Markdown files of <code>{html.escape(folder)}/</code>, in the order of the contents"
    else:
        sources = (
            "<br/>".join(f"<code>{html.escape(s)}</code>" for s in doc.sources)
            or "Made by <code>tools/build_pdfs.py</code>"
        )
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
        f"<tr><td><code>{d.number}</code></td><td>{html.escape(d.title)}</td><td>{html.escape(d.purpose)}</td></tr>"
        for d in docs
    )
    return f"""<div class="front">
<h1 id="document-control">Document control</h1>
<table class="control"><tbody>{table}</tbody></table>
<h2 id="conventions">Conventions</h2>
<ul>
<li>Text in <code>monospace</code> is a command, a file name, a key or a value. Type it as it is shown.</li>
<li>Text in <b>bold</b> or <i>italics</i> in a step is a word that the program shows: a button, a menu, a field or a message.</li>
<li>A reference such as <span class="docref">(HDS-UM, <i>User Manual</i>)</span> names another document of this set.</li>
<li>A value marked EXAMPLE is not an engineering value. Do not use it in a design.</li>
<li>The issue of each document is the version of the tool. Use the documents of one issue together.</li>
</ul>
<h2 id="notices">Notices</h2>
{_notices()}
<h2 id="the-documentation-set">The documentation set</h2>
<table class="set"><thead><tr><th>Number</th><th>Title</th><th>Purpose</th></tr></thead><tbody>{related}</tbody></table>
</div>"""


def _notices() -> str:
    """The legal texts, word for word from their one source (decision D-210)."""
    sys.path.insert(0, str(ROOT / "src"))
    from harness_design_studio.core import legal_texts as lt

    texts = (
        lt.INTENDED_USE,
        lt.DISCLAIMER,
        lt.NOT_REVIEWED,
        lt.PROJECT_STATUS,
        lt.LICENCE,
        lt.AI_AUTHORSHIP,
        lt.NON_AFFILIATION,
        lt.TRADEMARKS,
    )
    return '<div class="notices">' + "".join(f"<p>{html.escape(t)}</p>" for t in texts) + "</div>"


def _toc(headings: Iterable[Heading], pages: dict[str, int] | None) -> str:
    rows = []
    for h in headings:
        if not h.in_toc:
            continue
        page = str(pages.get(h.anchor, "")) if pages else ""
        text = re.sub(r"<a [^>]*>|</a>", "", h.text)
        rows.append(
            f'<div class="entry l{h.level}"><span class="t"><a href="#{h.anchor}"><span class="n">{h.number}</span>{text}</a></span>'
            f'<span class="dots"></span><span class="p">{page}</span></div>'
        )
    return f'<div class="front toc"><h1 id="contents">Contents</h1>{"".join(rows)}</div>'


def _index_markdown(docs: Sequence[Document]) -> str:
    lines = [
        "# Documentation Index",
        "",
        "## How to use this set",
        "",
        "Each document of this set has a number of the form `HDS-XXX`. The issue of each document is the version of the tool that it describes. Use the documents of one issue together.",
        "",
        "1. Read the *Installation Guide* (HDS-INS) to install the tool.",
        "2. Read the *Getting Started Guide* (HDS-GSG) to make your first harness.",
        "3. Use the *User Manual* (HDS-UM) for each task, and the references for details.",
        "4. If a problem occurs, read the *Troubleshooting Guide and FAQ* (HDS-TRB).",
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
        "| install the tool or check that it works offline | HDS-INS |",
        "| learn the tool | HDS-GSG, then HDS-UM |",
        "| do a task in the editor or with a command | HDS-UM, HDS-UG, HDS-HTG |",
        "| look up a command, a setting, a file or a rule | HDS-CLI, HDS-CFG, HDS-FMT, HDS-RUL |",
        "| bring data in or take data out | HDS-IMP, HDS-OUT |",
        "| connect the tool to other programs or processes | HDS-ICD |",
        "| understand how a number is made | HDS-MOD |",
        "| assess the tool for my organisation | HDS-SRS, HDS-SEC, HDS-ICD, HDS-ARC |",
        "| change or extend the tool | HDS-DEV, HDS-ARC |",
    ]
    return "\n".join(lines) + "\n"


def compose(
    doc: Document,
    docs: Sequence[Document],
    ed: Edition,
    pages: dict[str, int] | None = None,
    work: Path | None = None,
) -> tuple[str, list[Heading]]:
    """The HTML of one document, and its headings in order (front matter first)."""
    if not doc.sources:
        assert work is not None
        path = work / f"{doc.number}.md"
        path.write_text(_index_markdown(docs), encoding="utf-8")
        doc = Document(
            doc.number, doc.title, doc.purpose, doc.audience, (str(path),), doc.toc_depth
        )
    built = _Renderer(doc, docs).build()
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
    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"/>
<title>{html.escape(doc.number)} {html.escape(doc.title)}</title><style>{_css(doc, ed)}</style></head>
<body>{_cover(doc, ed)}{_control(doc, docs, ed)}{_toc(built.headings, pages)}<main class="{flow}">{built.body}</main></body></html>"""
    return page, front + built.headings


# ---------------------------------------------------------------------------------------------
# Printing


def _outline_pages(pdf: Path) -> list[int]:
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
    from playwright.sync_api import sync_playwright

    global _ALL
    _ALL = tuple(docs)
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
                found = _outline_pages(target)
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
        prog="python -m tools.build_pdfs", description=__doc__.split("\n\n")[0]
    )
    parser.add_argument("--out", type=Path, default=ROOT / "dist" / "docs-pdf")
    parser.add_argument(
        "--only",
        nargs="*",
        default=None,
        metavar="NUMBER",
        help="build only these documents (for example HDS-ICD)",
    )
    parser.add_argument("--html", action="store_true", help="also keep the HTML of each document")
    args = parser.parse_args(argv)
    docs = catalogue(edition().version)
    selected = [d for d in docs if args.only is None or d.number in args.only]
    missing = [s for d in selected for s in d.sources if not (ROOT / s).is_file()]
    if missing:
        print("missing sources: " + ", ".join(missing), file=sys.stderr)
        return 1
    build(docs, selected, args.out, args.html)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
