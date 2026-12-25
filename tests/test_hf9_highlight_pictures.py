# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 9, batch P3: the pictures of a highlight of the block diagram (roadmap
R140) say what they show. The PDF title of a highlight that reads the harnesses names the harness
files that are not committed (HF9-05, D5); a subsystem picture counts what is on its page
(HF9-08); `--model` for a model that no link needs is refused (HF9-09); the name of the model is
in the text of not built yet (HF9-10); the texts say that Export picture… draws a highlight
(HF9-20); the legend of Changed since does not say "nothing is removed" beside a removal (HF9-21);
`--highlight changed:REV` makes the picture of Highlight > Changed since… (HF9-22); a lit link
inside a folded subsystem is named (HF9-23); Getting started gives code 2 for an empty text
(HF9-26). The flatsat example and invented EXAMPLE data only."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from hds import cli
from hds.block_highlight import (
    CHANGED,
    NOT_BUILT,
    Highlight,
    faint_of,
    highlight_name,
    highlight_slug,
    lit,
    parse_highlight,
    state_line,
)
from hds.block_outputs import FAINT_LEGEND, Text, drawing, page_heading
from hds.blocks import FILE_NAME, load_blocks
from hds.gui import strings as S

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
GUIDE = ROOT / "docs" / "GETTING_STARTED.md"

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="Git is not installed")


def git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=EXAMPLE", "-c", "user.email=example@example.invalid", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


@pytest.fixture
def in_git(flatsat: Path) -> Path:
    git(flatsat, "init", "-q")
    git(flatsat, "add", ".")
    git(flatsat, "commit", "-q", "-m", "baseline")
    git(flatsat, "tag", "v1")
    return flatsat


def _export(folder: Path, *args: str) -> int:
    return cli.main(["blocks", "export", str(folder), "-o", str(folder / "out"), *args])


def _headings(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The title lines that `blocks export --pdf` gives to the PDF writer."""
    import hds.block_outputs as outputs

    seen: list[str] = []
    real = outputs.write_pdf

    def spy(*args: Any, **kwargs: Any) -> Any:
        seen.append(kwargs["heading"])
        return real(*args, **kwargs)

    monkeypatch.setattr(outputs, "write_pdf", spy)
    return seen


# ---- HF9-05 (D5): the harnesses that are not committed are named in the PDF title -------------
@needs_git
def test_the_title_names_harness_changes_not_committed(in_git: Path) -> None:
    assert "changes not committed" not in page_heading(in_git, harnesses=True)
    (in_git / "W204.yml").unlink()  # a harness deleted and not committed
    (in_git / "W204.meta.yaml").unlink()
    plain = page_heading(in_git)
    assert "changes not committed" not in plain  # system.blocks.yaml is as committed
    assert "+ changes not committed" in page_heading(in_git, harnesses=True)


@needs_git
def test_a_not_built_pdf_names_harness_changes_not_committed(
    in_git: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    seen = _headings(monkeypatch)
    (in_git / "W204.meta.yaml").write_text(
        (in_git / "W204.meta.yaml").read_text(encoding="utf-8") + "# EXAMPLE edit\n", "utf-8"
    )
    assert _export(in_git, "--pdf", "--highlight", "not-built") == 0
    assert _export(in_git, "--pdf", "--highlight", "power") == 0
    assert "+ changes not committed" in seen[0]
    assert "changes not committed" not in seen[1]  # power does not read the harnesses
    capsys.readouterr()


# ---- HF9-08: a subsystem picture counts what is on its page ------------------------------------
def test_a_subsystem_picture_counts_its_page(
    flatsat: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _export(flatsat, "--svg", "--subsystem", "AOCS", "--highlight", "power") == 0
    said = capsys.readouterr().out
    line = "Highlight: power, 2 of 4 links on this page (8 of 16 in the diagram)"
    assert line in said
    text = (flatsat / "out" / "system.blocks.AOCS.highlight-power.svg").read_text("utf-8")
    assert line in text
    assert "8 of 16 links ·" not in text
    # the whole diagram counts the whole diagram, as before
    assert _export(flatsat, "--svg", "--highlight", "power") == 0
    assert "Highlight: power, 8 of 16 links\n" in capsys.readouterr().out


# ---- HF9-09: a model that no link needs is refused ---------------------------------------------
def test_not_built_for_a_model_no_link_needs_is_refused(
    flatsat: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = _export(flatsat, "--svg", "--highlight", "not-built", "--model", "FM")
    assert code == 2
    err = capsys.readouterr().err
    assert "FM" in err and "Flatsat" in err and "no link" in err
    assert not (flatsat / "out").exists()
    assert _export(flatsat, "--svg", "--highlight", "not-built", "--model", "Flatsat") == 0


# ---- HF9-10: not built yet names the model (every model without one) ---------------------------
def test_not_built_names_every_model_without_one() -> None:
    types = load_blocks(FLATSAT / FILE_NAME).types
    assert highlight_name(Highlight(NOT_BUILT), types) == "not built yet for every model"
    assert highlight_name(Highlight(NOT_BUILT), types, "FM") == "not built yet for FM"
    assert highlight_slug(Highlight(NOT_BUILT)) == "highlight-not-built"  # file names as before


# ---- HF9-20: the texts say that Export picture… draws a highlight ------------------------------
def test_the_texts_say_export_picture_draws_the_highlight() -> None:
    assert "not in exported pictures" not in S.BLK_HL_TIP
    assert "Export picture" in S.BLK_HL_TIP
    assert "marks nothing" not in S.BLK_ACTIONS["export_changes"][1]
    guide = GUIDE.read_text(encoding="utf-8")
    assert "never carries marks" not in guide


# ---- HF9-21: the legend of Changed since names a removal once ----------------------------------
def test_the_changed_since_legend_does_not_say_nothing_is_removed() -> None:
    d = load_blocks(FLATSAT / FILE_NAME)
    hl = Highlight(CHANGED, rev="v1")
    got = lit(d, hl, changed=frozenset({"block:OBC"}))
    what = highlight_name(hl, d.types)
    faint = faint_of(got, state_line(hl, what, got), what, hl)
    texts = [s.text for s in drawing(d, faint=faint).shapes if isinstance(s, Text)]
    row = next(t for t in texts if t.startswith("Highlight: changed since v1"))
    assert "nothing is removed" not in row
    assert "unchanged since v1" in row
    power = Highlight("types", ("power",))
    other = faint_of(lit(d, power), "Highlight: power", "power", power)
    assert other.legend == FAINT_LEGEND  # the other highlights as before


@needs_git
def test_changed_since_on_the_command_line(
    in_git: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    text = (in_git / FILE_NAME).read_text(encoding="utf-8")
    edited = text.replace("name: RS422 wheel data,", "name: RS422 wheel data A,")
    assert edited != text
    (in_git / FILE_NAME).write_text(edited, encoding="utf-8")
    types = load_blocks(in_git / FILE_NAME).types
    assert parse_highlight("changed:v1", types) == Highlight(CHANGED, rev="v1")
    assert _export(in_git, "--svg", "--highlight", "changed:v1") == 0
    said = capsys.readouterr().out
    assert "Highlight: changed since v1, 0 blocks and 1 link outlined" in said
    svg = (in_git / "out" / "system.blocks.highlight-changed-since-v1.svg").read_text("utf-8")
    assert "Outlined: added or changed since v1" in svg  # the marks, as the System tab
    assert "unchanged since v1" in svg and "nothing is removed" not in svg
    # it marks the changes itself: --mark-changes beside it is wrong use
    assert _export(in_git, "--svg", "--highlight", "changed:v1", "--mark-changes", "v1") == 2
    assert _export(in_git, "--svg", "--highlight", "changed:nope") == 1
    err = capsys.readouterr().err
    assert "Nothing was written" in err and "links not built yet" not in err


# ---- HF9-23: a lit link inside a folded subsystem is named -------------------------------------
def test_a_lit_link_inside_a_folded_subsystem_is_named(
    flatsat: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _export(flatsat, "--svg", "--highlight", "req:REQ-FS-031") == 0
    said = capsys.readouterr().out
    assert "1 inside folded AOCS" in said
    text = (flatsat / "out" / "system.blocks.highlight-req-REQ-FS-031.svg").read_text("utf-8")
    assert "1 inside folded AOCS" in text
    # unfolded on its subsystem picture: drawn there, nothing to name
    assert _export(flatsat, "--svg", "--subsystem", "AOCS", "--highlight", "req:REQ-FS-031") == 0
    assert "inside folded" not in capsys.readouterr().out


# ---- HF9-26: Getting started gives code 2 for an empty text ------------------------------------
def test_getting_started_gives_code_2_for_an_empty_text(
    flatsat: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = cli.main(["changes", str(flatsat / "W201.yml"), "--add", "--text", ""])
    assert code == 2
    capsys.readouterr()
    guide = GUIDE.read_text(encoding="utf-8")
    assert "an empty text and a wrong day" not in guide
    assert "An empty text is wrong use too, code `2`" in guide
