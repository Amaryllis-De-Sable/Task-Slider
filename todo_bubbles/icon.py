"""程序化生成应用 / 托盘图标，不依赖图片文件。"""
from __future__ import annotations

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap

MARK_INK = QColor("#14181D")
MARK_PAPER = QColor("#F7F8FA")


def paint_mark(painter: QPainter, size: float) -> None:
    """一枚靶心式的圆环标识，深浅任务栏上都能看清。"""
    painter.setRenderHint(QPainter.Antialiasing, True)
    center = QPointF(size / 2, size / 2)
    radius = size * 0.38

    painter.setPen(Qt.NoPen)
    painter.setBrush(MARK_PAPER)
    painter.drawEllipse(center, radius, radius)

    painter.setBrush(Qt.NoBrush)
    painter.setPen(QPen(MARK_INK, max(1.3, size * 0.07)))
    painter.drawEllipse(center, radius - size * 0.035, radius - size * 0.035)

    painter.setPen(Qt.NoPen)
    painter.setBrush(MARK_INK)
    painter.drawEllipse(center, radius * 0.30, radius * 0.30)


def app_icon() -> QIcon:
    icon = QIcon()
    for size in (16, 20, 24, 32, 48, 64, 128, 256):
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        paint_mark(painter, float(size))
        painter.end()
        icon.addPixmap(pixmap)
    return icon
