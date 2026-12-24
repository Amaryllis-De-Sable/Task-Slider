"""主界面：冷峻的仪表风格桌面窗口。

- 原生标题栏，可最小化 / 最大化 / 拖拽缩放；
- 左侧固定宽度的输入区，右侧任务列表，中间一条发丝线分隔；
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
from .widgets import ActionButton, relative_time

SIDEBAR_WIDTH = 340

SCROLL_QSS = """
QScrollArea { background: transparent; border: none; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px 0; }
QScrollBar::handle:vertical {
    background: #C2C9D2; border-radius: 3px; min-height: 30px;
}
QScrollBar::handle:vertical:hover { background: #98A2AD; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: transparent;
}
"""


class MarkLogo(QWidget):
    """左上角的标识：一大一小两枚圆片。"""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFixedSize(26, 26)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(Qt.NoPen)
        painter.setBrush(theme.INK)
        painter.drawEllipse(QPointF(11, 15.5), 9.0, 9.0)
        painter.setBrush(theme.INK_FAINT)
        painter.drawEllipse(QPointF(19.5, 7.0), 4.6, 4.6)


class TimeRow(QPushButton):
    """输入框里的第二行：整行可点的时间选择。"""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFixedHeight(36)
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
        if self._hover:
            painter.setPen(Qt.NoPen)
            painter.setBrush(theme.SUNKEN)
            painter.drawRoundedRect(
                QRectF(0, 1, self.width(), self.height() - 2), 6, 6
            )

        ink = theme.INK if selected else theme.INK_FAINT
        center = QPointF(12.0, self.height() / 2)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(theme.INK_FAINT, 1.2))
        painter.drawEllipse(center, 5.4, 5.4)
        painter.setPen(QPen(theme.INK_FAINT, 1.2, Qt.SolidLine, Qt.RoundCap))
        painter.drawLine(center, QPointF(center.x(), center.y() - 3.0))
        painter.drawLine(center, QPointF(center.x() + 2.1, center.y() + 1.0))

        painter.setFont(theme.label_font(10))
        painter.setPen(theme.INK_FAINT)
        painter.drawText(
            QRectF(24.0, 0.0, 16.0, self.height()),
            Qt.AlignVCenter | Qt.AlignLeft,
            "时间",
        )

        value_font = theme.body_font(11, selected)
        metrics = QFontMetrics(value_font)
        available = max(40.0, self.width() - 92.0)
        label = metrics.elidedText(
            self._summary or "未设置",
            Qt.ElideRight,
            int(available),
        )
        painter.setFont(value_font)
        painter.setPen(ink)
        painter.drawText(
            QRectF(44.0, 0.0, available, self.height()),
            Qt.AlignVCenter | Qt.AlignRight,
            label,
        )

        y = self.height() / 2
        x = self.width() - 13.0
        painter.setPen(QPen(theme.INK_FAINT, 1.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.drawLine(QPointF(x - 3.6, y - 3.0), QPointF(x, y))
        painter.drawLine(QPointF(x, y), QPointF(x - 3.6, y + 3.0))


class InputBar(QWidget):
    submitted = Signal(str)
    scheduleRequested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFixedHeight(150)
        self._focused = False
        self._plan: RepeatSpec | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 10)
        layout.setSpacing(8)

        self.edit = QLineEdit()
        self.edit.setFrame(False)
        self.edit.setFixedHeight(34)
        self.edit.setFont(theme.body_font(13))
        self.edit.setPlaceholderText("写下一件要做的事…")
        self.edit.setToolTip("先写下任务名称")
        self.edit.setStyleSheet(
            f"""
            QLineEdit {{
                background: transparent;
                border: none;
                color: {theme.INK.name()};
                selection-background-color: {theme.INK.name()};
                selection-color: {theme.PAPER.name()};
            }}
            """
        )
        palette = self.edit.palette()
        palette.setColor(QPalette.ColorRole.PlaceholderText, theme.INK_FAINT)
        self.edit.setPalette(palette)
        self.edit.installEventFilter(self)

        self.time = TimeRow()
        self.time.clicked.connect(self.scheduleRequested)

        self.button = ActionButton("放上桌面", "primary", height=40, radius=6)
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
        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        painter.setBrush(theme.PAPER)
        edge = theme.ACCENT if self._focused else theme.LINE
        painter.setPen(QPen(edge, 1.4 if self._focused else 1.0))
        painter.drawRoundedRect(rect, 8, 8)

        painter.setPen(QPen(theme.LINE, 1.0))
        y = 44.5
        painter.drawLine(QPointF(12.0, y), QPointF(self.width() - 12.0, y))


class TaskRow(QWidget):
    def __init__(self, task: Task, store: TaskStore, completed: bool = False, parent=None) -> None:
        super().__init__(parent)
        self.task = task
        self.store = store
        self.completed = completed or task.completed_at > 0
        self.setFixedHeight(58)
        self._hover = 0.0
        self._del_armed = False
        self._title_font = theme.body_font(13, True)
        if self.completed:
            self._title_font.setStrikeOut(True)
        self._time_font = theme.mono_font(10)

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(120)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._on_hover_anim)

        self._check = ActionButton("✓", "round-ok", height=26, radius=13, font_px=12)
        self._check.setFixedWidth(26)
        self._check.setToolTip("完成它")
        self._check.clicked.connect(lambda: self.store.complete(self.task.id))
        self._check.setParent(self)

        self._del = ActionButton("×", "round", height=26, radius=13, font_px=13)
        self._del.setFixedWidth(26)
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
        top = (self.height() - 26) // 2
        self._check.move(self.width() - 64, top)
        self._del.move(self.width() - 32, top)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        if self._hover > 0.01:
            painter.setPen(Qt.NoPen)
            painter.setBrush(theme.with_alpha(theme.SUNKEN, int(255 * self._hover)))
            painter.drawRoundedRect(
                QRectF(0, 1, self.width(), self.height() - 2), 6, 6
            )

        painter.setPen(QPen(theme.LINE, 1.0))
        painter.drawLine(
            QPointF(0, self.height() - 0.5), QPointF(self.width(), self.height() - 0.5)
        )

        dot_color = QColor(self.task.color)
        if self.completed:
            dot_color = theme.lerp_color(dot_color, theme.INK_FAINT, 0.55)
        painter.setPen(Qt.NoPen)
        painter.setBrush(dot_color)
        painter.drawEllipse(QPointF(9.0, self.height() / 2), 4.5, 4.5)

        text_width = max(60, self.width() - 34 - (30 if self.completed else 78))
        metrics = QFontMetrics(self._title_font)
        title = metrics.elidedText(self.task.text, Qt.ElideRight, text_width)
        painter.setFont(self._title_font)
        painter.setPen(theme.INK_SOFT if self.completed else theme.INK)
        painter.drawText(QPointF(24, 26), title)

        meta = (
            f"已完成 · {relative_time(self.task.completed_at)}"
            if self.completed
            else f"{relative_time(self.task.created_at)} · 在桌面上"
        )
        painter.setFont(self._time_font)
        painter.setPen(theme.INK_FAINT)
        painter.drawText(QPointF(24, 43), meta)

        if self.completed:
            painter.setFont(theme.body_font(12, True))
            painter.setPen(theme.OK)
            painter.drawText(
                QRectF(self.width() - 34, 0, 24, self.height()),
                Qt.AlignVCenter | Qt.AlignRight,
                "✓",
            )


class RuleRow(QWidget):
    """一条闹钟计划：显示重复规则和下次出现时间。"""

    def __init__(self, rule: Rule, store: TaskStore, parent=None) -> None:
        super().__init__(parent)
        self.rule = rule
        self.store = store
        self.setFixedHeight(56)
        self._hover = 0.0
        self._del_armed = False
        self._title_font = theme.body_font(12, True)
        self._time_font = theme.mono_font(10)

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(120)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._on_hover_anim)

        self._del = ActionButton("×", "round", height=24, radius=12, font_px=12)
        self._del.setFixedWidth(24)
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
        self._del.move(self.width() - 30, (self.height() - 24) // 2)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        if self._hover > 0.01:
            painter.setPen(Qt.NoPen)
            painter.setBrush(theme.with_alpha(theme.PAPER, int(255 * self._hover)))
            painter.drawRoundedRect(
                QRectF(0, 1, self.width(), self.height() - 2), 6, 6
            )

        color = QColor(self.rule.color)
        center = QPointF(9.0, self.height() / 2)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(color, 1.3))
        painter.drawEllipse(center, 5.6, 5.6)
        painter.setPen(QPen(color, 1.3, Qt.SolidLine, Qt.RoundCap))
        painter.drawLine(center, QPointF(center.x(), center.y() - 3.1))
        painter.drawLine(center, QPointF(center.x() + 2.2, center.y() + 1.0))

        text_width = max(60, self.width() - 30 - 30)
        metrics = QFontMetrics(self._title_font)
        title = metrics.elidedText(self.rule.text, Qt.ElideRight, text_width)
        painter.setFont(self._title_font)
        painter.setPen(theme.INK)
        painter.drawText(QPointF(24, 25), title)

        subtitle = f"{self.rule.summary()} · 下次 {self.rule.next_text()}"
        metrics_time = QFontMetrics(self._time_font)
        subtitle = metrics_time.elidedText(subtitle, Qt.ElideRight, text_width)
        painter.setFont(self._time_font)
        painter.setPen(theme.INK_FAINT)
        painter.drawText(QPointF(24, 41), subtitle)


class EmptyState(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(320)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        width = self.width()
        cx = width / 2
        cy = max(140.0, self.height() / 2 - 20)

        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(theme.LINE, 1.0))
        painter.drawEllipse(QPointF(cx, cy - 26), 38.0, 38.0)
        painter.setPen(Qt.NoPen)
        painter.setBrush(theme.LINE_STRONG)
        painter.drawEllipse(QPointF(cx + 24, cy - 52), 5.0, 5.0)

        painter.setFont(theme.body_font(13, True))
        painter.setPen(theme.INK_SOFT)
        painter.drawText(
            QRectF(0, cy + 26, width, 24),
            Qt.AlignHCenter | Qt.AlignVCenter,
            "桌面是空的",
        )
        painter.setFont(theme.body_font(11))
        painter.setPen(theme.INK_FAINT)
        painter.drawText(
            QRectF(0, cy + 52, width, 22),
            Qt.AlignHCenter | Qt.AlignVCenter,
            "写下第一件事，它会开始在桌面上移动",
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
            QWidget#panelRoot {{ background: {theme.PAPER.name()}; }}
            QFrame#headerBar {{
                background: {theme.PAPER.name()};
                border: none;
                border-bottom: 1px solid {theme.LINE.name()};
            }}
            QWidget#sidePane {{
                background: {theme.CANVAS.name()};
                border: none;
                border-right: 1px solid {theme.LINE.name()};
            }}
            """
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._build_header())

        body = QHBoxLayout()
        body.setSpacing(0)
        body.addWidget(self._build_sidebar(), 0)
        body.addWidget(self._build_board(), 1)
        root.addLayout(body, 1)

        self.store.changed.connect(self._refresh)
        self.store.rulesChanged.connect(self._refresh)
        self._refresh()

    # ---------- 布局 ----------

    def _count_label(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setFont(theme.mono_font(10))
        label.setStyleSheet(f"color: {theme.INK_FAINT.name()};")
        return label

    def _section_title(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setFont(theme.label_font(10))
        label.setStyleSheet(f"color: {theme.INK_FAINT.name()};")
        return label

    def _build_header(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("headerBar")
        bar.setFixedHeight(62)

        header = QHBoxLayout(bar)
        header.setContentsMargins(24, 0, 24, 0)
        header.setSpacing(12)
        header.addWidget(MarkLogo(), 0, Qt.AlignVCenter)

        title = QLabel("Task Slider")
        title.setFont(theme.display_font(15))
        title.setStyleSheet(f"color: {theme.INK.name()};")
        header.addWidget(title, 0, Qt.AlignVCenter)

        header.addStretch(1)

        self._count_chip = self._count_label("0 项进行中")
        header.addWidget(self._count_chip, 0, Qt.AlignVCenter)

        divider = QFrame()
        divider.setFixedSize(1, 14)
        divider.setStyleSheet(f"background: {theme.LINE.name()};")
        header.addWidget(divider, 0, Qt.AlignVCenter)

        hint = QLabel("关闭窗口后仍在托盘运行")
        hint.setFont(theme.body_font(10))
        hint.setStyleSheet(f"color: {theme.INK_FAINT.name()};")
        header.addWidget(hint, 0, Qt.AlignVCenter)
        return bar

    def _build_sidebar(self) -> QWidget:
        pane = QWidget()
        pane.setObjectName("sidePane")
        pane.setAttribute(Qt.WA_StyledBackground, True)
        pane.setFixedWidth(SIDEBAR_WIDTH)

        layout = QVBoxLayout(pane)
        layout.setContentsMargins(22, 22, 22, 22)
        layout.setSpacing(12)

        layout.addWidget(self._section_title("添加任务"))

        self.input_bar = InputBar()
        self.input_bar.submitted.connect(self._on_submit)
        self.input_bar.scheduleRequested.connect(self._open_schedule)
        layout.addWidget(self.input_bar)

        rule_head = QHBoxLayout()
        rule_head.setSpacing(8)
        rule_head.addWidget(self._section_title("闹钟计划"))
        self._rule_chip = self._count_label("0")
        rule_head.addWidget(self._rule_chip)
        rule_head.addStretch(1)
        layout.addSpacing(4)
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
        self._rule_layout.setSpacing(2)
        self._rule_scroll.setWidget(rule_content)
        layout.addWidget(self._rule_scroll, 1)

        self._rule_empty = QLabel("还没有闹钟计划。\n选好时间后可以设成每天或每周重复。")
        self._rule_empty.setWordWrap(True)
        self._rule_empty.setFont(theme.body_font(10))
        self._rule_empty.setStyleSheet(
            f"color: {theme.INK_FAINT.name()}; padding: 2px 0 8px 0;"
        )
        layout.addWidget(self._rule_empty)

        return pane

    def _build_board(self) -> QWidget:
        board = QWidget()
        layout = QVBoxLayout(board)
        layout.setContentsMargins(24, 20, 24, 18)
        layout.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(self._section_title("进行中"))
        self._active_chip = self._count_label("0")
        head.addWidget(self._active_chip)
        head.addStretch(1)
        hint = QLabel("点击桌面上的小球即可处理")
        hint.setFont(theme.body_font(10))
        hint.setStyleSheet(f"color: {theme.INK_FAINT.name()};")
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
        self._board_layout.setSpacing(0)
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
                color: {theme.INK_FAINT.name()};
                font-family: "Microsoft YaHei UI";
                font-size: 11px;
                font-weight: 600;
                padding: 14px 0 6px 0;
            }}
            QPushButton:hover {{ color: {theme.INK_SOFT.name()}; }}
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
        self._completed_header.setText(f"{arrow}  已完成 · {self._completed_total} 件")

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
            self._completed_layout.setSpacing(0)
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
