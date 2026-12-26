"""R216 paths probe, Workbench part (throwaway, findings only). Runs in one Workbench process on a
folder that cli_probe.py prepared. Prints R216 lines. Usage: python gui_probe.py <case> <folder> <stem>
Env QT_QPA_PLATFORM=offscreen (or windows)."""
from __future__ import annotations

import os, sys, time, traceback
from pathlib import Path

case, folder, stem = sys.argv[1], Path(sys.argv[2]), sys.argv[3]
yml = folder / f"{stem}.yml"


def say(state, name, text=""):
    print(f"R216 {case} {state} gui-{name} :: {str(text)[:900]}", flush=True)


from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

from hds.export import use_local_dot
from hds.gui.app import application

use_local_dot()
app = application()
from hds.gui import main_window
main_window.GRAPHVIZ_CHECK_MS = 0
from hds.gui.main_window import MainWindow
from hds.files import autosave_paths


def pump(ms=50):
    end = time.time() + ms / 1000
    while time.time() < end:
        QApplication.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 20)
        time.sleep(0.01)


def wait_until(pred, timeout=120):
    end = time.time() + timeout
    while time.time() < end:
        try:
            if pred():
                return True
        except Exception:
            pass
        pump(100)
    return False


def step(name, fn):
    t = time.time()
    try:
        ok, text = fn()
        say("OK" if ok else "FAIL", name, f"{time.time()-t:.1f}s {text}")
    except Exception as exc:  # noqa: BLE001
        say("FAIL", name, f"{time.time()-t:.1f}s {type(exc).__name__}: {exc} | " + traceback.format_exc().replace(chr(10), ' / ')[-600:])


from PySide6.QtWidgets import QDialog, QMessageBox


def _close_boxes():
    """an offscreen run cannot answer a modal box: log its text and close it"""
    for top in QApplication.topLevelWidgets():
        if isinstance(top, QMessageBox) and top.isVisible():
            say("BOX", "modal", f"{top.windowTitle()!r}: {top.text()!r} {top.informativeText()!r}")
            top.done(0)
        elif isinstance(top, QDialog) and top.isModal() and top.isVisible() and type(top).__name__ in ("QDialog", "QFileDialog"):
            say("BOX", "dialog", f"{type(top).__name__} {top.windowTitle()!r}")
            top.reject()


_boxes = QTimer()
_boxes.timeout.connect(_close_boxes)
_boxes.start(500)

w = MainWindow()
w.resize(1280, 800)
w.show()
pump(300)
w.ask_unsaved = lambda: "discard"
msgs = []
w.store.message.connect(msgs.append)


def g_open():
    ok = w.open_file(yml)
    pump(500)
    return ok and w.store.path == yml, f"opened={ok} path={w.store.path!r} title={w.windowTitle()!r} status={w.statusBar().currentMessage()!r}"


def g_edit_save():
    w.store.apply("Rename", lambda d: d.rename_connector("TRX_J1", "TRX_J9"))
    pump(200)
    ok = w.save()
    pump(300)
    text = yml.read_text(encoding="utf-8")
    meta = folder / f"{stem}.meta.yaml"
    return ok and "TRX_J9" in text, f"save={ok} in_file={'TRX_J9' in text} meta_has={'TRX_J9' in meta.read_text(encoding='utf-8')} status={w.statusBar().currentMessage()!r} msgs={msgs[-2:]!r}"


def g_autosave():
    w.store.apply("Rename", lambda d: d.rename_connector("TRX_J9", "TRX_J8"))
    pump(200)
    ok = w.autosave_now()
    a, m = autosave_paths(yml, folder / f"{stem}.meta.yaml")
    return ok and a.is_file(), f"autosave={ok} copy={a.name!r} exists={a.is_file()} meta_copy={m.is_file()} len={len(str(m))} status={w.statusBar().currentMessage()!r}"


def g_session_end():
    w.store.apply("Rename", lambda d: d.rename_connector("TRX_J8", "TRX_J7"))
    pump(200)
    ok = w.session_end()
    a, _m = autosave_paths(yml, folder / f"{stem}.meta.yaml")
    has = a.is_file() and "TRX_J7" in a.read_text(encoding="utf-8")
    return ok and has, f"session_end={ok} copy_has_edit={has}"


def g_preview():
    p = w.preview
    w.tabs.setCurrentWidget(p) if hasattr(w, "tabs") else None
    got = []
    p.rendered.connect(lambda *a: got.append(a))
    p.refresh()
    wait_until(lambda: got, 120)
    svg = getattr(p, "last_svg", "")
    return bool(got) and bool(svg), f"rendered={bool(got)} svg_len={len(svg or '')} message={p.message_label.text()!r}"


def g_export():
    d = w.show_export()
    pump(300)
    out = folder / f"Ausgabe {stem}"
    d.folder.edit.setText(str(out))
    pump(100)
    r = d.export(wait=True)
    pump(300)
    if r is None:
        return False, f"export returned None; status={w.statusBar().currentMessage()!r} msgs={msgs[-3:]!r}"
    names = sorted(p.name for p in out.iterdir()) if out.is_dir() else []
    d.close()
    return not r.failed, f"failed={r.failed!r} warnings={r.warnings[-3:]!r} files={names!r}"


def g_export_project():
    d = w.show_export_project()
    pump(300)
    d.refresh(wait=True)
    pump(300)
    items = d.listing.items if d.listing else []
    d.set_ticked([i.file for i in items])
    d.ask_replace = lambda items: "replace"
    res = d.export(wait=True)
    pump(500)
    if res is None:
        return False, f"export None; summary={d.summary.toPlainText()[-400:]!r}"
    bad = [(x.item.file, x.result.failed if x.result else getattr(x, 'error', '?'), x.skipped) for x in res if (x.result is None and not x.skipped) or (x.result is not None and x.result.failed)]
    d.close()
    return not bad, f"{len(res)} done, bad={bad!r} summary={d.summary.toPlainText()[-300:]!r}"


ed = {}


def g_system():
    e = w.show_block_diagram(folder)
    pump(1000)
    ed["e"] = e
    return e is not None, f"editor={e is not None} status={w.statusBar().currentMessage()!r}"


def g_link_pins():
    e = ed.get("e")
    if e is None:
        return False, "no editor"
    win = e.show_link_pins("IF-5")
    ok = wait_until(lambda: win is not None and len(win.rows_shown()) > 0, 60)
    return ok, f"window={win is not None} title={win.windowTitle() if win else None!r} head={win.head.text() if win else None!r} rows={len(win.rows_shown()) if win else 0}"


def g_recent():
    from hds.gui.recent import RecentFiles as Recent
    files = Recent().files()
    return yml in files, f"recent has file={yml in files}; first={files[:1]!r}"


for name, fn in [("open", g_open), ("edit-save", g_edit_save), ("autosave", g_autosave),
                 ("session-end", g_session_end), ("preview", g_preview), ("export", g_export),
                 ("export-project", g_export_project), ("system-tab", g_system),
                 ("link-pins", g_link_pins), ("recent", g_recent)]:
    step(name, fn)
w.ask_unsaved = lambda: "discard"
w.close()
pump(200)
