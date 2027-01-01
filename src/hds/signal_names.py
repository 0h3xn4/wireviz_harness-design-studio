# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""How two signal names pair: the same line, or the two ends of one line (TX and RX). The rules
(`wire-signal-mismatch`, `link-signal-mismatch`) and Connect by signal names of the Workbench
compare names here, so that they agree.

**Words.** A name is read as words, case left out: runs of letters, runs of digits, `+`, and a
`-` at the end or the start of a word (`TX-`, `-15V`). A space, `_`, `.` and a `-` between two
words only separate words, so `FSS3-GND`, `FSS3_GND` and `fss3 gnd` are the same name. Any other
sign is a word of its own. A line-end word with one more letter is read as the word and an
ending: `TXA` is `TX A`, `RXP` is `RX P`. An ending P, N, H or L glued to the last word is split
off when the other name writes the same ending as a word of its own: `CLKP` is `CLK P` against
`CLK+` or `CLK_P` (VAL1-06), but `CLKN` stays one word against `CLK+`, so a crossed pair is never
read as the same line.

**Built in** (the table of the archive): the line ends TX/RX, TXD/RXD, TXP/RXP, TXN/RXN,
DOUT/DIN, MOSI/MISO, SDO/SDI, and the endings `+` = `P` and `-` = `N`. Two names are the same
when their words are the same, the last word compared as an ending; they are the two ends of one
line when the words that differ are line-end pairs (UART_TX and UART_RX, SPW_DOUT+ and SPW_DIN_P).

**The project adds** in `config/naming.json` (`NAMING_KEYS`): `line_ends`, more pairs of words
that are the two ends of one line; `same_endings`, endings that are the same line at the two ends
(a device that writes `TXA` for the `TX_P` of the far device: `["A", "P"]`); `prefixes`, words in
front of a name that the far end may leave out (an interface name: `RS422_TXA` and `TXA`). A
prefix is taken off one end or off both ends (R104 TPL-15): two devices that each put their own
interface name in front (`RS422_TX` and `UART_RX`) pair once the team lists both prefixes. With no
prefixes (the built-in naming) nothing is taken off. Connect by signal names reads the same
comparison; it proposes the wires that pair with a prefix off at most one end first
(`both_ends=False`), so that a name with the same prefix on the other connector is taken before
one that pairs only with both prefixes off. No A/B rule is
built in: makers differ on whether A is the + or the - line of RS-422 and RS-485, so a built-in
rule would pass a crossed pair. Endings that would make the two lines of a pair the same (P and
N, + and -, H and L, A and B) are refused (`same_endings_problem`).

`partner_rest` and `partner_relation` read the name of the far device in a pin name (`PL_TX` on
the OBC for the TX line of the payload `PL`, roadmap R40, 5.3 REQ-PIN-09). `naming_hint` says,
for two names that do not pair, which endings and prefix of `naming.json` would pair them, when
that would not make the two lines of a pair the same."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

# The words that are the two ends of one line, as the archive's table: the first transmits.
LINE_ENDS: tuple[tuple[str, str], ...] = (
    ("tx", "rx"),
    ("txd", "rxd"),
    ("txp", "rxp"),
    ("txn", "rxn"),
    ("dout", "din"),
    ("mosi", "miso"),
    ("sdo", "sdi"),
)
# The endings that are the same line (TX+ is TX_P), and the endings of the two lines of a pair,
# which never become the same.
SAME_ENDINGS: tuple[tuple[str, str], ...] = (("+", "p"), ("-", "n"))
OPPOSITE_ENDINGS: tuple[tuple[str, str], ...] = (("+", "-"), ("p", "n"), ("h", "l"), ("a", "b"))
# The keys of `config/naming.json` that the comparison reads.
NAMING_KEYS = ("line_ends", "same_endings", "prefixes", "devices")
# The keys that `devices` may give for one device (HF2-20): its own endings and prefixes.
DEVICE_KEYS = ("same_endings", "prefixes")
NAMING_FILE = "config/naming.json"

_WORD = re.compile(r"[a-z]+|\d+|\+|(?<![a-z\d])-|-(?![a-z\d])|[^a-z\d\s_.+\-]", re.IGNORECASE)
_ENDING = re.compile(r"[a-z]|\d+|[+-]", re.IGNORECASE)
_LINE_WORD = re.compile(r"[a-z]+", re.IGNORECASE)
_POLARITY = frozenset({"+", "-", "p", "n"})
_PAIR_LETTERS = frozenset(e for pair in OPPOSITE_ENDINGS for e in pair) - {"a", "b"}


@dataclass(frozen=True)
class Word:
    word: str  # casefolded
    text: str  # as the name writes it
    start: int
    end: int


def _raw_words(name: str) -> list[Word]:
    return [Word(m.group().casefold(), m.group(), m.start(), m.end()) for m in _WORD.finditer(name)]


def _groups(pairs: Sequence[tuple[str, str]]) -> dict[str, str]:
    """Each ending -> the one ending that stands for its group (the endings joined by `pairs`)."""
    parent: dict[str, str] = {}

    def root(x: str) -> str:
        while parent.setdefault(x, x) != x:
            x = parent[x]
        return x

    for a, b in pairs:
        ra, rb = root(a), root(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)
    return {x: root(x) for x in parent}


@dataclass(frozen=True)
class Naming:
    """How the names of a project pair: the built-in words and those of `naming.json`."""

    pairs: frozenset[frozenset[str]]  # line-end word pairs
    end_words: frozenset[str]
    same: Mapping[str, str]  # ending -> the ending that stands for its group
    prefixes: tuple[tuple[str, ...], ...]
    # the values of naming.json, and those of each device (`devices`, by `device_key`)
    values: Mapping[str, Any] = field(default_factory=dict, compare=False, hash=False)
    devices: Mapping[str, Mapping[str, Any]] = field(
        default_factory=dict, compare=False, hash=False
    )

    def at(self, *devices: str | None) -> Naming:
        """The naming for two pins at the devices `devices` (`mates_device`): the project's,
        with the `same_endings` and `prefixes` that `devices` of naming.json gives for each of
        them (HF2-20). Endings that would make the two lines of a pair the same together with
        the project's are left out, so a crossed pair is never hidden."""
        keys = dict.fromkeys(device_key(d) for d in devices if d)
        extra = [self.devices[k] for k in keys if k in self.devices]
        extra = [e for e in extra if e]
        if not extra:
            return self
        merged = dict(self.values)
        merged.pop("devices", None)
        for key in DEVICE_KEYS:
            more = [x for e in extra for x in e.get(key, [])]
            if more:
                both = [*(merged.get(key) or []), *more]
                if key == "same_endings" and same_endings_problem(both):
                    continue
                merged[key] = both
        return naming_of(merged)

    def words(self, name: str) -> list[Word]:
        """The words of `name`, with an ending split off a line-end word (`TXA` is `TX A`)."""
        out: list[Word] = []
        for w in _raw_words(name):
            if len(w.word) > 2 and w.word[-1].isalpha() and w.word[:-1] in self.end_words:
                out.append(Word(w.word[:-1], w.text[:-1], w.start, w.end - 1))
                out.append(Word(w.word[-1], w.text[-1], w.end - 1, w.end))
            else:
                out.append(w)
        return out

    def ending(self, word: str) -> str:
        return self.same.get(word, word)


def _pairs_of(value: object) -> list[tuple[str, str]]:
    if not isinstance(value, list):
        return []
    return [
        (str(p[0]).strip().casefold(), str(p[1]).strip().casefold())
        for p in value
        if isinstance(p, list) and len(p) == 2
    ]


def device_key(name: str | None) -> str:
    """A device name as `devices` of naming.json is looked up: case left out, and each run of
    separators (a space, `_`, `.`, `-`) read as one, as in a pin name (`_device_pattern`): `RW-1`
    and `rw_1` are the same device, `RW1` is another (HF3-21)."""
    return " ".join(w for w in re.split(r"[\s_.\-]+", (name or "").strip().casefold()) if w)


def naming_of(values: Mapping[str, Any] | None = None) -> Naming:
    """The naming of a project from the values of its `naming.json` (a value that is not correct
    is left out; `hds.config` refuses it when it reads the file). No values: the built-in one."""
    values = values or {}
    devices: dict[str, Mapping[str, Any]] = {}
    if devices_problem(values.get("devices")) == "":
        for name, own in values["devices"].items():
            devices[device_key(name)] = {
                k: own[k] for k in DEVICE_KEYS if k in own and _device_value_ok(k, own[k])
            }
    ends = list(LINE_ENDS)
    if line_ends_ok(values.get("line_ends")):
        ends += _pairs_of(values["line_ends"])
    same = list(SAME_ENDINGS)
    if same_endings_problem(values.get("same_endings")) == "":
        same += _pairs_of(values["same_endings"])
    prefixes: list[tuple[str, ...]] = []
    if prefixes_ok(values.get("prefixes")):
        prefixes = [tuple(w.word for w in _raw_words(str(p))) for p in values["prefixes"]]
    return Naming(
        pairs=frozenset(frozenset(p) for p in ends),
        end_words=frozenset(w for p in ends for w in p),
        same=_groups(same),
        prefixes=tuple(prefixes),
        values=dict(values),
        devices=devices,
    )


# ---- the checks of the values of naming.json -----------------------------------------------------


def line_ends_ok(value: object) -> bool:
    """A list of pairs of two different words of letters (`[["CMD", "RSP"]]`)."""
    return (
        isinstance(value, list)
        and bool(value)
        and all(
            isinstance(p, list)
            and len(p) == 2
            and all(isinstance(x, str) and _LINE_WORD.fullmatch(x) for x in p)
            and p[0].casefold() != p[1].casefold()
            for p in value
        )
    )


def same_endings_problem(value: object) -> str:
    """Why `value` cannot be `same_endings` ("" when it can): a list of pairs of two different
    endings (one letter, a number, `+` or `-`) that do not make the two lines of a pair the same
    (P and N, + and -, H and L, A and B), also with the built-in + = P and - = N."""
    if not isinstance(value, list) or not value:
        return "a list of pairs of endings"
    for p in value:
        if not (isinstance(p, list) and len(p) == 2):
            return "a list of pairs of endings"
        if not all(isinstance(x, str) and _ENDING.fullmatch(x) for x in p):
            return "endings of one letter, a number, + or -"
        if p[0].casefold() == p[1].casefold():
            return "pairs of two different endings"
    group = _groups([*SAME_ENDINGS, *_pairs_of(value)])
    for a, b in OPPOSITE_ENDINGS:
        if a in group and group[a] == group.get(b):
            return f"pairs that keep the two lines of a pair apart ({a.upper()} and {b.upper()})"
    return ""


def prefixes_ok(value: object) -> bool:
    """A list of names of letters and digits (`["RS422", "SPACE WIRE"]`)."""
    if not isinstance(value, list) or not value:
        return False
    for p in value:
        if not isinstance(p, str):
            return False
        words = _raw_words(p)
        if not words or not all(w.word.isalnum() for w in words):
            return False
    return True


def _device_value_ok(key: str, value: object) -> bool:
    return same_endings_problem(value) == "" if key == "same_endings" else prefixes_ok(value)


def devices_problem(value: object) -> str:
    """Why `value` cannot be `devices` ("" when it can): a mapping of device name (as
    `mates_device` writes it) to the `same_endings` and `prefixes` of that device only, for
    example `{"VRWD6": {"same_endings": [["A", "P"]]}}` (HF2-20)."""
    if not isinstance(value, Mapping) or not value:
        return "a mapping of device name to its same_endings and prefixes"
    for name, own in value.items():
        if not isinstance(name, str) or not device_key(name):
            return "device names that are not empty"
        if not isinstance(own, Mapping) or not own or set(own) - set(DEVICE_KEYS):
            return f"{name}: only same_endings and prefixes"
        if "same_endings" in own and same_endings_problem(own["same_endings"]):
            return f"{name}: same_endings: {same_endings_problem(own['same_endings'])}"
        if "prefixes" in own and not prefixes_ok(own["prefixes"]):
            return f"{name}: prefixes: a list of names of letters and digits"
    return ""


# ---- the comparison ------------------------------------------------------------------------------


def _compare(a: Sequence[str], b: Sequence[str], n: Naming) -> str:
    if len(a) != len(b) or not a:
        return ""
    a = [*a[:-1], n.ending(a[-1])]
    b = [*b[:-1], n.ending(b[-1])]
    differ = [frozenset(d) for d in zip(a, b, strict=True) if d[0] != d[1]]
    if not differ:
        return "equal"
    return "counterpart" if all(d in n.pairs for d in differ) else ""


def _without_prefix(words: list[str], n: Naming) -> Iterator[list[str]]:
    for p in n.prefixes:
        if len(words) > len(p) and tuple(words[: len(p)]) == p:
            yield words[len(p) :]


def _glued(words: list[str], other: list[str], n: Naming) -> list[str]:
    """`words` with an ending glued to its last word split off (`CLKP` -> `CLK P`), when the
    `other` name writes that ending as a word of its own (`CLK+`, `CLK_P`, `CAN_H`) and the two
    endings are the same (+ = P, - = N, or the same letter P, N, H or L; VAL1-06): `CLK+` and
    `CLKP` are then the same line, as `pair-untwisted` reads `CLKP` and `CLKN` as a pair. An
    ending that differs (`CLKN` against `CLK+`) is never split off, so a crossed pair stays a
    mismatch. Else `words` as it is."""
    if not words or not other or len(other[-1]) != 1 or other[-1].isdigit():
        return words
    last, end = words[-1], other[-1]
    if (
        len(last) < 2
        or not last.isalpha()
        or last[-1] not in _PAIR_LETTERS
        or n.ending(last[-1]) != n.ending(end)
    ):
        return words
    return [*words[:-1], last[:-1], last[-1]]


def relation(
    a: str | None, b: str | None, naming: Naming | None = None, both_ends: bool = True
) -> str:
    """`equal` when two signal names are the same line, `counterpart` when they are the two ends
    of one line, else "" (see the module). An empty name matches nothing. A prefix of the
    naming is taken off one end, and with `both_ends` off both ends too (TPL-15)."""
    n = naming or BUILT_IN
    x, y = (a or "").strip(), (b or "").strip()
    if not x or not y:
        return ""
    if x.casefold() == y.casefold():
        return "equal"
    wa, wb = [w.word for w in n.words(x)], [w.word for w in n.words(y)]
    wa, wb = _glued(wa, wb, n), _glued(wb, wa, n)
    tries = [(wa, wb)]
    tries += [(rest, wb) for rest in _without_prefix(wa, n)]  # a prefix off one end
    tries += [(wa, rest) for rest in _without_prefix(wb, n)]
    if both_ends:  # a prefix off each end: two interface names in front (TPL-15)
        tries += [(p, q) for p in _without_prefix(wa, n) for q in _without_prefix(wb, n)]
    found = {_compare(p, q, n) for p, q in tries}
    return "equal" if "equal" in found else "counterpart" if "counterpart" in found else ""


def carries_line(line: str | None, signal: str | None, naming: Naming | None = None) -> bool:
    """True when the signal name `signal` is a wire of the line `line` of an interface type
    (roadmap R71, `config/types.json` `lines`): the same name (`relation` "equal", with the
    endings and prefixes of the project), or a name that starts or ends with the words of the
    line (`TC_TX+` and `RS422_TXA` carry `TX+`, `RTN_OBC` carries `RTN`). The last word of the line
    is compared as an ending (`TX+` is `TX_P`). An empty name carries nothing."""
    n = naming or BUILT_IN
    if relation(line, signal, n) == "equal":
        return True
    x, y = (line or "").strip(), (signal or "").strip()
    if not x or not y:
        return False
    want = [w.word for w in n.words(x)]
    have = [w.word for w in n.words(y)]
    k = len(want)
    if not want or len(have) <= k:
        return False
    return any(_compare(want, part, n) == "equal" for part in (have[:k], have[-k:]))


def _line_part(line: str, signal: str, n: Naming) -> tuple[str, str] | None:
    """How `signal` holds the words of `line` without being the same name: ("start", the rest
    of the name after them) or ("end", the rest in front of them); None when it does not."""
    if relation(line, signal, n) == "equal":
        return None
    want = [w.word for w in n.words(line)]
    words = n.words(signal)
    have = [w.word for w in words]
    k = len(want)
    if not want or len(have) <= k:
        return None
    if _compare(want, have[-k:], n) == "equal":
        return "end", " ".join(w.text for w in words[:-k])
    if _compare(want, have[:k], n) == "equal":
        return "start", " ".join(w.text for w in words[k:])
    return None


@dataclass(frozen=True)
class LineWire:
    """The wire (its signal name) that carries one line of an interface type (HF4-04): `how`
    is "equal" (the same name), "part" (the name starts or ends with the words of the line, as
    `RTN_OBC` holds `RTN`) or "shared" (the name holds another line of the type too, as
    `+28V_RTN`: the side panel names it, so that the person can judge)."""

    line: str
    signal: str
    how: str


def _part_names(
    wanted: Sequence[str], names: Sequence[str], n: Naming
) -> tuple[dict[str, list[str]], set[str]]:
    """For `assign_lines`: each line -> the names that hold its words at their start or end (a
    name that starts with one line and goes on with another line counts for that other line),
    and the names that hold two lines of the type."""
    part: dict[str, list[str]] = {x: [] for x in wanted}
    shared: set[str] = set()
    for s in names:
        for x in wanted:
            got = _line_part(x, s, n)
            if got is None:
                continue
            where, rest = got
            other = [y for y in wanted if y != x and rest and carries_line(y, rest, n)]
            if other:
                shared.add(s)
            # the name goes on with the line `y`: it is that line, not `x`
            for y in other if where == "start" and other else [x]:
                if s not in part[y]:
                    part[y].append(s)
    return part, shared


def assign_lines(
    lines: Sequence[str], signals: Sequence[str], naming: Naming | None = None
) -> tuple[LineWire, ...]:
    """The signal names `signals` (one per wire) given to the lines `lines` of an interface type
    (HF4-04): each name carries at most ONE line, so that one wire never satisfies two lines.
    The same names go first (`relation` "equal"), then the names that hold the words of a line
    at their start or end (`carries_line`). The last words of a name are its main words: a name
    that starts with one line and goes on with another line of the type is that other line
    (`+28V_RTN` is the return `RTN`, not `+28V`; `+28V_RTN_CAM` too). Lines with no name are
    left out of the result. No word list (`NC`, `SPARE`) is built in (rule 5)."""
    n = naming or BUILT_IN
    names = [s for s in dict.fromkeys(s.strip() for s in signals) if s]
    wanted = [x for x in dict.fromkeys(x.strip() for x in lines) if x]
    part, shared = _part_names(wanted, names, n)
    used: set[str] = set()
    out: dict[str, LineWire] = {}
    for x in wanted:
        same = next((s for s in names if s not in used and relation(x, s, n) == "equal"), None)
        if same is not None:
            used.add(same)
            out[x] = LineWire(x, same, "equal")
    for x in wanted:
        if x in out:
            continue
        taken = next((s for s in part[x] if s not in used), None)
        if taken is not None:
            used.add(taken)
            out[x] = LineWire(x, taken, "shared" if taken in shared else "part")
    return tuple(out[x] for x in wanted if x in out)


# ---- the partner name (R40) ----------------------------------------------------------------------

SEPARATORS = "_.-"  # between a device name and the rest of a pin name (5.3: `_ . -`)


def _device_pattern(device: str) -> str:
    """A regular expression of the device name: case left out; a space, `_`, `.` or `-` in the
    name stands for any of them (`Star tracker` is `STAR_TRACKER` in a pin name)."""
    words = [w for w in re.split(r"[\s_.\-]+", device.strip()) if w]
    return r"[\s_.\-]+".join(re.escape(w) for w in words)


def _names_device(rest: str, devices: list[str]) -> bool:
    """True when `rest` is a device name of `devices`, or starts or ends with one of them and a
    separator."""
    sep = f"[{re.escape(SEPARATORS)}]"
    for d in devices:
        dev = _device_pattern(d)
        if dev and re.search(rf"(?i)^(?:{dev})(?:{sep}|$)|{sep}(?:{dev})$", rest):
            return True
    return False


def partner_rest(signal: str | None, partner: str | None, own: str | None = None) -> str | None:
    """The rest of the pin name `signal` when it starts or ends with the device name `partner`
    and a separator (`_`, `.` or `-`): `PL_TX` with the partner `PL` is `TX`, `TX-PL` too. None
    when it does not, when nothing is left, or when the rest names a device again (`partner`
    or `own`, the device of the pin itself): a name that names two devices is read whole (5.3).
    Device names are the project's own (`mates_device`); no list of names is built in."""
    text, name = (signal or "").strip(), _device_pattern(partner or "")
    if not text or not name:
        return None
    sep = f"[{re.escape(SEPARATORS)}]"
    m = re.fullmatch(rf"(?i)(?:{name}){sep}(?P<rest>.+)", text) or re.fullmatch(
        rf"(?i)(?P<rest>.+){sep}(?:{name})", text
    )
    if m is None:
        return None
    rest = m.group("rest").strip()
    devices = [d for d in (partner, own) if d and d.strip()]
    if not rest or _names_device(rest, devices):
        return None
    return rest


def partner_relation(
    sa: str | None,
    sb: str | None,
    dev_a: str | None,
    dev_b: str | None,
    naming: Naming | None = None,
) -> str:
    """How the pin names `sa` (on the connector that mates `dev_a`) and `sb` (mates `dev_b`)
    match once the name of the far device is taken off one or both: "partner" (the same line),
    "partner-counterpart" (the two ends of one line), else ""."""
    ra, rb = partner_rest(sa, dev_b, dev_a), partner_rest(sb, dev_a, dev_b)
    pairs = [(ra, sb), (sa, rb), (ra, rb)]
    found = {relation(x, y, naming) for x, y in pairs if x is not None and y is not None}
    if "equal" in found:
        return "partner"
    if "counterpart" in found:
        return "partner-counterpart"
    return ""


def partner_named(
    signal: str | None, devices: Iterator[str | None] | Sequence[str | None], own: str | None = None
) -> bool:
    """True when the pin name `signal` carries the name of one of the other devices `devices`
    (`partner_rest`): `PL_TX` on the OBC. Such a name says whose line it is, not which way it
    goes, so no direction is read from it (HF2-05)."""
    mine = device_key(own)
    return any(
        partner_rest(signal, d, own) is not None for d in devices if d and device_key(d) != mine
    )


# ---- the hint ------------------------------------------------------------------------------------


def _hint_ending(a: Word, b: Word, n: Naming) -> bool:
    """True when the endings `a` and `b` may be offered as the same line: one is a polarity
    ending (+, -, P, N), the other a letter that is no ending of a pair and in no group yet."""
    x, y = a.word, b.word
    if not (_ENDING.fullmatch(x) and _ENDING.fullmatch(y)) or n.ending(x) == n.ending(y):
        return False
    if (x in _POLARITY) == (y in _POLARITY):
        return False
    other = y if x in _POLARITY else x
    return other.isalpha() and other not in _PAIR_LETTERS and other not in n.same


Taken = tuple[tuple[str, bool], ...]  # the words taken off, as written, and whether off `x`


def _taken(words: list[Word], text: str, k: int, n: Naming) -> str | None:
    """The first `k` words of a name as it writes them (`RS422`, `RS-422`), "" when the naming
    holds them as a prefix already, None when they are not all letters and digits."""
    if not all(w.word.isalnum() for w in words[:k]):
        return None
    if tuple(w.word for w in words[:k]) in n.prefixes:  # named already
        return ""
    return text[words[0].start : words[k - 1].end]


def _tries(x: str, y: str, n: Naming) -> Iterator[tuple[list[Word], list[Word], Taken]]:
    """The words of the names `x` and `y`: whole first, then with the first words of one name
    taken off, then with the first words of each name taken off so that as many words are left
    on both (TPL-15: `SE_CMD_TX_P` and `UART_RX_P`), the fewest first, and the words taken off.
    What is left of both names holds a line-end word (TX, RX ...), so that two names that only
    end alike (`PWR_ON` and `HTR_ON`) get no offer of two prefixes."""
    wa, wb = n.words(x), n.words(y)
    yield wa, wb, ()
    for words, text, first in ((wa, x, True), (wb, y, False)):
        for k in range(1, len(words)):
            taken = _taken(words, text, k, n)
            if taken is None:
                break
            yield (words[k:], wb, ((taken, True),)) if first else (wa, words[k:], ((taken, False),))
    for ka in range(1, len(wa)):
        kb = len(wb) - len(wa) + ka
        if not 1 <= kb < len(wb):
            continue
        ta, tb = _taken(wa, x, ka, n), _taken(wb, y, kb, n)
        if ta is None:
            break
        rest_a, rest_b = wa[ka:], wb[kb:]
        if tb is None or not any(w.word in n.end_words for w in (*rest_a, *rest_b)):
            continue
        yield rest_a, rest_b, ((ta, True), (tb, False))


def naming_hint(
    a: str | None,
    b: str | None,
    naming: Naming | None = None,
    device_a: str | None = None,
    device_b: str | None = None,
) -> str:
    """For two names that do not pair (`relation`), the endings and the prefix that
    `naming.json` would need to pair them ("" when none would, or when they would make the two
    lines of a pair the same). With the devices of the two pins (`mates_device`), for the
    device whose name is written its own way only (HF2-20): `add {"devices": {"VRWD6":
    {"same_endings": [["A", "P"]]}}} to config/naming.json (for VRWD6 only)`; without them
    `add ["A", "P"] to same_endings ... in config/naming.json (for every device of the
    project)`."""
    n = naming or BUILT_IN
    x, y = (a or "").strip(), (b or "").strip()
    if not x or not y or relation(x, y, n):
        return ""
    for pa, pb, takes in _tries(x, y, n):
        if len(pa) != len(pb) or not pa:
            continue
        wa, wb = [w.word for w in pa], [w.word for w in pb]
        named = [(t, on_a) for t, on_a in takes if t]
        if named and _compare(wa, wb, n):
            return _hint_text(None, [(t, device_a if on_a else device_b) for t, on_a in named])
        if _hint_ending(pa[-1], pb[-1], n) and _compare([*wa[:-1], "~"], [*wb[:-1], "~"], n):
            own_way = device_a if pa[-1].word not in _POLARITY else device_b
            # one prefix goes with the endings to the device that writes its names its own way
            prefixes = (
                [(t, own_way) for t, _ in named]
                if len(named) == 1
                else [(t, device_a if on_a else device_b) for t, on_a in named]
            )
            return _hint_text((pa[-1].text, pb[-1].text), prefixes, own_way)
    return ""


def _hint_text(
    ending: tuple[str, str] | None,
    prefixes: Sequence[tuple[str, str | None]],
    ending_device: str | None = None,
) -> str:
    """What to add to naming.json: the endings (for `ending_device`, else for every device)
    and each prefix (for its device, else for every device)."""
    own: dict[str, dict[str, list[Any]]] = {}
    common: list[str] = []
    if ending is not None:
        pair = [ending[0].upper(), ending[1].upper()]
        if ending_device:
            own.setdefault(ending_device, {}).setdefault("same_endings", []).append(pair)
        else:
            common.append(f'["{pair[0]}", "{pair[1]}"] to same_endings')
    loose = [t for t, d in prefixes if not d]
    for t, d in prefixes:
        if d:
            own.setdefault(d, {}).setdefault("prefixes", []).append(t)
    if loose:
        common.append(" and ".join(f'"{t}"' for t in loose) + " to prefixes")
    parts = []
    if own:
        text = json.dumps({"devices": own}, ensure_ascii=False)
        parts.append(f"add {text} to {NAMING_FILE} (for {' and '.join(own)} only)")
    if common:
        parts.append(
            f"add {' and '.join(common)} in {NAMING_FILE} (for every device of the project)"
        )
    return "; ".join(parts)


BUILT_IN = naming_of()
