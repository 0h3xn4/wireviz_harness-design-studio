"""Throwaway (LAG2-06): the Harness tab switch inside the tab cycle of lag.py (Harness, Wires,
Pin matrix, Preview, System), after a field change and a save: time each round, profile the last."""
import cProfile, io, json, os, pstats, sys, time
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pathlib import Path
from hds.gui import app as gapp, window_base
window_base.LOCK_FILES = False
folder, out = Path(sys.argv[1]), Path(sys.argv[2])
qapp = gapp.application(); win = gapp.create_window(); win.resize(1600, 1000); win.show()
def pump(s=0.0):
    e = time.perf_counter() + s
    while True:
        qapp.processEvents()
        if time.perf_counter() >= e: break
        time.sleep(0.002)
win.open_project(folder); pump(15)
big = max(folder.glob("*.yml"), key=lambda p: p.stat().st_size)
win.open_file(big); pump(3)
if "--select" in sys.argv:
    win.tabs.setCurrentIndex(1); pump(0.3)
    conns = list(win.store.doc.data.get("connectors", {}))
    win.store.select([f"conn:{conns[0]}"]); pump(0.5)
    from hds.gui import harness_canvas_items as hci
    sel = [i for i in win.canvas.scene().selectedItems()]
    print("selected items", len(sel), "wires", sum(isinstance(i, hci.WireItem) for i in sel), flush=True)
res = {"rounds": []}
for r in range(4):
    row = {}
    for i in [1, 2, 3, 4, 0]:
        name = win.tabs.tabText(i).replace("&", "")
        prof = cProfile.Profile() if (r == 3 and i == 1) else None
        if prof: prof.enable()
        t = time.perf_counter(); win.tabs.setCurrentIndex(i); qapp.processEvents(); qapp.processEvents()
        row[name] = round((time.perf_counter() - t) * 1000, 1)
        if prof:
            prof.disable(); buf = io.StringIO()
            pstats.Stats(prof, stream=buf).sort_stats("cumulative").print_stats(30)
            res["profile_harness_in_cycle"] = buf.getvalue().splitlines()[:50]
        pump(0.3)
    res["rounds"].append(row); print(row, flush=True)
out.write_text(json.dumps(res, indent=1))
win.store.undo_stack.setClean(); win.close()
