# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Add several parts of one kind at once: `hds.library.add_entries` adds a library connector 1
to 50 times, each with the next free name and its sidecar data, all or nothing.

All values are EXAMPLE values for the tests, not a real design."""

from __future__ import annotations

import io
from contextlib import redirect_stdout
from pathlib import Path

import pytest

from hds.library import LibraryEntry, LibraryError, add_entries, load_library
from hds.meta import PinMeta
from hds.yaml_writer import DocError, HarnessDoc
from wireviz import wireviz

EXAMPLE_LIBRARY = Path(__file__).parent / "fixtures" / "library"


def test_four_parts_at_once(tmp_path: Path) -> None:
    doc = HarnessDoc()
    doc.add_connector("J1", "1")
    entry = load_library(EXAMPLE_LIBRARY).find("dsub9_female")
    names = add_entries(doc, entry, 4)
    assert names == ["J2", "J3", "J4", "J5"]
    assert all(doc.connectors[n] == entry.attrs for n in names)
    assert all(doc.meta.pin(n, "1").function == "Power out (EXAMPLE)" for n in names)
    path = tmp_path / "parts.yml"
    doc.save(path)
    doc.add_wire(("J2", "1"), ("J5", "1"))
    doc.save(path)
    with redirect_stdout(io.StringIO()):
        harness = wireviz.parse(path, return_types="harness")
    assert {"J2", "J5"} <= set(harness.connectors)  # type: ignore[union-attr]


@pytest.mark.parametrize("count", [0, -1, 51, True, 2.0])
def test_the_count_is_1_to_50(count: object) -> None:
    doc = HarnessDoc()
    entry = load_library(EXAMPLE_LIBRARY).find("dsub9_female")
    with pytest.raises(LibraryError, match="1 to 50"):
        add_entries(doc, entry, count)  # type: ignore[arg-type]
    assert doc.connectors == {}
    assert add_entries(doc, entry, 50)[-1] == "J50"


def test_a_bad_entry_adds_nothing() -> None:
    doc = HarnessDoc()
    entry = LibraryEntry(
        "bad", Path("bad.yml"), "J", {"pins": [1]}, ("1",), {}, pin_meta={"9": PinMeta(level="5V")}
    )
    before = doc.to_yaml(), doc.to_meta()
    with pytest.raises(DocError, match="pin 9"):
        add_entries(doc, entry, 3)
    assert (doc.to_yaml(), doc.to_meta()) == before
