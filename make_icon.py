"""生成 exe / 托盘用的图标文件（icons/app.ico）。"""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QApplication

from todo_bubbles.icon import paint_mark

app = QApplication([])

os.makedirs("icons", exist_ok=True)
pixmap = QPixmap(256, 256)
pixmap.fill(Qt.transparent)
painter = QPainter(pixmap)
paint_mark(painter, 256.0)
painter.end()

saved = pixmap.save("icons/app.ico", "ICO")
print("icons/app.ico saved:", saved)
