"""可复用的冷峻风控件与文案工具：全部直角，只有发丝线。"""
from __future__ import annotations

import time

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QFontMetrics,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import QPushButton, QSizePolicy, QWidget

from . import theme


_PENCIL_FAMILY: str | None = None


def pencil_family() -> str:
    """系统图标字体（Windows 自带的编辑铅笔字形），只查一次。"""
    global _PENCIL_FAMILY
    if _PENCIL_FAMILY is None:
        families = set(QFontDatabase.families())
        _PENCIL_FAMILY = next(
            (
                name
                for name in ("Segoe Fluent Icons", "Segoe MDL2 Assets")
                if name in families
            ),
            "",
        )
    return _PENCIL_FAMILY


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
    """任务颜色的小方块。"""

    def __init__(self, color: QColor, size: int = 9, parent=None) -> None:
        super().__init__(parent)
        self._color = QColor(color)
        self.setFixedSize(size, size)

    def set_color(self, color: QColor) -> None:
        self._color = QColor(color)
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setPen(Qt.NoPen)
        painter.setBrush(self._color)
        painter.drawRect(self.rect())


class ActionButton(QPushButton):
    """发丝线描边的直角按钮；主按钮用石墨底白字。"""

    def __init__(
        self,
        text: str = "",
        kind: str = "primary",
        parent=None,
        height: int = 40,
        radius: int = 0,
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

    def _paint_pencil(self, painter: QPainter, color: QColor) -> None:
        """优先用系统图标字体里的铅笔，缺失时退回手绘。"""
        family = pencil_family()
        if family:
            font = QFont(family)
            font.setPixelSize(max(12, int(self.height() * 0.60)))
            painter.save()
            painter.setFont(font)
            painter.setPen(color)
            painter.drawText(self.rect(), Qt.AlignCenter, "")
            painter.restore()
            return

        painter.save()
        painter.translate(self.width() / 2, self.height() / 2 - 0.5)
        painter.rotate(45)
        body = QPainterPath()
        body.moveTo(-2.4, -7.9)
        body.lineTo(2.4, -7.9)
        body.lineTo(2.4, 1.5)
        body.lineTo(0.0, 5.4)
        body.lineTo(-2.4, 1.5)
        body.closeSubpath()
        painter.setPen(Qt.NoPen)
        painter.setBrush(color)
        painter.drawPath(body)

        painter.restore()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        hover = self._hover if self.isEnabled() else 0.0
        pressed = self.isDown() and self.isEnabled()

        if not self.isEnabled():
            face = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
            painter.fillRect(face, theme.SUNKEN)
            painter.setPen(QPen(theme.LINE, 1.0))
            painter.drawRect(face)
            painter.setFont(self.font())
            painter.setPen(theme.INK_FAINT)
            painter.drawText(face, Qt.AlignCenter, self.text())
            return

        if self.kind == "primary":
            fill = theme.lerp_color(theme.INK, QColor("#2C3440"), hover)
            fill = theme.shade(fill, -0.10 * (1.0 if pressed else 0.0))
            face = QRectF(0.0, 0.0, self.width(), self.height())
            painter.fillRect(face, fill)
            painter.setFont(self.font())
            painter.setPen(QColor("#F7F8FA"))
            painter.drawText(face, Qt.AlignCenter, self.text())
            return

        if self.kind in ("round", "round-ok", "danger", "pencil"):
            face = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
            if self.kind == "danger":
                painter.fillRect(face, theme.DANGER_SOFT)
                painter.setPen(QPen(theme.DANGER, 1.0))
                text_color = theme.DANGER
            elif self.kind == "round-ok":
                painter.fillRect(face, theme.lerp_color(theme.PAPER, theme.SUNKEN, hover))
                painter.setPen(QPen(theme.lerp_color(theme.LINE, theme.OK, hover), 1.0))
                text_color = theme.lerp_color(theme.INK_SOFT, theme.OK, hover)
            else:
                painter.fillRect(face, theme.lerp_color(theme.PAPER, theme.SUNKEN, hover))
                painter.setPen(
                    QPen(theme.lerp_color(theme.LINE, theme.LINE_STRONG, hover), 1.0)
                )
                text_color = theme.lerp_color(theme.INK_SOFT, theme.INK, hover)
            painter.drawRect(face)
            if self.kind == "pencil":
                self._paint_pencil(painter, text_color)
                return
            painter.setFont(self.font())
            painter.setPen(text_color)
            painter.drawText(face, Qt.AlignCenter, self.text())
            return

        # ghost / sticker：统一的白底发丝线
        face = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        painter.fillRect(face, theme.lerp_color(theme.PAPER, theme.SUNKEN, hover))
        painter.setPen(QPen(theme.lerp_color(theme.LINE, theme.LINE_STRONG, hover), 1.0))
        painter.drawRect(face)
        painter.setFont(self.font())
        painter.setPen(self.tone if self.tone is not None else theme.INK)
        painter.drawText(face, Qt.AlignCenter, self.text())


class TimeRow(QPushButton):
    """整行可点的时间选择：左边小时钟，右边当前计划。"""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFixedHeight(36)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setToolTip("选择提醒时间或重复计划")
        self._hover = False
        self._summary = ""

    def set_summary(self, summary: str) -> None:
        """summary 为空表示还没选时间。"""
        self._summary = summary.strip()
        if self._summary:
            self.setToolTip(f"当前：{self._summary}（点击修改）")
        else:
            self.setToolTip("选择提醒时间或重复计划")
        self.update()

    def enterEvent(self, event) -> None:
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        selected = bool(self._summary)
        if self._hover:
            painter.fillRect(self.rect(), theme.SUNKEN)

        ink = theme.INK if selected else theme.INK_FAINT
        top = (self.height() - 10) / 2
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(theme.INK_FAINT, 1.1))
        painter.drawRect(QRectF(9.0, top, 10.0, 10.0))
        painter.drawLine(
            QPointF(12.0, top + 2.5), QPointF(16.0, top + 2.5)
        )
        painter.drawLine(
            QPointF(12.0, top + 5.0), QPointF(15.0, top + 5.0)
        )

        painter.setFont(theme.label_font(10))
        painter.setPen(theme.INK_FAINT)
        painter.drawText(
            QRectF(26.0, 0.0, 30.0, self.height()),
            Qt.AlignVCenter | Qt.AlignLeft,
            "时间",
        )

        value_font = theme.body_font(11, selected)
        metrics = QFontMetrics(value_font)
        available = max(40.0, self.width() - 88.0)
        label = metrics.elidedText(
            self._summary or "未设置",
            Qt.ElideRight,
            int(available),
        )
        painter.setFont(value_font)
        painter.setPen(ink)
        painter.drawText(
            QRectF(56.0, 0.0, available, self.height()),
            Qt.AlignVCenter | Qt.AlignRight,
            label,
        )

        y = self.height() / 2
        x = self.width() - 12.0
        painter.setPen(QPen(theme.INK_FAINT, 1.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.drawLine(QPointF(x - 3.6, y - 3.0), QPointF(x, y))
        painter.drawLine(QPointF(x, y), QPointF(x - 3.6, y + 3.0))
