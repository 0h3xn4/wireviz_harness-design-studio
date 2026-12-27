# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A save compares the new text with the file with the C parser of PyYAML where it reads as the
Python parser does (LAG3-02, roadmap R232: on Windows a save of a harness of 1,244 wires took
2.3 s, more than half of it in two reads with the Python parser to see whether only the layout
changed). `hds.meta.safe_load` gives what `yaml.safe_load` gives, also its errors. All values
are EXAMPLE data."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

from hds.meta import safe_load
from hds.yaml_writer.document import same_data_text

ROOT = Path(__file__).resolve().parents[1]
FILES = sorted(
    p
    for folder in (ROOT / "src" / "hds" / "examples", ROOT / "tests" / "fixtures")
    for p in folder.rglob("*")
    if p.suffix in (".yml", ".yaml") and p.is_file()
)
AWKWARD = [
    "",
    "# only a comment\n",
    "a: 1\na: 2\n",  # a key written twice: the last one
    "a: [1,\t2]\n",  # a tab in a flow list: only the Python parser refuses it
    "a: {role: grou?nd}\n",
    "\ufeffa: 1\n",
    "a: |#\n  text\n",
    "a: !\nb: ! x\n",
    "a: yes\nb: no\nc: on\nd: 010\ne: 0o17\nf: 1_000\ng: 2026-12-27\nh: 0x1F\ni: .inf\n",
    "a: !!binary aGFsbG8=\nb: !!set {x, y}\nc: !!omap [{k: 1}]\n",
    "base: &b {x: 1}\nother:\n  <<: *b\n  y: 2\n",
    "a: [" * 60 + "]" * 60 + "\n",  # nested deeper than the C parser is trusted with
    "a: 1\n---\nb: 2\n",
    "a: [1, 2\n",
    "a: 'unclosed\n",
    '- \U0001f600\n- "\\U0001F600"\n- caf\u00e9\n',
    "a: 1.0\nb: 1e3\nc: ~\nd: null\ne: ''\n",
    "? complex\n: key\n",
]


def _read(read: Any, text: str) -> tuple[str, Any]:
    try:
        return ("ok", read(text))
    except yaml.YAMLError as exc:
        return ("error", type(exc).__name__)
    except RecursionError:
        return ("error", "RecursionError")


@pytest.mark.parametrize("path", FILES, ids=lambda p: str(p.relative_to(ROOT)))
def test_every_example_file_reads_as_with_the_python_parser(path: Path) -> None:
    """R-PERF-87: each harness, sidecar and config file of the examples and the test files."""
    text = path.read_text(encoding="utf-8")
    assert _read(safe_load, text) == _read(yaml.safe_load, text)


@pytest.mark.parametrize("text", AWKWARD)
def test_awkward_texts_read_as_with_the_python_parser(text: str) -> None:
    """R-PERF-87: the texts that the two parsers read differently go to the Python parser."""
    assert _read(safe_load, text) == _read(yaml.safe_load, text)


def test_a_save_of_a_new_layout_does_not_use_the_python_parser(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-87: the same data in another layout keeps the file (CHK-B10), other data writes the
    new text, and neither reads with the Python parser."""
    path = tmp_path / "W001.yml"
    path.write_text("connectors:\n  X1: {pincount: 2}\n", encoding="utf-8")
    calls: list[str] = []
    real = yaml.safe_load
    monkeypatch.setattr(yaml, "safe_load", lambda t: calls.append(t) or real(t))
    same = "connectors:\n  X1:\n    pincount: 2\n"
    assert same_data_text(path, same) == path.read_text(encoding="utf-8")
    other = "connectors:\n  X1:\n    pincount: 3\n"
    assert same_data_text(path, other) == other
    assert calls == []
