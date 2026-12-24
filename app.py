"""Task Slider · 程序入口。"""
from __future__ import annotations

import ctypes
import sys
import tempfile
import traceback
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from todo_bubbles import theme
from todo_bubbles.icon import app_icon
from todo_bubbles.models import TaskStore
from todo_bubbles.overlay import Overlay
from todo_bubbles.panel import MainPanel
from todo_bubbles.scheduler import Scheduler
from todo_bubbles.winutil import square_corners

SERVER_NAME = "TodoBubbles.SingleInstance.v1"


def _acquire_single_instance() -> tuple[bool, QLocalServer | None]:
    """已有实例在运行时通知它打开面板，并返回 (False, None)。"""
    socket = QLocalSocket()
    socket.connectToServer(SERVER_NAME)
    if socket.waitForConnected(300):
        socket.write(b"show")
        socket.flush()
        socket.waitForBytesWritten(300)
        socket.disconnectFromServer()
        return False, None

    QLocalServer.removeServer(SERVER_NAME)
    server = QLocalServer()
    if not server.listen(SERVER_NAME):
        return True, None
    return True, server


class AppController:
    def __init__(self, app: QApplication) -> None:
        self.app = app
        self.store = TaskStore()
        self.overlay = Overlay(self.store)
        self.panel = MainPanel(self.store)
        self.scheduler = Scheduler(self.store, self.store)
        self._tray_hint_shown = False

        self._setup_tray()
        self.panel.hiddenToTray.connect(self._on_hidden_to_tray)

        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            available = screen.availableGeometry()
            self.panel.move(
                available.center().x() - self.panel.width() // 2,
                available.center().y() - self.panel.height() // 2,
            )

        self.overlay.show()
        self.overlay.raise_()
        self.scheduler.start()

        self.panel.setWindowOpacity(0.0)
        self.panel.present()
        self._fade_in = QPropertyAnimation(self.panel, b"windowOpacity", self.panel)
        self._fade_in.setDuration(220)
        self._fade_in.setEasingCurve(QEasingCurve.OutCubic)
        self._fade_in.setStartValue(0.0)
        self._fade_in.setEndValue(1.0)
        self._fade_in.start()

    def _setup_tray(self) -> None:
        self._tray = QSystemTrayIcon(app_icon(), self.app)
        self._tray.setToolTip("Task Slider")
        self._menu = QMenu()
        self._menu.setStyleSheet(
            f"""
            QMenu {{
                background: {theme.PAPER.name()};
                border: 1px solid {theme.LINE.name()};
                border-radius: 0px;
                padding: 5px;
                color: {theme.INK.name()};
            }}
            QMenu::item {{
                padding: 7px 26px 7px 14px;
                border-radius: 0px;
                font-family: "Microsoft YaHei UI";
                font-size: 12px;
            }}
            QMenu::item:selected {{
                background: {theme.ACCENT_SOFT.name()};
                color: {theme.INK.name()};
            }}
            QMenu::item:disabled {{
                color: {theme.INK_FAINT.name()};
            }}
            QMenu::separator {{
                height: 1px;
                background: {theme.LINE.name()};
                margin: 4px 8px;
            }}
            """
        )
        self._open_action = self._menu.addAction("打开 Task Slider")
        self._open_action.triggered.connect(self.panel.present)
        self._menu.addSeparator()
        self._stow_action = self._menu.addAction("收纳滑块")
        self._stow_action.triggered.connect(self.overlay.stow)
        self._release_action = self._menu.addAction("释放滑块")
        self._release_action.triggered.connect(self.overlay.release)
        self._menu.addSeparator()
        self._quit_action = self._menu.addAction("退出 Task Slider")
        self._quit_action.triggered.connect(self.quit)
        self._menu.aboutToShow.connect(self._on_menu_about_to_show)
        self._tray.setContextMenu(self._menu)
        self._tray.activated.connect(self._on_tray_activated)
        self._tray.show()

        self.store.changed.connect(self._refresh_tray)
        self.overlay.stateChanged.connect(self._refresh_tray)
        self._refresh_tray()

    def _on_menu_about_to_show(self) -> None:
        # 菜单弹出前先把它自己的系统圆角关掉，样式表管不到这一层
        square_corners(self._menu)
        self._refresh_tray()

    @staticmethod
    def _tray_states(active: int, state: str) -> tuple[bool, bool]:
        return (
            active > 0 and state == Overlay.STATE_VISIBLE,
            active > 0 and state == Overlay.STATE_STOWED,
        )

    def _refresh_tray(self, *args) -> None:
        active = len(self.store.active_tasks)
        state = self.overlay.stow_state
        stow_ok, release_ok = self._tray_states(active, state)
        self._stow_action.setEnabled(stow_ok)
        self._release_action.setEnabled(release_ok)
        if active <= 0:
            tip = "Task Slider · 暂无待办"
        elif state == Overlay.STATE_STOWED:
            tip = f"Task Slider · {active} 颗 · 已收纳"
        elif state == Overlay.STATE_VISIBLE:
            tip = f"Task Slider · {active} 颗"
        else:
            tip = f"Task Slider · {active} 颗 · 动画中"
        self._tray.setToolTip(tip)

    def _on_tray_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.panel.present()

    def _on_hidden_to_tray(self) -> None:
        if self._tray_hint_shown:
            return
        self._tray_hint_shown = True
        self._tray.showMessage(
            "Task Slider",
            "我已经在托盘里了；右键图标可以打开、收纳或释放滑块。",
            QSystemTrayIcon.Information,
            2600,
        )

    def show_panel_from_other_instance(self) -> None:
        self.panel.present()

    def quit(self) -> None:
        self.overlay.save_positions()
        self.overlay.close()
        self.panel.close_for_real()
        self._tray.hide()
        self.app.quit()


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Task Slider")
    app.setApplicationDisplayName("Task Slider")
    app.setQuitOnLastWindowClosed(False)

    try:
        set_app_id = ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID
        set_app_id.argtypes = [ctypes.c_wchar_p]
        set_app_id("TodoBubbles.App.1")
    except Exception:
        pass

    theme.init_fonts()
    app.setFont(theme.body_font(12))
    app.setWindowIcon(app_icon())
    app.setAttribute(Qt.AA_DontShowIconsInMenus, False)

    first_instance, server = _acquire_single_instance()
    if not first_instance:
        return 0

    try:
        controller = AppController(app)
    except Exception as exc:
        log_path = Path(tempfile.gettempdir()) / "TodoBubbles_startup_error.log"
        try:
            log_path.write_text(traceback.format_exc(), encoding="utf-8")
        except OSError:
            pass
        QMessageBox.critical(
            None,
            "Task Slider",
            f"启动时遇到问题：{exc}\n\n详细日志：{log_path}",
        )
        return 1

    if server is not None:
        def on_new_connection() -> None:
            connection = server.nextPendingConnection()
            if connection is None:
                return
            connection.readyRead.connect(connection.deleteLater)
            controller.show_panel_from_other_instance()

        server.newConnection.connect(on_new_connection)

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
