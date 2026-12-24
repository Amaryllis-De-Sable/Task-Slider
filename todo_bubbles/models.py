"""任务、闹钟计划与本地持久化。

数据默认保存在 %APPDATA%/TodoBubbles/tasks.json；
设置环境变量 TODO_BUBBLES_DATA 可以指定其他目录（便于测试）。

文件格式（version 2）::

    {"version": 2, "tasks": [...], "rules": [...]}

旧版只有 tasks 的文件也能直接读取。
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, time as clock_time
from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QColor

from . import theme

WEEKDAY_SHORT = ["一", "二", "三", "四", "五", "六", "日"]

REPEAT_KINDS = ("once_at", "daily", "workdays", "weekends", "weekly", "monthly")


def _project_root() -> Path | None:
    """从 sys.executable 推断项目根目录（兼容源码运行与 dist 打包运行）。"""
    try:
        return Path(sys.executable).resolve().parents[2]
    except (OSError, IndexError):
        return None


def _candidate_dirs() -> list[Path]:
    candidates: list[Path] = []
    override = os.environ.get("TODO_BUBBLES_DATA")
    if override:
        candidates.append(Path(override))
    root = _project_root()
    if root is not None and ((root / "todo_bubbles").is_dir() or (root / "app.py").is_file()):
        # 固定放在项目目录下、dist 之外；重新打包不会删除这里
        candidates.append(root / "data")
    appdata = os.environ.get("APPDATA")
    if appdata:
        candidates.append(Path(appdata) / "TodoBubbles")
    local = os.environ.get("LOCALAPPDATA")
    if local:
        candidates.append(Path(local) / "TodoBubbles")
    candidates.append(Path.home() / ".todobubbles")
    candidates.append(Path(tempfile.gettempdir()) / "TodoBubbles")
    return candidates


def _legacy_dirs() -> list[Path]:
    """额外检查旧版本可能写过的数据目录，用于一次性迁移。"""
    dirs = list(_candidate_dirs())
    try:
        dirs.append(Path(sys.executable).resolve().parent / "TodoBubblesData")
    except OSError:
        pass
    root = _project_root()
    if root is not None:
        dirs.append(root / "TodoBubblesData")
        dirs.append(root / "dist" / "Task Slider" / "TodoBubblesData")
    return dirs


def data_dir() -> Path:
    """按顺序挑选一个真正可写的数据目录，避免个别目录被系统拒绝时直接崩溃。"""
    candidates = _candidate_dirs()
    for base in candidates:
        try:
            base.mkdir(parents=True, exist_ok=True)
            probe = base / ".write_check"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
            return base
        except OSError:
            continue
    return candidates[-1]


def _normalized_text(text: str) -> str:
    return " ".join(str(text).split())[:60]


def _dated_text(text: str, day: date) -> str:
    """给闹钟生成的待办加上 -MMDD 后缀，同时保证总长度不超过 60。"""
    suffix = f"-{day:%m%d}"
    base = _normalized_text(text)
    return base[: max(0, 60 - len(suffix))] + suffix


def _clock_text(hour: int, minute: int) -> str:
    return f"{hour:02d}:{minute:02d}"


def _human_when(moment: datetime, now: datetime) -> str:
    days = (moment.date() - now.date()).days
    if days == 0:
        prefix = "今天"
    elif days == 1:
        prefix = "明天"
    elif 0 < days < 7:
        prefix = "周" + WEEKDAY_SHORT[moment.weekday()]
    elif moment.year == now.year:
        prefix = f"{moment.month}月{moment.day}日"
    else:
        prefix = f"{moment.year}年{moment.month}月{moment.day}日"
    return f"{prefix} {moment:%H:%M}"


@dataclass
class Task:
    id: str
    text: str
    color: str
    created_at: float
    x: float = -1.0
    y: float = -1.0
    completed_at: float = 0.0

    @classmethod
    def from_dict(cls, raw: dict) -> "Task | None":
        try:
            text = str(raw.get("text", "")).strip()
            if not text:
                return None
            return cls(
                id=str(raw.get("id") or uuid.uuid4().hex),
                text=text,
                color=str(raw.get("color") or theme.BUBBLE_COLORS[0].name()),
                created_at=float(raw.get("created_at") or time.time()),
                x=float(raw.get("x", -1.0)),
                y=float(raw.get("y", -1.0)),
                completed_at=float(raw.get("completed_at") or 0.0),
            )
        except (TypeError, ValueError):
            return None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "text": self.text,
            "color": self.color,
            "created_at": self.created_at,
            "x": round(self.x, 1),
            "y": round(self.y, 1),
            "completed_at": round(self.completed_at, 3),
        }


@dataclass
class Rule:
    """像手机闹钟一样的重复计划：到点自动生成一条待办。"""

    id: str
    text: str
    color: str
    repeat: str = "daily"
    hour: int = 9
    minute: int = 0
    weekdays: list[int] = field(default_factory=list)
    monthdays: list[int] = field(default_factory=list)
    at: float = 0.0
    last_generated: str = ""
    created_at: float = 0.0

    # ---------- 序列化 ----------

    @classmethod
    def from_dict(cls, raw: dict) -> "Rule | None":
        try:
            text = str(raw.get("text", "")).strip()
            repeat = str(raw.get("repeat") or "")
            if not text or repeat not in REPEAT_KINDS:
                return None
            weekdays = sorted(
                {
                    int(day)
                    for day in raw.get("weekdays") or []
                    if isinstance(day, (int, float)) and 0 <= int(day) <= 6
                }
            )
            monthdays = sorted(
                {
                    int(day)
                    for day in raw.get("monthdays") or []
                    if isinstance(day, (int, float)) and 1 <= int(day) <= 31
                }
            )
            return cls(
                id=str(raw.get("id") or uuid.uuid4().hex),
                text=text,
                color=str(raw.get("color") or theme.BUBBLE_COLORS[0].name()),
                repeat=repeat,
                hour=max(0, min(23, int(raw.get("hour", 9)))),
                minute=max(0, min(59, int(raw.get("minute", 0)))),
                weekdays=weekdays,
                monthdays=monthdays,
                at=float(raw.get("at") or 0.0),
                last_generated=str(raw.get("last_generated") or ""),
                created_at=float(raw.get("created_at") or time.time()),
            )
        except (TypeError, ValueError):
            return None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "text": self.text,
            "color": self.color,
            "repeat": self.repeat,
            "hour": self.hour,
            "minute": self.minute,
            "weekdays": list(self.weekdays),
            "monthdays": list(self.monthdays),
            "at": self.at,
            "last_generated": self.last_generated,
            "created_at": self.created_at,
        }

    # ---------- 计划计算 ----------

    def matches(self, day: date) -> bool:
        if self.repeat == "once_at":
            return datetime.fromtimestamp(self.at).date() == day if self.at else False
        if self.repeat == "daily":
            return True
        if self.repeat == "workdays":
            return day.weekday() < 5
        if self.repeat == "weekends":
            return day.weekday() >= 5
        if self.repeat == "weekly":
            return day.weekday() in self.weekdays
        if self.repeat == "monthly":
            return day.day in self.monthdays
        return False

    def next_run(self, now: datetime | None = None) -> datetime | None:
        now = now or datetime.now()
        if self.repeat == "once_at":
            if not self.at:
                return None
            moment = datetime.fromtimestamp(self.at)
            return moment if moment > now else None
        start = now.date()
        for offset in range(0, 400):
            day = date.fromordinal(start.toordinal() + offset)
            if not self.matches(day):
                continue
            moment = datetime.combine(day, clock_time(self.hour, self.minute))
            if moment > now:
                return moment
        return None

    def summary(self) -> str:
        hhmm = _clock_text(self.hour, self.minute)
        if self.repeat == "once_at":
            if not self.at:
                return "指定时间"
            return f"{datetime.fromtimestamp(self.at):%Y-%m-%d %H:%M} · 只出现一次"
        if self.repeat == "daily":
            return f"每天 {hhmm}"
        if self.repeat == "workdays":
            return f"每个工作日 {hhmm}"
        if self.repeat == "weekends":
            return f"每个周末 {hhmm}"
        if self.repeat == "weekly":
            days = "、".join(WEEKDAY_SHORT[day] for day in self.weekdays)
            return f"每周{days} {hhmm}" if days else f"每周 {hhmm}"
        if self.repeat == "monthly":
            days = "、".join(str(day) for day in self.monthdays)
            return f"每月 {days} 日 {hhmm}" if days else f"每月 {hhmm}"
        return hhmm

    def next_text(self, now: datetime | None = None) -> str:
        now = now or datetime.now()
        moment = self.next_run(now)
        if moment is None:
            return "已结束"
        return _human_when(moment, now)


class TaskStore(QObject):
    changed = Signal()
    taskAdded = Signal(object)
    taskRemoved = Signal(str)
    taskCompleted = Signal(str)
    rulesChanged = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._tasks: list[Task] = []
        self._rules: list[Rule] = []
        self._path = data_dir() / "tasks.json"
        self._migrate_legacy()
        self._load()
        if self._normalize_colors():
            self.save()
        self._backup("startup")

    # ---------- 读取 ----------

    @property
    def tasks(self) -> list[Task]:
        return list(self._tasks)

    @property
    def active_tasks(self) -> list[Task]:
        return [task for task in self._tasks if task.completed_at <= 0]

    @property
    def completed_tasks(self) -> list[Task]:
        return sorted(
            (task for task in self._tasks if task.completed_at > 0),
            key=lambda item: item.completed_at,
            reverse=True,
        )

    @property
    def rules(self) -> list[Rule]:
        return list(self._rules)

    def get(self, task_id: str) -> Task | None:
        for task in self._tasks:
            if task.id == task_id:
                return task
        return None

    def get_rule(self, rule_id: str) -> Rule | None:
        for rule in self._rules:
            if rule.id == rule_id:
                return rule
        return None

    def _migrate_legacy(self) -> None:
        """把旧版本放在 exe 目录等位置的 tasks.json 迁移到当前数据目录。"""
        if os.environ.get("TODO_BUBBLES_DATA") or self._path.exists():
            return
        primary = self._path.parent
        newest: Path | None = None
        newest_mtime = -1.0
        for base in _legacy_dirs():
            try:
                if base.resolve() == primary.resolve():
                    continue
                legacy = base / "tasks.json"
                if not legacy.is_file():
                    continue
                mtime = legacy.stat().st_mtime
            except OSError:
                continue
            if mtime > newest_mtime:
                newest, newest_mtime = legacy, mtime
        if newest is None:
            return
        try:
            data = newest.read_bytes()
            tmp = self._path.with_suffix(".tmp")
            tmp.write_bytes(data)
            os.replace(tmp, self._path)
        except OSError:
            pass

    def _backup(self, reason: str) -> None:
        """把当前数据文件复制到 backups/，保留最近 30 份。"""
        if not self._path.exists():
            return
        folder = self._path.parent / "backups"
        try:
            folder.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            target = folder / f"tasks-{stamp}-{reason}.json"
            if not target.exists():
                target.write_bytes(self._path.read_bytes())
            backups = sorted(
                folder.glob("tasks-*.json"),
                key=lambda item: item.stat().st_mtime,
                reverse=True,
            )
        except OSError:
            return
        for old in backups[30:]:
            try:
                old.unlink()
            except OSError:
                pass

    def _load(self) -> None:
        if not self._path.exists():
            return
        try:
            payload = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        raw_tasks = payload.get("tasks") if isinstance(payload, dict) else payload
        raw_rules = payload.get("rules") if isinstance(payload, dict) else []
        if isinstance(raw_tasks, list):
            tasks = []
            for raw in raw_tasks:
                if isinstance(raw, dict):
                    task = Task.from_dict(raw)
                    if task is not None:
                        tasks.append(task)
            tasks.sort(key=lambda item: item.created_at)
            self._tasks = tasks
        if isinstance(raw_rules, list):
            rules = []
            for raw in raw_rules:
                if isinstance(raw, dict):
                    rule = Rule.from_dict(raw)
                    if rule is not None:
                        rules.append(rule)
            rules.sort(key=lambda item: item.created_at)
            self._rules = rules

    def save(self) -> None:
        payload = {
            "version": 2,
            "tasks": [task.to_dict() for task in self._tasks],
            "rules": [rule.to_dict() for rule in self._rules],
        }
        tmp = self._path.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, self._path)
        except OSError:
            pass

    # ---------- 待办 ----------

    def _append_task(self, text: str, color: str) -> Task:
        task = Task(
            id=uuid.uuid4().hex,
            text=_normalized_text(text),
            color=color,
            created_at=time.time(),
        )
        self._tasks.append(task)
        return task

    def add(self, text: str, color: str | None = None) -> Task | None:
        text = _normalized_text(text)
        if not text:
            return None
        self._backup("add")
        task = self._append_task(text, color or self._next_color().name())
        self.save()
        self.taskAdded.emit(task)
        self.changed.emit()
        return task

    def rename(self, task_id: str, text: str) -> None:
        task = self.get(task_id)
        text = _normalized_text(text)
        if task is None or not text or task.text == text:
            return
        self._backup("edit")
        task.text = text
        self.save()
        self.changed.emit()

    def complete(self, task_id: str) -> None:
        task = self.get(task_id)
        if task is None or task.completed_at > 0:
            return
        self._backup("complete")
        task.completed_at = time.time()
        self.save()
        self.taskCompleted.emit(task_id)
        self.changed.emit()

    def delete(self, task_id: str) -> None:
        self._remove(task_id)

    def _remove(self, task_id: str) -> None:
        remaining = [task for task in self._tasks if task.id != task_id]
        if len(remaining) == len(self._tasks):
            return
        self._backup("delete")
        self._tasks = remaining
        self.save()
        self.taskRemoved.emit(task_id)
        self.changed.emit()

    def set_position(self, task_id: str, x: float, y: float) -> None:
        task = self.get(task_id)
        if task is not None:
            task.x = x
            task.y = y

    # ---------- 闹钟计划 ----------

    def add_rule(
        self,
        text: str,
        repeat: str,
        hour: int = 9,
        minute: int = 0,
        weekdays: list[int] | None = None,
        monthdays: list[int] | None = None,
        at: float = 0.0,
    ) -> Rule | None:
        text = _normalized_text(text)
        if not text or repeat not in REPEAT_KINDS:
            return None
        now = datetime.now()
        rule = Rule(
            id=uuid.uuid4().hex,
            text=text,
            color=self._next_color().name(),
            repeat=repeat,
            hour=max(0, min(23, int(hour))),
            minute=max(0, min(59, int(minute))),
            weekdays=sorted({int(day) for day in weekdays or [] if 0 <= int(day) <= 6}),
            monthdays=sorted({int(day) for day in monthdays or [] if 1 <= int(day) <= 31}),
            at=float(at or 0.0),
            created_at=time.time(),
        )
        # 今天的时间已经过了，就不补生成今天这一颗
        if (
            rule.repeat != "once_at"
            and rule.matches(now.date())
            and (now.hour, now.minute) >= (rule.hour, rule.minute)
        ):
            rule.last_generated = now.strftime("%Y-%m-%d")
        self._backup("rule")
        self._rules.append(rule)
        self.save()
        self.rulesChanged.emit()
        return rule

    def update_rule(
        self,
        rule_id: str,
        text: str,
        repeat: str,
        hour: int = 9,
        minute: int = 0,
        weekdays: list[int] | None = None,
        monthdays: list[int] | None = None,
        at: float = 0.0,
    ) -> None:
        rule = next((item for item in self._rules if item.id == rule_id), None)
        text = _normalized_text(text)
        if rule is None or not text or repeat not in REPEAT_KINDS:
            return
        self._backup("rule-edit")
        rule.text = text
        rule.repeat = repeat
        rule.hour = max(0, min(23, int(hour)))
        rule.minute = max(0, min(59, int(minute)))
        rule.weekdays = sorted(
            {int(day) for day in weekdays or [] if 0 <= int(day) <= 6}
        )
        rule.monthdays = sorted(
            {int(day) for day in monthdays or [] if 1 <= int(day) <= 31}
        )
        rule.at = float(at or 0.0)
        # 和新建时一致：今天的时间已经过了，就不补生成今天这一颗
        rule.last_generated = ""
        now = datetime.now()
        if (
            rule.repeat != "once_at"
            and rule.matches(now.date())
            and (now.hour, now.minute) >= (rule.hour, rule.minute)
        ):
            rule.last_generated = now.strftime("%Y-%m-%d")
        self.save()
        self.rulesChanged.emit()

    def delete_rule(self, rule_id: str) -> None:
        remaining = [rule for rule in self._rules if rule.id != rule_id]
        if len(remaining) == len(self._rules):
            return
        self._backup("rule-delete")
        self._rules = remaining
        self.save()
        self.rulesChanged.emit()

    def run_due_rules(self, now: datetime | None = None) -> list[Task]:
        """检查所有计划，返回这次新生成的待办。"""
        now = now or datetime.now()
        pending: list[tuple[Rule, date]] = []
        kept: list[Rule] = []
        rules_dirty = False

        for rule in self._rules:
            if rule.repeat == "once_at":
                if rule.at and now.timestamp() >= rule.at and not rule.last_generated:
                    pending.append((rule, datetime.fromtimestamp(rule.at).date()))
                    rule.last_generated = now.strftime("%Y-%m-%d %H:%M")
                    rules_dirty = True
                    continue  # 一次性计划生成后即移除
                kept.append(rule)
                continue

            if rule.matches(now.date()) and (now.hour, now.minute) >= (rule.hour, rule.minute):
                stamp = now.strftime("%Y-%m-%d")
                if rule.last_generated != stamp:
                    pending.append((rule, now.date()))
                    rule.last_generated = stamp
                    rules_dirty = True
            kept.append(rule)

        created: list[Task] = []
        if pending:
            self._backup("scheduled")
            for rule, day in pending:
                created.append(
                    self._append_task(
                        _dated_text(rule.text, day), self._next_color().name()
                    )
                )

        if created:
            self.save()
            for task in created:
                self.taskAdded.emit(task)
            self.changed.emit()
        if rules_dirty:
            self._rules = kept
            self.save()
            self.rulesChanged.emit()
        return created

    # ---------- 内部 ----------

    def _pick_color(self, used: set[str]) -> str:
        used = {value.lower() for value in used}
        for color in theme.BUBBLE_COLORS:
            name = color.name().lower()
            if name not in used:
                return name
        return theme.distinct_color(used).name()

    def _next_color(self) -> QColor:
        used = {task.color.lower() for task in self._tasks}
        used.update(rule.color.lower() for rule in self._rules)
        return QColor(self._pick_color(used))

    def _normalize_colors(self) -> bool:
        """让每个任务和计划都拿到互不相同的颜色（正在进行的优先保留）。"""
        used: set[str] = set()
        changed = False
        for rule in self._rules:
            key = rule.color.lower()
            if key in used or not theme.is_palette_color(QColor(rule.color)):
                rule.color = self._pick_color(used)
                key = rule.color.lower()
                changed = True
            used.add(key)
        ordered = [task for task in self._tasks if task.completed_at <= 0]
        ordered += [task for task in self._tasks if task.completed_at > 0]
        for task in ordered:
            key = task.color.lower()
            if key in used or not theme.is_palette_color(QColor(task.color)):
                task.color = self._pick_color(used)
                key = task.color.lower()
                changed = True
            used.add(key)
        return changed
