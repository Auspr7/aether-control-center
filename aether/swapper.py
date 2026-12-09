"""DLSS DLL Swapper & OptiScaler local library manager."""

from __future__ import annotations

import shutil
from pathlib import Path

AETHER_DATA_DIR = Path.home() / ".local" / "share" / "aether"
DLSS_LIBRARY_DIR = AETHER_DATA_DIR / "dlss_dlls"
OPTISCALER_DIR = AETHER_DATA_DIR / "optiscaler"


def ensure_swapper_dirs() -> None:
    DLSS_LIBRARY_DIR.mkdir(parents=True, exist_ok=True)
    OPTISCALER_DIR.mkdir(parents=True, exist_ok=True)


def list_library_dlss_dlls() -> list[Path]:
    ensure_swapper_dirs()
    return sorted(p for p in DLSS_LIBRARY_DIR.glob("*.dll") if p.is_file())


def list_optiscaler_files() -> list[Path]:
    ensure_swapper_dirs()
    return sorted(p for p in OPTISCALER_DIR.iterdir() if p.is_file())


def swap_dlss_dll(target_dll: Path, source_dll: Path) -> tuple[bool, str]:
    if not target_dll.is_file():
        return False, "Hedef DLSS DLL bulunamadı"
    if not source_dll.is_file():
        return False, "Kaynak DLSS DLL bulunamadı"
    backup = target_dll.with_suffix(".dll.aether.bak")
    if not backup.exists():
        shutil.copy2(target_dll, backup)
    shutil.copy2(source_dll, target_dll)
    return True, f"{target_dll.name} güncellendi (yedek alındı)"


def restore_dlss_dll(target_dll: Path) -> tuple[bool, str]:
    backup = target_dll.with_suffix(".dll.aether.bak")
    if not backup.exists():
        return False, "Orijinal DLL yedeği bulunamadı"
    shutil.copy2(backup, target_dll)
    return True, f"{target_dll.name} orijinal sürüme döndürüldü"


def install_optiscaler_to_dir(game_bin_dir: Path) -> tuple[bool, str]:
    files = list_optiscaler_files()
    if not files:
        return False, f"OptiScaler dosyalarını önce şu klasöre bırak: {OPTISCALER_DIR}"
    if not game_bin_dir.is_dir():
        return False, "Geçersiz oyun klasörü"
    copied = 0
    for f in files:
        shutil.copy2(f, game_bin_dir / f.name)
        copied += 1
    return True, f"{copied} OptiScaler dosyası kuruldu"
