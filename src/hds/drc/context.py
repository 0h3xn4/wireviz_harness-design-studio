# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""What the rules share: the rule record, the collector of one rule's results, and a read-only
context over the `HarnessView` (config values with their checks, parts, nets, mates, levels and
directions). Nothing here has a default for an engineering value: a value that is missing,
invalid or in a placeholder file is a reason for `not checked`."""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Hashable, Iterator
from dataclasses import dataclass, field
from typing import Any, TypeVar, cast

from hds.adapter import ConnectorView, HarnessView, WireView, signal_index
from hds.config import CHECKS as CHECKS
from hds.config import ConfigFile
from hds.config import gauge_table as gauge_table
from hds.config import number as number
from hds.meta import ConnectorMeta, PinMeta
from hds.pin_rows import natural_key
from hds.signal_names import BUILT_IN, LINE_ENDS, Naming, naming_of, partner_named, relation

from .report import Finding, NotChecked, RuleNote, Severity

T = TypeVar("T")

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
    notes: list[RuleNote] = field(default_factory=list)
    # the targets of the findings that another rule reports for this rule too, with both
    # requirements (one finding for one overloaded wire, VAL1-14): the rule fails all the same
    elsewhere: list[str] = field(default_factory=list)

    def hit(
        self,
        target: str,
        message: str,
        severity: str | None = None,
        group: str = "",
        requirement: str | None = None,
    ) -> None:
        """A finding on `target`; `group` (a part ID, a connector) is what the report groups the
        findings of the rule by (R104 TPL-06), "" for the rule only. `requirement`: the IDs that
        this finding serves when they are more than the rule's own (one finding that stands for
        two rules, VAL1-14); None: the rule's."""
        sev: Severity = "error" if (severity or self.rule.severity) == "error" else "warning"
        r = self.rule
        req = r.requirement if requirement is None else requirement
        self.hits.append(Finding(r.id, sev, target, message, req, fix=r.fix, group=group))

    def skip(self, reason: str) -> None:
        n = NotChecked(self.rule.id, self.rule.requirement, reason)
        if n not in self.skips:
            self.skips.append(n)

    def note(self, text: str) -> None:
        """How the rule judged, where a reader must know it (VAL1-04): a note of the report, not
        a not-checked entry, so the rule still passes when every value was there."""
        n = RuleNote(self.rule.id, self.rule.requirement, text)
        if n not in self.notes:
            self.notes.append(n)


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
# The checks of the config values are in `hds.config` (`CHECKS`), next to the loader, the editor
# (`config --set`) and the JSON Schema, so that all of them use the same checks.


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
        return f"{f.label} is a placeholder (not reviewed by a person yet)"
    return ""


# ---- parts ----

Part = dict[str, Any]


# ---- nets ----

Node = tuple[str, str]  # (connector, pin)


@dataclass(frozen=True)
class Net:
    """Wires joined at pins and splices. `ends` are the pins not on a splice, in order; `loose`
    is True when a wire of the net ends on no connector; `splices` are the splices and joints
    that the net runs through, in order."""

    wires: tuple[str, ...]
    ends: tuple[Node, ...]
    loose: bool
    splices: tuple[str, ...] = ()


# ---- directions from signal names ----

# The words that are the two ends of one line, as the archive's table: the first transmits.
COUNTERPARTS: tuple[tuple[str, str], ...] = LINE_ENDS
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


def signal_relation(
    a: str | None, b: str | None, naming: Naming | None = None, both_ends: bool = True
) -> str:
    """`equal` when two signal names are the same line (case, separators and the endings + = P
    left out), `counterpart` when they are the two ends of one line (UART_TX and UART_RX,
    SPW_DOUT+ and SPW_DIN_P: the names differ only by words of `COUNTERPARTS`), else "". An
    empty name matches nothing. `naming` adds the line ends, endings and prefixes of the
    project's `naming.json` (`hds.signal_names`); a prefix comes off one end, and with
    `both_ends` off both ends too (R104 TPL-15)."""
    return relation(a, b, naming, both_ends)


@dataclass(frozen=True)
class Direction:
    value: str  # in, out, bidir, passive or "" (not known)
    stated: bool  # True: PinMeta.direction; False: read from the signal name


_VOLTS = re.compile(r"(?P<sign>[+-]?)(?P<num>\d+(?:\.\d+)?)\s?V(?:DC)?", re.IGNORECASE)


@dataclass(frozen=True)
class Voltage:
    """A plain voltage read from a pin level: its size in volts and its sign (`+` or `-`; a
    voltage without a sign is `+`)."""

    volts: float
    sign: str

    def same(self, other: Voltage) -> bool:
        """The same voltage: the same sign and size (to float rounding)."""
        return self.sign == other.sign and math.isclose(self.volts, other.volts, rel_tol=REL_TOL)


def level_voltage(level: str | None) -> Voltage | None:
    """The voltage a pin level states, read only from a plain voltage such as `28V`, `+28 V`,
    `28VDC` or `-15V`; a level word such as `3V3`, `±15V`, `1kV` or `LVTTL` gives None (not
    read, not guessed)."""
    m = _VOLTS.fullmatch((level or "").strip())
    return Voltage(float(m.group("num")), m.group("sign") or "+") if m else None


def level_volts(level: str | None) -> float | None:
    """The size of the working voltage a pin level states (`level_voltage`: `-15V` gives 15),
    for the rules that compare it with a rating; None for a level word (not read, not
    guessed)."""
    v = level_voltage(level)
    return v.volts if v is not None else None


def level_word(level: str | None) -> str:
    """A level as `level-conflict` compares it as a word: outer spaces and case left out."""
    return (level or "").strip().casefold()


POWER_ROLES = ("power", "return", "ground")
_SIGNALS = "signals"  # the key of `Ctx.cached` for the signal of each pin (`signal_of`)


class Ctx:
    """The read-only context of one check."""

    def __init__(self, view: HarnessView, paper: str | None = None, drawing: bool = True) -> None:
        self.view = view
        self.paper = paper  # the paper of the PDF of this export; None: the default (HF6-04)
        # False: no rule has Graphviz draw the harness (the count of the open errors before an
        # export, in the window thread: CHKH-03); the rule that needs the drawing is not checked
        self.drawing = drawing
        self.connectors: dict[str, ConnectorView] = {c.id: c for c in view.connectors()}
        self.wires: list[WireView] = view.wires()
        self.cables = {c.id: c for c in view.cables()}
        self._nets: list[Net] | None = None
        self._naming: Naming | None = None
        self._cache: dict[Hashable, Any] = {}
        devices = {c.meta.mates_device for c in self.connectors.values()}
        self.devices: list[str] = sorted(d for d in devices if d)  # the mated devices

    def cached(self, key: Hashable, make: Callable[[], T]) -> T:
        """What `make` gives, made once per check: for a table that several rules or many calls
        of one rule read (R119)."""
        if key not in self._cache:
            self._cache[key] = make()
        return cast(T, self._cache[key])

    # ---- config ---------------------------------------------------------------------------------
    def value(self, file: str, key: str) -> Value:
        f = self.view.config.file(file)
        problem = file_problem(f)
        if problem:
            return Value(reason=problem)
        v = f.values().get(key)
        if v is None:
            return Value(reason=f"{f.label}: {key} is not set")
        check = CHECKS.get((file, key))
        if check is not None and not check.check(v):
            return Value(reason=f"{f.label}: {key} must be {check.what}, not {v!r}")
        return Value(v)

    def need(self, out: Out, file: str, key: str) -> Any:
        """The value, or None after recording why the rule is not checked."""
        v = self.value(file, key)
        if not v.ok:
            out.skip(v.reason)
            return None
        return v.value

    @property
    def naming(self) -> Naming:
        """How the signal names of the project pair: the built-in words, and the line ends,
        endings and prefixes of a reviewed `config/naming.json` (`hds.signal_names`)."""
        if self._naming is None:
            f = self.view.config.file("naming")
            self._naming = naming_of(f.values()) if f.usable else BUILT_IN
        return self._naming

    def device(self, cid: str) -> str | None:
        """The device that connector `cid` plugs into (sidecar `mates_device`), None: not given."""
        c = self.connectors.get(cid)
        return c.meta.mates_device if c is not None and c.meta.mates_device else None

    def parts(self, out: Out, families: bool = False) -> dict[str, Part] | None:
        """The parts of `config/parts.json` (`{"parts": {ID: {...}}}`), or None after recording why
        they cannot be used. `families`: a file that holds `families` and no table of parts gives
        no parts (`{}`), so that the families can be used."""
        f = self.view.config.file("parts")
        problem = file_problem(f)
        if problem:
            out.skip(problem)
            return None
        raw = f.values().get("parts")
        if raw is None and families and f.values().get("families"):
            return {}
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
        return self.signal_of(node[0], node[1])

    def signal_of(self, connector: str | None, pin: str | None) -> str | None:
        """`view.signal_of`, by an index of the pins made once per check (SPD-03: each lookup
        went through every pin of the connector, for each end of each wire, in several
        rules)."""
        if connector is None or pin is None:
            return None
        return self.cached(_SIGNALS, lambda: signal_index(self.view)).get((connector, pin))

    def direction(self, node: Node) -> Direction:
        """The stated direction of a pin, else the one its signal name says. A name that
        carries the name of another device of the harness (`PL_TX` on the OBC) says whose line
        it is, not which way it goes: no direction, as Connect by signal names reads it
        (HF2-05)."""
        stated = self.pin(node).direction
        if stated:
            return Direction(stated, True)
        signal = self.signal(node)
        if partner_named(signal, self.devices, self.device(node[0])):
            return Direction("", False)
        return Direction(name_direction(signal), False)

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
        pin or whole) and a sidecar `mates_connector` that names a connector of this harness and
        has no `mates_device` and no `mates_harness` (with one of them it names a connector of that
        device or harness, even when this harness has one of the same name: HF4-05)."""
        seen: list[tuple[str, str]] = []

        def add(a: str, b: str) -> None:
            if a != b and (a, b) not in seen and (b, a) not in seen:
                seen.append((a, b))

        for a, b in self.component_mates():
            add(a, b)
        for (a, _p), (b, _q) in self.mate_pins():
            add(a, b)
        for c in self.connectors.values():
            if self._mates_here(c.meta):
                add(c.id, str(c.meta.mates_connector))
        return seen

    def _mates_here(self, meta: ConnectorMeta) -> bool:
        """True when the sidecar `mates_connector` of `meta` names a connector of this harness."""
        return bool(
            meta.mates_connector
            and meta.mates_connector in self.connectors
            and not meta.mates_device
            and not meta.mates_harness
        )

    def external_mates(self) -> list[str]:
        """Connectors whose mate (sidecar `mates_connector`) is outside this harness."""
        return [
            c.id
            for c in self.connectors.values()
            if c.meta.mates_connector and not self._mates_here(c.meta)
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
            splices = sorted((n[7:] for n in nodes if n.startswith("splice:")), key=natural_key)
            nets.append(Net(ids, tuple(ends), loose, tuple(splices)))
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
