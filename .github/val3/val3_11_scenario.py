# THROWAWAY probe (validation part 3, VAL3-11 re-check with NVDA), not product code.
# The empty System tab: with no project its button reads "Open project..."; after an empty folder
# is opened it shows "Create diagram". Logs what UIA (and so NVDA) gets as the button's name when
# the keyboard focus lands on it, in both states.
import os
import shutil
from pathlib import Path

from common_win import *  # noqa: F403
from common_win import OUT, WORK, ck, focus, key, say, window, run  # noqa: F401

app, w = window()
from PySide6.QtWidgets import QPushButton  # noqa: E402

empty = WORK / "empty-project"
shutil.rmtree(empty, ignore_errors=True)
empty.mkdir(parents=True)


def land_on(button, tag):
    """Move the focus away, then Tab to the button as a person would (at most 40 Tabs)."""
    w.tabs.setFocus()
    for _ in range(40):
        key("Tab")
        yield 250
        if app.focusWidget() is button:
            break
    f = focus(tag)
    say(f"  BUTTON {tag}: text={button.text()!r} accessibleName={button.accessibleName()!r} "
        f"visible={button.isVisible()} focused={f is button}")


def script():
    w.tabs.setCurrentWidget(w.system)
    yield 1500
    b = w.findChild(QPushButton, "system_note_button")
    say("=== S1 no project")
    yield from land_on(b, "no-project")
    yield ck("s1")
    yield 2500
    say("=== S2 empty folder opened")
    w.open_project(empty)
    yield 2500
    w.tabs.setCurrentWidget(w.system)
    yield 1000
    yield from land_on(b, "empty-folder")
    yield ck("s2")
    yield 3000


run(script, app)
