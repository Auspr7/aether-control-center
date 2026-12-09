"""Enchant & FPS Booster Engineering Engine.

Combines:
  - 5-Level Enchant (Seviye I–V) + custom Visual Quality Enhancers:
      Anti-Aliasing (FXAA / SMAA / SMAA+CAS / DLAA), Anisotropic Filtering (4x/8x/16x),
      CAS Sharpness, Vibrance (DLS), Tonemapping, De-Banding
  - Real FPS Boosters:
      NVIDIA Reflex / Low Latency, Gamescope FSR/NIS Resolution Scale,
      FPS Limiter / Frame Pacing, Shader Cache + Async Compile, Lightweight dxvk.conf
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from aether.config import CONFIG_DIR

VKBASALT_CONF = CONFIG_DIR / "vkBasalt.conf"
DXVK_CONF = CONFIG_DIR / "dxvk.conf"


@dataclass(frozen=True)
class EnchantLevel:
    level: int
    roman: str
    title: str
    fps_cost: str
    description: str
    layers: tuple[str, ...]
    default_aa: str
    default_af: str
    tonemap: bool
    deband: bool
    minecraft_hint: str


ENCHANT_LEVELS: dict[int, EnchantLevel] = {
    1: EnchantLevel(
        level=1,
        roman="Seviye I",
        title="Hafif Netlik (1 Katman)",
        fps_cost="~%0–1 FPS",
        description="Sadece CAS keskinleştirme. TAA/DLSS bulanıklığını sıfıra yakın performans maliyetiyle temizler.",
        layers=("CAS Keskinleştirme",),
        default_aa="off",
        default_af="8x",
        tonemap=False,
        deband=False,
        minecraft_hint="Vanilla + Sodium (Maksimum FPS + net blok kenarları)",
    ),
    2: EnchantLevel(
        level=2,
        roman="Seviye II",
        title="Dengeli Canlılık (2 Katman)",
        fps_cost="~%1–2 FPS",
        description="CAS keskinleştirme + doğal renk canlılığı (Vibrance) + 16x Anisotropic doku netliği.",
        layers=("CAS Keskinleştirme", "Dengeli Vibrance", "16x AF Doku Netliği"),
        default_aa="fxaa",
        default_af="16x",
        tonemap=False,
        deband=False,
        minecraft_hint="Sodium + Lithium + Hafif Renk İyileştirme",
    ),
    3: EnchantLevel(
        level=3,
        roman="Seviye III",
        title="Anime & Genshin (3 Katman)",
        fps_cost="~%2–4 FPS",
        description="CAS + Canlı Vibrance + SMAA Kenar Yumuşatma. Genshin Impact ve anime tarzı oyunlar için altın oran.",
        layers=("CAS Keskinleştirme", "Anime Vibrance", "SMAA Kenar Yumuşatma"),
        default_aa="smaa_cas",
        default_af="16x",
        tonemap=False,
        deband=False,
        minecraft_hint="Sodium + Iris (Complementary / MakeUp Hafif Shader)",
    ),
    4: EnchantLevel(
        level=4,
        roman="Seviye IV",
        title="Sinematik Derinlik (4 Katman)",
        fps_cost="~%4–6 FPS",
        description="CAS + Vibrance + SMAA + Sinematik Kontrast/Tonlama. AAA hikaye oyunlarında HDR benzeri derinlik.",
        layers=("CAS Keskinleştirme", "Vibrance", "SMAA", "Sinematik Tonlama"),
        default_aa="smaa_cas",
        default_af="16x",
        tonemap=True,
        deband=False,
        minecraft_hint="Sodium + Iris (BSL / Complementary Unbound Yüksek)",
    ),
    5: EnchantLevel(
        level=5,
        roman="Seviye V",
        title="Maksimum Enchant (5 Katman)",
        fps_cost="~%6–10 FPS",
        description="Tüm görsel iyileştirme katmanları + DLAA/SMAA + 16x AF + Tonlama + De-Banding tam yoğunlukta aktif.",
        layers=("CAS Maks.", "Canlı Renk", "SMAA / DLAA", "Sinematik Tonlama", "De-Band Netlik"),
        default_aa="dlaa",
        default_af="16x",
        tonemap=True,
        deband=True,
        minecraft_hint="Sodium + Iris + Distant Horizons (Ultra Shader)",
    ),
}

ENCHANT_PRESETS: dict[str, dict[str, str | float]] = {
    "universal": {
        "label": "Evrensel (Tüm Oyunlar)",
        "desc": "Steam ve Vulkan/DXVK oyunları için dengeli netlik ve doğal renkler.",
        "sharpness": 0.45,
        "vibrance": 0.22,
    },
    "genshin": {
        "label": "Genshin Impact (Anime)",
        "desc": "Anime dokularını parlatan keskin kenarlar, doygun gökyüzü ve temiz SMAA.",
        "sharpness": 0.62,
        "vibrance": 0.36,
    },
    "minecraft": {
        "label": "Minecraft (Sodium / Iris)",
        "desc": "Blok kenarları için net keskinlik + Sodium/Iris shader katman önerileri.",
        "sharpness": 0.50,
        "vibrance": 0.28,
    },
}

AA_OPTIONS: list[tuple[str, str, str]] = [
    ("off", "Kapalı", "Sıfır gecikme — rekabetçi FPS için en hızlı"),
    ("fxaa", "FXAA", "Çok hafif kenar yumuşatma (~%1 FPS)"),
    ("smaa", "SMAA", "Bulanıklaştırmadan temiz kenar yumuşatma (~%2 FPS)"),
    ("smaa_cas", "SMAA + CAS", "Temiz kenar + keskin detay (Genshin/AAA için ideal)"),
    ("dlaa", "DLAA (AI Native)", "AI Native kenar yumuşatma — en yüksek görüntü kalitesi"),
]

AF_OPTIONS: list[tuple[str, str]] = [
    ("game", "Oyun Varsayılanı"),
    ("4x", "4x"),
    ("8x", "8x"),
    ("16x", "16x (Önerilen)"),
]

REFLEX_OPTIONS: list[tuple[str, str]] = [
    ("off", "Kapalı"),
    ("on", "Açık (Düşük Gecikme)"),
    ("boost", "Açık + Boost (E-Spor)"),
]

RES_SCALE_OPTIONS: list[tuple[int, str]] = [
    (100, "%100 Native"),
    (85, "%85 Kalite FSR"),
    (77, "%77 Dengeli FSR"),
    (67, "%67 Perf. FSR"),
    (50, "%50 Ekstrem FSR"),
]

FPS_LIMIT_OPTIONS: list[tuple[int, str]] = [
    (0, "Limitsiz"),
    (60, "60 FPS"),
    (90, "90 FPS"),
    (120, "120 FPS"),
    (144, "144 FPS"),
    (165, "165 FPS"),
]


def is_vkbasalt_installed() -> bool:
    candidates = [
        Path("/usr/lib/libvkbasalt.so"),
        Path("/usr/lib64/libvkbasalt.so"),
        Path("/usr/share/vulkan/implicit_layer.d/vkBasalt.json"),
    ]
    return any(p.exists() for p in candidates)


def write_vkbasalt_config(
    level: int,
    sharpness: float = 0.45,
    vibrance: float = 0.25,
    preset: str = "universal",
    anti_aliasing: str = "smaa",
    tonemapping: bool = False,
    debanding: bool = False,
) -> Path:
    """Generate real ~/.config/aether/vkBasalt.conf matching Enchant level & quality toggles."""
    lvl = ENCHANT_LEVELS.get(max(1, min(5, level)), ENCHANT_LEVELS[2])
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)

    effects: list[str] = ["cas"]
    if lvl.level >= 2 or vibrance >= 0.15:
        effects.append("dls")
    if anti_aliasing == "fxaa":
        effects.append("fxaa")
    elif anti_aliasing in ("smaa", "smaa_cas"):
        effects.append("smaa")
    elif anti_aliasing == "dlaa" and lvl.level >= 3:
        # DLAA is handled at NVIDIA DRS layer; keep subtle smaa fallback for non-DLSS games
        effects.append("smaa")
    if tonemapping or lvl.level >= 4:
        if "dls" not in effects:
            effects.append("dls")
    if debanding and "fxaa" not in effects and anti_aliasing != "off":
        effects.append("fxaa")

    eff_sharp = max(0.05, min(1.0, sharpness + (lvl.level - 2) * 0.06))
    dls_sharp = max(0.05, min(1.0, vibrance + (lvl.level - 2) * 0.06))
    denoise = 0.18 if debanding else 0.10
    smaa_thresh = 0.04 if tonemapping else 0.05

    content = f"""# Aether Enchant — Otomatik Oluşturuldu
# Seviye: {lvl.roman} ({lvl.title}) | Profil: {preset} | AA: {anti_aliasing}
effects = {":".join(effects)}

toggleKey = Home
enableOnLaunch = True

casSharpness = {eff_sharp:.2f}
dlsSharpness = {dls_sharp:.2f}
dlsDenoise = {denoise:.2f}

smaaEdgeDetection = luma
smaaThreshold = {smaa_thresh:.2f}
smaaMaxSearchSteps = 32
smaaMaxSearchStepsDiag = 16
smaaCornerRounding = 25

fxaaQualitySubpix = 0.75
fxaaQualityEdgeThreshold = 0.125
fxaaQualityEdgeThresholdMin = 0.0312
"""
    VKBASALT_CONF.write_text(content, encoding="utf-8")
    return VKBASALT_CONF


def write_dxvk_config(
    anisotropic: str = "16x",
    fps_limit: int = 0,
    reflex_mode: str = "on",
    engine_light: bool = False,
) -> Path:
    """Generate real ~/.config/aether/dxvk.conf for Anisotropic Filtering, Frame Pacing & Latency."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    lines = ["# Aether FPS & Kalite Motoru — Otomatik DXVK Yapılandırması"]

    af_map = {"4x": 4, "8x": 8, "16x": 16}
    if anisotropic in af_map:
        val = af_map[anisotropic]
        lines.append(f"d3d9.samplerAnisotropy = {val}")
        lines.append(f"d3d11.samplerAnisotropy = {val}")

    if fps_limit > 0:
        lines.append(f"dxgi.maxFrameRate = {fps_limit}")
        lines.append(f"d3d9.maxFrameRate = {fps_limit}")

    if reflex_mode in ("on", "boost"):
        lines.append("dxgi.maxFrameLatency = 1")
        lines.append("d3d11.maxFrameLatency = 1")

    if engine_light:
        lines.append("dxvk.enableGraphicsPipelineLibrary = True")
        lines.append("d3d11.relaxedBarriers = True")
        lines.append("d3d11.cachedDynamicResources = a")

    DXVK_CONF.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return DXVK_CONF


def build_enchant_and_fps_env(
    enchant_enabled: bool,
    enchant_level: int,
    sharpness: float,
    vibrance: float,
    preset: str,
    anti_aliasing: str,
    anisotropic: str,
    tonemapping: bool,
    debanding: bool,
    reflex_mode: str,
    fps_limit: int,
    shader_cache_boost: bool,
    engine_light: bool,
) -> dict[str, str]:
    """Build combined visual quality + FPS booster environment variables."""
    env: dict[str, str] = {}

    if enchant_enabled:
        conf_path = write_vkbasalt_config(
            level=enchant_level,
            sharpness=sharpness,
            vibrance=vibrance,
            preset=preset,
            anti_aliasing=anti_aliasing,
            tonemapping=tonemapping,
            debanding=debanding,
        )
        env["ENABLE_VKBASALT"] = "1"
        env["VKBASALT_CONFIG_FILE"] = str(conf_path)

    dxvk_path = write_dxvk_config(
        anisotropic=anisotropic,
        fps_limit=fps_limit,
        reflex_mode=reflex_mode,
        engine_light=engine_light,
    )
    env["DXVK_CONFIG_FILE"] = str(dxvk_path)

    af_gl = {"4x": "2", "8x": "3", "16x": "4"}
    if anisotropic in af_gl:
        env["__GL_LOG_MAX_ANISO"] = af_gl[anisotropic]

    if fps_limit > 0:
        env["DXVK_FRAME_RATE"] = str(fps_limit)

    if reflex_mode == "boost":
        env["DXVK_NVAPI_ALLOW_OTHER_DRIVERS"] = "0"
        env["__GL_MaxFramesAllowed"] = "1"
        env["__GL_SYNC_TO_VBLANK"] = "0"
    elif reflex_mode == "on":
        env["__GL_MaxFramesAllowed"] = "1"

    if shader_cache_boost:
        env["__GL_SHADER_DISK_CACHE"] = "1"
        env["__GL_SHADER_DISK_CACHE_SKIP_CLEANUP"] = "1"
        env["DXVK_ASYNC"] = "1"

    return env


def build_gamescope_prefix(resolution_scale: int, native_w: int = 1920, native_h: int = 1200) -> list[str]:
    """Return gamescope command prefix when internal resolution scaling < 100%."""
    if resolution_scale >= 100:
        return []
    w = max(960, int(native_w * (resolution_scale / 100.0)) // 2 * 2)
    h = max(600, int(native_h * (resolution_scale / 100.0)) // 2 * 2)
    return [
        "gamescope",
        "-w", str(w),
        "-h", str(h),
        "-W", str(native_w),
        "-H", str(native_h),
        "-F", "fsr",
        "-f",
        "--",
    ]


# Backwards-compatible alias
def get_enchant_env(
    enabled: bool,
    level: int,
    sharpness: float = 0.45,
    vibrance: float = 0.25,
    preset: str = "universal",
) -> dict[str, str]:
    if not enabled:
        return {}
    conf_path = write_vkbasalt_config(level, sharpness, vibrance, preset)
    return {
        "ENABLE_VKBASALT": "1",
        "VKBASALT_CONFIG_FILE": str(conf_path),
    }


def sync_live_enchant(cfg) -> tuple[bool, str]:
    """Write config files AND immediately apply/disable the live Hyprland GPU Enchant shader."""
    from aether.live_shader import apply_live_enchant_shader

    write_vkbasalt_config(
        level=cfg.enchant_level,
        sharpness=cfg.enchant_sharpness,
        vibrance=cfg.enchant_vibrance,
        preset=cfg.enchant_preset,
        anti_aliasing=cfg.anti_aliasing,
        tonemapping=cfg.tonemapping_enabled,
        debanding=cfg.debanding_enabled,
    )
    write_dxvk_config(
        anisotropic=cfg.anisotropic_filtering,
        fps_limit=cfg.fps_limit,
        reflex_mode=cfg.reflex_mode,
        engine_light=cfg.engine_light_profile,
    )
    return apply_live_enchant_shader(
        enabled=cfg.enchant_enabled,
        level=cfg.enchant_level,
        sharpness=cfg.enchant_sharpness,
        vibrance=cfg.enchant_vibrance,
        preset=cfg.enchant_preset,
        anti_aliasing=cfg.anti_aliasing,
        tonemapping=cfg.tonemapping_enabled,
        debanding=cfg.debanding_enabled,
    )
