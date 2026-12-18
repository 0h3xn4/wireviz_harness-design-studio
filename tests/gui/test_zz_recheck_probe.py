# Temporary probe (not for merge): what blocks the first wait after a window opens on Windows.
from __future__ import annotations

import cProfile
import io
import pstats
import time
from typing import Any

import pytest
from PySide6.QtCore import QEvent, QObject
from PySide6.QtWidgets import QApplication
from test_ux_check_gui import _examples, _open


class _Spy(QObject):
    def __init__(self) -> None:
        super().__init__()
        self.ring: list[tuple[float, str]] = []

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802
        name = type(obj).__name__ + ":" + (obj.objectName() or "")
        self.ring.append((time.perf_counter(), f"{event.type().name} -> {name}"))
        if len(self.ring) > 400:
            del self.ring[:200]
        return False


@pytest.mark.parametrize("n", range(8))
def test_probe(window: Any, tmp_path: Any, qtbot: Any, n: int) -> None:
    log: list[str] = []
    spy = _Spy()
    dialog = _open(window, _examples(tmp_path) / "waived_lead.yml")
    t0 = time.perf_counter()
    window.store.apply("x", lambda d: d.set_connector("J1", pn="120"))
    app = QApplication.instance()
    app.installEventFilter(spy)
    prof = cProfile.Profile()
    worst = 0.0
    while dialog.stale and time.perf_counter() - t0 < 15:
        prof.enable()
        a = time.perf_counter()
        spy.ring.clear()
        qtbot.wait(10)
        b = time.perf_counter()
        prof.disable()
        if b - a > max(worst, 0.15):
            worst = b - a
            log.append(f"gap {(b - a) * 1000:.0f} ms at {(a - t0) * 1000:.0f} ms; events:")
            prev = a
            for t, what in spy.ring:
                log.append(f"  +{(t - prev) * 1000:6.1f} {what}")
                prev = t
            log.append(f"  +{(b - prev) * 1000:6.1f} (end of wait)")
    app.removeEventFilter(spy)
    log.append(f"fresh after {(time.perf_counter() - t0) * 1000:.0f} ms")
    s = io.StringIO()
    pstats.Stats(prof, stream=s).sort_stats("cumulative").print_stats(30)
    log.append(s.getvalue())
    s = io.StringIO()
    pstats.Stats(prof, stream=s).sort_stats("tottime").print_stats(15)
    log.append(s.getvalue())
    pytest.fail("\n".join(log))
