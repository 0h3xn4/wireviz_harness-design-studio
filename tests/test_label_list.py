# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R142: the label list for a label printer, `<stem>.labels.csv` (R-CLBL-10 to R-CLBL-16).

The list holds the rows of the plan's *Labels* sheet that are labels to print, with the same
text; it is written by `export --labels` (one harness and `--project`), listed in the provenance,
and an export without it warns about an old one. A label that is not filled in is left out and
named in a warning.

All names are EXAMPLE values of the flatsat example, not a real design."""

from __future__ import annotations

import csv
import io
import shutil
from pathlib import Path

import pytest

from hds.adapter import load_harness
from hds.cli import main
from hds.export import LABELS_SUFFIX, OLD_LABELS, STEP_LABELS, export_harness
from hds.ods import LABEL_LIST_HEAD, LABEL_LIST_SUFFIX, label_list, write_plan

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


def _flatsat(tmp_path: Path, only: str | None = None) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder, ignore=shutil.ignore_patterns("inputs"))
    if only is not None:
        for other in folder.glob("W*.yml"):
            if other.stem != only:
                other.unlink()
                other.with_suffix(".meta.yaml").unlink(missing_ok=True)
    return folder / "W201.yml"


def _rows(path: Path) -> list[list[str]]:
    return list(csv.reader(io.StringIO(path.read_bytes().decode("utf-8-sig"), newline="")))


def _labels_sheet(plan: Path) -> list[list[str]]:
    from test_ods_plan import sheets_of

    rows = sheets_of(plan.read_bytes())["Labels"]
    head = next(n for n, r in enumerate(rows) if r[:5] == ["Item", "Kind", "End", "At", "Label"])
    return [[str(c) for c in r[:5]] for r in rows[head + 1 :] if r]


def test_the_list_holds_the_labels_of_the_sheet_with_the_same_text(tmp_path: Path) -> None:
    """R-CLBL-11: one row per label to print, the same text and order as the Labels sheet (the
    harness kind row is not a label to print)."""
    for name in ("W201", "W101", "W202"):
        view = load_harness(FLATSAT / f"{name}.yml", None, FLATSAT / "config")
        plan = write_plan(view, tmp_path / f"{name}.ods")
        sheet = [r for r in _labels_sheet(plan) if r[1] != "harness kind"]
        labels = label_list(view)
        assert labels.missing == []
        assert [list(r[1:6]) for r in labels.rows] == sheet
        assert {r[0] for r in labels.rows} == {name}
        assert {r[6] for r in labels.rows} == {"1"}
        kinds = [r[2] for r in labels.rows]
        assert kinds[0] == "harness" and "connector" in kinds and "wire" in kinds


def test_the_export_writes_the_list_only_when_asked(tmp_path: Path) -> None:
    """R-CLBL-10, R-CLBL-12: UTF-8 with a byte order mark, CRLF, fixed columns; listed in the
    provenance file; not written without `labels`."""
    from hds.provenance import provenance_path, read_provenance

    yml = _flatsat(tmp_path)
    config = yml.parent / "config"
    plain = export_harness(yml, tmp_path / "a", config_dir=config)
    assert plain.ok and plain.labels is None
    assert not (tmp_path / "a" / f"W201{LABELS_SUFFIX}").exists()
    steps: list[str] = []
    out = tmp_path / "b"
    done = export_harness(yml, out, config_dir=config, labels=True, progress=steps.append)
    path = out / f"W201{LABEL_LIST_SUFFIX}"
    assert done.ok, (done.failed, done.plan_problems)
    assert STEP_LABELS in steps and path in done.files
    assert done.labels is not None and done.labels.path == path
    data = path.read_bytes()
    assert data.startswith(b"\xef\xbb\xbfHarness,Item,Kind,End,At,Label,Count\r\n")
    assert b"\n" not in data.replace(b"\r\n", b"")
    rows = _rows(path)
    assert tuple(rows[0]) == LABEL_LIST_HEAD
    assert ["W201", "PCDU_J7", "connector", "", "", "EGSE W201/PCDU/J7 (EX-DS09P-BS)", "1"] in rows
    assert ["W201", "W1:1", "wire", "B", "S1.IN1", "W201-W1-1", "1"] in rows
    assert not any(r[2] == "harness kind" for r in rows)
    listed = {o["file"] for o in read_provenance(provenance_path(out, "W201"))["outputs"]}
    assert path.name in listed
    assert main(["export", str(yml), "--config", str(config), "-o", str(out), "--check"]) == 0


def test_a_label_not_filled_in_is_left_out_and_named(tmp_path: Path) -> None:
    """R-CLBL-13: nobody prints `to fill in`; the export names what was left out."""
    import yaml

    yml = _flatsat(tmp_path)
    meta = yml.with_suffix(".meta.yaml")
    data = yaml.safe_load(meta.read_text(encoding="utf-8"))
    data["harness"].pop("label", None)
    meta.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    view = load_harness(yml, None, yml.parent / "config")
    labels = label_list(view)
    assert labels.missing == ["harness label W201"] and labels.missing_count == 1
    assert not any(r[2] == "harness" for r in labels.rows)
    assert "to fill in" not in labels.csv()
    done = export_harness(yml, tmp_path / "out", config_dir=yml.parent / "config", labels=True)
    note = labels.note(f"W201{LABELS_SUFFIX}")
    assert note in done.warnings
    assert "1 label is not filled in" in note and ": harness label W201." in note


def test_the_warning_counts_many_items() -> None:
    from hds.ods import LabelList

    labels = LabelList(missing=[f"W{n}:1" for n in range(1, 10)], missing_count=18)
    note = labels.note("H.labels.csv")
    assert note.startswith("H.labels.csv: 18 labels are not filled in, so they are not in")
    assert "W1:1, W2:1, W3:1, W4:1, W5:1, W6:1 and 3 more." in note
    assert LabelList().note("H.labels.csv") == ""


def test_an_export_without_the_list_warns_about_an_old_one(tmp_path: Path) -> None:
    """R-CLBL-14: an old label list would put old labels on the harness."""
    from hds.provenance import provenance_path, read_provenance

    yml = _flatsat(tmp_path)
    out, config = tmp_path / "out", yml.parent / "config"
    first = export_harness(yml, out, config_dir=config, labels=True)
    assert not any("earlier export" in w for w in first.warnings)
    again = export_harness(yml, out, config_dir=config)
    old = OLD_LABELS.format(name=f"W201{LABELS_SUFFIX}", folder=out, by_hand="")
    assert old in again.warnings
    listed = {o["file"] for o in read_provenance(provenance_path(out, "W201"))["outputs"]}
    assert f"W201{LABELS_SUFFIX}" not in listed


def test_the_command_line_option(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """R-CLBL-15: `export --labels`; not with `--check`."""
    yml = _flatsat(tmp_path)
    out = tmp_path / "out"
    code = main(["export", str(yml), "--config", str(yml.parent / "config"), "-o", str(out),
                 "--labels"])  # fmt: skip
    assert code in (0, 1)
    assert (out / "W201.labels.csv").is_file()
    assert "W201.labels.csv" in capsys.readouterr().out
    assert main(["export", str(yml), "--check", "--labels"]) == 2
    assert main(["export", "--project", str(yml.parent), "--check", "--labels"]) == 2


def test_the_project_export_makes_a_missing_list(tmp_path: Path) -> None:
    """R-CLBL-15: `export --project --labels` exports a current harness without a list."""
    from hds.project_export import export_item, has_labels, list_project

    yml = _flatsat(tmp_path, only="W201")
    out, config = tmp_path / "out", yml.parent / "config"
    export_harness(yml, out, config_dir=config)
    item = next(i for i in list_project(yml.parent, None, out).items if i.stem == "W201")
    assert not item.needed and not has_labels(item)
    assert export_item(item, config=config).skipped
    done = export_item(item, config=config, labels=True)
    assert not done.skipped and has_labels(item)
    assert (out / "W201.labels.csv").is_file()
    main(["export", "--project", str(yml.parent), "-o", str(tmp_path / "p"), "--labels"])
    assert (tmp_path / "p" / "W201.labels.csv").is_file()


# ---- HF9 audit findings LBL-01, LBL-03, LBL-05, LBL-06 (R-CLBL-17 to R-CLBL-20) ----------------
def test_a_label_only_partly_filled_in_is_left_out_and_named(tmp_path: Path) -> None:
    """LBL-01: `EX-DS09S-BS [W101:OBC:to fill in]` (a missing mates_connector) is not a label to
    print either; the export names the connector and its kind."""
    import yaml

    yml = _flatsat(tmp_path).with_name("W101.yml")
    meta = yml.with_suffix(".meta.yaml")
    data = yaml.safe_load(meta.read_text(encoding="utf-8"))
    data["connectors"]["OBC_J1"].pop("mates_connector")
    meta.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    view = load_harness(yml, None, yml.parent / "config")
    labels = label_list(view)
    assert not any("to fill in" in cell for row in labels.rows for cell in row)
    assert labels.missing == ["connector OBC_J1"] and labels.missing_count == 1
    done = export_harness(yml, tmp_path / "out", config_dir=yml.parent / "config", labels=True)
    assert "to fill in" not in (tmp_path / "out" / "W101.labels.csv").read_text("utf-8-sig")
    assert any("connector OBC_J1" in w for w in done.warnings)


def test_the_warning_names_the_kind_of_each_item(tmp_path: Path) -> None:
    """LBL-06: `harness label W201`, `wire W1:1 (both ends)`, not a bare name that reads like a
    file."""
    import yaml

    yml = _flatsat(tmp_path)
    meta = yml.with_suffix(".meta.yaml")
    data = yaml.safe_load(meta.read_text(encoding="utf-8"))
    data["harness"].pop("label", None)
    meta.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    labels = label_list(load_harness(yml, None, yml.parent / "config"))
    assert labels.missing == ["harness label W201"]
    note = labels.note("W201.labels.csv")
    assert "harness label W201" in note and "Inspector" in note


def test_the_checks_name_an_old_list_beside_current_outputs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """HF9-06 (decision D3): after an export without the list, `export --check` and the project
    state name the old `<stem>.labels.csv` instead of calling the outputs current; with the list
    written again they are current."""
    from hds.project_export import list_project

    yml = _flatsat(tmp_path, only="W201")
    out, config = tmp_path / "out", yml.parent / "config"
    export_harness(yml, out, config_dir=config, labels=True)
    again = export_harness(yml, out, config_dir=config)
    assert (out / "W201.labels.csv").is_file()  # not deleted (D3)
    assert again.old_labels in again.warnings
    capsys.readouterr()
    check = ["export", str(yml), "--config", str(config), "-o", str(out), "--check"]
    assert main(check) == 1
    text = capsys.readouterr().out
    assert "old: W201.labels.csv (not written by the last export" in text
    assert "lie beside them" in text
    item = next(i for i in list_project(yml.parent, None, out).items if i.stem == "W201")
    assert item.needed and any("old: W201.labels.csv" in n for n in item.notes)
    assert main(["export", "--project", str(yml.parent), "-o", str(out), "--check"]) == 1
    export_harness(yml, out, config_dir=config, labels=True)
    assert main(check) == 0


def test_an_old_pdf_is_named_the_same_way(tmp_path: Path) -> None:
    """HF9-06 (D3): the same for a PDF for print of an earlier export."""
    yml = _flatsat(tmp_path, only="W201")
    out, config = tmp_path / "out", yml.parent / "config"
    export_harness(yml, out, config_dir=config)
    (out / "W201.pdf").write_bytes(b"%PDF-1.4 old")
    assert main(["export", str(yml), "--config", str(config), "-o", str(out), "--check"]) == 1


def test_a_hand_changed_list_does_not_block_an_export_without_it(tmp_path: Path) -> None:
    """HF9-27: the export does not write the list, so it does not refuse on it; the warning says
    that the old list was changed by hand."""
    from hds.export import OLD_LABELS_BY_HAND

    yml = _flatsat(tmp_path, only="W201")
    out, config = tmp_path / "out", yml.parent / "config"
    export_harness(yml, out, config_dir=config, labels=True)
    path = out / "W201.labels.csv"
    path.write_bytes(path.read_bytes().replace(b"W201-W1-1", b"W201-W1-11"))
    done = export_harness(yml, out, config_dir=config)
    assert done.ok and not done.refused
    assert OLD_LABELS_BY_HAND in done.old_labels and b"W201-W1-11" in path.read_bytes()


def test_a_partly_filled_label_has_the_fill_style_on_the_sheet(tmp_path: Path) -> None:
    """HF9-01 (decision D4): the Labels sheet marks the cell as one to fill in."""
    import yaml

    from hds.ods.plan import FILL, labels_body

    yml = _flatsat(tmp_path).with_name("W101.yml")
    meta = yml.with_suffix(".meta.yaml")
    data = yaml.safe_load(meta.read_text(encoding="utf-8"))
    data["connectors"]["OBC_J1"].pop("mates_connector")
    meta.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    body = labels_body(load_harness(yml, None, yml.parent / "config"))
    row = next(r for r in body if r[0].value == "OBC_J1")
    assert "to fill in" in str(row[4].value) and row[4].style == FILL


def test_a_label_with_a_line_break_is_named(tmp_path: Path) -> None:
    """HF9-29: some printer programs read the list line by line; the export says which label
    holds a line break."""
    import yaml

    yml = _flatsat(tmp_path)
    meta = yml.with_suffix(".meta.yaml")
    data = yaml.safe_load(meta.read_text(encoding="utf-8"))
    data["harness"]["label"] = "W201\nEXAMPLE"
    meta.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    labels = label_list(load_harness(yml, None, yml.parent / "config"))
    assert labels.breaks == ["harness label W201"] and labels.missing == []
    note = labels.note("W201.labels.csv")
    assert note.startswith("W201.labels.csv: the label of harness label W201 holds a line break")


def test_the_optional_outputs_of_the_check_are_those_of_the_export() -> None:
    from hds.export import LABELS_SUFFIX, OVERVIEW_SUFFIX, PDF_SUFFIX
    from hds.provenance import OPTIONAL_SUFFIXES

    assert set(OPTIONAL_SUFFIXES) == {PDF_SUFFIX, OVERVIEW_SUFFIX, LABELS_SUFFIX}


def test_the_kept_plan_line_says_what_to_do() -> None:
    """HF9-16: the line of the command line names the action, as the Export window does."""
    from hds.export import KEPT_PLAN_NO_OVERVIEW

    text = KEPT_PLAN_NO_OVERVIEW.format(file="W101.overview.pdf")
    assert text.endswith("hand the overview to the bench with the plan")
    assert "kept as it is" not in text
