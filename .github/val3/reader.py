"""UIA side of the R149 Windows probe (temporary, not product code).

    python reader.py <scenario.py> <out folder>

Starts the scenario (the Workbench) as a child process and, as a UI Automation client in this
process (the same API Narrator and NVDA read), logs every focus change, notification
(Qt's announcements), window/menu/live-region event and Name/HelpText/Value change of the child,
and writes the UIA tree of its windows at each checkpoint the scenario asks for."""

import sys

sys.coinit_flags = 0  # COINIT_MULTITHREADED: UIA calls the handlers on its own threads

import ctypes  # noqa: E402
import os  # noqa: E402
import subprocess  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
import traceback  # noqa: E402
from pathlib import Path  # noqa: E402

import comtypes  # noqa: E402
import comtypes.client  # noqa: E402

comtypes.client.GetModule("UIAutomationCore.dll")
from comtypes.gen import UIAutomationClient as U  # noqa: E402

SCRIPT = Path(sys.argv[1]).resolve()
OUT = Path(sys.argv[2]).resolve()
OUT.mkdir(parents=True, exist_ok=True)
CKD = OUT / "ck"
CKD.mkdir(exist_ok=True)
LOG = OUT / "events.log"
_lock = threading.Lock()


def log(line):
    t = time.time()
    stamp = f"{t:.3f} {time.strftime('%H:%M:%S', time.gmtime(t))}.{int(t * 1000) % 1000:03d}"
    with _lock, open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{stamp} {line}\n")


CT = {getattr(U, n): n[4:-13] for n in dir(U) if n.startswith("UIA_") and n.endswith("ControlTypeId")}
P = dict(
    name=30005, ctype=30003, ltype=30004, help=30013, accel=30006, akey=30007, aid=30011,
    cls=30012, kfocusable=30009, hasfocus=30008, offscreen=30022, enabled=30010, pid=30002,
    rect=30001, fdesc=30159, value=30045, hasvalue=30043, readonly=30046, toggle=30086,
    expand=30070, selected=30079, live=30135, status=30026, posinset=30152, sizeofset=30153,
    level=30154, required=30025, haslabel=30018, hastoggle=30041, hasexpand=30028,
    hasselitem=30036,
)
PNAME = {v: k for k, v in P.items()}

try:
    uia = comtypes.client.CreateObject(U.CUIAutomation8, interface=U.IUIAutomation5)
    HAS5 = True
except Exception:  # older Windows: no notification events
    uia = comtypes.client.CreateObject(U.CUIAutomation, interface=U.IUIAutomation)
    HAS5 = False
root = uia.GetRootElement()
CHILD_PID = [0]


def _v(e, pid, cached=False):
    try:
        return e.GetCachedPropertyValue(pid) if cached else e.GetCurrentPropertyValue(pid)
    except Exception as exc:  # element gone, property not supported
        return f"<{type(exc).__name__}>"


def short(v, n=160):
    s = repr(v)
    return s if len(s) <= n else s[:n] + "…'"


def describe(e, cached=False):
    g = lambda k: _v(e, P[k], cached)  # noqa: E731
    ct = g("ctype")
    parts = [f"{CT.get(ct, ct)}", f"name={short(g('name'))}"]
    lt = g("ltype")
    if lt and lt != CT.get(ct, "").lower():
        parts.append(f"ltype={short(lt)}")
    for k in ("help", "fdesc", "accel", "akey", "status"):
        val = g(k)
        if val not in ("", None, 0):
            parts.append(f"{k}={short(val)}")
    if g("hasvalue") is True:
        val = g("value")
        if val not in ("", None) or CT.get(ct) in ("Edit", "ComboBox", "Spinner", "DataItem"):
            parts.append(f"value={short(val)}" + (" ro" if g("readonly") is True else ""))
    if g("hastoggle") is True:
        parts.append(f"toggle={g('toggle')}")
    if g("hasexpand") is True:
        parts.append(f"expand={g('expand')}")
    sel = g("selected") is True and g("hasselitem") is True
    flags = [w for k, w in (("kfocusable", "focusable"), ("hasfocus", "FOCUSED"),
                            ("offscreen", "offscreen"),
                            ("required", "required")) if g(k) is True]
    if sel:
        flags.append("selected")
    if g("enabled") is False:
        flags.append("disabled")
    if flags:
        parts.append("[" + ",".join(flags) + "]")
    pos, size, lvl = g("posinset"), g("sizeofset"), g("level")
    if isinstance(size, int) and size > 0:
        parts.append(f"pos={pos}/{size}")
    if isinstance(lvl, int) and lvl > 0:
        parts.append(f"level={lvl}")
    live = g("live")
    if isinstance(live, int) and live:
        parts.append(f"live={live}")
    aid = g("aid")
    if aid:
        parts.append(f"aid={short(aid, 80)}")
    r = g("rect")
    if isinstance(r, tuple) and len(r) == 4:
        parts.append("rect=(%d,%d,%d,%d)" % tuple(int(x) for x in r))
    return " ".join(parts)


def mine(sender):
    try:
        return sender.CurrentProcessId == CHILD_PID[0]
    except Exception:
        return False


CHAINS = os.environ.get("A11Y_CHAINS") == "1"


def chain(e):
    """The ancestors of `e` up to the desktop: control type, name, runtime id."""
    out, walker = [], uia.RawViewWalker
    try:
        p = walker.GetParentElement(e)
        while p and len(out) < 14:
            ct = _v(p, P["ctype"])
            try:
                rid = ".".join(str(x) for x in p.GetRuntimeId())
            except Exception:
                rid = "?"
            out.append(f"{CT.get(ct, ct)}:{short(_v(p, P['name']), 40)}#{rid}")
            if ct == 50033 and _v(p, P["pid"]) != CHILD_PID[0]:
                break
            p = walker.GetParentElement(p)
    except Exception as exc:
        out.append(f"<{type(exc).__name__}>")
    return " < ".join(out)


class FocusH(comtypes.COMObject):
    _com_interfaces_ = [U.IUIAutomationFocusChangedEventHandler]

    def HandleFocusChangedEvent(self, sender):
        try:
            if mine(sender):
                log("FOCUS  " + describe(sender))
                if CHAINS:
                    log("CHAIN  " + chain(sender))
        except Exception:
            log("FOCUS  <error> " + traceback.format_exc(limit=1).replace("\n", " "))


EVN = {20016: "WINDOW-OPENED", 20017: "WINDOW-CLOSED", 20003: "MENU-OPENED",
       20007: "MENU-CLOSED", 20018: "MENU-MODE-START", 20019: "MENU-MODE-END",
       20024: "LIVE-REGION", 20023: "SYSTEM-ALERT", 20000: "TOOLTIP-OPENED",
       20012: "ELEMENT-SELECTED", 20009: "INVOKED"}


class AutoH(comtypes.COMObject):
    _com_interfaces_ = [U.IUIAutomationEventHandler]

    def HandleAutomationEvent(self, sender, eventId):
        try:
            if mine(sender):
                log(f"EVENT  {EVN.get(eventId, eventId)} " + describe(sender))
        except Exception:
            log("EVENT  <error>")


class PropH(comtypes.COMObject):
    _com_interfaces_ = [U.IUIAutomationPropertyChangedEventHandler]

    def HandlePropertyChangedEvent(self, sender, propertyId, newValue):
        try:
            if mine(sender):
                nm = _v(sender, P["name"])
                ct = _v(sender, P["ctype"])
                nv = getattr(newValue, "value", newValue)
                log(f"PROP   {PNAME.get(propertyId, propertyId)}={short(nv)} on "
                    f"{CT.get(ct, ct)} name={short(nm, 80)}")
        except Exception:
            log("PROP   <error>")


class NoteH(comtypes.COMObject):
    _com_interfaces_ = [U.IUIAutomationNotificationEventHandler] if HAS5 else []

    def HandleNotificationEvent(self, sender, kind, processing, display, activity):
        try:
            if mine(sender):
                ct = _v(sender, P["ctype"])
                log(f"NOTIFY {display!r} kind={kind} processing={processing} "
                    f"activity={activity!r} from {CT.get(ct, ct)} "
                    f"name={short(_v(sender, P['name']), 80)}")
        except Exception:
            log("NOTIFY <error>")


def register():
    handlers = [FocusH(), AutoH(), PropH(), NoteH()]
    uia.AddFocusChangedEventHandler(None, handlers[0])
    for ev in EVN:
        try:
            uia.AddAutomationEventHandler(ev, root, 7, None, handlers[1])
        except Exception as exc:
            log(f"# no handler for event {ev}: {exc}")
    ids = [P["name"], P["help"], P["value"], P["fdesc"], P["toggle"], P["expand"]]
    arr = (ctypes.c_int * len(ids))(*ids)
    try:
        uia.AddPropertyChangedEventHandlerNativeArray(root, 7, None, handlers[2], arr, len(ids))
    except Exception as exc:
        log(f"# no property handler: {exc}")
    if HAS5:
        try:
            uia.AddNotificationEventHandler(root, 7, None, handlers[3])
        except Exception as exc:
            log(f"# no notification handler: {exc}")
    else:
        log("# IUIAutomation5 missing: notification events not logged")
    return handlers


def child_windows():
    cond = uia.CreatePropertyCondition(P["pid"], CHILD_PID[0])
    arr = root.FindAll(2, cond)  # TreeScope_Children
    return [arr.GetElement(i) for i in range(arr.Length)] if arr else []


def dump(name):
    lines, count = [], [0]
    walker = uia.ControlViewWalker

    def walk(e, depth):
        if count[0] > 5000 or depth > 60:
            return
        count[0] += 1
        lines.append("  " * depth + describe(e))
        try:
            c = walker.GetFirstChildElement(e)
        except Exception:
            c = None
        n = 0
        while c:
            n += 1
            if n > 80:
                lines.append("  " * (depth + 1) + "… more children cut")
                break
            walk(c, depth + 1)
            try:
                c = walker.GetNextSiblingElement(c)
            except Exception:
                break

    t0 = time.time()
    wins = child_windows()
    for w in wins:
        walk(w, 0)
    head = [f"# {name}: {len(wins)} top-level window(s) of pid {CHILD_PID[0]}, "
            f"{count[0]} elements, {time.time() - t0:.1f} s"]
    try:
        f = uia.GetFocusedElement()
        chain = []
        while f and len(chain) < 30:
            chain.append(describe(f))
            f = walker.GetParentElement(f)
            if f and _v(f, P["ctype"]) == 50033 and _v(f, P["name"]) == "Desktop":
                break
        head.append("# focus chain (focused first):")
        head += ["#   " + c for c in chain]
    except Exception as exc:
        head.append(f"# focus chain: {exc}")
    (OUT / f"{name}.tree.txt").write_text("\n".join(head + lines) + "\n", encoding="utf-8")
    log(f"DUMP   {name}: {len(wins)} windows, {count[0]} elements")
    return len(wins), count[0]


def caret(name):
    """WIN42-05: the text of the line, paragraph and character at the caret of the focused
    element, as a UIA client (NVDA) gets it from the TextPattern."""
    try:
        e = uia.GetFocusedElement()
        log(f"CARET  {name}: focused " + describe(e))
        pat = e.GetCurrentPattern(10014)  # UIA_TextPatternId
        tp = pat.QueryInterface(U.IUIAutomationTextPattern)
        sel = tp.GetSelection()
        r = sel.GetElement(0)
        for unit, nm in ((0, "char"), (3, "line"), (4, "paragraph")):
            c = r.Clone()
            c.ExpandToEnclosingUnit(unit)
            log(f"CARET  {name}: {nm}={c.GetText(-1)!r}")
        c = r.Clone()
        c.ExpandToEnclosingUnit(3)
        moved = c.Move(3, -1)
        c.ExpandToEnclosingUnit(3)
        log(f"CARET  {name}: line before (moved {moved})={c.GetText(-1)!r}")
    except Exception:
        log(f"CARET  {name}: error " + traceback.format_exc(limit=2).replace(chr(10), " | "))


def main():
    handlers = register()  # noqa: F841 (kept alive)
    env = dict(os.environ, A11Y_OUT=str(OUT), PYTHONUNBUFFERED="1")
    env.setdefault("QT_QPA_PLATFORM", "windows")
    with open(OUT / "app.out", "w", encoding="utf-8") as out:
        proc = subprocess.Popen([sys.executable, "-u", str(SCRIPT)], cwd=str(SCRIPT.parent),
                                env=env, stdout=out, stderr=subprocess.STDOUT)
        CHILD_PID[0] = proc.pid
        log(f"# started {SCRIPT.name} pid {proc.pid}; IUIAutomation5={HAS5}")
        t0, done = time.time(), set()
        while proc.poll() is None:
            for req in sorted(CKD.glob("*.req")):
                if req.stem in done:
                    continue
                done.add(req.stem)
                try:
                    if req.read_text().strip() == "caret":
                        caret(req.stem)
                    else:
                        dump(req.stem)
                except Exception:
                    log("DUMP   error " + traceback.format_exc().replace("\n", " | "))
                (CKD / f"{req.stem}.done").write_text("ok")
            if time.time() - t0 > 660:
                log("# reader TIMEOUT, killing the app")
                proc.kill()
                break
            time.sleep(0.1)
        time.sleep(1.0)
        log(f"# app exit code {proc.returncode}")
    try:
        uia.RemoveAllEventHandlers()
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
