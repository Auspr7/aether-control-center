"""Universal performance mode & hardware control engine for Linux (ASUS asusctl / powerprofilesctl / SCX)."""

from __future__ import annotations

import os
import shutil
import subprocess
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from aether.config import CONFIG_DIR
from aether.permissions import are_permissions_installed

BATTERY_FLAG_FILE = CONFIG_DIR / ".battery_tweaks_active"


@dataclass(frozen=True)
class PerformanceMode:
    id: str
    title: str
    badge: str
    short_desc: str
    asus_profile: str           # Quiet | Balanced | Performance
    power_profile: str          # power-saver | balanced | performance
    use_scx_gaming: bool
    use_gamemode: bool
    dlss_preset: str
    gamescope_scale: str
    fps_impact: str
    env_vars: dict[str, str] = field(default_factory=dict)


PERFORMANCE_MODES: dict[str, PerformanceMode] = {
    "battery": PerformanceMode(
        id="battery",
        title="Uzun Pil",
        badge="Maks. Pil Ömrü",
        short_desc="60Hz ekran, %40 parlaklık, klavye RGB kapalı, Hyprland efektleri kapalı & ASUS Quiet.",
        asus_profile="Quiet",
        power_profile="power-saver",
        use_scx_gaming=False,
        use_gamemode=False,
        dlss_preset="DLSS Ultra Performance",
        gamescope_scale="60 FPS Sınırı",
        fps_impact="Maks. Pil / 60Hz",
        env_vars={},
    ),
    "silent": PerformanceMode(
        id="silent",
        title="Sessiz",
        badge="Düşük Fan",
        short_desc="Düşük fan sesi, serin çalışma ve uzun pil ömrü (ASUS Quiet).",
        asus_profile="Quiet",
        power_profile="power-saver",
        use_scx_gaming=False,
        use_gamemode=False,
        dlss_preset="DLSS Balanced",
        gamescope_scale="60 FPS Verimli",
        fps_impact="Sessiz / Serin",
        env_vars={},
    ),
    "default": PerformanceMode(
        id="default",
        title="Default",
        badge="Varsayılan",
        short_desc="Sistem ve oyun ayarlarına dokunulmaz, dengeli güç profili.",
        asus_profile="Balanced",
        power_profile="balanced",
        use_scx_gaming=False,
        use_gamemode=False,
        dlss_preset="Oyun Varsayılanı",
        gamescope_scale="Kapalı (Native)",
        fps_impact="Referans",
        env_vars={},
    ),
    "normal": PerformanceMode(
        id="normal",
        title="Normal",
        badge="Dengeli",
        short_desc="GameMode + DLSS Balanced ile sessiz, akıcı ve stabil frame-time.",
        asus_profile="Balanced",
        power_profile="balanced",
        use_scx_gaming=False,
        use_gamemode=True,
        dlss_preset="DLSS Balanced",
        gamescope_scale="Native + VRR",
        fps_impact="+%15 – %30 FPS",
        env_vars={
            "PROTON_ENABLE_NVAPI": "1",
            "DXVK_ENABLE_NVAPI": "1",
            "PROTON_HIDE_NVIDIA_GPU": "0",
            "__GL_SHADER_DISK_CACHE": "1",
            "__GL_SHADER_DISK_CACHE_SKIP_CLEANUP": "1",
        },
    ),
    "performance": PerformanceMode(
        id="performance",
        title="Performans",
        badge="Turbo / Yüksek FPS",
        short_desc="ASUS Performance + SCX Gaming + DLSS Performance ile maksimum akıcılık.",
        asus_profile="Performance",
        power_profile="performance",
        use_scx_gaming=True,
        use_gamemode=True,
        dlss_preset="DLSS Performance + Reflex",
        gamescope_scale="Dinamik / %85 FSR",
        fps_impact="+%35 – %65 FPS",
        env_vars={
            "PROTON_ENABLE_NVAPI": "1",
            "DXVK_ENABLE_NVAPI": "1",
            "PROTON_HIDE_NVIDIA_GPU": "0",
            "PROTON_DLSS_UPGRADE": "1",
            "DXVK_ASYNC": "1",
            "__GL_THREADED_OPTIMIZATIONS": "1",
            "__GL_SHADER_DISK_CACHE": "1",
            "__GL_SHADER_DISK_CACHE_SKIP_CLEANUP": "1",
        },
    ),
    "low_fps": PerformanceMode(
        id="low_fps",
        title="Düşük FPS",
        badge="Ekstrem Kurtarma",
        short_desc="Ağır oyunlarda düşük iç çözünürlük + DLSS Ultra Perf + agresif optimizasyon.",
        asus_profile="Performance",
        power_profile="performance",
        use_scx_gaming=True,
        use_gamemode=True,
        dlss_preset="DLSS Ultra Performance",
        gamescope_scale="720p/900p -> Native FSR",
        fps_impact="+%60 – %110 FPS",
        env_vars={
            "PROTON_ENABLE_NVAPI": "1",
            "DXVK_ENABLE_NVAPI": "1",
            "PROTON_HIDE_NVIDIA_GPU": "0",
            "PROTON_DLSS_UPGRADE": "1",
            "DXVK_ASYNC": "1",
            "__GL_THREADED_OPTIMIZATIONS": "1",
            "__GL_SYNC_TO_VBLANK": "0",
            "__GL_SHADER_DISK_CACHE": "1",
            "__GL_SHADER_DISK_CACHE_SKIP_CLEANUP": "1",
        },
    ),
    "ultra": PerformanceMode(
        id="ultra",
        title="Ultra",
        badge="Maks. Kalite",
        short_desc="Tam GPU/CPU gücü + DLSS Quality (Transformer) + en yüksek görsel netlik.",
        asus_profile="Performance",
        power_profile="performance",
        use_scx_gaming=True,
        use_gamemode=True,
        dlss_preset="DLSS 4 Quality (Preset K)",
        gamescope_scale="Native + Keskinleştirme",
        fps_impact="Kalite Odaklı",
        env_vars={
            "PROTON_ENABLE_NVAPI": "1",
            "DXVK_ENABLE_NVAPI": "1",
            "PROTON_HIDE_NVIDIA_GPU": "0",
            "PROTON_DLSS_UPGRADE": "1",
            "__GL_SHADER_DISK_CACHE": "1",
            "__GL_SHADER_DISK_CACHE_SKIP_CLEANUP": "1",
        },
    ),
}

MODE_ORDER = ["battery", "silent", "default", "normal", "performance", "low_fps", "ultra"]


def check_system_tools() -> list[tuple[str, str, bool]]:
    """Return list of (tool_name, purpose, is_installed)."""
    tools = [
        ("steam", "Steam kütüphane tarama ve başlatma"),
        ("asusctl", "ASUS ROG/TUF fan, güç, pil limiti & klavye (isteğe bağlı)"),
        ("powerprofilesctl", "CPU güç ve frekans yönetimi"),
        ("scxctl", "CachyOS sched_ext oyun zamanlayıcısı"),
        ("gamemoderun", "Feral GameMode (işlem önceliği)"),
        ("gamescope", "Mikro-kompozitör ölçekleme & VRR"),
        ("mangohud", "Hafif oyun içi FPS/telemetri HUD"),
        ("vkbasalt", "Enchant görsel kalite, AA & ReShade katmanı"),
    ]
    from aether.enchant import is_vkbasalt_installed
    result: list[tuple[str, str, bool]] = []
    for name, desc in tools:
        ok = is_vkbasalt_installed() if name == "vkbasalt" else (shutil.which(name) is not None)
        result.append((name, desc, ok))
    return result


def _run_cmd(cmd: list[str], timeout: float = 3.0) -> tuple[bool, str]:
    try:
        res = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout,
        )
        if res.returncode == 0:
            return True, (res.stdout or "").strip()
        return False, (res.stderr or res.stdout or "").strip()
    except Exception as e:
        return False, str(e)


def set_asus_profile(profile: str) -> tuple[bool, str]:
    if not shutil.which("asusctl"):
        return False, "asusctl bulunamadı"
    return _run_cmd(["asusctl", "profile", "set", profile])


def set_battery_limit(percent: int) -> tuple[bool, str]:
    if not shutil.which("asusctl"):
        return False, "asusctl bulunamadı"
    clamped = max(20, min(100, int(percent)))
    return _run_cmd(["asusctl", "battery", "limit", str(clamped)])


def get_current_battery_percent() -> int | None:
    """Read current battery percentage from sysfs."""
    ps_root = Path("/sys/class/power_supply")
    if not ps_root.exists():
        return None
    for bat in sorted(ps_root.glob("BAT*")):
        cap_f = bat / "capacity"
        if cap_f.exists():
            try:
                return int(cap_f.read_text().strip())
            except Exception:
                pass
    return None


def set_battery_bypass(enable: bool, restore_limit: int = 80) -> tuple[bool, str]:
    """Stop charging at current battery level (AC bypass) or restore normal limit."""
    if enable:
        cur = get_current_battery_percent()
        target = max(20, min(100, cur)) if cur is not None else 20
        ok, msg = set_battery_limit(target)
        return (ok, f"Direkt AC (Şarj Durduruldu: %{target})") if ok else (False, msg)
    target = max(20, min(100, int(restore_limit)))
    ok, msg = set_battery_limit(target)
    return (ok, f"Pil Limiti Geri Yüklendi: %{target}") if ok else (False, msg)


def set_kbd_brightness(level: str) -> tuple[bool, str]:
    """level: off | low | med | high"""
    if not shutil.which("asusctl"):
        return False, "asusctl bulunamadı"
    return _run_cmd(["asusctl", "leds", "set", level.lower()])


def set_panel_overdrive(enabled: bool) -> tuple[bool, str]:
    if not shutil.which("asusctl"):
        return False, "asusctl bulunamadı"
    return _run_cmd(["asusctl", "armoury", "set", "panel_overdrive", "1" if enabled else "0"])


def set_power_profile(profile: str) -> tuple[bool, str]:
    if not shutil.which("powerprofilesctl"):
        return False, "powerprofilesctl bulunamadı"
    return _run_cmd(["powerprofilesctl", "set", profile])


def set_scx_scheduler(enable: bool, sched: str = "lavd", force: bool = False) -> tuple[bool, str]:
    if not shutil.which("scxctl"):
        return False, "scxctl bulunamadı"
    if not force and not are_permissions_installed():
        return False, "Şifresiz izin gerekli (Ayarlar > İzinleri Kur)"
    if enable:
        return _run_cmd(["scxctl", "start", "--sched", sched, "--mode", "gaming"], timeout=4.0)
    return _run_cmd(["scxctl", "stop"], timeout=4.0)


_battery_tweaks_active = False


def _apply_battery_tweaks(enable: bool, mode_id: str = "default") -> list[str]:
    """Apply or restore display, Hyprland & RGB tweaks for Uzun Pil mode (persisted across restarts)."""
    global _battery_tweaks_active
    from aether.sysinfo import get_system_profile

    prof = get_system_profile(refresh=True)
    notes: list[str] = []

    if enable:
        _battery_tweaks_active = True
        try:
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            BATTERY_FLAG_FILE.write_text("1", encoding="utf-8")
        except Exception:
            pass
        set_power_profile("power-saver")
        ok_kbd, _ = set_kbd_brightness("off")
        if ok_kbd:
            notes.append("RGB: Kapalı")
        if prof.has_asusctl:
            set_panel_overdrive(False)

        if shutil.which("brightnessctl"):
            ok_br, _ = _run_cmd(["brightnessctl", "set", "40%"])
            if ok_br:
                notes.append("Parlaklık: %40")

        if prof.low_hz < prof.max_hz:
            if shutil.which("hyprctl") and os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
                ok_hz, _ = _run_cmd([
                    "hyprctl",
                    "keyword",
                    "monitor",
                    f"{prof.monitor_name},{prof.native_res}@{prof.low_hz},auto,auto",
                ])
                ok_fx, _ = _run_cmd([
                    "hyprctl",
                    "eval",
                    "hl.config({ decoration = { blur = { enabled = false }, shadow = { enabled = false } }, animations = { enabled = false } })",
                ])
                if not ok_fx:
                    _run_cmd(["hyprctl", "keyword", "decoration:blur:enabled", "false"])
                    _run_cmd(["hyprctl", "keyword", "animations:enabled", "false"])
                if ok_hz or ok_fx:
                    notes.append(f"{prof.low_hz}Hz + Efektler Kapalı")
            else:
                from aether.gamevisual import set_refresh_rate
                ok_low, _ = set_refresh_rate(prof.low_hz)
                if ok_low:
                    notes.append(f"Panel {prof.low_hz}Hz")
    else:
        was_active = _battery_tweaks_active or BATTERY_FLAG_FILE.exists()
        need_perf_hz = False
        if prof.low_hz < prof.max_hz and mode_id in ("performance", "low_fps", "ultra"):
            from aether.gamevisual import get_display_info
            cur_hz = int(get_display_info().get("refresh_hz") or prof.max_hz)
            if cur_hz < prof.max_hz:
                need_perf_hz = True

        if was_active or need_perf_hz:
            _battery_tweaks_active = False
            try:
                BATTERY_FLAG_FILE.unlink(missing_ok=True)
            except Exception:
                pass
            if prof.low_hz < prof.max_hz:
                if shutil.which("hyprctl") and os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
                    ok_rel, _ = _run_cmd(["hyprctl", "reload"])
                    if ok_rel:
                        notes.append(f"{prof.max_hz}Hz + Hyprland Geri Yüklendi")
                else:
                    from aether.gamevisual import set_refresh_rate
                    ok_hi, _ = set_refresh_rate(prof.max_hz)
                    if ok_hi:
                        notes.append(f"{prof.max_hz}Hz Geri Yüklendi")
            if was_active and prof.has_asusctl:
                set_kbd_brightness("low")

    return notes


FAN_CURVE_PRESETS: dict[str, dict[str, str]] = {
    "default": {
        "label": "Otomatik",
        "cpu": "",
        "gpu": "",
    },
    "quiet_night": {
        "label": "Sessiz Gece",
        "cpu": "60c:2%,68c:8%,74c:16%,80c:26%,85c:40%,90c:60%,95c:85%,98c:100%",
        "gpu": "60c:2%,68c:8%,74c:18%,80c:28%,85c:42%,90c:62%,95c:85%,98c:100%",
    },
    "balanced_game": {
        "label": "Dengeli Oyun",
        "cpu": "55c:10%,62c:18%,68c:28%,74c:42%,80c:58%,86c:75%,92c:90%,96c:100%",
        "gpu": "55c:10%,62c:20%,68c:32%,74c:46%,80c:62%,86c:78%,92c:92%,96c:100%",
    },
    "max_cool": {
        "label": "Maks. Soğutma",
        "cpu": "50c:30%,58c:45%,65c:60%,72c:75%,78c:88%,84c:96%,90c:100%,95c:100%",
        "gpu": "50c:30%,58c:45%,65c:60%,72c:75%,78c:88%,84c:96%,90c:100%,95c:100%",
    },
}

AURA_EFFECTS: list[tuple[str, str]] = [
    ("static", "Statik"),
    ("breathe", "Nefes"),
    ("pulse", "Nabız"),
    ("rainbow-cycle", "Gökkuşağı"),
]

AURA_COLORS: list[tuple[str, str]] = [
    ("7dcfff", "Buz Mavisi"),
    ("f7768e", "ROG Kırmızı"),
    ("bb9af7", "Mor"),
    ("9ece6a", "Zümrüt"),
    ("e0af68", "Amber"),
    ("ffffff", "Beyaz"),
]


def apply_fan_curve_preset(preset_id: str, profile: str = "Performance") -> tuple[bool, str]:
    """Apply an ASUS ROG/TUF fan-curve preset via asusctl."""
    if not shutil.which("asusctl"):
        return False, "asusctl bulunamadı"
    preset = FAN_CURVE_PRESETS.get(preset_id, FAN_CURVE_PRESETS["default"])
    if preset_id == "default":
        ok, msg = _run_cmd(["asusctl", "fan-curve", "--default"])
        return (ok, "Fan Eğrisi: Otomatik") if ok else (False, msg[:60])

    ok_cpu, msg_cpu = _run_cmd([
        "asusctl", "fan-curve", "--mod-profile", profile, "--fan", "cpu", "--data", preset["cpu"]
    ])
    ok_gpu, msg_gpu = _run_cmd([
        "asusctl", "fan-curve", "--mod-profile", profile, "--fan", "gpu", "--data", preset["gpu"]
    ])
    ok_en, msg_en = _run_cmd([
        "asusctl", "fan-curve", "--mod-profile", profile, "--enable-fan-curves", "true"
    ])
    if ok_cpu and ok_gpu and ok_en:
        return True, f"Fan Eğrisi: {preset['label']}"
    err = msg_en or msg_cpu or msg_gpu
    return False, f"Fan eğrisi hatası: {err[:55]}"


def apply_aura_effect(effect: str, color_hex: str = "7dcfff") -> tuple[bool, str]:
    """Apply ASUS Aura keyboard RGB effect via asusctl."""
    if not shutil.which("asusctl"):
        return False, "asusctl bulunamadı"
    hx = color_hex.lstrip("#").lower()
    if len(hx) != 6:
        hx = "7dcfff"

    if effect == "static":
        cmd = ["asusctl", "aura", "effect", "static", "-c", hx]
    elif effect == "breathe":
        cmd = ["asusctl", "aura", "effect", "breathe", "--colour", hx, "--colour2", "000000", "--speed", "med"]
    elif effect == "pulse":
        cmd = ["asusctl", "aura", "effect", "pulse", "-c", hx]
    elif effect == "rainbow-cycle":
        cmd = ["asusctl", "aura", "effect", "rainbow-cycle", "--speed", "med"]
    else:
        return False, f"Bilinmeyen Aura efekti: {effect}"

    ok, msg = _run_cmd(cmd)
    if ok:
        return True, f"Aura RGB: {effect} (#{hx})"
    return False, f"Aura hatası: {msg[:55]}"


def apply_performance_mode_async(
    mode_id: str,
    scx_sched: str = "lavd",
    on_done: Callable[[bool, str], None] | None = None,
) -> None:
    """Apply hardware & OS layers of a performance mode in a background thread."""
    mode = PERFORMANCE_MODES.get(mode_id, PERFORMANCE_MODES["default"])

    def _worker() -> None:
        notes: list[str] = []
        ok_any = False

        ok_asus, msg_asus = set_asus_profile(mode.asus_profile)
        if ok_asus:
            ok_any = True
            notes.append(f"ASUS: {mode.asus_profile}")
        else:
            ok_pwr, _ = set_power_profile(mode.power_profile)
            if ok_pwr:
                ok_any = True
                notes.append(f"Güç: {mode.power_profile}")
            elif shutil.which("asusctl") and msg_asus:
                notes.append(f"ASUS: {msg_asus[:36]}")

        notes.extend(_apply_battery_tweaks(mode.id == "battery", mode_id=mode.id))

        if are_permissions_installed():
            ok_scx, _ = set_scx_scheduler(mode.use_scx_gaming, scx_sched)
            if ok_scx:
                notes.append(f"SCX: {'scx_' + scx_sched if mode.use_scx_gaming else 'Kapalı'}")
        elif mode.use_scx_gaming:
            notes.append("SCX için Ayarlar'dan izin kur")

        summary = f"{mode.title} kipi uygulandı"
        if notes:
            summary += " (" + " • ".join(notes) + ")"

        if on_done:
            from gi.repository import GLib
            GLib.idle_add(lambda: (on_done(ok_any, summary), False)[1])

    threading.Thread(target=_worker, daemon=True).start()
