# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Redundant pairs of links (roadmap R72): `redundant_with` on an interface of
`system.blocks.yaml` names the other link of a nominal and redundant pair, read both ways.
`blocks check` warns about a partner that is not there (`redundant-unknown`); `blocks verify`,
the System tab Check and `drc --project` warn (`redundant-shared`) when both links are built in
one harness or pass one box connector for the same model. Nothing else is judged (rule 5).

The devices and connectors are EXAMPLE data (tests/fixtures/project), not a real design."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import jsonschema
import pytest
import yaml

from hds import block_edit, schema
from hds.block_verify import redundant_shared, verify
from hds.blocks import FILE_NAME, BlocksError, Diagram, dump_blocks, load_blocks
from hds.cli import main
from hds.connection_list import load_views

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "tests" / "fixtures" / "project"
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"

PLAN = """\
format: 1
title: Redundant pairs (EXAMPLE)
blocks:
  OBC: {type: flight, models: [FM, EM]}
  PCDU: {type: flight, models: [FM, EM]}
  Payload: {type: flight, models: [FM]}
  EGSE: {type: egse}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power, redundant_with: IF-2}
- {id: IF-2, from: OBC, to: PCDU, name: CAN bus, type: data}
- {id: IF-3, from: OBC, to: Payload, name: RS422 data, type: data}
- {id: IF-4, from: Payload, to: PCDU, name: 28V power, type: power}
- {id: IF-5, from: EGSE, to: OBC, name: Test UART, type: data}
- {id: IF-6, from: OBC, to: Payload, name: RS422 data redundant, type: data}
"""


def _diagram(text: str = PLAN) -> Diagram:
    from hds.blocks import Diagram as D

    return D.from_dict(yaml.safe_load(text))


def _head(folder: Path, name: str, head: str) -> None:
    meta = folder / f"{name}.meta.yaml"
    meta.write_text(head + "\n" + meta.read_text(encoding="utf-8"), "utf-8")


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """W001 FM builds IF-1 and IF-2 (tied by name); W003 FM is tied to IF-3 and IF-4."""
    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    _head(folder, "W001", "harness: {kind: FM}")
    _head(folder, "W003", "harness: {kind: FM, implements: [IF-3, IF-4]}")
    _head(folder, "W004", "harness: {kind: EM}")
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    return folder


# ---- the file key -------------------------------------------------------------------------------
def test_the_key_is_read_both_ways_and_written_back_as_it_was() -> None:
    d = _diagram()
    assert d.interface("IF-1").redundant_with == "IF-2"  # type: ignore[union-attr]
    assert d.redundant_partners("IF-1") == ("IF-2",)
    assert d.redundant_partners("IF-2") == ("IF-1",)  # read both ways
    assert d.redundant_partners("IF-3") == ()
    assert [(a.id, b.id) for a, b in d.redundant_pairs()] == [("IF-1", "IF-2")]
    text = dump_blocks(d)
    assert "redundant_with: IF-2" in text
    assert _diagram(text) == d
    # a file without the key is the file as before
    plain = PLAN.replace(", redundant_with: IF-2", "")
    assert "redundant_with" not in dump_blocks(_diagram(plain))


def test_a_partner_must_be_an_id() -> None:
    with pytest.raises(BlocksError, match=r"interfaces\[0\].redundant_with: give the id"):
        _diagram(PLAN.replace("redundant_with: IF-2", "redundant_with: 'IF 2'"))
    with pytest.raises(BlocksError, match=r"interfaces\[0\].redundant_with: give a name"):
        _diagram(PLAN.replace("redundant_with: IF-2", "redundant_with: 7"))


def test_check_warns_about_a_partner_that_is_not_there() -> None:
    d = _diagram(PLAN.replace("redundant_with: IF-2", "redundant_with: IF-9"))
    found = [(p.severity, p.code, p.target) for p in d.check() if p.code == "redundant-unknown"]
    assert found == [("warning", "redundant-unknown", "IF-1")]
    assert d.redundant_partners("IF-1") == () and d.redundant_pairs() == ()
    me = _diagram(PLAN.replace("redundant_with: IF-2", "redundant_with: IF-1"))
    assert [p.message for p in me.check() if p.code == "redundant-unknown"] == [
        "redundant_with names the link itself; name the other link of the pair."
    ]
    assert not [p for p in _diagram().check() if p.code == "redundant-unknown"]


def test_the_schema_knows_the_key_and_the_flatsat_uses_it() -> None:
    data = yaml.safe_load((FLATSAT / FILE_NAME).read_text(encoding="utf-8"))
    jsonschema.validate(data, schema.blocks_schema())
    flatsat = load_blocks(FLATSAT / FILE_NAME)
    assert flatsat.redundant_partners("IF-12") == ("IF-14",)
    bad = {**data, "interfaces": [{**data["interfaces"][0], "redundant_with": "IF 2"}]}
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(bad, schema.blocks_schema())


# ---- the edits ----------------------------------------------------------------------------------
def test_mark_puts_the_key_on_a_link_that_has_none_and_keeps_other_pairs() -> None:
    d = _diagram()
    d2 = d.mark_redundant("IF-3", "IF-6")
    assert d2.interface("IF-3").redundant_with == "IF-6"  # type: ignore[union-attr]
    assert d2.redundant_partners("IF-1") == ("IF-2",)  # the other pair stays
    assert d2.mark_redundant("IF-6", "IF-3") == d2  # already a pair, either way round
    # IF-1 holds a key: the key goes on IF-4
    d3 = d2.mark_redundant("IF-1", "IF-4")
    assert d3.interface("IF-4").redundant_with == "IF-1"  # type: ignore[union-attr]
    assert d3.redundant_partners("IF-1") == ("IF-2", "IF-4")
    # both name another partner: refused, nothing is lost
    with pytest.raises(BlocksError, match="take one of these pairs apart first"):
        d3.mark_redundant("IF-1", "IF-3")
    for a, b in (("IF-1", "IF-1"), ("IF-1", "IF-99")):
        with pytest.raises(BlocksError):
            d.mark_redundant(a, b)


def test_unmark_takes_one_pair_or_every_pair_of_a_link_apart() -> None:
    d = _diagram().mark_redundant("IF-4", "IF-1")
    assert d.unmark_redundant("IF-2", "IF-1").redundant_partners("IF-1") == ("IF-4",)
    assert d.unmark_redundant("IF-1").redundant_pairs() == ()
    assert d.unmark_redundant("IF-3") == d
    with pytest.raises(BlocksError):
        d.unmark_redundant("IF-99")


def test_a_deleted_link_or_block_leaves_no_partner_behind() -> None:
    d = _diagram()
    assert d.remove("IF-2").interface("IF-1").redundant_with is None  # type: ignore[union-attr]
    gone = d.mark_redundant("IF-3", "IF-4").remove("Payload")  # IF-3, IF-4, IF-6 go
    assert [(a.id, b.id) for a, b in gone.redundant_pairs()] == [("IF-1", "IF-2")]
    assert not [p for p in d.remove("IF-2").check() if p.code == "redundant-unknown"]


def test_a_pasted_pair_stays_a_pair_of_the_pasted_links() -> None:
    d = block_edit.placed(_diagram())
    out, names = d.paste(d.part(["OBC", "PCDU"]), 0, 400)
    assert names == ["OBC 2", "PCDU 2"]
    new = [i for i in out.interfaces if i.from_block == "OBC 2"]
    assert [(i.id, i.redundant_with) for i in new] == [("IF-7", "IF-8"), ("IF-8", None)]
    # a pasted link whose partner was not copied is not paired with the original
    out2, _ = d.paste(d.part(["OBC", "PCDU"]).remove("IF-2"), 0, 400)
    assert out2.interfaces[-1].redundant_with is None
    assert out2.redundant_pairs() == d.redundant_pairs()


def test_add_copies_can_mark_the_copied_links_as_redundant() -> None:
    d = block_edit.placed(_diagram(PLAN.replace(", redundant_with: IF-2", "")))
    out, names, ids = block_edit.add_copies(d, "Payload", ["Payload-R"], redundant=True)
    assert names == ["Payload-R"]
    assert [(i.id, i.redundant_with) for i in out.interfaces if i.id in ids] == [
        ("IF-7", "IF-3"),
        ("IF-8", "IF-4"),
        ("IF-9", "IF-6"),
    ]
    plain, _, ids = block_edit.add_copies(d, "Payload", ["Payload-R"])  # off by default
    assert plain.redundant_pairs() == ()


# ---- the warning --------------------------------------------------------------------------------
def _verify(folder: Path):  # type: ignore[no-untyped-def]
    d = load_blocks(folder / FILE_NAME)
    return d, verify(d, load_views(folder))


def _shared(result) -> list[tuple[str, str]]:  # type: ignore[no-untyped-def]
    return [(f.target, f.message) for f in result.findings if f.code == "redundant-shared"]


def test_both_links_in_one_harness_give_the_warning(project: Path) -> None:
    _, result = _verify(project)
    assert _shared(result) == [
        (
            "IF-1 / IF-2",
            "IF-1 and IF-2 are a redundant pair and both are built in W001 (FM): one failure "
            "there takes out both sides.",
        )
    ]
    f = next(f for f in result.findings if f.code == "redundant-shared")
    assert f.severity == "warning" and not result.errors


def test_both_links_through_one_box_connector_name_it(project: Path) -> None:
    text = (project / FILE_NAME).read_text(encoding="utf-8")
    text = text.replace(", redundant_with: IF-2", "").replace(
        "name: RS422 data, type: data}", "name: RS422 data, type: data, redundant_with: IF-4}"
    )
    (project / FILE_NAME).write_text(text, encoding="utf-8")
    meta = project / "W003.meta.yaml"
    old = "X10: {mates_device: Payload, mates_connector: J2,"
    new = "X10: {mates_device: Payload, mates_connector: J1,"
    meta.write_text(meta.read_text(encoding="utf-8").replace(old, new), "utf-8")
    _, result = _verify(project)
    assert _shared(result) == [
        (
            "IF-3 / IF-4",
            "IF-3 and IF-4 are a redundant pair and both pass Payload J1 in W003 (FM): one "
            "failure there takes out both sides.",
        )
    ]
    # two harnesses through one box connector: named without "in"
    d = load_blocks(project / FILE_NAME)
    planned = verify(d, load_views(project)).planned
    p3, p4 = (p for p in planned if p.interface.id in ("IF-3", "IF-4"))
    from dataclasses import replace

    apart = [
        replace(p3, states=(replace(p3.states[0], harnesses=("W003.yml",)),)),
        replace(p4, states=(replace(p4.states[0], harnesses=("W009.yml",)),)),
    ]
    assert [f.message for f in redundant_shared(d, apart)] == [
        "IF-3 and IF-4 are a redundant pair and both pass Payload J1 (FM): one failure there "
        "takes out both sides."
    ]


def test_a_pair_built_apart_or_not_built_gives_no_warning(project: Path) -> None:
    text = (project / FILE_NAME).read_text(encoding="utf-8")
    text = text.replace(", redundant_with: IF-2", "").replace(
        "name: RS422 data, type: data}", "name: RS422 data, type: data, redundant_with: IF-5}"
    )
    (project / FILE_NAME).write_text(text, encoding="utf-8")
    _, result = _verify(project)  # IF-3 by W003 (FM), IF-5 by W004 (any): nothing shared
    assert _shared(result) == []
    flatsat_d = load_blocks(FLATSAT / FILE_NAME)
    flatsat = verify(flatsat_d, load_views(FLATSAT))
    assert redundant_shared(flatsat_d, flatsat.planned) == []  # IF-12 / IF-14 built apart


def test_verify_text_json_and_drc_project_list_the_warning(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["blocks", "verify", str(project)]) == 0  # a warning: exit code stays 0
    out = capsys.readouterr().out
    assert "WARNING redundant-shared IF-1 / IF-2: IF-1 and IF-2 are a redundant pair" in out
    assert main(["blocks", "verify", str(project), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert {"severity": "warning", "code": "redundant-shared", "target": "IF-1 / IF-2"}.items() <= (
        next(f for f in data["findings"] if f["code"] == "redundant-shared").items()
    )
    main(["drc", "--project", str(project)])
    out = capsys.readouterr().out
    assert "Redundant pairs (warnings):\n  WARNING redundant-shared IF-1 / IF-2:" in out
    assert "1 redundant pair shares a harness or connector." in out
    main(["drc", "--project", str(project), "--json"])
    data = json.loads(capsys.readouterr().out)
    assert [f["target"] for f in data["redundant_shared"]] == ["IF-1 / IF-2"]


def test_drc_project_without_a_pair_is_as_before(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    text = (project / FILE_NAME).read_text(encoding="utf-8")
    (project / FILE_NAME).write_text(text.replace(", redundant_with: IF-2", ""), "utf-8")
    main(["drc", "--project", str(project), "--json"])
    data = json.loads(capsys.readouterr().out)
    assert "redundant_shared" not in data
    (project / FILE_NAME).unlink()
    main(["drc", "--project", str(project)])
    assert "Redundant pairs" not in capsys.readouterr().out
