# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The Workbench finds the pictures of the parts from the folder of the harness and of the
library, also when the working folder is another one: open, add a library part, preview,
Save as. The pictures are made by the tests (one pixel, EXAMPLE)."""

from __future__ import annotations

import shutil
import struct
import zlib
from pathlib import Path
from typing import Any

import pytest

from hds.gui.commands import DocStore
from hds.gui.preview_pane import PreviewPane
from hds.library import add_entry, load_library
from wireviz import wireviz


def _png() -> bytes:
    """A PNG picture of one pixel (EXAMPLE)."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(kind + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)

    head = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    idat = zlib.compress(b"\x00\x00\xff\x00")
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


PNG = _png()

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
    pins: [1, 2]
    image:
      src: parts/EX_D2.png
connections:
  - - EX_D2
"""


@pytest.fixture
def files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """A harness and a library in two folders, and a working folder with no picture."""
    (tmp_path / "harness" / "pics").mkdir(parents=True)
    (tmp_path / "harness" / "pics" / "J1.png").write_bytes(PNG)
    yml = tmp_path / "harness" / "EXAMPLE.yml"
    yml.write_text(HARNESS, encoding="utf-8")
    (tmp_path / "library" / "parts").mkdir(parents=True)
    (tmp_path / "library" / "parts" / "EX_D2.png").write_bytes(PNG)
    (tmp_path / "library" / "EX_D2.yml").write_text(PART, encoding="utf-8")
    (tmp_path / "work").mkdir()
    monkeypatch.chdir(tmp_path / "work")
    return yml, tmp_path / "library"


def test_open_add_a_library_part_and_save_as(
    store: DocStore, files: tuple[Path, Path], tmp_path: Path
) -> None:
    yml, library = files
    store.open(yml)
    entry = load_library(library).find("EX_D2")
    cid = store.apply("Add", lambda doc: add_entry(doc, entry))
    assert cid == "EX_D1"
    store.save()
    assert (yml.parent / "parts" / "EX_D2.png").is_file()
    out = tmp_path / "copy" / "EXAMPLE.yml"
    out.parent.mkdir()
    store.save(out)
    assert (out.parent / "pics" / "J1.png").is_file()
    assert (out.parent / "parts" / "EX_D2.png").is_file()
    store.undo_stack.undo()
    store.save(out)
    wireviz.parse(out, output_formats=("svg",), output_dir=tmp_path / "render")
    assert (tmp_path / "render" / "EXAMPLE.svg").is_file()


@pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is not installed")
def test_the_preview_shows_a_library_picture_before_the_save(
    qtbot: Any, store: DocStore, files: tuple[Path, Path]
) -> None:
    _yml, library = files
    entry = load_library(library).find("EX_D2")
    store.apply("Add", lambda doc: add_entry(doc, entry))  # a new document: no folder yet
    store.apply("Wire", lambda doc: doc.add_wire(("EX_D1", "1"), None))  # WireViz draws it
    pane = PreviewPane(store)
    qtbot.addWidget(pane)
    pane.show()
    with qtbot.waitSignal(pane.rendered, timeout=20000):
        pane.refresh()
    assert "<image" in pane.last_svg and "data:image/png;base64" in pane.last_svg
