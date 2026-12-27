# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The links that Propose harnesses… plans (roadmap R222): each link not built yet with its two
ends, the box connector at each end and where HDS knows it from, its kinds, categories and
subsystems; the goals a person picks and the settings of one proposal.

HDS never guesses a box connector. An end has one only when the library device of the block has
exactly one connector whose `interface` is the name of the link (the rule of New harness…,
R26/R70), or when the person chose one. Otherwise the person is asked (`Ask`), and until then the
end is a connector to fill in, as New harness… makes it."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from hds.block_harness import device_of, link_label
from hds.block_verify import Verification, same_name
from hds.blocks import Diagram, Interface
from hds.library import Device, Library
from hds.meta import interface_text
from hds.pin_rows import natural_key

BoxUse = tuple[str, str, str]  # (device, box connector, connector), as `hds.drc.box_uses` gives

# ---- the goals ----------------------------------------------------------------------------------
FEWEST = "fewest"
APART = "apart"
PLUGS = "plugs"
ONE_TYPE = "one-type"
SUBSYSTEM = "subsystem"
GOALS: tuple[str, ...] = (FEWEST, APART, PLUGS, ONE_TYPE, SUBSYSTEM)
GOAL_NAMES: dict[str, str] = {
    FEWEST: "Fewest harnesses",
    APART: "Power and signals apart",
    PLUGS: "At most N plugs per harness",
    ONE_TYPE: "One link type per harness",
    SUBSYSTEM: "Inside one subsystem",
}
GOAL_TIPS: dict[str, str] = {
    FEWEST: "As few harnesses as possible: fewer assemblies to build, test, store and integrate",
    APART: "No harness holds two categories that config/segregation.json keeps apart "
    "(category_pairs_to_separate), judged by the category of the link type (config/types.json), "
    "else by the pin roles of the box connectors",
    PLUGS: "No harness plugs into more box connectors than the number you type (no default)",
    ONE_TYPE: "Power with power, CAN with CAN: each harness holds links of one interface type",
    SUBSYSTEM: "A harness does not cross a subsystem boundary unless one of its links does",
}
FILL_IN = ""  # the port of an end that the person wants as a connector to fill in
# the kind of a link to a block without models while the project names no kind for it: the
# person chooses (never a shipped kind such as FM by default, PRW-02)
KIND_TO_CHOOSE = ""

# how HDS knows the box connector of an end
BY_NAME = "name"  # the one connector of the device with the name of the link
CHOSEN = "chosen"  # the person chose it
TO_FILL_IN = "fill-in"  # the person chose a connector to fill in
ASK = "ask"  # the device has connectors, but none or several have the name: the person chooses
NO_DEVICE = "no-device"  # the block has no library device: a connector to fill in


def goal_name(goal: str, max_plugs: int | None = None) -> str:
    """The words of a goal (`At most 4 plugs per harness` once the number is known)."""
    if goal == PLUGS and max_plugs is not None:
        return f"At most {max_plugs} plugs per harness"
    return GOAL_NAMES.get(goal, goal)


@dataclass(frozen=True)
class Settings:
    """What the person asked for: the ticked goals in their order (the first one counts most),
    the most plugs of a harness (goal `plugs`; None: not typed, so that goal is not used), the
    same grouping for every model, one kind only (`model`; None: every model not built yet),
    and their own choices: box connectors (`ports`: (link, block) -> connector, `FILL_IN` for a
    connector to fill in), links to keep together (`together`) or alone (`alone`), and the kind
    of a link to a block without models (`kinds`)."""

    goals: tuple[str, ...] = ()
    max_plugs: int | None = None
    same_for_models: bool = True
    model: str | None = None
    ports: Mapping[tuple[str, str], str] = field(default_factory=dict)
    together: tuple[tuple[str, str], ...] = ()
    alone: frozenset[str] = frozenset()
    kinds: Mapping[str, str] = field(default_factory=dict)

    def used_goals(self) -> tuple[str, ...]:
        """The ticked goals that can be used: `plugs` only with a number, each goal once."""
        out = []
        for g in dict.fromkeys(self.goals):
            if g not in GOALS or (g == PLUGS and self.max_plugs is None):
                continue
            out.append(g)
        return tuple(out)

    def with_goals(self, goals: Sequence[str]) -> Settings:
        return Settings(
            tuple(goals),
            self.max_plugs,
            self.same_for_models,
            self.model,
            self.ports,
            self.together,
            self.alone,
            self.kinds,
        )


@dataclass(frozen=True)
class End:
    """One end of a link: its block, the library device of the block, the box connector (None:
    not known, a connector to fill in), how HDS knows it, the connectors the person can choose
    from and the pin roles of the box connector (lower case)."""

    block: str
    device: str | None
    connector: str | None
    how: str
    choices: tuple[str, ...] = ()
    roles: frozenset[str] = frozenset()
    # the other link at this block that the chosen connector is named for in the library
    named_for: str | None = None

    @property
    def plug(self) -> tuple[str, str] | None:
        """The box connector as (block, connector); None: a connector to fill in."""
        return None if self.connector is None else (self.block, self.connector)

    def plug_text(self) -> str:
        if self.connector is not None:
            return f"{self.block} {self.connector}"
        return f"{self.block} (to choose)" if self.how == ASK else f"{self.block} (to fill in)"


@dataclass(frozen=True)
class Ask:
    """A box connector that HDS cannot tell: the link `link` at the block `block`, whose
    library device `device` has the connectors `choices` (those with the name of the link
    first); `named`: the connectors with that name (several: the person picks one)."""

    link: str
    label: str
    block: str
    device: str
    choices: tuple[str, ...]
    named: tuple[str, ...] = ()
    chosen: str | None = None  # the person's answer (`FILL_IN`: a connector to fill in)
    # per choice, the connector with what the library says it is for (`J2: 28 V power out A`,
    # `J4: 28 V power camera (named for IF-5)`), in the order of `choices`
    texts: tuple[str, ...] = ()

    def choice_text(self, connector: str) -> str:
        for c, t in zip(self.choices, self.texts, strict=False):
            if c == connector:
                return t
        return connector

    @property
    def open(self) -> bool:
        return self.chosen is None

    def text(self) -> str:
        if self.named:
            return (
                f"{self.label}: {self.device} has {len(self.named)} connectors named for it "
                f"({', '.join(self.named)}): choose one"
            )
        return f"{self.label}: no connector of {self.device} has its name: choose one"


@dataclass(frozen=True)
class Link:
    """A link to plan: the interface, the kinds it still needs a harness of (`kinds`), its two
    ends, the categories of the link that the project keeps apart (those of its interface type,
    else of the pin roles of its box connectors: `typed` says which), and the subsystems of its
    two blocks (None: a block outside any subsystem)."""

    interface: Interface
    kinds: tuple[str, ...]
    ends: tuple[End, End]
    categories: frozenset[str] = frozenset()
    subsystems: frozenset[str | None] = frozenset()
    free: bool = False  # a link to a block without models: its kind can be chosen
    typed: bool = False  # the categories come from the category of the interface type (D5)
    category: str | None = None  # the category of the interface type, as config/types.json has it

    @property
    def id(self) -> str:
        return self.interface.id

    @property
    def label(self) -> str:
        return link_label(self.interface)

    @property
    def type(self) -> str:
        return self.interface.type

    @property
    def blocks(self) -> tuple[str, str]:
        return self.interface.ends


@dataclass(frozen=True)
class Built:
    """A link (or a kind of it) that harnesses build already: listed, not planned."""

    link: str
    label: str
    kind: str | None
    harnesses: tuple[str, ...]


@dataclass(frozen=True)
class Skipped:
    """A link that no kind needs (two flight blocks without a common model), with why."""

    link: str
    label: str
    why: str


@dataclass(frozen=True)
class Inputs:
    """Everything a proposal reads, worked out once: the links to plan, those built or left
    out, the questions about box connectors, the pairs of categories kept apart (None: not
    checked, `pairs_why` says why), the box connectors that built harnesses take, by (block,
    connector, kind), the kinds that take a box connector alone, and the harnesses of the
    folder by name with their kind (for the names of the new ones)."""

    links: tuple[Link, ...]
    built: tuple[Built, ...]
    skipped: tuple[Skipped, ...]
    asks: tuple[Ask, ...]
    pairs: tuple[tuple[str, str], ...] | None
    pairs_why: str
    taken_boxes: Mapping[tuple[str, str, str], str]
    alone_kinds: frozenset[str]
    harness_kinds: Mapping[str, str | None]
    kind_order: tuple[str, ...]


def _built_for(result: Verification | None, iid: str, kind: str | None) -> tuple[str, ...]:
    """The harnesses that build `iid` for `kind` (a link to a non-flight block: any)."""
    p = None if result is None else result.planned_of(iid)
    if p is None:
        return ()
    names: list[str] = []
    for st in p.shown(kind):
        names.extend(h.removesuffix(".yml") for h in st.harnesses if h not in names)
    return tuple(dict.fromkeys(names))


def any_kind(
    names: Mapping[str, str | None],
    result: Verification | None,
    kinds: Sequence[str],
    own: Sequence[str] = (),
) -> str | None:
    """The kind a link to a block without models gets when the person names none: the kind
    of most harnesses of the folder that build such links (the bench harnesses of a flatsat),
    else the first harness kind of the project's own types that is no model (`own`, such as
    Bench), else None: the person chooses (PRW-02)."""
    count: dict[str, int] = {}
    for p in () if result is None else result.planned:
        for st in p.states:
            if st.model not in kinds and st.harnesses:  # ANY: a link to a non-flight block
                for h in st.harnesses:
                    k = names.get(h.removesuffix(".yml"))
                    if k:
                        count[k] = count.get(k, 0) + 1
    if count:
        return max(sorted(count), key=lambda k: count[k])
    return own[0] if own else None


def _end(
    i: Interface,
    block: str,
    device: Device | None,
    settings: Settings,
    others_here: Sequence[Interface] = (),
) -> tuple[End, Ask | None]:
    """The end of the link `i` at `block`, and the question to ask when HDS cannot tell.
    `others_here`: the other links at `block`, to say which link a connector is named for."""
    if device is None:
        return End(block, None, None, NO_DEVICE), None
    named = tuple(
        e.connector
        for e in device.entries
        if i.name and same_name(e.connector_meta.interface, i.name)
    )
    others = tuple(c for c in device.connectors if c not in named)
    choices = (*named, *others)
    chosen = settings.ports.get((i.id, block))
    if chosen is not None and chosen != FILL_IN and chosen not in device.connectors:
        chosen = None  # a connector the device no longer has: asked again
    for_link = _named_for(device, others_here)
    ask = None
    if len(named) != 1 or chosen is not None:
        several = named if len(named) > 1 else ()
        texts = tuple(
            _choice_text(device, c, None if c in named else for_link.get(c)) for c in choices
        )
        ask = Ask(i.id, link_label(i), block, device.name, choices, several, chosen, texts)
    if chosen == FILL_IN:
        return End(block, device.name, None, TO_FILL_IN, choices), ask
    if chosen is not None:
        other = for_link.get(chosen) if chosen not in named else None
        roles = _roles(device, chosen)
        return End(block, device.name, chosen, CHOSEN, choices, roles, other), ask
    if len(named) == 1:
        return End(block, device.name, named[0], BY_NAME, choices, _roles(device, named[0])), ask
    return End(block, device.name, None, ASK, choices), ask


def _named_for(device: Device, links: Sequence[Interface]) -> dict[str, str]:
    """Connector -> the links of `links` whose names it has in the library (`IF-1, IF-2`: a
    connector may carry several links, decision D4; PRW-23)."""
    out: dict[str, list[str]] = {}
    for e in device.entries:
        for x in links:
            if x.name and same_name(e.connector_meta.interface, x.name):
                out.setdefault(e.connector, []).append(x.id)
    return {c: ", ".join(ids) for c, ids in out.items()}


def _choice_text(device: Device, connector: str, for_link: str | None) -> str:
    """`J2: 28 V power out A`, `J4: 28 V power camera (named for IF-5)`, or `J7`."""
    entry = next((e for e in device.entries if e.connector == connector), None)
    what = "" if entry is None else interface_text(entry.connector_meta.interface) or ""
    text = f"{connector}: {what}" if what else connector
    return f"{text} (named for {for_link})" if for_link else text


def _categories(
    category: str | None, ends: Sequence[End], kept: frozenset[str]
) -> tuple[frozenset[str], bool]:
    """The categories of a link that the project keeps apart, and whether they come from the
    category of its interface type (decision D5): the type's category when it has one, else the
    pin roles of the box connectors at its ends."""
    if category:
        return frozenset({category.casefold()} & kept), True
    return frozenset(r for e in ends for r in e.roles if r in kept), False


def _roles(device: Device, connector: str) -> frozenset[str]:
    entry = next((e for e in device.entries if e.connector == connector), None)
    if entry is None:
        return frozenset()
    return frozenset(
        m.role.strip().casefold() for m in entry.pin_meta.values() if m is not None and m.role
    )


def _kinds(
    diagram: Diagram,
    i: Interface,
    result: Verification | None,
    settings: Settings,
    default_any: str | None,
) -> tuple[tuple[str, ...], list[Built], str | None]:
    """The kinds the link still needs, the kinds built already, and why no kind needs it."""
    from hds.blocks import no_common_model_text

    need = diagram.needed_models(i)
    built: list[Built] = []
    one_model = settings.model is not None and diagram.types.model(settings.model) is not None
    if need is None:  # a link to a block without models: one harness of any kind
        if one_model:
            return (), built, None  # a model of the flight units: only the links it needs
        done = _built_for(result, i.id, None)
        if done:
            return (), [Built(i.id, link_label(i), None, done)], None
        kind = settings.kinds.get(i.id) or settings.model or default_any
        return (kind or KIND_TO_CHOOSE,), built, None
    if settings.model is not None and not one_model:
        return (), built, None  # a kind that is no model (TVAC): only links to test equipment
    if not need:
        return (), built, no_common_model_text(diagram, i)
    wanted = [m for m in need if settings.model is None or m == settings.model]
    if not wanted:
        return (), built, None  # the model shown does not need it
    open_ = []
    for m in wanted:
        done = _built_for(result, i.id, m)
        if done:
            built.append(Built(i.id, link_label(i), m, done))
        else:
            open_.append(m)
    return tuple(open_), built, None


def _subsystem(diagram: Diagram, block: str) -> str | None:
    b = diagram.block(block)
    return None if b is None else b.subsystem


def gather(
    diagram: Diagram,
    result: Verification | None,
    library: Library | None,
    settings: Settings,
    harness_kinds: Mapping[str, str | None],
    uses: Sequence[tuple[str, str | None, Sequence[BoxUse]]] = (),
    pairs: Sequence[Sequence[str]] | None = None,
    pairs_why: str = "",
) -> Inputs:
    """The inputs of a proposal: the links of `diagram` that still need a harness (`result`:
    `hds.block_verify.verify` of the folder), their ends from `library`, the box connectors
    that the harnesses of the folder take (`uses`: name, kind, `hds.drc.box_uses`), the
    category pairs kept apart (`pairs`; None: not checked, `pairs_why`)."""
    types = diagram.types
    kind_order = tuple(types.offered_kinds(k for k in harness_kinds.values() if k))
    own = [
        k.key
        for k in types.harness_kinds
        if not k.hidden and not k.shipped and types.model(k.key) is None
    ]
    default_any = any_kind(harness_kinds, result, kind_order, own)
    kept = frozenset(x.strip().casefold() for pair in pairs or () for x in pair)
    links: list[Link] = []
    built: list[Built] = []
    skipped: list[Skipped] = []
    asks: list[Ask] = []
    devices = {b.name: device_of(diagram, b.name, library) for b in diagram.blocks}
    for i in diagram.interfaces:
        if i.from_block == i.to_block:
            continue
        kinds, done, why = _kinds(diagram, i, result, settings, default_any)
        built.extend(done)
        if why is not None:
            skipped.append(Skipped(i.id, link_label(i), why))
        if not kinds:
            continue
        ends = _ends_of(diagram, i, devices, settings, asks)
        category = types.interface_category(i.type)
        cats, typed = _categories(category, ends, kept)
        subs = frozenset(_subsystem(diagram, b) for b in i.ends)
        free = diagram.needed_models(i) is None
        links.append(Link(i, kinds, (ends[0], ends[1]), cats, subs, free, typed, category))
    taken: dict[tuple[str, str, str], str] = {}
    for name, kind, box in uses:
        if kind is None:
            continue
        for device, connector, _cid in box:
            taken.setdefault((device, connector, kind), name.removesuffix(".yml"))
    alone = frozenset(k for k in kind_order if types.alone_on_box(k))
    clean_pairs = None
    if pairs is not None:
        clean_pairs = tuple((str(p[0]).strip(), str(p[1]).strip()) for p in pairs if len(p) == 2)
    return Inputs(
        tuple(links),
        tuple(built),
        tuple(skipped),
        tuple(asks),
        clean_pairs,
        pairs_why,
        taken,
        alone,
        dict(harness_kinds),
        kind_order,
    )


def _ends_of(
    diagram: Diagram,
    i: Interface,
    devices: Mapping[str, Device | None],
    settings: Settings,
    asks: list[Ask],
) -> list[End]:
    """The two ends of `i`; the questions they raise are added to `asks`."""
    ends = []
    for block in i.ends:
        here = [x for x in diagram.interfaces if x.id != i.id and block in x.ends]
        end, ask = _end(i, block, devices.get(block), settings, here)
        ends.append(end)
        if ask is not None:
            asks.append(ask)
    return ends


def link_order(iid: str) -> tuple[object, ...]:
    return tuple(natural_key(iid))


def wrong_choices(diagram: Diagram, library: Library | None, settings: Settings) -> list[str]:
    """What is wrong in the person's own choices of `settings` (a box connector the device does
    not have, a kind for a link that has models, links that cannot share a harness, a model no
    block is planned for), each as one sentence; empty: all can be taken. The Workbench offers
    only choices that can be taken; the command line refuses the others (PRW-10)."""
    out: list[str] = []
    types = diagram.types
    used = {m for b in diagram.blocks for m in b.models}
    if settings.model is not None and types.model(settings.model) is not None:
        if settings.model not in used:
            have = ", ".join(types.offered_models(used)) or "none"
            out.append(f"No block of the diagram is planned for {settings.model} (models: {have}).")
    for (link, block), conn in settings.ports.items():
        i = diagram.interface(link)
        if i is None:
            out.append(f"The block diagram has no interface {link}.")
            continue
        if block not in i.ends:
            out.append(f"{link} does not go to {block}: it joins {i.from_block} and {i.to_block}.")
            continue
        device = device_of(diagram, block, library)
        if conn == FILL_IN:
            continue
        if device is None:
            out.append(f"{block} names no library device, so it has no connector {conn}.")
        elif conn not in device.connectors:
            out.append(
                f"{block} ({device.name}) has no connector {conn}: give one of "
                f"{', '.join(device.connectors)}."
            )
    kinds = types.offered_kinds()
    for link, kind in settings.kinds.items():
        i = diagram.interface(link)
        if i is None:
            out.append(f"The block diagram has no interface {link}.")
        elif diagram.needed_models(i) is not None:
            out.append(
                f"{link} joins blocks with models: its harnesses take the kinds of their "
                "models, so --kind does not apply."
            )
        elif kind not in kinds:
            out.append(f"{kind} is no harness kind of the project: give one of {', '.join(kinds)}.")
    for a, b in settings.together:
        ia, ib = diagram.interface(a), diagram.interface(b)
        if ia is None or ib is None:
            out.append(f"The block diagram has no interface {a if ia is None else b}.")
            continue
        ka, kb = _kinds_of(diagram, ia, settings), _kinds_of(diagram, ib, settings)
        if ka is not None and kb is not None and not set(ka) & set(kb):
            out.append(
                f"{a} and {b} cannot share a harness: they need harnesses of different kinds "
                f"({', '.join(ka) or 'none'}; {', '.join(kb) or 'none'})."
            )
    return out


def _kinds_of(diagram: Diagram, i: Interface, settings: Settings) -> tuple[str, ...] | None:
    """The kinds a harness of `i` can have (None: not known yet, the person chooses)."""
    need = diagram.needed_models(i)
    if need is not None:
        return tuple(need)
    kind = settings.kinds.get(i.id) or settings.model
    return (kind,) if kind else None
