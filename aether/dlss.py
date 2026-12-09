"""DLSS version/model preset, Frame Generation (DLSS 3/4/MFG), and Mod/OptiScaler manager."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DlssOption:
    id: str
    title: str
    badge: str
    desc: str


DLSS_VERSIONS: list[DlssOption] = [
    DlssOption(
        id="auto_dlss4",
        title="Otomatik — DLSS 4 (En Güncel)",
        badge="Önerilen (NVIDIA)",
        desc="Proton/Sürücü üzerinden en yeni DLSS 4 Transformer modeline otomatik yükseltir.",
    ),
    DlssOption(
        id="dlss4_transformer",
        title="DLSS 4 — Transformer (Preset K)",
        badge="En Net Görüntü",
        desc="Yeni nesil Transformer AI modeli: minimum ghosting, yüksek detay keskinliği.",
    ),
    DlssOption(
        id="dlss38_cnn",
        title="DLSS 3.8 — CNN (Preset E)",
        badge="Hafif / Klasik",
        desc="Klasik CNN modeli: daha düşük GPU/VRAM maliyeti, eski oyunlarda yüksek uyumluluk.",
    ),
    DlssOption(
        id="game_default",
        title="Oyun Varsayılanı",
        badge="Dokunulmaz",
        desc="Oyunun kendi içindeki DLSS DLL sürümünü ve preset'ini değiştirmez.",
    ),
]

DLSS_QUALITIES: list[tuple[str, str, str]] = [
    ("dlaa", "DLAA (Native)", "%100 iç çözünürlük, en iyi AI kenar yumuşatma"),
    ("quality", "Quality", "%67 iç çözünürlük — kalite ve FPS dengesi"),
    ("balanced", "Balanced", "%58 iç çözünürlük — dengeli FPS ve netlik"),
    ("performance", "Performance", "%50 iç çözünürlük — yüksek FPS artışı"),
    ("ultra_performance", "Ultra Performance", "%33 iç çözünürlük — maksimum FPS"),
]

FRAME_GEN_MODES: list[tuple[str, str, str]] = [
    ("off", "Kapalı", "Oyun içi varsayılan veya FG kapalı"),
    ("2x", "2x Frame Gen (DLSS 3/4)", "Her kare arasına 1 AI kare ekler (~2x akıcılık)"),
    ("3x", "3x Multi Frame Gen (RTX 50)", "Blackwell (RTX 50) özel 3x MFG"),
    ("4x", "4x Multi Frame Gen (RTX 50)", "Blackwell (RTX 50) maksimum akıcılık (4x MFG)"),
]


def build_dlss_env(
    dlss_version: str = "auto_dlss4",
    dlss_quality: str = "balanced",
    frame_gen: str = "off",
    optiscaler: bool = False,
    dll_overrides: str = "",
) -> dict[str, str]:
    """Build real Proton/NVIDIA driver environment variables for DLSS & mods."""
    env: dict[str, str] = {}

    if dlss_version != "game_default":
        env["PROTON_ENABLE_NVAPI"] = "1"
        env["DXVK_ENABLE_NVAPI"] = "1"
        env["PROTON_HIDE_NVIDIA_GPU"] = "0"

    drs_settings: list[str] = []

    if dlss_version == "auto_dlss4":
        env["PROTON_DLSS_UPGRADE"] = "1"
        drs_settings.append("ngx_dlss_sr_override=on")
        drs_settings.append("ngx_dlss_rr_override=on")
        drs_settings.append("ngx_dlss_sr_override_render_preset_selection=render_preset_latest")
    elif dlss_version == "dlss4_transformer":
        env["PROTON_DLSS_UPGRADE"] = "1"
        drs_settings.append("ngx_dlss_sr_override=on")
        drs_settings.append("ngx_dlss_rr_override=on")
        drs_settings.append("ngx_dlss_sr_override_render_preset_selection=render_preset_k")
    elif dlss_version == "dlss38_cnn":
        drs_settings.append("ngx_dlss_sr_override=on")
        drs_settings.append("ngx_dlss_sr_override_render_preset_selection=render_preset_e")

    if dlss_quality == "dlaa" and dlss_version != "game_default":
        drs_settings.append("ngx_dlss_sr_override_scaling_ratio=100")

    if frame_gen != "off":
        drs_settings.append("ngx_dlss_fg_override=on")
        if frame_gen == "2x":
            drs_settings.append("ngx_dlssg_multi_frame_count=1")
        elif frame_gen == "3x":
            drs_settings.append("ngx_dlssg_multi_frame_count=2")
        elif frame_gen == "4x":
            drs_settings.append("ngx_dlssg_multi_frame_count=3")

    if drs_settings:
        env["DXVK_NVAPI_DRS_SETTINGS"] = ",".join(drs_settings)

    overrides: list[str] = []
    if optiscaler:
        # OptiScaler typically hooks via dxgi.dll or nvngx.dll
        overrides.append("dxgi=n,b")
    if dll_overrides.strip():
        overrides.append(dll_overrides.strip())
    if overrides:
        env["WINEDLLOVERRIDES"] = ";".join(overrides)

    return env


def scan_game_dlss_files(install_dir: Path) -> list[str]:
    """Quickly scan a game directory (up to depth 4) for DLSS / OptiScaler DLLs."""
    found: list[str] = []
    if not install_dir.is_dir():
        return found
    targets = {
        "nvngx_dlss.dll",
        "nvngx_dlssg.dll",
        "nvngx_dlssd.dll",
        "optiscaler.ini",
        "nvngx.ini",
    }
    try:
        for depth_pattern in ("*", "*/*", "*/*/*", "*/*/*/*"):
            for p in install_dir.glob(depth_pattern):
                if p.is_file() and p.name.lower() in targets:
                    rel = str(p.relative_to(install_dir))
                    if rel not in found:
                        found.append(rel)
    except Exception:
        pass
    return found
