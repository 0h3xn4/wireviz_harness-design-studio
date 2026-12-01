# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The PDF documentation set (tools/build_pdfs.py, D-273): the list of documents, the layout of
the Markdown and one printed document."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tools import build_pdfs as bp

ROOT = Path(__file__).resolve().parents[1]


def _docs() -> tuple[bp.Document, ...]:
    return bp.catalogue(bp.edition().version)


def test_every_source_of_the_set_exists_and_numbers_are_unique() -> None:
    docs = _docs()
    numbers = [d.number for d in docs]
    assert len(numbers) == len(set(numbers))
    assert len({d.file_name for d in docs}) == len(docs)
    for d in docs:
        assert re.fullmatch(r"HDS-[A-Z]{2,3}", d.number), d.number
        for s in d.sources:
            assert (ROOT / s).is_file(), f"{d.number}: {s}"


def test_every_page_of_the_manual_and_the_models_is_in_the_set() -> None:
    sources = {s for d in _docs() for s in d.sources}
    for folder in ("user-manual", "models", "developer"):
        for page in sorted((ROOT / "docs" / folder).glob("*.md")):
            rel = page.relative_to(ROOT).as_posix()
            if (
                rel == "docs/developer/CLAUDE_HISTORY.md"
            ):  # the history of an agent file, not a guide
                continue
            assert rel in sources, f"{rel} is in no PDF of the set"
    assert "docs/ICD.md" in sources


def _render(tmp_path: Path, files: dict[str, str], other: dict[str, str] | None = None) -> bp.Built:
    for name, text in {**files, **(other or {})}.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    doc = bp.Document("HDS-TST", "Test", "p", "a", tuple(str(tmp_path / n) for n in files))
    docs = [doc]
    if other:
        docs.append(
            bp.Document("HDS-OTH", "Other", "p", "a", tuple(str(tmp_path / n) for n in other))
        )
    bp._ALL = tuple(docs)
    return bp._Renderer(doc, docs).build()


def test_headings_are_numbered_and_the_hand_made_contents_are_left_out(tmp_path: Path) -> None:
    built = _render(
        tmp_path,
        {
            "a.md": "# Page A\n\n## Contents\n\n- [Two](#two)\n\n## Two\n\n### 1. First step\n\ntext\n\n## Two\n",
            "b.md": "# Page B\n\n## Intro\n",
        },
    )
    got = [(h.level, h.number, h.text) for h in built.headings]
    assert got == [
        (1, "1", "Page A"),
        (2, "1.1", "Two"),
        (3, "1.1.1", "First step"),
        (2, "1.2", "Two"),
        (1, "2", "Page B"),
        (2, "2.1", "Intro"),
    ]
    assert "Contents" not in built.body
    assert '<span class="num">1.1.1</span>First step' in built.body  # the step number gives way
    assert 'id="f0-two"' in built.body and 'id="f0-two-1"' in built.body  # GitHub's anchors


def test_a_single_page_document_starts_at_its_second_level(tmp_path: Path) -> None:
    built = _render(tmp_path, {"a.md": "# Title\n\n## One\n\n### One a\n"})
    assert [(h.level, h.number) for h in built.headings] == [(1, "1"), (2, "1.1")]
    assert "Title" not in built.body  # the title is on the cover


def test_links_go_to_their_place_or_name_the_other_document(tmp_path: Path) -> None:
    built = _render(
        tmp_path,
        {
            "a.md": "# A\n\n[to b](b.md#part) [self](#a) [web](https://example.org) [other](c.md) [out](../nowhere.md)\n",
            "b.md": "# B\n\n## Part\n",
        },
        {"c.md": "# C\n"},
    )
    body = built.body
    assert '<a href="#f1-part">to b</a>' in body
    assert '<a href="#f0-a">self</a>' in body
    assert '<a href="https://example.org" class="ext">web</a>' in body
    assert (
        '<span class="xref">other</span> <span class="docref">(<span class="nb">HDS-OTH</span>, <i>Other</i>)</span>'
        in body
    )
    assert '<span class="xref">out</span>' in body and "nowhere.md" not in body


def test_a_picture_gets_a_numbered_caption_and_an_absolute_path(tmp_path: Path) -> None:
    (tmp_path / "img.png").write_bytes(b"")
    built = _render(tmp_path, {"a.md": "# A\n\n![The window](img.png)\n"})
    assert "<b>Figure 1.</b> The window" in built.body
    assert (tmp_path / "img.png").resolve().as_uri() in built.body


@pytest.mark.slow
def test_a_printed_document_has_its_front_matter_page_numbers_and_bookmarks(tmp_path: Path) -> None:
    pytest.importorskip("pypdf")
    sync_api = pytest.importorskip("playwright.sync_api")
    try:
        with sync_api.sync_playwright() as pw:
            pw.chromium.launch().close()
    except Exception as exc:  # noqa: BLE001 - no browser here
        pytest.skip(f"no Chromium: {exc}")
    from pypdf import PdfReader

    docs = _docs()
    rn = next(d for d in docs if d.number == "HDS-RN")
    (made,) = bp.build(docs, [rn], tmp_path, keep_html=False)
    reader = PdfReader(made)
    assert len(reader.pages) >= 5
    first = reader.pages[0].extract_text()
    assert "Release Notes" in first and "HDS-RN" in first
    control = reader.pages[1].extract_text()
    assert "Document control" in control and "Page 2 of" in control
    texts = [p.extract_text() for p in reader.pages]
    toc = next(t for t in texts if re.search(r"^Contents$", t, re.MULTILINE))
    assert re.search(r"^1 .+ \d+$", toc, re.MULTILINE)  # chapter 1 with its page number
    for text in texts:  # every glyph has its character: a copied command is the command
        assert not re.search("[\ue000-\uf8ff]", text)
    assert reader.metadata is not None and reader.metadata.title == f"HDS-RN {rn.title}"
    assert len(reader.outline) >= 3
    (again,) = bp.build(docs, [rn], tmp_path / "again", keep_html=False)
    assert again.read_bytes() == made.read_bytes()  # the date is that of the commit, not now


@pytest.mark.slow
def test_a_relative_output_folder_works(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """CI and the release workflow pass `--out dist/docs-pdf`, a relative folder; the HTML of the
    first print must still have a file URI."""
    pytest.importorskip("pypdf")
    sync_api = pytest.importorskip("playwright.sync_api")
    try:
        with sync_api.sync_playwright() as pw:
            pw.chromium.launch().close()
    except Exception as exc:  # noqa: BLE001 - no browser here
        pytest.skip(f"no Chromium: {exc}")
    monkeypatch.chdir(tmp_path)
    assert bp.main(["--out", "dist/docs-pdf", "--only", "HDS-RN"]) == 0
    assert len(list((tmp_path / "dist" / "docs-pdf").glob("HDS-RN_*.pdf"))) == 1
