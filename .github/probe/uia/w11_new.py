# W11 (R174): the R167 note (Quote them / Not now) on opening a hand-written harness with NO and
# 010, then Quote them on a second open; the R168 File > Retest list… window over a filled plan
# after a rework: Tab walk, Write retest list, what is said.
from common_win import *
import re, zipfile
from xml.etree import ElementTree as ET
proj = scratch("w11")
app, w = window()
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QMessageBox, QPushButton
RELAY = """\
connectors:
  K1: {pins: [1, 2, 3], pinlabels: [COM, NO, NC]}
  X2: {pins: [01, 02, 010]}
cables:
  W1: {wirecount: 3, colors: [RD, BK, WH], gauge: 0.5 mm2, length: 1, length_unit: m}
connections:
  - - K1: [1-3]
    - W1: [1-3]
    - X2: [01, 02, 010]
"""
THREE = """\
connectors:
  J1: {pins: [1, 2, 3, 4], pinlabels: [PWR, RTN, SIG, SPARE]}
  J2: {pins: [1, 2, 3, 4], pinlabels: [PWR, RTN, SIG, SPARE]}
cables:
  W1: {wirecount: 3, colors: [RD, BK, WH], gauge: 0.5 mm2, length: 1, length_unit: m}
connections:
  - - J1: [1-3]
    - W1: [1-3]
    - J2: [1-3]
"""
MOVED = THREE.replace("    - J2: [1-3]", "    - J2: [1, 2, 4]")
TABLE = "urn:oasis:names:tc:opendocument:xmlns:table:1.0"
TEXT = "urn:oasis:names:tc:opendocument:xmlns:text:1.0"
OFFICE = "urn:oasis:names:tc:opendocument:xmlns:office:1.0"
def fill(path, result):
    with zipfile.ZipFile(path) as z:
        items = [(i, z.read(i.filename)) for i in z.infolist()]
    xml = dict((i.filename, d) for i, d in items)["content.xml"].decode("utf-8")
    for prefix, uri in re.findall(r'xmlns:([\w-]+)="([^"]+)"', xml):
        ET.register_namespace(prefix, uri)
    root = ET.fromstring(xml)
    sheet = next(t for t in root.iter(f"{{{TABLE}}}table") if t.get(f"{{{TABLE}}}name") == "Test")
    for row in sheet.iter(f"{{{TABLE}}}table-row"):
        cells = [c for c in row if c.tag == f"{{{TABLE}}}table-cell"]
        if len(cells) > 7 and "".join(cells[6].itertext()) in ("continuity", "isolation"):
            cells[7].set(f"{{{OFFICE}}}value-type", "string")
            ET.SubElement(cells[7], f"{{{TEXT}}}p").text = result
    new = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    with zipfile.ZipFile(path, "w") as z:
        for info, data in items:
            z.writestr(info, new if info.filename == "content.xml" else data)
relay = WORK / "w11relay"; relay.mkdir(parents=True, exist_ok=True)
(relay / "R1.yml").write_text(RELAY, encoding="utf-8")
rt = WORK / "w11retest"; rt.mkdir(parents=True, exist_ok=True)
from hds.adapter import load_harness
from hds.ods import write_plan
(rt / "W001.yml").write_text(THREE, encoding="utf-8")
write_plan(load_harness(rt / "W001.yml"), rt / "W001.ods")
fill(rt / "W001.ods", "PASS")
(rt / "W001.yml").write_text(MOVED, encoding="utf-8")
def st(tag):
    say(f"  {tag} status:", w.statusBar().currentMessage()[:200])
def boxes():
    return [t for t in tops() if isinstance(t, QMessageBox)]
def script():
    yield 1500
    QTimer.singleShot(0, lambda: w.open_file(relay / "R1.yml")); yield 4000
    say("note:", [(m.windowTitle(), m.text()[:400]) for m in boxes()]); focus("note")
    yield ck("w11-00-quote-note")
    for i in range(3):
        key("Tab"); yield 700; focus(f"note Tab {i+1}")
    key("Escape"); yield 1500; focus("after Not now"); st("not now")
    QTimer.singleShot(0, act(w, "Close").trigger); yield 2000
    for m in boxes():
        say("close question:", m.text()[:200]); key("Escape"); yield 800
    QTimer.singleShot(0, lambda: w.open_file(relay / "R1.yml")); yield 4000
    focus("note again")
    key("Return"); yield 2500; focus("after Quote them"); st("quoted")
    say("file now:", (relay / "R1.yml").read_text(encoding="utf-8")[:300].replace("\n", " | "))
    yield ck("w11-01-quoted")
    QTimer.singleShot(0, lambda: w.open_file(rt / "W001.yml")); yield 3500
    for m in boxes():
        say("box:", m.text()[:200]); key("Escape"); yield 800
    st("retest harness")
    QTimer.singleShot(0, act(w, "Retest list…").trigger); yield 3000
    say("tops:", [f"{type(t).__name__}:{t.windowTitle()}" for t in tops()]); focus("retest open")
    yield ck("w11-02-retest")
    for i in range(6):
        key("Tab"); yield 700; focus(f"retest Tab {i+1}")
    dlg = [t for t in tops() if t is not w and not isinstance(t, QMessageBox)]
    btn = None
    if dlg:
        btn = next((b for b in dlg[-1].findChildren(QPushButton) if "Write" in b.text()), None)
    say("write button:", btn and btn.text(), btn and btn.isEnabled())
    if btn is not None:
        btn.setFocus(); yield 1000; focus("write button")
        key("space"); yield 3000; focus("after Write")
        say("outcome:", [l.text()[:300] for l in dlg[-1].findChildren(type(dlg[-1].outcome))][:3] if hasattr(dlg[-1], "outcome") else "")
    yield ck("w11-03-written")
    for i in range(3):
        key("Tab"); yield 700; focus(f"after write Tab {i+1}")
    key("Escape"); yield 1200; focus("after Esc")
run(script, app)
