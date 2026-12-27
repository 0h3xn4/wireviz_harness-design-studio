# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The written test results of the plans of the harnesses of a folder for the head of the System
tab (`Tests: 12 of 40 rows filled in, in 2 of 14 plans`, roadmap R49), read beside the window
when there are many (LAG-04).

Each plan is read as `drc --project` reads it (`hds.ods.plan_results`: the sheet *Test* of the
`.ods` file in the outputs folder of the last export, counted by the team's words of the config
of the project for its kind). A plan is read again only when its harness was read again (a new
view, roadmap R55), its file changed (time or size) or the team's words changed; the others keep
their results. When at most `IN_WINDOW` plans are to be read, they are read at once in the window
thread, as before (a small project, or one plan saved since). When there are more, as when a big
project opens, they are read one at a time in a worker thread, so that the System tab shows at
once and the window answers while they are read (opening a project of 150 harnesses with plans
spent about half of its 8-12 s reading them, the window frozen); until the last one is read the
head says how far the reading is (`Tests: reading the plans (12 of 150)`), never an empty place
or a count of part of the plans. The worker reads a read-only view and writes nothing; the config
of each kind is read in the window thread. A plan whose reading raised raises again in the window
thread, as before the worker."""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, QTimer, Signal

from hds.adapter import HarnessView
from hds.config import Config, result_words
from hds.gui.fill_count import PROGRESS_EVERY_S, _window_first, window_waits
from hds.ods import PlanResults, output_places, outputs_folder, plan_path, plan_results

# At most this many plans to read are read at once in the window thread (each takes 20-60 ms for
# a harness of 20-200 wires); more are read in the worker. A small project (the example project
# has 14 harnesses) and a plan saved since the last reading are read at once, as before.
IN_WINDOW = 20

#: what makes a reading current: the plan file, its time and size, and the team's words
Stamp = tuple[Path, tuple[int, int] | None, Any]


def plan_stamp(folder: Path, view: HarnessView, config: Config | None) -> Stamp:
    """The plan file of `view` in the outputs `folder`, its time and size (None: no file) and the
    team's words of `config` (R143): a reading with another stamp is read again."""
    path = plan_path(folder, view.name)
    try:
        st = path.stat()
        stamp: tuple[int, int] | None = (st.st_mtime_ns, st.st_size)
    except OSError:
        stamp = None
    return path, stamp, result_words(config) if config is not None else None


class _Relay(QObject):
    done = Signal(int)  # the number of the job that was read


class _Job(QRunnable):
    """The reading of one plan in the worker: it puts `(result, error)` under its number into
    `results` and says the number through `relay`; the window thread takes it from there."""

    def __init__(
        self,
        relay: _Relay,
        results: dict[int, tuple[PlanResults | None, BaseException | None]],
        number: int,
        view: HarnessView,
        folder: Path,
        config: Config | None,
    ) -> None:
        super().__init__()
        self.relay, self.results, self.number = relay, results, number
        self.view, self.folder, self.config = view, folder, config

    def run(self) -> None:
        result: PlanResults | None = None
        error: BaseException | None = None
        try:
            with _window_first():
                result = plan_results(self.view, self.folder, self.config)
        except Exception as exc:  # raised again in the window thread, as before the worker
            error = exc
        self.results[self.number] = (result, error)
        try:
            self.relay.done.emit(self.number)
        except RuntimeError:  # the System tab was closed meanwhile: nobody waits for it
            pass


# one harness to read: its name, view, outputs folder, config and stamp
_Todo = tuple[str, HarnessView, Path, "Config | None", Stamp]


class PlanReading(QObject):
    """The written results of the plans of the views of a folder. `done` is called in the window
    thread when the worker has read the last plan that was left (the head shows the results
    then), `progress` after another one (the head says how far the reading is)."""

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
        self._read: dict[str, tuple[HarnessView, Stamp, PlanResults]] = {}
        self._todo: list[_Todo] = []
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self._step)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._relay = _Relay(self)
        self._relay.done.connect(self._taken, Qt.ConnectionType.QueuedConnection)
        self._job: tuple[int, _Todo] | None = None  # the plan read in the worker now
        self._jobs = 0  # the number of the last job
        self._results: dict[int, tuple[PlanResults | None, BaseException | None]] = {}
        self._wanted: list[tuple[str, HarnessView, Stamp]] = []  # the last list asked for

    def results(
        self,
        views: Sequence[tuple[str, HarnessView]],
        root: Path,
        config_of: Callable[[str | None], Config | None],
    ) -> tuple[list[PlanResults], tuple[str, ...]] | None:
        """The results of the plans of `views` of the project `root` and the outputs folders
        other than `root` that hold them (`out/`), or None while plans are still read in the
        worker (`done` is called when the last one is read). `config_of` gives the config of a
        harness kind, asked once per kind."""
        configs: dict[str | None, Config | None] = {}
        places: dict[str, None] = {}
        wanted: list[tuple[str, HarnessView, Stamp]] = []
        todo: list[_Todo] = []
        found = output_places(root)  # the project folder is listed once for all harnesses
        for _name, view in views:
            folder = root if found is None else outputs_folder(root, view.name, found)
            if folder != root:
                places[f"{folder.name}/"] = None
            kind = view.meta.harness.kind
            if kind not in configs:
                configs[kind] = config_of(kind)
            stamp = plan_stamp(folder, view, configs[kind])
            wanted.append((view.name, view, stamp))
            if not self._current(view.name, view, stamp):
                todo.append((view.name, view, folder, configs[kind], stamp))
        self._wanted = wanted
        self._todo = todo
        if len(todo) <= IN_WINDOW and self._job is None:
            while self._todo:
                self._read_one()
        if self._todo or self._job is not None:
            if self._job is None and not self._timer.isActive():
                self._timer.start()
            return None
        return [self._read[n][2] for n, _v, _s in wanted], tuple(places)

    def counted(self) -> tuple[int, int]:
        """How many plans of the last list asked for are read already, and how many it has."""
        done = sum(1 for n, v, s in self._wanted if self._current(n, v, s))
        return done, len(self._wanted)

    @property
    def reading(self) -> bool:
        """True while plans of the last list asked for are still read in the worker."""
        return bool(self._todo) or self._job is not None

    def finish(self) -> None:
        """Read every plan that is left now (for a test or a shut-down)."""
        self._timer.stop()
        self.wait()
        if self._job is not None:
            self._take()
        while self._todo:
            self._read_one()

    def wait(self) -> None:
        """Wait for the plan read in the worker (its result comes in the window thread)."""
        window_waits()
        self._pool.waitForDone()

    def _current(self, name: str, view: HarnessView, stamp: Stamp) -> bool:
        hit = self._read.get(name)
        return hit is not None and hit[0] is view and hit[1] == stamp

    def _next(self) -> _Todo | None:
        while self._todo:
            todo = self._todo.pop(0)
            if not self._current(todo[0], todo[1], todo[4]):
                return todo
        return None

    def _read_one(self) -> None:
        """Read the next plan here, in the window thread (a few plans, `finish`)."""
        todo = self._next()
        if todo is not None:
            name, view, folder, config, stamp = todo
            self._read[name] = (view, stamp, plan_results(view, folder, config))

    def _step(self) -> None:
        """Give the next plan to the worker, one at a time."""
        if self._job is not None:
            return
        todo = self._next()
        if todo is None:
            return
        self._jobs += 1
        self._job = (self._jobs, todo)
        name, view, folder, config, _stamp = todo
        self._pool.start(_Job(self._relay, self._results, self._jobs, view, folder, config))

    def _taken(self, number: int) -> None:
        """The worker read job `number`: keep it, then the next plan or the head (a job that
        `finish` took already is not taken again)."""
        if self._job is not None and self._job[0] == number:
            self._take()
            if self._todo:
                self._timer.start()
                now = time.monotonic()
                if self._progress is not None and now - self._said >= PROGRESS_EVERY_S:
                    self._said = now  # each new head text repaints the tab page (LAG-11)
                    self._progress()
            else:
                self._done()

    def _take(self) -> None:
        assert self._job is not None
        number, (name, view, _folder, _config, stamp) = self._job
        self._job = None
        result, error = self._results.pop(number)
        if error is not None:
            raise error
        assert result is not None
        # kept with the view and stamp it was read for: a harness read again meanwhile, a plan
        # saved again or new words are read again (`_current`)
        self._read[name] = (view, stamp, result)
