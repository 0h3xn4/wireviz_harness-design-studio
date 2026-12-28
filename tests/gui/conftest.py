# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Shared set-up of the GUI tests: Qt runs off screen with the theme of the program, every test
here has the `gui` marker, and no test can block on a question box or a file dialog."""

from __future__ import annotations

import atexit
import inspect
import os
import re
import shutil
import subprocess
import sys
import warnings
from collections.abc import Iterator, MutableMapping
from typing import Any

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

XVFB_ENV = "HDS_XVFB_PER_WORKER"  # CI: each pytest-xdist worker gets an X server of its own
XVFB_SCREEN = "1920x1200x24"


def own_x_server(environ: MutableMapping[str, str] = os.environ) -> str | None:
    """Start an Xvfb server for this test process and point DISPLAY at it; return the display.

    The parallel workers on one X server steal the active window and the focus from each other,
    and a window of one worker hides the window of another (Qt then counts it as not exposed and
    paints nothing): the cause of the xcb GUI tests that failed now and then (R-BLD-29). Only
    when `HDS_XVFB_PER_WORKER` is set, under xcb, in a pytest-xdist worker and with Xvfb on the
    PATH; else the display stays as it is."""
    if not environ.get(XVFB_ENV) or environ.get("QT_QPA_PLATFORM") != "xcb":
        return None
    if not environ.get("PYTEST_XDIST_WORKER"):
        return None
    xvfb = shutil.which("Xvfb")
    if xvfb is None:
        return None
    read, write = os.pipe()
    server = subprocess.Popen(  # the X server is a local process (no network: -nolisten tcp)
        [xvfb, "-displayfd", str(write), "-screen", "0", XVFB_SCREEN, "-nolisten", "tcp"],
        pass_fds=(write,),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    os.close(write)
    with os.fdopen(read) as pipe:
        number = pipe.readline().strip()  # Xvfb writes its display number once it is ready
    if not number:
        server.kill()
        raise RuntimeError("Xvfb did not start")
    atexit.register(server.terminate)
    display = f":{number}"
    environ["DISPLAY"] = display
    return display


own_x_server()

from pathlib import Path  # noqa: E402

import pytest  # noqa: E402

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import QEvent, Qt, QThreadPool  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox, QWidget  # noqa: E402
from pytestqt.exceptions import TimeoutError as QtTimeoutError  # noqa: E402
from pytestqt.qtbot import QtBot  # noqa: E402

from hds.gui import main_window, recent, window_base  # noqa: E402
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
def _deleted_at_the_end(qapp: QApplication, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """The windows that a test closed and gave to `deleteLater()` (the `window` fixture, the
    widgets of `qtbot.addWidget`) are deleted when the test ends. `processEvents()` does not
    delete them: they stayed, with their timers and connections, until the first event loop of
    a later test (a `qtbot.waitUntil`) deleted the windows of all tests before it at once. On a
    Windows runner that took up to 2.7 s inside a 3 s wait
    (test_an_edit_checks_again_and_keeps_the_selected_finding timed out). Torn down after the
    `window` fixture, which is set up after this one.

    The widgets of `qtbot.addWidget` are also held here until they are deleted: pytest-qt holds
    them weakly, so a widget with no parent that only a cycle of its own still held was left to
    the garbage collector once the test function returned. The collector could run in the
    middle of a paint of that very widget (in the events pytest-qt runs after the test) and
    delete it under the paint: "Internal C++ object (SvgView) already deleted" in
    `drawForeground`, then the test process aborted (a Windows runner, PR 877)."""
    kept: list[QWidget] = []
    add = QtBot.addWidget

    def keep(bot: QtBot, widget: QWidget, *args: Any, **kwargs: Any) -> None:
        kept.append(widget)
        add(bot, widget, *args, **kwargs)

    monkeypatch.setattr(QtBot, "addWidget", keep)
    yield
    delete_closed_widgets()
    kept.clear()  # deleted by Qt above (closed and given to `deleteLater()` by pytest-qt)


def delete_closed_widgets() -> None:
    """Delete now the widgets given to `deleteLater()`. The jobs of their thread pools (the
    Preview draws in one) end first: the destructor of a pool waits for its job, and a Python job
    cannot end while this thread holds the interpreter in `sendPostedEvents` (the test process
    hung there). `waitForDone()` lets the interpreter go while it waits."""
    for top in QApplication.topLevelWidgets():
        for pool in top.findChildren(QThreadPool):
            pool.waitForDone()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


@pytest.fixture(autouse=True)
def _no_held_keys() -> None:
    """Each test starts with no key held down, also when the test before it in this process
    ended with Shift+Tab or another key with Shift (`release_held_keys`)."""
    release_held_keys()


def release_held_keys() -> None:
    """Make Qt forget the Shift, Ctrl, Alt or Meta that it still counts as held down.

    Qt keeps the modifiers of the last key event (`QGuiApplication.keyboardModifiers()`), and the
    last event of a QTest key click with Shift (Shift+Tab) is the release of Shift, which carries
    Shift itself: Qt then counts Shift as held until the next key event, also in a later test.
    `QTableView.selectRow()` reads that state: with Shift it selects from an anchor that a new
    table does not have, so it selected no row, and Delete in the Wires table then deleted no
    waiting row (test_waiting_rows_can_be_deleted failed on CI now and then, after a test of the
    keys that ran just before it in the same process). The release of a key with no modifier
    sets the state back; it goes to a widget of its own, which no test sees."""
    if QGuiApplication.keyboardModifiers() == Qt.KeyboardModifier.NoModifier:
        return
    nobody = QWidget()  # never shown; deleted with its Python name at the end of this function
    QTest.keyRelease(nobody, Qt.Key.Key_Shift, Qt.KeyboardModifier.NoModifier)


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


def leave_the_clipboard() -> None:
    """Windows: empty the clipboard with no owner, so that this process is not its owner when
    the next test process empties or fills it.

    Windows gives the clipboard to the window that empties it (`QClipboard.clear()` too), and the
    next `EmptyClipboard` of any process waits until the owner has answered its message
    (WM_DESTROYCLIPBOARD). The owner was the test process that let the lock go last: when it was
    waiting for the lock again (`_lock` answers no messages) or for its next test, the process
    with the lock waited in `QClipboard.clear()` for it. On windows-2022 a test then waited more
    than 60 s in `_lock` or in `clear()` (R-BLD-56); past 120 s pytest-timeout ends the worker.
    `OpenClipboard(NULL)` and `EmptyClipboard` leave the clipboard with no owner; the message
    to the window of Qt that owned it is sent within this thread."""
    if sys.platform != "win32":
        return
    import ctypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    if user32.OpenClipboard(None):
        try:
            user32.EmptyClipboard()
        finally:
            user32.CloseClipboard()


@pytest.fixture(autouse=True)
def _one_clipboard_user(
    request: pytest.FixtureRequest,
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[None]:
    """The parallel test processes share one system clipboard: on Windows a second process cannot
    open it while one has it, and a process can read the text of another one. A test that uses
    the clipboard holds a lock of all processes until it ends: from its start when its code names
    the clipboard, a copy, a cut or a paste, else from the first call of
    `QGuiApplication.clipboard()` (a copy or paste of the program that the test reaches through a
    key or a menu: such a test got the text of another process, and a Windows test lost its own
    copy). Before it lets the lock go, the test empties the clipboard, so that no process keeps
    data on it that another one would have to wait for. The operating system releases the lock
    when a process stops."""
    held: list[int] = []
    real = QGuiApplication.clipboard

    def hold() -> None:
        if held:
            return
        # with xdist each process has its own base folder; their parent is the same for all
        path = tmp_path_factory.getbasetemp().parent / "clipboard.lock"
        fd = os.open(path, os.O_RDWR | os.O_CREAT)
        try:
            _lock(fd)
        except BaseException:
            os.close(fd)
            raise
        held.append(fd)

    def clipboard() -> object:
        hold()
        return real()

    if CLIPBOARD_USE.search(inspect.getsource(request.function)):
        hold()
    monkeypatch.setattr(QGuiApplication, "clipboard", staticmethod(clipboard))
    try:
        yield
    finally:
        if held:
            try:
                if QGuiApplication.instance() is not None:
                    real().clear()
                    leave_the_clipboard()
            finally:
                _unlock(held[0])
                os.close(held[0])


@pytest.fixture(autouse=True)
def _no_lock_files(monkeypatch: pytest.MonkeyPatch) -> None:
    """Parallel tests open the shared fixture files at the same time: no lock files there. The
    tests of the lock switch it on in their own folder."""
    monkeypatch.setattr(window_base, "LOCK_FILES", False)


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
def window(qtbot: object, monkeypatch: pytest.MonkeyPatch) -> Iterator[MainWindow]:
    """An empty main window at 1440 x 900, shown. Unsaved work (and pasted rows that wait) is
    discarded at the end.

    The window asks whether Graphviz runs (`dot -Tsvg`, in a worker since WIN42-02) a moment
    after it opens. Here it asks at once and waits for the answer, so that the question is
    answered while the window is set up: started
    later it fell into the first wait of the test, and on a busy Windows runner the start of `dot`
    took most of a 3 s `qtbot.waitUntil` (test_an_edit_checks_again_and_keeps_the_selected_finding
    timed out with the check of the edit due)."""
    monkeypatch.setattr(main_window, "GRAPHVIZ_CHECK_MS", 0)
    win = MainWindow()
    win.resize(*SCREEN)
    win.show()
    QApplication.processEvents()
    # the check runs in a worker (WIN42-02): its answer is in before the test starts
    qtbot.waitUntil(lambda: win.graphviz_checked is not None, timeout=15_000)  # type: ignore[attr-defined]
    yield win
    win.ask_unsaved = lambda: "discard"  # type: ignore[method-assign]
    win.ask_waiting_rows = lambda _n: True  # type: ignore[method-assign]
    win.ask_drop_refused = lambda _lines: True  # type: ignore[method-assign]
    win.confirm_close_project = lambda: True  # type: ignore[method-assign]
    win.confirm_drafts = lambda: True  # type: ignore[method-assign]
    win.close()
    win.deleteLater()
    QApplication.processEvents()


def make_active(qtbot: Any, widget: QWidget, timeout_ms: int = 2000) -> None:
    """Make the window of `widget` the active window of Qt, as a click on it does, so that a key
    press reaches the shortcuts of that window (Ctrl+Z of a device window).

    The shortcuts follow `QApplication.activeWindow()`, which Qt sets when the activation event of
    the system has come through the event queue. `isActiveWindow()` is no wait for that: on
    Windows it is true as soon as the window has the foreground (`GetForegroundWindow`), before
    Qt has the event, and a key press then still went to the table instead of to Ctrl+Z. And
    `activateWindow()` only asks the system, which may say no: on Windows a process that did not
    get the last input may not take the foreground (the parallel test processes take it from one
    another), and an X server without a window manager may give no focus. Wait for Qt's active
    window; when it does not come, tell Qt that the window is active. Call it right before the
    key press, with no `processEvents()` between them, so that no activation of another process
    comes in between."""
    win = widget.window()
    win.activateWindow()
    try:
        qtbot.waitUntil(lambda: QApplication.activeWindow() is win, timeout=timeout_ms)
    except QtTimeoutError:
        with warnings.catch_warnings():  # deprecated for programs; tests only stand in a click
            warnings.simplefilter("ignore", DeprecationWarning)
            QApplication.setActiveWindow(win)
    active = QApplication.activeWindow()
    assert active is win, f"{win.windowTitle()!r} is not the active window of Qt but {active!r}"


def visible_dialogs() -> list[QWidget]:
    return [w for w in QApplication.topLevelWidgets() if w.isVisible() and w.isWindow()]
