"""小球的直线运动与屏幕边缘反弹。

每颗球沿固定方向直线移动，撞到屏幕边界就做镜像反弹；
反弹时速度大小会换成区间内的另一个随机值，所以每颗球的速度
既在开始时尽量互不相同，也会在每次撞墙后产生变化。
"""
from __future__ import annotations

import math
import random

from PySide6.QtCore import QPointF, QRectF

from .models import Task

BUBBLE_RADIUS = 33.0  # 原来是 47，按需求缩到 70%
BUBBLE_PAD = 14.0
SPEED_MIN = 74.0
SPEED_MAX = 152.0


def _ease_out_back(t: float) -> float:
    t = max(0.0, min(1.0, t))
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * (t - 1.0) ** 3 + c1 * (t - 1.0) ** 2


def pick_speed(avoid: list[float]) -> float:
    """在速度区间里挑一个和已有速度尽量拉开差距的值。

    把已有速度当成隔板，挑出最大的空隙，再在空隙中间取一个随机值，
    这样屏幕上同时有多颗球时，速度会尽量均匀地铺开。
    """
    values = sorted(value for value in avoid if SPEED_MIN <= value <= SPEED_MAX)
    if not values:
        return random.uniform(SPEED_MIN, SPEED_MAX)
    edges = [SPEED_MIN - 1.0] + values + [SPEED_MAX + 1.0]
    start = SPEED_MIN
    best_gap = -1.0
    for left, right in zip(edges, edges[1:]):
        gap = right - left
        if gap > best_gap:
            best_gap, start = gap, left
    gap = max(1.0, min(best_gap, SPEED_MAX - SPEED_MIN))
    low = max(SPEED_MIN, start + gap * 0.18)
    high = min(SPEED_MAX, start + gap * 0.82)
    if high <= low:
        return max(SPEED_MIN, min(SPEED_MAX, start + gap * 0.5))
    return random.uniform(low, high)


class BubbleBody:
    def __init__(
        self,
        task: Task,
        x: float,
        y: float,
        radius: float = BUBBLE_RADIUS,
        speed: float | None = None,
    ) -> None:
        self.task = task
        self.radius = radius
        self.x = x
        self.y = y
        self.speed = speed if speed is not None else pick_speed([])
        angle = random.uniform(0.0, math.tau)
        self.vx = math.cos(angle) * self.speed
        self.vy = math.sin(angle) * self.speed
        self.hover = 0.0
        self.scale = 0.0
        self.spawn_time = 0.0
        self.detail = 1.0
        self.anim_radius: float | None = None

    @property
    def draw_radius(self) -> float:
        if self.anim_radius is not None:
            return self.anim_radius
        return self.radius * max(0.05, self.scale)

    def visual_center(self) -> QPointF:
        return QPointF(self.x, self.y)

    def hit(self, point: QPointF) -> bool:
        dx = point.x() - self.x
        dy = point.y() - self.y
        return dx * dx + dy * dy <= (self.draw_radius + 3.0) ** 2

    def step(self, dt: float, bounds: QRectF, peers: list["BubbleBody"], hovered: bool) -> None:
        self.spawn_time += dt
        self.scale = _ease_out_back(self.spawn_time / 0.45)
        target = 1.0 if hovered else 0.0
        self.hover += (target - self.hover) * min(1.0, dt * 12.0)

        self.x += self.vx * dt
        self.y += self.vy * dt

        margin = self.radius + 6.0
        min_x = bounds.left() + margin
        max_x = bounds.right() - margin
        min_y = bounds.top() + margin
        max_y = bounds.bottom() - margin

        bounced = False
        if self.x <= min_x:
            self.x = min_x
            self.vx = abs(self.vx)
            bounced = True
        elif self.x >= max_x:
            self.x = max_x
            self.vx = -abs(self.vx)
            bounced = True
        if self.y <= min_y:
            self.y = min_y
            self.vy = abs(self.vy)
            bounced = True
        elif self.y >= max_y:
            self.y = max_y
            self.vy = -abs(self.vy)
            bounced = True

        if bounced:
            angle = math.atan2(self.vy, self.vx)
            others = [peer.speed for peer in peers if peer is not self]
            self.speed = pick_speed(others + [self.speed])
            self.vx = math.cos(angle) * self.speed
            self.vy = math.sin(angle) * self.speed
