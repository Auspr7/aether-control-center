"""NVIDIA App-style Smart Game Optimization Engine tuned dynamically to detected Linux hardware."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from aether.sysinfo import get_system_profile


@dataclass(frozen=True)
class GameGenre:
    id: str
    label: str
    desc: str


GAME_GENRES: list[GameGenre] = [
    GameGenre("fps_competitive", "Rekabetçi FPS", "CS2, Valorant, Apex, Overwatch — düşük gecikme & yüksek FPS"),
    GameGenre("open_world_anime", "Açık Dünya / Anime RPG", "Genshin Impact, Wuthering Waves, Honkai — canlı görsel & akıcılık"),
    GameGenre("sandbox_voxel", "Sandbox / Voxel", "Minecraft (Sodium/Iris), Terraria — yüksek görüş mesafesi & shader"),
    GameGenre("aaa_cinematic", "AAA Hikaye / Sinematik", "Cyberpunk 2077, RDR2, Witcher 3, Elden Ring — DLSS/FSR & yüksek kalite"),
    GameGenre("racing_sim", "Yarış / Simülasyon", "Forza, Assetto Corsa, F1 — akıcı frame-time & net uzak dokular"),
    GameGenre("strategy_indie", "Strateji / MOBA / Indie", "LoL, Dota 2, Hades, Balatro — sessiz, keskin, serin çalışma"),
]

GENRE_BY_ID = {g.id: g for g in GAME_GENRES}

SLIDER_LABELS = {
    1: "Maks. FPS (E-Spor)",
    2: "Performans Odaklı",
    3: "Dengeli (Donanım Önerilen)",
    4: "Kalite Odaklı",
    5: "Maks. Kalite (Ultra)",
}


@dataclass(frozen=True)
class OptimizationPlan:
    genre_id: str
    quality_tier: int               # 1 (Maks FPS) .. 5 (Maks Kalite)
    summary: str
    estimated_fps: str
    latency_note: str
    # Setting-by-setting NVIDIA App style table: (setting_name, recommended_value, reason)
    rows: list[tuple[str, str, str]]
    # Real Aether profile fields applied on 1-click!
    apply_payload: dict[str, Any]


def guess_genre(game_name: str, platform: str = "") -> str:
    n = game_name.lower()
    p = platform.lower()
    if "minecraft" in n or p == "minecraft":
        return "sandbox_voxel"
    if any(k in n for k in ("genshin", "wuthering", "honkai", "zenless", "anime", "tales of", "persona")):
        return "open_world_anime"
    if any(k in n for k in ("counter-strike", "cs2", "valorant", "apex", "overwatch", "call of duty", "warzone", "pubg", "rainbow six", "finals")):
        return "fps_competitive"
    if any(k in n for k in ("forza", "assetto", "f1 ", "dirt", "rally", "gran turismo", "need for speed", "euro truck")):
        return "racing_sim"
    if any(k in n for k in ("dota", "league", "civilization", "factorio", "stardew", "hades", "balatro", "hollow knight")):
        return "strategy_indie"
    return "aaa_cinematic"


def generate_optimization_plan(genre_id: str, tier: int) -> OptimizationPlan:
    """Compute concrete GPU/VRAM/CPU setting-by-setting recommendations."""
    t = max(1, min(5, int(tier)))
    prof = get_system_profile()
    gpu_lbl = prof.gpu_name
    vram_txt = f"{prof.gpu_vram_gb}GB" if prof.gpu_vram_gb > 0 else "Paylaşımlı"
    is_nv = prof.gpu_vendor == "nvidia"
    upscaler_name = "DLSS 4" if is_nv else "FSR 3 / XeSS"
    fg_mfg_3 = "3x MFG (RTX 50)" if prof.is_rtx50 else "2x Frame Gen / LSFG"
    fg_mfg_4 = "4x MFG (RTX 50)" if prof.is_rtx50 else "3x LSFG Frame Gen"

    if genre_id == "fps_competitive":
        shadows = ["Çok Düşük", "Düşük", "Orta (Dinamik)", "Yüksek", "Yüksek"][t - 1]
        textures = ["Orta", "Yüksek", f"Yüksek ({vram_txt})", f"Yüksek ({vram_txt})", "Çok Yüksek"][t - 1]
        aa_disp = ["Kapalı", "CMAA2 / FXAA", "SMAA", "SMAA + CAS", "DLAA / 4x MSAA"][t - 1]
        aa_code = ["off", "fxaa", "smaa", "smaa_cas", "dlaa"][t - 1]
        dlss_q = ["performance", "balanced", "quality", "quality", "dlaa"][t - 1]
        dlss_disp = ["Performans / FSR Perf", "Dengeli", f"{upscaler_name} Quality", f"{upscaler_name} Quality", "DLAA / Native"][t - 1]
        fg_code = "off"
        fg_disp = "Kapalı (Rekabetçi gecikme koruması)"
        reflex = "boost" if t <= 3 else "on"
        ench_lvl = [1, 1, 2, 2, 3][t - 1]
        ench_on = t >= 3
        res_scale = [77, 85, 100, 100, 100][t - 1]
        mode_id = ["low_fps", "performance", "performance", "normal", "ultra"][t - 1]
        est_fps = ["280 – 380+ FPS", "220 – 300 FPS", "175 – 240 FPS", "145 – 190 FPS", "115 – 155 FPS"][t - 1]
        lat = "Ultra Düşük (~4–7 ms)" if t <= 3 else "Düşük (~8–11 ms)"
        fog = "Kapalı / Düşük" if t <= 3 else "Orta"
        rt = "Kapalı"
        fps_lim = 0
        summary = "Rekabetçi FPS'te giriş gecikmesini en aza indirip net görüş ve maksimum kare hızı hedeflenir."

    elif genre_id == "open_world_anime":
        shadows = ["Düşük", "Orta", "Yüksek", "Yüksek", "Çok Yüksek"][t - 1]
        textures = ["Orta", "Yüksek", "Yüksek", "Çok Yüksek", f"Ultra ({vram_txt})"][t - 1]
        aa_disp = ["FXAA", "SMAA", "SMAA + CAS", "SMAA + CAS", "DLAA / SMAA+CAS"][t - 1]
        aa_code = ["fxaa", "smaa", "smaa_cas", "smaa_cas", "dlaa"][t - 1]
        dlss_q = ["performance", "balanced", "quality", "quality", "dlaa"][t - 1]
        dlss_disp = [f"{upscaler_name} Perf / %80 Ölçek", f"{upscaler_name} Balanced", f"{upscaler_name} Quality", f"{upscaler_name} Quality", "Native + AA"][t - 1]
        fg_code = ["off", "2x", "2x", "2x", "3x"][t - 1]
        fg_disp = ["Kapalı", "2x FG (Akıcı)", "2x FG (Önerilen)", "2x FG", fg_mfg_3][t - 1]
        reflex = "on"
        ench_lvl = [1, 2, 3, 4, 5][t - 1]
        ench_on = True
        res_scale = [77, 85, 100, 100, 100][t - 1]
        mode_id = ["low_fps", "performance", "normal", "ultra", "ultra"][t - 1]
        est_fps = ["120+ FPS (Kilit Açık)", "100 – 120 FPS", "90 – 120 FPS", "75 – 105 FPS", "60 – 90 FPS"][t - 1]
        lat = "Düşük (~9–13 ms)"
        fog = ["Düşük", "Orta", "Yüksek", "Yüksek", "Maksimum"][t - 1]
        rt = "Kapalı" if t <= 4 else "Düşük / Yansımalar"
        fps_lim = 120 if t <= 3 else 0
        summary = "Genshin Impact ve açık dünya anime oyunlarında Enchant Seviye III–IV ile canlı renkler, keskin çizgiler ve sabit akıcılık."

    elif genre_id == "sandbox_voxel":
        shadows = ["Kapalı (Vanilla)", "Düşük", "Orta (Hafif Shader)", "Yüksek (BSL/Comp)", "Ultra Shader"][t - 1]
        textures = ["16x / 32x", "32x", "64x + 16x AF", "128x + 16x AF", "256x PBR + 16x AF"][t - 1]
        aa_disp = ["Kapalı", "FXAA", "SMAA", "SMAA + CAS", "TAA + CAS"][t - 1]
        aa_code = ["off", "fxaa", "smaa", "smaa_cas", "smaa_cas"][t - 1]
        dlss_q = ["balanced", "balanced", "quality", "quality", "dlaa"][t - 1]
        dlss_disp = ["Sodium + Lithium", "Sodium + Lithium", "Sodium + Iris (Hafif)", "Sodium + Iris (Yüksek)", "Iris + Distant Horizons"][t - 1]
        fg_code = "off"
        fg_disp = "Kapalı (Java/OpenGL)"
        reflex = "on"
        ench_lvl = [1, 2, 3, 4, 5][t - 1]
        ench_on = t >= 2
        res_scale = 100
        mode_id = ["performance", "performance", "normal", "ultra", "ultra"][t - 1]
        est_fps = ["350 – 500+ FPS", "240 – 350 FPS", "140 – 210 FPS (Shader)", "95 – 145 FPS (Shader)", "65 – 100 FPS (Ultra)"][t - 1]
        lat = "Çok Düşük (~5–9 ms)"
        fog = ["8–12 Chunk", "12–16 Chunk", "16–20 Chunk", "20–24 Chunk", "24–32 Chunk (DH)"][t - 1]
        rt = "Kapalı" if t <= 4 else "Shader Yansımaları"
        fps_lim = min(144, prof.max_hz) if t <= 3 else 0
        summary = f"Minecraft'ta {prof.cpu_name} tek çekirdek gücü + Sodium/Iris shader dengesi ve 16x AF ile cam gibi blok kenarları."

    elif genre_id == "racing_sim":
        shadows = ["Düşük", "Orta", "Yüksek", "Yüksek", "Ultra"][t - 1]
        textures = ["Yüksek", "Yüksek", f"Yüksek ({vram_txt})", "Çok Yüksek", "Ultra"][t - 1]
        aa_disp = ["FXAA", "SMAA", f"{upscaler_name} Quality", "DLAA / SMAA+CAS", "DLAA"][t - 1]
        aa_code = ["fxaa", "smaa", "smaa_cas", "dlaa", "dlaa"][t - 1]
        dlss_q = ["performance", "balanced", "quality", "quality", "dlaa"][t - 1]
        dlss_disp = [f"{upscaler_name} Perf", f"{upscaler_name} Balanced", f"{upscaler_name} Quality", f"{upscaler_name} Quality", "Native"][t - 1]
        fg_code = ["off", "off", "2x", "2x", "3x"][t - 1]
        fg_disp = ["Kapalı", "Kapalı (Keskin direksiyon)", "2x FG", "2x FG", fg_mfg_3][t - 1]
        reflex = "boost" if t <= 2 else "on"
        ench_lvl = [1, 2, 2, 3, 4][t - 1]
        ench_on = t >= 2
        res_scale = [85, 100, 100, 100, 100][t - 1]
        mode_id = ["performance", "performance", "normal", "ultra", "ultra"][t - 1]
        est_fps = [f"{prof.max_hz}+ FPS", "130 – 160 FPS", "105 – 135 FPS", "85 – 110 FPS", "65 – 90 FPS"][t - 1]
        lat = "Çok Düşük (~6–10 ms)"
        fog = "Orta" if t <= 3 else "Yüksek"
        rt = "Kapalı" if t <= 3 else "Araç Yansımaları (Orta)"
        fps_lim = min(144, prof.max_hz) if t <= 2 else 0
        summary = "Yarış oyunlarında yol dokuları için 16x Anisotropic Filtering ve sıfır takılma (SCX) önceliklendirilir."

    elif genre_id == "strategy_indie":
        shadows = ["Düşük", "Orta", "Yüksek", "Yüksek", "Ultra"][t - 1]
        textures = ["Yüksek", "Yüksek", "Ultra", "Ultra", "Ultra"][t - 1]
        aa_disp = ["FXAA", "SMAA", "SMAA + CAS", "SMAA + CAS", "DLAA / MSAA"][t - 1]
        aa_code = ["fxaa", "smaa", "smaa_cas", "smaa_cas", "dlaa"][t - 1]
        dlss_q = ["quality", "quality", "dlaa", "dlaa", "dlaa"][t - 1]
        dlss_disp = ["Native / Quality", "Native", "Native + CAS", "Native + CAS", "Native + AA"][t - 1]
        fg_code = "off"
        fg_disp = "Kapalı (Gerekli değil)"
        reflex = "on"
        ench_lvl = [1, 2, 2, 3, 4][t - 1]
        ench_on = t >= 2
        res_scale = 100
        mode_id = ["silent", "default", "normal", "normal", "ultra"][t - 1]
        est_fps = ["200+ FPS", f"{prof.max_hz}+ FPS", "144+ FPS", "120+ FPS", "100+ FPS"][t - 1]
        lat = "Düşük (~7–10 ms)"
        fog = "Orta" if t <= 2 else "Yüksek"
        rt = "Kapalı"
        fps_lim = 120
        summary = f"Strateji ve Indie oyunlarda {gpu_lbl} kartını yormadan sessiz, serin ve cam gibi net görüntü."

    else:  # aaa_cinematic
        shadows = ["Düşük", "Orta", "Yüksek", "Yüksek", "Ultra"][t - 1]
        textures = ["Orta", f"Yüksek ({vram_txt})", f"Yüksek ({vram_txt})", f"Yüksek ({vram_txt})", f"Yüksek/Ultra ({vram_txt})"][t - 1]
        aa_disp = ["FXAA", f"{upscaler_name} Balanced", upscaler_name, f"{upscaler_name} + SMAA", "DLAA / Quality"][t - 1]
        aa_code = ["fxaa", "smaa", "smaa_cas", "smaa_cas", "dlaa"][t - 1]
        dlss_q = ["ultra_performance", "performance", "balanced", "quality", "quality"][t - 1]
        dlss_disp = [f"{upscaler_name} Ultra Perf", f"{upscaler_name} Performance", f"{upscaler_name} Balanced", f"{upscaler_name} Quality", f"{upscaler_name} Quality / Native"][t - 1]
        fg_code = ["2x", "2x", "2x", "3x", "4x"][t - 1]
        fg_disp = ["2x FG", "2x FG", "2x Frame Gen", fg_mfg_3, fg_mfg_4][t - 1]
        reflex = "on"
        ench_lvl = [1, 2, 3, 4, 5][t - 1]
        ench_on = t >= 2
        res_scale = [67, 85, 100, 100, 100][t - 1]
        mode_id = ["low_fps", "performance", "performance", "ultra", "ultra"][t - 1]
        est_fps = ["110 – 150 FPS", "95 – 125 FPS", "80 – 110 FPS", "75 – 105 FPS (FG)", "60 – 90 FPS (FG)"][t - 1]
        lat = "Dengeli (~12–18 ms, Düşük Gecikme)"
        fog = ["Düşük", "Düşük", "Orta", "Yüksek", "Ultra"][t - 1]
        rt = ["Kapalı", "Kapalı", f"Kapalı ({vram_txt} VRAM Koruma)", "Orta (Yansımalar)", "Yüksek"][t - 1]
        fps_lim = 0
        summary = f"AAA oyunlarda {gpu_lbl} ({vram_txt} VRAM) sınırını aşmadan {upscaler_name} + Frame Gen ile yüksek görsel kalite."

    af_val = "8x" if t == 1 else "16x"
    dlss_ver = "dlss38_cnn" if t == 1 else "dlss4_transformer"
    preset_id = "genshin" if genre_id == "open_world_anime" else ("minecraft" if genre_id == "sandbox_voxel" else "universal")

    rows = [
        ("Gölge Kalitesi", shadows, "GPU yükünün en büyük kısmını belirler"),
        ("Doku Kalitesi (VRAM)", textures, f"{gpu_lbl} ({vram_txt}) VRAM taşma önleyici optimum"),
        ("Anti-Aliasing", aa_disp, "Kenar tırtıklanmasını temizler"),
        ("Anisotropic Filtering", af_val, "Yüzey ve yol dokularını sıfır FPS kaybıyla netleştirir"),
        ("Ölçekleme Teknolojisi", dlss_disp, f"{gpu_lbl} için gerçek FPS artışı"),
        ("Frame Generation", fg_disp, "Donanım / LSFG tabanlı akıcı kare üretimi"),
        ("Düşük Gecikme (Reflex/Anti-Lag)", "Açık + Boost" if reflex == "boost" else "Açık", "Giriş gecikmesini düşürür"),
        ("Volumetrik Sis / Görüş", fog, "FPS/kalite dengesinde yüksek etkili ayar"),
        ("Işın İzleme (Ray Tracing)", rt, f"{vram_txt} VRAM akıcılığını koruyacak şekilde seçildi"),
        ("Aether Enchant", f"Seviye {['I','II','III','IV','V'][ench_lvl-1]}" if ench_on else "Kapalı", "Katmanlı keskinleştirme & renk iyileştirme"),
    ]

    payload = {
        "genre": genre_id,
        "quality_tier": t,
        "mode": mode_id,
        "enchant_enabled": ench_on,
        "enchant_level": ench_lvl,
        "enchant_preset": preset_id,
        "anti_aliasing": aa_code,
        "anisotropic_filtering": af_val,
        "tonemapping_enabled": t >= 4,
        "debanding_enabled": t >= 5,
        "dlss_version": dlss_ver,
        "dlss_quality": dlss_q,
        "dlss_frame_gen": fg_code,
        "reflex_mode": reflex,
        "resolution_scale": res_scale,
        "fps_limit": fps_lim,
        "engine_light_profile": t <= 2,
    }

    return OptimizationPlan(
        genre_id=genre_id,
        quality_tier=t,
        summary=summary,
        estimated_fps=est_fps,
        latency_note=lat,
        rows=rows,
        apply_payload=payload,
    )
