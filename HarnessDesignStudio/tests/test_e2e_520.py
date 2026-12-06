# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The end-to-end walk of 5.2.0 (pull request 11 of `docs/ait/DESIGN_5.2_EVERY_FEATURE_REACHABLE.md`,
decision D-274), through the command line as a person types it, on copies of the examples.

- The registry of features owes nothing: no feature waits for a pull request of 5.2.0.
- Settings: `settings --set` takes a key that had no command before (a name pattern), refuses a
  pattern Generate would not use and changes nothing, and `--unset` gives the tool's default back.
- Waivers: `waive` lists, records and takes back a waiver of `overrides-and-deviations`.
- Imports: `import-interfaces` reads the template `interfaces.csv` into `first-steps`, and
  `import-connections --create-harness` adds a connection and its harness to `mini3`.
- After all of it, `check` is clean of new errors, `export` writes the outputs and
  `verify --outputs` checks them with 0 errors: the new commands leave a project the rest of the
  tool can use.

Every device, part and number here is EXAMPLE data from the examples."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from harness_design_studio import __version__
from harness_design_studio.cli.main import main
from harness_design_studio.core import features, templates
from harness_design_studio.core.io.loader import load_project
from harness_design_studio.core.io.saver import save_project
from harness_design_studio.core.samples import mini3
from harness_design_studio.resources import examples_path

OPEN = "part-unapproved.EX-MICROD-15-F"
REASON = "EXAMPLE: the part is approved on the programme list"
CONNECTIONS = (
    "From connector,From pin,To connector,To pin,Connection\n"
    "OBC-J01,1,RW1-J02,1,Wheel data\nOBC-J01,2,RW1-J02,2,Wheel data\n"
)


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = main(list(argv))
    out = capsys.readouterr()
    return code, out.out, out.err


def outputs_check(capsys: pytest.CaptureFixture[str], folder: Path) -> None:
    code, out, err = run(capsys, "export", str(folder))
    assert code == 0, out + err
    code, out, err = run(capsys, "verify", str(folder), "--outputs")
    assert code == 0, out + err


def test_the_version_and_the_registry_owe_nothing() -> None:
    assert __version__ == "5.3.0"
    assert features.open_gaps() == {}


def test_settings_set_refuse_and_unset(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    folder = tmp_path / "fs"
    templates.create_project(folder, "first-steps")
    code, out, err = run(capsys, "settings", str(folder), "--set", 'naming.harness="H{n:02d}"')
    assert code == 0, out + err
    assert load_project(folder).project.config["naming"].values["harness"] == "H{n:02d}"
    before = (folder / "config" / "naming.json").read_bytes()
    code, out, err = run(capsys, "settings", str(folder), "--set", 'naming.harness="H"')
    assert code != 0 and (folder / "config" / "naming.json").read_bytes() == before
    code, out, err = run(capsys, "settings", str(folder), "--unset", "naming.harness")
    assert code == 0, out + err
    assert "harness" not in load_project(folder).project.config["naming"].values
    code, out, _ = run(capsys, "settings", str(folder), "--json")
    assert "plan" in json.loads(out)
    code, out, err = run(capsys, "generate", str(folder))
    assert code == 0, out + err
    outputs_check(capsys, folder)


def test_waive_records_and_takes_back(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    folder = tmp_path / "od"
    templates.create_project(folder, "overrides-and-deviations")
    code, out, _ = run(capsys, "waive", str(folder), OPEN, "--reason", REASON)
    assert code == 0, out
    code, out, _ = run(capsys, "waive", str(folder), "--json")
    assert code == 0 and any(w["id"] == OPEN for w in json.loads(out)["waivers"])
    code, out, _ = run(capsys, "waive", str(folder), OPEN, "--remove")
    assert code == 0, out
    code, out, _ = run(capsys, "waive", str(folder), "--json")
    assert not any(w["id"] == OPEN for w in json.loads(out)["waivers"])


def test_imports_of_interfaces_and_connections(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "fs"
    templates.create_project(folder, "first-steps")
    root = examples_path()
    assert root is not None
    table = tmp_path / "interfaces.csv"
    shutil.copyfile(root / "templates" / "interfaces.csv", table)
    code, out, err = run(capsys, "import-interfaces", str(folder), str(table))
    assert code == 0 and "2 added" in out, out + err
    code, out, err = run(capsys, "generate", str(folder))
    assert code == 0, out + err
    outputs_check(capsys, folder)

    mini = tmp_path / "mini"
    save_project(mini3(), mini)
    links = tmp_path / "connections.csv"
    links.write_text(CONNECTIONS, encoding="utf-8")
    harnesses = set(load_project(mini).project.harnesses)
    code, out, err = run(capsys, "import-connections", str(mini), str(links), "--create-harness", "--json")  # fmt: skip
    assert code == 0, out + err
    assert json.loads(out)["changed"] is True
    project = load_project(mini).project
    assert project.links and set(project.harnesses) > harnesses
    code, out, err = run(capsys, "check", str(mini))
    assert code in (0, 1) and "error:" not in err, out + err
