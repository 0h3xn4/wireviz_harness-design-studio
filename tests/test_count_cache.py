# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The counts of the values to fill in kept between sessions (`hds.count_cache`, LAG3-05: a
400-harness project counted 17-28 s on Windows after each open). A kept count is the count of a
fresh read; any change of the harness, its sidecar or the config gives a fresh count; a missing,
damaged or unwritable cache only means counting again; the file holds keys and counts only and
stays small. All values are EXAMPLE data."""

from __future__ import annotations

import json
import os
import random
import shutil
from pathlib import Path
from typing import Any

import pytest

from hds import count_cache
from hds.adapter import HarnessView, load_harness
from hds.gui import fill_count
from hds.open_values import count_values_apart as count_values

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


def _views(folder: Path) -> list[HarnessView]:
    config = folder / "config"
    return [
        load_harness(p, config_dir=config if config.is_dir() else None)
        for p in sorted(folder.glob("*.yml"))
    ]


def _new_session() -> None:
    """As a new start of the program: the entries in memory are gone, the file stays."""
    count_cache._entries.clear()
    count_cache._loaded_from.clear()


def _no_counting(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(_view: Any) -> tuple[int, int]:
        raise AssertionError("counted again")

    monkeypatch.setattr(fill_count, "count_values_apart", refuse)


@pytest.mark.parametrize(
    "folder",
    [FLATSAT, ROOT / "examples" / "project", ROOT / "tests" / "fixtures" / "project"],
    ids=lambda p: p.parent.name + "/" + p.name,
)
def test_a_kept_count_is_the_fresh_count(folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """R-PERF-100: each harness counted once is taken from the cache in the next session with
    the count of a fresh read, without counting again."""
    views = _views(folder)
    fresh = [count_values(v) for v in views]
    assert [fill_count._count(v, None) for v in views] == fresh
    count_cache.save()
    _new_session()
    _no_counting(monkeypatch)
    assert [fill_count._count(v, None) for v in _views(folder)] == fresh


def _edits(folder: Path) -> list[tuple[str, Path, str, str]]:
    """Changes made outside HDS, each to one file: (what, file, old text, new text)."""
    w101 = (folder / "W101.yml").read_text(encoding="utf-8")
    meta = (folder / "W101.meta.yaml").read_text(encoding="utf-8")
    plan = (folder / "config" / "plan.json").read_text(encoding="utf-8")
    bench = folder / "config" / "kinds" / "Bench"
    bench_files = sorted(p for p in bench.rglob("*.json"))
    out = [
        ("a wire colour", folder / "W101.yml", w101, w101.replace("RD", "BU", 1)),
        ("the sidecar", folder / "W101.meta.yaml", meta, meta + "\n# EXAMPLE note\n"),
    ]
    data = json.loads(plan)
    data["cover_title"] = "EXAMPLE title changed"
    out.append(("the plan config", folder / "config" / "plan.json", plan, json.dumps(data)))
    if bench_files:
        p = bench_files[0]
        text = p.read_text(encoding="utf-8")
        out.append(("a kind config", p, text, json.dumps({})))
    return out


def test_a_change_outside_gives_the_fresh_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-100: after a change of a harness, its sidecar, the config of the project or the
    config of a kind made outside HDS, every harness counts as a fresh read counts, also when
    the count before the change was kept."""
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    for v in _views(folder):
        fill_count._count(v, None)
    count_cache.save()
    for what, path, old, new in _edits(folder):
        if new == old:
            continue
        path.write_text(new, encoding="utf-8")
        try:
            _new_session()
            views = _views(folder)
            got = [fill_count._count(v, None) for v in views]
            assert got == [count_values(v) for v in views], what
            count_cache.save()
        finally:
            path.write_text(old, encoding="utf-8")


def test_random_edits_never_give_a_kept_count_of_another_text(tmp_path: Path) -> None:
    """R-PERF-100: 40 random edits of the values of a harness: each edited harness counts as a
    fresh read of it, whichever counts were kept before."""
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    path = folder / "W102.yml"
    text = path.read_text(encoding="utf-8")
    words = sorted({w for w in text.replace(":", " ").split() if w.isalnum() and len(w) > 1})
    rng = random.Random(5)
    config = folder / "config"
    for _ in range(40):
        word = rng.choice(words)
        edited = text.replace(word, word + "X", 1)
        path.write_text(edited, encoding="utf-8")
        try:
            view = load_harness(path, config_dir=config)
        except Exception:  # noqa: BLE001 - an edit that WireViz refuses: nothing to count
            continue
        try:
            fresh: tuple[int, int] | None = count_values(view)
        except (OSError, ValueError):
            fresh = None
        assert fill_count._count(view, None) == fresh
        assert fill_count._count(view, None) == fresh  # again: kept
    path.write_text(text, encoding="utf-8")


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"{not json",
        b"[1, 2]",
        b'{"format": 99, "counts": {}}',
        b'{"format": 1, "counts": 3}',
        b'{"format": 1, "counts": {"short": 5, "' + b"a" * 64 + b'": "7"}}',
        b"\xff\xfe\x00",
    ],
)
def test_a_damaged_cache_file_only_counts_again(content: bytes) -> None:
    """R-PERF-100: a damaged or foreign cache file is not read; the harnesses are counted and
    the file is written new."""
    path = count_cache.cache_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    _new_session()
    views = _views(FLATSAT)
    assert [fill_count._count(v, None) for v in views] == [count_values(v) for v in views]
    count_cache.save()
    assert json.loads(path.read_text(encoding="utf-8"))["format"] == count_cache.FORMAT


def test_an_unwritable_cache_folder_only_counts_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-100: a cache folder that cannot be made (a file in its place) or written (a full
    disk) changes nothing but the time: the counts are right and nothing is raised."""
    blocker = tmp_path / "blocked"
    blocker.write_text("EXAMPLE", encoding="utf-8")
    monkeypatch.setattr(count_cache, "CACHE_FILE", blocker / "cache" / count_cache.FILE_NAME)
    _new_session()
    views = _views(FLATSAT)
    assert [fill_count._count(v, None) for v in views] == [count_values(v) for v in views]
    count_cache.save()
    assert not (blocker / "cache").exists()

    monkeypatch.setattr(count_cache, "CACHE_FILE", tmp_path / "full" / count_cache.FILE_NAME)

    def full(*_a: Any, **_k: Any) -> int:
        raise OSError(28, "No space left on device")

    _new_session()
    assert [fill_count._count(v, None) for v in views] == [count_values(v) for v in views]
    monkeypatch.setattr(Path, "write_text", full)
    count_cache.save()  # nothing raised
    monkeypatch.undo()
    assert not list((tmp_path / "full").glob("*.tmp"))


def test_the_cache_holds_keys_and_counts_only_and_stays_small(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """R-PERF-100: the file holds hexadecimal keys and counts, no name, path or value of the
    project; it keeps the MAX_ENTRIES used last."""
    monkeypatch.setattr(count_cache, "MAX_ENTRIES", 3)
    views = _views(FLATSAT)
    assert len(views) > 3
    for v in views:
        fill_count._count(v, None)
    count_cache.save()
    text = count_cache.cache_file().read_text(encoding="utf-8")
    data = json.loads(text)
    assert set(data) == {"format", "counts"} and len(data["counts"]) == 3
    assert all(len(k) == 64 and int(k, 16) >= 0 for k in data["counts"])
    assert all(type(n) is int for n in data["counts"].values())
    for word in ("W10", "flatsat", "EXAMPLE", "OBC", str(FLATSAT.parent)):
        assert word not in text
    put = []  # the whole count of each view, then its count on paper when not 0 (HF10-03)
    for v in views:
        key = count_cache.key_of(v)
        assert key is not None
        put.append(key)
        if count_values(v)[1]:
            put.append(count_cache.paper_key(key))
    assert list(data["counts"]) == put[-3:]


def test_the_default_cache_is_in_the_users_cache_folder(monkeypatch: pytest.MonkeyPatch) -> None:
    """R-PERF-100: by default the file is in the cache folder of the user, never in a project."""
    # the branch of the system that runs the test (changing os.name breaks pathlib on Windows)
    if os.name == "nt":
        monkeypatch.setenv("LOCALAPPDATA", r"C:\Users\example\AppData\Local")
        assert count_cache.default_file() == Path(
            r"C:\Users\example\AppData\Local\harness-design-studio\cache\to-fill-in-counts.json"
        )
    else:
        monkeypatch.setenv("XDG_CACHE_HOME", "/home/example/.cache")
        assert count_cache.default_file() == Path(
            "/home/example/.cache/harness-design-studio/to-fill-in-counts.json"
        )
