"""Windows Aether Enchant Engine: ReShade preset generator, Minecraft options/VulkanMod enhancer, & Cache Cleaner."""

from __future__ import annotations

import json
import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from aether_win.config import CONFIG_DIR

RESHADE_PRESET = CONFIG_DIR / "AetherEnchant.ini"


def _mc_dir() -> Path:
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        if appdata:
            return Path(appdata) / ".minecraft"
    return Path.home() / ".minecraft"


@dataclass(frozen=True)
class EnchantLevelSpec:
    level: int
    roman: str
    title: str
    desc: str
    sharpness: float
    vibrance: float
    default_aa: str
    tonemap: bool
    deband: bool


ENCHANT_LEVELS: dict[int, EnchantLevelSpec] = {
    1: EnchantLevelSpec(1, "I", "Seviye I — Keskin Netlik", "CAS keskinleştirme ile bulanıklığı kaldırır (~%1 GPU).", 0.35, 0.0, "off", False, False),
    2: EnchantLevelSpec(2, "II", "Seviye II — Canlılık & Netlik", "CAS + Vibrance ile daha temiz dokular ve canlı renkler.", 0.50, 0.25, "fxaa", False, False),
    3: EnchantLevelSpec(3, "III", "Seviye III — SMAA + Dengeli", "SMAA kenar yumuşatma + keskinleştirme + doygunluk dengesi.", 0.60, 0.35, "smaa", False, False),
    4: EnchantLevelSpec(4, "IV", "Seviye IV — Sinematik Tonemap", "Filmic tonemapping, derin kontrast, canlılık ve temiz SMAA.", 0.72, 0.45, "smaa_cas", True, False),
    5: EnchantLevelSpec(5, "V", "Seviye V — Maksimum Efsun", "Tam kalite: SMAA+CAS, Vibrance, Tonemap ve De-band katmanları.", 0.85, 0.55, "smaa_cas", True, True),
}

ENCHANT_PRESETS: dict[str, dict] = {
    "universal": {"label": "Evrensel Netlik", "desc": "Tüm DX11/DX12/Vulkan oyunlarda temiz keskinleştirme ve doğal renk.", "sharpness": 0.45, "vibrance": 0.20},
    "genshin": {"label": "Genshin / Anime RPG", "desc": "Anime dokularını parlatan keskin kenarlar ve doygun gökyüzü.", "sharpness": 0.62, "vibrance": 0.36},
    "minecraft": {"label": "Minecraft (Sodium / Iris)", "desc": "Blok kenarları için net keskinlik + Minecraft options.txt/VulkanMod ayarı.", "sharpness": 0.50, "vibrance": 0.28},
}

AA_OPTIONS = [
    ("off", "Kapalı", "Sıfır gecikme — rekabetçi FPS için en hızlı"),
    ("fxaa", "FXAA", "Çok hafif kenar yumuşatma (~%1 FPS)"),
    ("smaa", "SMAA", "Bulanıklaştırmadan temiz kenar yumuşatma (~%2 FPS)"),
    ("smaa_cas", "SMAA + CAS", "Temiz kenar + keskin detay (Genshin/AAA için ideal)"),
    ("dlaa", "DLAA (AI Native)", "AI Native kenar yumuşatma — en yüksek kalite"),
]
AF_OPTIONS = [("game", "Oyun Varsayılanı"), ("4x", "4x"), ("8x", "8x"), ("16x", "16x (Önerilen)")]
REFLEX_OPTIONS = [("off", "Kapalı"), ("on", "Açık (Düşük Gecikme)"), ("boost", "Açık + Boost (E-Spor)")]
RES_SCALE_OPTIONS = [(100, "%100 Native"), (85, "%85 Kalite"), (77, "%77 Dengeli"), (67, "%67 Perf."), (50, "%50 Ekstrem")]
FPS_LIMIT_OPTIONS = [(0, "Limitsiz"), (60, "60 FPS"), (90, "90 FPS"), (120, "120 FPS"), (144, "144 FPS"), (165, "165 FPS"), (240, "240 FPS")]


def write_reshade_preset(
    level: int,
    sharpness: float = 0.45,
    vibrance: float = 0.25,
    anti_aliasing: str = "smaa",
    tonemapping: bool = False,
    debanding: bool = False,
) -> Path:
    """Write a clean ReShade-compatible AetherEnchant.ini preset for Windows games."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    lvl = max(1, min(5, int(level)))
    techs = ["CAS.fx"]
    if lvl >= 2 or vibrance > 0.05:
        techs.append("Vibrance.fx")
    if anti_aliasing == "fxaa":
        techs.append("FXAA.fx")
    elif anti_aliasing in ("smaa", "smaa_cas", "dlaa"):
        techs.append("SMAA.fx")
    if tonemapping or lvl >= 4:
        techs.append("Tonemap.fx")
    if debanding or lvl >= 5:
        techs.append("Deband.fx")

    lines = [
        f"PreprocessorDefinitions=",
        f"Techniques={','.join(techs)}",
        "",
        "[CAS.fx]",
        f"Sharpening={sharpness:.3f}",
        "",
        "[Vibrance.fx]",
        f"Vibrance={vibrance:.3f}",
        "",
        "[Tonemap.fx]",
        "Exposure=0.000",
        "Gamma=1.040",
        "",
        "[Deband.fx]",
        "Threshold=0.004",
    ]
    RESHADE_PRESET.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return RESHADE_PRESET


def apply_enchant_to_minecraft(level: int, enabled: bool = True) -> tuple[bool, str]:
    mc = _mc_dir()
    opts_txt = mc / "options.txt"
    opts_bak = mc / "options.txt.aether.bak"
    vm_json = mc / "config" / "vulkanmod_settings.json"
    vm_bak = mc / "config" / "vulkanmod_settings.json.aether.bak"

    if not enabled:
        return restore_minecraft_backup()
    if not opts_txt.exists():
        return False, "Minecraft options.txt bulunamadı (%APPDATA%\\.minecraft)"

    if not opts_bak.exists():
        shutil.copy2(opts_txt, opts_bak)

    lvl = max(1, min(5, int(level)))
    if lvl == 1:
        ao, blend, mipmap, rd, sd, ent, vm_ao, cull = "false", 0, 1, 10, 8, "0.65", 0, 2
    elif lvl == 2:
        ao, blend, mipmap, rd, sd, ent, vm_ao, cull = "true", 2, 2, 12, 10, "0.85", 1, 2
    elif lvl == 3:
        ao, blend, mipmap, rd, sd, ent, vm_ao, cull = "true", 4, 4, 16, 12, "1.0", 2, 3
    elif lvl == 4:
        ao, blend, mipmap, rd, sd, ent, vm_ao, cull = "true", 6, 4, 20, 14, "1.2", 2, 3
    else:
        ao, blend, mipmap, rd, sd, ent, vm_ao, cull = "true", 7, 4, 24, 16, "1.5", 2, 3

    updates = {
        "ao": ao,
        "biomeBlendRadius": str(blend),
        "mipmapLevels": str(mipmap),
        "renderDistance": str(rd),
        "simulationDistance": str(sd),
        "entityDistanceScaling": ent,
        "enableVsync": "false",
    }
    lines = opts_txt.read_text(encoding="utf-8", errors="ignore").splitlines()
    seen: set[str] = set()
    out_lines: list[str] = []
    for ln in lines:
        if ":" in ln:
            k = ln.split(":", 1)[0].strip()
            if k in updates:
                out_lines.append(f"{k}:{updates[k]}")
                seen.add(k)
                continue
        out_lines.append(ln)
    for k, v in updates.items():
        if k not in seen:
            out_lines.append(f"{k}:{v}")
    opts_txt.write_text("\n".join(out_lines) + "\n", encoding="utf-8")

    if vm_json.exists():
        try:
            if not vm_bak.exists():
                shutil.copy2(vm_json, vm_bak)
            vm = json.loads(vm_json.read_text(encoding="utf-8"))
            vm["ambientOcclusion"] = vm_ao
            vm["advCulling"] = cull
            vm["indirectDraw"] = True
            vm["entityCulling"] = True
            vm["builderThreads"] = max(2, min(12, (os.cpu_count() or 8) // 2))
            vm_json.write_text(json.dumps(vm, indent=2), encoding="utf-8")
        except Exception:
            pass
    return True, f"Minecraft güncellendi: {rd} Chunk • Mipmap {mipmap}x • Biome {blend}"


def restore_minecraft_backup() -> tuple[bool, str]:
    mc = _mc_dir()
    restored = False
    for bak, orig in (
        (mc / "options.txt.aether.bak", mc / "options.txt"),
        (mc / "config" / "vulkanmod_settings.json.aether.bak", mc / "config" / "vulkanmod_settings.json"),
    ):
        if bak.exists():
            shutil.copy2(bak, orig)
            restored = True
    return (True, "Minecraft yedekten geri yüklendi.") if restored else (False, "Yedek bulunamadı.")


@dataclass
class CacheEntry:
    name: str
    path: Path
    size_mb: float


def scan_shader_caches() -> list[CacheEntry]:
    if sys.platform != "win32":
        return []
    local = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
    candidates = [
        ("NVIDIA DXCache", local / "NVIDIA" / "DXCache"),
        ("NVIDIA GLCache", local / "NVIDIA" / "GLCache"),
        ("AMD DxCache", local / "AMD" / "DxCache"),
        ("DirectX Shader Cache", local / "D3DSCache"),
    ]
    out: list[CacheEntry] = []
    for name, p in candidates:
        if p.is_dir():
            total = sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
            out.append(CacheEntry(name=name, path=p, size_mb=total / (1024 * 1024)))
    return out


def clear_shader_caches() -> tuple[bool, str]:
    freed = 0.0
    for item in scan_shader_caches():
        for ch in list(item.path.iterdir()):
            try:
                if ch.is_dir():
                    sz = sum(f.stat().st_size for f in ch.rglob("*") if f.is_file())
                    shutil.rmtree(ch, ignore_errors=True)
                    freed += sz / (1024 * 1024)
                else:
                    sz = ch.stat().st_size
                    ch.unlink(missing_ok=True)
                    freed += sz / (1024 * 1024)
            except Exception:
                pass
    return True, f"Shader önbelleği temizlendi (~{freed:.1f} MB boşaltıldı)"
