# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The PDF documentation set (tools/build_pdfs.py): the list of documents, the layout of the
Markdown and one printed document (only where markdown-it-py, pypdf and Chromium are installed)."""

from __future__ import annotations

import importlib
import re
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"


def _bp() -> ModuleType:
    if str(TOOLS) not in sys.path:
        sys.path.insert(0, str(TOOLS))
    return importlib.import_module("build_pdfs")


def _docs() -> tuple:  # type: ignore[type-arg]
    bp = _bp()
    return tuple(bp.catalogue(bp.version()))


def _sources() -> set[str]:
    return {s for d in _docs() if d.generator is None for s in d.sources}


# ---- the catalogue -------------------------------------------------------------------------------


def test_numbers_file_names_and_sources() -> None:
    docs = _docs()
    numbers = [d.number for d in docs]
    assert len(numbers) == len(set(numbers))
    assert len({d.file_name for d in docs}) == len(docs)
    for d in docs:
        assert re.fullmatch(r"HDS-[A-Z]{2,3}", d.number), d.number
        assert re.fullmatch(rf"{d.number}_[A-Za-z0-9]+(-[A-Za-z0-9]+)*\.pdf", d.file_name)
        assert d.sources or d.generator is not None, d.number
        for s in d.sources:
            assert (ROOT / s).is_file(), f"{d.number}: {s}"
    assert numbers[0] == "HDS-IDX"
    for need in ("HDS-INS", "HDS-UM", "HDS-CLI", "HDS-FMT", "HDS-RUL", "HDS-WVZ", "HDS-RN"):
        assert need in numbers


def test_file_names() -> None:
    bp = _bp()
    names = {d.number: d.file_name for d in _docs()}
    assert names["HDS-IDX"] == "HDS-IDX_Documentation-Index.pdf"
    assert names["HDS-CLI"] == "HDS-CLI_Command-Line-Reference.pdf"
    assert names["HDS-WVZ"] == "HDS-WVZ_WireViz-Syntax-and-Tutorial.pdf"
    version = bp.version().replace(".", "-")
    assert names["HDS-RN"] == f"HDS-RN_Release-Notes-{version}.pdf"


def test_every_hds_document_is_in_the_set() -> None:
    """A new document in docs/ (or at the top of the repository) must get a place in a PDF, or
    a reason in NOT_IN_SET."""
    bp = _bp()
    sources = _sources()
    upstream = set(bp.UPSTREAM_DOCS)
    for path in sorted((ROOT / "docs").rglob("*.md")):
        rel = path.relative_to(ROOT).as_posix()
        if rel in upstream or rel in bp.NOT_IN_SET:
            continue
        assert rel in sources, f"{rel} is in no PDF of the set (tools/build_pdfs.py)"
    for path in sorted(ROOT.glob("*.md")):
        if path.name == "CLAUDE.md":  # the rules for the agents, not a document for users
            continue
        assert path.name in sources, f"{path.name} is in no PDF of the set"
    for name in (".github/SUPPORT.md", ".github/SECURITY.md"):
        assert name in sources


def test_the_lists_of_left_out_files_are_true() -> None:
    bp = _bp()
    for rel in (*bp.UPSTREAM_DOCS, *bp.NOT_IN_SET):
        assert (ROOT / rel).is_file(), rel
    assert not set(bp.NOT_IN_SET) & _sources()
    wvz = next(d for d in _docs() if d.number == "HDS-WVZ")
    assert wvz.upstream
    for d in _docs():  # upstream text only in the WireViz document
        if d.number != wvz.number and d.generator is None:
            assert not set(d.sources) & set(bp.UPSTREAM_DOCS), d.number
    for page in ("docs/syntax.md", "tutorial/readme.md"):
        assert page in wvz.sources


def test_generated_documents() -> None:
    bp = _bp()
    docs = _docs()
    version = bp.version()
    index = bp._index_markdown(docs, version)
    for d in docs:
        assert f"| `{d.number}` | {d.title} |" in index
    install = bp._install_markdown(docs, version)
    assert f"harness_design_studio-{version}-py3-none-any.whl" in install
    assert f"harness-design-studio_{version}_amd64.deb" in install
    assert f"harness-design-studio-{version}-linux-x86_64.tar.gz" in install
    assert f"harness-design-studio-{version}-windows-x86_64-setup.exe" in install
    # the INSTALL.txt of the packages: they hold Python, Qt and Graphviz
    assert install.count("It needs nothing else on the computer") == 2
    assert "./install.sh" in install and "sudo apt --fix-broken install" in install
    assert "harness-design-studio --version" in install
    assert "python3 -m venv .venv" in install  # the section Install of the README
    assert install.count(f"`harness-design-studio-{version}-windows-x86_64.zip`") == 1
    # where the installer packages keep the PDF documents (not separate release files)
    assert "### The documentation as PDF" in install
    for place in ("`/usr/share/doc/harness-design-studio`",
                  "`~/.local/opt/harness-design-studio/docs`", "*Documentation*"):  # fmt: skip
        assert place in install, place
    assert install.count("The documentation (PDF documents) is in the docs") == 2  # INSTALL.txt
    assert "do not hold\nthe PDF documents" in install  # the wheel and the sdist


# ---- the list and the check of an installed set (no Playwright) ----------------------------------


def _fill(folder: Path, names: list[str]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name in names:
        (folder / name).write_bytes(b"%PDF-1.7\n%%EOF\n")


def test_the_names_of_the_set_follow_the_version() -> None:
    bp = _bp()
    names = bp.pdf_names("6.8.0rc1")
    assert names == [d.file_name for d in bp.catalogue("6.8.0rc1")]
    assert names[0] == "HDS-IDX_Documentation-Index.pdf"
    assert "HDS-RN_Release-Notes-6-8-0rc1.pdf" in names
    assert len({n.lower() for n in names}) == len(names)  # also distinct on Windows


def test_check_folder_finds_a_missing_a_bad_and_an_old_pdf(tmp_path: Path) -> None:
    bp = _bp()
    names = bp.pdf_names("6.8.0")
    _fill(tmp_path / "ok", names)
    (tmp_path / "ok" / "copyright").write_text("x", encoding="utf-8")  # the .deb has it there
    assert bp.check_folder(tmp_path / "ok", "6.8.0") == []
    assert bp.check_folder(tmp_path / "not-there", "6.8.0") == [
        f"{tmp_path / 'not-there'}: the folder does not exist"
    ]
    _fill(tmp_path / "bad", names[1:] + ["HDS-RN_Release-Notes-6-7-0.pdf"])
    (tmp_path / "bad" / names[2]).write_bytes(b"")
    assert bp.check_folder(tmp_path / "bad", "6.8.0") == [
        f"{names[0]} is missing",
        f"{names[2]} is not a PDF file",
        "HDS-RN_Release-Notes-6-7-0.pdf is not a document of the set of 6.8.0",
    ]


def test_list_and_check_on_the_command_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bp = _bp()
    assert bp.main(["--list", "--version", "6.8.0"]) == 0
    assert capsys.readouterr().out.split() == bp.pdf_names("6.8.0")
    _fill(tmp_path, bp.pdf_names("6.8.0"))
    assert bp.main(["--check", str(tmp_path), "--version", "6.8.0"]) == 0
    assert bp.main(["--check", str(tmp_path), "--version", "6.9.0"]) == 1
    err = capsys.readouterr().err
    assert "HDS-RN_Release-Notes-6-9-0.pdf is missing" in err
    assert "HDS-RN_Release-Notes-6-8-0.pdf is not a document of the set of 6.9.0" in err
    assert not (tmp_path / ".work").exists()  # --list and --check build nothing


def test_notices_come_from_the_readme() -> None:
    notices = _bp().notices()
    assert "GPL-3.0-only" in notices and "No warranty" in notices
    # every PDF names the sources and carries the disclaimer (R-CREDIT-05)
    assert "Credits." in notices and "Daniel Rojas" in notices and "Disclaimer." in notices
    assert "<details" not in notices and "Original WireViz README" not in notices


def test_the_date_is_source_date_epoch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1000000000")
    ed = _bp().edition()
    assert ed.date == "2001-09-09"
    assert ed.stamp == "D:20010909014640+00'00'"


# ---- Markdown to HTML ----------------------------------------------------------------------------


def _render(tmp_path: Path, files: dict[str, str], other: dict[str, str] | None = None):  # type: ignore[no-untyped-def]
    pytest.importorskip("markdown_it")
    bp = _bp()
    for name, text in {**files, **(other or {})}.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    doc = bp.Document("HDS-TST", "Test", "p", "a", tuple(str(tmp_path / n) for n in files))
    docs = [doc]
    if other:
        docs.append(
            bp.Document("HDS-OTH", "Other", "p", "a", tuple(str(tmp_path / n) for n in other))
        )
    return bp._Renderer(doc, docs, root=tmp_path).build()


def test_headings_are_numbered_and_the_hand_made_contents_are_left_out(tmp_path: Path) -> None:
    built = _render(
        tmp_path,
        {
            "a.md": "# Page A\n\n## Contents\n\n- [Two](#two)\n\n## Two\n\n### 1. First step\n\n"
            "text\n\n## Two\n",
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
    assert '<span class="num">1.1.1</span> First step' in built.body  # the step number gives way
    assert 'id="f0-two"' in built.body and 'id="f0-two-1"' in built.body  # GitHub's anchors


def test_a_single_page_document_starts_at_its_second_level(tmp_path: Path) -> None:
    built = _render(tmp_path, {"a.md": "# Title\n\n## One\n\n### One a\n"})
    assert [(h.level, h.number) for h in built.headings] == [(1, "1"), (2, "1.1")]
    assert "Title" not in built.body  # the title is on the cover


def test_links_go_to_their_place_or_name_the_other_document(tmp_path: Path) -> None:
    built = _render(
        tmp_path,
        {
            "a.md": "# A\n\n[to b](b.md#part) [self](#a) [web](https://example.org) [other](c.md) "
            "[out](../nowhere.md)\n",
            "b.md": "# B\n\n## Part\n",
        },
        {"c.md": "# C\n"},
    )
    body = built.body
    assert '<a href="#f1-part">to b</a>' in body
    assert '<a href="#f0-a">self</a>' in body
    assert '<a href="https://example.org" class="ext">web</a>' in body
    assert (
        '<span class="xref">other</span> <span class="docref">(<span class="nb">HDS-OTH</span>, '
        "<i>Other</i>)</span>" in body
    )
    assert '<span class="xref">out</span>' in body and "nowhere.md" not in body


def test_pictures_get_a_caption_and_remote_pictures_and_folded_blocks_are_left_out(
    tmp_path: Path,
) -> None:
    (tmp_path / "img.png").write_bytes(b"")
    (tmp_path / "sub").mkdir()
    built = _render(
        tmp_path,
        {
            "a.md": "# A\n\n![The window](img.png)\n\n"
            "[![badge](https://img.example.org/b.svg)](https://example.org)\n\n"
            "---\n\n<details>\n<summary>Fold</summary>\n\n# Folded\n\n</details>\n\n## After\n",
            "sub/b.md": "# B\n\n![](img.png)\n",  # a link from the top of the repository
        },
    )
    assert "<b>Figure 1.</b> The window" in built.body
    assert "<b>Figure 2.</b> img.png" in built.body
    assert (tmp_path / "img.png").resolve().as_uri() in built.body
    assert "img.example.org" not in built.body and 'href="https://example.org"' not in built.body
    assert "Folded" not in built.body and "<details" not in built.body
    assert [h.text for h in built.headings] == ["A", "After", "B"]


# ---- one printed document ------------------------------------------------------------------------


def _chromium() -> None:
    pytest.importorskip("markdown_it")
    pytest.importorskip("pypdf")
    sync_api = pytest.importorskip("playwright.sync_api")
    try:
        with sync_api.sync_playwright() as pw:
            pw.chromium.launch().close()
    except Exception as exc:  # noqa: BLE001 - no browser here
        pytest.skip(f"no Chromium: {exc}")


def test_a_printed_document_has_its_front_matter_page_numbers_and_bookmarks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _chromium()
    from pypdf import PdfReader

    bp = _bp()
    docs = bp.catalogue(bp.version())
    rn = next(d for d in docs if d.number == "HDS-RN")
    (made,) = bp.build(docs, [rn], tmp_path / "a", keep_html=False)
    reader = PdfReader(made)
    assert len(reader.pages) > 1
    first = reader.pages[0].extract_text()
    assert "Release Notes" in first and "HDS-RN" in first
    control = reader.pages[1].extract_text()
    assert "Document control" in control and "Page 2 of" in control
    texts = [p.extract_text() for p in reader.pages]
    for text in texts:  # every glyph has its character: a copied command is the command
        assert not re.search("[-]", text)
    assert reader.metadata is not None and reader.metadata.title == f"HDS-RN {rn.title}"

    # the bookmarks: the front matter, then each numbered heading on its page
    pages = bp.outline_pages(made)
    marks = [(m.title, p) for m, p in zip(_flat(reader.outline), pages, strict=True)]
    titles = [t for t, _ in marks]
    assert titles[:5] == [
        "Document control",
        "Conventions",
        "Notices",
        "The documentation set",
        "Contents",
    ]
    chapters = [(t, p) for t, p in marks[5:] if re.match(r"\d+ ", t)]
    assert chapters, titles
    # the table of contents gives the page of each chapter as the bookmarks do; it may run over
    # several pages (the release notes get a chapter per release), up to the first chapter
    toc = "\n".join(texts[marks[4][1] - 1 : marks[5][1] - 1])
    for title, page in chapters:
        assert re.search(rf"^{re.escape(title)} {page}$", toc, re.MULTILINE), (title, page, toc)
        assert title.split(" ", 1)[1] in texts[page - 1]

    # the same input gives the same bytes, also through the command line and a relative folder
    monkeypatch.chdir(tmp_path)
    assert bp.main(["--out", "b", "--only", "HDS-RN"]) == 0
    assert (tmp_path / "b" / made.name).read_bytes() == made.read_bytes()
    assert not (tmp_path / "b" / ".work").exists()


def _flat(items: list) -> list:  # type: ignore[type-arg]
    out: list = []  # type: ignore[type-arg]
    for item in items:
        out += _flat(item) if isinstance(item, list) else [item]
    return out


def test_an_unknown_number_is_refused(capsys: pytest.CaptureFixture[str]) -> None:
    assert _bp().main(["--only", "HDS-NOPE"]) == 2
    assert "HDS-NOPE" in capsys.readouterr().err


def test_the_pdf_leaves_out_the_banner_of_the_readme() -> None:
    bp = _bp()
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert text.startswith("![") and "docs/images/banner.svg" in text.splitlines()[0]
    assert "banner.svg" not in bp.prepare(text)
    assert bp.prepare(text).startswith("# Harness Design Studio")
