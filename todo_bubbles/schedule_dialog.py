"""闹钟式重复计划的设置弹窗。

可以选择：现在一次、未来某个时间点、每天、工作日、周末、
每周固定的几天、每月固定的几号，并指定提醒时间。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from PySide6.QtCore import QDateTime, QPointF, QRectF, Qt, QTime
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QDateTimeEdit,
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from . import theme
from .widgets import ActionButton
from .winutil import square_corners

WEEKDAY_SHORT = ["一", "二", "三", "四", "五", "六", "日"]

REPEAT_CHOICES = [
    ("now", "现在一次"),
    ("once_at", "指定时间"),
    ("daily", "每天"),
    ("workdays", "工作日"),
    ("weekends", "周末"),
    ("weekly", "每周几"),
    ("monthly", "每月几号"),
]

TIME_STYLE = f"""
QTimeEdit, QDateTimeEdit {{
    background: {theme.PAPER.name()};
    border: 1px solid {theme.LINE.name()};
    border-radius: 0px;
    padding: 6px 10px;
    color: {theme.INK.name()};
    font-family: "{theme.MONO_FAMILY}";
    font-size: 14px;
    font-weight: 600;
}}
QTimeEdit:focus, QDateTimeEdit:focus {{
    border: 1.4px solid {theme.ACCENT.name()};
}}
QTimeEdit, QDateTimeEdit {{
    selection-background-color: {theme.INK.name()};
    selection-color: {theme.PAPER.name()};
}}
"""


@dataclass
class RepeatSpec:
    repeat: str = "now"
    hour: int = 9
    minute: int = 0
    weekdays: list[int] = field(default_factory=list)
    monthdays: list[int] = field(default_factory=list)
    at: float = 0.0

    def summary(self) -> str:
        """输入框里显示的简短计划摘要。"""
        if self.repeat == "now":
            return "现在"
        clock = f"{self.hour:02d}:{self.minute:02d}"
        if self.repeat == "once_at":
            moment = datetime.fromtimestamp(self.at)
            today = datetime.now().date()
            if moment.date() == today:
                day = "今天"
            elif moment.date() == today + timedelta(days=1):
                day = "明天"
            else:
                day = f"{moment.month}月{moment.day}日"
            return f"{day} {moment:%H:%M}"
        if self.repeat == "daily":
            return f"每天 {clock}"
        if self.repeat == "workdays":
            return f"工作日 {clock}"
        if self.repeat == "weekends":
            return f"周末 {clock}"
        if self.repeat == "weekly":
            days = "".join(WEEKDAY_SHORT[day] for day in sorted(self.weekdays))
            return f"周{days or '一'} {clock}"
        if self.repeat == "monthly":
            if len(self.monthdays) >= 28:
                return f"每月每天 {clock}"
            days = "、".join(str(day) for day in sorted(self.monthdays))
            if len(days) > 8:
                days = f"{len(self.monthdays)}天"
            return f"每月{days or '1'}号 {clock}"
        return "现在"


class Chip(QPushButton):
    """发丝线描边的小选择块，选中时整块反白。"""

    def __init__(
        self,
        text: str,
        parent=None,
        height: int = 32,
        width: int = 0,
        font_px: int = 11,
    ) -> None:
        super().__init__(text, parent)
        self.setCheckable(True)
        self.setFixedHeight(height)
        if width:
            self.setFixedWidth(width)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setFont(theme.body_font(font_px, True))

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        checked = self.isChecked()
        hover = self.underMouse()
        if checked:
            painter.setBrush(theme.lerp_color(theme.ACCENT, QColor("#1F4E7C"), 0.5 if hover else 0.0))
            painter.setPen(Qt.NoPen)
            text_color = QColor("#F7F8FA")
        else:
            painter.setBrush(theme.lerp_color(theme.PAPER, theme.SUNKEN, hover))
            painter.setPen(
                QPen(theme.lerp_color(theme.LINE, theme.LINE_STRONG, hover), 1.0)
            )
            text_color = theme.lerp_color(theme.INK_SOFT, theme.INK, hover)
        painter.drawRect(rect)
        painter.setFont(self.font())
        painter.setPen(text_color)
        painter.drawText(rect, Qt.AlignCenter, self.text())


class ScheduleDialog(QDialog):
    def __init__(self, task_text: str, parent=None, spec=None) -> None:
        super().__init__(parent, Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setWindowFlags(
            Qt.Dialog
            | Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.NoDropShadowWindowHint
        )
        self.setModal(True)
        self.setWindowTitle("闹钟计划")
        self.setFixedWidth(452)

        self.spec: RepeatSpec | None = None
        self._current = "now"
        self._drag = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 22, 28, 28)
        outer.setSpacing(11)

        title = QLabel("它什么时候出现")
        title.setFont(theme.body_font(15, True))
        title.setStyleSheet(f"color: {theme.INK.name()}; background: transparent;")
        outer.addWidget(title)

        subtitle = QLabel(f"「{task_text}」")
        subtitle.setFont(theme.mono_font(10))
        subtitle.setStyleSheet(
            f"color: {theme.INK_SOFT.name()}; background: transparent;"
        )
        outer.addWidget(subtitle)

        # ---------- 类型 ----------
        grid = QGridLayout()
        grid.setSpacing(8)
        self._chips: dict[str, Chip] = {}
        for index, (key, label) in enumerate(REPEAT_CHOICES):
            chip = Chip(label, height=32, width=92)
            chip.clicked.connect(lambda checked=False, name=key: self._select_type(name))
            grid.addWidget(chip, index // 4, index % 4)
            self._chips[key] = chip
        outer.addLayout(grid)

        # ---------- 提醒时间 ----------
        self._time_row = QWidget()
        time_layout = QHBoxLayout(self._time_row)
        time_layout.setContentsMargins(2, 2, 2, 2)
        time_layout.setSpacing(10)
        time_label = QLabel("提醒时间")
        time_label.setFont(theme.body_font(12, True))
        time_label.setStyleSheet(
            f"color: {theme.INK.name()}; background: transparent;"
        )
        self._time_edit = QTimeEdit()
        self._time_edit.setDisplayFormat("HH:mm")
        self._time_edit.setTime(QTime(9, 0))
        self._time_edit.setFixedWidth(118)
        self._time_edit.setAlignment(Qt.AlignCenter)
        self._time_edit.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self._time_edit.setStyleSheet(TIME_STYLE)
        self._time_edit.setSelectedSection(QDateTimeEdit.Section.NoSection)
        tip = QLabel("到点自动放上桌面")
        tip.setFont(theme.body_font(10))
        tip.setStyleSheet(
            f"color: {theme.INK_SOFT.name()}; background: transparent;"
        )
        time_layout.addWidget(time_label)
        time_layout.addStretch(1)
        time_layout.addWidget(tip)
        time_layout.addWidget(self._time_edit)
        outer.addWidget(self._time_row)

        # ---------- 未来某个时间点 ----------
        self._once_row = QWidget()
        once_layout = QHBoxLayout(self._once_row)
        once_layout.setContentsMargins(2, 2, 2, 2)
        once_layout.setSpacing(10)
        once_label = QLabel("哪一天")
        once_label.setFont(theme.body_font(12, True))
        once_label.setStyleSheet(
            f"color: {theme.INK.name()}; background: transparent;"
        )
        self._date_edit = QDateTimeEdit(QDateTime.currentDateTime().addSecs(3600))
        self._date_edit.setDisplayFormat("yyyy-MM-dd HH:mm")
        self._date_edit.setCalendarPopup(True)
        self._date_edit.setAlignment(Qt.AlignCenter)
        self._date_edit.setStyleSheet(TIME_STYLE)
        self._date_edit.setSelectedSection(QDateTimeEdit.Section.NoSection)
        once_layout.addWidget(once_label)
        once_layout.addStretch(1)
        once_layout.addWidget(self._date_edit)
        outer.addWidget(self._once_row)

        # ---------- 每周几 ----------
        self._weekly_row = QWidget()
        weekly_layout = QVBoxLayout(self._weekly_row)
        weekly_layout.setContentsMargins(2, 2, 2, 2)
        weekly_layout.setSpacing(6)
        weekly_label = QLabel("每周哪几天")
        weekly_label.setFont(theme.body_font(12, True))
        weekly_label.setStyleSheet(
            f"color: {theme.INK.name()}; background: transparent;"
        )
        weekly_layout.addWidget(weekly_label)
        weekday_line = QHBoxLayout()
        weekday_line.setSpacing(8)
        self._weekday_chips: list[Chip] = []
        for day, name in enumerate(WEEKDAY_SHORT):
            chip = Chip(name, height=32, width=44)
            chip.clicked.connect(self._on_weekday_clicked)
            weekday_line.addWidget(chip)
            self._weekday_chips.append(chip)
        weekday_line.addStretch(1)
        weekly_layout.addLayout(weekday_line)
        outer.addWidget(self._weekly_row)

        # ---------- 每月几号 ----------
        self._monthly_row = QWidget()
        monthly_layout = QVBoxLayout(self._monthly_row)
        monthly_layout.setContentsMargins(2, 2, 2, 2)
        monthly_layout.setSpacing(6)
        monthly_head = QHBoxLayout()
        monthly_head.setSpacing(8)
        monthly_label = QLabel("每月哪几号")
        monthly_label.setFont(theme.body_font(12, True))
        monthly_label.setStyleSheet(
            f"color: {theme.INK.name()}; background: transparent;"
        )
        all_button = Chip("全选", height=24, width=48, font_px=10)
        all_button.setCheckable(False)
        all_button.clicked.connect(self._check_all_monthdays)
        monthly_head.addWidget(monthly_label)
        monthly_head.addStretch(1)
        monthly_head.addWidget(all_button)
        monthly_layout.addLayout(monthly_head)

        month_grid = QGridLayout()
        month_grid.setSpacing(5)
        self._monthday_chips: list[Chip] = []
        for day in range(1, 32):
            chip = Chip(str(day), height=26, width=48, font_px=10)
            month_grid.addWidget(chip, (day - 1) // 7, (day - 1) % 7)
            self._monthday_chips.append(chip)
        monthly_layout.addLayout(month_grid)
        outer.addWidget(self._monthly_row)

        # ---------- 错误提示 ----------
        self._error = QLabel("")
        self._error.setFont(theme.body_font(11, True))
        self._error.setStyleSheet(
            f"color: {theme.DANGER.name()}; background: transparent;"
        )
        self._error.hide()
        outer.addWidget(self._error)

        # ---------- 按钮 ----------
        actions = QHBoxLayout()
        actions.setSpacing(10)
        cancel = ActionButton("取消", "ghost", height=40, radius=6)
        cancel.setFixedWidth(104)
        confirm = ActionButton("确定", "primary", height=40, radius=6)
        cancel.clicked.connect(self.reject)
        confirm.clicked.connect(self._confirm)
        actions.addWidget(cancel)
        actions.addWidget(confirm, 1)
        outer.addLayout(actions)

        if spec is not None:
            self._time_edit.setTime(QTime(int(spec.hour), int(spec.minute)))
            if spec.at:
                self._date_edit.setDateTime(
                    QDateTime.fromSecsSinceEpoch(int(spec.at))
                )
            for day in spec.weekdays:
                if 0 <= day < len(self._weekday_chips):
                    self._weekday_chips[day].setChecked(True)
            for day in spec.monthdays:
                if 1 <= day <= len(self._monthday_chips):
                    self._monthday_chips[day - 1].setChecked(True)
        self._select_type(spec.repeat if spec is not None else "now")

    # ---------- 交互 ----------

    def _select_type(self, key: str) -> None:
        self._current = key
        for name, chip in self._chips.items():
            chip.setChecked(name == key)
        periodic = key in ("daily", "workdays", "weekends", "weekly", "monthly")
        self._time_row.setVisible(periodic)
        self._once_row.setVisible(key == "once_at")
        self._weekly_row.setVisible(key == "weekly")
        self._monthly_row.setVisible(key == "monthly")
        self._error.hide()
        self._fit()

    def _on_weekday_clicked(self) -> None:
        self._error.hide()

    def _check_all_monthdays(self) -> None:
        for chip in self._monthday_chips:
            chip.setChecked(True)
        self._error.hide()

    def _fail(self, message: str) -> None:
        self._error.setText(message)
        self._error.show()
        self._fit()

    def _confirm(self) -> None:
        key = self._current
        if key == "now":
            self.spec = RepeatSpec("now")
            self.accept()
            return

        if key == "once_at":
            moment = self._date_edit.dateTime().toPython()
            if moment <= datetime.now() + timedelta(seconds=5):
                self._fail("请选择一个未来的时间点")
                return
            self.spec = RepeatSpec("once_at", at=moment.timestamp())
            self.accept()
            return

        moment = self._time_edit.time()
        hour, minute = moment.hour(), moment.minute()
        weekdays: list[int] = []
        monthdays: list[int] = []

        if key == "weekly":
            weekdays = [
                day for day, chip in enumerate(self._weekday_chips) if chip.isChecked()
            ]
            if not weekdays:
                self._fail("先挑几天吧，比如周一、周三")
                return
        elif key == "monthly":
            monthdays = [
                day for day, chip in enumerate(self._monthday_chips, start=1)
                if chip.isChecked()
            ]
            if not monthdays:
                self._fail("至少选一个月里的日子")
                return

        self.spec = RepeatSpec(
            key,
            hour=hour,
            minute=minute,
            weekdays=weekdays,
            monthdays=monthdays,
        )
        self.accept()

    # ---------- 布局 ----------

    def _fit(self) -> None:
        self.layout().activate()
        self.adjustSize()
        screen = QGuiApplication.screenAt(self.geometry().center())
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        if screen is not None:
            available = screen.availableGeometry()
            x = min(max(self.x(), available.left() + 8), available.right() - self.width() - 8)
            y = min(max(self.y(), available.top() + 8), available.bottom() - self.height() - 8)
            self.move(x, y)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        square_corners(self)
        self._fit()
        parent = self.parentWidget()
        if parent is not None:
            center = parent.frameGeometry().center()
            x = center.x() - self.width() // 2
            y = center.y() - self.height() // 2
            screen = QGuiApplication.screenAt(center) or QGuiApplication.primaryScreen()
            if screen is not None:
                available = screen.availableGeometry()
                x = min(max(x, available.left() + 8), available.right() - self.width() - 8)
                y = min(max(y, available.top() + 8), available.bottom() - self.height() - 8)
            self.move(x, y)

    # ---------- 窗口行为 ----------

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._drag = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._drag = None
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        card = QRectF(8, 6, self.width() - 16, self.height() - 14)
        theme.paint_shadow(painter, card, 0, spread=14, alpha=32)
        painter.fillRect(card, theme.PAPER)
        painter.setPen(QPen(theme.LINE, 1.0))
        painter.drawRect(card.adjusted(0.5, 0.5, -0.5, -0.5))
