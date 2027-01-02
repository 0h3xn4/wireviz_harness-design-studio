# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Propose harnesses… (roadmap R222): `hds.proposal` and `blocks propose`.

The person ticks goals and puts them in order; HDS groups the links not built yet into
harnesses: an earlier goal counts more than all later ones, the score says what a later goal
lost and what meeting it costs. Rules every proposal keeps: one plug per box connector, one kind
per harness, redundant links apart, built links left as they are, a harness is one piece. A box
connector HDS cannot tell is asked, never guessed. Created harnesses hold end connectors and
sidecar fields only (CLAUDE.md rule 1). The devices and values are EXAMPLE data."""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

import pytest
import yaml

from hds.block_harness import make_harnesses, project_library
from hds.block_verify import verify
from hds.blocks import blocks_path, load_blocks, project_types
from hds.cli import main
from hds.connection_list import load_views
from hds.proposal import (
    FILL_IN,
    GOALS,
    Proposal,
    Settings,
    batch_rows,
    gather,
    goals_sentence,
    propose,
    propose_for,
    read_facts,
)
from hds.yaml_writer import HarnessDoc

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
# the box connectors at the PCDU that the flatsat harness W104 plugs into, which the names of
# the links do not tell (two PCDU connectors are named CAN bus). The power links find theirs by
# name: the library names PCDU J2 for both IF-1 and IF-2 (decision D4).
PCDU_PORTS = {
    ("IF-6", "PCDU"): "J5",
    ("IF-7", "PCDU"): "J6",
}


def _one_name_each(folder: Path) -> None:
    """The PCDU of `folder` as before decision D4: one interface name per connector, so that J2
    and J3 have the name of no link."""
    pcdu = folder / "library" / "PCDU.meta.yaml"
    text = pcdu.read_text(encoding="utf-8")
    for names, one in (
        ("    - 28 V power OBC\n    - 28 V power TRX\n", " 28 V power out A\n"),
        ("    - 28 V power ADCS\n    - 28 V power wheel\n", " 28 V power out B\n"),
    ):
        assert f"interface:\n{names}" in text
        text = text.replace(f"interface:\n{names}", f"interface:{one}")
    pcdu.write_text(text, encoding="utf-8")


@pytest.fixture
def plan(tmp_path: Path) -> Path:
    """The flatsat block diagram, config and library, with no harness: every link to plan."""
    folder = tmp_path / "flatsat"
    folder.mkdir()
    shutil.copy(FLATSAT / "system.blocks.yaml", folder)
    shutil.copytree(FLATSAT / "config", folder / "config")
    (folder / "config" / "proposal.json").unlink()  # the team's goals: tested on their own (D7)
    shutil.copytree(FLATSAT / "library", folder / "library")
    return folder


def _propose(folder: Path, **kw: object) -> Proposal:
    d = load_blocks(blocks_path(folder), project_types(folder / "config"))
    views = load_views(folder) if any(folder.glob("*.yml")) else []
    settings = Settings(**{"model": "Flatsat", "ports": PCDU_PORTS, **kw})  # type: ignore[arg-type]
    return propose_for(d, read_facts(folder, d, views), settings)


def _groups(p: Proposal) -> list[tuple[str, ...]]:
    return [r.links for r in p.rows]


# ---- R-PROP-01: the goals and their order ----
@pytest.mark.parametrize(
    ("goals", "groups"),
    [
        # no goal: one harness per link, and per box connector that links share
        (
            (),
            [
                ("IF-1", "IF-2"),
                ("IF-3", "IF-4"),
                ("IF-5",),
                ("IF-6",),
                ("IF-7",),
                ("IF-8",),
                ("IF-9",),
                ("IF-10",),
            ],
        ),
        (("fewest",), [tuple(f"IF-{n}" for n in range(1, 11))]),
        (
            ("apart", "fewest"),
            [("IF-1", "IF-2", "IF-3", "IF-4", "IF-5"), ("IF-6", "IF-7", "IF-8", "IF-9", "IF-10")],
        ),
        (
            ("apart", "one-type", "fewest"),
            [
                ("IF-1", "IF-2", "IF-3", "IF-4", "IF-5"),
                ("IF-6", "IF-7"),
                ("IF-8",),
                ("IF-9",),
                ("IF-10",),
            ],
        ),
        (
            ("apart", "plugs", "fewest"),
            [
                ("IF-1", "IF-2"),
                ("IF-3", "IF-4"),
                ("IF-5",),
                ("IF-6", "IF-7"),
                ("IF-8", "IF-10"),
                ("IF-9",),
            ],
        ),
    ],
)
def test_each_goal_order_gives_its_grouping(
    plan: Path, goals: tuple[str, ...], groups: list[tuple[str, ...]]
) -> None:
    p = _propose(plan, goals=goals, max_plugs=4)
    assert _groups(p) == groups
    assert {r.kind for r in p.rows} == {"Flatsat"}


def test_the_goals_of_the_flatsat_give_its_seven_harnesses(plan: Path) -> None:
    """Power and signals apart, one link type, at most 4 plugs, fewest: exactly W101 to W107."""
    p = _propose(plan, goals=("apart", "one-type", "plugs", "fewest"), max_plugs=4)
    real = []
    for n in range(101, 108):
        meta = yaml.safe_load((FLATSAT / f"W{n}.meta.yaml").read_text(encoding="utf-8"))
        real.append(tuple(meta["harness"]["implements"]))
    assert _groups(p) == real
    assert all(r.met for r in p.results)
    w101 = p.rows[0]
    assert w101.plugs == ("PCDU J2", "OBC J1", "TRX J1")
    assert any("IF-1 and IF-2 both pass PCDU J2" in w for w in w101.why)
    assert p.summary().startswith("7 harnesses; Power and signals apart: met")


def test_the_sentence_says_the_goals_in_their_order() -> None:
    s = Settings(("apart", "plugs", "fewest"), max_plugs=4)
    assert goals_sentence(s) == (
        "Power and signals apart first, then at most 4 plugs per harness, then fewest harnesses "
        "(the same harnesses for every model)."
    )
    assert goals_sentence(Settings()).startswith("No goal ticked")
    # the plugs goal without its number is not used, and the proposal says so
    assert Settings(("plugs", "fewest")).used_goals() == ("fewest",)


# ---- R-PROP-02: goals that pull against each other ----
def test_a_later_goal_says_what_it_lost_and_what_meeting_it_costs(plan: Path) -> None:
    p = _propose(plan, goals=("fewest", "apart"))
    assert p.count == 1
    apart = next(r for r in p.results if r.goal == "apart")
    assert not apart.met and "1 harness mixes" in apart.text
    assert apart.cost == (
        "Power and signals apart: meeting it costs 1 more harness, and Fewest harnesses comes "
        "first."
    )
    assert "mixes power" in " ".join(p.rows[0].problems)


def test_a_goal_that_a_box_connector_breaks_says_why(plan: Path) -> None:
    """At most 2 plugs: PCDU J2 feeds the OBC and the TRX, so its harness has 3 plugs."""
    p = _propose(plan, goals=("plugs", "fewest"), max_plugs=2)
    first = p.rows[0]
    assert first.links == ("IF-1", "IF-2") and "3 plugs: more than 2" in first.problems
    plugs = next(r for r in p.results if r.goal == "plugs")
    assert not plugs.met and "it cannot be met here" in plugs.cost


def test_compare_gives_the_swapped_orders(plan: Path) -> None:
    from hds.proposal import alternatives

    d = load_blocks(blocks_path(plan), project_types(plan / "config"))
    facts = read_facts(plan, d, [])
    s = Settings(("fewest", "apart", "one-type"), model="Flatsat", ports=PCDU_PORTS)
    inputs = gather(d, facts.result, facts.library, s, {}, (), facts.pairs, facts.pairs_why)
    got = alternatives(inputs, s, d)
    assert [p.settings.used_goals() for p in got] == [
        ("fewest", "apart", "one-type"),
        ("apart", "fewest", "one-type"),
        ("fewest", "one-type", "apart"),
    ]
    assert [p.count for p in got] == [1, 2, 1]


# ---- R-PROP-03: rules every proposal keeps ----
def test_a_box_connector_is_asked_never_guessed(plan: Path) -> None:
    _one_name_each(plan)
    p = _propose(plan, goals=("fewest",), ports={})
    asked = {(a.link, a.block): a for a in p.asks}
    assert set(asked) == {(f"IF-{n}", "PCDU") for n in (1, 2, 3, 4, 6, 7)}
    can = asked[("IF-6", "PCDU")]
    assert can.named == ("J5", "J6") and can.choices[:2] == ("J5", "J6") and can.open
    # both are named for this link: neither choice says "named for" the other CAN link
    assert can.choice_text("J5") == "J5: CAN bus" and can.choice_text("J6") == "J6: CAN bus"
    assert "no connector of PCDU has its name" in asked[("IF-1", "PCDU")].text()
    # until chosen, the end is a connector to fill in, and the row says what to choose
    row = p.rows[0]
    assert "PCDU (to fill in, IF-1)" in row.plugs and "PCDU (to fill in, IF-2)" in row.plugs
    assert any(n.startswith("choose the PCDU connector of IF-1") for n in row.problems)
    # chosen: no longer open, and the answer is kept
    p2 = _propose(plan, goals=("fewest",), ports={("IF-6", "PCDU"): "J5"})
    chosen = next(a for a in p2.asks if a.link == "IF-6")
    assert chosen.chosen == "J5" and not chosen.open


def test_redundant_links_never_share_a_harness(plan: Path) -> None:
    """IF-12 and IF-14 are a redundant pair at the PCDU (the bench links, kind Bench)."""
    p = _propose(plan, goals=("fewest",), model="Bench")
    for r in p.rows:
        assert not {"IF-12", "IF-14"} <= set(r.links), r
    assert all(r.kind == "Bench" for r in p.rows)
    # put together by the person: allowed, and the row says so
    pinned = _propose(plan, goals=("fewest",), model="Bench", together=(("IF-12", "IF-14"),))
    row = next(r for r in pinned.rows if "IF-12" in r.links)
    assert "IF-14" in row.links and any("redundant pair" in x for x in row.problems)


def test_built_links_are_left_as_they_are() -> None:
    p = _propose(FLATSAT, goals=("fewest",), model=None)
    assert p.rows == ()
    assert {b.link for b in p.built} == {f"IF-{n}" for n in range(1, 17)}
    assert next(b for b in p.built if b.link == "IF-1").harnesses == ("W101",)


def test_a_box_connector_that_a_built_harness_takes_unticks_the_row(plan: Path) -> None:
    for suffix in (".yml", ".meta.yaml"):
        shutil.copy(FLATSAT / f"W103{suffix}", plan)  # IF-5 on PCDU J4
    text = blocks_path(plan).read_text(encoding="utf-8")
    text += "- {id: IF-17, from: PCDU, to: CAMERA, name: 28 V power camera, type: power}\n"
    blocks_path(plan).write_text(text, encoding="utf-8")
    p = _propose(plan, goals=())
    row = next(r for r in p.rows if "IF-17" in r.links)
    assert not row.tick
    assert "PCDU J4 is plugged by W103 (Flatsat) already: add IF-17 to W103 instead" in (
        row.problems
    )
    assert "IF-5" in {b.link for b in p.built}


def test_a_harness_is_one_piece_and_kinds_do_not_mix(tmp_path: Path) -> None:
    folder = tmp_path / "p"
    folder.mkdir()
    blocks_path(folder).write_text(
        "format: 1\ntitle: t\nblocks:\n"
        "  A: {type: flight, models: [FM, EM]}\n"
        "  B: {type: flight, models: [FM, EM]}\n"
        "  C: {type: flight, models: [FM]}\n"
        "  D: {type: flight, models: [FM, EM]}\n"
        "  E: {type: flight, models: [FM, EM]}\n"
        "interfaces:\n"
        "- {id: IF-1, from: A, to: B, type: power}\n"
        "- {id: IF-2, from: B, to: C, type: power}\n"
        "- {id: IF-3, from: D, to: E, type: power}\n",
        encoding="utf-8",
    )
    d = load_blocks(blocks_path(folder), project_types(None))
    p = propose(d, None, None, Settings(("fewest",)), {})
    got = [(r.kind, r.links) for r in p.rows]
    # FM: A-B-C in one, D-E apart (they share no block); EM: C has no EM model
    assert got == [
        ("FM", ("IF-1", "IF-2")),
        ("FM", ("IF-3",)),
        ("EM", ("IF-1",)),
        ("EM", ("IF-3",)),
    ]
    assert [r.name for r in p.rows] == ["harness-1", "harness-2", "harness-3", "harness-4"]
    per_model = propose(d, None, None, Settings(("fewest",), same_for_models=False), {})
    assert [(r.kind, r.links) for r in per_model.rows] == got


def test_pins_keep_links_alone_or_together(plan: Path) -> None:
    alone = _propose(plan, goals=("apart", "fewest"), alone=frozenset({"IF-5"}))
    assert ("IF-5",) in _groups(alone)
    assert ("IF-1", "IF-2", "IF-3", "IF-4") in _groups(alone)
    together = _propose(plan, goals=(), together=(("IF-8", "IF-10"),))
    row = next(r for r in together.rows if "IF-8" in r.links)
    assert row.links == ("IF-8", "IF-10") and "you put IF-8 with IF-10" in row.why


def test_the_same_settings_give_the_same_proposal(plan: Path) -> None:
    a = _propose(plan, goals=("plugs", "fewest", "apart"), max_plugs=5)
    b = _propose(plan, goals=("plugs", "fewest", "apart"), max_plugs=5)
    assert a == b


def test_apart_without_a_reviewed_segregation_file_is_not_checked(plan: Path) -> None:
    (plan / "config" / "segregation.json").unlink()
    p = _propose(plan, goals=("apart", "fewest"))
    assert p.count == 1
    apart = next(r for r in p.results if r.goal == "apart")
    # neither met nor not met: the score says so, and the JSON value is null (PRW-01)
    assert not apart.met and apart.unchecked and apart.cost == ""
    assert apart.text.startswith("Power and signals apart: not checked (")
    assert "config/segregation.json does not exist" in apart.text
    assert apart.to_dict()["value"] is None
    assert "Power and signals apart: met" not in p.summary()


# ---- R-PROP-04: the harnesses created from a proposal ----
def test_the_created_harnesses_hold_their_ends_and_pass_the_rules(plan: Path) -> None:
    d = load_blocks(blocks_path(plan), project_types(plan / "config"))
    p = _propose(plan, goals=("apart", "one-type", "plugs", "fewest"), max_plugs=4)
    made = make_harnesses(d, plan, batch_rows(p.rows), project_library(plan))
    assert [m.path.name for m in made] == [f"harness-{n}.yml" for n in range(1, 8)]
    doc = HarnessDoc.load(plan / "harness-4.yml")
    assert doc.meta.harness.kind == "Flatsat" and doc.meta.harness.implements == ("IF-6", "IF-7")
    ends = sorted((m.mates_device, m.mates_connector) for m in doc.meta.connectors.values())
    assert ends == [("ADCS", "J2"), ("OBC", "J2"), ("PCDU", "J5"), ("PCDU", "J6")]
    raw = yaml.safe_load((plan / "harness-4.yml").read_text(encoding="utf-8"))
    assert set(raw) == {"connectors"}  # pure WireViz, no wire (rule 1, rule 3)
    result = verify(d, load_views(plan))
    codes = {f.code for f in result.findings}
    assert not codes & {"box-connector-shared", "redundant-shared", "claimed-twice"}
    # proposed again: everything is built now
    again = _propose(plan, goals=("fewest",))
    assert again.rows == () and len(again.built) == 10


def test_an_end_to_fill_in_beside_box_connectors_of_the_same_device(plan: Path) -> None:
    """IF-1 on PCDU J2, IF-2 at the PCDU as a connector to fill in: the one harness has both."""
    d = load_blocks(blocks_path(plan), project_types(plan / "config"))
    ports = {("IF-1", "PCDU"): "J2", ("IF-2", "PCDU"): FILL_IN}
    p = _propose(plan, goals=(), ports=ports, together=(("IF-1", "IF-2"),))
    row = next(r for r in p.rows if "IF-1" in r.links)
    assert row.plugs == ("PCDU J2", "OBC J1", "TRX J1", "PCDU (to fill in, IF-2)")
    make_harnesses(d, plan, batch_rows([row]), project_library(plan))
    doc = HarnessDoc.load(plan / f"{row.name}.yml")
    pcdu = sorted(c for c, m in doc.meta.connectors.items() if m.mates_device == "PCDU")
    assert pcdu == ["PCDU", "PCDU_J2"]
    assert doc.meta.connectors["PCDU"].interface == "28 V power TRX"


# ---- R-PROP-08: the first-time walk (audit PRW, roadmap R222) ----
def test_links_to_test_equipment_take_the_bench_kind_of_the_project(plan: Path) -> None:
    """PRW-02: never the shipped kind FM by default; the project's own kind for bench cables."""
    p = _propose(plan, goals=("fewest",), model=None)
    bench = [r for r in p.rows if r.free_kind]
    assert bench and {r.kind for r in bench} == {"Bench"}
    assert {i for r in bench for i in r.links} == {f"IF-{n}" for n in range(11, 17)}
    assert not any(r.free_kind for r in p.rows if r.kind == "Flatsat")


def _bare(tmp_path: Path) -> Path:
    folder = tmp_path / "bare"
    folder.mkdir()
    blocks_path(folder).write_text(
        "format: 1\ntitle: t\nblocks:\n"
        "  PSU: {type: flight, models: [EM]}\n"
        "  CPU: {type: flight, models: [EM]}\n"
        "  TESTER: {type: egse}\n"
        "interfaces:\n"
        "- {id: IF-1, from: PSU, to: CPU, name: CPU power, type: power}\n"
        "- {id: IF-2, from: PSU, to: CPU, name: CPU TM, type: data}\n"
        "- {id: IF-3, from: TESTER, to: CPU, name: debug, type: data}\n",
        encoding="utf-8",
    )
    return folder


def test_a_kind_the_project_does_not_name_is_chosen_not_guessed(tmp_path: Path) -> None:
    folder = _bare(tmp_path)
    d = load_blocks(blocks_path(folder), project_types(None))
    p = propose(d, None, None, Settings(("fewest",)), {})
    row = next(r for r in p.rows if "IF-3" in r.links)
    assert row.kind is None and not row.tick and row.free_kind
    assert row.links == ("IF-3",)  # never with the EM flight links
    assert any(x.startswith("choose the kind of this harness: IF-3") for x in row.problems)
    chosen = propose(d, None, None, Settings(("fewest",), kinds={"IF-3": "TVAC"}), {})
    row = next(r for r in chosen.rows if "IF-3" in r.links)
    assert row.kind == "TVAC" and row.tick
    # no library device: a connector to fill in per link, and a note says why (PRW-13)
    em = next(r for r in p.rows if r.kind == "EM")
    assert em.plugs == (
        "PSU (to fill in, IF-1)",
        "CPU (to fill in, IF-1)",
        "PSU (to fill in, IF-2)",
        "CPU (to fill in, IF-2)",
    )
    assert any(n.startswith("CPU, PSU, TESTER have no library device") for n in p.notes)


def test_an_end_not_known_counts_one_plug_per_link(plan: Path) -> None:
    """PRW-03: the worst case, so that a limit met now stays met once the connectors are
    chosen; Create writes one connector to fill in per link."""
    p = _propose(plan, goals=("one-type", "fewest"), ports={})
    can = next(r for r in p.rows if r.links == ("IF-6", "IF-7"))
    assert can.plugs == ("OBC J2", "ADCS J2", "PCDU (to fill in, IF-6)", "PCDU (to fill in, IF-7)")
    d = load_blocks(blocks_path(plan), project_types(plan / "config"))
    make_harnesses(d, plan, batch_rows([can]), project_library(plan))
    doc = HarnessDoc.load(plan / f"{can.name}.yml")
    pcdu = {c: m.interface for c, m in doc.meta.connectors.items() if m.mates_device == "PCDU"}
    assert pcdu == {"PCDU": "CAN bus", "PCDU_2": "CAN bus"}
    # one pin for each line of the CAN bus type (CAN_H, CAN_L, GND), no longer one (V645-B-01)
    assert doc.connectors["PCDU"]["pins"] == [1, 2, 3]


def test_the_box_connector_choices_say_what_they_are_for(plan: Path) -> None:
    """PRW-05: each choice says what the library names it for; a connector named for another
    link is kept but the row says to check it."""
    _one_name_each(plan)
    p = _propose(plan, goals=(), ports={})
    ask = next(a for a in p.asks if a.link == "IF-1")
    assert ask.choice_text("J2") == "J2: 28 V power out A"
    assert ask.choice_text("J4") == "J4: 28 V power camera (named for IF-5)"
    wrong = _propose(plan, goals=(), ports={("IF-1", "PCDU"): "J4"})
    row = next(r for r in wrong.rows if "IF-1" in r.links)
    assert "PCDU J4 of IF-1 is named for IF-5 in the library: check the choice" in row.problems


def _no_type_categories(folder: Path) -> None:
    """The types of `folder` without the categories of the flatsat (decision D5): the pin roles
    of the box connectors decide."""
    types = folder / "config" / "types.json"
    text = types.read_text(encoding="utf-8")
    for name in ("signal", "power"):
        text = text.replace(f', "category": "{name}"', "")
    assert '"category"' not in text
    types.write_text(text, encoding="utf-8")


def test_apart_with_box_connectors_to_choose_is_met_only_as_far_as_known(plan: Path) -> None:
    _no_type_categories(plan)
    p = _propose(plan, goals=("apart", "fewest"), ports={})
    apart = next(r for r in p.results if r.goal == "apart")
    assert apart.text.startswith("Power and signals apart: met as far as known (")
    assert "a box connector to choose or to fill in" in apart.text


def test_the_category_of_a_link_type_keeps_power_and_signals_apart(plan: Path) -> None:
    """D5: the flatsat types say power and signal, so *apart* is judged before any box
    connector is known, and even without a library."""
    shutil.rmtree(plan / "library")
    (plan / "config" / "library.json").unlink(missing_ok=True)
    p = _propose(plan, goals=("apart", "fewest"), ports={})
    apart = next(r for r in p.results if r.goal == "apart")
    assert apart.text == "Power and signals apart: met" and not apart.unchecked
    power = {f"IF-{n}" for n in (1, 2, 3, 4, 5, 12, 13, 14)}
    signal = {f"IF-{n}" for n in range(6, 11)}  # CAN bus, data, SpaceWire
    groups = [set(r.links) for r in p.rows]
    assert not any(g & power and g & signal for g in groups)
    assert any(len(g & power) > 1 for g in groups)  # fewest still puts power with power
    # without the categories of the types and without a library, it cannot be judged
    _no_type_categories(plan)
    q = _propose(plan, goals=("apart", "fewest"), ports={})
    assert next(r for r in q.results if r.goal == "apart").unchecked


def test_nothing_to_propose_says_so_and_judges_no_goal() -> None:
    p = _propose(FLATSAT, goals=("apart", "fewest"), model=None)
    assert p.summary() == "Nothing to propose: every link is built (16, see Built already)."
    assert "met" not in p.text().split("Score:", 1)[1]
    assert "To choose" not in p.text()


def test_the_most_plugs_without_its_goal_says_it_is_not_used(plan: Path) -> None:
    p = _propose(plan, goals=("fewest",), max_plugs=4)
    assert "The most plugs (4) is not used: tick At most N plugs per harness." in p.notes


def test_the_first_name_numbers_the_proposed_harnesses(plan: Path) -> None:
    """PRW-13, R227: W101 and the next numbers, the ticked rows first, no file overwritten."""
    from dataclasses import replace as changed

    from hds.proposal import first_names

    p = _propose(plan, goals=())
    rows = list(p.rows)
    rows[1] = changed(rows[1], tick=False)
    names = first_names(rows, "W101", {"w103"})
    assert len(rows) == 8
    assert names[0] == "W101" and names[1] == "W109"  # the unticked row last
    assert names[2:] == ["W102", "W104", "W105", "W106", "W107", "W108"]
    with pytest.raises(ValueError, match="no number at its end"):
        first_names(rows, "FS", set())
    with pytest.raises(ValueError, match="has a harness W103 already"):
        first_names(rows, "W103", {"w103"})


# ---- R-PROP-05: the command line ----
def _ports_args() -> list[str]:
    return [
        a
        for (link, block), conn in PCDU_PORTS.items()
        for a in ("--port", f"{link}:{block}={conn}")
    ]


def test_cli_propose_prints_writes_nothing_and_creates(
    plan: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = ["blocks", "propose", str(plan), "--goals", "apart,one-type,plugs,fewest"]
    args += ["--max-plugs", "4", "--model", "Flatsat", *_ports_args()]
    assert main(args) == 0
    out = capsys.readouterr().out
    assert out.startswith("Power and signals apart first, then one link type per harness")
    assert "harness-1  Flatsat  IF-1, IF-2" in out
    assert "    plugs (3): PCDU J2, OBC J1, TRX J1" in out
    assert "Score: 7 harnesses; Power and signals apart: met" in out
    assert not list(plan.glob("*.yml"))  # nothing written without --create
    assert main([*args, "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert [h["links"] for h in data["harnesses"]][0] == ["IF-1", "IF-2"]
    assert data["goals"] == ["apart", "one-type", "plugs", "fewest"]
    assert main([*args, "--create"]) == 0
    out = capsys.readouterr().out
    assert "wrote" in out and (plan / "harness-7.yml").is_file()
    assert main(args) == 0
    assert "Built already: IF-1 PCDU - OBC (28 V power OBC) (Flatsat: harness-1)" in (
        capsys.readouterr().out
    )


def test_cli_propose_asks_for_box_connectors(
    plan: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["blocks", "propose", str(plan), "--model", "Flatsat"]) == 0
    out = capsys.readouterr().out
    assert "To choose (--port LINK:BLOCK=CONNECTOR" in out
    assert "IF-6 OBC - PCDU (CAN bus): PCDU has 2 connectors named for it (J5, J6)" in out


@pytest.mark.parametrize(
    "extra",
    [
        ["--goals", "fastest"],
        ["--goals", "plugs"],  # no --max-plugs
        ["--max-plugs", "0"],
        ["--port", "IF-1PCDU=J2"],
        ["--together", "IF-1"],
        ["--alone", "IF-99"],
        ["--model", "XX"],
        ["--kind", "IF-11"],
        # PRW-10: a choice that cannot be taken is refused, not dropped without a word
        ["--port", "IF-1:PCDU=J9"],
        ["--port", "IF-1:TRX=J1"],
        ["--kind", "IF-11=XYZ"],
        ["--kind", "IF-1=Bench"],
        ["--together", "IF-1,IF-13", "--kind", "IF-13=Bench"],
        ["--model", "EM"],
        ["--first-name", "FS"],
    ],
)
def test_cli_propose_refuses_a_wrong_option(plan: Path, extra: list[str]) -> None:
    assert main(["blocks", "propose", str(plan), *extra]) == 2
    assert not list(plan.glob("*.yml"))


def test_every_goal_has_words_and_a_tip() -> None:
    from hds.proposal import GOAL_NAMES, GOAL_TIPS

    assert set(GOAL_NAMES) == set(GOAL_TIPS) == set(GOALS)


# ---- R-PROP-06: speed ----
def test_a_dense_diagram_of_150_links_is_proposed_quickly(tmp_path: Path) -> None:
    """150 links between 40 blocks (a hub with many links): every goal and its costs in well
    under the time a person notices; the window runs it in a worker besides."""
    lines = ["format: 1", "title: dense", "subsystems:"]
    lines += [f"  S{i}: {{}}" for i in range(6)]
    lines += ["blocks:"]
    lines += [f"  U{b}: {{type: flight, models: [FM, EM], subsystem: S{b % 6}}}" for b in range(40)]
    lines += ["interfaces:"]
    for k in range(150):
        a = 0 if k % 5 < 2 else (k * 7) % 40
        c = (k * 13 + 1) % 40
        c = c if c != a else (a + 1) % 40
        t = ("power", "data", "can")[k % 3]
        lines.append(f"- {{id: IF-{k + 1}, from: U{a}, to: U{c}, type: {t}}}")
    folder = tmp_path / "dense"
    folder.mkdir()
    blocks_path(folder).write_text("\n".join(lines) + "\n", encoding="utf-8")
    d = load_blocks(blocks_path(folder), project_types(None))
    start = time.perf_counter()
    p = propose(
        d, None, None, Settings(("fewest", "plugs", "one-type", "subsystem"), max_plugs=6), {}
    )
    took = time.perf_counter() - start
    assert sum(len(r.links) for r in p.rows) == 300  # each link once per model
    assert took < 10.0, took  # about 0.6 s on a laptop; CI runners are slower


def test_cli_propose_first_name(plan: Path, capsys: pytest.CaptureFixture[str]) -> None:
    args = ["blocks", "propose", str(plan), "--model", "Flatsat", "--first-name", "W101"]
    assert main([*args, "--create"]) == 0
    assert "W101  Flatsat  IF-1" in capsys.readouterr().out
    assert sorted(p.stem for p in plan.glob("*.yml")) == [f"W1{n:02d}" for n in range(1, 9)]
