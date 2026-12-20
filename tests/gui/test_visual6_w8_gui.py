# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 6, batch W8: the Company field of the harness Inspector (VIS6-16).

The field showed the raw HTML of `metadata.company` (`<img src="logo/example-logo.png"
height="40" alt="logo"> EXAMPLE Flatsat Team`) beside Logo… and No logo, so a person could edit
the markup and break the logo path. It now shows the company text only, the logo file is named
beside the buttons, and an edit of the text keeps the logo tag in the file. A generated grey
picture and EXAMPLE names only: no real logo."""

from __future__ import annotations

from pathlib import Path

import yaml
from test_logo_gui import grey_png

from hds.adapter import company_text, logo_paths
from hds.gui import metadata
from hds.gui import strings as S
from hds.gui.commands import DocStore
from hds.gui.inspector import Inspector


def _with_logo(store: DocStore, tmp_path: Path) -> Inspector:
    ins = Inspector(store)
    store.apply("set-up", lambda d: d.add_connector("J1", "1-2"))
    store.select([])  # the harness
    assert ins.set_value("company", "EXAMPLE Flatsat Team")
    picture = grey_png(tmp_path / "example-logo.png")
    ins.ask_logo_file = lambda: picture  # type: ignore[method-assign]
    assert ins.choose_logo()
    return ins


def test_the_company_field_shows_the_text_and_not_the_html(store: DocStore, tmp_path: Path) -> None:
    ins = _with_logo(store, tmp_path)
    editor = ins.editors["company"]
    assert editor.text() == "EXAMPLE Flatsat Team"  # type: ignore[union-attr]
    assert "<" not in editor.text()  # type: ignore[union-attr]
    assert ins.logo_note is not None
    assert ins.logo_note.text() == S.LOGO_NOW.format(name="example-logo.png")


def test_an_edit_of_the_company_text_keeps_the_logo(store: DocStore, tmp_path: Path) -> None:
    ins = _with_logo(store, tmp_path)
    assert ins.set_value("company", "EXAMPLE Space Team")
    data = yaml.safe_load(store.doc.to_yaml())
    company = data["metadata"]["company"]
    assert company.startswith('<img src="logo/example-logo.png"')
    assert company_text(company) == "EXAMPLE Space Team"
    assert logo_paths(data) == {"logo/example-logo.png"}
    assert ins.editors["company"].text() == "EXAMPLE Space Team"  # type: ignore[union-attr]
    # an empty text keeps the logo alone
    assert ins.set_value("company", "")
    assert metadata.logo_of(store.doc) == "logo/example-logo.png"


def test_no_logo_says_so_and_other_markup_stays_visible(store: DocStore, tmp_path: Path) -> None:
    ins = _with_logo(store, tmp_path)
    assert ins.set_logo(None)
    assert ins.logo_note is not None and ins.logo_note.text() == S.LOGO_NONE
    # markup other than a logo tag is shown as it is, so that an edit cannot drop it unseen
    assert ins.set_value("company", "EXAMPLE <b>Team</b>")
    assert ins.editors["company"].text() == "EXAMPLE <b>Team</b>"  # type: ignore[union-attr]
