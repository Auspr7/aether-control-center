"""Shader Cache Inspector & Safe 1-Click Cleaner (NVIDIA / Mesa / Steam DXVK)."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path


@dataclass
class CacheItem:
    name: str
    path: Path
    size_mb: float


CACHE_TARGETS: list[tuple[str, Path]] = [
    ("NVIDIA GL/Vulkan Önbellek", Path.home() / ".cache" / "nvidia" / "GLCache"),
    ("NVIDIA Compute Önbellek", Path.home() / ".nv" / "ComputeCache"),
    ("Mesa / DXVK Shader Önbellek", Path.home() / ".cache" / "mesa_shader_cache_db"),
    ("Steam Shader Önbellek", Path.home() / ".local" / "share" / "Steam" / "steamapps" / "shadercache"),
]


def _dir_size_bytes(path: Path) -> int:
    total = 0
    if not path.exists():
        return 0
    try:
        for p in path.rglob("*"):
            if p.is_file() and not p.is_symlink():
                total += p.stat().st_size
    except Exception:
        pass
    return total


def scan_shader_caches() -> list[CacheItem]:
    items: list[CacheItem] = []
    for name, path in CACHE_TARGETS:
        if path.exists():
            mb = _dir_size_bytes(path) / (1024 * 1024)
            items.append(CacheItem(name=name, path=path, size_mb=mb))
    return items


def clear_shader_caches() -> tuple[bool, str]:
    freed_bytes = 0
    for _name, path in CACHE_TARGETS:
        if not path.exists():
            continue
        freed_bytes += _dir_size_bytes(path)
        try:
            for child in list(path.iterdir()):
                if child.is_dir():
                    shutil.rmtree(child, ignore_errors=True)
                else:
                    child.unlink(missing_ok=True)
        except Exception:
            pass
    mb = freed_bytes / (1024 * 1024)
    return True, f"Shader önbellekleri temizlendi (~{mb:.1f} MB boşaltıldı)."
