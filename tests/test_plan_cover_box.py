# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The cover of the harness plan from the team's `plan.json` (`cover_document_number`,
`cover_release`, `cover_company`, `cover_contact`) and the box side of a device connector in the
sidecar (`box_type`, `box_gender`, given by a library device): R-PLAN-40 to R-PLAN-44. Both are
optional: without them the plan reads `to fill in` as before."""

from __future__ import annotations

import io
import json
import shutil
from contextlib import redirect_stdout
from pathlib import Path

import pytest
from test_plan53 import cells_of, formula, text

from hds.adapter import load_harness
from hds.cli import main
from hds.config import COVER_KEYS, ConfigError, cover_pattern_fields, load_config
from hds.drc import run_drc
from hds.library import add_device, find_device, load_library, update_entry
from hds.meta import ConnectorMeta, Meta, MetaError
from hds.ods import TO_FILL, verify_plan, write_plan
from hds.ods.plan import plan_bytes
from hds.schema import meta_schema
from hds.yaml_writer import HarnessDoc

FIX = Path(__file__).parent / "fixtures" / "plan53"
COVER = {
    "cover_document_number": "DOC-{harness}-{revision} (EXAMPLE)",
    "cover_release": "Released (EXAMPLE)",
    "cover_company": "EXAMPLE Company",
    "cover_contact": "EXAMPLE person, {kind} lead",
}


def project(tmp_path: Path, plan: dict[str, object] | None, box: bool = False) -> Path:
    """A copy of the fixture link.yml with a config folder holding `plan` as plan.json, and with
    `box`, the box side of X1 in the sidecar."""
    for name in ("link.yml", "link.meta.yaml"):
        shutil.copy(FIX / name, tmp_path / name)
    if box:
        meta = tmp_path / "link.meta.yaml"
        old = "part_id: CONN-EX-09M,"
        body = meta.read_text(encoding="utf-8")
        assert old in body
        meta.write_text(
            body.replace(old, f"{old} box_type: D-sub 9 (EXAMPLE), box_gender: female,"),
            encoding="utf-8",
        )
    config = tmp_path / "config"
    config.mkdir()
    if plan is not None:
        (config / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    return tmp_path / "link.yml"


def plan_of(tmp_path: Path, path: Path) -> tuple[bytes, list[str]]:
    view = load_harness(path, config_dir=path.parent / "config")
    out = write_plan(view, tmp_path / "plan.ods")
    return out.read_bytes(), verify_plan(out, view)


def run(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with redirect_stdout(out):
        code = main(list(argv))
    return code, out.getvalue()


# ---- the cover ---------------------------------------------------------------------------------


def test_the_cover_takes_the_team_values_of_plan_json(tmp_path: Path) -> None:
    path = project(tmp_path, {"placeholder": False, **COVER})
    data, problems = plan_of(tmp_path, path)
    assert problems == []
    c = cells_of(data, "Cover")
    assert text(c, "F2") == "DOC-link-B (EXAMPLE)"  # {harness} and the latest {revision}
    assert text(c, "F4") == "Released (EXAMPLE)"
    assert text(c, "A21") == "EXAMPLE Company"
    assert text(c, "D37") == "EXAMPLE person, EM lead"  # {kind}


def test_without_the_keys_the_cover_reads_to_fill_in_as_before(tmp_path: Path) -> None:
    for plan in (None, {"placeholder": False}, {"placeholder": True, **COVER}):
        sub = tmp_path / str(len(list(tmp_path.iterdir())))
        sub.mkdir()
        data, problems = plan_of(sub, project(sub, plan))
        assert problems == []
        c = cells_of(data, "Cover")
        assert [text(c, a) for a in ("F2", "F4", "A21", "D37")] == [TO_FILL] * 4, plan


def test_a_field_without_a_value_leaves_the_cell_to_fill_in(tmp_path: Path) -> None:
    path = project(tmp_path, {"placeholder": False, "cover_document_number": "DOC-{pn}"})
    meta = tmp_path / "link.yml"
    meta.write_text(meta.read_text(encoding="utf-8").replace("  pn: HAR-EX-0001\n", ""))
    data, problems = plan_of(tmp_path, path)
    assert problems == []
    assert text(cells_of(data, "Cover"), "F2") == TO_FILL


def test_the_company_of_the_harness_comes_before_the_team_company(tmp_path: Path) -> None:
    path = project(tmp_path, {"placeholder": False, **COVER})
    body = path.read_text(encoding="utf-8")
    path.write_text(body.replace("metadata:\n", "metadata:\n  company: Own company (EXAMPLE)\n"))
    data, problems = plan_of(tmp_path, path)
    assert problems == []
    assert text(cells_of(data, "Cover"), "A21") == "Own company (EXAMPLE)"


def test_a_cover_value_is_checked_when_the_file_is_read(tmp_path: Path) -> None:
    assert cover_pattern_fields("DOC-{harness}-{revision}") == ("harness", "revision")
    assert cover_pattern_fields("Plain text {{braces}}") == ()
    for bad in ("", " x", "two\nlines", "{device}", "{harness:>5}", 3):
        assert cover_pattern_fields(bad) is None, bad
        (tmp_path / "plan.json").write_text(
            json.dumps({"placeholder": False, "cover_document_number": bad}), encoding="utf-8"
        )
        with pytest.raises(ConfigError, match="cover_document_number"):
            load_config(tmp_path)


def test_config_set_writes_a_cover_value(tmp_path: Path) -> None:
    path = project(tmp_path, {"placeholder": False})
    config = str(path.parent / "config")
    for key, value in COVER.items():
        code, _ = run("config", config, "--set", f"plan.{key}", value)
        assert code == 0
    written = json.loads((path.parent / "config" / "plan.json").read_text(encoding="utf-8"))
    assert {k: written[k] for k in COVER_KEYS} == COVER
    code, _ = run("config", config, "--set", "plan.cover_release", "{nofield}")
    assert code != 0


# ---- the box side ------------------------------------------------------------------------------


def test_the_sidecar_holds_the_box_side_and_is_strict() -> None:
    m = Meta.from_dict({"connectors": {"J1": {"box_type": "D-sub 9", "box_gender": "plug"}}})
    assert (m.connector("J1").box_type, m.connector("J1").box_gender) == ("D-sub 9", "plug")
    for bad in (["male"], {"a": 1}):
        with pytest.raises(MetaError, match=r"connectors\.J1\.box_gender"):
            Meta.from_dict({"connectors": {"J1": {"box_gender": bad}}})
    props = meta_schema()["properties"]["connectors"]["additionalProperties"]["properties"]
    assert {"box_type", "box_gender"} <= set(props)


def test_a_con_sheet_shows_the_type_and_gender_of_the_box_connector(tmp_path: Path) -> None:
    data, problems = plan_of(tmp_path, project(tmp_path, None, box=True))
    assert problems == []
    c = cells_of(data, "CON_PCDU (EXAMPLE)-J1")
    assert [text(c, f"B{r}") for r in (6, 7, 8)] == ["D-sub 9 (EXAMPLE)", "6", "female"]
    assert text(c, "B9") == "D-sub 9 (EXAMPLE) 6 female"
    assert formula(c, "B9") == '[.B6]&" "&[.B7]&" "&[.B8]'
    assert text(c, "B11") == "PCDU (EXAMPLE) [J1]: Power and data; D-sub 9 (EXAMPLE) 6 female"
    other = cells_of(data, "CON_OBC (EXAMPLE)-J3")  # no box side: as before
    assert [text(other, f"B{r}") for r in (6, 8)] == [TO_FILL, TO_FILL]


DEVICE_YML = """\
connectors:
  J1:
    type: D-sub 9 (EXAMPLE)
    subtype: female
    pins: [1, 2]
connections:
- [J1]
"""
DEVICE_META = """\
connectors:
  J1: {interface: Power (EXAMPLE), box_type: D-sub 9 (EXAMPLE), box_gender: male}
"""


def test_a_library_device_gives_the_box_side_and_drift_compares_it(tmp_path: Path) -> None:
    lib = tmp_path / "lib"
    lib.mkdir()
    (lib / "PCDU.yml").write_text(DEVICE_YML, encoding="utf-8")
    (lib / "PCDU.meta.yaml").write_text(DEVICE_META, encoding="utf-8")
    config = tmp_path / "config"
    config.mkdir()
    (config / "library.json").write_text(json.dumps({"folder": "../lib"}), encoding="utf-8")
    doc = HarnessDoc()
    assert add_device(doc, find_device(load_library(lib), "PCDU")) == ["PCDU_J1"]
    m: ConnectorMeta = doc.meta.connector("PCDU_J1")
    assert (m.box_type, m.box_gender) == ("D-sub 9 (EXAMPLE)", "male")
    doc.add_connector("X1", "2")
    doc.add_wire(("X1", "1"), ("PCDU_J1", "1"))  # WireViz draws a connector that has a wire
    path = tmp_path / "h.yml"
    doc.save(path)
    assert not [f for f in run_drc(load_harness(path, config_dir=config)).findings
                if f.rule_id == "library-drift"]  # fmt: skip
    meta = lib / "PCDU.meta.yaml"
    meta.write_text(DEVICE_META.replace("box_gender: male", "box_gender: socket"))
    found = [f.message for f in run_drc(load_harness(path, config_dir=config)).findings
             if f.rule_id == "library-drift"]  # fmt: skip
    assert len(found) == 1 and "box_gender" in found[0], found
    doc = HarnessDoc.load(path)
    update_entry(doc, "PCDU_J1", load_library(lib).find("PCDU"))
    assert doc.meta.connector("PCDU_J1").box_gender == "socket"


def test_the_plan_bytes_without_new_values_do_not_change() -> None:
    """A harness without the new fields and without a config: the same plan as before (the
    golden plan files of the other tests stay as they are)."""
    view = load_harness(FIX / "link.yml")
    data = plan_bytes(view)
    c = cells_of(data, "Cover")
    assert [text(c, a) for a in ("F2", "F4", "A21", "D37")] == [TO_FILL] * 4
