"""编辑窗口：名称 + 时间，直角卡片，任务和闹钟计划共用。"""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
)

from . import theme
from .schedule_dialog import RepeatSpec, ScheduleDialog
from .widgets import ActionButton, ColorDot, TimeRow
from .winutil import square_corners


def spec_from_rule(rule) -> RepeatSpec:
    """把一条闹钟计划还原成编辑用的时间设置。"""
    return RepeatSpec(
        rule.repeat,
        hour=rule.hour,
        minute=rule.minute,
        weekdays=list(rule.weekdays),
        monthdays=list(rule.monthdays),
        at=rule.at,
    )


def apply_edit(store, name: str, spec: RepeatSpec, task_id=None, rule_id=None) -> None:
    """保存编辑结果：任务可改名，也可以改成按时间出现；计划可以改成任务。"""
    if rule_id is not None:
        if spec.repeat == "now":
            store.delete_rule(rule_id)
            store.add(name)
            return
        store.update_rule(
            rule_id,
            name,
            spec.repeat,
            hour=spec.hour,
            minute=spec.minute,
            weekdays=spec.weekdays,
            monthdays=spec.monthdays,
            at=spec.at,
        )
        return

    if spec.repeat == "now":
        store.rename(task_id, name)
        return
    store.delete(task_id)
    store.add_rule(
        name,
        spec.repeat,
        hour=spec.hour,
        minute=spec.minute,
        weekdays=spec.weekdays,
        monthdays=spec.monthdays,
        at=spec.at,
    )


class EditDialog(QDialog):
    def __init__(
        self,
        text: str,
        spec: RepeatSpec,
        color: QColor,
        title: str = "编辑",
        parent=None,
    ) -> None:
        super().__init__(
            parent,
            Qt.Dialog
            | Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.NoDropShadowWindowHint,
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setModal(parent is not None)
        self.setFixedWidth(420)

        self._spec = spec or RepeatSpec("now")
        self.result_name = text
        self.result_spec = self._spec

        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 24, 30, 28)
        layout.setSpacing(12)

        head = QHBoxLayout()
        head.setSpacing(9)
        head.addWidget(ColorDot(QColor(color), 9))
        label = QLabel(title)
        label.setFont(theme.body_font(13, True))
        label.setStyleSheet(f"color: {theme.INK.name()}; background: transparent;")
        head.addWidget(label)
        head.addStretch(1)
        layout.addLayout(head)

        self.name = QLineEdit(text)
        self.name.setFixedHeight(38)
        self.name.setFont(theme.body_font(13))
        self.name.setMaxLength(60)
        self.name.setStyleSheet(
            f"""
            QLineEdit {{
                background: {theme.PAPER.name()};
                border: 1px solid {theme.LINE.name()};
                border-radius: 0;
                padding: 0 9px;
                color: {theme.INK.name()};
                selection-background-color: {theme.INK.name()};
                selection-color: {theme.PAPER.name()};
            }}
            QLineEdit:focus {{ border: 1.4px solid {theme.ACCENT.name()}; }}
            """
        )
        layout.addWidget(self.name)

        self.time = TimeRow()
        self.time.set_summary(self._spec.summary())
        self.time.clicked.connect(self._pick_time)
        layout.addWidget(self.time)

        hint = QLabel("时间选「现在」就保持当前状态，选其它则按计划出现")
        hint.setFont(theme.body_font(10))
        hint.setStyleSheet(f"color: {theme.INK_FAINT.name()}; background: transparent;")
        layout.addWidget(hint)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        save = ActionButton("保存", "primary", height=38, font_px=12)
        cancel = ActionButton("取消", "ghost", height=38, font_px=12)
        actions.addWidget(save, 1)
        actions.addWidget(cancel, 1)
        layout.addLayout(actions)

        save.clicked.connect(self._save)
        cancel.clicked.connect(self.reject)
        self.name.returnPressed.connect(self._save)

    def _pick_time(self) -> None:
        dialog = ScheduleDialog(
            self.name.text().strip() or "新任务", self, self._spec
        )
        if dialog.exec() == QDialog.Accepted and dialog.spec is not None:
            self._spec = dialog.spec
            self.time.set_summary(self._spec.summary())

    def _save(self) -> None:
        text = self.name.text().strip()
        if not text:
            self.name.setFocus()
            return
        self.result_name = text
        self.result_spec = self._spec
        self.accept()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        square_corners(self)
        self.name.setFocus()
        self.name.selectAll()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        card = QRectF(8, 6, self.width() - 16, self.height() - 14)
        theme.paint_shadow(painter, card, 0, spread=14, alpha=32)
        painter.fillRect(card, theme.PAPER)
        painter.setPen(QPen(theme.LINE, 1.0))
        painter.drawRect(card.adjusted(0.5, 0.5, -0.5, -0.5))

