# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R100: the connector label `MPN [HARNESS:DEVICE:DEVICE CONNECTOR]` (R-CLBL-01 to R-CLBL-09).

The field `{mpn}` (the WireViz `mpn`, else the `part_number` of the sidecar `part_id` in a
reviewed `parts.json`, else `to fill in`), the named format `mpn_harness_device_connector`, the
new default (the typed sidecar label, else the MPN form), the field `{no}` with `plan.json`
`label_not_connected`, and the places that show the label: Labels, the connector headings, the
harness sheet of the 5.3 layout. The independent check (`hds.ods.verify`, `verify53`) agrees.

All names, part numbers and signals are EXAMPLE values, not a real design."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from test_ods_plan import sheets_of
from test_plan_extensions import bench, body, view_of_bench  # noqa: F401 (bench: a fixture)

from hds.adapter import HarnessView, view_of
from hds.config import (
    LABEL_DEFAULT,
    LABEL_FIELDS,
    LABEL_FORMATS,
    ConfigError,
    connector_label_text,
    label_format,
    label_mpn,
    label_not_connected,
    load_config,
    not_connected_text,
)
from hds.meta import Meta
from hds.ods import TO_FILL, verify_plan, write_plan
from hds.ods.plan import connector_label, plan_bytes
from hds.ods.verify53 import label_of

FORMAT = "mpn_harness_device_connector"
NO_PATTERN = "{mpn} [{harness}:{device}:{connector}] {no}"


def _config(folder: Path, plan: dict[str, Any] | None, parts: dict[str, Any] | None = None) -> Path:
    folder.mkdir(exist_ok=True)
    if plan is not None:
        (folder / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    if parts is not None:
        (folder / "parts.json").write_text(json.dumps(parts), encoding="utf-8")
    return folder


HARNESS: dict[str, Any] = {
    "connectors": {
        "P1": {
            "type": "EX-MD25",
            "mpn": "EX-MD25S-01",
            "pins": [1, 2, 3, 4],
            "pinlabels": ["+28V", "SGND", "SGND_B", "RTN"],
        },  # fmt: skip
        "P2": {"type": "EX-MD25", "pins": [1, 2, 3, 4], "pinlabels": ["+28V", "", "", "RTN"]},
        "P3": {"type": "EX-MD09", "pins": [1, 2], "pinlabels": ["+28V", "RTN"]},
    },
    "cables": {"W1": {"wirecount": 2, "colors": ["RD", "BK"]}, "W2": {"wirecount": 1}},
    "connections": [
        [{"P1": [1, 4]}, {"W1": [1, 2]}, {"P2": [1, 4]}],
        [{"P3": [1]}, {"W2": [1]}, {"P2": [2]}],
    ],
}
SIDECAR = {
    "connectors": {
        "P1": {"mates_device": "CDH", "mates_connector": "J3"},
        "P2": {"mates_device": "PCDU", "mates_connector": "J7", "part_id": "EX-CONN-25"},
        "P3": {},
    }
}
PARTS = {"placeholder": False, "parts": {"EX-CONN-25": {"part_number": "EX-MD25P-02"}}}


def _view(tmp_path: Path, plan: dict[str, Any] | None, parts: dict[str, Any] | None = PARTS,
          sidecar: dict[str, Any] = SIDECAR) -> HarnessView:  # fmt: skip
    config = load_config(_config(tmp_path / "config", plan, parts))
    return view_of(HARNESS, Meta.from_dict(sidecar), config, tmp_path / "H1.yml")


def _labels(view: HarnessView) -> dict[str, str | None]:
    return {c.id: connector_label(view, c) for c in view.connectors()}


# ---- the config (R-CLBL-01) ---------------------------------------------------------------------


def test_the_named_format_and_the_fields_are_offered() -> None:
    assert FORMAT in LABEL_FORMATS and "sidecar" in LABEL_FORMATS
    assert {"mpn", "no"} <= set(LABEL_FIELDS)
    assert label_format(load_config(None)) == LABEL_DEFAULT  # no plan.json: the new default


def test_plan_json_takes_the_format_and_the_not_connected_patterns(tmp_path: Path) -> None:
    folder = _config(tmp_path, {"placeholder": False, "label_format": FORMAT,
                                "label_not_connected": ["SGND*", "SHIELD"]})  # fmt: skip
    config = load_config(folder)
    assert label_format(config) == FORMAT
    assert label_not_connected(config) == ("SGND*", "SHIELD")
    _config(tmp_path, {"placeholder": True, "label_not_connected": ["SGND*"]})
    assert label_not_connected(load_config(tmp_path)) == ()  # not reviewed: not used


@pytest.mark.parametrize("value", ["SGND*", [], [""], [1]])
def test_label_not_connected_is_strict(tmp_path: Path, value: object) -> None:
    _config(tmp_path, {"label_not_connected": value})
    with pytest.raises(ConfigError, match="label_not_connected: give a list of signal-name"):
        load_config(tmp_path)


# ---- the text of a label (R-CLBL-02, R-CLBL-03) -------------------------------------------------


def test_the_mpn_format_and_the_default() -> None:
    values = {"harness": "H1", "device": "CDH", "connector": "J3", "id": "P1", "mpn": "EX-1"}
    assert connector_label_text(FORMAT, values) == "EX-1 [H1:CDH:J3]"
    assert connector_label_text(LABEL_DEFAULT, values) == "EX-1 [H1:CDH:J3]"
    typed = {**values, "label": "MY LABEL (EXAMPLE)"}
    assert connector_label_text(LABEL_DEFAULT, typed) == "MY LABEL (EXAMPLE)"  # typed wins
    assert connector_label_text(FORMAT, typed) == "EX-1 [H1:CDH:J3]"  # the named form is fixed
    assert connector_label_text("sidecar", values) is None  # sidecar stays as before
    assert connector_label_text("sidecar", typed) == "MY LABEL (EXAMPLE)"
    nothing = {"harness": "H1", "id": "P3"}
    assert connector_label_text(FORMAT, nothing) == f"{TO_FILL} [H1:P3]"
    inline = {"harness": "H1", "device": "W011", "connector": "J5", "mpn": "EX-2"}
    assert connector_label_text(LABEL_DEFAULT, inline) == "EX-2 [H1:W011:J5]"


def test_the_mpn_comes_from_wireviz_then_from_the_parts() -> None:
    parts = {"EX-CONN-25": {"part_number": "EX-MD25P-02"}}
    assert label_mpn("EX-MD25S-01", "EX-CONN-25", parts) == "EX-MD25S-01"
    assert label_mpn(None, "EX-CONN-25", parts) == "EX-MD25P-02"
    assert label_mpn("", "EX-OTHER", parts) == ""
    assert label_mpn(None, None, parts) == ""


def test_no_names_each_signal_left_open_on_purpose() -> None:
    pins = ["1", "2", "3", "4", "5"]
    signals = {"1": "+28V", "2": "SGND", "3": "SGND_B", "4": "SGND", "5": "AGND"}
    assert not_connected_text(["SGND*"], pins, signals, {"1"}) == "no SGND, no SGND_B"
    assert not_connected_text(["SGND*"], pins, signals, {"2", "3", "4"}) == ""
    assert not_connected_text(["sgnd*"], pins, signals, set()) == ""  # case matters
    assert not_connected_text(["SGND", "AGND"], pins, signals, set()) == "no SGND, no AGND"
    pattern = {"harness": "H1", "device": "CDH", "connector": "J3", "mpn": "EX-1"}
    assert connector_label_text(NO_PATTERN, {**pattern, "no": ""}) == "EX-1 [H1:CDH:J3]"
    assert connector_label_text(NO_PATTERN, {**pattern, "no": "no SGND"}) == (
        "EX-1 [H1:CDH:J3] no SGND"
    )


# ---- the plan reads the harness, the sidecar and the parts (R-CLBL-04) --------------------------


def test_the_plan_labels_by_default(tmp_path: Path) -> None:
    assert _labels(_view(tmp_path, None)) == {
        "P1": "EX-MD25S-01 [H1:CDH:J3]",  # the WireViz mpn
        "P2": "EX-MD25P-02 [H1:PCDU:J7]",  # the part number of its part_id
        "P3": f"{TO_FILL} [H1:P3]",  # no MPN, plugs into nothing
    }


def test_a_typed_label_wins_and_sidecar_stays_selectable(tmp_path: Path) -> None:
    sidecar = json.loads(json.dumps(SIDECAR))
    sidecar["connectors"]["P1"]["label"] = "P1 TO CDH (EXAMPLE)"
    assert _labels(_view(tmp_path, None, sidecar=sidecar))["P1"] == "P1 TO CDH (EXAMPLE)"
    plan = {"placeholder": False, "label_format": "sidecar"}
    assert _labels(_view(tmp_path, plan, sidecar=sidecar)) == {
        "P1": "P1 TO CDH (EXAMPLE)",
        "P2": None,
        "P3": None,
    }


def test_parts_that_nobody_reviewed_give_no_mpn(tmp_path: Path) -> None:
    parts = {**PARTS, "placeholder": True}
    assert _labels(_view(tmp_path, None, parts))["P2"] == f"{TO_FILL} [H1:PCDU:J7]"


def test_the_no_field_in_a_pattern_of_the_team(tmp_path: Path) -> None:
    plan = {"placeholder": False, "label_format": NO_PATTERN, "label_not_connected": ["SGND*"]}
    view = _view(tmp_path, plan)
    assert _labels(view) == {
        "P1": "EX-MD25S-01 [H1:CDH:J3] no SGND, no SGND_B",
        "P2": "EX-MD25P-02 [H1:PCDU:J7]",  # nothing left open: no trailing space
        "P3": f"{TO_FILL} [H1:{TO_FILL}:{TO_FILL}]",
    }


@pytest.mark.parametrize(
    "plan",
    [
        None,
        {"placeholder": False, "label_format": "sidecar"},
        {"placeholder": False, "label_format": "harness_device_connector"},
        {"placeholder": False, "label_format": "type_harness_device_connector"},
        {"placeholder": False, "label_format": FORMAT},
        {"placeholder": False, "label_format": NO_PATTERN, "label_not_connected": ["SGND*"]},
        {"placeholder": False, "label_format": "{label}/{type}/{id} {no}"},
    ],
)
def test_the_check_works_the_label_out_again(tmp_path: Path, plan: dict[str, Any] | None) -> None:
    view = _view(tmp_path, plan)
    for c in view.connectors():
        assert label_of(view, c) == (connector_label(view, c) or "")


# ---- the sheets (R-CLBL-05, R-CLBL-06) ----------------------------------------------------------


def _bench_with_mpn(bench: Path) -> None:  # noqa: F811
    data = yaml.safe_load(bench.read_text(encoding="utf-8"))
    data["connectors"]["J2"]["mpn"] = "EX-DS05P-01"
    bench.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def test_labels_and_headings_show_the_default(bench: Path, tmp_path: Path) -> None:  # noqa: F811
    _bench_with_mpn(bench)
    view = view_of_bench(bench)
    sheets = sheets_of(plan_bytes(view))
    data = body(sheets["Labels"])
    assert data[2:4] == [
        ["J1", "connector", "", "", "J1 TO OBC (EXAMPLE)"],  # typed: kept
        ["J2", "connector", "", "", f"EX-DS05P-01 [bench:PCDU (EXAMPLE):{TO_FILL}]"],
    ]
    j2 = next(str(r[0]) for r in sheets["Production"] if str(r[0]).startswith("J2 · "))
    assert j2.endswith(f" · label: EX-DS05P-01 [bench:PCDU (EXAMPLE):{TO_FILL}]")
    out = write_plan(view, tmp_path / "bench.ods")
    assert verify_plan(out, view) == []


def test_the_harness_sheet_of_the_5_3_layout_shows_the_label(bench: Path) -> None:  # noqa: F811
    _bench_with_mpn(bench)
    sheets = sheets_of(plan_bytes(view_of_bench(bench, FORMAT)))
    rows = sheets["bench"]
    heads = [r[7] for i, r in enumerate(rows[1:], 1) if rows[i - 1][7:8] == ["Harness Side"]]
    assert heads and all(str(h).endswith("]") for h in heads)
    assert set(heads) <= {
        f"{TO_FILL} [bench:OBC (EXAMPLE):J5]",
        f"EX-DS05P-01 [bench:PCDU (EXAMPLE):{TO_FILL}]",
    }


def test_a_plan_of_the_old_default_is_found(bench: Path, tmp_path: Path) -> None:  # noqa: F811
    _bench_with_mpn(bench)
    out = write_plan(view_of_bench(bench, "sidecar"), tmp_path / "bench.ods")
    (bench.parent / "config" / "plan.json").unlink()  # no format: the new default
    problems = verify_plan(out, view_of_bench(bench))
    assert any("EX-DS05P-01 [bench:PCDU (EXAMPLE)" in p for p in problems), problems
