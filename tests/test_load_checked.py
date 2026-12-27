# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R232: `HarnessDoc.load(..., checked=True)` is `load` and then `check`, with the harness that
WireViz read for the load: a harness of 1,244 wires was read once more for the check when the
Workbench opened it (0.2 s). EXAMPLE data only."""

from __future__ import annotations

from pathlib import Path

import pytest

import hds.adapter
from hds.yaml_writer import HarnessDoc

ROOT = Path(__file__).resolve().parent
HARNESSES = sorted(
    p
    for folder in (ROOT / "fixtures", ROOT.parent / "src" / "hds" / "examples")
    for p in folder.rglob("*.yml")
    if not p.name.endswith(".meta.yaml")
)


def _opened(path: Path) -> tuple[str, str | None] | str:
    try:
        doc = HarnessDoc.load(path)
        doc.check()
    except Exception as exc:  # noqa: BLE001 - the same refusal, or the same document
        return f"{type(exc).__name__}: {exc}"
    return doc.to_yaml(), doc.to_meta()


def _checked(path: Path) -> tuple[str, str | None] | str:
    try:
        doc = HarnessDoc.load(path, checked=True)
    except Exception as exc:  # noqa: BLE001
        return f"{type(exc).__name__}: {exc}"
    return doc.to_yaml(), doc.to_meta()


def test_a_checked_load_gives_what_a_load_and_a_check_give() -> None:
    assert len(HARNESSES) > 20
    opened = 0
    for path in HARNESSES:
        before = _opened(path)
        assert _checked(path) == before, path
        opened += not isinstance(before, str)
    assert opened > 20


def test_a_checked_load_reads_the_harness_once_less(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = ROOT / "fixtures" / "bench.yml"
    reads: list[object] = []
    real = hds.adapter.parse_harness_warnings

    def counted(*args: object, **kwargs: object) -> object:
        reads.append(args)
        return real(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(hds.adapter, "parse_harness_warnings", counted)
    HarnessDoc.load(path).check()
    twice = len(reads)
    reads.clear()
    HarnessDoc.load(path, checked=True)
    assert len(reads) == twice - 1
