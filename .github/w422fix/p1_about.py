# THROWAWAY probe (thread "Make the manual readable by screen readers", 2026-12-28), not product
# code. W422-02/-04: About opened by its action, then Down to the end with the line at the caret
# (UIA) after each key, read with NVDA running (its speech is in the NVDA log).
from common_win import *  # noqa: F403
from common_win import _ki, _send

app, w = window()  # noqa: F405
from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtGui import QAction  # noqa: E402


def script():
    yield 2000
    about = [a for a in w.findChildren(QAction) if a.text().replace("&", "").startswith("About")][0]
    say("=== About by the keys of the Help menu (Alt+H, Up, Enter), as a person opens it")  # noqa: F405
    take_foreground()  # noqa: F405
    key("alt+h")  # noqa: F405
    yield 1200
    key("up")  # noqa: F405
    yield 800
    key("return")  # noqa: F405
    yield 4000
    if w.dialogs.get("about") is None:
        say("  the keys opened nothing: by its action")  # noqa: F405
        QTimer.singleShot(0, about.trigger)
        yield 4000
    d = w.dialogs.get("about")
    if not ours_foreground():  # noqa: F405
        _send([_ki(0x12, False), _ki(0x12, True)])  # noqa: F405
        user32.SetForegroundWindow(int(d.winId()))  # noqa: F405
        d.activateWindow()
        d.text.setFocus()
    yield 800
    focus("About open")  # noqa: F405
    say("blocks:", d.text.document().blockCount(), "lines of text:", len(d.text.text().split("\n")))  # noqa: F405
    yield ck("about-00", "caret")  # noqa: F405
    for n in range(1, 40):
        key("Down")  # noqa: F405
        yield 900
        yield ck(f"about-{n:02d}", "caret")  # noqa: F405
        c = d.text.textCursor()
        if c.atEnd() or c.block().blockNumber() == d.text.document().blockCount() - 1 and n > 30:
            break
    key("escape")  # noqa: F405
    yield 2000


run(script, app)  # noqa: F405
