# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The count of the values still to fill in of the harnesses of a folder for the head of the
System tab (`359 values to fill in (Project report)`, roadmap R157).

Each harness is counted as `drc --project DIR --to-fill-in` counts it (`hds.open_values`: the
cells of its plan that read `to fill in`, with the config folder of the project for its kind),
one harness at a time while the window is idle, so that the System tab of a big project opens as
fast as before; the count shows once every harness is counted, and until then the head says how
far the count is (`counting (12 of 150)`, PERF-04: an empty place read as "nothing to fill in").
A harness is counted again only
when its view (a new read of its file, roadmap R55) or the config folder changed. A harness whose
plan cannot be built is not counted as 0: it is named (`failed`), and the head says so (CHK-07)."""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from dataclasses import replace
from typing import Any

from PySide6.QtCore import QObject, QTimer

from hds.adapter import HarnessView
from hds.open_values import count_values

ConfigKey = tuple[Any, ...]
# the head says how far the count is at most this often: a new head for each harness took as long
# as the count of a harness itself on a big project
PROGRESS_EVERY_S = 0.5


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
        self._counts: dict[str, tuple[HarnessView, ConfigKey, int | None]] = {}
        self._todo: list[tuple[str, HarnessView]] = []
        self._key: ConfigKey = ()
        self._config_of: Callable[[str | None], Any] = lambda _kind: None
        self._configs: dict[str | None, Any] = {}
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self._step)

    def total(
        self,
        views: Sequence[tuple[str, HarnessView]],
        config_of: Callable[[str | None], Any],
        key: ConfigKey,
    ) -> int | None:
        """The values to fill in of `views`, or None while a harness is still to be counted (it
        is then counted in idle time). `key` changes when the config folder changed."""
        if key != self._key:
            self._key, self._configs = key, {}
        self._config_of = config_of
        names = {name for name, _ in views}
        for name in [n for n in self._counts if n not in names]:
            del self._counts[name]
        self._todo = [(n, v) for n, v in views if not self._current(n, v)]
        if self._todo:
            if not self._timer.isActive():
                self._timer.start()
            return None
        return sum(self._counts[n][2] or 0 for n, _ in views)

    def counted(self, views: Sequence[tuple[str, HarnessView]]) -> int:
        """How many harnesses of `views` are counted already (the rest is counted in idle
        time)."""
        return sum(1 for n, v in views if self._current(n, v))

    def failed(self, views: Sequence[tuple[str, HarnessView]]) -> list[str]:
        """The harnesses of `views` whose plan could not be built, so they are not counted."""
        return [n for n, _ in views if n in self._counts and self._counts[n][2] is None]

    def finish(self) -> None:
        """Count every harness that is left now (for a test or a shut-down)."""
        self._timer.stop()
        while self._todo:
            self._count_one()

    def _current(self, name: str, view: HarnessView) -> bool:
        hit = self._counts.get(name)
        return hit is not None and hit[0] is view and hit[1] == self._key

    def _count_one(self) -> None:
        name, view = self._todo.pop(0)
        if self._current(name, view):
            return
        kind = view.meta.harness.kind
        if kind not in self._configs:
            self._configs[kind] = self._config_of(kind)
        config = self._configs[kind]
        n: int | None
        try:
            n = count_values(replace(view, config=config) if config is not None else view)
        except (OSError, ValueError):  # the rules of the harness say why; named, not 0 (CHK-07)
            n = None
        self._counts[name] = (view, self._key, n)

    def _step(self) -> None:
        if not self._todo:
            return
        self._count_one()
        if self._todo:
            self._timer.start()
            now = time.monotonic()
            if self._progress is not None and now - self._said >= PROGRESS_EVERY_S:
                self._said = now
                self._progress()
        else:
            self._done()
