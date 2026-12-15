"""DLSS 4 / OptiScaler / Lossless Scaling manager for Windows 10/11."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from aether_win.config import CONFIG_DIR

DLSS_LIBRARY_DIR = CONFIG_DIR / "dlss_library"
OPTISCALER_DIR = CONFIG_DIR / "optiscaler"


@dataclass(frozen=True)
class DlssOption:
    id: str
    title: str
    badge: str
    desc: str


DLSS_VERSIONS: list[DlssOption] = [
    DlssOption("auto_dlss4", "Otomatik — DLSS 4 (En Güncel)", "Önerilen (NVIDIA)", "NVIDIA App / sürücü üzerinden en yeni DLSS 4 Transformer modeline yükseltir."),
    DlssOption("dlss4_transformer", "DLSS 4 — Transformer (Preset K)", "En Net Görüntü", "Yeni nesil Transformer AI modeli: minimum ghosting, yüksek detay keskinliği."),
    DlssOption("dlss38_cnn", "DLSS 3.8 — CNN (Preset E)", "Hafif / Klasik", "Klasik CNN modeli: daha düşük GPU/VRAM maliyeti, eski oyunlarda uyumluluk."),
    DlssOption("game_default", "Oyun Varsayılanı", "Dokunulmaz", "Oyunun kendi içindeki DLSS DLL sürümünü değiştirmez."),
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


def ensure_swapper_dirs() -> None:
    DLSS_LIBRARY_DIR.mkdir(parents=True, exist_ok=True)
    OPTISCALER_DIR.mkdir(parents=True, exist_ok=True)


def list_library_dlss_dlls() -> list[Path]:
    ensure_swapper_dirs()
    return sorted(DLSS_LIBRARY_DIR.glob("*.dll"))


def list_optiscaler_files() -> list[Path]:
    ensure_swapper_dirs()
    return sorted(OPTISCALER_DIR.glob("*"))


def scan_game_dlss_files(install_dir: Path) -> list[str]:
    found: list[str] = []
    if not install_dir.is_dir():
        return found
    targets = {"nvngx_dlss.dll", "nvngx_dlssg.dll", "nvngx_dlssd.dll", "optiscaler.ini", "nvngx.ini"}
    try:
        for pat in ("*", "*/*", "*/*/*"):
            for p in install_dir.glob(pat):
                if p.is_file() and p.name.lower() in targets:
                    rel = str(p.relative_to(install_dir))
                    if rel not in found:
                        found.append(rel)
    except Exception:
        pass
    return found
