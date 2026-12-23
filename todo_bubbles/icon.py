"""程序化生成应用 / 托盘图标，不依赖图片文件。"""
from __future__ import annotations

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap

from . import theme


def jelly_icon() -> QIcon:
    icon = QIcon()
    for size in (16, 20, 24, 32, 48, 64, 128, 256):
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing, True)
        theme.paint_jelly(
            painter,
            QPointF(size / 2, size / 2 + size * 0.015),
            size * 0.37,
            theme.PINK,
            pad=size * 0.11,
        )
        painter.end()
        icon.addPixmap(pixmap)
    return icon
