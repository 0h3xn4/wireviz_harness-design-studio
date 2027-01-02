# SPDX-FileCopyrightText: 2027 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A save that adds a text Graphviz cannot draw is refused for every writer (VAL2-01, the rest
after the Workbench, `rename-signal` and `wires --import`): `HarnessDoc.save` refuses a text
with `&`, `<` or `>` as markup that the file did not hold when it was read. A text the file held
already (written by hand) still saves, and a drawable text (`&amp;`, a link) is no problem."""

from __future__ import annotations

from pathlib import Path

import pytest

from hds.cli import main
from hds.yaml_writer import DocError, HarnessDoc

CLEAN = "connectors:\n  J1:\n    type: D-sub\n    pins: [1, 2]\n"
HELD = (
    "connectors:\n  X1:\n    type: D-sub\n    manufacturer: Smith & Sons\n    pins: [1, 2]\n"
    "cables:\n  W1:\n    wirecount: 1\n    length: 1\n"
    "connections:\n  - - X1: [1]\n    - W1: [1]\n    - X1: [2]\n"
)


def _write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


def test_the_document_refuses_a_new_note_with_an_ampersand(tmp_path: Path) -> None:
    """Step 37 of the W-03 document run: the note was saved and WireViz could not draw it."""
    yml = _write(tmp_path / "h.yml", CLEAN)
    doc = HarnessDoc.load(yml)
    doc.set_connector_notes("J1", "A & B")
    with pytest.raises(DocError, match="“&”.*write “and” for “&”.*Nothing was written"):
        doc.save(yml)
    assert yml.read_text(encoding="utf-8") == CLEAN
    doc.set_connector_notes("J1", "A &amp; B, <b>bold</b>")  # drawable: saved
    doc.save(yml)
    assert "A &amp; B" in yml.read_text(encoding="utf-8")


def test_a_new_document_refuses_one_too(tmp_path: Path) -> None:
    doc = HarnessDoc.from_yaml(CLEAN)
    doc.set_connector_notes("J1", "keep > 5 mm")
    with pytest.raises(DocError, match="“>”"):
        doc.save(tmp_path / "new.yml")
    assert not (tmp_path / "new.yml").exists()


def test_a_text_the_file_held_still_saves_also_under_a_new_name(tmp_path: Path) -> None:
    yml = _write(tmp_path / "h.yml", HELD)
    doc = HarnessDoc.load(yml)
    doc.set_connector_notes("X1", "checked")
    doc.save(yml)
    doc.copy().save(tmp_path / "copy.yml")  # Save As
    text = (tmp_path / "copy.yml").read_text(encoding="utf-8")
    assert "Smith & Sons" in text and "checked" in text


def test_library_add_refuses_a_library_part_that_cannot_be_drawn(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    lib = tmp_path / "lib"
    lib.mkdir()
    # a library entry written by hand, as `library save` wrote it before this check
    _write(lib / "X1.yml", HELD.split("cables:")[0])
    yml = _write(tmp_path / "h.yml", CLEAN)
    assert main(["library", "add", "--dir", str(lib), "X1", str(yml)]) == 1
    err = capsys.readouterr()
    assert "Smith & Sons" in err.err and "Nothing was written" in err.err
    assert "added" not in err.out  # no "added" line before the refusal
    assert yml.read_text(encoding="utf-8") == CLEAN
    assert not (tmp_path / "h.meta.yaml").exists()


def test_library_save_refuses_an_entry_that_cannot_be_drawn(tmp_path: Path) -> None:
    yml = _write(tmp_path / "h.yml", HELD)
    assert main(["library", "save", "--dir", str(tmp_path / "lib"), str(yml), "X1"]) == 1
    assert not (tmp_path / "lib" / "X1.yml").exists()
    assert yml.read_text(encoding="utf-8") == HELD


def test_library_add_device_refuses_a_device_that_cannot_be_drawn(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from hds.library import import_device

    lib = tmp_path / "lib"
    import_device(Path(__file__).parent / "fixtures" / "devices" / "obc_example.csv", lib, "OBC")
    entry = lib / "OBC.yml"  # a device entry edited by hand
    entry.write_text(
        entry.read_text(encoding="utf-8").replace("Board-to-board", "Board & board"),
        encoding="utf-8",
    )
    yml = _write(tmp_path / "h.yml", CLEAN)
    assert main(["library", "add-device", "--dir", str(lib), str(yml), "OBC", "--all"]) == 1
    err = capsys.readouterr()
    assert "Board & board" in err.err and "Nothing was written" in err.err
    assert "added" not in err.out
    assert yml.read_text(encoding="utf-8") == CLEAN
