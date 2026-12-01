# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Every command line option that writes a value into a project takes the project lock (the
interface audit of the ICD, D-273): `config` with a value option and `settings --unset` saved
without it before, so they could write while the editor held the project."""

from pathlib import Path

import pytest

from harness_design_studio.cli.main import main
from harness_design_studio.core.io.fs import ProjectLock


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "p"
    assert main(["new", str(folder), "--template", "first-steps"]) == 0
    return folder


@pytest.mark.parametrize(
    "argv",
    [
        ["config", "{p}", "--counterparts", "TX=RX"],
        ["config", "{p}", "--distinct-roles", "on"],
        ["config", "{p}", "--far-device-names", "on"],
        ["settings", "{p}", "--unset", "naming.signal_counterparts"],
    ],
    ids=lambda a: " ".join(a[2:]),
)
def test_a_writing_option_waits_for_the_lock(
    project: Path, argv: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    before = sorted((f.relative_to(project), f.read_bytes()) for f in project.rglob("*.json"))
    with ProjectLock(project):
        code = main([a.format(p=project) for a in argv])
    assert code == 1, capsys.readouterr()
    assert (
        sorted((f.relative_to(project), f.read_bytes()) for f in project.rglob("*.json")) == before
    )


def test_listing_takes_no_lock(project: Path) -> None:
    with ProjectLock(project):
        assert main(["config", str(project)]) in (0, 1)
        assert main(["settings", str(project)]) == 0
