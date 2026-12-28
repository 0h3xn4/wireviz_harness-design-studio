# THROWAWAY probe (thread "Make the manual readable by screen readers", 2026-12-28), not product
# code. W422-01: Help > User manual at Quick start, Tab from the contents to the page, Down
# through the first lines, Tab to links, Enter on one; the UIA line at the caret after each key,
# read with NVDA running.
from common_win import *  # noqa: F403

app, w = window()  # noqa: F405


def script():
    yield 2000
    say("=== the manual")  # noqa: F405
    m = w.show_manual()
    yield 4000
    m.contents.setFocus()
    yield 1000
    focus("contents")  # noqa: F405
    key("Tab")  # noqa: F405
    yield 1500
    focus("after Tab")  # noqa: F405
    say("  round 2: by paragraph =", m.page.by_paragraph())  # noqa: F405
    yield ck("man-00", "caret")  # noqa: F405
    for n in range(1, 17):
        key("Down")  # noqa: F405
        yield 1200
        yield ck(f"man-d{n:02d}", "caret")  # noqa: F405
    for n in range(1, 4):
        key("Tab")  # noqa: F405
        yield 1200
        focus(f"link Tab {n}")  # noqa: F405
        say("  link at caret:", m.page.link_at_cursor())  # noqa: F405
        yield ck(f"man-t{n}", "caret")  # noqa: F405
    key("Return")  # noqa: F405
    yield 2500
    say("  shown:", m.current)  # noqa: F405
    yield ck("man-enter", "caret")  # noqa: F405
    key("Down")  # noqa: F405
    yield 1200
    yield ck("man-enter-d1", "caret")  # noqa: F405
    m.close()
    yield 1500


run(script, app)  # noqa: F405
