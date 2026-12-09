"""One-click Hyprland Lua keybind helper for ~/.config/hypr/hyprland.lua."""

from __future__ import annotations

import shutil
from pathlib import Path

HYPRLAND_LUA = Path.home() / ".config" / "hypr" / "hyprland.lua"
LAUNCH_SH = Path(__file__).resolve().parents[1] / "launch.sh"


def get_lua_bind_line() -> str:
    return f'hl.bind(mainMod .. " + G",         hl.dsp.exec_cmd(\'"{LAUNCH_SH}" --hud\'))'


def is_hud_bind_installed() -> bool:
    if not HYPRLAND_LUA.exists():
        return False
    text = HYPRLAND_LUA.read_text(encoding="utf-8", errors="ignore")
    return "--hud" in text and "Performans aracım" in text


def install_hud_bind_to_hyprland() -> tuple[bool, str]:
    if not HYPRLAND_LUA.exists():
        return False, "~/.config/hypr/hyprland.lua bulunamadı"
    if is_hud_bind_installed():
        return True, "Super + G kısayolu hyprland.lua içinde zaten kayıtlı"

    backup = HYPRLAND_LUA.with_suffix(".lua.aether.bak")
    if not backup.exists():
        shutil.copy2(HYPRLAND_LUA, backup)

    text = HYPRLAND_LUA.read_text(encoding="utf-8", errors="ignore")
    bind_line = f"\n-- Aether Oyun İçi Kontrol HUD\n{get_lua_bind_line()}\n"
    HYPRLAND_LUA.write_text(text.rstrip() + "\n" + bind_line, encoding="utf-8")
    return True, "Super + G kısayolu hyprland.lua dosyasına eklendi (yedek alındı)"
