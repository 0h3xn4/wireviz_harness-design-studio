# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 6, batch K5.

HF6-06: a harness that builds a link without a wire for some lines of its interface type
(`link-line-missing`) is not *done*: its state is `lines-missing`, it counts as open and "with a
problem" (decision D6), and the trace matrix marks *Built by* "(lines missing: …)".

HF6-21: `blocks export -o diagram.pdf` (a file name, not a folder) is refused with the options
that write a PDF, exit 2, and nothing is written. EXAMPLE data only."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from hds.block_outputs import PROBLEM
from hds.block_verify import LINES_MISSING, link_status, verify
from hds.blocks import FILE_NAME, load_blocks
from hds.cli import main
from hds.connection_list import load_views
from hds.trace import read_trace

FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"
RS422 = ["TX+", "TX-", "RX+", "RX-", "GND"]


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    out = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, out)
    return out


def _set_lines(folder: Path, key: str, lines: list[str]) -> None:
    path = folder / "config" / "types.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["interface_types"].setdefault(key, {})["lines"] = lines
    path.write_text(json.dumps(data), encoding="utf-8")


def _verify(folder: Path):  # type: ignore[no-untyped-def]
    return verify(load_blocks(folder / FILE_NAME), load_views(folder))


# ---- HF6-06 -------------------------------------------------------------------------------------
def test_a_link_without_some_lines_is_not_done(flatsat: Path) -> None:
    """Fails before the fix: IF-8 and IF-9 counted as done with SYNC missing."""
    before = _verify(flatsat)
    _set_lines(flatsat, "data", [*RS422, "SYNC"])
    result = _verify(flatsat)
    p = result.planned_of("IF-8")
    assert p is not None
    [state] = p.states
    assert state.state == LINES_MISSING
    assert state.lines_missing == ("SYNC",) and state.missing == (("W105.yml", ("SYNC",)),)
    assert state.text() == "Flatsat: W105.yml (lines missing: SYNC)"
    done0, open0 = before.counts()
    done, opened = result.counts()
    assert (done, opened) == (done0 - 2, open0 + 2)  # IF-8 and IF-9
    assert result.problems() == before.problems() + 2
    assert result.started() == before.started()


def test_the_summary_and_the_json_say_so(flatsat: Path) -> None:
    _set_lines(flatsat, "data", [*RS422, "SYNC"])
    result = _verify(flatsat)
    text = result.text()
    line = "IF-8  OBC - TRX: RS422 TM/TC (data): Flatsat: W105.yml (OBC J3 - TRX J2)"
    assert f"{line} (lines missing: SYNC)" in text
    assert "2 of them with a problem" in text.splitlines()[-1]
    data = json.loads(result.json())
    model = next(i for i in data["interfaces"] if i["id"] == "IF-8")["models"][0]
    assert model["state"] == "lines-missing" and model["missing"] == ["SYNC"]
    done_model = next(i for i in data["interfaces"] if i["id"] == "IF-1")["models"][0]
    assert "missing" not in done_model  # the other states keep their keys


def test_the_drawing_shows_the_link_as_a_problem(flatsat: Path) -> None:
    _set_lines(flatsat, "data", [*RS422, "SYNC"])
    status = link_status(_verify(flatsat))
    assert status["IF-8"].state == PROBLEM
    assert status["IF-8"].text == "W105 (lines missing: SYNC)"
    assert status["IF-1"].state != PROBLEM


def test_the_trace_matrix_marks_built_by(flatsat: Path) -> None:
    """Fails before the fix: *Built by* read "W105 Flatsat" as if the link were complete."""
    _set_lines(flatsat, "data", [*RS422, "SYNC"])
    rows = [r for r in read_trace(flatsat).rows if r.item.startswith("interface IF-8 ")]
    assert rows and rows[0].built_text() == "W105 Flatsat (lines missing: SYNC)"
    data = rows[0].data()["built_by"][0]
    assert data["state"] == "lines-missing" and data["missing"] == ["SYNC"]
    other = [r for r in read_trace(flatsat).rows if r.item.startswith("interface IF-1 ")]
    assert "missing" not in other[0].built_text()


def test_blocks_verify_counts_it_with_a_problem(
    flatsat: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _set_lines(flatsat, "data", [*RS422, "SYNC"])
    assert main(["blocks", "verify", str(flatsat), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    states = {i["id"]: i["models"][0]["state"] for i in data["interfaces"]}
    assert states["IF-8"] == states["IF-9"] == "lines-missing"
    assert data["problems"] >= 2


# ---- HF6-21 -------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", ["diagram.pdf", "diagram.svg", "out.PNG"])
def test_export_to_a_file_name_is_refused_with_a_hint(
    flatsat: Path, name: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """Fails before the fix: a folder named like the file was made, with SVG and PNG in it."""
    before = sorted(p.name for p in flatsat.iterdir())
    assert main(["blocks", "export", str(flatsat), "-o", str(flatsat / name)]) == 2
    err = capsys.readouterr().err
    kind = Path(name).suffix[1:].lower()
    assert "-o is the output folder, not a file name" in err
    assert f"--{kind} -o FOLDER" in err and "Nothing was written." in err
    assert sorted(p.name for p in flatsat.iterdir()) == before


def test_an_existing_folder_with_such_a_name_is_still_written(flatsat: Path) -> None:
    out = flatsat / "review.pdf"
    out.mkdir()
    assert main(["blocks", "export", str(flatsat), "--svg", "-o", str(out)]) == 0
    assert (out / "system.blocks.svg").is_file()
