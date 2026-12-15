"""Windows Global Hotkey (Alt+Z) listener via Win32 RegisterHotKey + QAbstractNativeEventFilter."""

from __future__ import annotations

import ctypes
import sys
from typing import Callable

from PySide6.QtCore import QAbstractNativeEventFilter, QCoreApplication


class _WinHotkeyFilter(QAbstractNativeEventFilter):
    WM_HOTKEY = 0x0312

    def __init__(self, hotkey_id: int, callback: Callable[[], None]) -> None:
        super().__init__()
        self._id = hotkey_id
        self._cb = callback

    def nativeEventFilter(self, event_type, message):
        if sys.platform == "win32" and event_type == b"windows_generic_MSG":
            try:
                class MSG(ctypes.Structure):
                    _fields_ = [
                        ("hwnd", ctypes.c_void_p),
                        ("message", ctypes.c_uint),
                        ("wParam", ctypes.c_size_t),
                        ("lParam", ctypes.c_ssize_t),
                        ("time", ctypes.c_uint32),
                        ("pt_x", ctypes.c_long),
                        ("pt_y", ctypes.c_long),
                    ]
                msg = MSG.from_address(int(message))
                if msg.message == self.WM_HOTKEY and msg.wParam == self._id:
                    self._cb()
                    return True, 0
            except Exception:
                pass
        return False, 0


class WindowsHotkeyManager:
    def __init__(self, on_trigger: Callable[[], None]) -> None:
        self._hotkey_id = 0xAE74
        self._registered = False
        self._filter = _WinHotkeyFilter(self._hotkey_id, on_trigger)

    def register_alt_z(self) -> bool:
        if sys.platform != "win32":
            return False
        MOD_ALT = 0x0001
        MOD_NOREPEAT = 0x4000
        VK_Z = 0x5A
        ok = bool(ctypes.windll.user32.RegisterHotKey(None, self._hotkey_id, MOD_ALT | MOD_NOREPEAT, VK_Z))
        if ok:
            app = QCoreApplication.instance()
            if app is not None:
                app.installNativeEventFilter(self._filter)
            self._registered = True
        return ok

    def unregister(self) -> None:
        if sys.platform == "win32" and self._registered:
            try:
                ctypes.windll.user32.UnregisterHotKey(None, self._hotkey_id)
            except Exception:
                pass
            self._registered = False
