"""ASUS ROG/TUF hardware controls: Battery charge limit & Theme-synced Keyboard RGB via asusctl."""

from __future__ import annotations

import re
import shutil
import subprocess
import threading
from typing import Callable


def get_battery_limit() -> int | None:
    if not shutil.which("asusctl"):
        return None
    try:
        out = subprocess.check_output(
            ["asusctl", "battery", "info"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=2.0,
        )
        m = re.search(r"(\d+)\s*%", out)
        if m:
            return int(m.group(1))
    except Exception:
        pass
    return None


def set_battery_limit_async(
    percent: int,
    on_done: Callable[[bool, str], None] | None = None,
) -> None:
    pct = max(20, min(100, int(percent)))

    def _work() -> None:
        ok = False
        msg = "asusctl bulunamadı"
        if shutil.which("asusctl"):
            try:
                res = subprocess.run(
                    ["asusctl", "battery", "limit", str(pct)],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    timeout=3.0,
                )
                ok = res.returncode == 0
                msg = f"Pil limiti %{pct} olarak ayarlandı" if ok else (res.stderr or res.stdout or "Hata").strip()
            except Exception as e:
                msg = str(e)
        if on_done:
            from gi.repository import GLib
            GLib.idle_add(lambda: (on_done(ok, msg), False)[1])

    threading.Thread(target=_work, daemon=True).start()


def normalize_hex_color(color_str: str) -> str | None:
    """Convert '#7dcfff' or 'rgba(125, 207, 255, 1)' into '7dcfff' for asusctl aura."""
    s = (color_str or "").strip()
    if s.startswith("#") and len(s) == 7:
        return s[1:].lower()
    m = re.match(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)", s)
    if m:
        r, g, b = (max(0, min(255, int(x))) for x in m.groups())
        return f"{r:02x}{g:02x}{b:02x}"
    return None


def sync_keyboard_rgb_async(
    color_str: str,
    on_done: Callable[[bool, str], None] | None = None,
) -> None:
    hex_rgb = normalize_hex_color(color_str)
    if not hex_rgb:
        return

    def _work() -> None:
        ok = False
        msg = "asusctl bulunamadı"
        if shutil.which("asusctl"):
            try:
                res = subprocess.run(
                    ["asusctl", "aura", "effect", "static", "-c", hex_rgb],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    timeout=3.0,
                )
                ok = res.returncode == 0
                msg = f"Klavye RGB #{hex_rgb} ile senkronlandı" if ok else (res.stderr or "Aura hatası").strip()
            except Exception as e:
                msg = str(e)
        if on_done:
            from gi.repository import GLib
            GLib.idle_add(lambda: (on_done(ok, msg), False)[1])

    threading.Thread(target=_work, daemon=True).start()
