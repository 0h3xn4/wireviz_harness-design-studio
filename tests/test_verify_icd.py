# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""`harness-design-studio verify --against`: a harness checked against an ICD wire list (roadmap
R3, REQ-VER-01 in part). The wire list of a harness matches it; each change of the harness or of
the list (a crossed pair, a missing, extra or duplicated wire, another signal name) is found, as
the mutation tests of the plan verifier do. Nothing is written."""

from __future__ import annotations

import copy
import csv
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml

from hds import cli
from hds.adapter import HarnessView, load_harness, view_of
from hds.verify_icd import IcdError, compare, icd_from_rows, read_icd, verify
from hds.wires_io import export_wires, parse_wire_text
from hds.yaml_writer import HarnessDoc

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / "tests" / "fixtures" / "bench.yml"
EXAMPLES = [
    BENCH,
    ROOT / "examples" / "ex01.yml",
    ROOT / "examples" / "demo02.yml",
    ROOT / "examples" / "ex08.yml",
    ROOT / "examples" / "ex13.yml",
    ROOT / "tutorial" / "tutorial08.yml",
    *sorted((ROOT / "src" / "hds" / "examples").glob("*.yml")),
]

# The ICD of the bench lead (tests/fixtures/bench.yml): the signals are its pin labels.
BENCH_ICD = """From,To,Signal
J1:1,J2:1,+28V
J1:2,J2:2,RTN
J1:3,J2:3,CAN_H
J1:4,J2:4,CAN_L
J2:5,S1,SHLD
"""


def bench_data() -> dict[str, Any]:
    data = yaml.safe_load(BENCH.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def check(view: HarnessView, text: str) -> Any:
    return compare(view, icd_from_rows("icd.csv", parse_wire_text(text), view))


def kinds(result: Any) -> list[str]:
    return [f.kind for f in result.findings]


@pytest.fixture(scope="module")
def bench() -> HarnessView:
    return load_harness(BENCH)


# ---- a list that fits ---------------------------------------------------------------------------
@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.stem)
def test_the_exported_wire_list_of_a_harness_matches_it(path: Path, tmp_path: Path) -> None:
    out = export_wires(HarnessDoc.load(path), tmp_path / "icd.csv")
    result = verify(load_harness(path), out)
    assert result.ok, result.to_text()
    assert "the harness matches the ICD" in result.to_text()


def test_the_bench_icd_matches(bench: HarnessView) -> None:
    result = check(bench, BENCH_ICD)
    assert result.ok, result.to_text()
    assert result.connections == 4  # J2:5 to the splice S1 joins no second pin


def test_the_order_of_rows_and_of_the_ends_of_a_row_does_not_matter(bench: HarnessView) -> None:
    lines = BENCH_ICD.splitlines()
    rows = [",".join(reversed(r.split(",")[:2])) + "," + r.split(",")[2] for r in lines[1:]]
    assert check(bench, "\n".join([lines[0], *reversed(rows)])).ok


def test_a_wire_of_two_connection_sets_is_one_wire() -> None:
    """The lesson of AUD-01: the harness is read through the adapter, so J1 -> W1 in one set and
    W1 -> J2 in another set is one wire J1:1 to J2:1."""
    data = bench_data()
    data["connections"][0] = [{"J1": [1]}, {"W1": [1]}]
    data["connections"].append([{"W1": [1]}, {"J2": [1]}])
    result = check(view_of(data), BENCH_ICD)
    assert result.ok, result.to_text()


SPLICED = {
    "connectors": {
        "J1": {"pins": [1, 2], "pinlabels": ["PWR", "RTN"]},
        "J2": {"pins": [1, 2], "pinlabels": ["PWR", "RTN"]},
        "J3": {"pins": [1, 2], "pinlabels": ["PWR", "RTN"]},
        "S1": {"style": "simple", "type": "Splice"},
    },
    "cables": {
        "W1": {"wirecount": 2, "colors": ["RD", "BK"]},
        "W2": {"wirecount": 1, "colors": ["RD"]},
        "W3": {"wirecount": 1, "colors": ["RD"]},
        "W4": {"wirecount": 1, "colors": ["BK"]},
    },
    "connections": [
        [{"J1": [1]}, {"W2": [1]}, {"S1": [1]}],
        [{"S1": [1]}, {"W3": [1]}, {"J2": [1]}],
        [{"S1": [1]}, {"W1": [1]}, {"J3": [1]}],
        [{"J1": [2]}, {"W4": [1]}, {"J2": [2]}],
    ],
}


def test_a_splice_joins_its_wires_into_one_net() -> None:
    """The ICD may list a net through a splice pin to pin, or wire by wire to the splice."""
    view = view_of(copy.deepcopy(SPLICED))
    pin_to_pin = "From,To,Signal\nJ1:1,J2:1,PWR\nJ1:1,J3:1,PWR\nJ1:2,J2:2,RTN\n"
    by_splice = "From,To\nJ1:1,S1\nS1,J2:1\nS1:1,J3:1\nJ1:2,J2:2\n"
    assert check(view, pin_to_pin).ok, check(view, pin_to_pin).to_text()
    assert check(view, by_splice).ok, check(view, by_splice).to_text()


# ---- mutations of the list ----------------------------------------------------------------------
def edit(text: str, old: str, new: str) -> str:
    assert old in text, old
    return text.replace(old, new, 1)


def test_a_crossed_pair_in_the_harness_is_found() -> None:
    """The worst human-factors finding of the audit (AUD-02): a crossed pair is one finding that
    names both rows of the ICD and both wires of the harness."""
    data = bench_data()
    data["connections"][2][2] = {"J2": [4]}
    data["connections"][3][2] = {"J2": [3]}
    result = check(view_of(data), BENCH_ICD)
    assert kinds(result) == ["crossed"]
    f = result.findings[0]
    assert f.icd == ("row 4", "row 5") and f.harness == ("C1:1", "C1:2")
    assert "J1:3 to J2:3 (row 4) and J1:4 to J2:4 (row 5)" in f.message
    assert "J1:3 to J2:4 (C1:1) and J1:4 to J2:3 (C1:2)" in f.message


def test_a_crossed_pair_in_the_list_is_found(bench: HarnessView) -> None:
    text = edit(edit(BENCH_ICD, "J1:3,J2:3", "J1:3,J2:4"), "J1:4,J2:4", "J1:4,J2:3")
    assert kinds(check(bench, text)) == ["crossed"]


def test_a_wire_missing_from_the_harness_is_found() -> None:
    data = bench_data()
    del data["connections"][0]
    result = check(view_of(data), BENCH_ICD)
    assert kinds(result) == ["missing"]
    assert result.findings[0].message.startswith("J1:1 to J2:1 (row 2): the harness does not join")
    assert result.findings[0].icd == ("row 2",)


def test_a_connection_to_a_pin_the_harness_lacks_names_the_pin(bench: HarnessView) -> None:
    result = check(bench, BENCH_ICD + "J1:9,J3:1,SPARE\n")
    assert kinds(result) == ["missing"]
    assert "J1 has no pin 9" in result.findings[0].message
    assert "the harness has no connector J3" in result.findings[0].message


def test_a_wire_that_the_list_does_not_hold_is_extra(bench: HarnessView) -> None:
    result = check(bench, edit(BENCH_ICD, "J1:2,J2:2,RTN\n", ""))
    assert kinds(result) == ["extra"]
    f = result.findings[0]
    assert f.message == "J1:2 to J2:2 (W2:1) is not in the ICD." and f.harness == ("W2:1",)


def test_a_wire_to_the_wrong_pin_is_miswired(bench: HarnessView) -> None:
    result = check(bench, edit(BENCH_ICD, "J1:1,J2:1", "J1:1,J2:5"))
    assert kinds(result) == ["miswired"]
    message = result.findings[0].message
    assert "the ICD joins J1:1 to J2:5 (rows 2, 6), but the harness joins J1:1 to J2:1" in message
    assert "J2:5 is not joined to another pin" in message
    assert "the ICD does not join J2:1" in message


def test_two_nets_that_the_harness_joins_are_one_miswired_finding(bench: HarnessView) -> None:
    data = bench_data()
    data["connections"].append([{"J1": [1]}, {"W3": [1]}, {"J2": [2]}])
    data["connections"][4] = [{"J2": [5]}, {"W2": [1]}, {"S1": [1]}]  # keep the cable count
    data["cables"]["W2"]["wirecount"] = 1
    result = check(view_of(data), BENCH_ICD)
    assert kinds(result) == ["miswired"]
    assert "J1:1 to J2:1 (row 2) and J1:2 to J2:2 (row 3)" in result.findings[0].message


def test_a_duplicated_wire_in_the_harness_is_found() -> None:
    data = bench_data()
    data["cables"]["W4"] = {"wirecount": 1, "colors": ["BK"]}
    data["connections"].append([{"J1": [2]}, {"W4": [1]}, {"J2": [2]}])
    result = check(view_of(data), BENCH_ICD)
    assert kinds(result) == ["duplicated"]
    f = result.findings[0]
    assert f.harness == ("W2:1", "W4:1") and f.icd == ("row 3",)
    assert "the harness has 2 wires (W2:1, W4:1), the ICD lists 1 wire (row 3)" in f.message


def test_a_parallel_wire_that_the_harness_lacks_is_missing(bench: HarnessView) -> None:
    result = check(bench, BENCH_ICD + "J2:2,J1:2,RTN\n")
    assert kinds(result) == ["missing"]
    message = result.findings[0].message
    assert "the harness has 1 wire (W2:1), the ICD lists 2 wires (rows 3, 7)" in message


def test_another_signal_name_is_found(bench: HarnessView) -> None:
    result = check(bench, edit(BENCH_ICD, "CAN_H", "CAN_HI"))
    assert kinds(result) == ["signal"]
    message = result.findings[0].message
    assert message == "J1:3 to J2:3: the ICD names CAN_HI (row 4), the harness names CAN_H."


def test_a_signal_matches_a_wire_label() -> None:
    data = bench_data()
    data["cables"]["C1"]["wirelabels"] = ["CANH_A", "CANL_A"]
    text = edit(edit(BENCH_ICD, "CAN_H", "CANH_A"), "CAN_L", "CANL_A")
    assert check(view_of(data), text).ok


def test_a_pin_signal_cell_must_be_the_pin_label(bench: HarnessView) -> None:
    text = "From,To,From signal,To signal\nJ1:1,J2:1,+28V,+28V\nJ1:2,J2:2,RTN,GND\n"
    text += "J1:3,J2:3,,\nJ1:4,J2:4,,\n"
    result = check(bench, text)
    assert kinds(result) == ["signal"]
    assert result.findings[0].message == (
        "J2:2: the To signal of row 3 is GND, the harness has the pin label RTN."
    )


def test_findings_are_ordered_by_kind_then_by_row(bench: HarnessView) -> None:
    text = edit(BENCH_ICD, "J1:2,J2:2,RTN\n", "")  # extra
    text = edit(text, "CAN_L", "CAN_X")  # signal
    text = edit(text, "J1:1,J2:1", "J1:1,J2:5")  # miswired
    assert kinds(check(bench, text)) == ["miswired", "extra", "signal"]


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("From,To\nJ1,J2:1\n", "write connector:pin, such as J1:1"),
        ("From,To\nJ1:,J2:1\n", "is not connector:pin"),
        ("From,To\n,\nJ1:1,J2:1\n", ""),  # an empty line is no row
        ("From,To,Note\n,,x\n", "give From or To"),
        ("From,To\n", "the list holds no row"),
    ],
)
def test_a_row_that_cannot_be_read_is_an_error(bench: HarnessView, text: str, message: str) -> None:
    if not message:
        assert check(bench, text).connections == 1
        return
    with pytest.raises(IcdError, match=message):
        check(bench, text)


# ---- a KiCad netlist ----------------------------------------------------------------------------
def netlist(nets: dict[str, list[tuple[str, str]]]) -> str:
    comps = "\n".join(
        f'    (comp (ref "{r}") (value "X") (libsource (lib "L") (part "C4")))'
        for r in ("J1", "J2")
    )
    body = "\n".join(
        f'    (net (code "{i}") (name "{name}")\n'
        + "\n".join(f'      (node (ref "{r}") (pin "{p}"))' for r, p in nodes)
        + ")"
        for i, (name, nodes) in enumerate(nets.items(), start=1)
    )
    pins = "\n".join(f'        (pin (num "{n}") (name "~") (type "passive"))' for n in range(1, 6))
    return (
        '(export (version "E")\n  (design (source "x.kicad_sch"))\n'
        f"  (components\n{comps})\n"
        f'  (libparts\n    (libpart (lib "L") (part "C4")\n      (pins\n{pins})))\n'
        f"  (nets\n{body}))\n"
    )


BENCH_NETS = {
    "/Power/+28V": [("J1", "1"), ("J2", "1")],
    "RTN": [("J1", "2"), ("J2", "2")],
    "/CAN/CAN_H": [("J1", "3"), ("J2", "3")],
    "Net-(J1-Pad4)": [("J1", "4"), ("J2", "4")],
}


def test_a_kicad_netlist_of_the_harness_matches(bench: HarnessView, tmp_path: Path) -> None:
    net = tmp_path / "icd.net"
    net.write_text(netlist(BENCH_NETS), encoding="utf-8")
    result = verify(bench, net)
    assert result.ok, result.to_text()
    assert result.connections == 4


def test_a_kicad_netlist_finds_a_crossed_pair_and_a_signal(
    bench: HarnessView, tmp_path: Path
) -> None:
    nets = dict(BENCH_NETS)
    nets["/CAN/CAN_H"] = [("J1", "3"), ("J2", "4")]
    nets["Net-(J1-Pad4)"] = [("J1", "4"), ("J2", "3")]
    nets["RTN"] = nets.pop("RTN")
    nets["GND"] = nets.pop("RTN")
    net = tmp_path / "icd.net"
    net.write_text(netlist(nets), encoding="utf-8")
    result = verify(bench, net)
    assert kinds(result) == ["crossed", "signal"]
    assert result.findings[0].icd == ("net /CAN/CAN_H", "net Net-(J1-Pad4)")
    assert "the ICD names GND (net GND), the harness names RTN" in result.findings[1].message


# ---- the signal map -----------------------------------------------------------------------------
def test_the_signal_map_renames_the_team_names_first(tmp_path: Path) -> None:
    config = tmp_path / "config"
    assert cli.main(["config", str(config)]) == 0
    naming = config / "naming.json"
    data = json.loads(naming.read_text(encoding="utf-8"))
    data["placeholder"] = False
    data["signal_map"] = {"TEAM_CANH": "CAN_H"}
    naming.write_text(json.dumps(data), encoding="utf-8")
    view = load_harness(BENCH, config_dir=config)
    icd = tmp_path / "icd.csv"
    icd.write_text(edit(BENCH_ICD, "CAN_H", "TEAM_CANH"), encoding="utf-8")
    result = verify(view, icd)
    assert result.ok, result.to_text()
    assert result.renamed == ("row 4: signal TEAM_CANH -> CAN_H",)


# ---- the command --------------------------------------------------------------------------------
def files_of(folder: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in folder.iterdir()}


@pytest.fixture()
def work(tmp_path: Path) -> Path:
    for name in ("bench.yml", "bench.meta.yaml"):
        (tmp_path / name).write_bytes((BENCH.parent / name).read_bytes())
    (tmp_path / "icd.csv").write_text(BENCH_ICD, encoding="utf-8")
    return tmp_path


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = cli.main(list(argv))
    out, err = capsys.readouterr()
    return code, out, err


def test_verify_gives_0_when_the_harness_matches(
    work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = files_of(work)
    icd = str(work / "icd.csv")
    code, out, _ = run(capsys, "verify", str(work / "bench.yml"), "--against", icd)
    assert code == cli.OK
    assert out.strip() == "bench.yml against icd.csv: the harness matches the ICD (4 connections)."
    assert files_of(work) == before  # writes nothing


def test_verify_gives_1_and_lists_each_difference(
    work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    icd = work / "icd.csv"
    icd.write_text(edit(BENCH_ICD, "J1:3,J2:3", "J1:3,J2:4").replace("J1:4,J2:4", "J1:4,J2:3"))
    before = files_of(work)
    code, out, _ = run(capsys, "verify", str(work / "bench.yml"), "--against", str(icd))
    assert code == cli.FAIL
    lines = out.strip().splitlines()
    assert lines[0] == (
        "bench.yml against icd.csv: 1 difference (1 crossed) in 4 connections of the ICD"
    )
    assert lines[1].startswith("  crossed: the ICD joins J1:3 to J2:4 (row 4)")
    assert files_of(work) == before


def test_verify_json(work: Path, capsys: pytest.CaptureFixture[str]) -> None:
    icd = work / "icd.csv"
    icd.write_text(edit(BENCH_ICD, "J1:2,J2:2,RTN\n", ""), encoding="utf-8")
    args = ("verify", str(work / "bench.yml"), "--against", str(icd), "--format", "json")
    code, out, _ = run(capsys, *args)
    assert code == cli.FAIL
    data = json.loads(out)
    assert data["match"] is False and data["counts"] == {"extra": 1}
    assert data["findings"] == [
        {
            "kind": "extra",
            "message": "J1:2 to J2:2 (W2:1) is not in the ICD.",
            "icd": [],
            "harness": ["W2:1"],
        }
    ]
    assert set(data) == {"harness", "icd", "match", "connections", "counts", "findings", "renamed"}


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (lambda w: ["verify", str(w / "bench.yml")], "--against"),
        (lambda w: ["verify", str(w / "bench.yml"), "--against", str(w / "no.csv")], "no.csv"),
        (lambda w: ["verify", str(w / "no.yml"), "--against", str(w / "icd.csv")], "no.yml"),
        (lambda w: ["verify", str(w / "bench.yml"), "--against", str(w / "bench.yml")], ".csv"),
        (lambda w: ["verify", str(w / "bench.yml"), "--against", str(w / "bad.csv")], "column"),
    ],
)
def test_verify_gives_2_for_wrong_use_or_a_file_it_cannot_read(
    work: Path,
    capsys: pytest.CaptureFixture[str],
    argv: Callable[[Path], list[str]],
    message: str,
) -> None:
    (work / "bad.csv").write_text("From,To,Colour of the moon\nJ1:1,J2:1,x\n", encoding="utf-8")
    code, _, err = run(capsys, *argv(work))
    assert code == cli.USAGE
    assert message in err


def test_read_icd_reads_xlsx_and_tsv(bench: HarnessView, tmp_path: Path) -> None:
    import openpyxl

    rows = list(csv.reader(BENCH_ICD.splitlines()))
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    for r in rows:
        ws.append(r)
    wb.save(tmp_path / "icd.xlsx")
    (tmp_path / "icd.tsv").write_text("\n".join("\t".join(r) for r in rows), encoding="utf-8")
    for name in ("icd.xlsx", "icd.tsv"):
        assert compare(bench, read_icd(tmp_path / name, bench)).ok
