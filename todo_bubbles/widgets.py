"""可复用的糖果风控件与文案工具。"""
from __future__ import annotations

import time

from PySide6.QtCore import QEasingCurve, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QPushButton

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


class CandyButton(QPushButton):
    """贴纸感的果冻按钮：厚描边 + 硬阴影 + 悬停微抬。"""

    def __init__(
        self,
        text: str = "",
        kind: str = "primary",
        parent=None,
        height: int = 42,
        radius: int = 14,
        font_px: int = 13,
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
        self._anim.setDuration(140)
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
        if not self.isEnabled():
            base = QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 5.0)
            painter.setBrush(QColor("#E9E1D8"))
            painter.setPen(QPen(QColor("#D8CDC2"), 1.6))
            painter.drawRoundedRect(base, self.radius, self.radius)
            painter.setFont(self.font())
            painter.setPen(QColor("#AA9C90"))
            painter.drawText(base, Qt.AlignCenter, self.text())
            return
        hover = self._hover
        pressed = self.isDown()
        radius = self.radius

        if self.kind in ("primary", "mint"):
            color = theme.PINK if self.kind == "primary" else theme.MINT
            face_color = theme.lerp_color(color, theme.shade(color, 0.12), hover)
            text_color = QColor("#FFF9F2") if self.kind == "primary" else QColor("#1C4B42")
            base = QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 5.0)
            offset = -1.0 * hover + 3.0 * (1.0 if pressed else 0.0)
            painter.setPen(Qt.NoPen)
            painter.setBrush(theme.INK)
            painter.drawRoundedRect(base.translated(0, 4), radius, radius)
            face = base.translated(0, offset)
            gradient = QLinearGradient(face.topLeft(), face.bottomLeft())
            gradient.setColorAt(0.0, theme.shade(face_color, 0.16))
            gradient.setColorAt(0.6, face_color)
            gradient.setColorAt(1.0, theme.shade(face_color, -0.06))
            painter.setBrush(gradient)
            painter.setPen(QPen(theme.INK, 2))
            painter.drawRoundedRect(face, radius, radius)
            painter.setPen(QPen(QColor(255, 255, 255, 90), 1.4))
            painter.drawArc(
                face.adjusted(3, 3, -3, -3),
                30 * 16,
                120 * 16,
            )
            painter.setFont(self.font())
            painter.setPen(text_color)
            painter.drawText(face, Qt.AlignCenter, self.text())
            return

        if self.kind == "sticker":
            accent = self.tone if self.tone is not None else theme.INK_SOFT
            base = QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 5.0)
            offset = -1.0 * hover + 3.0 * (1.0 if pressed else 0.0)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(59, 34, 48, 30))
            painter.drawRoundedRect(base.translated(0, 3), radius, radius)
            face = base.translated(0, offset)
            painter.setBrush(
                theme.lerp_color(theme.CARD, accent, 0.14 + 0.10 * hover)
            )
            painter.setPen(QPen(theme.lerp_color(accent, theme.INK, 0.34), 2.0))
            painter.drawRoundedRect(face, radius, radius)
            painter.setFont(self.font())
            painter.setPen(theme.lerp_color(accent, theme.INK, 0.55))
            painter.drawText(face, Qt.AlignCenter, self.text())
            return

        if self.kind in ("round", "round-ok", "danger"):
            side = min(self.width(), self.height())
            face = QRectF(1.0, 1.0, side - 2.0, side - 3.0).translated(
                (self.width() - side) / 2, 0
            )
            face = face.translated(0, -1.0 * hover)
            if self.kind == "round-ok":
                face_color = theme.lerp_color(theme.CARD, QColor("#DDF8F0"), hover)
                edge = theme.lerp_color(theme.CARD_EDGE, theme.MINT, hover)
                text_color = theme.lerp_color(theme.INK_SOFT, theme.MINT_DEEP, hover)
            elif self.kind == "danger":
                face_color = QColor("#FFE6EB")
                edge = theme.PINK
                text_color = theme.PINK_DEEP
            else:
                face_color = theme.lerp_color(theme.CARD, QColor("#FFEFDA"), hover)
                edge = theme.lerp_color(theme.CARD_EDGE, theme.INK_SOFT, hover * 0.7)
                text_color = theme.lerp_color(theme.INK_SOFT, theme.INK, hover)
            painter.setBrush(face_color)
            painter.setPen(QPen(edge, 1.6))
            painter.drawEllipse(face)
            painter.setFont(self.font())
            painter.setPen(text_color)
            painter.drawText(face, Qt.AlignCenter, self.text())
            return

        if self.kind == "ghost-danger":
            base = QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 4.0)
            face = base.translated(0, -1.0 * hover)
            face_color = theme.lerp_color(QColor("#FFF1F4"), QColor("#FFE1E9"), hover)
            edge = theme.lerp_color(QColor("#F0C6D1"), theme.PINK, 0.3 + 0.7 * hover)
            painter.setBrush(face_color)
            painter.setPen(QPen(edge, 1.6))
            painter.drawRoundedRect(face, radius, radius)
            painter.setFont(self.font())
            painter.setPen(theme.PINK_DEEP)
            painter.drawText(face, Qt.AlignCenter, self.text())
            return

        # ghost
        base = QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 4.0)
        face = base.translated(0, -1.0 * hover)
        face_color = theme.lerp_color(theme.CARD, QColor("#FFEEDA"), hover)
        edge = theme.lerp_color(theme.CARD_EDGE, theme.INK_SOFT, hover * 0.65)
        painter.setBrush(face_color)
        painter.setPen(QPen(edge, 1.6))
        painter.drawRoundedRect(face, radius, radius)
        painter.setFont(self.font())
        painter.setPen(theme.INK)
        painter.drawText(face, Qt.AlignCenter, self.text())
