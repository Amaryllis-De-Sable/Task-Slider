"""桌面透明浮层：果冻球、完成弹窗，以及托盘的收纳/释放动画。

整块浮层覆盖主屏工作区，通过 setMask 只保留小球/动画所在的区域，
其余位置的鼠标事件会直接穿透到下面的应用。
"""
from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass

from PySide6.QtCore import (
    QEasingCurve,
    QElapsedTimer,
    QPointF,
    QPropertyAnimation,
    QRectF,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QCursor,
    QGuiApplication,
    QPainter,
    QPen,
    QRegion,
)
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from . import theme
from .models import Task, TaskStore
from .physics import BUBBLE_PAD, BUBBLE_RADIUS, BubbleBody, pick_speed
from .widgets import CandyButton, relative_time

SQUARE_SIZE = 78.0
SQUARE_MARGIN = 24.0
DOT_RADIUS = 6.0
SQUARE_OFFSCREEN = QPointF(-SQUARE_SIZE - 40.0, -SQUARE_SIZE - 40.0)


def _ease_out_cubic(t: float) -> float:
    return 1.0 - (1.0 - t) ** 3


def _ease_in_cubic(t: float) -> float:
    return t ** 3


def _ease_in_out(t: float) -> float:
    return 3.0 * t * t - 2.0 * t * t * t


def _lerp_point(start: QPointF, end: QPointF, t: float) -> QPointF:
    return QPointF(
        start.x() + (end.x() - start.x()) * t,
        start.y() + (end.y() - start.y()) * t,
    )


@dataclass
class Particle:
    x: float
    y: float
    vx: float
    vy: float
    life: float
    max_life: float
    size: float
    color: QColor


@dataclass
class Ring:
    x: float
    y: float
    radius: float
    life: float
    max_life: float
    color: QColor
    width: float


class JellyBadge(QWidget):
    def __init__(self, color: QColor, size: int = 42, parent=None) -> None:
        super().__init__(parent)
        self._color = color
        self.setFixedSize(size, size)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        theme.paint_jelly(
            painter,
            QPointF(self.width() / 2, self.height() / 2),
            self.width() * 0.35,
            self._color,
            pad=self.width() * 0.16,
        )


class CompletePopover(QWidget):
    """点击小球后弹出的完成卡片。"""

    completed = Signal(str)
    cancelled = Signal(str)
    editRequested = Signal(str)

    def __init__(self, task: Task) -> None:
        super().__init__(
            None,
            Qt.Popup
            | Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.NoDropShadowWindowHint,
        )
        self.task = task
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.setFixedWidth(396)
        self.setWindowOpacity(0.0)

        color = QColor(task.color)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(38, 30, 38, 40)
        layout.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(12)
        header.addWidget(JellyBadge(color, 46), 0, Qt.AlignTop)
        texts = QVBoxLayout()
        texts.setSpacing(5)
        title = QLabel(task.text)
        title.setWordWrap(True)
        title.setMaximumWidth(232)
        title.setFont(theme.body_font(16, True))
        title.setStyleSheet(f"color: {theme.INK.name()}; background: transparent;")
        meta = QLabel(f"放上桌面 · {relative_time(task.created_at)}")
        meta.setFont(theme.body_font(11))
        meta.setStyleSheet(f"color: {theme.INK_SOFT.name()}; background: transparent;")
        texts.addWidget(title)
        texts.addWidget(meta)
        texts.addStretch(1)
        header.addLayout(texts, 1)
        layout.addLayout(header)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        done = CandyButton("完成", "sticker", height=44, radius=14, font_px=12, tone=theme.MINT)
        edit = CandyButton("编辑", "sticker", height=44, radius=14, font_px=12, tone=theme.BLUEBERRY)
        cancel = CandyButton("取消", "sticker", height=44, radius=14, font_px=12, tone=theme.PINK)
        later = CandyButton("无操作", "sticker", height=44, radius=14, font_px=12, tone=theme.INK_SOFT)
        for button in (done, edit, cancel, later):
            actions.addWidget(button, 1)
        layout.addLayout(actions)

        done.clicked.connect(self._complete)
        edit.clicked.connect(self._edit)
        cancel.clicked.connect(self._cancel)
        later.clicked.connect(self.close)

        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setDuration(160)
        self._fade.setEasingCurve(QEasingCurve.OutCubic)
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._fade.stop()
        self._fade.start()

    def _complete(self) -> None:
        self.completed.emit(self.task.id)
        self.close()

    def _cancel(self) -> None:
        self.cancelled.emit(self.task.id)
        self.close()

    def _edit(self) -> None:
        self.editRequested.emit(self.task.id)
        self.close()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape:
            self.close()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event) -> None:
        _paint_popover_card(self)


def _paint_popover_card(widget: QWidget) -> None:
    """浮层卡片统一的底：柔和投影 + 奶油卡面 + 右上三颗糖果点。"""
    painter = QPainter(widget)
    painter.setRenderHint(QPainter.Antialiasing, True)
    card = QRectF(16, 12, widget.width() - 32, widget.height() - 30)
    theme.paint_soft_shadow(painter, card, 22, spread=14, alpha=85)
    painter.setBrush(theme.CARD)
    painter.setPen(QPen(theme.INK, 2))
    painter.drawRoundedRect(card, 22, 22)

    painter.setPen(Qt.NoPen)
    for index, color in enumerate((theme.PINK, theme.TANGERINE, theme.MINT)):
        painter.setBrush(theme.with_alpha(color, 190))
        painter.drawEllipse(
            QPointF(card.right() - 20 - index * 12, card.top() + 16),
            3.2,
            3.2,
        )


class EditPopover(QWidget):
    """编辑任务名称的小窗，弹在滑块旁边。"""

    saved = Signal(str, str)

    def __init__(self, task: Task) -> None:
        super().__init__(
            None,
            Qt.Popup
            | Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.NoDropShadowWindowHint,
        )
        self.task = task
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.setFixedWidth(320)
        self.setWindowOpacity(0.0)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 26, 32, 34)
        layout.setSpacing(10)

        header = QHBoxLayout()
        header.setSpacing(10)
        header.addWidget(JellyBadge(QColor(task.color), 34))
        title = QLabel("编辑任务")
        title.setFont(theme.body_font(15, True))
        title.setStyleSheet(f"color: {theme.INK.name()}; background: transparent;")
        header.addWidget(title)
        header.addStretch(1)
        layout.addLayout(header)

        self.edit = QLineEdit(task.text)
        self.edit.setFixedHeight(40)
        self.edit.setFont(theme.body_font(13))
        self.edit.setMaxLength(60)
        self.edit.setStyleSheet(
            f"""
            QLineEdit {{
                background: {theme.CARD_INNER.name()};
                border: 1.6px solid {theme.CARD_EDGE.name()};
                border-radius: 11px;
                padding: 0 10px;
                color: {theme.INK.name()};
                selection-background-color: {theme.PINK_SOFT.name()};
                selection-color: {theme.INK.name()};
            }}
            QLineEdit:focus {{ border: 1.8px solid {theme.PINK.name()}; }}
            """
        )
        layout.addWidget(self.edit)

        hint = QLabel("改个名字，回车保存；Esc 放弃")
        hint.setFont(theme.body_font(10))
        hint.setStyleSheet(f"color: {theme.INK_SOFT.name()}; background: transparent;")
        layout.addWidget(hint)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        save = CandyButton("保存", "sticker", height=40, radius=13, font_px=12, tone=theme.MINT)
        cancel = CandyButton("取消", "sticker", height=40, radius=13, font_px=12, tone=theme.INK_SOFT)
        actions.addWidget(save, 1)
        actions.addWidget(cancel, 1)
        layout.addLayout(actions)

        save.clicked.connect(self._save)
        cancel.clicked.connect(self.close)
        self.edit.returnPressed.connect(self._save)

        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setDuration(150)
        self._fade.setEasingCurve(QEasingCurve.OutCubic)
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._fade.stop()
        self._fade.start()
        self.edit.setFocus()
        self.edit.selectAll()

    def _save(self) -> None:
        text = self.edit.text().strip()
        if not text:
            self.edit.setFocus()
            return
        self.saved.emit(self.task.id, text)
        self.close()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape:
            self.close()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event) -> None:
        _paint_popover_card(self)


class Overlay(QWidget):
    stateChanged = Signal()

    STATE_VISIBLE = "visible"
    STATE_STOWING = "stowing"
    STATE_STOWED = "stowed"
    STATE_RELEASING = "releasing"

    def __init__(self, store: TaskStore) -> None:
        super().__init__(
            None,
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setCursor(Qt.PointingHandCursor)

        self.store = store
        self._bodies: dict[str, BubbleBody] = {}
        self._particles: list[Particle] = []
        self._rings: list[Ring] = []
        self._press_id: str | None = None
        self._popover: QWidget | None = None
        self._last_region = QRegion()
        self._save_acc = 0.0
        self._mask_acc = 0.0

        self._state = self.STATE_VISIBLE
        self._phase = ""
        self._phase_t0 = 0.0
        self._square_visible = False
        self._square_pos = QPointF(SQUARE_OFFSCREEN)
        self._square_target = QPointF(SQUARE_MARGIN, SQUARE_MARGIN)
        self._dot_radius = DOT_RADIUS
        self._slot_offsets: dict[str, QPointF] = {}
        self._stow_from: dict[str, QPointF] = {}
        self._stow_radius: dict[str, float] = {}
        self._scatter_from: dict[str, QPointF] = {}
        self._release_targets: dict[str, QPointF] = {}
        self._pending_tasks: list[Task] = []

        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            self.setGeometry(screen.availableGeometry())
        else:
            self.setGeometry(0, 0, 1280, 800)

        self._clock = QElapsedTimer()
        self._clock.start()
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

        store.taskAdded.connect(self._on_task_added)
        store.taskRemoved.connect(self._on_task_removed)
        store.taskCompleted.connect(self._on_task_removed)

        for task in store.active_tasks:
            self._spawn_body(task, initial=True)

    # ---------- 状态 ----------

    @property
    def stow_state(self) -> str:
        return self._state

    def stow(self) -> None:
        """收纳：方形滑入（小球照常滑动），小球边飞入方形边收成纯色小圆片，方形再滑走。"""
        if self._state != self.STATE_VISIBLE or not self._bodies:
            return
        if self._popover is not None:
            self._popover.close()
        self._particles.clear()
        self._rings.clear()
        self._press_id = None
        self._state = self.STATE_STOWING
        self._phase = "square_in"
        self._phase_t0 = time.monotonic()
        self._square_visible = True
        self._square_pos = QPointF(SQUARE_OFFSCREEN)
        self._square_target = QPointF(SQUARE_MARGIN, SQUARE_MARGIN)
        self._dot_radius = DOT_RADIUS
        for body in self._bodies.values():
            body.hover = 0.0
            body.detail = 1.0
            body.anim_radius = None
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._timer.start()
        self._refresh_mask()
        self.update()
        self.stateChanged.emit()

    def release(self) -> None:
        """释放：方形带着小圆片滑入，小圆片飞向屏幕各处并逐渐恢复成完整小球。"""
        if self._state != self.STATE_STOWED or not self._bodies:
            return
        self._state = self.STATE_RELEASING
        self._phase = "release_in"
        self._phase_t0 = time.monotonic()
        self._square_visible = True
        self._square_pos = QPointF(SQUARE_OFFSCREEN)
        self._square_target = QPointF(SQUARE_MARGIN, SQUARE_MARGIN)
        self._layout_slots()
        for body in self._bodies.values():
            offset = self._slot_offsets.get(body.task.id, QPointF())
            body.scale = 1.0
            body.spawn_time = 1.0
            body.hover = 0.0
            body.anim_radius = self._dot_radius
            body.detail = 0.0
            body.x = self._square_pos.x() + offset.x()
            body.y = self._square_pos.y() + offset.y()
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._timer.start()
        self._refresh_mask()
        self.update()
        self.stateChanged.emit()

    # ---------- 数据同步 ----------

    def _spawn_body(self, task: Task, initial: bool = False) -> None:
        width = max(1, self.width())
        height = max(1, self.height())
        radius = BUBBLE_RADIUS
        margin = radius + 10
        if (
            task.x > 0
            and task.y > 0
            and margin < task.x < width - margin
            and margin < task.y < height - margin
        ):
            x, y = task.x, task.y
        else:
            x = random.uniform(margin, max(margin + 1, width - margin))
            y = random.uniform(margin, max(margin + 1, height - margin))
        body = BubbleBody(
            task,
            x,
            y,
            radius,
            speed=pick_speed([item.speed for item in self._bodies.values()]),
        )
        body.detail = 1.0
        body.anim_radius = None
        if initial:
            body.spawn_time = 1.0
            body.scale = 1.0
        self._bodies[task.id] = body
        if not initial:
            self._rings.append(
                Ring(x, y, radius * 0.7, 0.0, 0.5, QColor(task.color), 3.0)
            )

    def _spawn_stowed_body(self, task: Task) -> None:
        body = BubbleBody(
            task,
            SQUARE_OFFSCREEN.x(),
            SQUARE_OFFSCREEN.y(),
            BUBBLE_RADIUS,
            speed=pick_speed([item.speed for item in self._bodies.values()]),
        )
        body.scale = 1.0
        body.spawn_time = 1.0
        body.detail = 0.0
        body.anim_radius = self._dot_radius
        body.vx = 0.0
        body.vy = 0.0
        self._bodies[task.id] = body

    def _on_task_added(self, task: Task) -> None:
        if self._state == self.STATE_VISIBLE:
            self._spawn_body(task)
        elif self._state == self.STATE_STOWED:
            self._spawn_stowed_body(task)
        else:
            self._pending_tasks.append(task)

    def _on_task_removed(self, task_id: str) -> None:
        self._pending_tasks = [
            task for task in self._pending_tasks if task.id != task_id
        ]
        body = self._bodies.pop(task_id, None)
        if body is not None and self._state == self.STATE_VISIBLE:
            self._burst(body)
        if self._popover is not None and self._popover.task.id == task_id:
            self._popover.close()
        self._refresh_mask()
        self.update()

    def _burst(self, body: BubbleBody) -> None:
        center = body.visual_center()
        base = QColor(body.task.color)
        palette = [base, theme.shade(base, 0.36), QColor("#FFFFFF"), theme.LEMON]
        for _ in range(28):
            angle = random.uniform(0.0, math.tau)
            speed = random.uniform(55.0, 235.0)
            self._particles.append(
                Particle(
                    x=center.x(),
                    y=center.y(),
                    vx=math.cos(angle) * speed,
                    vy=math.sin(angle) * speed - 45.0,
                    life=0.0,
                    max_life=random.uniform(0.42, 0.85),
                    size=random.uniform(2.0, 5.0),
                    color=random.choice(palette),
                )
            )
        self._rings.append(
            Ring(center.x(), center.y(), body.radius * 0.85, 0.0, 0.45, base, 3.4)
        )

    # ---------- 动画循环 ----------

    def _tick(self, now: float | None = None) -> None:
        if now is None:
            now = time.monotonic()
        dt = self._clock.restart() / 1000.0
        if dt <= 0:
            dt = 0.016
        dt = min(dt, 0.05)

        if self._state in (self.STATE_STOWING, self.STATE_RELEASING):
            self._tick_transition(now, dt)
            self._refresh_mask()
            self.update()
            return
        if self._state == self.STATE_STOWED:
            return

        bounds = QRectF(0, 0, self.width(), self.height())
        cursor = self.mapFromGlobal(QCursor.pos())

        hover_id = None
        for body in self._bodies.values():
            if body.hit(cursor):
                hover_id = body.task.id
                break

        frozen_id = self._popover.task.id if self._popover is not None else None
        peers = list(self._bodies.values())
        for body in peers:
            if body.task.id == frozen_id:
                body.hover += (1.0 - body.hover) * min(1.0, dt * 12.0)
                continue
            body.step(dt, bounds, peers, body.task.id == hover_id)

        for particle in self._particles:
            particle.life += dt
            particle.vy += 300.0 * dt
            particle.x += particle.vx * dt
            particle.y += particle.vy * dt
        self._particles = [
            particle
            for particle in self._particles
            if particle.life < particle.max_life
        ]

        for ring in self._rings:
            ring.life += dt
            ring.radius += 165.0 * dt
        self._rings = [ring for ring in self._rings if ring.life < ring.max_life]

        self._save_acc += dt
        if self._save_acc > 8.0:
            self._save_acc = 0.0
            for body in self._bodies.values():
                self.store.set_position(body.task.id, body.x, body.y)
            self.store.save()

        self._mask_acc += dt
        if self._mask_acc >= 0.05:
            self._mask_acc = 0.0
            self._refresh_mask()
        self.update()

    def _tick_transition(self, now: float, dt: float) -> None:
        t = max(0.0, now - self._phase_t0)
        if self._state == self.STATE_STOWING:
            if self._phase == "square_in":
                p = _ease_out_cubic(min(1.0, t / 0.5))
                self._square_pos = _lerp_point(
                    QPointF(SQUARE_OFFSCREEN), self._square_target, p
                )
                bounds = QRectF(0, 0, self.width(), self.height())
                peers = list(self._bodies.values())
                for body in peers:
                    body.step(dt, bounds, peers, False)
                if t >= 0.5:
                    self._layout_slots()
                    self._phase = "gather"
                    self._phase_t0 = now
                    self._stow_from = {
                        body.task.id: QPointF(body.x, body.y)
                        for body in self._bodies.values()
                    }
                    self._stow_radius = {
                        body.task.id: body.draw_radius
                        for body in self._bodies.values()
                    }
            elif self._phase == "gather":
                p = _ease_in_out(min(1.0, t / 0.5))
                for body in self._bodies.values():
                    offset = self._slot_offsets.get(body.task.id)
                    if offset is None:
                        continue
                    start = self._stow_from.get(
                        body.task.id, QPointF(body.x, body.y)
                    )
                    target = self._square_target + offset
                    body.x = start.x() + (target.x() - start.x()) * p
                    body.y = start.y() + (target.y() - start.y()) * p
                    start_radius = self._stow_radius.get(body.task.id, body.radius)
                    body.anim_radius = (
                        start_radius + (self._dot_radius - start_radius) * p
                    )
                    body.detail = 1.0 - p
                if t >= 0.5:
                    for body in self._bodies.values():
                        offset = self._slot_offsets.get(body.task.id)
                        if offset is not None:
                            body.x = self._square_target.x() + offset.x()
                            body.y = self._square_target.y() + offset.y()
                        body.anim_radius = self._dot_radius
                        body.detail = 0.0
                    self._phase = "out"
                    self._phase_t0 = now
            elif self._phase == "out":
                p = _ease_in_cubic(min(1.0, t / 0.5))
                self._square_pos = _lerp_point(
                    self._square_target, QPointF(SQUARE_OFFSCREEN), p
                )
                for body in self._bodies.values():
                    offset = self._slot_offsets.get(body.task.id)
                    if offset is not None:
                        body.x = self._square_pos.x() + offset.x()
                        body.y = self._square_pos.y() + offset.y()
                if t >= 0.5:
                    self._finish_stow()
        else:
            if self._phase == "release_in":
                p = _ease_out_cubic(min(1.0, t / 0.5))
                self._square_pos = _lerp_point(
                    QPointF(SQUARE_OFFSCREEN), self._square_target, p
                )
                for body in self._bodies.values():
                    offset = self._slot_offsets.get(body.task.id, QPointF())
                    body.x = self._square_pos.x() + offset.x()
                    body.y = self._square_pos.y() + offset.y()
                    body.anim_radius = self._dot_radius
                    body.detail = 0.0
                if t >= 0.5:
                    self._scatter_from = {
                        body.task.id: QPointF(body.x, body.y)
                        for body in self._bodies.values()
                    }
                    targets = self._make_release_targets(len(self._bodies))
                    self._release_targets = {
                        body.task.id: targets[i]
                        for i, body in enumerate(self._bodies.values())
                    }
                    self._phase = "scatter"
                    self._phase_t0 = now
            elif self._phase == "scatter":
                p = _ease_in_out(min(1.0, t / 0.5))
                for body in self._bodies.values():
                    start = self._scatter_from.get(
                        body.task.id, QPointF(body.x, body.y)
                    )
                    target = self._release_targets.get(body.task.id, start)
                    body.x = start.x() + (target.x() - start.x()) * p
                    body.y = start.y() + (target.y() - start.y()) * p
                    body.anim_radius = (
                        self._dot_radius
                        + (BUBBLE_RADIUS - self._dot_radius) * p
                    )
                    body.detail = p
                if t >= 0.5:
                    self._finish_scatter(now)
            elif self._phase == "release_out":
                p = _ease_in_cubic(min(1.0, t / 0.5))
                self._square_pos = _lerp_point(
                    self._square_target, QPointF(SQUARE_OFFSCREEN), p
                )
                bounds = QRectF(0, 0, self.width(), self.height())
                peers = list(self._bodies.values())
                for body in peers:
                    body.step(dt, bounds, peers, False)
                if t >= 0.5:
                    self._finish_release()

    def _layout_slots(self) -> None:
        count = max(1, len(self._bodies))
        cols = max(1, math.ceil(math.sqrt(count)))
        rows = max(1, math.ceil(count / cols))
        inner = SQUARE_SIZE - 24.0
        cell = inner / max(cols, rows)
        self._dot_radius = min(DOT_RADIUS, cell * 0.30)
        grid_w = cols * cell
        grid_h = rows * cell
        left = (SQUARE_SIZE - grid_w) / 2.0
        top = (SQUARE_SIZE - grid_h) / 2.0
        self._slot_offsets = {}
        for i, body in enumerate(self._bodies.values()):
            col = i % cols
            row = i // cols
            self._slot_offsets[body.task.id] = QPointF(
                left + (col + 0.5) * cell,
                top + (row + 0.5) * cell,
            )

    def _make_release_targets(self, count: int) -> list[QPointF]:
        width = max(1, self.width())
        height = max(1, self.height())
        margin = BUBBLE_RADIUS + 24.0
        cols = max(1, math.ceil(math.sqrt(count)))
        rows = max(1, math.ceil(count / cols))
        cell_w = max(1.0, (width - 2.0 * margin) / cols)
        cell_h = max(1.0, (height - 2.0 * margin) / rows)
        max_x = max(margin, width - margin)
        max_y = max(margin, height - margin)
        targets: list[QPointF] = []
        for i in range(count):
            col = i % cols
            row = i // cols
            x = margin + (col + 0.5) * cell_w
            y = margin + (row + 0.5) * cell_h
            x += random.uniform(-0.18, 0.18) * cell_w
            y += random.uniform(-0.18, 0.18) * cell_h
            targets.append(
                QPointF(
                    max(margin, min(max_x, x)),
                    max(margin, min(max_y, y)),
                )
            )
        random.shuffle(targets)
        return targets

    def _finish_stow(self) -> None:
        self._state = self.STATE_STOWED
        self._phase = ""
        self._square_visible = False
        self._square_pos = QPointF(SQUARE_OFFSCREEN)
        for task in self._pending_tasks:
            self._spawn_stowed_body(task)
        self._pending_tasks.clear()
        self._timer.stop()
        self._refresh_mask()
        self.update()
        self.stateChanged.emit()

    def _finish_scatter(self, now: float) -> None:
        for body in self._bodies.values():
            target = self._release_targets.get(body.task.id)
            if target is not None:
                body.x = target.x()
                body.y = target.y()
            body.anim_radius = None
            body.detail = 1.0
            body.scale = 1.0
            body.spawn_time = 1.0
            body.hover = 0.0
            angle = random.uniform(0.0, math.tau)
            body.speed = pick_speed(
                [peer.speed for peer in self._bodies.values() if peer is not body]
            )
            body.vx = math.cos(angle) * body.speed
            body.vy = math.sin(angle) * body.speed
        self._phase = "release_out"
        self._phase_t0 = now

    def _finish_release(self) -> None:
        self._state = self.STATE_VISIBLE
        self._phase = ""
        self._square_visible = False
        self._square_pos = QPointF(SQUARE_OFFSCREEN)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, False)
        for task in self._pending_tasks:
            self._spawn_body(task)
        self._pending_tasks.clear()
        self._refresh_mask()
        self.update()
        self.stateChanged.emit()

    # ---------- 遮罩与绘制 ----------

    def _refresh_mask(self) -> None:
        if self._state == self.STATE_STOWED:
            if self._last_region != QRegion():
                self._last_region = QRegion()
                self.setMask(self._last_region)
            return

        region = QRegion()
        if self._square_visible:
            margin = 14
            region = region.united(
                QRegion(
                    int(self._square_pos.x()) - margin,
                    int(self._square_pos.y()) - margin,
                    int(SQUARE_SIZE) + margin * 2,
                    int(SQUARE_SIZE) + margin * 2,
                )
            )
        for body in self._bodies.values():
            center = body.visual_center()
            hover = body.hover if self._state == self.STATE_VISIBLE else 0.0
            scale = (1.0 + 0.055 * hover) if self._state == self.STATE_VISIBLE else 1.0
            radius = body.draw_radius * scale
            radius += BUBBLE_PAD if body.detail > 0.5 else 6.0
            radius += 4.0
            region = region.united(
                QRegion(
                    int(center.x() - radius),
                    int(center.y() - radius),
                    int(radius * 2) + 2,
                    int(radius * 2) + 2,
                    QRegion.Ellipse,
                )
            )
        for particle in self._particles:
            size = int(particle.size) + 4
            region = region.united(
                QRegion(
                    int(particle.x) - size,
                    int(particle.y) - size,
                    size * 2,
                    size * 2,
                )
            )
        for ring in self._rings:
            radius = int(ring.radius) + 6
            region = region.united(
                QRegion(
                    int(ring.x) - radius,
                    int(ring.y) - radius,
                    radius * 2,
                    radius * 2,
                )
            )
        if region != self._last_region:
            self._last_region = region
            self.setMask(region)

    def _paint_square(self, painter: QPainter) -> None:
        rect = QRectF(
            self._square_pos.x(),
            self._square_pos.y(),
            SQUARE_SIZE,
            SQUARE_SIZE,
        )
        theme.paint_soft_shadow(painter, rect, 18, spread=12, alpha=80)
        painter.setBrush(QColor("#FFFDF9"))
        painter.setPen(QPen(theme.CARD_EDGE, 1.5))
        painter.drawRoundedRect(rect, 18, 18)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 210), 1.0))
        painter.drawRoundedRect(rect.adjusted(1.6, 1.6, -1.6, -1.6), 16, 16)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        if self._square_visible:
            self._paint_square(painter)

        for body in self._bodies.values():
            base = QColor(body.task.color)
            pressed = (
                1.0
                if body.task.id == self._press_id
                and self._state == self.STATE_VISIBLE
                else 0.0
            )
            hover = body.hover if self._state == self.STATE_VISIBLE else 0.0
            scale = 1.0 + 0.055 * hover - 0.05 * pressed
            theme.paint_jelly(
                painter,
                body.visual_center(),
                body.draw_radius * scale,
                base,
                text=body.task.text,
                hover=hover,
                press=pressed,
                detail=body.detail,
            )

        painter.setBrush(Qt.NoBrush)
        for ring in self._rings:
            t = min(1.0, ring.life / max(0.001, ring.max_life))
            color = theme.with_alpha(ring.color, int(150 * (1.0 - t)))
            painter.setPen(QPen(color, max(0.6, ring.width * (1.0 - t) + 0.4)))
            painter.drawEllipse(QPointF(ring.x, ring.y), ring.radius, ring.radius)

        painter.setPen(Qt.NoPen)
        for particle in self._particles:
            t = min(1.0, particle.life / max(0.001, particle.max_life))
            alpha = int(255 * (1.0 - t) ** 1.3)
            painter.setBrush(theme.with_alpha(particle.color, alpha))
            size = particle.size * (1.0 - t * 0.45)
            painter.drawEllipse(QPointF(particle.x, particle.y), size, size)

    # ---------- 鼠标交互 ----------

    def mousePressEvent(self, event) -> None:
        if self._state != self.STATE_VISIBLE:
            event.ignore()
            return
        if event.button() == Qt.LeftButton:
            position = event.position()
            for body in self._bodies.values():
                if body.hit(position):
                    self._press_id = body.task.id
                    self.update()
                    return
            event.ignore()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._state != self.STATE_VISIBLE:
            event.ignore()
            return
        if event.button() == Qt.LeftButton and self._press_id is not None:
            body = self._bodies.get(self._press_id)
            self._press_id = None
            if body is not None and body.hit(event.position()):
                self._open_popover(body)
            self.update()
            return
        super().mouseReleaseEvent(event)

    def _open_popover(self, body: BubbleBody) -> None:
        if self._state != self.STATE_VISIBLE:
            return
        if self._popover is not None:
            self._popover.close()
        popover = CompletePopover(body.task)
        popover.completed.connect(self.store.complete)
        popover.cancelled.connect(self.store.delete)
        popover.editRequested.connect(self._open_editor)
        popover.destroyed.connect(lambda *_, target=popover: self._clear_popover(target))
        self._show_popover(popover, body)

    def _open_editor(self, task_id: str) -> None:
        """在滑块旁边弹出编辑小窗。"""
        if self._state != self.STATE_VISIBLE:
            return
        body = self._bodies.get(task_id)
        if body is None:
            return
        if self._popover is not None:
            self._popover.close()
        editor = EditPopover(body.task)
        editor.saved.connect(self._apply_edit)
        editor.destroyed.connect(lambda *_, target=editor: self._clear_popover(target))
        self._show_popover(editor, body)

    def _apply_edit(self, task_id: str, text: str) -> None:
        self.store.rename(task_id, text)
        body = self._bodies.get(task_id)
        if body is not None:
            body.task.text = text
        self.update()

    def _show_popover(self, popover: QWidget, body: BubbleBody) -> None:
        popover.adjustSize()

        global_center = self.mapToGlobal(body.visual_center().toPoint())
        screen = QGuiApplication.screenAt(global_center) or QGuiApplication.primaryScreen()
        available = screen.availableGeometry()
        width, height = popover.width(), popover.height()
        gap = int(body.radius) + 18
        x = global_center.x() + gap
        if x + width > available.right() - 8:
            x = global_center.x() - gap - width
        x = max(available.left() + 8, min(x, available.right() - width - 8))
        y = global_center.y() - height // 2
        y = max(available.top() + 8, min(y, available.bottom() - height - 8))
        popover.move(int(x), int(y))
        self._popover = popover
        popover.show()
        popover.raise_()

    def _clear_popover(self, popover: QWidget) -> None:
        if self._popover is popover:
            self._popover = None

    # ---------- 退出 ----------

    def save_positions(self) -> None:
        if self._state in (self.STATE_STOWING, self.STATE_STOWED):
            return
        for body in self._bodies.values():
            self.store.set_position(body.task.id, body.x, body.y)
        self.store.save()

    def closeEvent(self, event) -> None:
        if self._popover is not None:
            self._popover.close()
        self._timer.stop()
        super().closeEvent(event)
