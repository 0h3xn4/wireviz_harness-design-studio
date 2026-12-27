# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R-PERF-93 (LAG3-03): `HarnessDoc.load` reads a file in the normal form (as the Workbench
writes it) with WireViz once, not twice: the harness that WireViz read to make the normal form is
the harness of the document. The document, its check, its warnings and every refusal are those of
a load that reads the harness again, for each fixture and example and their saved copies. EXAMPLE
data only."""

from __future__ import annotations

from pathlib import Path

import pytest

import hds.adapter
from hds.yaml_writer import HarnessDoc, document

ROOT = Path(__file__).resolve().parent
HARNESSES = sorted(
    p
    for folder in (ROOT / "fixtures", ROOT.parent / "src" / "hds" / "examples")
    for p in folder.rglob("*.yml")
    if not p.name.endswith(".meta.yaml")
)


def _loaded(path: Path) -> tuple[str, str | None] | str:
    try:
        doc = HarnessDoc.load(path, checked=True)
    except Exception as exc:  # noqa: BLE001 - the same refusal, or the same document
        return f"{type(exc).__name__}: {exc}"
    return doc.to_yaml(), doc.to_meta()


def _saved(paths: list[Path], folder: Path) -> list[Path]:
    """Each harness that loads, saved by the Workbench into `folder` (its normal form)."""
    out = []
    for n, path in enumerate(paths):
        try:
            doc = HarnessDoc.load(path)
        except Exception:  # noqa: BLE001, S112 - a refused file has no saved copy
            continue
        target = folder / f"{n:03d}_{path.name}"
        doc.base = path.parent  # its pictures stay where they are
        doc.save(target)
        out.append(target)
    return out


def test_a_load_that_reads_once_gives_what_a_load_that_reads_again_gives(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = HARNESSES + _saved(HARNESSES, tmp_path)
    assert len(paths) > 40
    once = {p: _loaded(p) for p in paths}
    monkeypatch.setattr(document, "loaded_harness", lambda doc, _raw, _read: doc.parse())
    for path in paths:
        assert _loaded(path) == once[path], path


def test_a_saved_harness_is_read_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    reads: list[object] = []
    real = hds.adapter.parse_harness_warnings

    def counted(*args: object, **kwargs: object) -> object:
        reads.append(args)
        return real(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(hds.adapter, "parse_harness_warnings", counted)
    saved = _saved([ROOT / "fixtures" / "bench.yml"], tmp_path)[0]
    reads.clear()
    HarnessDoc.load(saved, checked=True)
    assert len(reads) == 1  # it was 2: the normal form was read again


def test_the_harness_read_once_is_the_harness_of_the_normal_form(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kept: list[tuple[HarnessDoc, object]] = []
    real = document.loaded_harness

    def noted(doc: HarnessDoc, raw: dict[str, object], read: object) -> object:
        harness = real(doc, raw, read)
        if harness is read:
            kept.append((doc, harness))
        return harness

    monkeypatch.setattr(document, "loaded_harness", noted)
    for path in _saved(HARNESSES, tmp_path):
        _loaded(path)
    assert len(kept) > 20
    for doc, harness in kept:
        again = doc.parse()
        assert again.connectors == harness.connectors  # type: ignore[attr-defined]
        assert again.cables == harness.cables  # type: ignore[attr-defined]
        assert again.mates == harness.mates  # type: ignore[attr-defined]
        assert again.additional_bom_items == harness.additional_bom_items  # type: ignore[attr-defined]
        assert again.metadata == harness.metadata  # type: ignore[attr-defined]
        assert again.options == harness.options  # type: ignore[attr-defined]
        assert again.tweak == harness.tweak  # type: ignore[attr-defined]
