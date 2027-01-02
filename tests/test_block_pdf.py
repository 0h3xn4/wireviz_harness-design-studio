# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The block diagram as a PDF page for a review (roadmap R63): `blocks export --pdf [--paper]`,
`write_pdf`, `page_heading` and `hds.git_show.git_revision`. One landscape page, A3 by default,
a title line (project, file, Git revision, date) and the drawing painted with Pillow at 300 dpi."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import zlib
from datetime import date
from pathlib import Path

import pytest
from PIL import Image

from hds.block_outputs import (
    DEFAULT_PAPER,
    DRAWING_SUFFIXES,
    PAPERS,
    PDF_DPI,
    SEP,
    Text,
    drawing,
    page_heading,
    pdf,
    pdf_page,
    raster,
    write_drawing,
    write_pdf,
)
from hds.blocks import FILE_NAME, Diagram, load_blocks
from hds.cli import build_parser, main
from hds.git_show import git_revision

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "src" / "hds" / "examples"
DAY = date(2026, 12, 18)


def _example() -> Diagram:
    return load_blocks(EXAMPLES / FILE_NAME)


def _project(tmp_path: Path) -> Path:
    folder = tmp_path / "Sat-1"
    folder.mkdir()
    shutil.copy(EXAMPLES / FILE_NAME, folder / FILE_NAME)
    return folder


def _media_box(data: bytes) -> tuple[float, float]:
    found = re.search(rb"/MediaBox \[0 0 ([\d.]+) ([\d.]+)\]", data)
    assert found is not None
    return float(found[1]), float(found[2])


def _pixels(mm: float) -> int:
    return round(mm / 25.4 * PDF_DPI)


def test_the_page_is_a_landscape_sheet_at_300_dpi_a3_by_default() -> None:
    assert DEFAULT_PAPER == "A3"
    assert PAPERS == {"A3": (420.0, 297.0), "A4": (297.0, 210.0)}
    for paper, (w, h) in PAPERS.items():
        page, _ = pdf_page(_example(), paper=paper, heading="x")
        assert page.size == (_pixels(w), _pixels(h))
        pw, ph = _media_box(pdf(_example(), paper=paper, heading="x"))
        assert pw == pytest.approx(w / 25.4 * 72, abs=0.2)  # points: the printed size
        assert ph == pytest.approx(h / 25.4 * 72, abs=0.2)
    assert _media_box(pdf(_example())) == _media_box(pdf(_example(), paper="A3"))
    with pytest.raises(ValueError, match="A3, A4"):
        pdf(_example(), paper="Letter")


def test_the_pdf_is_well_formed_and_lossless() -> None:
    data = pdf(_example(), heading="Project P")
    assert data.startswith(b"%PDF-1.4\n") and data.rstrip().endswith(b"%%EOF")
    xref = int(data.rsplit(b"startxref\n", 1)[1].split()[0])
    # 7 objects, the font of the text layer (HF7-28) as 6 objects: Inter embedded (VAL2-04)
    assert data[xref:].startswith(b"xref\n0 13\n")
    entries = data[xref:].split(b"\n")[3:15]
    for n, entry in enumerate(entries, 1):  # each object starts where the table says
        assert len(entry) == 19  # 20 bytes with the line end
        at = int(entry[:10])
        assert data[at:].startswith(f"{n} 0 obj\n".encode())
    head, rest = data.split(b"/Filter /FlateDecode /Length ", 1)
    length = int(rest.split(b" ", 1)[0])
    stream = rest.split(b"stream\n", 1)[1][:length]
    page, _ = pdf_page(_example(), heading="Project P")
    assert zlib.decompress(stream) == page.tobytes()  # the very pixels: nothing is lost
    assert b"/Title <FEFF" in data and b"/Creator <FEFF" in data


def test_the_same_diagram_and_title_line_give_the_same_bytes() -> None:
    assert pdf(_example(), heading="a") == pdf(_example(), heading="a")
    assert pdf(_example(), heading="a") != pdf(_example(), heading="b")


def test_the_drawing_is_the_png_drawing_fitted_under_the_title_line() -> None:
    d = drawing(_example())
    page, text_mm = pdf_page(_example(), paper="A3", heading="Project P")
    margin = _pixels(10.0)
    gray = page.convert("L")
    # the title line is at the top left, inside the margin
    assert gray.crop((margin, margin, margin + 200, margin + 40)).getextrema()[0] < 200
    assert gray.crop((0, 0, page.width, margin - 2)).getextrema() == (255, 255)  # the margin
    # the drawing fills the width or the height of the room under the title line
    smallest = min(t.size for t in d.shapes if isinstance(t, Text))
    scale = text_mm / 25.4 * PDF_DPI / smallest
    room_w, room_h = page.width - 2 * margin, page.height - 2 * margin
    assert scale * d.width <= room_w + 1 and scale * d.height <= room_h
    assert scale * d.width >= room_w - 2 or scale * d.height >= room_h - 200
    inside = gray.crop((margin, margin + 100, page.width - margin, page.height - margin))
    assert inside.getextrema()[0] < 100  # the drawing is there
    _, small = pdf_page(_example(), paper="A4", heading="Project P")
    assert small < text_mm  # the smaller sheet prints smaller text


def test_a_small_diagram_is_not_blown_up_to_a_poster(tmp_path: Path) -> None:
    path = tmp_path / FILE_NAME
    path.write_text(
        "format: 1\nblocks:\n  A: {type: flight, models: [FM]}\n  B: {type: flight, models: [FM]}\n"
        "interfaces:\n- {id: IF-1, from: A, to: B, type: data}\n",
        encoding="utf-8",
    )
    _, text_mm = pdf_page(load_blocks(path), heading="x")
    assert text_mm <= 10.0 * 2 * 25.4 / 96 + 0.01  # at most twice the size on screen


def test_the_title_line_names_project_file_revision_and_date(tmp_path: Path) -> None:
    folder = _project(tmp_path)
    line = page_heading(folder, today=DAY, revision="1a2b3c4d5e")
    assert line == SEP.join(("Project Sat-1", FILE_NAME, "Git 1a2b3c4d5e", "2026-12-18"))
    line = page_heading(folder, "Power", today=DAY, revision=None)
    assert line == SEP.join(
        ("Project Sat-1", f"{FILE_NAME}, subsystem Power", "not in Git", "2026-12-18")
    )
    assert page_heading(folder, revision=None).endswith(date.today().isoformat())


def _git(folder: Path, *args: str) -> None:
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.invalid",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.invalid",
        "GIT_CONFIG_NOSYSTEM": "1",
    }
    subprocess.run(["git", "-C", str(folder), *args], check=True, capture_output=True, env=env)


@pytest.mark.skipif(shutil.which("git") is None, reason="Git is not installed")
def test_the_git_revision_of_the_file(tmp_path: Path) -> None:
    folder = _project(tmp_path)
    if git_revision(folder / FILE_NAME) is not None:
        pytest.skip("the temporary folder is inside a Git repository")
    _git(folder, "init", "-q")
    assert git_revision(folder / FILE_NAME) is None  # a repository without a commit
    _git(folder, "add", FILE_NAME)
    _git(folder, "commit", "-q", "-m", "diagram")
    rev = git_revision(folder / FILE_NAME)
    assert rev is not None and re.fullmatch(r"[0-9a-f]{10}", rev)
    assert f"Git {rev}" in page_heading(folder)
    with (folder / FILE_NAME).open("a", encoding="utf-8") as f:
        f.write("# changed\n")
    assert git_revision(folder / FILE_NAME) == f"{rev} + changes not committed"
    (folder / "other.txt").write_text("x", encoding="utf-8")  # another file does not count
    _git(folder, "checkout", "--", FILE_NAME)
    assert git_revision(folder / FILE_NAME) == rev


def test_without_git_there_is_no_revision(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    assert git_revision(tmp_path / FILE_NAME) is None
    assert "not in Git" in page_heading(tmp_path)


def test_write_drawing_chooses_pdf_by_suffix(tmp_path: Path) -> None:
    assert ".pdf" in DRAWING_SUFFIXES
    out = write_drawing(_example(), tmp_path / "d.pdf", paper="A4")
    assert out.read_bytes().startswith(b"%PDF")
    assert _media_box(out.read_bytes())[0] == pytest.approx(297 / 25.4 * 72, abs=0.2)
    page = write_pdf(_example(), tmp_path / "e.pdf", heading="Project P")
    assert page.paper == "A3" and page.text_mm > 0 and page.path.is_file()
    with pytest.raises(ValueError, match=r"\.svg, \.png or \.pdf"):
        write_drawing(_example(), tmp_path / "d.gif")


def test_blocks_export_pdf(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    folder = _project(tmp_path)
    out = tmp_path / "out"
    args = ["blocks", "export", str(folder), "-o", str(out)]
    assert main([*args, "--pdf"]) == 0
    assert sorted(p.name for p in out.iterdir()) == ["system.blocks.pdf"]
    said = capsys.readouterr().out
    assert "A3 landscape, smallest text" in said and " mm)" in said
    data = (out / "system.blocks.pdf").read_bytes()
    assert _media_box(data)[0] == pytest.approx(420 / 25.4 * 72, abs=0.2)
    title = SEP.join(("Project Sat-1", FILE_NAME))  # the project is DIR, not the output folder
    assert title.encode("utf-16-be").hex().upper().encode() in data
    assert main([*args, "--pdf", "--paper", "A4", "--subsystem", "Power", "--png"]) == 0
    assert (out / "system.blocks.Power.png").is_file()
    sub = (out / "system.blocks.Power.pdf").read_bytes()
    assert _media_box(sub)[0] == pytest.approx(297 / 25.4 * 72, abs=0.2)
    assert "A4 landscape" in capsys.readouterr().out
    assert main(args) == 0  # without options: SVG and PNG, as before
    assert (out / "system.blocks.svg").is_file()


def test_paper_without_pdf_is_wrong_use(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    folder = _project(tmp_path)
    assert main(["blocks", "export", str(folder), "--paper", "A4"]) == 2
    assert "--paper" in capsys.readouterr().err
    assert sorted(p.name for p in folder.iterdir()) == [FILE_NAME]  # nothing is written
    with pytest.raises(SystemExit):
        build_parser().parse_args(["blocks", "export", str(folder), "--pdf", "--paper", "A5"])


def test_the_paper_choices_of_the_command_are_the_sheets() -> None:
    parser = build_parser()
    args = parser.parse_args(["blocks", "export", ".", "--pdf", "--paper", "A4"])
    assert args.paper in PAPERS
    help_text = (ROOT / "docs" / "CLI.md").read_text(encoding="utf-8")
    assert "--pdf" in help_text and "--paper A3\\|A4" in help_text
    fmt = (ROOT / "docs" / "BLOCKS_FORMAT.md").read_text(encoding="utf-8")
    assert "## A PDF for a review" in fmt


def test_png_is_unchanged_by_the_shared_painting() -> None:
    """The PNG is `raster` at PNG_SCALE: the PDF shares the painting, not a second renderer."""
    import io

    from hds.block_outputs import png

    image = Image.open(io.BytesIO(png(_example())))
    assert image.tobytes() == raster(drawing(_example()), 2).tobytes()


def test_each_page_carries_the_disclaimer_line_under_the_drawing() -> None:
    """R-CREDIT-06: the short disclaimer of DISCLAIMER.md at the foot of every PDF page, in the
    text layer too (a reader finds and copies it)."""
    from hds import OUTPUT_NOTICE
    from hds.block_outputs import TEXT_LAYER

    page, _ = pdf_page(_example(), heading="Project P")
    texts = page.info[TEXT_LAYER]
    notice = [t for t in texts if t.text == OUTPUT_NOTICE]
    assert len(notice) == 1 and notice[0].baseline > page.height * 0.95  # in the bottom margin
    assert "no warranty" in OUTPUT_NOTICE and OUTPUT_NOTICE.isascii()
