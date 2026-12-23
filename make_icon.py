"""生成 exe / 托盘用的图标文件（icons/app.ico）。"""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QApplication

from todo_bubbles import theme

app = QApplication([])
theme.init_fonts()

os.makedirs("icons", exist_ok=True)
pixmap = QPixmap(256, 256)
pixmap.fill(Qt.transparent)
painter = QPainter(pixmap)
painter.setRenderHint(QPainter.Antialiasing, True)
theme.paint_jelly(painter, QPointF(128, 128), 92, theme.PINK, pad=30)
painter.end()

saved = pixmap.save("icons/app.ico", "ICO")
print("icons/app.ico saved:", saved)
