# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Shared set-up of all tests: each test has a cache file of its own for the counts of the
values to fill in (`hds.count_cache`); with HDS_CI_DOT_DIAG=1 (the Windows CI jobs), a Graphviz
`dot` that `hds.dot_limit` stops is looked at first, and the test report gets what it did
(roadmap R215, tests/dot_diag.py)."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any

import dot_diag
import pytest

from hds import count_cache

dot_diag.install()


@pytest.fixture(autouse=True)
def _own_count_cache(
    monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """Each test keeps the counts of the values to fill in in a cache file of its own: no test
    reads or writes the cache of the person who runs the tests (LAG3-05)."""
    folder = tmp_path_factory.mktemp("count-cache")
    monkeypatch.setattr(count_cache, "CACHE_FILE", folder / count_cache.FILE_NAME)


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(
    item: pytest.Item, call: pytest.CallInfo[Any]
) -> Generator[None, Any, Any]:
    report = yield
    while dot_diag.written:
        path = dot_diag.written.pop(0)
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as error:
            text = f"{path}: {error}"
        report.sections.append((f"dot diagnostics ({call.when}): {path.name}", text))
    return report
