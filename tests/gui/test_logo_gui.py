# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The logo of a harness in the Inspector (G7 of the example coverage: each element of an
example is made in the Workbench). "Logo…" puts the picture in front of the company text of the
WireViz `metadata.company`, one undo step; a save copies it into `logo/` next to the harness;
"No logo" takes it away and keeps the text. A generated grey picture only: no real logo."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

import pytest
import yaml

from hds.adapter import company_text, logo_paths
from hds.gui import metadata
from hds.gui.commands import DocStore
from hds.gui.inspector import Inspector
from hds.yaml_writer import DocError


def grey_png(path: Path) -> Path:
    """A 2 x 2 grey PNG picture."""
    raw = b"".join(b"\x00" + b"\x80\x80\x80" * 2 for _ in range(2))

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    head = struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0)
    data = chunk(b"IHDR", head) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + data)
    return path


def test_the_logo_goes_in_front_of_the_company_and_is_copied_at_a_save(
    store: DocStore, tmp_path: Path
) -> None:
    ins = Inspector(store)
    store.apply("set-up", lambda d: d.add_connector("J1", "1-2"))
    store.select([])  # the harness
    assert ins.set_value("company", "EXAMPLE Space")
    picture = grey_png(tmp_path / "team-logo.png")
    ins.ask_logo_file = lambda: picture  # type: ignore[method-assign]
    count = store.undo_stack.count()
    assert ins.choose_logo()
    assert store.undo_stack.count() == count + 1
    data = yaml.safe_load(store.doc.to_yaml())
    assert data["metadata"]["company"].startswith('<img src="logo/team-logo.png"')
    assert company_text(data["metadata"]["company"]) == "EXAMPLE Space"
    assert logo_paths(data) == {"logo/team-logo.png"}
    assert ins.no_logo_button is not None and ins.no_logo_button.isEnabled()
    out = tmp_path / "work" / "W1.yml"
    out.parent.mkdir()
    store.doc.save(out)
    assert (out.parent / "logo" / "team-logo.png").read_bytes() == picture.read_bytes()
    assert ins.set_logo(None)
    assert yaml.safe_load(store.doc.to_yaml())["metadata"]["company"] == "EXAMPLE Space"
    store.undo_stack.undo()
    assert metadata.logo_of(store.doc) == "logo/team-logo.png"


def test_a_file_that_is_no_picture_is_refused(store: DocStore, tmp_path: Path) -> None:
    text = tmp_path / "logo.txt"
    text.write_text("x", encoding="utf-8")
    with pytest.raises(DocError):
        metadata.set_logo(store.doc, text)
