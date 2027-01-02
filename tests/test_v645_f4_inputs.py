# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Check of 6.45.0, fix batch F4 (harness file and input robustness), the core part:

- V645-E-05: a number as a cable's `length_unit` (upstream WireViz draws it) stopped `drc`,
  `drc --project` and the Workbench Check with "'int' object has no attribute 'strip'". The
  unit is now one that no rule knows (voltage drop not checked), with a warning that names it.
- E2E-H-15 (the rest): a fuzz of hand-edited `.yml` files still gave raw Python texts ("unhashable
  type: 'list'", "list index out of range", "'NoneType' object is not iterable", "invalid
  literal for int()"). Each shape now gets a plain sentence with its name.

Each test fails before the fix. All values are EXAMPLE data."""

from __future__ import annotations

import io
import shutil
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import pytest
import yaml

from hds.adapter import HarnessError, load_harness
from hds.cli import main
from hds.drc import run_drc
from hds.drc.numbers import to_metres

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
POWER_LEAD = ROOT / "src" / "hds" / "examples" / "power_lead.yml"
PYTHON_WORDS = (
    "unhashable",
    "not iterable",
    "list index",
    "invalid literal",
    "NoneType",
    "has no len",
    "has no attribute",
    "__init__",
    "argument after **",
    "unsupported operand",
)


def _project(tmp_path: Path, unit: object) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    yml = folder / "W202.yml"
    text = yml.read_text(encoding="utf-8")
    assert "    length_unit: m\n" in text
    yml.write_text(text.replace("    length_unit: m\n", f"    length_unit: {unit}\n", 1), "utf-8")
    return folder


def _cli(*argv: str) -> tuple[int, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        rc = main(list(argv))
    return int(rc), out.getvalue() + err.getvalue()


# ---- V645-E-05: a number as length_unit ---------------------------------------------------------
@pytest.mark.parametrize("unit", ["2", "1.5", "[m]"])
def test_a_number_as_length_unit_is_a_unit_no_rule_knows(tmp_path: Path, unit: str) -> None:
    """Fails before: AttributeError: 'int' object has no attribute 'strip' (drc/numbers.py)."""
    folder = _project(tmp_path, unit)
    view = load_harness(folder / "W202.yml", config_dir=folder / "config")
    assert all(isinstance(c.length_unit, str) for c in view.cables())
    assert any("length_unit is" in w and "not a text" in w for w in view.wireviz_warnings)
    report = run_drc(view)  # no exception
    assert report is not None
    rc, text = _cli("drc", str(folder / "W202.yml"))
    assert rc in (0, 1) and "Traceback" not in text and "strip" not in text
    assert "length_unit is" in text
    rc, text = _cli("drc", "--project", str(folder))
    assert rc in (0, 1) and "strip" not in text


def test_to_metres_reads_a_unit_that_is_no_text_as_unknown() -> None:
    assert to_metres(2, 2) is None  # type: ignore[arg-type]
    assert to_metres(2, None) is None
    assert to_metres(2, " m ") == 2


# ---- E2E-H-15: the shapes that the fuzz found ---------------------------------------------------
BASE = {
    "connectors": {"X1": {"pins": [1, 2], "pinlabels": ["A", "B"]}, "X2": {"pincount": 2}},
    "cables": {"W1": {"wirecount": 2, "colors": ["RD", "BK"], "length": 1, "length_unit": "m"}},
    "connections": [[{"X1": [1, 2]}, {"W1": [1, 2]}, {"X2": [1, 2]}]],
}


def _set(path: tuple[object, ...], value: object):  # type: ignore[no-untyped-def]
    def change(d: dict) -> None:  # type: ignore[type-arg]
        for k in path[:-1]:
            d = d[k]  # type: ignore[index]
        d[path[-1]] = value  # type: ignore[index]

    return change


SHAPES = [
    (_set(("connections", 0, 1), {}), "Connection set 1, item 2 has no name"),
    (_set(("connections", 0, 1), None), "Connection set 1, item 2 is None"),
    (_set(("connections", 0, 1), -1), "Connection set 1, item 2 is -1"),
    (_set(("connections", 0), None), "Connection set 1 is None, not a list"),
    (
        _set(("connections", 0, 0), [None, None]),
        "Connection set 1, item 1 holds None, not a name",
    ),
    (_set(("connections", 0, 0), {1: [1, 2]}), "YAML reads this name as the number 1"),
    (_set(("connections", 0, 1, "W1"), [[1, 2], 2]), "Cable W1: a connection set gives [1, 2]"),
    (_set(("connectors", "X1", "pins"), [1, {"": None}]), "Connector X1: pins holds {'': None}"),
    (_set(("connectors", "X1", "pins"), [1, []]), "Connector X1: pins holds []"),
    (_set(("connectors", "X1", "pinlabels"), None), "Connector X1: pinlabels is empty (null)"),
    (_set(("connectors", "X1", "pins"), None), "Connector X1: pins is empty (null)"),
    (_set(("cables", "W1", "wirelabels"), None), "Cable W1: wirelabels is empty (null)"),
    (_set(("cables", "W1", "colors"), ["RD", -1]), "Cable W1: colors holds -1"),
    (_set(("cables", "W1", "colors"), [3.5, "BK"]), "Cable W1: colors holds 3.5"),
    (_set(("cables", "W1", "additional_components"), ["tape"]), "additional component is 'tape'"),
    (
        _set(("cables", "W1", "additional_components"), [{"type": "Sleeve", "qty": "x"}]),
        "additional component (Sleeve) has the qty 'x'",
    ),
    (
        _set(("cables", "W1", "additional_components"), [{"type": "Sleeve", "qtty": 2}]),
        "an additional component has the key qtty, which WireViz does not know (did you mean qty?)",
    ),
    (_set(("metadata",), None), "The section metadata is None, not a mapping"),
    (_set(("options",), 3), "The section options is 3, not a mapping"),
    (_set(("additional_bom_items",), ["tape"]), "additional_bom_items holds 'tape'"),
    (
        _set(("additional_bom_items",), [{"description": "Tape", "qty": "a"}]),
        "the line 'Tape' has the qty 'a', which is no number",
    ),
]


@pytest.mark.parametrize(("change", "said"), SHAPES, ids=[s for _c, s in SHAPES])
def test_a_fuzzed_shape_gets_a_plain_message(change, said: str, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    """Fails before: "list index out of range", "'NoneType' object is not iterable", "unhashable
    type: 'dict'", "object of type 'NoneType' has no len()", "invalid literal for int()", "'int'
    object has no attribute 'upper'", "argument after ** must be a mapping"..."""
    import copy

    data = copy.deepcopy(BASE)
    change(data)
    yml = tmp_path / "h.yml"
    yml.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    with pytest.raises(HarnessError) as err:
        load_harness(yml)
    message = str(err.value)
    assert said in message
    assert not [w for w in PYTHON_WORDS if w in message], message
    rc, text = _cli("drc", str(yml))
    assert rc != 0 and said in text and "Traceback" not in text


def test_a_connection_set_repeated_by_an_alias_is_named(tmp_path: Path) -> None:
    """Fails before: "unhashable type: 'dict'" (WireViz changes the set while it reads it)."""
    yml = tmp_path / "h.yml"
    text = POWER_LEAD.read_text(encoding="utf-8")
    text = text.replace("connections:\n  - - J1", "connections:\n  - &one\n    - J1") + "  - *one\n"
    yml.write_text(text, encoding="utf-8")
    with pytest.raises(HarnessError) as err:
        load_harness(yml)
    assert "Connection set 2 repeats connection set 1 through a YAML alias" in str(err.value)


def test_the_old_keys_keep_the_words_of_wireviz(tmp_path: Path) -> None:
    yml = tmp_path / "h.yml"
    text = POWER_LEAD.read_text(encoding="utf-8").replace("pinlabels:", "pinout:", 1)
    yml.write_text(text, encoding="utf-8")
    with pytest.raises(HarnessError) as err:
        load_harness(yml)
    assert "was renamed to 'pinlabels'" in str(err.value)


def test_the_shipped_examples_still_open() -> None:
    for yml in (ROOT / "src" / "hds" / "examples").rglob("*.yml"):
        load_harness(yml)


# ---- V645-E-02: a rename keeps the texts that the file held already ------------------------------
HAND = {
    "connectors": {
        "X1": {"type": "D-sub", "pincount": 2, "supplier": "Smith & Sons"},
        "X2": {"type": "D-sub", "pincount": 2},
    },
    "cables": {"W1": {"wirecount": 2, "notes": "keep > 5 mm"}},
    "connections": [[{"X1": [1, 2]}, {"W1": [1, 2]}, {"X2": [1, 2]}]],
}


def test_a_rename_of_a_part_with_an_undrawable_text_is_not_refused() -> None:
    """Fails before: "Rename X1 to X9: Connector X9, supplier: the text “Smith & Sons” holds
    “&”..." and the same for the cable W1 renamed to W7."""
    from hds.drawn_texts import new_text_problems
    from hds.yaml_writer import HarnessDoc

    for rename in (
        lambda d: d.rename_connector("X1", "X9"),
        lambda d: d.rename_cable("W1", "W7"),
    ):
        doc = HarnessDoc(yaml.safe_load(yaml.safe_dump(HAND)))
        before = yaml.safe_load(yaml.safe_dump(doc.data))
        rename(doc)
        assert new_text_problems(before, doc.data) == []


def test_a_copy_beside_the_part_still_adds_its_text() -> None:
    from hds.drawn_texts import new_text_problems

    after = yaml.safe_load(yaml.safe_dump(HAND))
    after["connectors"]["X3"] = dict(after["connectors"]["X1"])
    found = new_text_problems(HAND, after)
    assert [(p.item, p.field) for p in found] == [("X3", "supplier")]
    # a new name that itself cannot be drawn is still refused on a rename
    renamed = yaml.safe_load(yaml.safe_dump(HAND))
    renamed["connectors"]["X&1"] = renamed["connectors"].pop("X1")
    assert [(p.item, p.field) for p in new_text_problems(HAND, renamed)] == [("X&1", "name")]


def test_a_unit_as_text_stays_the_unit() -> None:
    from hds.adapter import view_of

    view = view_of(BASE)
    assert [c.length_unit for c in view.cables()] == ["m"]
    assert {w.length_unit for w in view.wires()} == {"m"}


# ---- V645-E-03: parts list lines with markup -----------------------------------------------------
def test_a_parts_list_text_with_markup_is_a_review_warning() -> None:
    """Fails before: no finding, and the HTML BOM dropped "<black>" and ended its table early."""
    from hds.adapter import view_of

    data = yaml.safe_load(yaml.safe_dump(BASE))
    data["additional_bom_items"] = [
        {"description": "Tape <black> & glue", "qty": 1},
        {"description": "Sleeve <b>red</b> &amp; clear", "qty": 2},  # draws: no warning
    ]
    report = run_drc(view_of(data))
    found = [f for f in report.findings if f.rule_id == "bom-text-markup"]
    assert len(found) == 1 and found[0].severity == "warning"
    assert "Parts list line 1, description: the text “Tape <black> & glue” holds “<”" in (
        found[0].message
    )
    assert "the .tsv, the plan and the PDF show it as written" in found[0].message
    data["additional_bom_items"] = [{"description": "Tape, black", "qty": 1}]
    assert report.status("bom-text-markup") == "fail"
    assert run_drc(view_of(data)).status("bom-text-markup") == "pass"
