"""Windows 窗口细节：关掉系统给窗口加的圆角。"""
from __future__ import annotations

import ctypes
import sys

DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWCP_DONOTROUND = 1


def square_corners(widget) -> None:
    """让原生窗口边框也保持直角（Win11 默认会加圆角）。"""
    if sys.platform != "win32":
        return
    try:
        value = ctypes.c_int(DWMWCP_DONOTROUND)
        hwnd = int(widget.winId())
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            hwnd,
            DWMWA_WINDOW_CORNER_PREFERENCE,
            ctypes.byref(value),
            ctypes.sizeof(value),
        )
    except Exception:
        pass
