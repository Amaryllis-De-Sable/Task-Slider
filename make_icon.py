"""生成 exe / 托盘 / 快捷方式用的图标文件（icons/app.ico）。

Windows 只有在 .ico 里包含原生小尺寸时，任务栏和快捷方式才不会把 256px
硬缩下去；硬缩会让五个小方块的缝隙糊掉、T 看着变小。所以这里手工写一个
多尺寸 ICO（Vista 起支持 PNG 压缩的条目）。
"""
from __future__ import annotations

import os
import struct

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QBuffer, QByteArray, Qt
from PySide6.QtGui import QImage, QPainter, QPixmap
from PySide6.QtWidgets import QApplication

from todo_bubbles.icon import paint_mark

SIZES = (16, 20, 24, 32, 48, 64, 128, 256)


def render(size: int) -> bytes:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    paint_mark(painter, float(size))
    painter.end()

    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QBuffer.WriteOnly)
    pixmap.toImage().convertToFormat(QImage.Format_ARGB32).save(buffer, "PNG")
    buffer.close()
    return bytes(data)


def build_ico(images: dict[int, bytes]) -> bytes:
    count = len(images)
    header = struct.pack("<HHH", 0, 1, count)
    offset = 6 + 16 * count

    entries = bytearray()
    payload = bytearray()
    for size in sorted(images):
        blob = images[size]
        entries += struct.pack(
            "<BBBBHHII",
            0 if size >= 256 else size,
            0 if size >= 256 else size,
            0,
            0,
            1,
            32,
            len(blob),
            offset,
        )
        payload += blob
        offset += len(blob)
    return bytes(header) + bytes(entries) + bytes(payload)


app = QApplication([])

os.makedirs("icons", exist_ok=True)
blobs = {size: render(size) for size in SIZES}
with open("icons/app.ico", "wb") as handle:
    handle.write(build_ico(blobs))
print("icons/app.ico saved:", os.path.getsize("icons/app.ico"), "bytes", SIZES)
