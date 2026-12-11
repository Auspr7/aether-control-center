"""Desktop environment detection (Hyprland vs KDE Plasma) and KDE Super+G shortcut setup."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

AETHER_ROOT = Path(__file__).resolve().parents[1]
LAUNCH_SH = AETHER_ROOT / "launch.sh"
HUD_DESKTOP_FILE = Path.home() / ".local" / "share" / "applications" / "aether-hud.desktop"
KGLOBAL_SHORTCUTS = Path.home() / ".config" / "kglobalshortcutsrc"


def get_desktop_env() -> str:
    """Return 'kde', 'hyprland', or 'other'."""
    de = os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
    if "kde" in de or "plasma" in de:
        return "kde"
    if "hyprland" in de or os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return "hyprland"
    return "other"


HUD_WRAPPER_BIN = Path.home() / ".local" / "bin" / "aether-hud"

QT_SHORTCUT_CODES = {
    "Alt+Z": 0x0800005A,
    "Meta+Shift+G": 0x10000000 | 0x02000000 | 0x47,
    "Meta+H": 0x10000000 | 0x48,
    "F8": 0x01000037,
}


def is_kde_shortcut_installed(shortcut: str = "Alt+Z") -> bool:
    if not HUD_DESKTOP_FILE.exists() or not KGLOBAL_SHORTCUTS.exists():
        return False
    text = KGLOBAL_SHORTCUTS.read_text(encoding="utf-8", errors="ignore")
    return "aether-hud.desktop" in text and shortcut in text


def install_kde_hud_shortcut(shortcut: str = "Alt+Z") -> tuple[bool, str]:
    """Register a conflict-free shortcut (default Alt+Z) in KDE Plasma 6 for Aether HUD,
    update kglobalaccel live over DBus, and keep KWin's Grid View on Meta+G."""
    try:
        HUD_WRAPPER_BIN.parent.mkdir(parents=True, exist_ok=True)
        HUD_WRAPPER_BIN.write_text(
            f'#!/usr/bin/env bash\nexec "{LAUNCH_SH}" --hud "$@"\n',
            encoding="utf-8",
        )
        HUD_WRAPPER_BIN.chmod(0o755)

        HUD_DESKTOP_FILE.parent.mkdir(parents=True, exist_ok=True)
        HUD_DESKTOP_FILE.write_text(
            f"""[Desktop Entry]
Type=Application
Name=Aether HUD
GenericName=Oyun İçi Kontrol HUD
Comment=Aether Oyun İçi Performans ve Enchant HUD
Exec={HUD_WRAPPER_BIN}
Icon=applications-games
Terminal=false
NoDisplay=true
Categories=Game;Utility;
X-KDE-Shortcuts={shortcut}
""",
            encoding="utf-8",
        )
        subprocess.run(
            ["update-desktop-database", str(HUD_DESKTOP_FILE.parent)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
        subprocess.run(
            ["kbuildsycoca6", "--noincremental"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=6,
        )

        # Always keep KWin's Grid View on Meta+G so desktop switching keeps working!
        subprocess.run(
            [
                "kwriteconfig6",
                "--file", "kglobalshortcutsrc",
                "--group", "kwin",
                "--key", "Grid View",
                "Meta+G,Meta+G,Izgara Görünümünü Aç/Kapat",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
        )

        # Register aether-hud.desktop under [services][aether-hud.desktop]
        subprocess.run(
            [
                "kwriteconfig6",
                "--file", "kglobalshortcutsrc",
                "--group", "services",
                "--group", "aether-hud.desktop",
                "--key", "_launch",
                f"{shortcut},{shortcut},Aether HUD",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
        )

        # Apply live in-memory via KGlobalAccel DBus
        qt_code = QT_SHORTCUT_CODES.get(shortcut)
        if qt_code is not None:
            from gi.repository import Gio, GLib
            bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            proxy = Gio.DBusProxy.new_sync(
                bus,
                Gio.DBusProxyFlags.NONE,
                None,
                "org.kde.kglobalaccel",
                "/kglobalaccel",
                "org.kde.KGlobalAccel",
                None,
            )
            action_id = ["aether-hud.desktop", "_launch", "Aether HUD", "Aether HUD"]
            try:
                proxy.call_sync(
                    "doRegister",
                    GLib.Variant("(as)", (action_id,)),
                    Gio.DBusCallFlags.NONE,
                    -1,
                    None,
                )
            except Exception:
                pass
            proxy.call_sync(
                "setShortcut",
                GLib.Variant("(asaiu)", (action_id, [qt_code], 4)),
                Gio.DBusCallFlags.NONE,
                -1,
                None,
            )

        return True, f"KDE Plasma HUD kısayolu '{shortcut}' canlı olarak kuruldu!"
    except Exception as e:
        return False, f"Kısayol kurulum hatası: {e}"
