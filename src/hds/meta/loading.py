# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The reading of a sidecar file: the strict YAML loader (`StrictLoader`, `load_yaml`), the text of
a file read as UTF-8 (`read_utf8`), the line and column of a key (`locate`, `located`,
`yaml_error`), the sidecar of a harness (`load_meta`, `meta_from_text`) and the check of its keys
against the harness (`check_keys`)."""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Mapping
from pathlib import Path
from typing import Any

import yaml
from yaml.composer import ComposerError
from yaml.constructor import SafeConstructor
from yaml.nodes import MappingNode, Node, ScalarNode, SequenceNode

from hds.meta.base import MetaError
from hds.meta.document import Meta


# ---- reading files: strict YAML, and the line and column of each error ----------------------
class StrictLoader(yaml.SafeLoader):
    """The safe YAML loader, but a key written twice in one mapping is an error (plain YAML
    keeps the last value and says nothing)."""

    def compose_mapping_node(self, anchor: Any) -> MappingNode:
        node: MappingNode = super().compose_mapping_node(anchor)
        seen: dict[tuple[str, str], Node] = {}
        for key, _ in node.value:
            if not isinstance(key, ScalarNode) or key.tag == "tag:yaml.org,2002:merge":
                continue
            first = seen.setdefault((key.tag, key.value), key)
            if first is not key:
                raise ComposerError(
                    "while reading a mapping",
                    node.start_mark,
                    f"the key {key.value} is written twice (first on line "
                    f"{first.start_mark.line + 1})",
                    key.start_mark,
                )
        return node


# the implicit tags whose pin keys YAML turns into numbers, true/false or null: two such keys that
# read as the same value (`01` and `1`) are one key of the mapping, and the last record wins
_VALUE_TAGS = frozenset(f"tag:yaml.org,2002:{t}" for t in ("int", "float", "bool", "null"))
_INT_TAG = "tag:yaml.org,2002:int"
_STR_TAG = "tag:yaml.org,2002:str"


def _key_word(value: object) -> str:
    """A key read as `value`, in the words of YAML (true, null, 1)."""
    if isinstance(value, bool):
        return "true" if value else "false"
    return "null" if value is None else str(value)


def _pin_key_error(name: str, text: str) -> str | None:
    """The error of a pin key of the sidecar `text` that YAML reads as another pin than it says
    (R158, decision D5), with the file, the line and the column; None when there is none. Two
    keys of one connector that YAML reads as the same number (`01` and `1`) lost the record of
    the first without a word, and a key such as `010` is the octal number 8 to YAML. Only the
    pin keys of a sidecar are judged: no other file stops opening for it. The nodes come from
    the Python parser here; `meta_from_text` judges the nodes of the C parser when it read the
    text with it (`_pin_key_error_of`, SPD-11)."""
    try:
        root = yaml.compose(text, Loader=StrictLoader)  # noqa: S506 (a SafeLoader)
    except (yaml.YAMLError, RecursionError):
        return None  # said by the reader
    return _pin_key_error_of(name, root)


def _pin_key_error_of(name: str, root: Node | None) -> str | None:
    """`_pin_key_error` of the nodes `root` of a sidecar (of the Python or of the C parser: the
    same tags, texts, styles and lines for every text that `_fast_load` reads)."""
    if not isinstance(root, MappingNode):
        return None
    pins = next((v for k, v in root.value if isinstance(k, ScalarNode) and k.value == "pins"), None)
    if not isinstance(pins, MappingNode):
        return None
    build = SafeConstructor()
    for cnode, mapping in pins.value:
        if not isinstance(cnode, ScalarNode) or not isinstance(mapping, MappingNode):
            continue
        cid = cnode.value
        seen: dict[object, ScalarNode] = {}
        names: dict[str, ScalarNode] = {}  # the keys as text, as the sidecar reads them
        for key, _ in mapping.value:
            if not isinstance(key, ScalarNode):
                continue
            if key.tag == _STR_TAG:  # `"1"` and `01` name the same pin (UPG-05)
                twice = _text_twice(names, key.value, key, name, cid)
                if twice is not None:
                    return twice
                continue
            if key.tag not in _VALUE_TAGS:
                continue
            value = build.construct_object(key)
            where = f"{name}, line {key.start_mark.line + 1}, column {key.start_mark.column + 1}"
            digits = key.value.lstrip("+-").replace("_", "")
            octal = key.tag == _INT_TAG and digits.isdigit() and digits.startswith("0")
            if octal and value != int(key.value.replace("_", ""), 10):
                return (
                    f"{where}: pins.{cid}.{key.value}: YAML reads the pin key {key.value} as "
                    f"{value} (a number with a leading 0 is an octal number). Write "
                    f"{int(digits, 10)}, or quote it as '{key.value}'."
                )
            first = seen.setdefault(value, key)
            if first is not key and first.value != key.value:
                word = _key_word(value)
                return (
                    f"{where}: pins.{cid}.{word}: the pin {word} is written twice in pins.{cid} "
                    f"(as {first.value} on line {first.start_mark.line + 1} and as {key.value}; "
                    f"YAML reads both as {word}). Keep one of the two keys and put all fields "
                    f"of the pin under it."
                )
            twice = _text_twice(names, str(value), key, name, cid)
            if twice is not None:
                return twice
    return None


def _written(key: ScalarNode) -> str:
    """The key as the file writes it: `01`, `"1"`, `'1'`."""
    quote = key.style if key.style in ("'", '"') else ""
    return f"{quote}{key.value}{quote}"


def _text_twice(
    names: dict[str, ScalarNode], text: str, key: ScalarNode, name: str, cid: str
) -> str | None:
    """The error of a pin key that is the same pin as text (`text`) as a key before it, quoted
    the one and not the other (`01` and `"1"`), with both keys as the file writes them; None
    when it is the first (`hds.meta.base._text_keys` would refuse the pair with the words of
    the value only, and the person searched for a `1:` that the file does not have)."""
    first = names.setdefault(text, key)
    if first is key:
        return None
    where = f"{name}, line {key.start_mark.line + 1}, column {key.start_mark.column + 1}"
    return (
        f"{where}: pins.{cid}.{text}: the pin {text} is written twice in pins.{cid} (as "
        f"{_written(first)} on line {first.start_mark.line + 1} and as {_written(key)}; the "
        f"keys are text, so both name the pin {text}). Keep one of the two keys and put all "
        f"fields of the pin under it."
    )


# The C parser of PyYAML when it is there (`yaml.CSafeLoader`, libyaml): the same nodes as the
# Python parser of `StrictLoader`, many times faster (a harness of a big project was read with the
# Python parser for most of its load).
_FAST: Any = getattr(yaml, "CSafeLoader", None)
_SLOW = object()  # `_fast_load` could not say: read with `StrictLoader`
# The C parser reads a few texts that the Python parser refuses: a tab between the items of a flow
# list (`[1,<tab>2]`), a `?` inside a plain word of a flow mapping (`{role: grou?nd}`), a byte
# order mark after the start and a comment right after the head of a block text (`notes: |#`);
# and it reads a tag on an empty value (`!`) as an empty text where the Python parser reads null.
# A text with one of these is read by `StrictLoader`, which reads and refuses as it did before.
_PYTHON_ONLY = re.compile(r"[\t?\ufeff]|[|>][-+0-9]*#|(?:^|[\s,\[\]{}])!", re.MULTILINE)
# The Python reader of `StrictLoader` composes and builds nested nodes by recursion and stops at a
# depth that depends on the stack ("nested too deep"); the C parser does not stop. A text nested
# deeper than this is read by `StrictLoader`, as before (a harness or a sidecar is about 6 deep).
_FAST_DEPTH = 50


def load_yaml(text: str) -> Any:
    """`text` read with `StrictLoader`. Raises `yaml.YAMLError` (also for a file that is nested
    too deep to read). A text that the C parser reads without a key written twice is built from
    its nodes (`_fast_load`), with the same result; every other text is read by `StrictLoader`,
    which gives its own error with its line and column."""
    data = _fast_load(text)
    return _strict_load(text) if data is _SLOW else data


def _strict_load(text: str) -> Any:
    """`text` read with `StrictLoader` (the Python parser). Raises `yaml.YAMLError`."""
    try:
        return yaml.load(text, Loader=StrictLoader)  # noqa: S506 (a SafeLoader)
    except RecursionError:
        raise yaml.YAMLError("the file is nested too deep") from None


def _fast_load(text: str, judge: Callable[[Node], None] | None = None) -> Any:
    """`text` built by the safe constructor from the nodes of the C parser, or `_SLOW` when there
    is no C parser, when the text cannot be read so (a YAML error, a too deep nesting, anything
    else: `StrictLoader` then says why in its own words), or when a mapping writes a key twice
    (`_twice`, which `StrictLoader` refuses with the lines of both). `judge` gets the nodes
    before they are built (the build merges the keys of `<<` into the mappings)."""
    if _FAST is None or _PYTHON_ONLY.search(text):
        return _SLOW
    loader = None
    try:
        loader = _FAST(text)
        node = loader.get_single_node()
        if node is None:
            return None
        if _twice(node):
            return _SLOW
        if judge is not None:
            judge(node)
        return loader.construct_document(node)
    except Exception:  # noqa: BLE001 (StrictLoader reads it again and raises its own error)
        return _SLOW
    finally:
        if loader is not None:
            loader.dispose()


def safe_load(text: str) -> Any:
    """`yaml.safe_load(text)`, with the same result and the same errors: a text that the C
    parser reads as the Python parser does (see `_PYTHON_ONLY`, `_FAST_DEPTH`) is built from its
    nodes by the same safe constructor (a key written twice: the last one, as in
    `yaml.safe_load`); every other text is read by `yaml.safe_load` (LAG3-02: a save compared a
    harness of 1,244 wires with the file twice with the Python parser, 0.15 s each)."""
    if _FAST is not None and not _PYTHON_ONLY.search(text):
        loader = None
        try:
            loader = _FAST(text)
            node = loader.get_single_node()
            if node is None:
                return None
            if not _twice(node, keys=False):
                return loader.construct_document(node)
        except Exception:  # noqa: BLE001, S110 (yaml.safe_load reads it again, with its error)
            pass
        finally:
            if loader is not None:
                loader.dispose()
    return yaml.safe_load(text)


def _twice(root: Node, keys: bool = True) -> bool:
    """Whether a mapping under `root` writes a key twice as `StrictLoader.compose_mapping_node`
    judges it (a scalar key of the same tag and text; merge keys `<<` not counted; not looked at
    when `keys` is False), or the nodes are nested deeper than `_FAST_DEPTH`: then the Python
    parser reads the text. Each node is looked at once, also when aliases share it or lead back
    to it."""
    seen_nodes: set[int] = set()
    todo: list[tuple[Node, int]] = [(root, 0)]
    while todo:
        node, depth = todo.pop()
        if depth > _FAST_DEPTH:
            return True
        if id(node) in seen_nodes:
            continue
        seen_nodes.add(id(node))
        if isinstance(node, MappingNode):
            written: set[tuple[str, str]] = set()
            for key, value in node.value:
                todo += ((key, depth + 1), (value, depth + 1))
                if not keys or not isinstance(key, ScalarNode):
                    continue
                if key.tag == "tag:yaml.org,2002:merge":
                    continue
                if (key.tag, key.value) in written:
                    return True
                written.add((key.tag, key.value))
        elif isinstance(node, SequenceNode):
            todo += ((item, depth + 1) for item in node.value)
    return False


def _line_column(text: str, index: int) -> tuple[int, int]:
    before = text[:index]
    return before.count("\n") + 1, index - (before.rfind("\n") + 1) + 1


def read_utf8(path: Path, error: type[ValueError]) -> str:
    """The text of `path`. A file that is not UTF-8 raises `error` with the line and column of
    the first bad byte. Raises `OSError` when the file cannot be read."""
    data = Path(path).read_bytes()
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as exc:
        good = data[: exc.start].decode("utf-8", "replace")
        line, column = _line_column(good, len(good))
        raise error(
            f"{Path(path).name}, line {line}, column {column}: the file is not UTF-8 text. "
            "Save it as UTF-8."
        ) from exc


def yaml_error(path: str | Path, exc: Exception, text: str | None = None) -> str:
    """One line for a YAML syntax error in `path`: the file, the line, the column, the problem.
    `text` gives the position of an error that has only an index (a forbidden character)."""
    mark = getattr(exc, "problem_mark", None)
    position = getattr(exc, "position", None)
    problem = getattr(exc, "problem", None) or (str(exc).splitlines() or ["syntax error"])[0]
    where = ""
    if mark is not None:
        where = f", line {mark.line + 1}, column {mark.column + 1}"
    elif text is not None and isinstance(position, int):
        where = ", line {}, column {}".format(*_line_column(text, position))
    return f"{Path(path).name}{where}: not valid YAML: {problem}"


def _walk(node: Node, rest: str, last: bool = False) -> tuple[Node, Node] | None:
    """The (key, value) nodes at the key path `rest` (`pins.J1.3`, `waivers[0].reason`); with
    `last`, of the last key of a mapping that has the name (a key written twice)."""
    if isinstance(node, MappingNode):
        for k, v in reversed(node.value) if last else node.value:
            if not isinstance(k, ScalarNode):
                continue
            name = str(k.value)
            if rest == name:
                return k, v
            if rest.startswith(name + "."):
                found = _walk(v, rest[len(name) + 1 :], last)
            elif rest.startswith(name + "["):
                found = _walk(v, rest[len(name) :], last)
            else:
                continue
            if found is not None:
                return found
    elif isinstance(node, SequenceNode):
        m = re.match(r"\[(\d+)\]\.?", rest)
        if m and int(m.group(1)) < len(node.value):
            item = node.value[int(m.group(1))]
            tail = rest[m.end() :]
            return (item, item) if not tail else _walk(item, tail, last)
    return None


def locate(
    text: str, key_path: str, *, key: bool = False, last: bool = False
) -> tuple[int, int] | None:
    """The line and column (from 1) of the value at `key_path` in the YAML `text` (of its key
    with `key=True`; of the last key of that name with `last=True`), or None when the text has
    no such path."""
    try:
        root = yaml.compose(text, Loader=StrictLoader)  # noqa: S506 (a SafeLoader)
    except (yaml.YAMLError, RecursionError):
        return None
    found = _walk(root, key_path, last) if root is not None else None
    if found is None:
        return None
    mark = (found[0] if key else found[1]).start_mark
    return mark.line + 1, mark.column + 1


def located(
    name: str, text: str | None, message: str, *, key: bool = False, last: bool = False
) -> str:
    """`message` (`<key path>: <problem>`) with the file name and, when the key path is in
    `text`, the line and column in front."""
    path = message.split(": ", 1)[0]
    pos = locate(text, path, key=key, last=last) if text is not None else None
    where = f", line {pos[0]}, column {pos[1]}" if pos else ""
    return f"{name}{where}: {message}"


def load_meta(path: Path | None) -> Meta:
    """The sidecar at `path`; an empty `Meta` when there is no file. Every error names the file,
    the line and the column, and never quotes a value of the file."""
    if path is None or not path.is_file():
        return Meta()
    return meta_from_text(path, read_utf8(path, MetaError))


def meta_from_text(path: Path, text: str) -> Meta:
    """The sidecar `path` whose text is `text` (as `load_meta` reads it), for a caller that has
    read the file already."""
    judged: list[str | None] = []  # the pin key error of the nodes of the C parser (SPD-11)

    def judge(root: Node) -> None:
        judged.append(_pin_key_error_of(path.name, root))

    data = _fast_load(text, judge if "pins" in text else None)
    if data is _SLOW:
        judged.clear()
        try:
            data = _strict_load(text)
        except yaml.YAMLError as exc:
            raise MetaError(yaml_error(path, exc, text)) from exc
    if judged:
        pin_key = judged[0]
    else:  # no C parser, a text it does not read, or no nodes at all: the Python parser
        pin_key = _pin_key_error(path.name, text) if "pins" in text else None
    if pin_key is not None:
        raise MetaError(pin_key)
    try:
        return Meta.from_dict(data)
    except MetaError as exc:
        unknown = ": unknown " in str(exc)  # point at the key, else at the value
        twice = " is written twice in " in str(exc)  # at the second of the two keys
        raise MetaError(
            located(path.name, text, str(exc), key=unknown or twice, last=twice)
        ) from exc


def check_keys(
    meta: Meta,
    connectors: Mapping[str, Collection[str]],
    cables: Mapping[str, Collection[str]],
    path: Path | None = None,
    harness: str = "the harness",
    accessories: Mapping[str, int] | None = None,
    misread: Callable[[str], str | None] | None = None,
) -> None:
    """Raise `MetaError` when a key of the sidecar names no object of the harness (see
    `Meta.dangling`). With the sidecar `path`, the message gives its line and column.
    `misread` gives for a key path the advice when YAML read the key as something else than
    it is written (`NO` is false, E2E-H-16), which then replaces the advice to remove the key:
    the key holds real data."""
    found = meta.dangling(connectors, cables, accessories)
    if not found:
        _check_rows(meta, connectors, path, harness)
        return
    key_path, why = found[0]
    rest = len(found) - 1
    more = {0: "", 1: " 1 more key also names nothing."}.get(
        rest, f" {rest} more keys also name nothing."
    )
    advice = (misread(key_path) if misread is not None else None) or (
        "Remove the key from the sidecar, or add the object to the .yml."
    )
    message = f"{key_path}: {why} in {harness}. {advice}{more}"
    if path is None:
        raise MetaError(f"sidecar: {message}")
    try:
        text: str | None = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        text = None
    raise MetaError(located(Path(path).name, text, message, key=True))


def _check_rows(
    meta: Meta, connectors: Mapping[str, Collection[str]], path: Path | None, harness: str
) -> None:
    """Raise `MetaError` when the `rows` or the `icd_order` of a connector name a pin that it
    does not have."""
    found = meta.row_problems(connectors)
    if not found:
        return
    key_path, why = found[0]
    key = "icd_order" if ".icd_order[" in key_path else "rows"
    message = (
        f"{key_path}: {why} in {harness}. Name only pins of the connector in {key}, or add the "
        "pin to the .yml."
    )
    if path is None:
        raise MetaError(f"sidecar: {message}")
    try:
        text: str | None = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        text = None
    raise MetaError(located(Path(path).name, text, message))
