"""主界面：糖果工坊风格的标准桌面窗口。

- 使用系统原生标题栏，可最小化 / 最大化 / 拖拽缩放；
- 左侧是添加任务与闹钟计划，右侧是持续更新的任务板；
- 已完成任务默认折叠，避免越积越多占满版面。
"""
from __future__ import annotations

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QPointF,
    QRectF,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFontMetrics,
    QPainter,
    QPalette,
    QPen,
)
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from . import theme
from .models import Rule, Task, TaskStore
from .schedule_dialog import RepeatSpec, ScheduleDialog
from .widgets import CandyButton, relative_time

SIDEBAR_WIDTH = 336

SCROLL_QSS = """
QScrollArea { background: transparent; border: none; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 2px 0; }
QScrollBar::handle:vertical {
    background: #E5C5AC; border-radius: 4px; min-height: 32px;
}
QScrollBar::handle:vertical:hover { background: #D3AB8A; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: transparent;
}
"""


class JellyLogo(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFixedSize(56, 48)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        theme.paint_jelly(painter, QPointF(21, 28), 13.0, theme.PINK, pad=6)
        theme.paint_jelly(painter, QPointF(42, 14), 7.5, theme.MINT, pad=4)
        theme.paint_jelly(painter, QPointF(45, 33), 5.5, theme.LEMON, pad=3)


class TimeRow(QPushButton):
    """输入卡片里的第二行：整行可点的时间选择。"""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFixedHeight(38)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setToolTip("选择提醒时间或重复计划")
        self._hover = False
        self._summary = ""

    def set_plan(self, plan: RepeatSpec | None) -> None:
        self._summary = plan.summary() if plan is not None else ""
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
        painter.setRenderHint(QPainter.Antialiasing, True)
        selected = bool(self._summary)
        rect = QRectF(0.8, 0.8, self.width() - 1.6, self.height() - 1.6)

        face_color = theme.PINK_SOFT if selected else theme.CARD
        if self._hover:
            face_color = theme.lerp_color(face_color, QColor("#FFEEDA"), 0.65)
        edge = theme.PINK if (selected or self._hover) else theme.CARD_EDGE
        pen = QPen(edge, 1.4)
        if not selected and not self._hover:
            pen.setStyle(Qt.DashLine)
            pen.setDashPattern([3.0, 2.0])
        painter.setBrush(face_color)
        painter.setPen(pen)
        painter.drawRoundedRect(rect, 11, 11)

        ink = theme.PINK_DEEP if selected else theme.INK_SOFT
        center = QPointF(17.0, rect.center().y())
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(ink, 1.6))
        painter.drawEllipse(center, 6.0, 6.0)
        painter.setPen(QPen(ink, 1.6, Qt.SolidLine, Qt.RoundCap))
        painter.drawLine(center, QPointF(center.x(), center.y() - 3.2))
        painter.drawLine(center, QPointF(center.x() + 2.4, center.y() + 1.1))

        painter.setFont(theme.body_font(10, True))
        painter.setPen(theme.INK_SOFT)
        painter.drawText(
            QRectF(29.0, 0.0, 34.0, self.height()),
            Qt.AlignVCenter | Qt.AlignLeft,
            "时间",
        )

        value_font = theme.body_font(11, selected)
        metrics = QFontMetrics(value_font)
        available = max(40.0, self.width() - 60.0 - 28.0)
        label = metrics.elidedText(
            self._summary or "选择时间",
            Qt.ElideRight,
            int(available),
        )
        painter.setFont(value_font)
        painter.setPen(ink)
        painter.drawText(
            QRectF(60.0, 0.0, available, self.height()),
            Qt.AlignVCenter | Qt.AlignRight,
            label,
        )

        y = self.height() / 2
        x = self.width() - 15.0
        painter.setPen(
            QPen(theme.INK_SOFT, 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        )
        painter.drawLine(QPointF(x - 4.0, y - 3.4), QPointF(x, y))
        painter.drawLine(QPointF(x, y), QPointF(x - 4.0, y + 3.4))


class InputBar(QWidget):
    submitted = Signal(str)
    scheduleRequested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFixedHeight(148)
        self._focused = False
        self._plan: RepeatSpec | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(6)

        self.edit = QLineEdit()
        self.edit.setFrame(False)
        self.edit.setFixedHeight(36)
        self.edit.setFont(theme.body_font(13))
        self.edit.setPlaceholderText("写下一件想完成的小事…")
        self.edit.setToolTip("先写下任务名称")
        self.edit.setStyleSheet(
            f"""
            QLineEdit {{
                background: transparent;
                border: none;
                color: {theme.INK.name()};
                selection-background-color: {theme.PINK_SOFT.name()};
                selection-color: {theme.INK.name()};
            }}
            """
        )
        palette = self.edit.palette()
        palette.setColor(QPalette.ColorRole.PlaceholderText, QColor("#B49A90"))
        self.edit.setPalette(palette)
        self.edit.installEventFilter(self)

        self.time = TimeRow()
        self.time.clicked.connect(self.scheduleRequested)

        self.button = CandyButton("＋ 放上桌面", "primary", height=42, radius=13)
        self.button.clicked.connect(self._on_action)

        self.edit.returnPressed.connect(self._on_action)
        self.edit.textChanged.connect(self._update_state)

        layout.addWidget(self.edit)
        layout.addWidget(self.time)
        layout.addWidget(self.button)
        self._update_state()

    @property
    def plan(self) -> RepeatSpec | None:
        return self._plan

    def set_plan(self, plan: RepeatSpec | None) -> None:
        self._plan = plan
        self.time.set_plan(plan)
        self._update_state()
        self.edit.setFocus()

    def eventFilter(self, watched, event) -> bool:
        if watched is self.edit:
            if event.type() == QEvent.FocusIn:
                self._focused = True
                self.update()
            elif event.type() == QEvent.FocusOut:
                self._focused = False
                self.update()
        return super().eventFilter(watched, event)

    def _on_action(self) -> None:
        text = self.edit.text().strip()
        if not text:
            self.edit.setFocus()
            return
        self.submitted.emit(text)

    def _update_state(self, *args) -> None:
        text = self.edit.text().strip()
        ready = bool(text) and self._plan is not None
        self.button.setEnabled(ready)
        self.button.setCursor(Qt.PointingHandCursor if ready else Qt.ArrowCursor)
        self.button.setToolTip(
            "添加到桌面" if ready else "任务名称和时间都填好后才能放上桌面"
        )
        self.button.update()

    def clear_input(self) -> None:
        self.edit.clear()
        self._plan = None
        self.time.set_plan(None)
        self._update_state()

    def focus_input(self) -> None:
        self.edit.setFocus()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(0.8, 0.8, self.width() - 1.6, self.height() - 1.6)
        painter.setBrush(theme.CARD_INNER)
        edge = theme.PINK if self._focused else theme.CARD_EDGE
        painter.setPen(QPen(edge, 2.0 if self._focused else 1.6))
        painter.drawRoundedRect(rect, 18, 18)

        painter.setPen(QPen(QColor("#E9D9C8"), 1.0))
        y = 49.0
        painter.drawLine(QPointF(16.0, y), QPointF(self.width() - 16.0, y))


class TaskRow(QWidget):
    def __init__(self, task: Task, store: TaskStore, completed: bool = False, parent=None) -> None:
        super().__init__(parent)
        self.task = task
        self.store = store
        self.completed = completed or task.completed_at > 0
        self.setFixedHeight(66)
        self._hover = 0.0
        self._del_armed = False
        self._title_font = theme.body_font(13, True)
        if self.completed:
            self._title_font.setStrikeOut(True)
        self._time_font = theme.body_font(10)

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._on_hover_anim)

        self._check = CandyButton("✓", "round-ok", height=30, radius=15, font_px=14)
        self._check.setFixedWidth(30)
        self._check.setToolTip("完成它，小球会砰地消失")
        self._check.clicked.connect(lambda: self.store.complete(self.task.id))
        self._check.setParent(self)

        self._del = CandyButton("×", "round", height=30, radius=15, font_px=14)
        self._del.setFixedWidth(30)
        self._del.setToolTip("删除这条待办")
        self._del.clicked.connect(self._on_delete_clicked)
        self._del.setParent(self)

        self._arm_timer = QTimer(self)
        self._arm_timer.setSingleShot(True)
        self._arm_timer.timeout.connect(self._disarm_delete)

        if self.completed:
            self._check.hide()
            self._del.hide()

    def _on_hover_anim(self, value) -> None:
        self._hover = float(value)
        self.update()

    def enterEvent(self, event) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(1.0)
        self._anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(0.0)
        self._anim.start()
        super().leaveEvent(event)

    def _on_delete_clicked(self) -> None:
        if not self._del_armed:
            self._del_armed = True
            self._del.kind = "danger"
            self._del.setText("!")
            self._del.setToolTip("再点一次即可删除")
            self._del.update()
            self._arm_timer.start(2600)
            return
        self.store.delete(self.task.id)

    def _disarm_delete(self) -> None:
        self._del_armed = False
        self._del.kind = "round"
        self._del.setText("×")
        self._del.setToolTip("删除这条待办")
        self._del.update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self.completed:
            return
        top = (self.height() - 30) // 2
        self._check.move(self.width() - 76, top)
        self._del.move(self.width() - 40, top)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(0.8, 0.8, self.width() - 1.6, self.height() - 1.6)
        face = theme.lerp_color(theme.CARD_INNER, QColor("#FFF1DC"), self._hover)
        edge = theme.lerp_color(theme.CARD_EDGE, QColor("#E0B78D"), self._hover)
        painter.setBrush(face)
        painter.setPen(QPen(edge, 1.6))
        painter.drawRoundedRect(rect, 18, 18)

        dot_color = QColor(self.task.color)
        if self.completed:
            dot_color = theme.lerp_color(dot_color, theme.CREAM, 0.45)
        theme.paint_jelly(
            painter,
            QPointF(33, self.height() / 2),
            12.0,
            dot_color,
            pad=7,
        )

        text_width = max(40, self.width() - 62 - (58 if self.completed else 96))
        metrics = QFontMetrics(self._title_font)
        title = metrics.elidedText(self.task.text, Qt.ElideRight, text_width)
        painter.setFont(self._title_font)
        painter.setPen(theme.INK_SOFT if self.completed else theme.INK)
        painter.drawText(QPointF(62, 29), title)

        meta = (
            f"已完成 · {relative_time(self.task.completed_at)}"
            if self.completed
            else f"{relative_time(self.task.created_at)} · 还在桌面上蹦着"
        )
        painter.setFont(self._time_font)
        painter.setPen(theme.INK_SOFT)
        painter.drawText(QPointF(62, 48), meta)

        if self.completed:
            center = QPointF(self.width() - 33, self.height() / 2)
            painter.setPen(Qt.NoPen)
            painter.setBrush(theme.MINT)
            painter.drawEllipse(center, 12.5, 12.5)
            painter.setPen(QPen(QColor("#FFFFFF"), 2.2, Qt.SolidLine, Qt.RoundCap))
            painter.drawLine(center + QPointF(-4.6, 0.2), center + QPointF(-1.2, 3.6))
            painter.drawLine(center + QPointF(-1.2, 3.6), center + QPointF(4.8, -4.2))


class RuleRow(QWidget):
    """一条闹钟计划：显示重复规则和下次出现时间。"""

    def __init__(self, rule: Rule, store: TaskStore, parent=None) -> None:
        super().__init__(parent)
        self.rule = rule
        self.store = store
        self.setFixedHeight(64)
        self._hover = 0.0
        self._del_armed = False
        self._title_font = theme.body_font(13, True)
        self._time_font = theme.body_font(10)

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._on_hover_anim)

        self._del = CandyButton("×", "round", height=30, radius=15, font_px=14)
        self._del.setFixedWidth(30)
        self._del.setToolTip("删除这个闹钟计划")
        self._del.clicked.connect(self._on_delete_clicked)
        self._del.setParent(self)

        self._arm_timer = QTimer(self)
        self._arm_timer.setSingleShot(True)
        self._arm_timer.timeout.connect(self._disarm_delete)

    def _on_hover_anim(self, value) -> None:
        self._hover = float(value)
        self.update()

    def enterEvent(self, event) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(1.0)
        self._anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(0.0)
        self._anim.start()
        super().leaveEvent(event)

    def _on_delete_clicked(self) -> None:
        if not self._del_armed:
            self._del_armed = True
            self._del.kind = "danger"
            self._del.setText("!")
            self._del.setToolTip("再点一次即可删除计划")
            self._del.update()
            self._arm_timer.start(2600)
            return
        self.store.delete_rule(self.rule.id)

    def _disarm_delete(self) -> None:
        self._del_armed = False
        self._del.kind = "round"
        self._del.setText("×")
        self._del.setToolTip("删除这个闹钟计划")
        self._del.update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._del.move(self.width() - 40, (self.height() - 30) // 2)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(0.8, 0.8, self.width() - 1.6, self.height() - 1.6)
        face = theme.lerp_color(theme.CARD_INNER, QColor("#FFF1DC"), self._hover)
        edge = theme.lerp_color(theme.CARD_EDGE, QColor("#E0B78D"), self._hover)
        painter.setBrush(face)
        painter.setPen(QPen(edge, 1.6))
        painter.drawRoundedRect(rect, 18, 18)

        color = QColor(self.rule.color)
        center = QPointF(33, self.height() / 2)
        painter.setBrush(theme.with_alpha(color, 70))
        painter.setPen(QPen(theme.shade(color, -0.12), 2.0))
        painter.drawEllipse(center, 14.0, 14.0)
        painter.setPen(QPen(theme.shade(color, -0.3), 2.0, Qt.SolidLine, Qt.RoundCap))
        painter.drawLine(center, QPointF(center.x(), center.y() - 7.5))
        painter.drawLine(center, QPointF(center.x() + 5.0, center.y() + 2.0))

        text_width = max(60, self.width() - 60 - 52)
        metrics = QFontMetrics(self._title_font)
        title = metrics.elidedText(self.rule.text, Qt.ElideRight, text_width)
        painter.setFont(self._title_font)
        painter.setPen(theme.INK)
        painter.drawText(QPointF(58, 28), title)

        subtitle = f"{self.rule.summary()} · 下次 {self.rule.next_text()}"
        metrics_time = QFontMetrics(self._time_font)
        subtitle = metrics_time.elidedText(subtitle, Qt.ElideRight, text_width)
        painter.setFont(self._time_font)
        painter.setPen(theme.INK_SOFT)
        painter.drawText(QPointF(58, 47), subtitle)


class EmptyState(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(300)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        width = self.width()
        cx = width / 2
        cy = max(150.0, self.height() / 2 - 36)

        theme.paint_jelly(painter, QPointF(cx, cy - 40), 42.0, theme.MINT, pad=16)

        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(theme.INK, 2.2, Qt.SolidLine, Qt.RoundCap))
        painter.drawArc(QRectF(cx - 25, cy - 48, 18, 13), 200 * 16, 140 * 16)
        painter.drawArc(QRectF(cx + 7, cy - 48, 18, 13), 200 * 16, 140 * 16)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 124, 156, 90))
        painter.drawEllipse(QPointF(cx - 27, cy - 30), 4.6, 3.4)
        painter.drawEllipse(QPointF(cx + 27, cy - 30), 4.6, 3.4)

        painter.setFont(theme.display_font(13))
        painter.setPen(QColor(138, 108, 116, 160))
        painter.drawText(QPointF(cx + 50, cy - 74), "z")
        painter.setFont(theme.display_font(10))
        painter.setPen(QColor(138, 108, 116, 120))
        painter.drawText(QPointF(cx + 62, cy - 88), "z")

        painter.setFont(theme.display_font(19))
        painter.setPen(theme.INK)
        painter.drawText(
            QRectF(0, cy + 26, width, 30),
            Qt.AlignHCenter | Qt.AlignVCenter,
            "桌面还空空的",
        )
        painter.setFont(theme.body_font(12))
        painter.setPen(theme.INK_SOFT)
        painter.drawText(
            QRectF(0, cy + 58, width, 26),
            Qt.AlignHCenter | Qt.AlignVCenter,
            "写一件小事，让它蹦到你面前",
        )


class MainPanel(QWidget):
    hiddenToTray = Signal()

    def __init__(self, store: TaskStore, parent=None) -> None:
        super().__init__(parent)
        self.store = store
        self._allow_close = False
        self._completed_open = False

        self.setWindowTitle("Task Slider")
        self.setMinimumSize(900, 600)
        self.resize(1140, 740)
        self.setObjectName("panelRoot")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(
            f"""
            QWidget#panelRoot {{ background: {theme.CREAM.name()}; }}
            QFrame#sideCard {{
                background: {theme.CARD.name()};
                border: 1px solid {theme.CARD_EDGE.name()};
                border-radius: 18px;
            }}
            """
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(26, 20, 26, 20)
        root.setSpacing(16)

        root.addLayout(self._build_header())

        body = QHBoxLayout()
        body.setSpacing(20)
        body.addWidget(self._build_sidebar(), 0)
        body.addWidget(self._build_board(), 1)
        root.addLayout(body, 1)

        self.store.changed.connect(self._refresh)
        self.store.rulesChanged.connect(self._refresh)
        self._refresh()

    # ---------- 布局 ----------

    def _pill(self, text: str, bg: QColor, fg: QColor) -> QLabel:
        label = QLabel(text)
        label.setFont(theme.body_font(11, True))
        label.setAlignment(Qt.AlignCenter)
        label.setFixedHeight(26)
        label.setStyleSheet(
            f"background: {bg.name()}; color: {fg.name()};"
            "border-radius: 13px; padding: 0 12px;"
        )
        return label

    def _section_title(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setFont(theme.display_font(15))
        label.setStyleSheet(f"color: {theme.INK.name()};")
        return label

    def _build_header(self) -> QHBoxLayout:
        header = QHBoxLayout()
        header.setSpacing(14)
        header.addWidget(JellyLogo(), 0, Qt.AlignVCenter)

        titles = QVBoxLayout()
        titles.setSpacing(0)
        title = QLabel("Task Slider")
        title.setFont(theme.display_font(24))
        title.setStyleSheet(f"color: {theme.INK.name()};")
        subtitle = QLabel("放一颗糖在桌面上，做完它才会消失")
        subtitle.setFont(theme.body_font(11))
        subtitle.setStyleSheet(f"color: {theme.INK_SOFT.name()};")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        header.addLayout(titles)

        header.addStretch(1)

        self._count_chip = self._pill("0 项进行中", theme.PINK_SOFT, theme.PINK_DEEP)
        header.addWidget(self._count_chip, 0, Qt.AlignVCenter)

        hint = QLabel("关闭窗口后仍在托盘运行")
        hint.setFont(theme.body_font(10))
        hint.setStyleSheet(f"color: {theme.INK_SOFT.name()};")
        header.addWidget(hint, 0, Qt.AlignVCenter)
        return header

    def _build_sidebar(self) -> QWidget:
        card = QFrame()
        card.setObjectName("sideCard")
        card.setFixedWidth(SIDEBAR_WIDTH)

        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        layout.addWidget(self._section_title("添加任务"))

        self.input_bar = InputBar()
        self.input_bar.submitted.connect(self._on_submit)
        self.input_bar.scheduleRequested.connect(self._open_schedule)
        layout.addWidget(self.input_bar)

        rule_head = QHBoxLayout()
        rule_head.setSpacing(8)
        rule_head.addWidget(self._section_title("闹钟计划"))
        self._rule_chip = self._pill("0 个", theme.MINT, QColor("#1C4B42"))
        rule_head.addWidget(self._rule_chip)
        rule_head.addStretch(1)
        layout.addLayout(rule_head)

        self._rule_scroll = QScrollArea()
        self._rule_scroll.setFrameShape(QFrame.NoFrame)
        self._rule_scroll.setWidgetResizable(True)
        self._rule_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._rule_scroll.viewport().setAutoFillBackground(False)
        self._rule_scroll.setStyleSheet(SCROLL_QSS)

        rule_content = QWidget()
        self._rule_layout = QVBoxLayout(rule_content)
        self._rule_layout.setContentsMargins(0, 0, 4, 0)
        self._rule_layout.setSpacing(8)
        self._rule_scroll.setWidget(rule_content)
        layout.addWidget(self._rule_scroll, 1)

        self._rule_empty = QLabel("还没有闹钟计划，选好时间后可以设成每天或每周重复。")
        self._rule_empty.setWordWrap(True)
        self._rule_empty.setFont(theme.body_font(10))
        self._rule_empty.setStyleSheet(
            f"color: {theme.INK_SOFT.name()}; padding: 2px 2px 8px 2px;"
        )
        layout.addWidget(self._rule_empty)

        return card

    def _build_board(self) -> QWidget:
        board = QWidget()
        layout = QVBoxLayout(board)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(self._section_title("进行中"))
        self._active_chip = self._pill("0 项", theme.TANGERINE, QColor("#6B3B00"))
        head.addWidget(self._active_chip)
        head.addStretch(1)
        hint = QLabel("点击小球即可完成")
        hint.setFont(theme.body_font(10))
        hint.setStyleSheet(f"color: {theme.INK_SOFT.name()};")
        head.addWidget(hint)
        layout.addLayout(head)

        self.scroll = QScrollArea()
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.viewport().setAutoFillBackground(False)
        self.scroll.setStyleSheet(SCROLL_QSS)

        content = QWidget()
        self._board_layout = QVBoxLayout(content)
        self._board_layout.setContentsMargins(0, 2, 6, 2)
        self._board_layout.setSpacing(10)
        self.scroll.setWidget(content)
        layout.addWidget(self.scroll, 1)

        return board

    # ---------- 已完成的折叠区 ----------

    def _build_completed_header(self) -> QPushButton:
        button = QPushButton()
        button.setCursor(Qt.PointingHandCursor)
        button.setFocusPolicy(Qt.NoFocus)
        button.setStyleSheet(
            f"""
            QPushButton {{
                text-align: left;
                border: none;
                background: transparent;
                color: {theme.INK_SOFT.name()};
                font-family: "Microsoft YaHei UI";
                font-size: 12px;
                font-weight: 600;
                padding: 10px 2px 6px 2px;
            }}
            QPushButton:hover {{ color: {theme.INK.name()}; }}
            """
        )
        button.clicked.connect(self._toggle_completed)
        return button

    def _toggle_completed(self) -> None:
        self._completed_open = not self._completed_open
        self._completed_box.setVisible(self._completed_open)
        self._sync_completed_header()

    def _sync_completed_header(self) -> None:
        arrow = "▾" if self._completed_open else "▸"
        self._completed_header.setText(
            f"{arrow}  已完成 · {self._completed_total} 件"
        )

    # ---------- 数据 ----------

    def _scroll_to_bottom(self) -> None:
        QTimer.singleShot(
            30,
            lambda: self.scroll.verticalScrollBar().setValue(
                self.scroll.verticalScrollBar().maximum()
            ),
        )

    def _reveal_task(self, task_id: str) -> None:
        def reveal() -> None:
            for row in self.scroll.widget().findChildren(TaskRow):
                if row.task.id == task_id:
                    self.scroll.ensureWidgetVisible(row)
                    return

        QTimer.singleShot(30, reveal)

    def _on_submit(self, text: str) -> None:
        text = text.strip()
        if not text:
            self.input_bar.focus_input()
            return
        plan = self.input_bar.plan
        if plan is None:
            plan = self._ask_schedule(text)
            if plan is None:
                return
            self.input_bar.set_plan(plan)
            return
        self._add_with_plan(text, plan)

    def _open_schedule(self) -> None:
        plan = self._ask_schedule(self.input_bar.edit.text().strip())
        if plan is None:
            return
        self.input_bar.set_plan(plan)
        self.input_bar.focus_input()

    def _ask_schedule(self, text: str) -> RepeatSpec | None:
        dialog = ScheduleDialog(text or "新待办", self)
        if dialog.exec() != QDialog.Accepted or dialog.spec is None:
            return None
        return dialog.spec

    def _add_with_plan(self, text: str, spec: RepeatSpec) -> None:
        task = None
        if spec.repeat == "now":
            task = self.store.add(text)
        else:
            self.store.add_rule(
                text,
                spec.repeat,
                hour=spec.hour,
                minute=spec.minute,
                weekdays=spec.weekdays,
                monthdays=spec.monthdays,
                at=spec.at,
            )
        self.input_bar.clear_input()
        self.input_bar.focus_input()
        if task is not None:
            self._reveal_task(task.id)
        else:
            self._scroll_to_bottom()

    def _clear_layout(self, layout: QVBoxLayout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.deleteLater()

    def _refresh(self) -> None:
        tasks = self.store.active_tasks
        completed = self.store.completed_tasks
        rules = self.store.rules

        self._count_chip.setText(f"{len(tasks)} 项进行中")
        self._active_chip.setText(f"{len(tasks)} 项")
        self._rule_chip.setText(f"{len(rules)} 个")
        scroll_position = self.scroll.verticalScrollBar().value()

        self._clear_layout(self._board_layout)

        if tasks:
            for task in tasks:
                self._board_layout.addWidget(TaskRow(task, self.store))
        else:
            self._board_layout.addWidget(EmptyState())

        if completed:
            self._completed_total = len(completed)
            self._completed_header = self._build_completed_header()
            self._completed_box = QWidget()
            self._completed_layout = QVBoxLayout(self._completed_box)
            self._completed_layout.setContentsMargins(0, 0, 0, 0)
            self._completed_layout.setSpacing(8)
            for task in completed:
                self._completed_layout.addWidget(
                    TaskRow(task, self.store, completed=True)
                )
            self._sync_completed_header()
            self._board_layout.addWidget(self._completed_header)
            self._board_layout.addWidget(self._completed_box)
            self._completed_box.setVisible(self._completed_open)

        self._board_layout.addStretch(1)

        # 闹钟计划
        self._clear_layout(self._rule_layout)
        if rules:
            for rule in rules:
                self._rule_layout.addWidget(RuleRow(rule, self.store))
            self._rule_layout.addStretch(1)
        self._rule_scroll.setVisible(bool(rules))
        self._rule_empty.setVisible(not rules)

        QTimer.singleShot(
            0,
            lambda: self.scroll.verticalScrollBar().setValue(scroll_position),
        )

    # ---------- 窗口行为 ----------

    def hide_to_tray(self) -> None:
        self.hide()
        self.hiddenToTray.emit()

    def present(self) -> None:
        self.show()
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()
        self.input_bar.focus_input()

    def close_for_real(self) -> None:
        self._allow_close = True
        self.close()

    def closeEvent(self, event) -> None:
        if self._allow_close:
            super().closeEvent(event)
            return
        event.ignore()
        self.hide_to_tray()
