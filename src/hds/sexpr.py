# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A small reader of S-expressions, the text form of a KiCad netlist. Standard library only.

    tree = read_sexpr(text)   # an `SList` of atoms (`str`) and lists (`SList`)

An atom is a text: a quoted string (with the escapes `\\"`, `\\\\`, `\\n`, `\\t` and `\\r`) or an
unquoted word. Each list knows the line where it starts (`SList.line`), so that a message can
name it. The reader works without recursion, so a deep file cannot stop Python; a nesting deeper
than `MAX_DEPTH` and a text longer than `MAX_CHARS` are an `SexprError`. The reader does not know
KiCad: `hds.library` reads the netlist from the tree."""

from __future__ import annotations

import re

MAX_DEPTH = 64
MAX_CHARS = 50 * 1024 * 1024
_TOKEN = re.compile(r'\s+|\(|\)|"[^"\\]*(?:\\.[^"\\]*)*"|[^\s()"]+|"', re.DOTALL)
_ESCAPES = {"n": "\n", "t": "\t", "r": "\r"}
_ESCAPE = re.compile(r"\\(.)", re.DOTALL)


class SexprError(ValueError):
    """The text is not one S-expression. `line` is the line of the problem (1 is the first)."""

    def __init__(self, message: str, line: int) -> None:
        super().__init__(message)
        self.message = message
        self.line = line


class SList(list["str | SList"]):
    """One list of an S-expression: its atoms and lists, and the line where it starts."""

    def __init__(self, line: int) -> None:
        super().__init__()
        self.line = line

    @property
    def head(self) -> str | None:
        """The first item when it is an atom (the name of the list, `comp` in `(comp ...)`)."""
        first = self[0] if self else None
        return first if isinstance(first, str) else None

    def lists(self, name: str) -> list[SList]:
        """The lists in this list that start with the atom `name`."""
        return [x for x in self if isinstance(x, SList) and x.head == name]

    def first(self, name: str) -> SList | None:
        """The first list in this list that starts with `name`, or None."""
        found = self.lists(name)
        return found[0] if found else None

    def text(self, name: str) -> str | None:
        """The atom after `name` in the first list `(name atom)`; None when there is none."""
        found = self.first(name)
        if found is None or len(found) < 2 or not isinstance(found[1], str):
            return None
        return found[1]


def _unquote(token: str) -> str:
    return _ESCAPE.sub(lambda m: _ESCAPES.get(m.group(1), m.group(1)), token[1:-1])


def read_sexpr(text: str) -> SList:
    """The one S-expression of `text` (white space before and after it is allowed). Raises
    `SexprError` with the line for an open string, a bracket that does not close or that closes
    nothing, an atom outside the list, a nesting deeper than `MAX_DEPTH` or a text longer than
    `MAX_CHARS`."""
    if len(text) > MAX_CHARS:
        raise SexprError("the file is larger than 50 MB", 1)
    stack: list[SList] = []
    root: SList | None = None
    line = 1
    for m in _TOKEN.finditer(text):
        token = m.group()
        start = line
        line += token.count("\n")
        first = token[0]
        if first.isspace():
            continue
        if root is not None:
            raise SexprError("there is text after the end of the expression", start)
        if first == "(":
            if len(stack) >= MAX_DEPTH:
                raise SexprError(f"the lists are nested deeper than {MAX_DEPTH}", start)
            new = SList(start)
            if stack:
                stack[-1].append(new)
            stack.append(new)
        elif first == ")":
            if not stack:
                raise SexprError("a ) closes no list", start)
            done = stack.pop()
            if not stack:
                root = done
        elif not stack:
            raise SexprError("the text does not start with (", start)
        elif first == '"':
            if len(token) < 2 or not token.endswith('"'):
                raise SexprError('a string does not end (a " is missing)', start)
            stack[-1].append(_unquote(token))
        else:
            stack[-1].append(token)
    if stack:
        raise SexprError(f"a list does not close (a ) is missing for line {stack[-1].line})", line)
    if root is None:
        raise SexprError("the file holds no expression", 1)
    return root
