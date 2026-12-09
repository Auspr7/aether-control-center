"""Real game config editor for Minecraft (options.txt), CS2 (autoexec.cfg), and Unreal Engine (Engine.ini)."""

from __future__ import annotations

import shutil
from pathlib import Path

MINECRAFT_OPTIONS = Path.home() / ".minecraft" / "options.txt"
CS2_CFG_DIR = Path.home() / ".local" / "share" / "Steam" / "steamapps" / "common" / "Counter-Strike Global Offensive" / "game" / "csgo" / "cfg"


# ---------------- MINECRAFT ----------------

MINECRAFT_PRESETS: dict[str, dict[str, str]] = {
    "max_fps": {
        "renderDistance": "8",
        "simulationDistance": "6",
        "maxFps": "260",
        "entityShadows": "false",
        "enableVsync": "false",
        "ao": "false",
        "biomeBlendRadius": "0",
        "entityDistanceScaling": "0.5",
    },
    "balanced": {
        "renderDistance": "12",
        "simulationDistance": "10",
        "maxFps": "165",
        "entityShadows": "false",
        "enableVsync": "false",
        "ao": "true",
        "biomeBlendRadius": "2",
        "entityDistanceScaling": "0.75",
    },
    "quality": {
        "renderDistance": "18",
        "simulationDistance": "12",
        "maxFps": "165",
        "entityShadows": "true",
        "enableVsync": "false",
        "ao": "true",
        "biomeBlendRadius": "4",
        "entityDistanceScaling": "1.0",
    },
}


def read_minecraft_options() -> dict[str, str]:
    opts: dict[str, str] = {}
    if not MINECRAFT_OPTIONS.exists():
        return opts
    for line in MINECRAFT_OPTIONS.read_text(encoding="utf-8", errors="ignore").splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            opts[k.strip()] = v.strip()
    return opts


def write_minecraft_options(updates: dict[str, str]) -> tuple[bool, str]:
    if not MINECRAFT_OPTIONS.exists():
        return False, "~/.minecraft/options.txt bulunamadı"
    backup = MINECRAFT_OPTIONS.with_suffix(".txt.aether.bak")
    if not backup.exists():
        shutil.copy2(MINECRAFT_OPTIONS, backup)

    lines = MINECRAFT_OPTIONS.read_text(encoding="utf-8", errors="ignore").splitlines()
    seen: set[str] = set()
    new_lines: list[str] = []
    for line in lines:
        if ":" in line:
            k, _ = line.split(":", 1)
            key = k.strip()
            if key in updates:
                new_lines.append(f"{key}:{updates[key]}")
                seen.add(key)
                continue
        new_lines.append(line)

    for k, v in updates.items():
        if k not in seen:
            new_lines.append(f"{k}:{v}")

    MINECRAFT_OPTIONS.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    return True, "Minecraft options.txt güncellendi (yedek alındı)"


# ---------------- CS2 ----------------

CS2_COMPETITIVE_CFG = """// Aether — CS2 Rekabetçi Performans & Düşük Gecikme
fps_max 0
fps_max_ui 120
r_fullscreen_gamma 2.2
cl_showfps 0
engine_low_latency_sleep_after_client_tick true
r_drawtracers_firstperson 1
host_writeconfig
"""


def apply_cs2_autoexec() -> tuple[bool, str]:
    if not CS2_CFG_DIR.is_dir():
        return False, "CS2 cfg klasörü bulunamadı"
    target = CS2_CFG_DIR / "aether_perf.cfg"
    target.write_text(CS2_COMPETITIVE_CFG, encoding="utf-8")
    return True, f"CS2 config yazıldı: {target.name} (+exec aether_perf.cfg)"


# ---------------- UNREAL ENGINE ----------------

UNREAL_FPS_BOOST_BLOCK = """
; === AETHER PERFORMANS OPTİMİZASYONU ===
[SystemSettings]
r.MotionBlurQuality=0
r.DepthOfFieldQuality=0
r.LensFlareQuality=0
r.BloomQuality=1
r.VolumetricFog=0
r.Shadow.MaxResolution=1024
r.SSR.Quality=0
r.SceneColorFringeQuality=0
r.AmbientOcclusionLevels=1
"""


def apply_unreal_engine_ini(ini_path: Path) -> tuple[bool, str]:
    if not ini_path.exists():
        return False, "Belirtilen Engine.ini bulunamadı"
    backup = ini_path.with_suffix(".ini.aether.bak")
    if not backup.exists():
        shutil.copy2(ini_path, backup)
    text = ini_path.read_text(encoding="utf-8", errors="ignore")
    if "AETHER PERFORMANS OPTİMİZASYONU" in text:
        return True, "Engine.ini zaten Aether ile optimize edilmiş"
    ini_path.write_text(text.rstrip() + "\n" + UNREAL_FPS_BOOST_BLOCK, encoding="utf-8")
    return True, f"Engine.ini optimize edildi (yedek: {backup.name})"


def restore_backup(path: Path, suffix: str) -> tuple[bool, str]:
    bak = path.with_suffix(suffix)
    if not bak.exists():
        return False, "Yedek dosya bulunamadı"
    shutil.copy2(bak, path)
    return True, f"Orijinal yedekten geri yüklendi: {path.name}"
