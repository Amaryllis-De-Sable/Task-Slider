"""程序化生成应用 / 托盘图标，不依赖图片文件。"""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap

MARK_INK = QColor("#14181D")
MARK_PAPER = QColor("#FFFFFF")

# “T”字形：上面 3 格，中间竖着 2 格
T_CELLS = ((0, 0), (1, 0), (2, 0), (1, 1), (1, 2))

T_RATIO = 0.70  # T 的宽度占图标边长的比例
PAD_RATIO = 0.14  # 白底在 T 四周的留白，占 T 宽度的比例
GAP_RATIO = 0.22  # 格与格之间的缝占一格的宽度


def paint_t(painter: QPainter, left: float, top: float, step: float, color: QColor) -> None:
    """按格位画 T，五个小方块之间留缝（它们对应桌面上的滑块）。"""
    cell = max(1.0, step * (1.0 - GAP_RATIO))
    offset = (step - cell) / 2.0
    painter.setPen(Qt.NoPen)
    painter.setBrush(color)
    for col, row in T_CELLS:
        painter.drawRect(
            QRectF(left + col * step + offset, top + row * step + offset, cell, cell)
        )


def paint_mark(painter: QPainter, size: float) -> None:
    """白色方块里用五个黑色小方块摆出一个 T。"""
    painter.setRenderHint(QPainter.Antialiasing, False)

    # 先按目标比例定出 T 的格宽，再让白底跟着 T 长出来：这样在各个尺寸下
    # T 都稳定占白底四分之三左右，不会因为取整一会儿大一会儿小。
    step = max(2, round(size * T_RATIO / 3))
    span = step * 3
    left = int((size - span) // 2)

    pad = max(1, round(span * PAD_RATIO))
    pad = min(pad, left)

    painter.fillRect(
        QRectF(left - pad, left - pad, span + pad * 2, span + pad * 2), MARK_PAPER
    )
    paint_t(painter, left, left, step, MARK_INK)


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
