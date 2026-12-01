# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The PDF documents of the latest release in the repository (`docs/pdf/`, decision D-275).

The folder holds exactly one complete set of the documents of `tools/build_pdfs.py`, all of one
release, and its README names that release. The publication record of each release replaces the
set (`docs/developer/release.md`, *After the release*)."""

from __future__ import annotations

import re
from pathlib import Path

from tools import build_pdfs as bp

FOLDER = Path(__file__).resolve().parents[1] / "docs" / "pdf"


def _version() -> str:
    """The version of the set, from the file name of its release notes."""
    (notes,) = FOLDER.glob("HDS-RN_*.pdf")
    match = re.fullmatch(r"HDS-RN_Release-Notes-(\d+)-(\d+)-(\d+)\.pdf", notes.name)
    assert match, notes.name
    return ".".join(match.groups())


def test_the_folder_holds_one_complete_set_of_one_release() -> None:
    version = _version()
    expected = {d.file_name for d in bp.catalogue(version)}
    assert {p.name for p in FOLDER.glob("*.pdf")} == expected
    assert {p.name for p in FOLDER.iterdir()} == expected | {"README.md"}


def test_every_file_is_a_pdf_document() -> None:
    for pdf in FOLDER.glob("*.pdf"):
        data = pdf.read_bytes()
        assert data.startswith(b"%PDF-") and data.rstrip().endswith(b"%%EOF"), pdf.name


def test_the_readme_names_the_release_of_the_set() -> None:
    version = _version()
    text = (FOLDER / "README.md").read_text(encoding="utf-8")
    assert f"version **{version}**" in text and f"tag `v{version}`" in text
    for doc in bp.catalogue(version):
        assert f"]({doc.file_name})" in text, doc.number
