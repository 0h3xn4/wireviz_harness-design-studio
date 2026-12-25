# W0 (gate): the empty start (start card): is there a UIA tree at all? Then 8 Tabs.
from common_win import *
app, w = window()
def script():
    yield 2500
    focus("start")
    yield ck("w0-00-start")
    for i in range(8):
        key("Tab"); yield 700; focus(f"Tab {i+1}")
    yield ck("w0-01-tabbed")
run(script, app)
