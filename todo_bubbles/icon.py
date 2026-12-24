"""程序化生成应用 / 托盘图标，不依赖图片文件。"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap

MARK_INK = QColor("#14181D")
MARK_PAPER = QColor("#FFFFFF")

# “T”字形：上面 3 格，中间竖着 2 格
T_CELLS = ((0, 0), (1, 0), (2, 0), (1, 1), (1, 2))


def paint_t(painter: QPainter, left: float, top: float, cell: float, color: QColor) -> None:
    painter.setPen(Qt.NoPen)
    painter.setBrush(color)
    for col, row in T_CELLS:
        painter.drawRect(
            QRectF(left + col * cell, top + row * cell, cell, cell)
        )


def paint_mark(painter: QPainter, size: float) -> None:
    """白色方块里用五个黑色小方块摆出一个 T。"""
    painter.setRenderHint(QPainter.Antialiasing, False)
    margin = size * 0.04
    side = size - margin * 2.0
    painter.fillRect(QRectF(margin, margin, side, side), MARK_PAPER)

    cell = side / 4.0
    left = size / 2.0 - cell * 1.5
    top = size / 2.0 - cell * 1.5
    paint_t(painter, left, top, cell, MARK_INK)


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
