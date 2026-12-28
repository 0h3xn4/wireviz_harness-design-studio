# R246 add-on (coordinator 07:48Z): Help > About of MASTER (PR 921, A11Y4-09: the text is a
# read-only text field with a caret) with NVDA: what is said on open, then line by line with
# the arrows, Ctrl+Home, Ctrl+End, Tab out and back. Also Getting started (same TextDialog).
from common_win import *

app, w = window()
from PySide6.QtCore import QTimer  # noqa: E402


def script():
    yield 4000
    d = w.show_about(); yield 2500
    focus("about open"); say("tops:", [type(t).__name__ + ":" + t.windowTitle() for t in tops()])
    area = getattr(d, "area", None)
    say("text view:", type(area).__name__, "focus:", area.hasFocus() if area else None,
        "lines:", area.blockCount() if area else None, "chars:", len(area.toPlainText()) if area else None)
    yield ck("w22-00-about")
    if area is not None and not area.hasFocus():
        key("Tab"); yield 1000; focus("Tab 1")
    say("--- Ctrl+Home, then Down x10")
    key("ctrl+Home"); yield 1500
    for i in range(10):
        key("Down"); yield 1300
        c = area.textCursor() if area else None
        say(f"  Down {i + 1}: block {c.blockNumber() if c else None}: {c.block().text()[:90] if c else ''!r}")
    yield ck("w22-01-lines")
    say("--- Up x2, Ctrl+End, Ctrl+Home")
    key("Up"); yield 1300; key("Up"); yield 1300
    key("ctrl+End"); yield 1500; key("ctrl+Home"); yield 1500
    say("--- Tab out and Shift+Tab back")
    key("Tab"); yield 1000; focus("tab out")
    key("shift+Tab"); yield 1500; focus("back")
    key("Down"); yield 1300
    key("Escape"); yield 1500
    say("tops end:", [t.windowTitle() for t in tops()])


run(script, app)
