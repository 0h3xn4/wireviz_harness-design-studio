# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""What the rules share: the rule record, the collector of one rule's results, and a read-only
context over the `HarnessView` (config values with their checks, parts, nets, mates, levels and
directions). Nothing here has a default for an engineering value: a value that is missing,
invalid or in a placeholder file is a reason for `not checked`."""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any

from hds.adapter import ConnectorView, HarnessView, WireView
from hds.config import ConfigFile
from hds.meta import PinMeta

from .report import Finding, NotChecked, Severity, natural_key

Q = "ECSS-Q-ST-30-11_"
E = "ECSS-E-ST-20-07_"
ESCC = "ESCC3901-4.4"

# The requirement IDs that a rule may name: the IDs of the design assessment of 5.3.0
# (compliance/assessment/design_assessment.csv of the archive branch), and no other.
ASSESSMENT_IDS: tuple[str, ...] = (
    *(Q + n for n in (
        "0140002", "0140050", "0140051", "0140052", "0140053", "0140054", "0140055", "0140056",
        "0140057", "0140058", "0140059", "0140060", "0140061", "0140179", "0140213", "0140214",
        "0140215", "0140216", "0140217", "0140218", "0140219", "0140220", "0140221", "0140222",
        "0140223",
    )),
    *(E + n for n in (
        "0080018", "0080021", "0080033", "0080034", "0080035", "0080036", "0080037", "0080038",
        "0080039", "0080040", "0080041", "0080042", "0080167", "0080232",
    )),
    ESCC,
    "ESCC3901-4.5",
)  # fmt: skip

REL_TOL = 1e-9  # a value within a billionth of its limit is at the limit, not over it


def exceeds(value: float, limit: float) -> bool:
    """True if `value` is above `limit` by more than float rounding (at the limit passes)."""
    if value <= limit or math.isnan(value):
        return False
    return math.isinf(value) or value - limit > REL_TOL * max(abs(value), abs(limit))


def number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    f = float(value)
    return f if math.isfinite(f) else None


def and_list(items: list[str]) -> str:
    if not items:
        return ""
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def pin_ref(connector: str, pin: str) -> str:
    return f"{connector}:{pin}"


# ---- the rule and its collector ------------------------------------------------------------------


@dataclass
class Out:
    """The results of one rule: `hit` for a finding, `skip` for what it could not check."""

    rule: Rule
    hits: list[Finding] = field(default_factory=list)
    skips: list[NotChecked] = field(default_factory=list)

    def hit(self, target: str, message: str, severity: str | None = None) -> None:
        sev: Severity = "error" if (severity or self.rule.severity) == "error" else "warning"
        r = self.rule
        self.hits.append(Finding(r.id, sev, target, message, r.requirement, fix=r.fix))

    def skip(self, reason: str) -> None:
        n = NotChecked(self.rule.id, self.rule.requirement, reason)
        if n not in self.skips:
            self.skips.append(n)


@dataclass(frozen=True)
class Rule:
    """A design rule. `requirements` are IDs of `ASSESSMENT_IDS`; a rule that serves none of them
    says in `basis` why it is a rule all the same. `fix` tells a person how to fix a finding by
    hand: the tool never changes the harness."""

    id: str
    severity: Severity
    title: str
    requirements: tuple[str, ...]
    why: str
    fix: str
    check: Callable[[Ctx, Out], None]
    basis: str = ""

    @property
    def requirement(self) -> str:
        return ", ".join(self.requirements)

    def run(self, ctx: Ctx) -> Out:
        out = Out(self)
        self.check(ctx, out)
        return out


# ---- config values and their checks ----


def _factor(v: object) -> bool:
    n = number(v)
    return n is not None and 0 < n <= 1


def _positive(v: object) -> bool:
    n = number(v)
    return n is not None and n > 0


def _non_negative(v: object) -> bool:
    n = number(v)
    return n is not None and n >= 0


def _whole(low: int, high: int) -> Callable[[object], bool]:
    def ok(v: object) -> bool:
        return isinstance(v, int) and not isinstance(v, bool) and low <= v <= high

    return ok


def _temperature(v: object) -> bool:
    n = number(v)
    return n is not None and n > -273.15


def _text(v: object) -> bool:
    return isinstance(v, str) and bool(v.strip())


def _gauge_table_check(kind: str) -> Callable[[object], bool]:
    def ok(v: object) -> bool:
        return gauge_table(v, kind) is not None

    return ok


def gauge_table(v: object, kind: str) -> dict[float, float] | None:
    """A table of gauge -> amperes (`awg`: whole gauges 0 to 40; `mm2`: cross-sections above 0)."""
    if not isinstance(v, dict) or not v:
        return None
    out: dict[float, float] = {}
    for k, x in v.items():
        try:
            g = float(k)
        except (TypeError, ValueError):
            return None
        amps = number(x)
        if amps is None or amps <= 0:
            return None
        if kind == "awg" and (not g.is_integer() or not 0 <= g <= 40):
            return None
        if kind == "mm2" and not g > 0:
            return None
        out[g] = amps
    return out


def _bundle_table(v: object) -> bool:
    if not isinstance(v, dict) or not v:
        return False
    try:
        points = sorted((int(k), number(x)) for k, x in v.items())
    except (TypeError, ValueError):
        return False
    if any(n < 1 or k is None or not 0 < k <= 1 for n, k in points):
        return False
    factors = [k for _n, k in points]
    return all(b <= a for a, b in zip(factors, factors[1:], strict=False))  # type: ignore[operator]


def _pairs(v: object) -> bool:
    return (
        isinstance(v, list)
        and bool(v)
        and all(
            isinstance(p, list)
            and len(p) == 2
            and all(isinstance(x, str) and x.strip() for x in p)
            and p[0].strip().casefold() != p[1].strip().casefold()
            for p in v
        )
    )


def _names(v: object) -> bool:
    return isinstance(v, list) and bool(v) and all(isinstance(x, str) and x.strip() for x in v)


def _bonding(v: object) -> bool:
    return v == "both_ends_backshell"


def _flag(v: object) -> bool:
    return isinstance(v, bool)


# (file, key) -> (check, what a good value is)
CHECKS: dict[tuple[str, str], tuple[Callable[[object], bool], str]] = {
    ("derating", "contact_current_factor"): (_factor, "a number above 0 and at most 1"),
    ("derating", "connector_voltage_factor_withstand"): (_factor, "a number above 0 and at most 1"),
    ("derating", "connector_voltage_factor_rated"): (_factor, "a number above 0 and at most 1"),
    ("derating", "rf_power_factor"): (_factor, "a number above 0 and at most 1"),
    ("derating", "wire_voltage_factor"): (_factor, "a number above 0 and at most 1"),
    ("derating", "bundle_derating"): (_factor, "a number above 0 and at most 1"),
    ("derating", "temperature_derating"): (_factor, "a number above 0 and at most 1"),
    ("derating", "connector_temperature_margin_c"): (_non_negative, "a number of 0 or more"),
    ("derating", "wire_temperature_margin_c"): (_non_negative, "a number of 0 or more"),
    ("derating", "max_mating_cycles"): (_whole(1, 10**9), "a whole number of 1 or more"),
    ("derating", "max_ambient_temperature_c"): (
        _temperature,
        "a temperature in degC above -273.15",
    ),
    ("derating", "contact_rating_key"): (_text, "the name of a part rating"),
    ("derating", "max_voltage_drop_v"): (_positive, "a voltage in V above 0"),
    ("derating", "ampacity_a_by_awg"): (
        _gauge_table_check("awg"),
        "a table of AWG (0 to 40) and amperes above 0",
    ),
    ("derating", "ampacity_a_by_mm2"): (
        _gauge_table_check("mm2"),
        "a table of cross-section in mm2 and amperes above 0",
    ),
    ("derating", "bundle_factor_by_count"): (
        _bundle_table,
        "a table of wire count (1 or more) and factor K (above 0, at most 1) that does not rise "
        "as the count grows",
    ),
    ("segregation", "power_return_gap_pins"): (_whole(1, 1000), "a whole number from 1 to 1000"),
    ("segregation", "category_pairs_to_separate"): (
        _pairs,
        'a list of pairs of two different roles, for example [["power", "signal"]]',
    ),
    ("segregation", "level_pairs_to_separate"): (
        _pairs,
        'a list of pairs of two different levels, for example [["28V", "3V3"]]',
    ),
    ("emc", "shield_bonding"): (_bonding, "both_ends_backshell"),
    ("emc", "shield_end_a"): (_text, "a shield end such as backshell_360, pigtail or floating"),
    ("emc", "shield_end_b"): (_text, "a shield end such as backshell_360, pigtail or floating"),
    ("emc", "shielded_signals"): (_names, "a list of signal names"),
    ("emc", "same_class_one_bundle"): (_flag, "true or false"),
    ("emc", "conflicting_class_pairs"): (
        _pairs,
        'a list of pairs of two different EMC classes, for example [["EXAMPLE-A", "EXAMPLE-B"]]',
    ),
}


@dataclass(frozen=True)
class Value:
    """A config value as a rule reads it: `value` when usable, else `reason` says why not."""

    value: Any = None
    reason: str = ""

    @property
    def ok(self) -> bool:
        return not self.reason


def file_problem(f: ConfigFile) -> str:
    """Why a config file gives no values ("" when it is usable)."""
    if not f.present:
        return f"config/{f.name}.json does not exist"
    if f.placeholder:
        return f"config/{f.name}.json is a placeholder (not reviewed by a person yet)"
    return ""


# ---- parts ----

Part = dict[str, Any]


# ---- nets ----

Node = tuple[str, str]  # (connector, pin)


@dataclass(frozen=True)
class Net:
    """Wires joined at pins and splices. `ends` are the pins not on a splice, in order; `loose`
    is True when a wire of the net ends on no connector."""

    wires: tuple[str, ...]
    ends: tuple[Node, ...]
    loose: bool


# ---- directions from signal names ----

# The words that are the two ends of one line, as the archive's table: the first transmits.
COUNTERPARTS: tuple[tuple[str, str], ...] = (
    ("tx", "rx"),
    ("txd", "rxd"),
    ("txp", "rxp"),
    ("txn", "rxn"),
    ("dout", "din"),
    ("mosi", "miso"),
    ("sdo", "sdi"),
)
_SIDE = {w: d for tx, rx in COUNTERPARTS for w, d in ((tx, "out"), (rx, "in"))}
_WORDS = re.compile(r"[a-z]+|\d+|[+-]")

# The endings that make two signal names a pair (TX+ and TX-, TXP and TXN, CANH and CANL).
PAIR_SUFFIXES: tuple[tuple[str, str], ...] = (("+", "-"), ("P", "N"), ("H", "L"))


def name_direction(signal: str | None) -> str:
    """`out` when a word of the signal name is a transmit word (TX, TXD, DOUT, MOSI, SDO ...),
    `in` for a receive word, "" otherwise. A guess from the name only, never a stated fact."""
    for w in _WORDS.findall((signal or "").casefold()):
        if w in _SIDE:
            return _SIDE[w]
    return ""


def _tokens(signal: str) -> list[str]:
    return re.findall(r"[a-z]+|\d+|[^a-z\d]+", signal.strip().casefold())


_COUNTER = {frozenset(p) for p in COUNTERPARTS}


def signal_relation(a: str | None, b: str | None) -> str:
    """`equal` when two signal names are the same (case and outer spaces left out), `counterpart`
    when they are the two ends of one line (UART_TX and UART_RX, SPW_DOUT+ and SPW_DIN+: the
    names differ only by words of `COUNTERPARTS`), else "". An empty name matches nothing."""
    x, y = (a or "").strip().casefold(), (b or "").strip().casefold()
    if not x or not y:
        return ""
    if x == y:
        return "equal"
    tx, ty = _tokens(x), _tokens(y)
    if len(tx) != len(ty):
        return ""
    other = [(p, q) for p, q in zip(tx, ty, strict=True) if p != q]
    return "counterpart" if all(frozenset(d) in _COUNTER for d in other) else ""


@dataclass(frozen=True)
class Direction:
    value: str  # in, out, bidir or "" (not known)
    stated: bool  # True: PinMeta.direction; False: read from the signal name


_VOLTS = re.compile(r"[+-]?(\d+(?:\.\d+)?)\s?V(?:DC)?", re.IGNORECASE)


def level_volts(level: str | None) -> float | None:
    """The working voltage a pin level states, read only from a plain voltage such as `28V`,
    `+28 V` or `5VDC`; a level word such as `3V3` or `LVTTL` gives None (not read, not guessed)."""
    m = _VOLTS.fullmatch((level or "").strip())
    return float(m.group(1)) if m else None


def level_word(level: str | None) -> str:
    """A level as `level-conflict` compares it: outer spaces and case left out."""
    return (level or "").strip().casefold()


POWER_ROLES = ("power", "return", "ground")


class Ctx:
    """The read-only context of one check."""

    def __init__(self, view: HarnessView) -> None:
        self.view = view
        self.connectors: dict[str, ConnectorView] = {c.id: c for c in view.connectors()}
        self.wires: list[WireView] = view.wires()
        self.cables = {c.id: c for c in view.cables()}
        self._nets: list[Net] | None = None

    # ---- config ---------------------------------------------------------------------------------
    def value(self, file: str, key: str) -> Value:
        f = self.view.config.file(file)
        problem = file_problem(f)
        if problem:
            return Value(reason=problem)
        v = f.values().get(key)
        if v is None:
            return Value(reason=f"config/{file}.json: {key} is not set")
        check = CHECKS.get((file, key))
        if check is not None and not check[0](v):
            return Value(reason=f"config/{file}.json: {key} must be {check[1]}, not {v!r}")
        return Value(v)

    def need(self, out: Out, file: str, key: str) -> Any:
        """The value, or None after recording why the rule is not checked."""
        v = self.value(file, key)
        if not v.ok:
            out.skip(v.reason)
            return None
        return v.value

    def parts(self, out: Out) -> dict[str, Part] | None:
        """The parts of `config/parts.json` (`{"parts": {ID: {...}}}`), or None after recording why
        they cannot be used."""
        f = self.view.config.file("parts")
        problem = file_problem(f)
        if problem:
            out.skip(problem)
            return None
        raw = f.values().get("parts")
        if not isinstance(raw, dict) or not all(isinstance(p, dict) for p in raw.values()):
            out.skip('config/parts.json holds no table of parts ({"parts": {ID: {...}}})')
            return None
        return {str(k): v for k, v in raw.items()}

    @staticmethod
    def rating(parts: dict[str, Part], part_id: str | None, key: str) -> float | None:
        part = parts.get(part_id or "")
        ratings = part.get("ratings") if part else None
        return number(ratings.get(key)) if isinstance(ratings, dict) else None

    # ---- connectors and parts -------------------------------------------------------------------
    def connector_part(self, cid: str) -> str | None:
        c = self.connectors.get(cid)
        return c.meta.part_id if c else None

    def manufacturer(self, cid: str, parts: dict[str, Part] | None) -> str | None:
        """The connector's manufacturer: the sidecar's, else WireViz's, else its part's."""
        c = self.connectors.get(cid)
        if c is None:
            return None
        if c.meta.manufacturer:
            return c.meta.manufacturer
        wv = self.view.harness.connectors[cid].manufacturer
        if isinstance(wv, str) and wv.strip():
            return wv
        part = (parts or {}).get(c.meta.part_id or "")
        m = part.get("manufacturer") if part else None
        return str(m) if isinstance(m, str) and m.strip() else None

    def gender(self, cid: str) -> str | None:
        c = self.connectors.get(cid)
        g = (c.subtype or "").strip().casefold() if c else ""
        return g if g in ("male", "female") else None

    def used_pins(self) -> set[Node]:
        out: set[Node] = set()
        for w in self.wires:
            if w.from_connector is not None and w.from_pin is not None:
                out.add((w.from_connector, w.from_pin))
            if w.to_connector is not None and w.to_pin is not None:
                out.add((w.to_connector, w.to_pin))
        return out

    def pin(self, node: Node) -> PinMeta:
        c = self.connectors.get(node[0])
        return c.pin(node[1]) if c else PinMeta()

    def signal(self, node: Node) -> str | None:
        return self.view.signal_of(node[0], node[1])

    def direction(self, node: Node) -> Direction:
        stated = self.pin(node).direction
        if stated:
            return Direction(stated, True)
        return Direction(name_direction(self.signal(node)), False)

    def wire_ends(self, w: WireView) -> list[Node]:
        """The pins of a wire that are not on a splice."""
        out = []
        for cid, pid in ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin)):
            c = self.connectors.get(cid or "")
            if c is not None and pid is not None and not c.is_splice:
                out.append((c.id, pid))
        return out

    def wire_current(self, w: WireView) -> float | None:
        """The largest current a pin at either end of the wire states (splice ends state none):
        the conservative reading when the ends differ. None when no end states one."""
        found = [self.pin(n).current_a for n in self.wire_ends(w)]
        currents = [abs(c) for c in found if c is not None]
        return max(currents) if currents else None

    def wire_volts(self, w: WireView) -> float | None:
        volts = [level_volts(self.pin(n).level) for n in self.wire_ends(w)]
        known = [v for v in volts if v is not None]
        return max(known) if known else None

    def conductors(self) -> list[WireView]:
        """The wires of the harness, shields left out."""
        return [w for w in self.wires if not w.is_shield]

    def shielded_cables(self) -> list[str]:
        return sorted((c.id for c in self.cables.values() if c.shield), key=natural_key)

    # ---- mates ----
    def mate_pins(self) -> list[tuple[Node, Node]]:
        """The pin pairs of the WireViz pin mates (`-->`) of the harness, in order."""
        out = []
        for m in self.view.harness.mates:
            if hasattr(m, "from_pin") and m.from_pin is not None and m.to_pin is not None:
                out.append(((str(m.from_name), str(m.from_pin)), (str(m.to_name), str(m.to_pin))))
        return out

    def component_mates(self) -> list[tuple[str, str]]:
        return [
            (str(m.from_name), str(m.to_name))
            for m in self.view.harness.mates
            if not hasattr(m, "from_pin")
        ]

    def mated_connectors(self) -> list[tuple[str, str]]:
        """Pairs of connectors of this harness that plug into each other: WireViz mates (pin by
        pin or whole) and a sidecar `mates_connector` that names a connector of this harness."""
        seen: list[tuple[str, str]] = []

        def add(a: str, b: str) -> None:
            if a != b and (a, b) not in seen and (b, a) not in seen:
                seen.append((a, b))

        for a, b in self.component_mates():
            add(a, b)
        for (a, _p), (b, _q) in self.mate_pins():
            add(a, b)
        for c in self.connectors.values():
            other = c.meta.mates_connector
            if other and other in self.connectors:
                add(c.id, other)
        return seen

    def external_mates(self) -> list[str]:
        """Connectors whose mate (sidecar `mates_connector`) is outside this harness."""
        return [
            c.id
            for c in self.connectors.values()
            if c.meta.mates_connector and c.meta.mates_connector not in self.connectors
        ]

    # ---- nets ----
    def nets(self) -> list[Net]:
        """The nets of the harness made by its wires (shields left out): wires joined where they
        meet on one pin, and all wires on a splice. Mates do not join nets here; the pairs of a
        mate are judged by `link-direction`."""
        if self._nets is not None:
            return self._nets
        parent: dict[str, str] = {}

        def find(x: str) -> str:
            while parent.setdefault(x, x) != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def node(cid: str | None, pid: str | None, wid: str, end: str) -> str:
            if cid is None or pid is None:
                return f"loose:{wid}:{end}"
            c = self.connectors.get(cid)
            return f"splice:{cid}" if c is not None and c.is_splice else f"pin:{cid}:{pid}"

        wires = self.conductors()
        ends_of: dict[str, tuple[str, str]] = {}
        for w in wires:
            a = node(w.from_connector, w.from_pin, w.id, "a")
            b = node(w.to_connector, w.to_pin, w.id, "b")
            ends_of[w.id] = (a, b)
            parent[find(a)] = find(b)
        groups: dict[str, list[WireView]] = {}
        for w in wires:
            groups.setdefault(find(ends_of[w.id][0]), []).append(w)
        nets = []
        for members in groups.values():
            ids = tuple(w.id for w in members)
            nodes = {n for w in members for n in ends_of[w.id]}
            ends = sorted(
                ((n.split(":")[1], n.split(":", 2)[2]) for n in nodes if n.startswith("pin:")),
                key=lambda e: (natural_key(e[0]), natural_key(e[1])),
            )
            loose = any(n.startswith("loose:") for n in nodes)
            nets.append(Net(ids, tuple(ends), loose))
        self._nets = sorted(nets, key=lambda n: natural_key(n.wires[0]))
        return self._nets

    def roles(self) -> Iterator[tuple[Node, str]]:
        """The role of each pin that has a wire, in pin order."""
        used = self.used_pins()
        for c in self.connectors.values():
            for p in c.pins:
                role = c.pin(p).role
                if role and (c.id, p) in used:
                    yield (c.id, p), role.strip().casefold()
