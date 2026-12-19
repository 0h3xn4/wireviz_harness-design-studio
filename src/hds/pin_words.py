# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The words of a team's pin table, read into the fields of HDS (R104 TPL-05, TPL-13).

**Direction words.** A team writes the direction of a pin in its own words: `PWR-IN` for a power
input, `I/O` for a bidirectional line, `-` for none. The sidecar holds a `direction` (one of
`DIRECTIONS`) and a free `role` (`power`, `return`, `ground`, ...). `read_direction` reads a
word through a table of word -> direction and role. The built-in table (`BUILT_IN_WORDS`) holds
the usual words; it is a default, never a closed list: the reviewed `config/naming.json` key
`direction_words` adds words and gives a built-in word another meaning (`direction_words`). A
word is matched with case and the spaces at its ends left out. A word that the table does not
hold is refused with the words that it holds, never guessed.

The team's word is kept (TPL-13): a word that is not a plain direction (`in`, `out`, `bidir`,
`passive`) or `-` goes into the pin `notes` as `direction word: PWR-IN` (`note_with_word`), so
that the plan and a reader still see what the team wrote; a later word of the same pin replaces
it. A passive pin (`passive`, TPL-14) never drives: a contact of a switch or of a loop.

**Column headings.** A team's pin table names its columns in its own words: `Pinout` for the
pin. `column_key` reads a heading through the built-in aliases (`BUILT_IN_COLUMNS`) and the
`naming.json` key `pin_columns` (heading -> column key); a heading that is a column key is
itself. The device table (`library import-device`) and the pin table paste of the Workbench read
headings here.

    words = direction_words({"STBY": {"direction": "in"}})
    read_direction("PWR-IN", words)  # DirectionWord("PWR-IN", "in", "power")"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

# The directions of a pin in the sidecar (`hds.meta.DIRECTIONS` is this tuple).
# `passive` (R104 TPL-14): a pin that never drives, such as a contact of a switch or a loop; the
# rule wire-direction counts it as no output.
DIRECTIONS = ("in", "out", "bidir", "passive")
# word -> the direction and the role that it gives (a key left out: not given). Defaults that the
# team changes or extends in naming.json `direction_words`.
BUILT_IN_WORDS: dict[str, dict[str, str]] = {
    "IN": {"direction": "in"},
    "OUT": {"direction": "out"},
    "BIDIR": {"direction": "bidir"},
    "IN-OUT": {"direction": "bidir"},
    "IN/OUT": {"direction": "bidir"},
    "I/O": {"direction": "bidir"},
    "IO": {"direction": "bidir"},
    "PASSIVE": {"direction": "passive"},
    "PWR": {"role": "power"},
    "PWR-IN": {"direction": "in", "role": "power"},
    "PWR-OUT": {"direction": "out", "role": "power"},
    "PWR-RET": {"role": "return"},
    "GND": {"role": "ground"},
    "SGND": {"role": "signal_ground"},
    "SHIELD": {"role": "shield"},
    "-": {},
}
WORD_KEYS = ("direction", "role")
NOTE_PREFIX = "direction word: "
NONE_WORD = "-"
# heading (as read by `_heading`) -> column key. Defaults that the team extends in naming.json
# `pin_columns`.
BUILT_IN_COLUMNS: dict[str, str] = {
    "pinout": "pin",
    "pin no": "pin",
    "pin number": "pin",
    "signal name": "signal",
}


class WordError(ValueError):
    """A word that the table does not hold; the message names the words that it holds."""


@dataclass(frozen=True)
class DirectionWord:
    """What one word of a team gives: the `direction` and the `role` (None: not given)."""

    word: str
    direction: str | None = None
    role: str | None = None

    def became(self) -> str:
        """`PWR-IN -> direction in, role power`, for the report of an import or paste."""
        parts = [f"direction {self.direction}"] if self.direction else []
        parts += [f"role {self.role}"] if self.role else []
        return f"{self.word} -> {', '.join(parts) or 'nothing'}"


def _key(word: str) -> str:
    return " ".join(word.split()).casefold()


def word_problem(value: object) -> str:
    """Why `value` is no table of direction words ("" when it is one): a mapping of word (no
    spaces at the ends) to a mapping with `direction` (one of `DIRECTIONS`) and/or `role` (a text
    with no spaces at the ends); an empty mapping reads as nothing."""
    if not isinstance(value, dict) or not value:
        return "give a mapping of word to its direction and role"
    for word, given in value.items():
        if not isinstance(word, str) or not word or word != word.strip():
            return f"{word!r}: a word is a text with no spaces at the ends"
        if not isinstance(given, dict):
            return f"{word}: give a mapping with direction and role"
        for k, v in given.items():
            if k not in WORD_KEYS:
                return f"{word}: {k} is no key; give {' and '.join(WORD_KEYS)}"
            if k == "direction" and v not in DIRECTIONS:
                return f"{word}: direction is one of {', '.join(DIRECTIONS)}"
            if k == "role" and (not isinstance(v, str) or not v or v != v.strip()):
                return f"{word}: role is a text with no spaces at the ends"
    return ""


def direction_words(team: Mapping[str, Any] | None = None) -> dict[str, DirectionWord]:
    """The table of direction words: the built-in words, then those of the team (`naming.json`
    `direction_words`, already checked), which add words or give a word another meaning. Keys
    are the words in lower case."""
    out = {_key(w): DirectionWord(w, **v) for w, v in BUILT_IN_WORDS.items()}
    for w, v in (team or {}).items():
        out[_key(w)] = DirectionWord(w, v.get("direction"), v.get("role"))
    return out


def read_direction(text: str, words: Mapping[str, DirectionWord]) -> DirectionWord | None:
    """The direction and role of the word `text` (None: an empty cell). A word that is a plain
    direction (`in`, `out`, `bidir`, `passive`) is itself when the table does not give it another
    meaning. Raises `WordError` for a word that the table does not hold."""
    word = text.strip()
    if not word:
        return None
    found = words.get(_key(word))
    if found is not None:
        return DirectionWord(word, found.direction, found.role)
    if word.casefold() in DIRECTIONS:
        return DirectionWord(word, word.casefold())
    known = ", ".join(sorted({w.word for w in words.values()}))
    raise WordError(
        f"direction: {word} is not a direction word ({known}); give one of these, or add the "
        "word to direction_words of naming.json"
    )


def is_plain(word: str) -> bool:
    """True for a word that the sidecar holds as it is (a plain direction) or that says none."""
    return word.strip().casefold() in DIRECTIONS or word.strip() == NONE_WORD


def note_with_word(notes: str | None, word: str) -> str | None:
    """The pin notes with the team's direction word kept (`direction word: PWR-IN`), an earlier
    one replaced; a plain word only takes an earlier one away."""
    kept = [
        s.strip()
        for s in (notes or "").split(";")
        if s.strip() and not s.strip().startswith(NOTE_PREFIX)
    ]
    if not is_plain(word):
        kept.append(NOTE_PREFIX + word.strip())
    return "; ".join(kept) or None


def _heading(text: str) -> str:
    return " ".join(text.replace("_", " ").split()).casefold().rstrip(".:").strip()


def columns_problem(value: object) -> str:
    """Why `value` is no table of column headings ("" when it is one): a mapping of heading to
    column key, texts with no spaces at the ends."""
    if not isinstance(value, dict) or not value:
        return "give a mapping of heading to column"
    for k, v in value.items():
        for x in (k, v):
            if not isinstance(x, str) or not x or x != x.strip():
                return f"{x!r}: a heading and a column are texts with no spaces at the ends"
    return ""


def column_aliases(team: Mapping[str, str] | None = None) -> dict[str, str]:
    """Heading (as read) -> column key: the built-in aliases and those of the team."""
    out = dict(BUILT_IN_COLUMNS)
    out.update({_heading(k): _heading(v) for k, v in (team or {}).items()})
    return out


def column_key(text: str, keys: Iterable[str], aliases: Mapping[str, str]) -> str | None:
    """The column key of the heading `text`: a key of `keys` (case, spaces and `_` left out),
    else its alias when the alias is one of `keys`; None when it is neither."""
    head = _heading(text)
    by_heading = {_heading(k): k for k in keys}
    if head in by_heading:
        return by_heading[head]
    alias = aliases.get(head)
    return by_heading.get(alias) if alias is not None else None


__all__ = [
    "BUILT_IN_COLUMNS",
    "DIRECTIONS",
    "BUILT_IN_WORDS",
    "NOTE_PREFIX",
    "DirectionWord",
    "WordError",
    "column_aliases",
    "column_key",
    "columns_problem",
    "direction_words",
    "is_plain",
    "note_with_word",
    "read_direction",
    "word_problem",
]
