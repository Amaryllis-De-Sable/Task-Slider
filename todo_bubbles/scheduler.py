"""闹钟计划调度器：定时检查是否有计划到点需要生成待办。"""
from __future__ import annotations

from PySide6.QtCore import QObject, QTimer

from .models import TaskStore

CHECK_INTERVAL_MS = 20_000


class Scheduler(QObject):
    def __init__(self, store: TaskStore, parent: QObject | None = None) -> None:
        super().__init__(parent if parent is not None else store)
        self._store = store
        self._timer = QTimer(self)
        self._timer.setInterval(CHECK_INTERVAL_MS)
        self._timer.timeout.connect(self.check)

    def start(self) -> None:
        self._timer.start()
        # 启动后稍等界面就绪，再补上今天已经到点的计划
        QTimer.singleShot(1200, self.check)

    def check(self) -> None:
        self._store.run_due_rules()
