"""THROWAWAY (R201, reused for PR 851): a Workbench (this checkout, the 6.38.0 code) with an edit that is not saved,
holding one DLL of the installed 6.37.0 program open, so that the 6.37.0 -> 6.38.0 setup finds it
with the Restart Manager as it finds a running 6.37.0 Workbench, and closes it the same way.
Logs what the Workbench sees. Usage: dirty_probe.py HARNESS.yml LOG MARKER DLL"""

import ctypes
import os
import sys
import time
from pathlib import Path

harness, log_path, marker, dll = sys.argv[1:5]
log = open(log_path, "a", encoding="utf-8", buffering=1)


def say(*a: object) -> None:
    log.write(f"{time.strftime('%H:%M:%S')} " + " ".join(str(x) for x in a) + "\n")


held = ctypes.WinDLL(dll)  # noqa: F841  (the file stays in use while the process lives)
say("holds", dll)
from PySide6.QtCore import QEvent, QObject, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from hds.gui.app import application, create_window  # noqa: E402

app = application()
w = create_window(harness)
w.show()


class Watch(QObject):
    def eventFilter(self, obj: QObject, ev: QEvent) -> bool:  # noqa: N802
        if ev.type() == QEvent.Type.Close:
            say("close event on", type(obj).__name__)
        return False


watch = Watch()
w.installEventFilter(watch)
app.aboutToQuit.connect(lambda: say("aboutToQuit; saved:", w.store.is_saved))
app.commitDataRequest.connect(
    lambda m: say("commitDataRequest; allowsInteraction:", m.allowsInteraction())
)
last = [""]


def modal() -> None:
    m = QApplication.activeModalWidget()
    text = ""
    if m is not None:
        t = getattr(m, "text", None)
        text = f"{type(m).__name__} '{m.windowTitle()}' {t() if callable(t) else ''}".replace("\n", " ")
    if text != last[0]:
        copy = Path(harness).with_name(Path(harness).name + ".autosave")
        say("modal:", text or "none", "| autosave copy:", copy.is_file(), "| saved:", w.store.is_saved)
        last[0] = text


timer = QTimer()
timer.timeout.connect(modal)
timer.start(250)


def edit() -> None:
    w.add_splice()
    say("edited; saved:", w.store.is_saved, "autosave timer:", w.autosave_timer.isActive())
    Path(marker).write_text(str(os.getpid()), encoding="utf-8")


QTimer.singleShot(6000, edit)
rc = app.exec()
say("exit", rc, "saved:", w.store.is_saved)
