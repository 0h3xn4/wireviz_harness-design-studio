"""R211 (ROADMAP-6.45) Windows first-use walk: a new project from an empty workspace, in ONE
Workbench process, the way R189 walked it on Linux. THROWAWAY audit script, not product code.

Run with QT_QPA_PLATFORM=windows (native file dialogs, answered by Win32 calls) or offscreen.
The PATH holds only System32 and the bin folder of the INSTALLED setup (its own Graphviz), so a
render uses the Graphviz of the package, with the R200 time limit. Every dot call is timed.

Env: WALK_OUT (logs, shots), WALK_SESSION_END=1 (end with an unsaved edit and wait for the
setup's Restart Manager to close the Workbench; WALK_DLL = a DLL of the install to hold open,
WALK_MARKER = file written when the edit is made)."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from drv import *  # noqa
import shutil, subprocess
from PySide6.QtWidgets import QComboBox, QTreeWidget, QTableView, QTableWidget
from PySide6.QtGui import QGuiApplication

DOCS = HOME / "Documents"
SAT = DOCS / "sat"
TABLES = DOCS / "tables"
SESSION_END = os.environ.get("WALK_SESSION_END") == "1"

# ---- device tables (EXAMPLE data, made up) ----
TABLE = {
 "OBC": [("J1", "SpaceWire camera", "D-sub 9 female", [(1, "SPW_DIN+"), (2, "SPW_DIN-"), (3, "SPW_SIN+"), (4, "SPW_SIN-"), (5, "GND_SPW"), (6, "SPARE")]),
         ("J2", "28 V power OBC", "D-sub 3W3 male", [(1, "+28V_OBC"), (3, "RTN_OBC")]),
         ("J3", "TM/TC PCDU", "D-sub 9 female", [(1, "TC+"), (2, "TC-"), (3, "TM+"), (4, "TM-")])],
 "PCDU": [("J1", "28 V power OBC", "D-sub 3W3 female", [(1, "+28V_OBC"), (3, "RTN_OBC")]),
          ("J2", "28 V power camera", "D-sub 3W3 female", [(1, "+28V_CAM"), (3, "RTN_CAM")]),
          ("J3", "TM/TC PCDU", "D-sub 9 male", [(1, "TC+"), (2, "TC-"), (3, "TM+"), (4, "TM-")]),
          ("J4", "Bench power", "D-sub 3W3 male", [(1, "+28V_BUS"), (3, "RTN_BUS")])],
 "CAMERA": [("J1", "SpaceWire camera", "D-sub 9 male", [(1, "SPW_DIN+"), (2, "SPW_DIN-"), (3, "SPW_SIN+"), (4, "SPW_SIN-"), (5, "GND_SPW"), (6, "SPARE")]),
            ("J2", "28 V power camera", "D-sub 3W3 male", [(1, "+28V_CAM"), (3, "RTN_CAM")])],
}
LINKS = [  # IF-1 .. IF-5 in this order
 ("OBC", "CAMERA", "data", "SpaceWire camera"),
 ("PCDU", "OBC", "power", "28 V power OBC"),
 ("OBC", "PCDU", "data", "TM/TC PCDU"),
 ("PSU", "PCDU", "power", "Bench power"),
 ("PCDU", "CAMERA", "power", "28 V power camera"),
]
WIRES = {  # by interface id
 "IF-1": [(f"OBC_J1:{i}", f"CAMERA_J1:{i}", c) for i, c in zip(range(1, 6), ["WH", "BU", "GN", "YE", "BK"])],
 "IF-2": [("PCDU_J1:1", "OBC_J2:1", "RD"), ("PCDU_J1:3", "OBC_J2:3", "BK")],
 "IF-3": [(f"OBC_J3:{i}", f"PCDU_J3:{i}", c) for i, c in zip(range(1, 5), ["WH", "BU", "GN", "YE"])],
 "IF-4": [("PSU:1", "PCDU_J4:1", "RD")],
 "IF-5": [("PCDU_J2:1", "CAMERA_J2:1", "RD"), ("PCDU_J2:3", "CAMERA_J2:3", "BK")],
}

def signal_of(end):
    """the signal of a device pin (the table), as the person types it as the wire label"""
    con, pin = end.split(":"); dev, _, cid = con.partition("_")
    for c, _i, _t, pins in TABLE.get(dev, []):
        if c == cid:
            return dict(pins).get(int(pin), "")
    return "+28V_BUS" if dev == "PSU" else ""

def write_tables():
    TABLES.mkdir(parents=True, exist_ok=True)
    for dev, cons in TABLE.items():
        lines = ["connector,interface,type,pin,function,direction,level"]
        for cid, itf, typ_, pins in cons:
            for k, (p, f) in enumerate(pins):
                lines.append((f"{cid},{itf},{typ_}" if k == 0 else ",,") + f",{p},{f},bidir,")
        (TABLES / f"{dev}.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")

# ---- every dot call timed (after the R200 limit is installed) ----
RENDERS = []
def time_dot():
    try:
        import graphviz.backend.execute as ex
        from hds import dot_limit
        dot_limit.install()  # first, so that the limit wraps the package and this wraps the limit
        orig = ex.run_check
        say("   dot on PATH:", shutil.which("dot"), "| run_check is", getattr(orig, "__module__", "?"), getattr(orig, "__name__", "?"))
        def timed(cmd, *a, **k):
            t = time.time()
            size = 0
            try:
                inp = k.get("input_lines")
                if inp is not None and not isinstance(inp, (bytes, str)):
                    inp = list(inp); k["input_lines"] = inp
                    size = sum(len(x) for x in inp)
                else:
                    size = dot_limit.source_size(cmd, k)
            except Exception: pass
            err = None
            try:
                return orig(cmd, *a, **k)
            except Exception as e:
                err = type(e).__name__; raise
            finally:
                dt = time.time() - t
                try: lim = dot_limit.limit(size)
                except Exception: lim = None
                RENDERS.append((round(dt, 3), size, lim, err, " ".join(str(c) for c in cmd[:3])))
        ex.run_check = timed
    except Exception as e:
        say("   could not time dot:", e)

def render_summary(tag):
    if not RENDERS: say(f"   renders {tag}: none"); return
    slow = max(RENDERS, key=lambda r: r[0])
    say(f"   renders {tag}: {len(RENDERS)} dot calls, total {sum(r[0] for r in RENDERS):.1f} s, slowest {slow[0]:.2f} s (source {slow[1]} bytes, limit {slow[2]} s, {slow[4]}) errors {[r for r in RENDERS if r[3]]}")

# ---- message boxes: log each once, answer by the step's policy ----
POLICY = {"prefer": [], "avoid": ["Cancel", "No", "Not now", "Discard the typed value", "Only in this window"]}
SEEN_BOX = set()
def answerer():
    m = QApplication.activeModalWidget()
    if isinstance(m, QMessageBox) and m.isVisible():
        key_ = (m.windowTitle(), m.text()[:80], id(m))
        if key_ not in SEEN_BOX:
            SEEN_BOX.add(key_)
            say(f"   MSGBOX [{m.windowTitle()}] {m.text()[:500]!r} | info {m.informativeText()[:300]!r} | {[b.text() for b in m.buttons()]}")
            shot(f"box-{len(SEEN_BOX):02d}", m)
            bs = m.buttons(); pick = None
            for pref in POLICY["prefer"]:
                pick = next((b for b in bs if b.text().replace("&", "").startswith(pref)), None)
                if pick: break
            if pick is None:
                ok = [b for b in bs if not any(b.text().replace("&", "").startswith(a) for a in POLICY["avoid"])]
                pick = ok[0] if ok else bs[0]
            say(f"   -> {pick.text()}")
            QTimer.singleShot(150, pick.click)
    QTimer.singleShot(300, answerer)

def editor():
    from hds.gui.block_editor import BlockEditor
    eds = W.findChildren(BlockEditor)
    return eds[0] if eds else None

def tab_to(name, maxn=16):
    for i in range(maxn):
        key("tab"); yield 200
        s = status()
        if s.startswith(name + " ") or s.startswith(name + ","):
            return s
    say("   could not Tab to", name, "| last status:", status()[:120]); return None

def goto(text, wait=1500):
    W.activateWindow(); QApplication.processEvents(); key("ctrl+p", target=W); yield 600
    fw = focusw(); typ(text, fw); yield 800; key("return", target=fw); yield wait

def wait_labels(d, words, timeout=120.0):
    t = time.time()
    while time.time() - t < timeout:
        lab = " ".join(labels(d, 80)) + " " + status()
        if any(x in lab for x in words): return time.time() - t
        yield 250
    say(f"   TIMEOUT waiting for {words}"); return None

def implements():
    """harness file -> interface ids, read from the sidecars"""
    import yaml
    out = {}
    for m in sorted(SAT.glob("*.meta.yaml")):
        try:
            d = yaml.safe_load(m.read_text(encoding="utf-8")) or {}
            ids = ((d.get("harness") or {}).get("implements")) or []
            out[m.name[: -len(".meta.yaml")]] = list(ids)
        except Exception as e: out[m.name] = str(e)
    return out

STEP_ERRORS = []
def guarded(name, gen):
    """run a step; an exception is logged and the walk goes on"""
    try:
        r = yield from gen
        return r
    except Exception:
        say(f"== STEP FAILED {name}: " + traceback.format_exc()); STEP_ERRORS.append(name)
        for t in tops():
            if t is not W:
                try: key("escape", target=t)
                except Exception: pass
        return None

# ============================================================================================
def s00_first_start():
    t = Timer("S00 first start: start card")
    shot("S00-start"); desk("S00-start-desk")
    from PySide6.QtWidgets import QLabel
    from hds.gui import strings as S
    for l in W.findChildren(QLabel):
        if l.isVisible() and l.text().startswith(S.START_FIRST[:30]):
            say(f"   intro label {l.width()}x{l.height()} heightForWidth {l.heightForWidth(l.width())}")
    say("   start card labels:", [x[:120] for x in labels(W)][:12])
    t.done()
    yield 200

def s01_diagram():
    SAT.mkdir(parents=True, exist_ok=True)  # the person makes the folder in the dialog
    t = Timer("S01 Block diagram… on the start card, choose the empty folder Documents\\sat")
    choose(SAT, "diagram-folder"); trig("Block diagram…"); yield 4000
    t.done(status()[:200])
    t = Timer("S01b Create diagram")
    b = [x for x in W.findChildren(QPushButton) if x.isVisible() and x.text().replace("&", "").startswith("Create diagram")]
    say("   create button", bool(b))
    if b: QTimer.singleShot(0, b[0].click)
    yield 1500
    t.done(status()[:200])
    say("   files:", sorted(p.name for p in SAT.iterdir()))
    shot("S01-created")

def s02_blocks():
    ed = editor()
    units = [("OBC", ["FM", "EM"]), ("PCDU", ["FM", "EM"]), ("CAMERA", ["FM", "EM"]), ("PSU", None)]
    t = Timer("S02 four blocks by keyboard: OBC, PCDU, CAMERA (unit, FM+EM), PSU (EGSE)")
    for name, models in units:
        W.activateWindow(); QApplication.processEvents(); key("ctrl+1", target=W); yield 300
        if models is None:
            a = act("EGSE", ed); say("   EGSE action", a is not None)
            if a: a.trigger()
            yield 600
        else:
            key("b"); yield 500
        fdesc("new block")
        typ(name); key("return"); yield 300
        if models:
            for i in range(7):
                key("tab"); yield 120
                fw = focusw()
                if isinstance(fw, QCheckBox) and fw.accessibleName().startswith("Models"):
                    m = fw.accessibleName().split()[-1]
                    if (m in models) != fw.isChecked(): key("space"); yield 150
        key("escape"); yield 300
        say("   ", name, "status:", status()[:140])
    shot("S02-blocks")
    t.done()

def s03_links():
    ed = editor()
    t = Timer("S03 five links by keyboard (Tab, Ctrl+Space, Tab, Ctrl+Shift+L, name)")
    for a_, b_, ty, nm in LINKS:
        W.activateWindow(); QApplication.processEvents(); key("ctrl+1", target=W); yield 300
        ed.canvas.setFocus(); key("escape"); yield 200
        ed.canvas.scene().clearSelection(); yield 100
        s1 = yield from tab_to(a_)
        key("ctrl+space"); yield 250
        s2 = yield from tab_to(b_)
        if s2 is None:
            for i in range(8):
                key("shift+tab"); yield 200
                if status().startswith(b_ + " "): s2 = status(); break
        i = ed.link_type.findData(ty); ed.link_type.setCurrentIndex(i)
        key("ctrl+shift+l"); yield 600
        fw = fdesc("after link")
        if isinstance(fw, QLineEdit):
            typ(nm); key("return"); yield 300
        say("   link", nm, "status:", status()[:160])
        key("escape"); yield 300
    shot("S03-links")
    t.done()

def s04_subsystems():
    ed = editor()
    t = Timer("S04 subsystems Avionics (OBC, PCDU) and Payload (CAMERA)")
    for members, nm in ((["OBC", "PCDU"], "Avionics"), (["CAMERA"], "Payload")):
        W.activateWindow(); QApplication.processEvents(); key("ctrl+1", target=W); yield 300
        ed.canvas.setFocus(); key("escape"); yield 200
        ed.canvas.scene().clearSelection(); yield 100
        for k, m in enumerate(members):
            yield from tab_to(m)
            if k < len(members) - 1: key("ctrl+space"); yield 200
        a = act("Subsystem", ed); a.trigger(); yield 700
        fw = focusw()
        if isinstance(fw, QLineEdit): fw.selectAll(); typ(nm); key("return"); yield 300
        say("   subsystem", nm, "status:", status()[:160])
        key("escape"); yield 300
    shot("S04-subsystems")
    t.done()
    say("   system.blocks.yaml:\n" + (SAT / "system.blocks.yaml").read_text(encoding="utf-8")[:3000])

def s05_library():
    write_tables()
    t = Timer("S05a Insert > Devices…, Choose… library folder sat\\library, Use for the project")
    trig("Devices…"); yield 1500
    d = dlg("Devices"); shot("S05-devices-nolib", d)
    (SAT / "library").mkdir(exist_ok=True)
    POLICY["prefer"] = ["Use for the project"]
    choose(SAT / "library", "library-folder"); click(d, "Choose"); yield 5000
    POLICY["prefer"] = []
    say("   labels:", [x[:200] for x in labels(d)][:10])
    say("   config:", sorted(p.name for p in (SAT / "config").glob("*")) if (SAT / "config").exists() else "no config folder",
        (SAT / "config" / "library.json").read_text(encoding="utf-8")[:300] if (SAT / "config" / "library.json").exists() else "")
    t.done()
    for name in TABLE:
        t = Timer(f"S05b Import table… {name}.csv")
        nf = [e for e in d.findChildren(QLineEdit) if e.isVisible()]
        for e in nf:
            if "ame" in (e.accessibleName() + e.placeholderText()): e.setText(name)
        choose(TABLES / f"{name}.csv", f"import-{name}"); click(d, "Import table"); yield 4000
        say("   after import:", [x[:200] for x in labels(d)][-3:], "| status", status()[:200])
        t.done()
    shot("S05-devices-imported", d)
    say("   library files:", sorted(p.name for p in (SAT / "library").glob("*")))
    key("escape", target=d); yield 600
    ed = editor()
    say("   library_devices:", ed.library_devices() if ed else None)

def s06_harnesses():
    ed = editor()
    t = Timer("S06 Show FM, Diagram > New harnesses… (all links of FM)")
    ed.show_model.setCurrentIndex(ed.show_model.findText("FM")); yield 400
    def h():
        d = QApplication.activeModalWidget(); say("   modal", d and d.windowTitle())
        if d is None or isinstance(d, QMessageBox): return
        shot("S06-newharnesses", d); say("   labels:", [l[:250] for l in labels(d)][:12])
        for tw in d.findChildren(QTreeWidget):
            say("   rows", [[tw.topLevelItem(r).text(c) for c in range(min(5, tw.columnCount()))] for r in range(tw.topLevelItemCount())])
        ok = [b for b in buttons(d) if b.text().replace("&", "").startswith(("Create", "Make", "Write"))]
        if ok: ok[0].click()
    QTimer.singleShot(1500, h)
    a = act("New harnesses…", ed); QTimer.singleShot(0, a.trigger); yield 6000
    say("   status:", status()[:300])
    say("   harnesses:", implements())
    t.done()

def s07_wires():
    imp = implements()
    for h, ids in imp.items():
        rows = [r for i in (ids if isinstance(ids, list) else []) for r in WIRES.get(i, [])]
        if not rows: say("   no wires for", h, ids); continue
        t = Timer(f"S07 {h} {ids}: Go to, paste {len(rows)} wires, Ctrl+S, Check")
        yield from goto(h)
        say("   title", W.windowTitle(), "| status", status()[:160])
        txt = "From\tTo\tCable\tWire label\tColour\tGauge\tLength\n" + "".join(f"{a}\t{b}\tW1\t{signal_of(a)}\t{col}\t0.5 mm2\t1.2 m\n" for a, b, col in rows)
        QGuiApplication.clipboard().setText(txt)
        W.activateWindow(); QApplication.processEvents(); key("ctrl+3", target=W); yield 500
        key("ctrl+v"); yield 900; say("   paste:", status()[:200])
        W.activateWindow(); QApplication.processEvents(); key("ctrl+s", target=W); yield 1200; say("   save:", status()[:200])
        key("ctrl+2", target=W); yield 300
        t2 = time.time()
        W.activateWindow(); QApplication.processEvents(); key("ctrl+r", target=W)
        c = None
        for _ in range(80):
            yield 250
            c = dlg("Check")
            if c: break
        if c:
            say(f"   check window after {time.time()-t2:.1f} s:", [l[:200] for l in labels(c)][:3]); shot(f"S07-{h}-check", c); key("escape", target=c)
        yield 300
        t.done()
    render_summary("after wires")

def s08_export(tag, prefer=("Replace",)):
    t = Timer(f"S08 File > Export project… ({tag})")
    n0 = len(RENDERS)
    trig("Export project…"); yield 2500
    d = dlg("Export project"); shot(f"S08-export-{tag}", d)
    say("   labels:", [l[:250] for l in labels(d)][:8])
    for tw in d.findChildren(QTreeWidget):
        say("   rows:", [[tw.topLevelItem(r).text(c) for c in range(tw.columnCount())] for r in range(tw.topLevelItemCount())])
    b = [x for x in buttons(d) if x.text().replace("&", "").startswith("Export ")]
    POLICY["prefer"] = list(prefer)
    t2 = time.time()
    if b: say("   button:", b[0].text()); QTimer.singleShot(0, b[0].click)
    yield 1000
    dt = yield from wait_labels(d, ["Exported", "exported", "failed", "stopped", "current"], 300)
    say(f"   export run {time.time()-t2:.1f} s")
    say("   after:", [l[:400] for l in labels(d)][:8])
    for x in d.findChildren(QPlainTextEdit) + d.findChildren(QTextEdit):
        if x.isVisible(): say("   box:", x.toPlainText()[:1500])
    shot(f"S08-exported-{tag}", d)
    POLICY["prefer"] = []
    key("escape", target=d); yield 500
    t.done()
    part = RENDERS[n0:]
    if part:
        slow = max(part, key=lambda r: r[0])
        say(f"   export {tag}: {len(part)} dot calls, total {sum(r[0] for r in part):.1f} s, slowest {slow[0]:.2f} s of limit {slow[2]} s")
    say("   files:", sorted(p.name for p in SAT.iterdir() if p.is_file())[:80])

def s09_git_and_changes(git):
    gitexe = shutil.which("git")
    t = Timer(f"S09 File > Changes in the project since… ({'git on PATH' if git else 'no git on PATH'}: {gitexe})")
    trig("Changes in the project since…"); yield 2500
    d = dlg("Changes in the project")
    if d is None:
        say("   no window; status:", status()[:300]); t.done(); return
    rev = [c for c in d.findChildren(QComboBox) if c.isVisible()]
    say("   since offers:", [rev[0].itemText(i) for i in range(rev[0].count())] if rev else None)
    say("   labels:", [l[:400] for l in labels(d)][:6])
    click(d, "List changes"); yield 3000
    say("   outcome:", [l[:500] for l in labels(d)][:6])
    for x in d.findChildren(QPlainTextEdit) + d.findChildren(QTextEdit):
        if x.isVisible(): say("   list:", x.toPlainText()[:1200])
    shot(f"S09-changes-{'git' if git else 'nogit'}", d)
    key("escape", target=d); yield 500
    t.done()

def git_tag_cdr():
    gitdir = r"C:\Program Files\Git\cmd" if WIN else None
    if WIN and gitdir and Path(gitdir).exists():
        os.environ["PATH"] = os.environ["PATH"] + ";" + gitdir
    g = shutil.which("git"); say("   git:", g)
    if not g: return False
    for c in (["init", "-q"], ["-c", "user.email=ait@example.invalid", "-c", "user.name=AIT", "add", "-A"],
              ["-c", "user.email=ait@example.invalid", "-c", "user.name=AIT", "commit", "-qm", "CDR baseline"], ["tag", "CDR"]):
        r = subprocess.run([g, *c], cwd=SAT, capture_output=True, text=True); say("   git", " ".join(c[-2:]), r.returncode, r.stderr[:200])
    return True

def s10_rework():
    imp = implements(); h = next((k for k, v in imp.items() if v == ["IF-1"] or "IF-1" in v), None)
    t = Timer(f"S10 rework {h}: Wires tab, To of wire 5 -> CAMERA_J1:6, Ctrl+S")
    yield from goto(h)
    W.activateWindow(); QApplication.processEvents(); key("ctrl+3", target=W); yield 500
    tv = focusw()
    tv = tv if isinstance(tv, QTableView) else next(x for x in W.findChildren(QTableView) if x.isVisible())
    m = tv.model(); hdr = [m.headerData(c, Qt.Orientation.Horizontal) for c in range(m.columnCount())]
    say("   wire columns:", hdr)
    ci = hdr.index("To")
    tv.setCurrentIndex(m.index(4, ci)); yield 200
    key("f2", target=tv); yield 300
    e = focusw(); say("   editor", type(e).__name__)
    if isinstance(e, QLineEdit): e.selectAll(); typ("CAMERA_J1:6", e); key("return", target=e)
    yield 700; say("   status:", status()[:200])
    W.activateWindow(); QApplication.processEvents(); key("ctrl+s", target=W); yield 1200; say("   save:", status()[:200])
    t.done()

def s11_retest():
    t = Timer("S11 File > Retest list… and Write retest list")
    trig("Retest list…"); yield 2000
    d = dlg("Retest")
    if d is None: say("   no Retest window; status", status()[:200]); t.done(); return
    shot("S11-retest", d)
    say("   labels:", [l[:300] for l in labels(d)][:8])
    b = button(d, "Write retest list")
    if b and b.isEnabled():
        QTimer.singleShot(0, b.click); yield 2500
    say("   after write:", [l[:300] for l in labels(d)][-3:], "| files:", sorted(p.name for p in SAT.glob("*retest*")))
    key("escape", target=d); yield 500
    t.done()

def s12_rename():
    t = Timer("S12 Edit > Rename signal… RTN_CAM -> RTN_28V_CAM, list places, Rename")
    trig("Rename signal…"); yield 1500
    d = dlg("Rename signal")
    old = form_field(d, "Old name"); new = form_field(d, "New name")
    say("   old prefilled:", old.text() if old else None)
    if old: set_text(old, "RTN_CAM")
    t2 = time.time()
    if new: set_text(new, "RTN_28V_CAM"); key("return", target=new)
    yield 500
    for _ in range(240):
        b = button(d, "Rename")
        if b is not None and b.isEnabled(): break
        yield 250
    say(f"   places listed after {time.time()-t2:.1f} s:", [l[:300] for l in labels(d)][:6])
    for x in d.findChildren(QPlainTextEdit) + d.findChildren(QTextEdit) + d.findChildren(QTreeWidget):
        if x.isVisible():
            say("   places:", (x.toPlainText() if hasattr(x, "toPlainText") else f"{x.topLevelItemCount()} rows")[:900])
    shot("S12-rename-listed", d)
    t3 = time.time()
    click(d, "Rename"); yield 500
    dt = yield from wait_labels(d, ["Renamed", "renamed"], 120)
    say(f"   rename done after {time.time()-t3:.1f} s:", [l[:300] for l in labels(d)][-3:])
    shot("S12-rename-done", d)
    key("escape", target=d); yield 500
    t.done()
    say("   grep RTN_CAM left:", [p.name for p in SAT.glob("*.y*ml") if "RTN_CAM" in p.read_text(encoding="utf-8")])

def s13_link_pins():
    t = Timer("S13 Go to 'IF-5 pins' -> Pins of IF-5")
    t2 = time.time()
    yield from goto("IF-5 pins", 2500)
    d = dlg("Pins of")
    say(f"   window after {time.time()-t2:.1f} s (includes driver waits):", d.windowTitle() if d else None)
    if d:
        shot("S13-link-pins", d)
        for tw in d.findChildren(QTreeWidget):
            rows = []
            for r in range(tw.topLevelItemCount()):
                it = tw.topLevelItem(r); rows.append(it.text(0))
                for c in range(it.childCount()):
                    rows.append("  " + " | ".join(it.child(c).text(k) for k in range(tw.columnCount())))
            say("   rows:\n" + "\n".join(rows[:30]))
        say("   labels:", [l[:300] for l in labels(d)][:5])
        key("escape", target=d); yield 500
    t.done()

def s14_report():
    t = Timer("S14 File > Project report… Write report…")
    trig("Project report…"); yield 2500
    d = dlg("Project report")
    if d is None: say("   no report window"); t.done(); return
    say("   labels:", [l[:300] for l in labels(d)][:5])
    target = DOCS / "sat-report.ods"
    choose(target, "report-save")
    t2 = time.time(); click(d, "Write report"); yield 1500
    for _ in range(240):
        if target.exists() and any("Wrote" in l or "written" in l for l in labels(d)): break
        yield 500
    say(f"   write {time.time()-t2:.1f} s; exists {target.exists()}; labels:", [l[:300] for l in labels(d)][-3:])
    shot("S14-report", d); key("escape", target=d); yield 500
    t.done()

def s15_relay():
    (SAT / "relay.yml").write_text(
        "connectors:\n  X1:\n    pincount: 2\n    pinlabels: [NO, COM]\n    type: relay\n    pn: 010\n"
        "  X2:\n    pincount: 2\ncables:\n  C1:\n    wirecount: 2\nconnections:\n  - - X1: [1-2]\n    - C1: [1-2]\n    - X2: [1-2]\n",
        encoding="utf-8")
    t = Timer("S15 File > Open… a hand-written relay.yml (NO, 010) -> note -> Quote them -> Ctrl+S")
    POLICY["prefer"] = ["Quote"]
    choose(SAT / "relay.yml", "open-relay"); trig("Open…"); yield 5000
    POLICY["prefer"] = []
    say("   status:", status()[:300], "| title:", W.windowTitle())
    W.activateWindow(); QApplication.processEvents(); key("ctrl+s", target=W); yield 1200
    say("   save:", status()[:300])
    say("   file now:\n" + (SAT / "relay.yml").read_text(encoding="utf-8"))
    t.done()

def s16_session_end():
    """an unsaved edit, then wait: the setup run again closes the Workbench (Restart Manager)"""
    imp = implements(); h = next((k for k, v in imp.items() if "IF-5" in v), None)
    yield from goto(h)
    app = QApplication.instance()
    app.commitDataRequest.connect(lambda m: say("== commitDataRequest"))
    app.aboutToQuit.connect(lambda: say("== aboutToQuit; saved:", W.store.is_saved, "session copy:", getattr(W, "_session_copy", None)))
    held = None
    dll = os.environ.get("WALK_DLL")
    if dll:
        import ctypes as _c
        held = _c.WinDLL(dll); say("   holds", dll)
        globals()["_HELD"] = held
    W.add_splice(); say("   edited", h, "saved:", W.store.is_saved)
    Path(os.environ["WALK_MARKER"]).write_text(str(os.getpid()), encoding="utf-8")
    say("   marker written; waiting for the setup to close the Workbench")
    for _ in range(1200):
        m = QApplication.activeModalWidget()
        if m is not None: say("   modal while waiting:", type(m).__name__, m.windowTitle()); yield 2000
        yield 250

def script():
    yield 1500
    W.activateWindow()
    answerer()
    time_dot()
    say("   platform:", QGuiApplication.platformName(), "| PATH:", os.environ.get("PATH"), "| dot:", shutil.which("dot"), "| git:", shutil.which("git"))
    yield from guarded("s00", s00_first_start())
    for name, fn in (("s01", s01_diagram), ("s02", s02_blocks), ("s03", s03_links), ("s04", s04_subsystems),
                     ("s05", s05_library), ("s06", s06_harnesses), ("s07", s07_wires)):
        yield from guarded(name, fn())
    yield from guarded("s08a", s08_export("first"))
    yield from guarded("s09a", s09_git_and_changes(False))
    ok = git_tag_cdr()
    yield from guarded("s10", s10_rework())
    yield from guarded("s11", s11_retest())
    yield from guarded("s12", s12_rename())
    yield from guarded("s13", s13_link_pins())
    if ok: yield from guarded("s09b", s09_git_and_changes(True))
    yield from guarded("s14", s14_report())
    yield from guarded("s08b", s08_export("after-rework"))
    yield from guarded("s15", s15_relay())
    render_summary("whole walk")
    say("   step errors:", STEP_ERRORS)
    say("   native dialogs:", NATIVE_SEEN)
    (OUTD / "renders.json").write_text(json.dumps(RENDERS, indent=0))
    if SESSION_END:
        yield from guarded("s16", s16_session_end())

app, w = window(); W = w
run(script, app)
