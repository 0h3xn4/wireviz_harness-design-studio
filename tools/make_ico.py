# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Write src/hds/gui/resources/harness-design-studio.ico from the logo SVG next to it.

The Windows Start menu entry and the setup use this file. Run this tool again when the logo
changes: `python tools/make_ico.py` (it needs PySide6). The .ico holds one PNG image per size."""

from __future__ import annotations

import struct
import sys
from pathlib import Path

RES = Path(__file__).resolve().parents[1] / "src" / "hds" / "gui" / "resources"
SVG, ICO = RES / "harness-design-studio.svg", RES / "harness-design-studio.ico"
SIZES = (16, 24, 32, 48, 64, 128, 256)


def ico(images: list[tuple[int, bytes]]) -> bytes:
    """An .ico file of PNG images, as (size, png bytes)."""
    head = struct.pack("<HHH", 0, 1, len(images))
    offset = len(head) + 16 * len(images)
    entries, data = b"", b""
    for size, png in images:
        side = 0 if size >= 256 else size  # 0 means 256
        entries += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(png), offset + len(data))
        data += png
    return head + entries + data


def main() -> int:
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
    from PySide6.QtGui import QGuiApplication, QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    _app = QGuiApplication(sys.argv[:1])
    renderer = QSvgRenderer(str(SVG))
    images = []
    for size in SIZES:
        image = QImage(size, size, QImage.Format.Format_ARGB32)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        renderer.render(painter)
        painter.end()
        raw = QByteArray()
        buf = QBuffer(raw)
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(buf, b"PNG")
        images.append((size, bytes(raw.data())))
    ICO.write_bytes(ico(images))
    print(f"wrote {ICO} ({ICO.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
