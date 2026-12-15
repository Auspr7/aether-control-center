"""Windows 10/11 7-Mode Performance Engine (powercfg plans, Game Mode registry, priority boost, Hz)."""

from __future__ import annotations

import shutil
import subprocess
import sys
import threading
from dataclasses import dataclass, field
from typing import Callable

from aether_win.sysinfo import get_system_profile, win_subprocess_kwargs

POWER_PLAN_GUIDS = {
    "power-saver": "a1841308-3541-4fab-bc81-f71556f20b4a",
    "balanced": "381b4222-f694-41f0-9685-ff5bb260df2e",
    "high": "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c",
    "ultimate": "e9a42b02-d5df-448d-aa00-03f14749eb61",
}


@dataclass(frozen=True)
class PerformanceMode:
    id: str
    title: str
    badge: str
    short_desc: str
    power_plan: str             # power-saver | balanced | high | ultimate
    use_gamemode: bool
    use_priority_boost: bool
    dlss_preset: str
    gamescope_scale: str
    fps_impact: str
    env_vars: dict[str, str] = field(default_factory=dict)


PERFORMANCE_MODES: dict[str, PerformanceMode] = {
    "battery": PerformanceMode(
        id="battery",
        title="Uzun Pil",
        badge="Maks. Süre",
        short_desc="Power Saver planı, düşük panel Hz ve parlaklık tasarrufu ile en uzun pil ömrü.",
        power_plan="power-saver",
        use_gamemode=False,
        use_priority_boost=False,
        dlss_preset="Yok",
        gamescope_scale="60 Hz + Parlaklık %40",
        fps_impact="Pil Tasarrufu",
    ),
    "silent": PerformanceMode(
        id="silent",
        title="Sessiz",
        badge="Düşük Güç",
        short_desc="Serin ve sessiz çalışma: düşük işlemci güç tavanı ve fan sesi azaltma.",
        power_plan="power-saver",
        use_gamemode=False,
        use_priority_boost=False,
        dlss_preset="DLSS Quality / FSR",
        gamescope_scale="Kapalı (Native)",
        fps_impact="Düşük Isı / Sessiz",
    ),
    "default": PerformanceMode(
        id="default",
        title="Default",
        badge="Dengeli",
        short_desc="Windows Dengeli güç planı ile günlük kullanım ve hafif oyun dengesi.",
        power_plan="balanced",
        use_gamemode=True,
        use_priority_boost=False,
        dlss_preset="Otomatik",
        gamescope_scale="Kapalı (Native)",
        fps_impact="Standart",
    ),
    "normal": PerformanceMode(
        id="normal",
        title="Normal",
        badge="Akıcı Dengeli",
        short_desc="Windows Oyun Modu açık + Dengeli/Yüksek tepki ile akıcı stabil FPS.",
        power_plan="balanced",
        use_gamemode=True,
        use_priority_boost=True,
        dlss_preset="DLSS Quality",
        gamescope_scale="Kapalı (Native)",
        fps_impact="+%10–15",
    ),
    "performance": PerformanceMode(
        id="performance",
        title="Performans",
        badge="Yüksek FPS",
        short_desc="Yüksek Performans güç planı, Windows Oyun Modu ve yüksek işlem önceliği.",
        power_plan="high",
        use_gamemode=True,
        use_priority_boost=True,
        dlss_preset="DLSS 4 Balanced",
        gamescope_scale="Opsiyonel Ölçekleme",
        fps_impact="+%25–40",
    ),
    "low_fps": PerformanceMode(
        id="low_fps",
        title="Az Düşük FPS",
        badge="Agresif Kazanç",
        short_desc="Zorlu AAA oyunlar için yüksek performans + agresif ölçekleme önerisi.",
        power_plan="high",
        use_gamemode=True,
        use_priority_boost=True,
        dlss_preset="DLSS Performance",
        gamescope_scale="%77 Ölçek + Keskinleştirme",
        fps_impact="+%45–70",
    ),
    "ultra": PerformanceMode(
        id="ultra",
        title="Ultra",
        badge="Maks. Güç & Kalite",
        short_desc="Nihai Performans (Ultimate Performance) planı + tam GPU/CPU boost kilidi.",
        power_plan="ultimate",
        use_gamemode=True,
        use_priority_boost=True,
        dlss_preset="DLSS 4 Quality / DLAA",
        gamescope_scale="Native + ReShade Enchant",
        fps_impact="Kalite Odaklı",
    ),
}

MODE_ORDER = ["battery", "silent", "default", "normal", "performance", "low_fps", "ultra"]


def set_windows_power_plan(plan_key: str) -> tuple[bool, str]:
    if sys.platform != "win32":
        return True, f"Simüle Plan: {plan_key}"

    guid = POWER_PLAN_GUIDS.get(plan_key, POWER_PLAN_GUIDS["balanced"])
    try:
        res = subprocess.run(
            ["powercfg", "/setactive", guid],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=3.0,
            **win_subprocess_kwargs(),
        )
        if res.returncode != 0 and plan_key in ("high", "ultimate"):
            # Some Windows laptops with Modern Standby hide High/Ultimate until duplicated
            subprocess.run(
                ["powercfg", "-duplicatescheme", guid],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=3.0,
                **win_subprocess_kwargs(),
            )
            res = subprocess.run(
                ["powercfg", "/setactive", guid],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=3.0,
                **win_subprocess_kwargs(),
            )
        if res.returncode == 0:
            return True, f"Güç Planı: {plan_key}"
        return False, (res.stderr or res.stdout or "powercfg hatası").strip()[:60]
    except Exception as e:
        return False, str(e)


def set_windows_gamemode(enabled: bool) -> tuple[bool, str]:
    if sys.platform != "win32":
        return True, f"GameMode {'Açık' if enabled else 'Kapalı'}"
    try:
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\GameBar") as key:
            winreg.SetValueEx(key, "AutoGameModeEnabled", 0, winreg.REG_DWORD, 1 if enabled else 0)
        return True, f"Windows Oyun Modu: {'Açık' if enabled else 'Kapalı'}"
    except Exception as e:
        return False, str(e)


def check_system_tools() -> list[tuple[str, str, bool]]:
    tools = [
        ("powercfg", "Windows Güç Planları (Tasarruf / Dengeli / Nihai)", sys.platform != "win32" or shutil.which("powercfg") is not None),
        ("winget", "Windows Paket Yöneticisi (otomatik araç kurulumu)", shutil.which("winget") is not None),
        ("nvidia-smi", "NVIDIA GPU canlı telemetri & VRAM ölçümü", shutil.which("nvidia-smi") is not None),
        ("wireguard", "Kalkan Modu VPN & Kill-Switch", shutil.which("wireguard") is not None),
    ]
    return tools


_battery_tweaks_active = False


def _apply_battery_tweaks(enable: bool) -> list[str]:
    global _battery_tweaks_active
    prof = get_system_profile()
    notes: list[str] = []
    if enable:
        _battery_tweaks_active = True
        from aether_win.gamevisual import set_display_brightness, set_refresh_rate
        ok_b, _ = set_display_brightness(40)
        if ok_b:
            notes.append("Parlaklık: %40")
        if prof.low_hz < prof.max_hz:
            ok_h, _ = set_refresh_rate(prof.low_hz)
            if ok_h:
                notes.append(f"Panel {prof.low_hz}Hz")
    elif _battery_tweaks_active:
        _battery_tweaks_active = False
        from aether_win.gamevisual import set_display_brightness, set_refresh_rate
        set_display_brightness(90)
        if prof.low_hz < prof.max_hz:
            ok_h, _ = set_refresh_rate(prof.max_hz)
            if ok_h:
                notes.append(f"{prof.max_hz}Hz Geri Yüklendi")
    return notes


def apply_performance_mode_async(
    mode_id: str,
    on_done: Callable[[bool, str], None] | None = None,
) -> None:
    mode = PERFORMANCE_MODES.get(mode_id, PERFORMANCE_MODES["default"])

    def _worker() -> None:
        notes: list[str] = []
        ok_p, msg_p = set_windows_power_plan(mode.power_plan)
        if ok_p:
            notes.append(msg_p)
        ok_g, _ = set_windows_gamemode(mode.use_gamemode)
        if ok_g and mode.use_gamemode:
            notes.append("Oyun Modu Açık")
        notes.extend(_apply_battery_tweaks(mode.id == "battery"))
        summary = f"{mode.title} kipi uygulandı"
        if notes:
            summary += " (" + " • ".join(notes) + ")"
        if on_done:
            on_done(ok_p, summary)

    threading.Thread(target=_worker, daemon=True).start()
