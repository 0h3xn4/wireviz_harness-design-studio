# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The pictures of the parts (WireViz `image.src`) are found from the folder of the harness and
of the library, also when the working folder is another one: `HarnessDoc.base` (the folder of
the file) and `HarnessDoc.pictures` (a picture from a library folder until a save copies it next
to the harness). Upstream WireViz renders each file that is written. The pictures are made here
(one pixel, EXAMPLE); no picture file is committed."""

from __future__ import annotations

import io
import struct
import zlib
from contextlib import redirect_stdout
from pathlib import Path

import pytest
import yaml

from hds.adapter import HarnessError, view_of
from hds.cli import main
from hds.clipboard import copy_items, paste_items
from hds.library import (
    add_cable,
    add_device,
    add_entries,
    add_entry,
    find_device,
    load_library,
    save_cable,
    save_entry,
)
from hds.tool_import import ToolHarnessDoc
from hds.yaml_writer import DocError, HarnessDoc
from wireviz import wireviz


def png(rgb: bytes = b"\x00\xff\x00") -> bytes:
    """A PNG picture of one pixel (EXAMPLE)."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(kind + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)

    head = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", head)
        + chunk(b"IDAT", zlib.compress(b"\x00" + rgb))
        + chunk(b"IEND", b"")
    )


HARNESS = """\
connectors:
  J1:
    pins: [1, 2]
    image:
      src: pics/J1.png
  J2:
    pins: [1, 2]
cables:
  W1:
    wirecount: 1
connections:
  - - J1: [1]
    - W1: [1]
    - J2: [1]
"""

PART = """\
connectors:
  EX_D2:
    type: EXAMPLE plug
    pins: [1, 2]
    image:
      src: parts/EX_D2.png
connections:
  - - EX_D2
"""

CABLE = """\
cables:
  W1:
    type: EXAMPLE cable
    wirecount: 2
    image:
      src: parts/EX_CABLE.png
connections:
  - - W1: [1]
  - - W1: [2]
"""


@pytest.fixture
def harness(tmp_path: Path) -> Path:
    """A harness with a picture in its folder."""
    folder = tmp_path / "harness"
    (folder / "pics").mkdir(parents=True)
    (folder / "pics" / "J1.png").write_bytes(png())
    yml = folder / "EXAMPLE.yml"
    yml.write_text(HARNESS, encoding="utf-8")
    return yml


@pytest.fixture
def library(tmp_path: Path) -> Path:
    """A library folder (not the folder of the harness) with a part and a cable with pictures."""
    folder = tmp_path / "library"
    (folder / "parts").mkdir(parents=True)
    (folder / "parts" / "EX_D2.png").write_bytes(png(b"\x00\x00\xff"))
    (folder / "parts" / "EX_CABLE.png").write_bytes(png(b"\xff\xff\x00"))
    (folder / "EX_D2.yml").write_text(PART, encoding="utf-8")
    (folder / "EX_CABLE.yml").write_text(CABLE, encoding="utf-8")
    return folder


@pytest.fixture
def elsewhere(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The working folder holds no picture."""
    folder = tmp_path / "work"
    folder.mkdir()
    monkeypatch.chdir(folder)
    return folder


def renders(yml: Path) -> None:
    """Upstream WireViz reads the file and draws it with its pictures."""
    out = yml.parent / "render"
    wireviz.parse(yml, output_formats=("svg",), output_dir=out)
    assert (out / f"{yml.stem}.svg").is_file()


def src_of(yml: Path, section: str, name: str) -> str:
    data = yaml.safe_load(yml.read_text(encoding="utf-8"))
    return str(data[section][name]["image"]["src"])


def test_check_finds_the_picture_in_the_folder_of_the_file(harness: Path, elsewhere: Path) -> None:
    doc = HarnessDoc.load(harness)
    assert doc.base == harness.parent
    doc.check()
    doc.set_connector("J2", type="EXAMPLE")  # an edit and a check, as the Workbench does
    doc.check()
    assert doc.split_wire("W1", 1)  # an edit that checks the document inside
    assert HarnessDoc.from_yaml(HARNESS, base=harness.parent).picture_file("pics/J1.png")
    with pytest.raises(HarnessError, match="J1.png was not found"):
        HarnessDoc.from_yaml(HARNESS)  # no folder: WireViz cannot find the picture


def test_save_in_the_same_folder_copies_nothing(harness: Path, elsewhere: Path) -> None:
    doc = HarnessDoc.load(harness)
    doc.save(harness)
    assert doc.copied == []
    renders(harness)


def test_save_to_another_folder_copies_the_pictures(
    harness: Path, tmp_path: Path, elsewhere: Path
) -> None:
    doc = HarnessDoc.load(harness)
    out = tmp_path / "copy" / "EXAMPLE.yml"
    out.parent.mkdir()
    doc.save(out)
    picture = out.parent / "pics" / "J1.png"
    assert doc.copied == [picture] and picture.read_bytes() == png()
    assert doc.base == out.parent
    assert src_of(out, "connectors", "J1") == "pics/J1.png"  # the .yml does not change
    renders(out)
    doc.save(out)  # again: the picture is there now
    assert doc.copied == []


def test_save_refuses_a_different_picture_and_writes_nothing(
    harness: Path, tmp_path: Path, elsewhere: Path
) -> None:
    doc = HarnessDoc.load(harness)
    out = tmp_path / "copy" / "EXAMPLE.yml"
    (out.parent / "pics").mkdir(parents=True)
    (out.parent / "pics" / "J1.png").write_bytes(png(b"\xff\x00\x00"))
    with pytest.raises(DocError, match="is a different picture"):
        doc.save(out)
    assert not out.exists()
    assert doc.base == harness.parent


def test_save_never_writes_out_of_the_folder(tmp_path: Path, elsewhere: Path) -> None:
    (tmp_path / "shared").mkdir()
    (tmp_path / "shared" / "J1.png").write_bytes(png())
    folder = tmp_path / "a" / "harness"
    folder.mkdir(parents=True)
    yml = folder / "EXAMPLE.yml"
    yml.write_text(HARNESS.replace("pics/J1.png", "../../shared/J1.png"), encoding="utf-8")
    doc = HarnessDoc.load(yml)
    same_depth = tmp_path / "b" / "harness" / "EXAMPLE.yml"
    same_depth.parent.mkdir(parents=True)
    doc.save(same_depth)  # ../../shared from there is the same picture: nothing to copy
    assert doc.copied == []
    renders(same_depth)
    with pytest.raises(DocError, match="out of the folder"):
        doc.save(tmp_path / "EXAMPLE.yml")  # ../../shared from there is not that picture
    assert not (tmp_path / "EXAMPLE.yml").exists()


def test_a_library_entry_brings_its_picture(
    harness: Path, library: Path, tmp_path: Path, elsewhere: Path
) -> None:
    doc = HarnessDoc.load(harness)
    lib = load_library(library)
    assert not lib.problems
    cid = add_entry(doc, lib.find("EX_D2"))
    assert doc.pictures == {"parts/EX_D2.png": library / "parts" / "EX_D2.png"}
    doc.check()
    doc.save(harness)
    picture = harness.parent / "parts" / "EX_D2.png"
    assert doc.copied == [picture] and picture.read_bytes() == png(b"\x00\x00\xff")
    assert doc.pictures == {}
    assert src_of(harness, "connectors", cid) == "parts/EX_D2.png"
    renders(harness)


def test_a_new_harness_without_a_folder_takes_library_pictures(
    library: Path, tmp_path: Path, elsewhere: Path
) -> None:
    doc = HarnessDoc()
    names = add_entries(doc, load_library(library).find("EX_D2"), 3)
    assert names == ["EX_D1", "EX_D2", "EX_D3"]
    doc.check()
    out = tmp_path / "new" / "EXAMPLE.yml"
    out.parent.mkdir()
    doc.save(out)
    assert (out.parent / "parts" / "EX_D2.png").is_file()
    renders(out)


def test_a_library_cable_brings_its_picture(harness: Path, library: Path, elsewhere: Path) -> None:
    doc = HarnessDoc.load(harness)
    cable = add_cable(doc, load_library(library).find_cable("EX_CABLE"))
    doc.add_wire(("J1", "2"), ("J2", "2"), cable=cable)
    doc.save(harness)
    assert (harness.parent / "parts" / "EX_CABLE.png").read_bytes() == png(b"\xff\xff\x00")
    assert src_of(harness, "cables", cable) == "parts/EX_CABLE.png"
    renders(harness)


def test_a_different_picture_of_the_same_path_is_refused(
    harness: Path, library: Path, elsewhere: Path
) -> None:
    (harness.parent / "parts").mkdir()
    (harness.parent / "parts" / "EX_D2.png").write_bytes(png(b"\xff\x00\x00"))
    doc = HarnessDoc.load(harness)
    before = doc.to_yaml()
    with pytest.raises(DocError, match="another picture parts/EX_D2.png"):
        add_entry(doc, load_library(library).find("EX_D2"))
    assert doc.to_yaml() == before and doc.pictures == {}
    (harness.parent / "parts" / "EX_D2.png").write_bytes(png(b"\x00\x00\xff"))  # the same
    add_entry(doc, load_library(library).find("EX_D2"))
    assert doc.pictures == {}  # the folder of the harness has it


def test_save_entry_and_cable_copy_the_pictures_into_the_library(
    harness: Path, library: Path, tmp_path: Path, elsewhere: Path
) -> None:
    doc = HarnessDoc.load(harness)
    add_cable(doc, load_library(library).find_cable("EX_CABLE"), "W9")
    target = tmp_path / "team_library"
    save_entry(doc, "J1", target, "EX_J1")
    save_cable(doc, "W9", target, "EX_W9")
    assert (target / "pics" / "J1.png").read_bytes() == png()
    assert (target / "parts" / "EX_CABLE.png").is_file()
    renders(target / "EX_J1.yml")
    renders(target / "EX_W9.yml")
    other = HarnessDoc()
    add_entry(other, load_library(target).find("EX_J1"))
    other.check()


def test_a_device_brings_its_pictures_and_the_rules_read_them(
    harness: Path, library: Path, elsewhere: Path
) -> None:
    doc = HarnessDoc.load(harness)
    names = add_device(doc, find_device(load_library(library), "EX_D2"))
    assert names == ["EX_D2_EX_D2"] and "parts/EX_D2.png" in doc.pictures
    view = view_of(doc.wireviz_data(), doc.meta)  # as the Check window of the Workbench
    assert "EX_D2_EX_D2" in view.yaml_data["connectors"]
    assert doc.data["connectors"]["EX_D2_EX_D2"]["image"]["src"] == "parts/EX_D2.png"
    doc.save(harness)
    renders(harness)


def test_copy_and_paste_keep_the_pictures(harness: Path, elsewhere: Path) -> None:
    doc = HarnessDoc.load(harness)
    names = paste_items(doc, copy_items(doc, ["J1"]))
    assert names == ["J3"] and doc.connectors["J3"]["image"]["src"] == "pics/J1.png"
    doc.check()


def test_tool_harness_doc_is_a_harness_doc_with_pictures(
    library: Path, tmp_path: Path, elsewhere: Path
) -> None:
    doc = ToolHarnessDoc(
        {"connectors": {"X1": {"pins": [1], "image": {"src": "parts/EX_D2.png"}}}},
        pictures={"parts/EX_D2.png": library / "parts" / "EX_D2.png"},
    )
    doc.check()
    out = tmp_path / "tool" / "EXAMPLE.yml"
    out.parent.mkdir()
    doc.save(out)
    assert doc.copied == [out.parent / "parts" / "EX_D2.png"]
    assert doc.copy().picture_file("parts/EX_D2.png") == out.parent / "parts" / "EX_D2.png"


def run(args: list[str]) -> tuple[int, str]:
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = main(args)
    return code, buf.getvalue()


def test_cli_library_add_with_a_picture_from_another_working_folder(
    harness: Path, library: Path, elsewhere: Path
) -> None:
    code, text = run(["library", "add", "EX_D2", str(harness), "--dir", str(library)])
    assert code == 0, text
    picture = harness.parent / "parts" / "EX_D2.png"
    assert f"wrote {picture}" in text and picture.is_file()
    code, text = run(["library", "add", "EX_CABLE", str(harness), "--dir", str(library)])
    assert code == 0, text
    renders(harness)
    code, text = run(["drc", str(harness)])
    assert code in (0, 1), text
