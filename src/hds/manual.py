# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The user manual inside the program (roadmap R75): the user pages of `docs/` as Markdown files
in the package (`hds/help/`, with the pictures they show), their chapters and sections, a search
over them and where a link of a page goes.

The pages in `hds/help/` are copies of `docs/`: `tools/components.py` makes them again in the
release PR (generated pages, as `docs/COMPONENTS.md`), and `pytest -m generated` checks them. A
section is found by the anchor GitHub gives its heading (`slug`), so a link of `docs/` such as
`GETTING_STARTED.md#add-the-wires` works here too.

Nothing here opens a link: `link_target` only says whether a link is a place in the manual, a
page that is not in it, or an address outside the program (the Workbench copies that one to the
clipboard, rule 6). Standard library only."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

#: The folder of the pages in the package.
HELP_DIR = Path(__file__).resolve().parent / "help"
#: The folder of the pictures, inside `HELP_DIR`.
IMAGES = "images"


@dataclass(frozen=True)
class Chapter:
    """A page of the manual: its file (the same name as in `docs/`) and its title."""

    file: str
    title: str


#: The chapters in the order of the contents list. Quick start comes first: the two ways in
#: (plan the system, build a harness).
CHAPTERS: tuple[Chapter, ...] = (
    Chapter("QUICK_START.md", "Quick start"),
    Chapter("GETTING_STARTED.md", "Getting started"),
    Chapter("BLOCKS_FORMAT.md", "Block diagram format"),
    Chapter("META_FORMAT.md", "Sidecar and config format"),
    Chapter("ECSS_RULES.md", "ECSS rules"),
    Chapter("FAMILY_GROUPS.md", "Family-group codes and part classes"),
    Chapter("CLI.md", "Command line reference"),
    Chapter("EXAMPLES.md", "Examples"),
    Chapter("VALIDATION.md", "Validation"),
)
FIRST = CHAPTERS[0].file

#: Headings that list the sections of a page by hand: the contents list has its own.
CONTENTS_HEADINGS = {"contents", "contents of this page", "on this page", "table of contents"}

_FENCE = re.compile(r"^\s{0,3}(```|~~~)")
_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_IMAGE = re.compile(r"!\[[^\]]*\]\(\s*<?([^)\s>]+)")
_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")


def chapter(file: str) -> Chapter | None:
    """The chapter of the file name `file` (None: not a page of the manual)."""
    return next((c for c in CHAPTERS if c.file == file), None)


def page_path(file: str, folder: Path = HELP_DIR) -> Path:
    return folder / file


def read_page(file: str, folder: Path = HELP_DIR) -> str:
    """The Markdown of a page (Windows line ends read as one)."""
    return page_path(file, folder).read_text(encoding="utf-8")


def plain(text: str) -> str:
    """The text of a heading as it reads: no `code` marks, links as their text, no emphasis."""
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
    return re.sub(r"[`*_]", "", text).strip()


def slug(text: str) -> str:
    """The anchor that GitHub (and the PDF tool) gives a heading: lower case, the marks and
    punctuation dropped (letters, digits, `_` and `-` stay), a space for each `-`."""
    words = unicodedata.normalize("NFC", plain(text)).lower()
    kept = "".join(ch for ch in words if ch.isalnum() or ch in "_- ")
    return kept.replace(" ", "-")


@dataclass(frozen=True)
class Section:
    """A heading of a page and the text under it, up to the next heading."""

    file: str
    level: int  # 1 to 6
    title: str  # as it reads
    anchor: str  # the GitHub anchor, unique in its page
    text: str  # the Markdown under the heading


def sections(file: str, markdown: str) -> list[Section]:
    """The headings of a page in their order (none inside a fenced code block). A second
    heading of the same text gets `-1`, the third `-2`, as on GitHub."""
    out: list[Section] = []
    seen: dict[str, int] = {}
    fence = False
    head: tuple[int, str] | None = None
    body: list[str] = []

    def close() -> None:
        if head is None:
            return
        level, title = head
        base = slug(title)
        n = seen.get(base, 0)
        seen[base] = n + 1
        anchor = base if n == 0 else f"{base}-{n}"
        out.append(Section(file, level, plain(title), anchor, "\n".join(body).strip()))

    for line in markdown.splitlines():
        if _FENCE.match(line):
            fence = not fence
        m = None if fence else _HEADING.match(line)
        if m:
            close()
            head, body = (len(m.group(1)), m.group(2)), []
        else:
            body.append(line)
    close()
    return out


def anchors(file: str, markdown: str) -> set[str]:
    return {s.anchor for s in sections(file, markdown)}


def pictures(markdown: str) -> list[str]:
    """The local pictures a page shows (`images/x.png`), in order, once each."""
    out: list[str] = []
    fence = False
    for line in markdown.splitlines():
        if _FENCE.match(line):
            fence = not fence
            continue
        if fence:
            continue
        for m in _IMAGE.finditer(line):
            src = m.group(1)
            if not _SCHEME.match(src) and src not in out:
                out.append(src)
    return out


@dataclass(frozen=True)
class Hit:
    """A section that holds every word of a search."""

    section: Section
    in_title: bool  # every word is in the heading
    whole: bool = False  # every word is a whole word of the section (or the phrase is in it)


def index(folder: Path = HELP_DIR) -> list[Section]:
    """Every section of every chapter, in the order of the manual (a page that cannot be read
    is left out; the window says so when it is opened)."""
    out: list[Section] = []
    for c in CHAPTERS:
        try:
            out += sections(c.file, read_page(c.file, folder))
        except (OSError, UnicodeDecodeError):
            continue
    return out


def _word(word: str, whole: bool) -> re.Pattern[str]:
    """`word` at the start of a word of a text (`can` in `canvas`), or as a whole word. A word in
    capitals of two to five letters (`CAN`, `ECSS`, `RS422`) is a name: as a whole word its case
    counts, so `CAN` is the bus and not the verb."""
    if whole and 1 < len(word) <= 5 and word.isupper():
        return re.compile(rf"(?<!\w){re.escape(word)}(?!\w)")
    end = r"(?!\w)" if whole else ""
    return re.compile(rf"(?<!\w){re.escape(word)}{end}", re.IGNORECASE)


def search(query: str, found: list[Section]) -> list[Hit]:
    """The sections of `found` (`index`) where every word of `query` begins a word (any case,
    any order; `can` finds `canvas`, never `scan`, HF5-30). The order: the sections whose
    heading holds every word as a whole word, then those that hold the whole phrase (`go to`,
    as typed), then those that hold every word as a whole word (a word in capitals such as
    `CAN` in its own case), then those whose heading holds every word at a word start, then
    the rest; within each group the section that holds the phrase or the words most often
    comes first, then the order of the manual. No words give no hit; the hand-made
    contents lists are left out."""
    words = query.split()
    if not words:
        return []
    starts = [_word(w, False) for w in words]
    wholes = [_word(w, True) for w in words]
    phrase = (
        re.compile(r"(?<!\w)" + r"\s+".join(re.escape(w) for w in words) + r"(?!\w)", re.I)
        if len(words) > 1
        else None
    )
    ranked: list[tuple[int, int, int, Hit]] = []
    for n, s in enumerate(found):
        if s.title.lower() in CONTENTS_HEADINGS:
            continue
        text = f"{s.title}\n{s.text}"
        if not all(w.search(text) for w in starts):
            continue
        in_title = all(w.search(s.title) for w in starts)
        title_whole = all(w.search(s.title) for w in wholes)
        in_phrase = phrase is not None and phrase.search(text) is not None
        whole = in_phrase or all(w.search(text) for w in wholes)
        tier = 0 if title_whole else 1 if in_phrase else 2 if whole else 3 if in_title else 4
        # within a tier, the section that names the phrase (or the words) most often first
        many = phrase.findall(text) if in_phrase and phrase is not None else []
        count = len(many) or sum(len(w.findall(text)) for w in (wholes if whole else starts))
        ranked.append((tier, -count, n, Hit(s, in_title, whole)))
    return [r[3] for r in sorted(ranked, key=lambda r: r[:3])]


@dataclass(frozen=True)
class Target:
    """Where a link of a page goes.

    - `kind` "page": a chapter (`file`) and a section of it (`anchor`, "" for the top);
    - "outside": an address outside the program (`address`): it is copied, never opened;
    - "missing": a file of the source that is not a page of the manual (`address`)."""

    kind: str
    file: str = ""
    anchor: str = ""
    address: str = ""


def link_target(current: str, href: str) -> Target:
    """Where the link `href` of the page `current` goes (no file is read)."""
    href = href.strip()
    if _SCHEME.match(href) and not href.lower().startswith("file:"):
        return Target("outside", address=href)
    path, _hash, anchor = href.partition("#")
    if href.lower().startswith("file:"):
        return Target("missing", address=href)
    if not path:
        return Target("page", current, anchor)
    # the pages sit side by side, as in docs/
    name = PurePosixPath(path)
    parts = [p for p in name.parts if p not in (".", "")]
    if len(parts) == 1 and chapter(parts[0]) is not None:
        return Target("page", parts[0], anchor)
    return Target("missing", address=path)
