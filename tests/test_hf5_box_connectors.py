# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 5, batch J3.

- HF5-06: box connector names are compared exactly, and a slip is now named: the harness rule
  `box-connector-unknown` (Check, `drc FILE`, the warnings of `drc --project`) warns about a
  `mates_device` that is no block of the block diagram and a `mates_connector` that the library
  device of the block does not have, naming a case-only near match as a question; `blocks
  verify` gives `port-not-on-device` and names the near match of `not-in-diagram`; a
  `box-connector-shared` that every harness involved waived is listed as waived, not counted.
- HF5-09: the Mate sheet has a Kind column, compares claims only within one kind (a harness
  without a kind with every one), and `wires --project DIR --mate DEVICE --model MODEL` keeps
  one kind.

EXAMPLE data only (the flatsat example and tests/fixtures/project)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from test_box_connector_shared import project  # noqa: F401  (the fixture)

from hds.adapter import load_harness
from hds.block_verify import verify
from hds.blocks import FILE_NAME, load_blocks
from hds.cli import main
from hds.connection_list import ProjectNets, connection_list, load_views
from hds.drc import RULES, run_drc
from hds.mate_sheet import MATE_COLUMNS, mate_rows

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
UNKNOWN = "box-connector-unknown"


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


def _edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, f"{old!r} is not in {path.name}"
    path.write_text(text.replace(old, new, 1), "utf-8")


def _unknown(folder: Path, name: str) -> list[str]:
    view = load_harness(folder / f"{name}.yml", None, folder / "config")
    return [f.message for f in run_drc(view).findings if f.rule_id == UNKNOWN]


def _verify(folder: Path):  # type: ignore[no-untyped-def]
    return verify(load_blocks(folder / FILE_NAME), load_views(folder))


# ---- HF5-06 ------------------------------------------------------------------------------------
def test_the_rule_is_known_and_silent_on_the_example(flatsat: Path) -> None:
    assert UNKNOWN in {r.id for r in RULES}
    assert _unknown(flatsat, "W101") == []
    assert not [f for f in _verify(flatsat).findings if f.code == "port-not-on-device"]


def test_a_device_in_the_wrong_case_is_named(flatsat: Path) -> None:
    _edit(flatsat / "W101.meta.yaml", "mates_device: PCDU", "mates_device: pcdu")
    assert _unknown(flatsat, "W101") == [
        "PCDU_J2 mates pcdu is no block of the block diagram (did you mean PCDU?)."
    ]


def test_a_connector_the_device_does_not_have_is_named(flatsat: Path) -> None:
    _edit(flatsat / "W101.meta.yaml", "mates_connector: J2", "mates_connector: j2")
    got = _unknown(flatsat, "W101")
    assert len(got) == 1
    assert got[0].startswith(
        "PCDU_J2 mates PCDU j2, but the library device PCDU has no connector j2 (did you mean "
        "PCDU J2?); it has J2, J3"
    )
    found = [f for f in _verify(flatsat).findings if f.code == "port-not-on-device"]
    assert [(f.target, f.severity) for f in found] == [("PCDU j2", "warning")]
    assert "did you mean PCDU J2?" in found[0].message


def test_verify_names_the_near_block_of_a_device_that_is_no_block(flatsat: Path) -> None:
    _edit(flatsat / "W101.meta.yaml", "mates_device: PCDU", "mates_device: pcdu")
    found = [f for f in _verify(flatsat).findings if f.code == "not-in-diagram"]
    assert found and "(did you mean PCDU?)" in found[0].message


def test_a_shared_box_connector_waived_in_every_harness_is_listed_as_waived(
    project: Path,  # noqa: F811
) -> None:
    def waive(name: str, cid: str) -> None:
        meta = project / f"{name}.meta.yaml"
        meta.write_text(
            meta.read_text(encoding="utf-8")
            + f"waivers:\n  - {{rule_id: box-connector-shared, target: {cid}, "
            "reason: mated one at a time (EXAMPLE)}\n",
            "utf-8",
        )

    waive("W001", "X6")
    v = _verify(project)
    assert [f.target for f in v.findings if f.code == "box-connector-shared"] == ["PCDU J3"]
    waive("W003", "X9")
    v = _verify(project)
    assert not [f for f in v.findings if f.code == "box-connector-shared"]
    assert [f.target for f in v.waived] == ["PCDU J3"]
    assert "WAIVED box-connector-shared PCDU J3" in v.text()
    assert json.loads(v.json())["waived"][0]["target"] == "PCDU J3"


# ---- HF5-09 ------------------------------------------------------------------------------------
def _second(folder: Path, kind: str) -> None:
    """W190: a copy of W101 (Flatsat, PCDU J2) of the kind `kind`, tied to nothing."""
    shutil.copy(folder / "W101.yml", folder / "W190.yml")
    text = (folder / "W101.meta.yaml").read_text(encoding="utf-8")
    text = text.replace("kind: Flatsat", f"kind: {kind}").replace("implements: [IF-1, IF-2]", "")
    (folder / "W190.meta.yaml").write_text(text, "utf-8")


def _mate(folder: Path, model: str | None = None):  # type: ignore[no-untyped-def]
    views = load_views(folder)
    nets = ProjectNets(views)
    result = connection_list(folder, views, nets)
    return [list(r.cells()) for r in mate_rows(result, nets, "PCDU", model)], result


def test_the_mate_sheet_keeps_the_kinds_apart(flatsat: Path) -> None:
    _second(flatsat, "FM")
    rows, result = _mate(flatsat)
    kind, harness = MATE_COLUMNS.index("Kind"), MATE_COLUMNS.index("Harness")
    also = MATE_COLUMNS.index("Also on this box connector")
    j2 = [r for r in rows if r[1] == "J2"]
    assert {(r[harness], r[kind]) for r in j2} == {("W101.yml", "Flatsat"), ("W190.yml", "FM")}
    assert all("W190" not in r[also] and "W101" not in r[also] for r in j2)
    assert not [c for c in result.claims if c.device == "PCDU"]
    fm, _ = _mate(flatsat, "FM")
    assert {r[harness] for r in fm if r[1] == "J2"} == {"W190.yml"}


def test_two_harnesses_of_one_kind_are_still_claimed(flatsat: Path) -> None:
    _second(flatsat, "Flatsat")
    _, result = _mate(flatsat)
    claims = [c for c in result.claims if c.device == "PCDU" and c.box_connector == "J2"]
    assert claims and all(c.kind == "Flatsat" for c in claims)
    assert claims[0].text().endswith("(Flatsat)")


def test_wires_mate_takes_a_model(flatsat: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _second(flatsat, "FM")
    assert main(["wires", "--project", str(flatsat), "--mate", "PCDU"]) == 0
    assert main(["wires", "--project", str(flatsat), "--mate", "PCDU", "--model", "FM"]) == 0
    out = capsys.readouterr().out
    assert "W190.yml" in out
    assert main(["wires", "--project", str(flatsat), "--model", "FM"]) == 2
