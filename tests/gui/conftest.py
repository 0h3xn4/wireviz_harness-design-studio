# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Shared set-up of the GUI tests: Qt runs off screen with the theme of the program, every test
here has the `gui` marker, and no test can block on a question box or a file dialog."""

from __future__ import annotations

import inspect
import os
import re
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from collections.abc import Iterator  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtWidgets import QApplication, QMessageBox, QWidget  # noqa: E402

from hds.gui import main_window, recent  # noqa: E402
from hds.gui.commands import DocStore  # noqa: E402
from hds.gui.main_window import MainWindow  # noqa: E402
from hds.gui.theme import apply_theme  # noqa: E402

_REAL_EXEC = QMessageBox.exec  # a test must never run it (see `_no_blocking_boxes`)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
SCREEN = (1440, 900)


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    here = Path(__file__).parent
    for item in items:
        if here in Path(str(item.fspath)).parents:
            item.add_marker(pytest.mark.gui)


@pytest.fixture(autouse=True, scope="session")
def _theme(qapp: QApplication) -> None:
    """Every GUI test runs with the look of the program (fonts, style, style sheet, palette)."""
    apply_theme(qapp, "light")


@pytest.fixture(autouse=True)
def _no_blocking_boxes(monkeypatch: pytest.MonkeyPatch) -> None:
    """A test that opens a question box by mistake fails instead of waiting for ever."""

    def refuse(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("a blocking message box was opened")

    monkeypatch.setattr(QMessageBox, "exec", refuse)
    for name in ("question", "warning", "critical", "information"):
        monkeypatch.setattr(QMessageBox, name, refuse)


CLIPBOARD_USE = re.compile(r"clipboard|copy|cut|paste", re.IGNORECASE)


def _lock(fd: int) -> None:
    if sys.platform == "win32":
        import msvcrt

        while True:
            try:
                msvcrt.locking(fd, msvcrt.LK_LOCK, 1)  # tries for 10 s, then raises
                return
            except OSError:
                continue
    else:
        import fcntl

        fcntl.flock(fd, fcntl.LOCK_EX)


def _unlock(fd: int) -> None:
    if sys.platform == "win32":
        import msvcrt

        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    else:
        import fcntl

        fcntl.flock(fd, fcntl.LOCK_UN)


@pytest.fixture(autouse=True)
def _one_clipboard_user(
    request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[None]:
    """The parallel test processes share one system clipboard: on Windows a second process cannot
    open it while one has it, and a process can read the text of another one. A test that uses
    the clipboard holds a lock of all processes while it runs. The operating system releases the
    lock when a process stops."""
    if not CLIPBOARD_USE.search(inspect.getsource(request.function)):
        yield
        return
    # with xdist each process has its own base folder; their parent is the same for all
    fd = os.open(tmp_path_factory.getbasetemp().parent / "clipboard.lock", os.O_RDWR | os.O_CREAT)
    try:
        _lock(fd)
        try:
            yield
        finally:
            _unlock(fd)
    finally:
        os.close(fd)


@pytest.fixture(autouse=True)
def _no_lock_files(monkeypatch: pytest.MonkeyPatch) -> None:
    """Parallel tests open the shared fixture files at the same time: no lock files there. The
    tests of the lock switch it on in their own folder."""
    monkeypatch.setattr(main_window, "LOCK_FILES", False)


@pytest.fixture(autouse=True)
def _own_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Each test has its own settings file (the recent files): no test reads or changes the
    settings of the person who runs the tests."""
    monkeypatch.setattr(recent, "SETTINGS_FILE", tmp_path / "settings.ini")


@pytest.fixture(autouse=True)
def _isolation_kept(
    _own_settings: None,
    _no_blocking_boxes: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> Iterator[None]:
    """Fails a test that turned off the isolation above (`monkeypatch.undo()` undoes the
    fixtures too): the settings of the person who runs the tests must never be written."""
    yield
    assert recent.SETTINGS_FILE == tmp_path / "settings.ini", "the test settings file is gone"
    assert QMessageBox.exec is not _REAL_EXEC, "blocking boxes are allowed again"


@pytest.fixture
def fixtures_dir() -> Path:
    return FIXTURES


@pytest.fixture
def bench_yml() -> Path:
    return FIXTURES / "bench.yml"


@pytest.fixture
def store(qtbot: object) -> DocStore:
    return DocStore()


@pytest.fixture
def window(qtbot: object) -> Iterator[MainWindow]:
    """An empty main window at 1440 x 900, shown. Unsaved work (and pasted rows that wait) is
    discarded at the end."""
    win = MainWindow()
    win.resize(*SCREEN)
    win.show()
    QApplication.processEvents()
    yield win
    win.ask_unsaved = lambda: "discard"  # type: ignore[method-assign]
    win.ask_waiting_rows = lambda _n: True  # type: ignore[method-assign]
    win.close()
    win.deleteLater()
    QApplication.processEvents()


def visible_dialogs() -> list[QWidget]:
    return [w for w in QApplication.topLevelWidgets() if w.isVisible() and w.isWindow()]
