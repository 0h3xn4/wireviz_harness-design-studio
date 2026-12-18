# Temporary probe (not for merge): why the recheck of the Check window is late on Windows CI.
from __future__ import annotations

import time
from typing import Any

import pytest
from test_ux_check_gui import _examples, _open


@pytest.mark.parametrize("n", range(8))
def test_probe(window: Any, tmp_path: Any, qtbot: Any, monkeypatch: Any, n: int) -> None:
    log: list[str] = []
    t0 = [time.perf_counter()]

    def stamp(what: str) -> None:
        log.append(f"{(time.perf_counter() - t0[0]) * 1000:7.1f} {what}")

    dialog = _open(window, _examples(tmp_path) / "waived_lead.yml")
    timer = dialog.recheck.timer
    timer.timeout.connect(
        lambda: stamp(f"timer fired, last check {dialog.recheck.seconds * 1000:.0f} ms")
    )
    window.store.changed.connect(
        lambda: stamp(f"changed: active={timer.isActive()} rem={timer.remainingTime()}")
    )
    for i in range(3):
        t0[0] = time.perf_counter()
        window.store.apply(f"x{i}", lambda d, i=i: d.set_connector("J1", pn=f"12{i}"))
        stamp("applied")
        assert dialog.waive_selected() is None
        polls, last, gap = 0, time.perf_counter(), 0.0
        while dialog.stale and time.perf_counter() - t0[0] < 15:
            qtbot.wait(10)
            now = time.perf_counter()
            if now - last > gap:
                gap = now - last
                stamp(
                    f"long poll gap {gap * 1000:.0f} ms rem={timer.remainingTime()} "
                    f"active={timer.isActive()}"
                )
            last = now
            polls += 1
        stamp(f"fresh={not dialog.stale} polls={polls}")
    pytest.fail("\n".join(log))
