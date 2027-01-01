# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""End-to-end test of 6.43.1, fix batch C (R-E2EC-01 to R-E2EC-06): the outputs and the input
checks.

- E2E-S-12: after a wire moved off a crimped pin, the export passed its own plan check no more
  (`Pinout I33: expected '<crimp tool>', found nothing`): the checker now follows the writer, an
  unwired pin shows no crimp tool. The plan itself does not change.
- E2E-H-04: an `&`, `<` or `>` in a connector or cable text stopped the drawing of upstream
  WireViz and of HDS, and Check said 0 errors. The rule text-not-drawable names the field, the
  failed drawing says which text stops it, and the Workbench refuses the edit
  (tests/gui/test_e2e_batch_c_gui.py).
- E2E-H-15: raw Python texts for hand-edited `.yml` shapes, and a wire number above the wire
  count that opened but could not be drawn.
- E2E-H-16: an unquoted sidecar key `NO:` said "remove the key"; it now says that YAML read it as
  false and how to write it.

Each test fails before the fix. All values are EXAMPLE data."""

from __future__ import annotations

import io
import shutil
from contextlib import redirect_stderr
from pathlib import Path
from typing import Any

import pytest

from hds.adapter import HarnessError, load_harness, view_of
from hds.drawn_texts import explain, new_text_problems, text_problems, undrawable_char
from hds.drc import run_drc
from hds.export import render_files
from hds.meta import MetaError
from hds.ods import verify_plan, write_plan
from hds.yaml_writer import HarnessDoc
from wireviz import wireviz

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
POWER_LEAD = ROOT / "src" / "hds" / "examples" / "power_lead.yml"


def _draws(data: dict[str, Any]) -> bool:
    """Whether upstream WireViz draws `data` (an SVG through Graphviz `dot`)."""
    try:
        with redirect_stderr(io.StringIO()):
            wireviz.parse(data, return_types="svg")
    except Exception:
        return False
    return True


def _harness(**x1: Any) -> dict[str, Any]:
    return {
        "connectors": {"X1": {"pincount": 1, **x1}, "X2": {"pincount": 1}},
        "cables": {"W1": {"wirecount": 1}},
        "connections": [[{"X1": [1]}, {"W1": [1]}, {"X2": [1]}]],
    }


# ---- E2E-S-12 -----------------------------------------------------------------------------------
@pytest.fixture
def reworked(tmp_path: Path) -> Path:
    """Flatsat W101 with the wire of TRX_J1 moved from pin 3 to pin 4: pin 3 keeps its contact
    part (crimped, with a crimp tool in parts.json) and has no wire now."""
    root = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, root, ignore=shutil.ignore_patterns("inputs"))
    yml = root / "W101.yml"
    text = yml.read_text(encoding="utf-8")
    assert "- TRX_J1: [1, 3]" in text
    yml.write_text(text.replace("- TRX_J1: [1, 3]", "- TRX_J1: [1, 4]"), encoding="utf-8")
    return yml


def test_a_plan_after_a_wire_moved_off_a_crimped_pin_passes_its_own_check(
    reworked: Path, tmp_path: Path
) -> None:
    """Fails before: `Pinout I33: expected 'EX-CRIMP-20 with positioner EX-POS-20', found
    nothing`."""
    view = load_harness(reworked)
    assert verify_plan(write_plan(view, tmp_path / "W101.ods"), view) == []


def test_the_plan_writes_no_crimp_tool_on_an_unwired_pin(reworked: Path, tmp_path: Path) -> None:
    """The writer did not change: the unwired pin 3 of TRX_J1 keeps its contact part in the plan,
    but no crimp tool (nothing is crimped there)."""
    from hds.ods.plan.part_sheets import pinout_body

    view = load_harness(reworked)
    rows = [[c.value for c in row] for row in pinout_body(view)]
    start = next(i for i, r in enumerate(rows) if len(r) == 1 and "TRX_J1" in str(r[0]))
    pin3 = next(r for r in rows[start + 1 :] if r[0] == "3")
    assert pin3[7] not in ("", None)  # the contact part is still named
    assert pin3[8] == ""  # no crimp tool


# ---- E2E-H-04: which texts draw ------------------------------------------------------------------
TEXTS = [
    ("Smith & Sons", "&"),
    ("D-sub <9>", "<"),
    ("keep > 5 mm", ">"),
    ("P&N", "&"),
    ("a <= b", "<"),
    ("&foo;", "&"),
    ("&AMP;", "&"),
    ("x &amp y", "&"),
    ("<br>", "<"),
    ("<b>open", "<"),
    ("<i>a</I>", "<"),
    ("<b><i>x</b></i>", "<"),
    ("<hr/>", "<"),
    ('<a href="https://example.com">L & M</a>', "&"),
    ("Smith &amp; Sons", None),
    ("&#38; &#x26; &nbsp; &apos;", None),
    ("<b>bold</b> <I>it</I> a<br/>b a<BR />b", None),
    ('<font color="red">r</font><sub>1</sub><sup>2</sup>', None),
    ('<a href="https://example.com">Molex</a>', None),
    ("plain text (with brackets) and 5 mm", None),
]


@pytest.mark.parametrize(("text", "char"), TEXTS)
def test_the_check_of_a_text_agrees_with_graphviz(text: str, char: str | None) -> None:
    """The verdict of `undrawable_char` is what upstream WireViz and Graphviz do."""
    assert undrawable_char(text) == char
    assert _draws(_harness(notes=text)) is (char is None)


def test_every_drawn_field_of_a_connector_and_a_cable_is_read() -> None:
    data = {
        "connectors": {
            "X&1": {"pins": ["A&B", 2], "pinlabels": ["S<1", "ok"], "manufacturer": "M & N"},
            "X2": {"pincount": 1, "additional_components": [{"type": "Sleeve & tube", "qty": 1}]},
        },
        "cables": {"W1": {"wirecount": 1, "wirelabels": ["a>b"], "notes": "fine"}},
        "additional_bom_items": [{"description": "Tape & glue", "qty": 1}],  # not drawn
    }
    got = [(p.item, p.field, p.char) for p in text_problems(data)]
    assert got == [
        ("X&1", "name", "&"),
        ("X&1", "pins 1", "&"),
        ("X&1", "pinlabels 1", "<"),
        ("X&1", "manufacturer", "&"),
        ("X2", "additional_components 1 type", "&"),
        ("W1", "wirelabels 1", ">"),
    ]


def test_no_shipped_or_upstream_example_has_a_text_that_cannot_be_drawn() -> None:
    import yaml

    for yml in [*ROOT.glob("examples/*.yml"), *ROOT.glob("tutorial/*.yml")]:
        data = yaml.safe_load(yml.read_text(encoding="utf-8"))
        assert text_problems(data) == [], yml.name
    for yml in (ROOT / "src" / "hds" / "examples").rglob("*.yml"):
        assert text_problems(load_harness(yml).yaml_data) == [], yml.name


def test_only_the_texts_that_an_edit_adds_are_new() -> None:
    before = _harness(manufacturer="A & B")
    after = _harness(manufacturer="A & B", mpn="P<1>")
    assert [(p.field, p.char) for p in new_text_problems(before, after)] == [("mpn", "<")]
    assert new_text_problems(before, before) == []
    assert new_text_problems(after, _harness(manufacturer="A & B")) == []


# ---- E2E-H-04: Check and the failed drawing --------------------------------------------------
def test_check_names_the_text_that_cannot_be_drawn() -> None:
    """Fails before: Check said 0 errors for a harness that no WireViz could draw."""
    report = run_drc(view_of(_harness(manufacturer="Smith & Sons", type="D-sub <9>")))
    found = [f for f in report.findings if f.rule_id == "text-not-drawable"]
    assert [f.severity for f in found] == ["error", "error"]
    assert [f.target for f in found] == ["X1", "X1"]
    assert "Connector X1, manufacturer: the text “Smith & Sons” holds “&”" in found[0].message
    assert "write “and” for “&”" in found[0].message
    assert "type: the text “D-sub <9>” holds “<”" in found[1].message


def test_check_of_a_harness_that_draws_has_no_such_finding() -> None:
    report = run_drc(view_of(_harness(manufacturer="Smith &amp; Sons")))
    assert not [f for f in report.findings if f.rule_id == "text-not-drawable"]


def test_a_failed_export_names_the_text_not_the_graphviz_error(tmp_path: Path) -> None:
    """Fails before: `WireViz cannot render h.yml: Command '[PosixPath('dot'), ...` with the raw
    Graphviz text."""
    import yaml

    yml = tmp_path / "h.yml"
    yml.write_text(yaml.safe_dump(_harness(manufacturer="Smith & Sons")), encoding="utf-8")
    with pytest.raises(HarnessError) as err:
        render_files(yml, tmp_path / "out", ["svg"])
    text = str(err.value)
    assert text.startswith("WireViz cannot render h.yml: Connector X1, manufacturer: the text")
    assert "dot" not in text
    assert explain({"connectors": {}}) == ""


# ---- E2E-H-15: plain texts for hand-edited shapes -----------------------------------------------
SHAPES = [
    (
        ('pins: [1, 2, 3]\n    pinlabels: [+28V, "", RTN]', "pins: 3"),
        "Connector J1: pins is 3, not a list: write it as [a, b, ...]. For 3 pins numbered "
        "from 1, write pincount: 3.",
    ),
    (
        ("    type: D-sub\n", "    type: D-sub\n    colour_bogus: 7\n"),
        "Connector J1 has the key colour_bogus, which WireViz does not know.",
    ),
    (("    type: D-sub\n", "    type: D-sub\n    pincolour: [RD]\n"), "(did you mean pincolors?)"),
    (
        ("  W1:\n    wirecount: 2\n    colors: [RD, BK]\n", "  W1:\n    colors: RD\n"),
        "Cable W1: colors is 'RD', not a list",
    ),
    (
        (
            "  W1:\n    wirecount: 2\n    colors: [RD, BK]\n    gauge: 20 AWG\n"
            "    length: 1.5\n    length_unit: m\n",
            "  W1:\n",
        ),
        "Cable W1 has nothing under its name: give its wires (wirecount or colors), or remove it.",
    ),
    (
        ("wirecount: 2\n    colors: [RD, BK]", "wirecount: 1\n    colors: [RD]"),
        "Cable W1 has 1 wire (wirecount and colors), but a connection set uses its wire 2: "
        "WireViz cannot draw it. Give the cable 2 wires, or correct the connection set.",
    ),
]


@pytest.mark.parametrize(("change", "said"), SHAPES, ids=lambda x: str(x)[:20])
def test_a_hand_edited_shape_gets_a_plain_message_with_its_line(
    change: tuple[str, str], said: str, tmp_path: Path
) -> None:
    """Fails before: "object of type 'int' has no len()", "Connector.__init__() got an unexpected
    keyword argument", "'NoneType' object has no attribute 'get'", "'in <string>' requires
    string as left operand"; the wire count one opened and could not be drawn."""
    text = POWER_LEAD.read_text(encoding="utf-8")
    assert change[0] in text
    yml = tmp_path / "h.yml"
    yml.write_text(text.replace(change[0], change[1], 1), encoding="utf-8")
    for read in (load_harness, HarnessDoc.load):
        with pytest.raises(HarnessError) as err:
            read(yml)
        message = str(err.value)
        assert said in message
        assert message.startswith("h.yml, line ")
        assert "NoneType" not in message and "__init__" not in message


def test_the_wire_numbers_of_the_shipped_examples_are_all_there() -> None:
    for yml in (ROOT / "src" / "hds" / "examples").rglob("*.yml"):
        load_harness(yml)


# ---- E2E-H-16: a sidecar key that YAML reads as something else ---------------------------------
def test_a_sidecar_key_no_is_named_with_its_quotes_not_removed(tmp_path: Path) -> None:
    """Fails before: "pins.K1.False: connector K1 has no pin False ... Remove the key from the
    sidecar", which invited the person to delete the pin data of NO."""
    yml = tmp_path / "h.yml"
    yml.write_text(
        'connectors:\n  K1:\n    pins: [NC, "NO", COM]\n  K2:\n    pincount: 1\n'
        'cables:\n  W1:\n    wirecount: 1\nconnections:\n  - - K1: ["NO"]\n    - W1: [1]\n'
        "    - K2: [1]\n",
        encoding="utf-8",
    )
    (tmp_path / "h.meta.yaml").write_text("pins:\n  K1:\n    NO: {role: signal}\n", "utf-8")
    for read in (load_harness, HarnessDoc.load):
        with pytest.raises(MetaError) as err:
            read(yml)
        message = str(err.value)
        assert "YAML reads the key NO (line 3) as false" in message
        assert "write it as 'NO' (in quotes)" in message
        assert "Remove the key" not in message
    (tmp_path / "h.meta.yaml").write_text("pins:\n  K1:\n    'NO': {role: signal}\n", "utf-8")
    assert load_harness(yml).meta.pins["K1"]["NO"].role == "signal"


def test_a_sidecar_key_that_names_nothing_still_says_remove_it(tmp_path: Path) -> None:
    yml = tmp_path / "h.yml"
    shutil.copy(POWER_LEAD, yml)
    (tmp_path / "h.meta.yaml").write_text("pins:\n  J1:\n    '9': {role: signal}\n", "utf-8")
    with pytest.raises(MetaError, match="Remove the key from the sidecar"):
        load_harness(yml)
