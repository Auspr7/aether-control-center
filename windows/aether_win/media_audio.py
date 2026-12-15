"""Windows 10/11 Media Capture (Qt Screenshot + Replay Trigger) & Master Audio Controller."""

from __future__ import annotations

import ctypes
import datetime
import subprocess
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from aether_win.sysinfo import win_subprocess_kwargs

SHOTS_DIR = Path.home() / "Pictures" / "Aether"
VIDEOS_DIR = Path.home() / "Videos" / "Aether"

AUDIO_EQ_PROFILES = [
    ("flat", "Doğal (Flat)", "Oyun ve masaüstü için müdahalesiz dengeli ses"),
    ("fps_footsteps", "FPS Ayak Sesi", "Düşük bas, güçlendirilmiş 2–4 kHz ayak sesi ve silah netliği"),
    ("cinema", "Sinema & AAA", "Zengin alt frekanslar ve geniş sahne derinliği"),
    ("music", "Müzik & Netlik", "Vokal ve enstrümanlar için sıcak stüdyo dengesi"),
]


def take_screenshot() -> tuple[bool, str]:
    try:
        SHOTS_DIR.mkdir(parents=True, exist_ok=True)
        ts = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        out = SHOTS_DIR / f"Aether_{ts}.png"
        app = QApplication.instance()
        screen = app.primaryScreen() if app else None
        if screen is not None:
            pix = screen.grabWindow(0)
            if not pix.isNull() and pix.save(str(out), "PNG"):
                return True, f"Ekran görüntüsü kaydedildi: {out.name}"
        return False, "Ekran yakalama başarısız"
    except Exception as e:
        return False, str(e)


def trigger_windows_replay_clip() -> tuple[bool, str]:
    """Send Win+Alt+G (Xbox Game Bar 'Record That' Instant Replay) on Windows."""
    if sys.platform != "win32":
        return True, "Anlık Klip tetiklendi (Win+Alt+G simülasyon)"
    try:
        user32 = ctypes.windll.user32
        VK_LWIN, VK_MENU, VK_G = 0x5B, 0x12, 0x47
        KEYEVENTF_KEYUP = 0x0002
        for vk in (VK_LWIN, VK_MENU, VK_G):
            user32.keybd_event(vk, 0, 0, 0)
        for vk in (VK_G, VK_MENU, VK_LWIN):
            user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)
        return True, "Windows Oyun Çubuğu / Game Bar Anlık Klip tetiklendi!"
    except Exception as e:
        return False, str(e)


def toggle_master_mute() -> tuple[bool, str]:
    if sys.platform != "win32":
        return True, "Ses Sustur / Aç tetiklendi"
    try:
        user32 = ctypes.windll.user32
        WM_APPCOMMAND = 0x0319
        APPCOMMAND_VOLUME_MUTE = 0x80000
        hwnd = user32.GetForegroundWindow() or user32.GetDesktopWindow()
        user32.SendMessageW(hwnd, WM_APPCOMMAND, hwnd, APPCOMMAND_VOLUME_MUTE)
        return True, "Sistem sesi açıldı / susturuldu"
    except Exception as e:
        return False, str(e)


def set_master_volume(percent: int) -> tuple[bool, str]:
    val = max(0, min(100, int(percent)))
    if sys.platform != "win32":
        return True, f"Ses: %{val}"
    try:
        # Adjust smoothly via Windows WScript/AppCommand step or nircmd if installed
        ps = (
            f"$obj = New-Object -ComObject WScript.Shell; "
            f"1..50 | ForEach-Object {{ $obj.SendKeys([char]174) }}; "
            f"1..{max(0, round(val / 2))} | ForEach-Object {{ $obj.SendKeys([char]175) }}"
        )
        subprocess.Popen(["powershell", "-NoProfile", "-Command", ps], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **win_subprocess_kwargs())
        return True, f"Ses seviyesi: %{val}"
    except Exception as e:
        return False, str(e)


def open_windows_sound_mixer() -> None:
    if sys.platform == "win32":
        subprocess.Popen(["cmd", "/c", "start", "ms-settings:apps-volume"], **win_subprocess_kwargs())
