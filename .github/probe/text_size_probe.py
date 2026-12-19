"""R123 probe (temporary, removed before merge): does Qt 6.12 on Windows see the Windows
"Accessibility > Text size" setting (HKCU\\Software\\Microsoft\\Accessibility\\TextScaleFactor)?

Usage: python text_size_probe.py LABEL [--live NEW_FACTOR]
Prints one JSON object: the registry value, the system message font of
SystemParametersInfo(SPI_GETNONCLIENTMETRICS), what Qt reports as the default and system fonts,
and the fonts of the HDS theme. --live changes the setting while the app runs, broadcasts
WM_SETTINGCHANGE and reports the Qt fonts again.
"""

import ctypes
import json
import sys
import winreg
from ctypes import wintypes

KEY = r"Software\Microsoft\Accessibility"


def registry_factor() -> int | None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as k:
            return int(winreg.QueryValueEx(k, "TextScaleFactor")[0])
    except OSError:
        return None


def set_factor(value: int) -> None:
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, "TextScaleFactor", 0, winreg.REG_DWORD, value)
    broadcast()


def broadcast() -> None:
    HWND_BROADCAST, WM_SETTINGCHANGE, SMTO_ABORTIFHUNG = 0xFFFF, 0x001A, 0x0002
    result = wintypes.DWORD()
    for area in ("WindowMetrics", "Accessibility", None):
        ctypes.windll.user32.SendMessageTimeoutW(
            HWND_BROADCAST, WM_SETTINGCHANGE, 0, area, SMTO_ABORTIFHUNG, 2000, ctypes.byref(result)
        )


class LOGFONTW(ctypes.Structure):
    _fields_ = [
        ("lfHeight", wintypes.LONG), ("lfWidth", wintypes.LONG),
        ("lfEscapement", wintypes.LONG), ("lfOrientation", wintypes.LONG),
        ("lfWeight", wintypes.LONG), ("lfItalic", wintypes.BYTE),
        ("lfUnderline", wintypes.BYTE), ("lfStrikeOut", wintypes.BYTE),
        ("lfCharSet", wintypes.BYTE), ("lfOutPrecision", wintypes.BYTE),
        ("lfClipPrecision", wintypes.BYTE), ("lfQuality", wintypes.BYTE),
        ("lfPitchAndFamily", wintypes.BYTE), ("lfFaceName", wintypes.WCHAR * 32),
    ]


class NONCLIENTMETRICSW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT), ("iBorderWidth", ctypes.c_int),
        ("iScrollWidth", ctypes.c_int), ("iScrollHeight", ctypes.c_int),
        ("iCaptionWidth", ctypes.c_int), ("iCaptionHeight", ctypes.c_int),
        ("lfCaptionFont", LOGFONTW), ("iSmCaptionWidth", ctypes.c_int),
        ("iSmCaptionHeight", ctypes.c_int), ("lfSmCaptionFont", LOGFONTW),
        ("iMenuWidth", ctypes.c_int), ("iMenuHeight", ctypes.c_int),
        ("lfMenuFont", LOGFONTW), ("lfStatusFont", LOGFONTW),
        ("lfMessageFont", LOGFONTW), ("iPaddedBorderWidth", ctypes.c_int),
    ]


def system_fonts() -> dict:
    m = NONCLIENTMETRICSW()
    m.cbSize = ctypes.sizeof(m)
    ok = ctypes.windll.user32.SystemParametersInfoW(0x0029, m.cbSize, ctypes.byref(m), 0)
    return {
        "ok": bool(ok),
        "message": [m.lfMessageFont.lfFaceName, m.lfMessageFont.lfHeight],
        "menu": [m.lfMenuFont.lfFaceName, m.lfMenuFont.lfHeight],
        "caption": [m.lfCaptionFont.lfFaceName, m.lfCaptionFont.lfHeight],
    }


def qt_fonts(app) -> dict:
    from PySide6.QtGui import QFontDatabase, QFontInfo, QGuiApplication

    f = QGuiApplication.font()
    out = {
        "app_font": [f.family(), f.pointSizeF(), QFontInfo(f).pixelSize()],
    }
    for name in ("GeneralFont", "TitleFont", "SmallestReadableFont", "FixedFont"):
        sf = QFontDatabase.systemFont(getattr(QFontDatabase.SystemFont, name))
        out[name] = [sf.family(), sf.pointSizeF()]
    s = app.primaryScreen()
    out["screen"] = {"dpr": s.devicePixelRatio(), "logical_dpi": s.logicalDotsPerInch()}
    return out


def main() -> None:
    label = sys.argv[1]
    live = int(sys.argv[sys.argv.index("--live") + 1]) if "--live" in sys.argv else None
    from PySide6.QtWidgets import QApplication

    app = QApplication([])
    data = {
        "label": label,
        "platform": app.platformName(),
        "registry_TextScaleFactor": registry_factor(),
        "spi": system_fonts(),
        "qt_before_theme": qt_fonts(app),
    }
    if live is not None:
        set_factor(live)
        for _ in range(20):
            app.processEvents()
        data["live_set_to"] = live
        data["registry_after_live"] = registry_factor()
        data["spi_after_live"] = system_fonts()
        data["qt_after_live"] = qt_fonts(app)
    from hds.gui.theme import manager

    theme = manager.ThemeManager() if hasattr(manager, "ThemeManager") else None
    if theme is not None:
        theme.apply(app)
        data["hds_theme"] = {
            role: theme.font(role).pointSizeF()
            for role in ("caption", "small", "base", "section", "title", "display")
        }
    print(json.dumps(data))


if __name__ == "__main__":
    main()
