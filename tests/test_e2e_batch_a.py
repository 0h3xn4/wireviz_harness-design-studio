# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Batch A of the end-to-end test of 6.43.1, the parts without a window: the record of the file
state of an autosave copy (E2E-H-02), the three-way merge of sidecar values (E2E-H-03), the
same file by another spelling (E2E-H-13) and the file names that Windows cannot hold
(E2E-H-18)."""

from __future__ import annotations

from pathlib import Path

import pytest

from hds.file_names import windows_unfit, windows_unfit_message
from hds.files import (
    autosave_base_path,
    autosave_paths,
    read_autosave_base,
    remove_autosave,
    same_file,
    write_autosave,
)
from hds.gui.commands import merged_values


def test_the_record_of_a_copy_reads_back_and_goes_with_it(tmp_path: Path) -> None:
    yml, meta = tmp_path / "h.yml", tmp_path / "h.meta.yaml"
    write_autosave(yml, meta, "connectors: {}\n", None, ("a" * 64, None))
    assert read_autosave_base(yml) == ("a" * 64, None)
    write_autosave(yml, meta, "connectors: {}\n", "layout: {}\n", ("a" * 64, "b" * 64))
    assert read_autosave_base(yml) == ("a" * 64, "b" * 64)
    write_autosave(yml, meta, "connectors: {}\n", None)  # no record: an older copy
    assert read_autosave_base(yml) is None and not autosave_base_path(yml).exists()
    write_autosave(yml, meta, "connectors: {}\n", None, ("a" * 64, None))
    remove_autosave(yml, meta)
    assert not any(p.exists() for p in (*autosave_paths(yml, meta), autosave_base_path(yml)))


@pytest.mark.parametrize("text", ["", "[", "[1, 2]", '{"yml": 3}', '{"meta": "x"}'])
def test_a_damaged_record_is_no_record(tmp_path: Path, text: str) -> None:
    yml = tmp_path / "h.yml"
    autosave_base_path(yml).write_text(text)
    assert read_autosave_base(yml) is None


def test_the_record_is_skipped_as_an_autosave_file(tmp_path: Path) -> None:
    """It ends in `.autosave`, so the filters of lock and autosave files skip it, and no glob
    of harness files (`*.yml`) or of untitled copies (`*.yml.autosave`) takes it."""
    record = autosave_base_path(tmp_path / "h.yml")
    assert record.name == "h.yml.base.autosave"
    assert not record.name.endswith((".yml", ".yml.autosave", ".yaml"))


def test_the_merge_takes_their_changes_where_mine_did_not_change() -> None:
    base = {"pins": {"J1": {"1": {"termination": "crimp"}, "2": {"termination": "crimp"}}}}
    theirs = {"pins": {"J1": {"1": {"termination": "ct"}, "2": {"termination": "ct"}}}}
    mine = {"pins": {"J1": {"1": {"termination": "crimp"}, "2": {"termination": "solder"}}}}
    mine["harness"] = {"title": "mine"}
    out = merged_values(base, theirs, mine)
    assert out["pins"]["J1"]["1"]["termination"] == "ct"  # only theirs changed it
    assert out["pins"]["J1"]["2"]["termination"] == "solder"  # both: mine stays
    assert out["harness"] == {"title": "mine"}


def test_the_merge_adds_and_removes_keys() -> None:
    base = {"a": 1, "b": 2, "c": 3}
    theirs = {"a": 1, "c": 3, "d": 4}  # b removed, d added
    mine = {"a": 1, "b": 2, "c": 30}
    assert merged_values(base, theirs, mine) == {"a": 1, "c": 30, "d": 4}
    # a key that mine removed stays removed, also when theirs changed it
    assert merged_values({"x": {"k": 1}}, {"x": {"k": 2}}, {}) == {}
    # a list is one value
    assert merged_values({"l": [1, 2]}, {"l": [1, 3]}, {"l": [1, 2]}) == {"l": [1, 3]}


def test_same_file_sees_other_spellings(tmp_path: Path) -> None:
    f = tmp_path / "a" / "h.yml"
    f.parent.mkdir()
    f.write_text("x")
    assert same_file(f, tmp_path / "a" / ".." / "a" / "h.yml")
    link = tmp_path / "link.yml"
    try:
        link.symlink_to(f)
    except OSError:  # Windows without the right to make links
        pass
    else:
        assert same_file(f, link)
    assert not same_file(f, tmp_path / "a" / "other.yml")


@pytest.mark.parametrize(
    ("name", "bad"),
    [
        ("a:b.yml", ":"),
        ("a<b.yml", "<"),
        ('a"b.yml', '"'),
        ("a|b.yml", "|"),
        ("a?b.yml", "?"),
        ("a*b.yml", "*"),
        ("a\\b.yml", "\\"),
        ("a\tb.yml", "\t"),
        ("trailing.yml.", "."),
        ("space.yml ", " "),
        ("W101.yml", None),
        ("semi;colon #1.yml", None),
        ("Bordrechner Ä.yml", None),
    ],
)
def test_windows_unfit_names(name: str, bad: str | None) -> None:
    assert windows_unfit(name) == bad
    message = windows_unfit_message(name)
    assert (message is None) == (bad is None)
    if message is not None:
        assert "Windows" in message
