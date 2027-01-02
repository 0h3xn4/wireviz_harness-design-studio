# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The count of the values still to fill in of the harnesses of a folder for the head of the
System tab (`359 values to fill in`, roadmap R157).

Each harness is counted as `drc --project DIR --to-fill-in` counts it (`hds.open_values`: the
cells of its plan that read `to fill in`, with the config folder of the project for its kind),
one harness at a time in a worker thread, so that the System tab of a big project opens as fast
as before and the window answers while the count runs (LAG-03: 6.38.0 counted in the window
thread, each harness held the window for 50-140 ms, about 10 s of stalls after a 150-harness
project opened); the count shows once every harness is counted, and until then the head says how
far the count is (`counting (12 of 150)`, PERF-04: an empty place read as "nothing to fill in").
The worker counts a read-only view (`count_values` builds the plan values of its own snapshot of
the view and writes nothing); the config of each kind is read in the window thread. A harness is
counted again only when its view (a new read of its file, roadmap R55) or the config folder
changed. A harness whose plan cannot be built is not counted as 0: it is named (`failed`), and
the head says so (CHK-07)."""

from __future__ import annotations

import sys
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import replace
from typing import Any

from PySide6.QtCore import (
    QAbstractEventDispatcher,
    QCoreApplication,
    QEvent,
    QObject,
    QRunnable,
    Qt,
    QThread,
    QThreadPool,
    QTimer,
    Signal,
)

from hds import count_cache
from hds.adapter import HarnessView
from hds.open_values import count_values_apart

ConfigKey = tuple[Any, ...]
#: the count of one harness: the values to fill in, and those only on the printed plan (HF10-03)
Count = tuple[int, int]
# the head says how far the count is at most this often: each new text of the head line makes the
# System tab draw its whole page again (QTabWidget lays out and repaints its page on any change of
# a size hint below it), the block diagram included, 40-140 ms on a 150-harness project; twice a
# second that was a stall every half second while the count ran
PROGRESS_EVERY_S = 2.0
# While the worker counts, Python hands its lock to the window thread after this long instead of
# the usual 5 ms (`sys.setswitchinterval`): the window thread gives the lock up at each call into
# Qt and waited up to 5 ms to get it back each time, so a drag on the System tab of a 150-harness
# project still took about 25 ms a step beside the worker (98 steps over 33 ms in 20 s); at 1 ms
# it takes about 11 ms (12 steps over 33 ms), and the count takes about a tenth longer. 0.2 ms
# since LAG4-03: a tab switch while the reader compared 400 harnesses with the diagram (one long
# step without a pause) took 0.3 s at 1 ms, 0.1 s at 0.2 ms; the reading took as long. A worker
# that the window thread does not wait for is not switched more often.
SWITCH_S = 0.0002
_switch_lock = threading.Lock()
_switching = [0, 0.0]  # the workers that count now, and the interval of before the first one


# One worker at a time does its Python work beside the window (the count here, the plans of
# `hds.gui.plan_reading`): two at once took the lock from the window thread twice as often, and
# the stalls of the window after a big project opened tripled, for no gain (one Python runs at a
# time anyway).
_one_worker = threading.Lock()
# The work that nobody waits for (the Go to… warm-up, `low_priority`) takes `_one_worker` only
# while no other worker wants it, and lets it go at its next `hds.give_way` point when one does
# (V645-S-01/02: it held it for 1.3 s after each save of a 150-harness project, 4 s with 400, and
# the lines after a drop and the count of the head waited for it). It starts again only LOW_AFTER_S
# after the last other worker let it go: between two harnesses of the count the window thread
# starts the next one within some milliseconds, so the warm-up starts after the whole count.
LOW_AFTER_S = 0.25
LOW_POLL_S = 0.01  # how often the work that gave way looks whether it may go on
_wanted = [0]  # the other workers that wait for `_one_worker` now
_wanted_lock = threading.Lock()
_freed = [0.0]  # time.monotonic() when another worker let `_one_worker` go last
_needed = [0]  # the window thread waits for the work of low priority now (`window_needs_low`)


# While the person works in the window (a tab, a click, a drag, the focus moving), the readers in
# the background (the count here, the plans) start no new harness for this long: beside them a
# tab switch on Windows took 110-130 ms right after a 150-harness project opened, 20 ms alone
# (LAG-10); they read on once the person stops.
QUIET_S = 0.5
_quiet_until = [0.0]  # time.monotonic() until which the readers wait


def window_in_use(seconds: float = QUIET_S) -> None:
    """The person works in the window: the readers in the background wait `seconds`."""
    now = time.monotonic()
    _quiet_until[0] = max(_quiet_until[0], now + seconds)
    _used_at[0] = now


def window_waits() -> None:
    """The window waits for a reader or a drawing (a test, a shut-down, a picture): they wait
    no more, also not for the event that the window thread handles now."""
    _quiet_until[0] = 0.0
    _used_at[0] = 0.0
    _awake[0] = 0.0
    _busy[1] = 0.0


# The drawing in the worker of the System tab canvas (`hds.gui.block_drawing_job`) waits, between
# two lines or labels, while the main window handles an event (its paint: Qt paints every widget
# of the window in one event of the window, the items of the canvas in Python), for at most
# BUSY_CAP_S of one event (a box that the event opens, a wait of the window for the worker), and
# for YIELD_S after each use of the window (`window_in_use`: a tab, a click, a drag). Beside the
# drawing the window thread waited for the lock of Python at each of the many Python calls of one
# paint: soon after a 400-harness project opened the window stopped for 0.7-1.1 s (LAG3-01).
YIELD_S = 0.05
BUSY_CAP_S = 0.3
_used_at = [0.0]  # time.monotonic() of the last `window_in_use`
_busy = [0, 0.0]  # the events of the main window in hand now (nested), the start of the first
# Only the window thread counts its events, under a lock. If `event()` of the window runs in
# another thread (for example while a worker deletes a widget of the window), a `+= 1` there
# beside the `- 1` of the window thread can lose one, so that the count stays at 1 and every
# drawing waits BUSY_CAP_S at each line. An event in another thread does not paint the window,
# so no drawing needs to wait for it.
_busy_lock = threading.Lock()


def window_busy() -> None:
    """The main window starts to handle an event (`window_free` when it is done)."""
    if threading.current_thread() is not threading.main_thread():
        return
    with _busy_lock:
        if not _busy[0]:
            _busy[1] = time.monotonic()
        _busy[0] += 1


def window_free() -> None:
    """The main window has handled an event (`window_busy`)."""
    if threading.current_thread() is not threading.main_thread():
        return
    with _busy_lock:
        _busy[0] = max(_busy[0] - 1, 0)


# The window thread is awake (it handles events: of the main window, and those that Qt sends to
# a widget, a timer or a layout directly, which do not pass through the main window), from the
# first event that it handles until its event dispatcher is about to wait for more
# (`aboutToBlock`), since time.monotonic() (0.0: it waits for events). The `awake` signal of the
# dispatcher is not used: on Linux (GLib) it comes before `aboutToBlock` and the events after
# both. A drawing in the worker waits meanwhile, as while the main window handles an event
# (LAG4-03: started with a harness file of a 400-harness project, the window thread stopped for
# 0.4 to 1.1 s on Windows, waiting for the lock of Python at each call of Qt into Python while
# it laid out and painted the new harness).
_awake = [0.0]
_watched: list[QObject] = []  # the dispatcher and the filter that follow it (one per process)


class _Awake(QObject):
    """An event filter of the application: each event of the window thread marks it awake."""

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 (Qt name)
        if not _awake[0]:
            _awake[0] = time.monotonic()
        return False


def watch_window_thread() -> None:
    """Follow the events of the window thread (`_awake`); call in the window thread, with the
    application made. Once per process: later calls do nothing."""
    app = QCoreApplication.instance()
    dispatcher = QAbstractEventDispatcher.instance(QThread.currentThread())
    if _watched or app is None or dispatcher is None:
        return
    awake = _Awake(app)
    app.installEventFilter(awake)
    dispatcher.aboutToBlock.connect(_sleeps, Qt.ConnectionType.DirectConnection)
    _watched.extend((dispatcher, awake))


def _sleeps() -> None:
    _awake[0] = 0.0


def window_goes_first() -> None:
    """For a reader in the background, between two harnesses: wait while the window paints or
    was used a moment ago (`after_window`)."""
    after_window(_never)


def _never() -> bool:
    return False


def after_window(stopped: Callable[[], bool]) -> bool:
    """For a drawing in the worker, between two lines or labels: wait while the window paints
    or was used a moment ago (see YIELD_S), then whether the drawing is wanted no more
    (`stopped`, which ends the wait at once)."""
    while not stopped():
        now = time.monotonic()
        depth, since = _busy
        woke = _awake[0]
        if (
            not (depth and now - since < BUSY_CAP_S)
            and not (woke and now - woke < BUSY_CAP_S)
            and now - _used_at[0] >= YIELD_S
        ):
            return False
        time.sleep(0.002)  # the window thread takes the lock of Python meanwhile
    return True


def _wait_quiet() -> None:
    while (left := _quiet_until[0] - time.monotonic()) > 0 or _drawings[0]:
        time.sleep(min(left, 0.05) if left > 0 else 0.05)


_drawings = [0]  # the drawings that the person waits for, made now (`drawing_waited_for`)
_drawings_lock = threading.Lock()


@contextmanager
def drawing_waited_for() -> Iterator[None]:
    """A worker makes a drawing that the person waits for (the Preview of a harness): the
    readers in the background start no new harness until it is done and shown. Beside a count
    of the values to fill in, the window stalled up to 0.2 s while the Preview drew a harness of
    1,244 wires (two Python workers took the interpreter from the window thread in turn)."""
    with _drawings_lock:
        _drawings[0] += 1
    try:
        yield
    finally:
        with _drawings_lock:
            _drawings[0] -= 1
        window_in_use()  # the window shows it next


@contextmanager
def _window_first(waits: bool = True) -> Iterator[None]:
    """The short interval of `SWITCH_S` while the worker counts, the one of before after it; one
    worker at a time (`_one_worker`). With `waits` (a reader in the background), it starts only
    when the person has not worked in the window for a moment (`window_in_use`); a drawing that
    the person waits for starts at once. A reader that waited for the worker while the window
    was used (a drawing of the worker that is shown next) waits for the quiet again."""
    while True:
        if waits:
            _wait_quiet()
        _take_one_worker()
        if not waits or _quiet_until[0] <= time.monotonic():
            break
        _let_one_worker_go()  # the window was used while this reader waited for the worker
    try:
        with _switched():
            yield
    finally:
        _let_one_worker_go()


def _take_one_worker() -> None:
    """Take `_one_worker`; the work of low priority sees meanwhile that it is wanted."""
    with _wanted_lock:
        _wanted[0] += 1
    try:
        _one_worker.acquire()
    finally:
        with _wanted_lock:
            _wanted[0] -= 1


def _let_one_worker_go() -> None:
    _freed[0] = time.monotonic()
    _one_worker.release()


class CalledOff(BaseException):  # noqa: N818 (not an error: the work is not wanted any more)
    """Raised at a `hds.give_way` point of the work of low priority that was called off. A
    BaseException, so that no `except Exception` of the loops takes it for a problem."""


class _Low:
    """The state of one work of low priority (`low_priority`)."""

    def __init__(self, called_off: Callable[[], bool]) -> None:
        self.called_off = called_off
        self.held = False  # it holds `_one_worker`

    @staticmethod
    def _may_go_on() -> bool:
        """No other worker wants `_one_worker`, no drawing is waited for, and the person has
        not worked in the window a moment ago (`window_in_use`)."""
        return not _wanted[0] and not _drawings[0] and _quiet_until[0] <= time.monotonic()

    def give_way(self) -> None:
        """At a point of the work: go on, or let `_one_worker` go and wait until the other
        work is done; raise `CalledOff` when the work is not wanted any more. While the window
        waits for the work (`window_needs_low`) it goes on at once, with `_one_worker` or
        without."""
        if self.called_off():
            raise CalledOff
        if _needed[0] or (self.held and self._may_go_on()):
            return
        if self.held:
            self.held = False
            _one_worker.release()  # not `_freed`: that is the time of the other workers
        while True:
            if self.called_off():
                raise CalledOff
            if _needed[0]:
                return
            started = time.monotonic() - _freed[0] >= LOW_AFTER_S
            if started and self._may_go_on() and _one_worker.acquire(blocking=False):
                if self._may_go_on():
                    self.held = True
                    return
                _one_worker.release()  # another worker came meanwhile
            time.sleep(LOW_POLL_S)

    def end(self) -> None:
        if self.held:
            self.held = False
            _one_worker.release()


@contextmanager
def low_priority(called_off: Callable[[], bool]) -> Iterator[Callable[[], None]]:
    """For work in a worker that nobody waits for (the Go to… warm-up, V645-S-01): it starts
    when no other worker wants `_one_worker` and the window is quiet, and gives the call that
    its `hds.give_way` points make (`_Low.give_way`). `called_off()` true: it raises
    `CalledOff` at the next point."""
    work = _Low(called_off)
    with _switched():
        try:
            work.give_way()
            yield work.give_way
        finally:
            work.end()


@contextmanager
def window_needs_low() -> Iterator[None]:
    """The window thread waits for the work of low priority (Go to… opens, the project goes):
    it gives way no more until the wait is over, so that the window does not wait for the
    count or a drawing as well."""
    with _wanted_lock:
        _needed[0] += 1
    try:
        yield
    finally:
        with _wanted_lock:
            _needed[0] -= 1


@contextmanager
def _switched() -> Iterator[None]:
    with _switch_lock:
        if not _switching[0]:
            _switching[1] = sys.getswitchinterval()
            sys.setswitchinterval(min(SWITCH_S, _switching[1]))
        _switching[0] += 1
    try:
        yield
    finally:
        with _switch_lock:
            _switching[0] -= 1
            if not _switching[0]:
                sys.setswitchinterval(_switching[1])


def _count(view: HarnessView, config: Any) -> Count | None:
    """The values to fill in of `view` with `config` (None: the view as read) and apart from
    them those that only the printed plan can take (HF10-03), or None when its plan cannot be
    built (the rules of the harness say why; named, not 0, CHK-07). A count of the same view and
    config kept from an earlier session is taken as it is (LAG3-05, `hds.count_cache`: the whole
    count under the key of the view, the count on paper under `paper_key` when it is not 0); a
    harness that cannot be counted is not kept."""
    whole = replace(view, config=config) if config is not None else view
    key = count_cache.key_of(whole)
    if key is not None and (kept := count_cache.get(key)) is not None:
        paper = count_cache.get(count_cache.paper_key(key)) or 0  # read after: used later
        if paper <= kept:
            return kept - paper, paper
    try:
        n, paper = count_values_apart(whole)
    except (OSError, ValueError):
        return None
    if key is not None:
        count_cache.put(key, n + paper)
        if paper:  # put after the whole count: never dropped from the cache before it
            count_cache.put(count_cache.paper_key(key), paper)
    return n, paper


class _Relay(QObject):
    done = Signal(int)  # the number of the job that was counted


class _Job(QRunnable):
    """The count of one harness in the worker: it puts `(n, error)` under its number into
    `results` and says the number through `relay`; the window thread takes it from there."""

    def __init__(
        self,
        relay: _Relay,
        results: dict[int, tuple[Count | None, BaseException | None]],
        number: int,
        view: HarnessView,
        config: Any,
    ) -> None:
        super().__init__()
        self.relay, self.results, self.number = relay, results, number
        self.view, self.config = view, config

    def run(self) -> None:
        n: Count | None = None
        error: BaseException | None = None
        try:
            with _window_first():
                n = _count(self.view, self.config)
        except Exception as exc:  # raised again in the window thread, as before the worker
            error = exc
        self.results[self.number] = (n, error)
        try:
            self.relay.done.emit(self.number)
        except RuntimeError:  # the System tab was closed meanwhile: nobody waits for it
            pass


class FillCount(QObject):
    """The count of the values to fill in of the views of a folder. `done` is called when the
    last harness was counted (the head shows it then), `progress` after another one, at most
    every `PROGRESS_EVERY_S` (the head shows how far the count is, PERF-04); `config_of` gives
    the config of a harness kind (None: the view as read)."""

    def __init__(
        self,
        done: Callable[[], None],
        parent: QObject | None = None,
        progress: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self._done = done
        self._progress = progress
        self._said = time.monotonic()  # when `progress` was called last
        self._counts: dict[str, tuple[HarnessView, ConfigKey, Count | None]] = {}
        self._todo: list[tuple[str, HarnessView]] = []
        self._key: ConfigKey = ()
        self._config_of: Callable[[str | None], Any] = lambda _kind: None
        self._configs: dict[str | None, Any] = {}
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self._step)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._relay = _Relay(self)
        self._relay.done.connect(self._counted, Qt.ConnectionType.QueuedConnection)
        # the harness counted in the worker now: (job number, name, view, config key)
        self._job: tuple[int, str, HarnessView, ConfigKey] | None = None
        self._jobs = 0  # the number of the last job
        self._results: dict[int, tuple[Count | None, BaseException | None]] = {}

    def total(
        self,
        views: Sequence[tuple[str, HarnessView]],
        config_of: Callable[[str | None], Any],
        key: ConfigKey,
    ) -> int | None:
        """The values to fill in of `views` (without those only on the printed plan, `on_paper`),
        or None while a harness is still to be counted (it is then counted in the worker). `key`
        changes when the config folder changed."""
        if key != self._key:
            self._key, self._configs = key, {}
        self._config_of = config_of
        names = {name for name, _ in views}
        for name in [n for n in self._counts if n not in names]:
            del self._counts[name]
        self._todo = [(n, v) for n, v in views if not self._current(n, v)]
        if self._todo:
            if self._job is None and not self._timer.isActive():
                self._timer.start()
            return None
        return sum((self._counts[n][2] or (0, 0))[0] for n, _ in views)

    def on_paper(self, views: Sequence[tuple[str, HarnessView]]) -> int:
        """The values of `views` counted so far that only the printed plan can take (HF10-03)."""
        return sum((self._counts[n][2] or (0, 0))[1] for n, v in views if self._current(n, v))

    def counted(self, views: Sequence[tuple[str, HarnessView]]) -> int:
        """How many harnesses of `views` are counted already (the rest is counted in the
        worker)."""
        return sum(1 for n, v in views if self._current(n, v))

    def failed(self, views: Sequence[tuple[str, HarnessView]]) -> list[str]:
        """The harnesses of `views` whose plan could not be built, so they are not counted."""
        return [n for n, _ in views if n in self._counts and self._counts[n][2] is None]

    def finish(self) -> None:
        """Count every harness that is left now (for a test or a shut-down)."""
        self._timer.stop()
        self.wait()
        if self._job is not None:
            self._take()
        while self._todo:
            self._count_one()
        count_cache.save()

    def wait(self) -> None:
        """Wait for the harness counted in the worker (its count comes in the window thread)."""
        window_waits()
        self._pool.waitForDone()

    def _current(self, name: str, view: HarnessView) -> bool:
        hit = self._counts.get(name)
        return hit is not None and hit[0] is view and hit[1] == self._key

    def _config(self, view: HarnessView) -> Any:
        """The config of the kind of `view`, read once per kind in the window thread."""
        kind = view.meta.harness.kind
        if kind not in self._configs:
            self._configs[kind] = self._config_of(kind)
        return self._configs[kind]

    def _next(self) -> tuple[str, HarnessView] | None:
        """The next harness of the list that is not counted yet."""
        while self._todo:
            name, view = self._todo.pop(0)
            if not self._current(name, view):
                return name, view
        return None

    def _count_one(self) -> None:
        """Count the next harness here, in the window thread (`finish`, the tests)."""
        hit = self._next()
        if hit is not None:
            name, view = hit
            self._counts[name] = (view, self._key, _count(view, self._config(view)))

    def _step(self) -> None:
        """Give the next harness to the worker, one at a time."""
        if self._job is not None:
            return
        hit = self._next()
        if hit is None:
            return
        name, view = hit
        self._jobs += 1
        self._job = (self._jobs, name, view, self._key)
        self._pool.start(_Job(self._relay, self._results, self._jobs, view, self._config(view)))

    def _counted(self, number: int) -> None:
        """The worker counted job `number`: keep the count, then the next harness or the head
        (a job that `finish` took already is not taken again)."""
        if self._job is not None and self._job[0] == number:
            self._take()
            self._go_on()

    def _take(self) -> None:
        assert self._job is not None
        number, name, view, key = self._job
        self._job = None
        n, error = self._results.pop(number)
        if error is not None:
            raise error
        # kept with the view and config it was made for: a harness read again meanwhile, or a
        # changed config folder, is counted again (`_current`)
        self._counts[name] = (view, key, n)

    def _go_on(self) -> None:
        if any(not self._current(n, v) for n, v in self._todo):
            self._timer.start()
            now = time.monotonic()
            if self._progress is not None and now - self._said >= PROGRESS_EVERY_S:
                self._said = now
                self._progress()
        else:
            self._todo = []
            count_cache.save()  # for the next session (LAG3-05)
            self._done()
