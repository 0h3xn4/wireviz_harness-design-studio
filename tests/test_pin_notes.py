# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Notes: the sidecar pin key `notes` (strict text, in the JSON Schema and the diff) and the
WireViz `notes` of a connector (`HarnessDoc.set_connector_notes`), which upstream WireViz reads
and draws.

All values are EXAMPLE values for the tests, not a real design."""

from __future__ import annotations

import io
import shutil
from contextlib import redirect_stdout
from pathlib import Path

import pytest

from hds.adapter import view_of
from hds.diff import diff_views
from hds.meta import Meta, MetaError, PinMeta, dump_meta
from hds.schema import meta_schema
from hds.yaml_writer import DocError, HarnessDoc
from wireviz import wireviz


def doc_with_j1() -> HarnessDoc:
    doc = HarnessDoc()
    doc.add_connector("J1", "2")
    doc.add_connector("J2", "2")
    doc.add_wire(("J1", "1"), ("J2", "1"))
    return doc


def test_the_pin_key_notes_is_read_and_written() -> None:
    meta = Meta.from_dict({"pins": {"J1": {"1": {"notes": "Spare for EXAMPLE"}}}})
    assert meta.pin("J1", "1").notes == "Spare for EXAMPLE"
    assert "notes: Spare for EXAMPLE" in dump_meta(meta)
    with pytest.raises(MetaError, match=r"pins\.J1\.1\.notes: give a text"):
        Meta.from_dict({"pins": {"J1": {"1": {"notes": ["a"]}}}})


def test_the_schema_has_the_pin_key_notes_and_the_joint_mark() -> None:
    schema = meta_schema()
    text = str(schema)
    assert "'notes'" in text and "'joint'" in text


def test_the_diff_shows_a_change_of_pin_notes() -> None:
    doc = doc_with_j1()
    old = view_of(doc.data, Meta())
    meta = Meta()
    meta.pins["J1"] = {"1": PinMeta(notes="EXAMPLE")}
    result = diff_views(old, view_of(doc.data, meta), "a", "b")
    assert [(c.kind, c.id, c.change) for c in result.changes] == [("sidecar pin", "J1:1", "added")]


def test_connector_notes_are_wireviz_notes(tmp_path: Path) -> None:
    doc = doc_with_j1()
    copy = doc.copy()
    doc.set_connector_notes("J1", "  Fit the EXAMPLE backshell first.  ")
    assert doc.connectors["J1"]["notes"] == "Fit the EXAMPLE backshell first."
    assert "notes" not in copy.connectors["J1"]  # an undo copy keeps the old state
    path = tmp_path / "notes.yml"
    doc.save(path)
    with redirect_stdout(io.StringIO()):
        harness = wireviz.parse(path, return_types="harness")
    assert harness.connectors["J1"].notes == "Fit the EXAMPLE backshell first."  # type: ignore[union-attr]
    if shutil.which("dot"):
        with redirect_stdout(io.StringIO()):
            wireviz.parse(path, output_formats=("svg",), output_dir=tmp_path)
        assert "backshell" in (tmp_path / "notes.svg").read_text(encoding="utf-8")
    doc.set_connector_notes("J1", "")
    assert "notes" not in doc.connectors["J1"]
    doc.set_connector_notes("J1", None)
    with pytest.raises(DocError, match="no connector X9"):
        doc.set_connector_notes("X9", "a")
