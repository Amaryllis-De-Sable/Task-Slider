"""可复用的冷峻风控件与文案工具。"""
from __future__ import annotations

import time

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QPushButton, QWidget

from . import theme


def relative_time(timestamp: float) -> str:
    delta = max(0.0, time.time() - timestamp)
    if delta < 60:
        return "刚刚"
    if delta < 3600:
        return f"{int(delta // 60)} 分钟前"
    if delta < 86400:
        return f"{int(delta // 3600)} 小时前"
    return f"{int(delta // 86400)} 天前"


class ColorDot(QWidget):
    """任务颜色的小圆点。"""

    def __init__(self, color: QColor, size: int = 10, parent=None) -> None:
        super().__init__(parent)
        self._color = QColor(color)
        self.setFixedSize(size, size)

    def set_color(self, color: QColor) -> None:
        self._color = QColor(color)
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(Qt.NoPen)
        painter.setBrush(self._color)
        painter.drawEllipse(
            QPointF(self.width() / 2, self.height() / 2),
            self.width() / 2 - 0.5,
            self.height() / 2 - 0.5,
        )


class ActionButton(QPushButton):
    """发丝线描边的扁平按钮；主按钮用石墨底白字。"""

    def __init__(
        self,
        text: str = "",
        kind: str = "primary",
        parent=None,
        height: int = 40,
        radius: int = 6,
        font_px: int = 12,
        tone: QColor | None = None,
    ) -> None:
        super().__init__(text, parent)
        self.kind = kind
        self.tone = QColor(tone) if tone is not None else None
        self.radius = radius
        self._hover = 0.0
        self.setFixedHeight(height)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setFont(theme.body_font(font_px, True))
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(120)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)

    def _on_anim(self, value) -> None:
        self._hover = float(value)
        self.update()

    def _animate_to(self, target: float) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(target)
        self._anim.start()

    def enterEvent(self, event) -> None:
        if self.isEnabled():
            self._animate_to(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._animate_to(0.0)
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        super().mousePressEvent(event)
        self.update()

    def mouseReleaseEvent(self, event) -> None:
        super().mouseReleaseEvent(event)
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        hover = self._hover if self.isEnabled() else 0.0
        pressed = self.isDown() and self.isEnabled()

        if not self.isEnabled():
            face = QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 2.0)
            painter.setBrush(theme.SUNKEN)
            painter.setPen(QPen(theme.LINE, 1.0))
            painter.drawRoundedRect(face, self.radius, self.radius)
            painter.setFont(self.font())
            painter.setPen(theme.INK_FAINT)
            painter.drawText(face, Qt.AlignCenter, self.text())
            return

        if self.kind == "primary":
            fill = theme.lerp_color(theme.INK, QColor("#2C3440"), hover)
            fill = theme.shade(fill, -0.10 * (1.0 if pressed else 0.0))
            face = QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 2.0)
            painter.setBrush(fill)
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(face, self.radius, self.radius)
            painter.setFont(self.font())
            painter.setPen(QColor("#F7F8FA"))
            painter.drawText(face, Qt.AlignCenter, self.text())
            return

        if self.kind in ("round", "round-ok", "danger"):
            side = min(self.width(), self.height())
            face = QRectF(1.0, 1.0, side - 2.0, side - 2.0).translated(
                (self.width() - side) / 2, 0
            )
            if self.kind == "danger":
                painter.setBrush(theme.DANGER_SOFT)
                painter.setPen(QPen(theme.DANGER, 1.0))
                text_color = theme.DANGER
            elif self.kind == "round-ok":
                painter.setBrush(theme.lerp_color(theme.PAPER, theme.SUNKEN, hover))
                painter.setPen(QPen(theme.lerp_color(theme.LINE, theme.OK, hover), 1.0))
                text_color = theme.lerp_color(theme.INK_SOFT, theme.OK, hover)
            else:
                painter.setBrush(theme.lerp_color(theme.PAPER, theme.SUNKEN, hover))
                painter.setPen(
                    QPen(theme.lerp_color(theme.LINE, theme.LINE_STRONG, hover), 1.0)
                )
                text_color = theme.lerp_color(theme.INK_SOFT, theme.INK, hover)
            painter.drawEllipse(face)
            painter.setFont(self.font())
            painter.setPen(text_color)
            painter.drawText(face, Qt.AlignCenter, self.text())
            return

        # ghost / sticker：统一的白底发丝线
        face = QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 2.0)
        painter.setBrush(theme.lerp_color(theme.PAPER, theme.SUNKEN, hover))
        painter.setPen(
            QPen(theme.lerp_color(theme.LINE, theme.LINE_STRONG, hover), 1.0)
        )
        painter.drawRoundedRect(face, self.radius, self.radius)
        painter.setFont(self.font())
        painter.setPen(self.tone if self.tone is not None else theme.INK)
        painter.drawText(face, Qt.AlignCenter, self.text())
