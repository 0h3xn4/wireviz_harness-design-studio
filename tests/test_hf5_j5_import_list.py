# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""HF5 batch J5: Import list reads numbers as the field editor does, so `1.200 W` is refused
with both readings (HF5-07, the HF4-14 rule), and a swap of From and To of a link is named as a
change of direction that the link sums follow, not as a harness that no longer matches (HF5-31).

All values are EXAMPLE data (the flatsat example), not a real design."""

from __future__ import annotations

import csv
import io
import shutil
from pathlib import Path

import pytest

from hds.block_import import import_list as _import_list
from hds.block_outputs import write_list
from hds.block_verify import built_by
from hds.blocks import Diagram, find_blocks, project_types
from hds.connection_list import load_views
from hds.example_copy import EXAMPLES
from hds.field_numbers import AmbiguousNumber, read_number

FLATSAT = EXAMPLES / "flatsat"


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    root = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, root)
    return root


def import_list(d: Diagram, path: Path, folder: Path):  # type: ignore[no-untyped-def]
    views = load_views(folder)
    return _import_list(d, path, folder, False, lambda b, ids: built_by(b, views, ids))


def _diagram(folder: Path) -> Diagram:
    d = find_blocks(folder, project_types(folder / "config"))
    assert d is not None
    return d


def _table(d: Diagram, tmp_path: Path) -> tuple[list[str], list[list[str]]]:
    path = write_list(d, tmp_path / "export.csv")
    rows = list(csv.reader(io.StringIO(path.read_text(encoding="utf-8"))))
    return rows[0], rows[1:]


def _write(path: Path, head: list[str], rows: list[list[str]]) -> Path:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(head)
    w.writerows(rows)
    path.write_text(buf.getvalue(), encoding="utf-8")
    return path


def _row(head: list[str], rows: list[list[str]], iid: str) -> list[str]:
    return next(r for r in rows if r[head.index("ID")] == iid)


# ---- HF5-07 -------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("text", "a", "b"),
    [("1.200", "1200", "1.2"), ("2.000 W", "2000", "2"), ("-12.500", "-12500", "-12.5")],
)
def test_a_point_and_three_digits_ending_in_0_is_refused(text: str, a: str, b: str) -> None:
    with pytest.raises(AmbiguousNumber) as exc:
        read_number(text, "W")
    assert exc.value.readings == (a, b)


@pytest.mark.parametrize(
    ("text", "value"), [("0.125", 0.125), ("1.125 W", 1.125), ("6,5", 6.5), ("12", 12)]
)
def test_plain_numbers_are_read(text: str, value: float) -> None:
    assert read_number(text, "W") == value


def test_import_list_refuses_1_200_with_both_readings(flatsat: Path, tmp_path: Path) -> None:
    d = _diagram(flatsat)
    head, rows = _table(d, tmp_path)
    _row(head, rows, "IF-2")[head.index("Power [W]")] = "1.200 W"
    _row(head, rows, "IF-3")[head.index("Power [W]")] = "2.000"
    result = import_list(d, _write(tmp_path / "l.csv", head, rows), flatsat)
    before = d.interface("IF-2")
    assert before is not None
    assert result.after.interface("IF-2").fields == before.fields  # type: ignore[union-attr]
    notes = "\n".join(result.notes)
    assert "Power [W]: 1.200 W: is it 1200 or 1.2? Write 1200 or 1.2; not read" in notes
    assert "Power [W]: 2.000: is it 2000 or 2? Write 2000 or 2; not read" in notes


def test_the_field_editor_and_the_import_use_one_rule() -> None:
    from hds import block_import, field_numbers

    assert block_import.AmbiguousNumber is field_numbers.AmbiguousNumber


# ---- HF5-31 -------------------------------------------------------------------------------------
def test_a_swap_of_from_and_to_is_a_change_of_direction(flatsat: Path, tmp_path: Path) -> None:
    d = _diagram(flatsat)
    head, rows = _table(d, tmp_path)
    row = _row(head, rows, "IF-1")
    f, t = head.index("From"), head.index("To")
    row[f], row[t] = row[t], row[f]
    result = import_list(d, _write(tmp_path / "l.csv", head, rows), flatsat)
    old = d.interface("IF-1")
    new = result.after.interface("IF-1")
    assert old is not None and new is not None
    assert new.ends == (old.to_block, old.from_block)
    text = "\n".join(result.lines())
    assert "no longer matches" not in text
    assert result.built == ()
    assert result.swapped == ("IF-1",)
    assert (
        f"      From and To swapped ({old.to_block} -> {old.from_block}): the harnesses still "
        "match; the link sums count IF-1 the other way now"
    ) in text


def test_a_really_moved_link_still_names_its_harness(flatsat: Path, tmp_path: Path) -> None:
    d = _diagram(flatsat)
    head, rows = _table(d, tmp_path)
    row = _row(head, rows, "IF-1")
    old = d.interface("IF-1")
    assert old is not None
    other = next(b.name for b in d.blocks if b.name not in old.ends)
    row[head.index("To")] = other
    result = import_list(d, _write(tmp_path / "l.csv", head, rows), flatsat)
    assert "the harness no longer matches the plan" in "\n".join(result.lines())
    assert result.swapped == ()
