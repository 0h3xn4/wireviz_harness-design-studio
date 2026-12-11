# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The numbers of the sidecar are range-checked (audit 2026-12, AUD-48, decision D20): finite only,
and 0 or more for depths and strip lengths. The error names the file, the line and the key."""

from __future__ import annotations

from pathlib import Path

import pytest

from hds import schema
from hds.meta import Meta, MetaError, load_meta


@pytest.mark.parametrize(
    ("text", "key"),
    [
        ("connectors:\n  J1: {depth_mm: -12.5}\n", "connectors.J1.depth_mm"),
        ('wires:\n  W1:\n    "1": {strip_a_mm: -1}\n', "wires.W1.1.strip_a_mm"),
        ('wires:\n  W1:\n    "1": {strip_b_mm: -0.5}\n', "wires.W1.1.strip_b_mm"),
    ],
)
def test_a_negative_depth_or_strip_length_is_refused(tmp_path: Path, text: str, key: str) -> None:
    path = tmp_path / "h.meta.yaml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(MetaError) as exc:
        load_meta(path)
    assert str(exc.value).startswith("h.meta.yaml, line ")
    assert f"{key}: give a number of 0 or more (a length in mm)." in str(exc.value)


@pytest.mark.parametrize("value", [".nan", ".inf", "-.inf"])
def test_nan_and_inf_are_refused_with_the_line(tmp_path: Path, value: str) -> None:
    path = tmp_path / "h.meta.yaml"
    path.write_text(f'pins:\n  J1:\n    "1": {{current_a: {value}}}\n', encoding="utf-8")
    with pytest.raises(MetaError) as exc:
        load_meta(path)
    assert str(exc.value) == (
        "h.meta.yaml, line 3, column 22: pins.J1.1.current_a: give a finite number, not .nan or "
        ".inf."
    )


def test_zero_and_a_signed_current_are_kept() -> None:
    m = Meta.from_dict(
        {
            "connectors": {"J1": {"depth_mm": 0}},
            "pins": {"J1": {"1": {"current_a": -1.5}}},
            "wires": {"W1": {"1": {"strip_a_mm": 0, "strip_b_mm": 4.5}}},
            "layout": {"J1": {"x": -10, "y": 2.5}},
        }
    )
    assert m.connector("J1").depth_mm == 0
    assert m.pin("J1", 1).current_a == -1.5  # the rules read the size of a current
    assert m.wire("W1", 1).strip_b_mm == 4.5


def test_the_layout_needs_finite_numbers() -> None:
    with pytest.raises(MetaError, match=r"layout\.J1\.x: give a finite number"):
        Meta.from_dict({"layout": {"J1": {"x": float("nan"), "y": 0}}})


def test_the_schema_has_the_minimum_of_a_length() -> None:
    record = schema.meta_schema()["properties"]["connectors"]["additionalProperties"]
    assert {"type": "number", "minimum": 0} in record["properties"]["depth_mm"]["anyOf"]
