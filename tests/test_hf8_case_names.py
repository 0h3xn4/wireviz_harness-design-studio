# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Names that differ only in case inside a harness (HF8-10, decision D4, R-HFF-59).

A bench technician reads labels in capitals: `SJ1` beside `sj1`, or `SAS_OUT` beside `sas_out`,
in one harness would be two parts with one name on the label. A new name or a rename of a
connector, joint, splice or cable that differs from a name of the harness only in case is
refused, and the refusal names the name that is there. A rename that changes only the case of
the same item stays allowed. `types joint-prefix` and `types splice-prefix` warn when the new
prefix is a case twin of the prefix before or of the other prefix. Files that hold such twins
already still open (no rule line this round, D4). Data: the flatsat example and invented
EXAMPLE names."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

from hds.cli import main
from hds.clipboard import copy_items, paste_items
from hds.library import add_cable, load_library
from hds.vocabulary import SHIPPED, prefix_case_twin, with_joint_prefix, with_splice_prefix
from hds.yaml_writer import DocError, HarnessDoc, check_new_name

FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def w201(tmp_path: Path) -> HarnessDoc:
    shutil.copytree(FLATSAT, tmp_path / "flatsat")
    return HarnessDoc.load(tmp_path / "flatsat" / "W201.yml")


def test_a_joint_with_the_prefix_in_other_case_is_no_twin(w201: HarnessDoc) -> None:
    """Fails before HF8-10: `add_solder_joint(prefix="sj")` beside SJ1 gave sj1."""
    assert w201.add_solder_joint(prefix="SJ") == "SJ1"
    second = w201.add_solder_joint(prefix="sj")
    assert second.casefold() != "sj1"
    assert second == "sj2"
    assert w201.add_splice(prefix="s") == "s2"  # S1 is a splice of W201 already


def test_a_rename_to_a_case_twin_is_refused_and_names_the_name_there(w201: HarnessDoc) -> None:
    """Fails before HF8-10: S1 could be renamed sas_out beside SAS_OUT."""
    with pytest.raises(DocError, match="SAS_OUT") as exc:
        w201.rename_connector("S1", "sas_out")
    assert "only in case" in str(exc.value)
    assert "S1" in w201.connectors and "sas_out" not in w201.connectors


def test_a_rename_of_the_case_of_the_same_item_is_allowed(w201: HarnessDoc) -> None:
    w201.rename_connector("S1", "s1")
    assert "s1" in w201.connectors and "S1" not in w201.connectors
    w201.rename_connector("s1", "S1")
    assert "S1" in w201.connectors


def test_new_names_that_are_case_twins_are_refused(w201: HarnessDoc) -> None:
    for new in (
        lambda: w201.add_solder_joint(cid="sas_out"),
        lambda: w201.add_splice("s1"),
        lambda: w201.add_wire(("SAS_OUT", "1"), ("PCDU_J7", "1"), cable="w1"),
        lambda: w201.add_wire(("SAS_OUT", "1"), ("PCDU_J7", "1"), cable="pcdu_j7"),
    ):
        with pytest.raises(DocError, match="only in case"):
            new()
    assert not {"sas_out", "s1", "w1", "pcdu_j7"} & (set(w201.connectors) | set(w201.cables))


def test_the_refusal_names_the_name_there_in_plain_words() -> None:
    with pytest.raises(DocError) as exc:
        check_new_name("sj1", {"SJ1": {}}, {})
    text = str(exc.value)
    assert "sj1" in text and "SJ1" in text and "only in case" in text
    with pytest.raises(DocError, match="The name SJ1 is taken"):
        check_new_name("SJ1", {"SJ1"})  # the same name: the words of before


def test_a_paste_gives_no_case_twin(w201: HarnessDoc) -> None:
    text = copy_items(w201, ["S1"])
    w201.rename_connector("S1", "s1")
    names = paste_items(w201, text)
    assert names[0].casefold() != "s1"
    folded = [n.casefold() for n in w201.connectors]
    assert len(folded) == len(set(folded))


def test_next_id_skips_case_twins() -> None:
    d = HarnessDoc()
    d.add_splice("j1")
    assert d.next_id("J") == "J2"


def test_a_library_cable_is_no_case_twin(w201: HarnessDoc, tmp_path: Path) -> None:
    lib = tmp_path / "lib"
    lib.mkdir()
    cable = {
        "cables": {"W1": {"type": "EXAMPLE cable", "wirecount": 1, "colors": ["WH"]}},
        "connections": [[{"W1": [1]}]],
    }
    (lib / "ex_cable.yml").write_text(yaml.safe_dump(cable), encoding="utf-8")
    entry = load_library(lib).find_cable("ex_cable")
    with pytest.raises(DocError, match="W1"):
        add_cable(w201, entry, "w1")
    assert "w1" not in w201.cables


def test_types_joint_prefix_warns_about_a_case_twin(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Fails before HF8-10: `types joint-prefix sj` over SJ said nothing about case."""
    (tmp_path / "config").mkdir()
    assert main(["types", "joint-prefix", "SJ", str(tmp_path)]) == 0
    capsys.readouterr()
    assert main(["types", "joint-prefix", "sj", str(tmp_path)]) == 0
    err = capsys.readouterr().err
    assert "warning" in err and "SJ" in err and "only in case" in err
    assert main(["types", "splice-prefix", "SJ", str(tmp_path)]) == 0
    err = capsys.readouterr().err
    assert "joint" in err and "sj" in err and "only in case" in err
    assert main(["types", "joint-prefix", "SJX", str(tmp_path)]) == 0
    assert "warning" not in capsys.readouterr().err


def test_prefix_case_twin_names_the_other_prefix() -> None:
    sj = with_joint_prefix(SHIPPED, "SJ")
    assert prefix_case_twin(sj, with_joint_prefix(sj, "sj"), "joint") is not None
    assert prefix_case_twin(sj, with_joint_prefix(sj, "SJ"), "joint") is None
    assert prefix_case_twin(sj, with_splice_prefix(sj, "sJ"), "splice") is not None
    assert prefix_case_twin(SHIPPED, with_splice_prefix(SHIPPED, "SP"), "splice") is None
    assert prefix_case_twin(SHIPPED, SHIPPED, "joint") is None  # both S: the same, no twin


def test_a_file_with_twins_still_opens_and_saves(tmp_path: Path) -> None:
    """D4: no refusal and no rule line for twins already in a file this round."""
    d = HarnessDoc()
    d.add_splice("SJ1")
    d.connectors["sj1"] = {"style": "simple", "type": "Splice"}
    d.save(tmp_path / "X.yml")
    again = HarnessDoc.load(tmp_path / "X.yml")
    assert {"SJ1", "sj1"} <= set(again.connectors)
