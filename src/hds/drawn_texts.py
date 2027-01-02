# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The texts of a WireViz harness that Graphviz cannot draw (E2E-H-04).

WireViz puts the texts of a connector or a cable (its name, type, manufacturer, part numbers,
notes, pins, pin labels, wire labels, accessories) into the HTML labels of Graphviz as they are,
without escaping them. An `&` that starts no character reference (`Smith & Sons`), a `<` or a `>`
that is no Graphviz text tag (`D-sub <9>`, `keep > 5 mm`) then stops `dot`, in upstream WireViz as
in HDS: no drawing, no SVG, PNG or HTML, with a raw Graphviz error ("not well-formed").

What still draws, so it is no finding:
- the links of upstream WireViz, `<a href="...">Molex</a>`, in the fields that WireViz takes
  them out of itself (`wireviz.wv_helper.remove_links`, `LINK_FIELDS`): the name, the part
  numbers, manufacturer and supplier, type, subtype, notes, the image caption and the
  additional components. In a pin, a pin label, a wire label or any other field WireViz passes
  the link to Graphviz as it is, and `dot` stops on it ("Unknown HTML element <a>", VAL1-02);
- the text tags of Graphviz, closed in order: `<b>`, `<i>`, `<u>`, `<o>`, `<s>`, `<sub>`, `<sup>`,
  `<font ...>`, and `<br/>`;
- a character reference: `&amp;`, `&#38;`, `&#x26;` or a named one of HTML 4 (`&nbsp;`).

The parts list items (`additional_bom_items`) are not drawn: WireViz writes them only into the
BOM. Its `.tsv` holds them as written, but its `.html` page puts them in as HTML, so a `<black>`
vanishes there and a `</table>` ends the table early (V645-E-03): `bom_item_problems` names them
for a warning, never a refusal. `text_problems` gives the findings of a WireViz dict (the rule
`text-not-drawable`, the explanation of a failed drawing); `new_text_problems` those that an edit
adds (the Workbench refuses such an edit); `held_texts` and `unheld_problems` those that a save
adds to what the file held when it was read (`HarnessDoc.save` refuses such a save, for every
command that writes a harness). This module changes nothing: the file keeps the text."""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from html.entities import name2codepoint
from typing import Any

RULE_ID = "text-not-drawable"

SECTIONS = ("connectors", "cables")
_WORD = {"connectors": "Connector", "cables": "Cable"}

# the links that upstream WireViz takes out of a drawn text (`wireviz.wv_helper.remove_links`)
_LINK = re.compile(r"<[aA] [^>]*>([^<]*)</[aA]>")
# the keys of a connector or a cable whose texts WireViz passes through `remove_links` (or
# `html_line_breaks`, which calls it) before Graphviz draws them: `wireviz.Harness.create_graph`
# (name, pn, manufacturer/mpn, supplier/spn, type, subtype, notes), `wv_gv_html.html_caption`
# (image caption) and `wv_bom.component_table_entry` (additional components). Pins, pin labels,
# wire labels, colours, gauge and length are drawn as written, so a link there stops `dot`.
LINK_FIELDS = frozenset(
    (
        "pn",
        "manufacturer",
        "mpn",
        "supplier",
        "spn",
        "type",
        "subtype",
        "notes",
        "image",
        "additional_components",
    )
)
# a text tag of a Graphviz HTML label: an opening or closing tag, or a line break
_TAG = re.compile(
    r"<(?P<close>/?)(?P<name>b|i|u|o|s|sub|sup|font)(?:\s[^<>]*)?>|<br\s*/>", re.IGNORECASE
)
_REFERENCE = re.compile(r"&(?:#[0-9]+|#[xX][0-9a-fA-F]+|(?P<name>[A-Za-z][A-Za-z0-9]*));")
_NAMES = frozenset(name2codepoint) | {"apos"}

# what to type instead, by the character that cannot be drawn
INSTEAD = {
    "&": "write “and” for “&”",
    "<": "write words (“less than”) or brackets ( ) for “<”",
    ">": "write words (“more than”) or brackets ( ) for “>”",
}


@dataclass(frozen=True)
class TextProblem:
    """A text of a connector or cable that Graphviz cannot draw: `section` (`connectors` or
    `cables`), the connector or cable `item`, the `field` as the .yml names it (`manufacturer`,
    `pinlabels 3`, `additional_components 1 type`; `name` for the designator itself), the
    `text` and the first `char` (`&`, `<` or `>`) that stops the drawing."""

    section: str
    item: str
    field: str
    text: str
    char: str
    link: bool = False  # the text holds a link in a field that WireViz draws links of as written

    def message(self) -> str:
        """The finding in plain words, with what to type instead."""
        if self.link:
            return (
                f"{_WORD[self.section]} {self.item}, {self.field}: the text “{self.text}” holds "
                "a link (<a href=…>), which WireViz draws as written here, and Graphviz cannot "
                "draw it: write the plain text (WireViz takes a link out only of a name, part "
                "number, manufacturer, supplier, type, subtype, note, image caption or "
                "additional component)"
            )
        return (
            f"{_WORD[self.section]} {self.item}, {self.field}: the text “{self.text}” holds "
            f"“{self.char}”, which WireViz cannot draw (Graphviz reads it as markup): "
            f"{INSTEAD[self.char]}"
        )


def _balanced(text: str) -> tuple[str, bool]:
    """`text` without its Graphviz text tags, and whether they are closed in order."""
    open_tags: list[str] = []
    ok = True
    for m in _TAG.finditer(text):
        name = m.group("name") or ""  # Graphviz closes a tag only in the same case
        if not name:  # <br/>
            continue
        if not m.group("close"):
            open_tags.append(name)
        elif open_tags and open_tags[-1] == name:
            open_tags.pop()
        else:
            ok = False
    return _TAG.sub("", text), ok and not open_tags


def undrawable_char(text: str, links: bool = True) -> str | None:
    """The first character of `text` (`&`, `<` or `>`) that stops Graphviz when WireViz draws
    it, or None when it draws. With `links` (a field of `LINK_FIELDS`, or the name) WireViz
    takes a link out first; without, a link is drawn as written and its `<` stops Graphviz. A
    quick path: a text without `&`, `<` and `>` draws."""
    if "&" not in text and "<" not in text and ">" not in text:
        return None
    plain, ok = _balanced(_LINK.sub(r"\1", text) if links else text)
    rest = _REFERENCE.sub(lambda m: "" if (m["name"] or "apos") in _NAMES else "&", plain)
    found = [i for i in (rest.find(c) for c in "&<>") if i >= 0]
    if found:
        return rest[min(found)]
    return None if ok else "<"


def _texts(value: Any, field: str) -> Iterator[tuple[str, str]]:
    """(field, text) of each text in `value` (a value of a connector or a cable)."""
    if isinstance(value, str):
        yield field, value
    elif isinstance(value, Mapping):
        for k, v in value.items():
            yield from _texts(v, f"{field} {k}".strip())
    elif isinstance(value, list | tuple):
        for n, v in enumerate(value, start=1):
            yield from _texts(v, f"{field} {n}")


def item_problems(section: str, name: str, attrs: object) -> list[TextProblem]:
    """The texts of the connector or cable `name` of `section` that Graphviz cannot draw."""
    out: list[TextProblem] = []
    char = undrawable_char(name)
    if char is not None:
        out.append(TextProblem(section, name, "name", name, char))
    if isinstance(attrs, Mapping):
        for key, value in attrs.items():
            links = str(key) in LINK_FIELDS
            for field, text in _texts(value, str(key)):
                char = undrawable_char(text, links)
                if char is not None:
                    link = not links and undrawable_char(text) is None
                    out.append(TextProblem(section, name, field, text, char, link))
    return out


def text_problems(data: Mapping[str, Any]) -> list[TextProblem]:
    """The texts of the connectors and cables of the WireViz dict `data` that Graphviz cannot
    draw, in the order of the file."""
    out: list[TextProblem] = []
    for section in SECTIONS:
        items = data.get(section)
        if isinstance(items, Mapping):
            for name, attrs in items.items():
                out += item_problems(section, str(name), attrs)
    return out


def new_text_problems(before: Mapping[str, Any], after: Mapping[str, Any]) -> list[TextProblem]:
    """The texts of `after` that Graphviz cannot draw and that `before` did not hold: only the
    connectors and cables that differ are read, so an edit of a big harness stays quick, and a
    text that a file written by hand held already does not stop other edits. A connector or
    cable under a new name keeps the texts of the one that the edit took away (a rename,
    V645-E-02); a copy beside the old one adds its texts."""
    out: list[TextProblem] = []
    for section in SECTIONS:
        old = before.get(section)
        new = after.get(section)
        if not isinstance(new, Mapping):
            continue
        old = old if isinstance(old, Mapping) else {}
        gone: set[tuple[str, str]] | None = None  # the texts of the items the edit took away
        for name, attrs in new.items():
            if name in old and old[name] == attrs:
                continue
            # a new name is read as new: the name of nothing was counted as held before
            held = item_problems(section, str(name), old[name]) if name in old else []
            had = {(p.field, p.text) for p in held}
            if name not in old:
                if gone is None:
                    gone = {
                        (p.field, p.text)
                        for k, v in old.items()
                        if k not in new and v is not None
                        for p in item_problems(section, str(k), v)
                        if p.field != "name"
                    }
                had |= gone
            out += [
                p for p in item_problems(section, str(name), attrs) if (p.field, p.text) not in had
            ]
    return out


@dataclass(frozen=True)
class BomItemProblem:
    """A text of a line of `additional_bom_items` (line `line`, from 1) that the HTML page of the
    WireViz BOM reads as markup: its `field`, the `text` and the first such `char`."""

    line: int
    field: str
    text: str
    char: str

    def message(self) -> str:
        return (
            f"Parts list line {self.line}, {self.field}: the text “{self.text}” holds "
            f"“{self.char}”, which the HTML page of the WireViz BOM reads as markup (the .tsv, "
            f"the plan and the PDF show it as written): {INSTEAD[self.char]}"
        )


def bom_text_char(text: str) -> str | None:
    """The first `&`, `<` or `>` of a parts list text that the HTML page of the WireViz BOM reads
    as markup (the rules of `undrawable_char`: a text tag, a link or a character reference is
    no problem), or None."""
    return undrawable_char(text)


def bom_item_problems(data: Mapping[str, Any]) -> list[BomItemProblem]:
    """The texts of the lines of `additional_bom_items` of the WireViz dict `data` that the
    HTML page of the BOM reads as markup, in the order of the file."""
    lines = data.get("additional_bom_items")
    out: list[BomItemProblem] = []
    for n, line in enumerate(lines if isinstance(lines, list) else (), start=1):
        for key, value in line.items() if isinstance(line, Mapping) else ():
            for field, text in _texts(value, str(key)):
                char = bom_text_char(text)
                if char is not None:
                    out.append(BomItemProblem(n, field, text, char))
    return out


def explain(data: object) -> str:
    """A sentence on the first text of `data` that Graphviz cannot draw, for the message of a
    failed drawing; "" when there is none (or `data` is no WireViz dict)."""
    problems = text_problems(data) if isinstance(data, Mapping) else []
    if not problems:
        return ""
    more = len(problems) - 1
    tail = f" ({more} more text{'s' if more > 1 else ''} like it: Check lists them)" if more else ""
    return f"{problems[0].message()}{tail}."


def held_texts(text: str, data: Mapping[str, Any]) -> frozenset[tuple[str, str]]:
    """(section, text) of each text that Graphviz cannot draw in the harness `data` read from
    the file text `text`: the texts a file written by hand held already, which a save keeps. A
    quick path: a file without `&`, `<` and `>` holds none."""
    if "&" not in text and "<" not in text and ">" not in text:
        return frozenset()
    return frozenset((p.section, p.text) for p in text_problems(data))


def unheld_problems(
    data: Mapping[str, Any], held: frozenset[tuple[str, str]], text: str | None = None
) -> list[TextProblem]:
    """The texts of `data` that Graphviz cannot draw and that are not in `held` (`held_texts`
    of the file as read): a text held anywhere in the same section still counts as held, so a
    connector renamed or copied keeps it. `text`, the YAML of `data` when the caller has it,
    gives the quick path of a harness without `&`, `<` and `>`."""
    if text is not None and "&" not in text and "<" not in text and ">" not in text:
        return []
    return [p for p in text_problems(data) if (p.section, p.text) not in held]
