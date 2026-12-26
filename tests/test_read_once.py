# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A harness file is read once (after roadmap R204): `load_harness` gives WireViz a copy of the
data it read, not the file to read again, and the strict YAML reader builds a text that the C
parser of PyYAML reads from its nodes. Each gives the same harness, data, warnings and error
messages as before. All values are EXAMPLE data."""

from __future__ import annotations

import os
import random
import shutil
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

import hds.meta.loading as loading
from hds.adapter import HarnessError, load_harness, parse_harness_warnings
from hds.meta import StrictLoader, load_yaml

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "src" / "hds" / "examples"
HARNESSES = sorted(
    p for folder in (EXAMPLES, ROOT / "tests" / "fixtures") for p in folder.rglob("*.yml")
)
YAML_FILES = sorted(
    p
    for pattern in ("src/hds/**/*.yml", "src/hds/**/*.yaml", "tests/**/*.yml", "tests/**/*.yaml")
    for p in ROOT.glob(pattern)
    if p.is_file()
)
needs_c = pytest.mark.skipif(not hasattr(yaml, "CSafeLoader"), reason="no C parser of PyYAML")


def _as_before(text: str) -> tuple[str, str]:
    """What `load_yaml` gave before: the data (as `repr`) or the error text."""
    try:
        return "ok", repr(yaml.load(text, Loader=StrictLoader))  # noqa: S506 (a SafeLoader)
    except RecursionError:
        return "error", "the file is nested too deep"
    except yaml.YAMLError as exc:
        return "error", str(exc)


def _now(text: str) -> tuple[str, str]:
    try:
        return "ok", repr(load_yaml(text))
    except yaml.YAMLError as exc:
        return "error", str(exc)


def _harness(view_or_harness: Any) -> tuple[str, str]:
    """What a harness draws and lists: the Graphviz source and the BOM."""
    harness = getattr(view_or_harness, "harness", view_or_harness)
    return harness.create_graph().source, repr(harness.bom())


# ---- WireViz gets the data that was read ----------------------------------------------------


def test_wireviz_gets_the_data_that_was_read(monkeypatch: pytest.MonkeyPatch) -> None:
    """R-PERF-38: `load_harness` hands WireViz a copy of the data it read: WireViz reads no text
    (no `yaml.safe_load`), and the harness draws, lists and warns exactly as WireViz makes it
    from the file, for every example and fixture harness."""
    assert len(HARNESSES) > 20
    before = {}
    for path in HARNESSES:
        try:
            before[path] = (
                *_harness(parse_harness_warnings(path)[0]),
                parse_harness_warnings(path)[1],
            )
        except HarnessError:
            continue
    reads: list[str] = []
    real = yaml.safe_load
    monkeypatch.setattr(yaml, "safe_load", lambda *a, **k: reads.append("read") or real(*a, **k))
    compared = 0
    for path, (graph, bom, warnings) in before.items():
        try:
            view = load_harness(path)
        except (HarnessError, ValueError):
            continue  # a fixture that the adapter refuses for its own reasons
        assert _harness(view) == (graph, bom), path.name
        assert view.wireviz_warnings == warnings, path.name
        compared += 1
    assert compared > 20
    assert reads == []


@pytest.mark.skipif(sys.platform == "win32", reason="a symbolic link needs a right on Windows")
def test_images_resolve_as_wireviz_resolves_them_for_the_file(tmp_path: Path) -> None:
    """R-PERF-38: an image beside the harness resolves as WireViz resolves it for the file, also
    through a linked folder and a relative path; a missing image gives WireViz's own message,
    with the same folders."""
    real = tmp_path / "real"
    real.mkdir()
    shutil.copy(EXAMPLES / "flatsat" / "W101.yml", real / "W101.yml")
    picture = next(ROOT.glob("docs/**/*.png"))
    shutil.copy(picture, real / "EXAMPLE.png")
    text = (real / "W101.yml").read_text(encoding="utf-8")
    first = text.index("connectors:\n") + len("connectors:\n")
    line_end = text.index("\n", first)
    text = text[: line_end + 1] + "    image: {src: EXAMPLE.png}\n" + text[line_end + 1 :]
    (real / "W101.yml").write_text(text, encoding="utf-8")
    (tmp_path / "link").symlink_to(real, target_is_directory=True)
    cwd = Path.cwd()
    os.chdir(tmp_path)
    try:
        for path in (real / "W101.yml", Path("link") / "W101.yml"):
            harness, warnings = parse_harness_warnings(path)
            view = load_harness(path)
            assert _harness(view) == _harness(harness) and view.wireviz_warnings == warnings
            assert str(real.resolve() / "EXAMPLE.png") in _harness(view)[0]
        (real / "EXAMPLE.png").unlink()
        with pytest.raises(HarnessError) as old:
            parse_harness_warnings(Path("link") / "W101.yml")
        with pytest.raises(HarnessError) as new:
            load_harness(Path("link") / "W101.yml")
        assert "EXAMPLE.png was not found" in str(old.value)
        assert str(old.value) in str(new.value)
    finally:
        os.chdir(cwd)


# ---- the strict reader with the C parser ----------------------------------------------------

# texts that the C parser reads otherwise than the Python parser of StrictLoader, and others at
# the edges of the fast reading (each must give exactly what StrictLoader gives)
EDGES = [
    "",
    "# only a comment\n",
    "a: 1\na: 2\n",  # a key twice
    "a: {1: x, '1': y}\n",  # not the same key (another tag)
    "b: &b {x: 1}\na: {<<: *b, <<: *b, y: 2}\n",  # merge keys are not counted
    "a: &a [*a]\n",  # an alias that leads back
    "connections:\n  - [1,\t2]\n",  # a tab in a flow list
    "pins:\n  '2': {role: grou?nd}\n",  # ? in a plain word of a flow mapping
    "a: 1\n\ufeffb: 2\n",  # a byte order mark after the start
    "\ufeffa: 1\n",
    "notes: |#\n  x\n",  # a comment right after the head of a block text
    "notes: >-#c\n  x\n",
    "!",  # a tag on an empty value
    "a: !!str 1\n",
    "a:\n\tb: 1\n",
    "a: \x07\n",
    "a: \ud800\n",  # not UTF-8
    "[" * 2000 + "]" * 2000,  # nested too deep for the Python reader
    "a: " + "[" * 40 + "]" * 40 + "\n",
    "a: 1\n---\nb: 2\n",
    "? [a, b]\n: 1\n",
    "a: 2026-12-26\nb: 0o17\nc: 017\nd: 08\ne: NO\nf: 1_000\ng: .inf\nh: ~\n",
    "a: \"\\x41\\u263a\\N\"\nb: 'it''s'\nc: |+\n  x\n\nd: >\n  y\n  z\n",
    "a: b#c\nd: [x]#c\ne: 'q'#c\n",
    "a" * 1100 + ": 1\n",
]


@pytest.mark.parametrize("text", EDGES)
def test_the_strict_reader_reads_each_edge_as_before(text: str) -> None:
    """R-PERF-39: `load_yaml` gives the data or the error message that `StrictLoader` gave, for
    the texts at the edges of the C parser."""
    assert _now(text) == _as_before(text)


def test_the_strict_reader_reads_each_file_and_its_broken_copies_as_before() -> None:
    """R-PERF-39: every YAML file of the repository, and broken copies of it (cut, a character
    of YAML put in, a piece taken out, a line written twice), read as before: the same data, or
    the same error message with its line and column."""
    rnd = random.Random(204)
    marks = list(":-[]{}#&*!|>'\"%@` \t\n,?") + ["\r\n", "\ufeff", "<<: *a", "- ", ": ", "|-"]
    assert len(YAML_FILES) > 50
    count = 0
    for path in YAML_FILES:
        text = path.read_text(encoding="utf-8")
        texts = [text]
        for _ in range(6):
            t, i = text, rnd.randrange(len(text) + 1)
            kind = rnd.randrange(4)
            if kind == 0:
                t = t[:i]
            elif kind == 1:
                t = t[:i] + rnd.choice(marks) + t[i:]
            elif kind == 2:
                t = t[:i] + t[i + rnd.randrange(1, 30) :]
            else:
                lines = t.split("\n")
                lines.insert(rnd.randrange(len(lines) + 1), rnd.choice(lines))
                t = "\n".join(lines)
            texts.append(t)
        for t in texts:
            assert _now(t) == _as_before(t), (path.name, t[:200])
            count += 1
    assert count > 300


@needs_c
def test_a_clean_text_is_not_read_by_the_python_parser(monkeypatch: pytest.MonkeyPatch) -> None:
    """R-PERF-39: a harness text without a key twice and without the characters the C parser
    reads otherwise is built from the nodes of the C parser; `StrictLoader` reads the others."""
    used: list[str] = []

    class Counted(StrictLoader):
        def __init__(self, stream: Any) -> None:
            used.append("python")
            super().__init__(stream)

    monkeypatch.setattr(loading, "StrictLoader", Counted)
    text = (EXAMPLES / "flatsat" / "W101.yml").read_text(encoding="utf-8")
    assert load_yaml(text) == yaml.load(text, Loader=StrictLoader)  # noqa: S506 (a SafeLoader)
    assert used == []
    with pytest.raises(yaml.YAMLError, match="written twice"):
        load_yaml("a: 1\na: 2\n")
    assert used == ["python"]
    with pytest.raises(yaml.YAMLError, match="cannot start any token"):
        load_yaml("a: [1,\t2]\n")
    assert used == ["python"] * 2


def test_without_the_c_parser_the_strict_reader_reads_as_before(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """R-PERF-39: without the C parser of PyYAML every text is read by `StrictLoader`."""
    monkeypatch.setattr(loading, "_FAST", None)
    for text in EDGES[:6]:
        assert _now(text) == _as_before(text)


# valid texts of every kind that a harness, a sidecar or a config file may hold
VALID = [
    "base: &b {mpn: X-1, pins: [1, 2]}\nconnectors:\n  J1:\n    <<: *b\n    type: D-Sub\n"
    "  J2: {<<: *b, pins: [3]}\n  J3: *b\n",
    "cables:\n  W1:\n    notes: |\n      line one\n        indented\n\n      after blank\n"
    "    text2: >-\n      folded\n      more\n\n      para\n    k: |+\n      keep\n\n"
    "    s: |2\n        two\n",
    "# head\na: 1 # trailing\n# middle\nb:   # empty\nc: [1, 2] # flow\nd: {x: 1}  # map\n",
    "a: 'single ''quoted'' text'\nb: \"double \\\"q\\\" \\t \\u00e9 \\x41\"\nc: plain: colon\n"
    "d: \"multi\n  line\n\n  dq\"\ne: 'multi\n  line sq'\nf: plain\n  continued\n",
    "x: &anchor\n  - a\n  - b\ny: *anchor\nz: [*anchor, *anchor]\n",
    "list:\n- a\n-   b\n- - nested\n  - seq\n-\n  k: v\n",
    "ü: ä\n日本: 語\nkey with spaces: v\n'quoted key': v\n\"dq key\": v\n123: int\n1.5: float\n"
    "null: n\ntrue: b\n",
    "a: 0123\nb: 08\nc: 0x1F\nd: 1_000\ne: 1e3\nf: .inf\ng: .NaN\nh: yes\ni: 2026-12-26\n"
    "j: 2026-12-26 10:00:00\nk: 12:30\nl: -0\nm: +1\nn: ~\no: ''\np: \"\"\n",
]


def _generated(rnd: random.Random) -> str:
    """A valid text as a YAML writer makes it, in one of its styles."""
    words = ["W101", "0123", "08", "1e3", "NO", "null", "", "a: b", "a #b", "- x", "x\ny\n"]
    words += ["  lead", "ü ß", "日本", "😀", "'q'", '"dq"', "{", "&a", "*a", "|", "3.14", "C:\\p"]

    def value(depth: int = 0) -> Any:
        kind = rnd.randrange(10)
        if depth > 3 or kind < 5:
            return rnd.choice([rnd.randrange(-999, 999), 1.5, True, None, rnd.choice(words)])
        if kind < 8:
            return {rnd.choice(words): value(depth + 1) for _ in range(rnd.randrange(4))}
        return [value(depth + 1) for _ in range(rnd.randrange(4))]

    styles: list[dict[str, Any]] = [{}, {"default_flow_style": True}, {"default_style": '"'},
              {"default_style": "'"}, {"default_style": "|"}, {"default_style": ">"},
              {"allow_unicode": True}, {"width": 20}, {"explicit_start": True}]  # fmt: skip
    return yaml.safe_dump({"root": value()}, **rnd.choice(styles))


def test_the_strict_reader_reads_valid_texts_to_the_same_values() -> None:
    """R-PERF-39: valid texts of every kind (quoting styles, block texts, anchors and merges,
    text that is not ASCII, line ends CRLF and CR, comments; written by hand and by a YAML
    writer) and every YAML file of the repository read to the same values, of the same types,
    in the same order (`repr`) as with `StrictLoader`."""
    rnd = random.Random(839)
    texts = VALID + [_generated(rnd) for _ in range(400)]
    texts += [p.read_text(encoding="utf-8") for p in YAML_FILES]
    for text in texts:
        for t in (text, text.replace("\n", "\r\n"), text.replace("\n", "\r")):
            assert _now(t) == _as_before(t), t[:200]
