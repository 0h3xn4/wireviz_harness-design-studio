# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The issue forms of the repository (.github/ISSUE_TEMPLATE) are valid GitHub issue forms that
ask for what a report needs and warn that the repository is public (R-ISSUE-01, R-ISSUE-02)."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
FORMS_DIR = ROOT / ".github" / "ISSUE_TEMPLATE"
FORMS = sorted(p for p in FORMS_DIR.glob("*.yml") if p.name != "config.yml")
# The element types of a GitHub issue form and the keys each one may have.
TYPES = {"markdown", "input", "textarea", "dropdown", "checkboxes"}
TOP_KEYS = {"name", "description", "title", "labels", "body", "assignees", "projects", "type"}


def _load(path: Path) -> dict:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict), path.name
    return data


def test_there_are_forms_for_a_bug_an_idea_and_a_question() -> None:
    """R-ISSUE-01: three forms and no free blank issue; the old Markdown templates are gone."""
    labels = {tuple(_load(p).get("labels", [])) for p in FORMS}
    assert labels == {("bug",), ("enhancement",), ("question",)}
    assert not list(FORMS_DIR.glob("*.md")), "use issue forms (.yml), not Markdown templates"
    config = _load(FORMS_DIR / "config.yml")
    assert config["blank_issues_enabled"] is False
    names = [link["name"] for link in config["contact_links"]]
    assert any("vulnerability" in n.lower() for n in names)


@pytest.mark.parametrize("path", FORMS, ids=lambda p: p.name)
def test_each_form_is_valid_and_warns_about_design_data(path: Path) -> None:
    """R-ISSUE-02: each form has the keys of a GitHub issue form, unique field ids, options for
    each list, says that the repository is public and asks the reporter to confirm that no design
    data is attached."""
    form = _load(path)
    assert set(form) <= TOP_KEYS, path.name
    assert form["name"] and form["description"] and form["body"]
    ids = []
    for item in form["body"]:
        assert item["type"] in TYPES, (path.name, item)
        if item["type"] != "markdown":
            ids.append(item["id"])
            assert item["attributes"]["label"]
        if item["type"] in {"dropdown", "checkboxes"}:
            assert item["attributes"]["options"], (path.name, item["id"])
    assert len(ids) == len(set(ids)), f"{path.name}: an id twice"
    intro = form["body"][0]
    assert intro["type"] == "markdown"
    assert "This repository is public." in intro["attributes"]["value"]
    confirm = form["body"][-1]
    assert confirm["type"] == "checkboxes"
    first = confirm["attributes"]["options"][0]
    assert "design data" in first["label"] and first["required"] is True
