"""Direct Minecraft Java + VulkanMod config enhancer (~/.minecraft/options.txt & vulkanmod_settings.json)."""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path

MC_DIR = Path.home() / ".minecraft"
OPTIONS_TXT = MC_DIR / "options.txt"
OPTIONS_BAK = MC_DIR / "options.txt.aether.bak"
VULKANMOD_JSON = MC_DIR / "config" / "vulkanmod_settings.json"
VULKANMOD_BAK = MC_DIR / "config" / "vulkanmod_settings.json.aether.bak"


@dataclass
class MinecraftInfo:
    installed: bool
    has_vulkanmod: bool
    has_backup: bool
    render_distance: int = 12
    ao_enabled: bool = False
    mipmap_levels: int = 2
    biome_blend: int = 1
    max_fps: int = 260
    vm_ao: int = 1


def inspect_minecraft() -> MinecraftInfo:
    if not OPTIONS_TXT.exists():
        return MinecraftInfo(installed=False, has_vulkanmod=False, has_backup=False)

    opts = _read_options_txt()
    vm_ao = 1
    if VULKANMOD_JSON.exists():
        try:
            vm = json.loads(VULKANMOD_JSON.read_text(encoding="utf-8"))
            vm_ao = int(vm.get("ambientOcclusion", 1))
        except Exception:
            pass

    return MinecraftInfo(
        installed=True,
        has_vulkanmod=VULKANMOD_JSON.exists(),
        has_backup=OPTIONS_BAK.exists(),
        render_distance=int(opts.get("renderDistance", "12") or 12),
        ao_enabled=(opts.get("ao", "false").lower() == "true"),
        mipmap_levels=int(opts.get("mipmapLevels", "2") or 2),
        biome_blend=int(opts.get("biomeBlendRadius", "1") or 1),
        max_fps=int(opts.get("maxFps", "260") or 260),
        vm_ao=vm_ao,
    )


def _read_options_txt() -> dict[str, str]:
    data: dict[str, str] = {}
    if not OPTIONS_TXT.exists():
        return data
    for line in OPTIONS_TXT.read_text(encoding="utf-8", errors="ignore").splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            data[k.strip()] = v.strip()
    return data


def _write_options_updates(updates: dict[str, str]) -> None:
    if not OPTIONS_TXT.exists():
        return
    if not OPTIONS_BAK.exists():
        shutil.copy2(OPTIONS_TXT, OPTIONS_BAK)

    lines = OPTIONS_TXT.read_text(encoding="utf-8", errors="ignore").splitlines()
    seen: set[str] = set()
    new_lines: list[str] = []
    for line in lines:
        if ":" in line:
            k, _v = line.split(":", 1)
            key = k.strip()
            if key in updates:
                new_lines.append(f"{key}:{updates[key]}")
                seen.add(key)
                continue
        new_lines.append(line)

    for k, v in updates.items():
        if k not in seen:
            new_lines.append(f"{k}:{v}")

    OPTIONS_TXT.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


def apply_minecraft_enchant(
    enchant_level: int = 3,
    mode_id: str = "normal",
    fps_limit: int = 0,
) -> tuple[bool, str]:
    """Directly apply quality + VulkanMod FPS settings into ~/.minecraft/options.txt and vulkanmod_settings.json."""
    if not OPTIONS_TXT.exists():
        return False, "~/.minecraft/options.txt bulunamadı."

    lvl = max(1, min(5, int(enchant_level)))

    # Map Enchant level + performance mode to tangible Minecraft visual & FPS settings
    if mode_id in ("low_fps", "performance"):
        render_dist = 10 if mode_id == "low_fps" else 14
        sim_dist = 7 if mode_id == "low_fps" else 10
        ent_scale = "0.75" if mode_id == "low_fps" else "1.0"
        ao = "true" if lvl >= 3 else "false"
        biome_blend = 3 if lvl >= 3 else 1
        mipmap = 4 if lvl >= 2 else 2
        vm_ao = 2 if lvl >= 4 else (1 if lvl >= 2 else 0)
        adv_cull = 3
        frame_q = 2
    elif mode_id == "ultra":
        render_dist = 20 if lvl >= 4 else 16
        sim_dist = 12
        ent_scale = "1.5" if lvl >= 4 else "1.25"
        ao = "true"
        biome_blend = 7 if lvl >= 4 else 5
        mipmap = 4
        vm_ao = 2
        adv_cull = 2
        frame_q = 3
    else:  # default / normal / silent
        render_dist = 12 + lvl  # 13..17 chunks
        sim_dist = 10
        ent_scale = "1.25" if lvl >= 3 else "1.0"
        ao = "true" if lvl >= 2 else "false"
        biome_blend = min(7, lvl + 1)
        mipmap = 4 if lvl >= 2 else 3
        vm_ao = 2 if lvl >= 3 else 1
        adv_cull = 3
        frame_q = 2

    mc_fps = str(fps_limit) if fps_limit > 0 else "260"

    _write_options_updates(
        {
            "ao": ao,
            "biomeBlendRadius": str(biome_blend),
            "mipmapLevels": str(mipmap),
            "renderDistance": str(render_dist),
            "simulationDistance": str(sim_dist),
            "entityDistanceScaling": ent_scale,
            "maxFps": mc_fps,
            "enableVsync": "false",
            "gamma": "0.65" if lvl >= 4 else "0.55",
        }
    )

    vm_note = ""
    if VULKANMOD_JSON.exists():
        try:
            if not VULKANMOD_BAK.exists():
                shutil.copy2(VULKANMOD_JSON, VULKANMOD_BAK)
            vm = json.loads(VULKANMOD_JSON.read_text(encoding="utf-8"))
            vm["ambientOcclusion"] = vm_ao
            vm["advCulling"] = adv_cull
            vm["indirectDraw"] = True
            vm["entityCulling"] = True
            vm["backFaceCulling"] = True
            vm["uniqueOpaqueLayer"] = True
            vm["frameQueueSize"] = frame_q
            import os
            vm["builderThreads"] = max(2, min(12, (os.cpu_count() or 8) // 2))
            vm["textureAnimations"] = True
            VULKANMOD_JSON.write_text(json.dumps(vm, indent=2), encoding="utf-8")
            vm_note = f" + VulkanMod (AO:{vm_ao}, Culling:{adv_cull})"
        except Exception:
            pass

    return (
        True,
        f"Minecraft güncellendi: {render_dist} Chunk • Smooth Light:{'Açık' if ao == 'true' else 'Kapalı'} • Mipmap:{mipmap}x • Biome:{biome_blend}{vm_note}",
    )


def restore_minecraft_backup() -> tuple[bool, str]:
    restored = False
    if OPTIONS_BAK.exists():
        shutil.copy2(OPTIONS_BAK, OPTIONS_TXT)
        restored = True
    if VULKANMOD_BAK.exists():
        shutil.copy2(VULKANMOD_BAK, VULKANMOD_JSON)
        restored = True
    if restored:
        return True, "Minecraft orijinal ayarları yedekten geri yüklendi."
    return False, "Geri yüklenecek yedek bulunamadı."
