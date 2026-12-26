"""Temporary probe (removed before the PR): when a test runs longer than 60 s and 95 s, print the
processes of the runner that matter for a hanging `dot` render (dot, WerFault, python, conhost),
with parent, start time, CPU times and command line, and this worker's pid."""

from __future__ import annotations

import os
import subprocess
import threading

import pytest

_ERR = os.dup(2)  # taken before pytest captures fd 2, as its faulthandler plugin does

PS = (
    "Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'dot|wer|python|conhost|cmd' } | "
    "Select-Object ProcessId,ParentProcessId,Name,CreationDate,KernelModeTime,UserModeTime,"
    "HandleCount,ThreadCount,CommandLine | Format-List | Out-String -Width 400"
)


def _dump(nodeid: str, after: int) -> None:
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command", PS],
            capture_output=True,
            text=True,
            timeout=40,
            stdin=subprocess.DEVNULL,
        ).stdout
    except Exception as error:  # noqa: BLE001
        out = f"probe failed: {error!r}"
    text = f"\n+++ HANG PROBE {after} s: {nodeid} (worker pid {os.getpid()}) +++\n{out}\n+++ end +++\n"
    os.write(_ERR, text.encode("utf-8", "replace"))


@pytest.hookimpl(wrapper=True)
def pytest_runtest_call(item: pytest.Item):  # type: ignore[no-untyped-def]
    timers = [threading.Timer(t, _dump, (item.nodeid, t)) for t in (60, 95)]
    for t in timers:
        t.daemon = True
        t.start()
    try:
        return (yield)
    finally:
        for t in timers:
            t.cancel()
