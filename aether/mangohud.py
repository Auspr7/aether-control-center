"""Live MangoHud visual configurator (~/.config/MangoHud/MangoHud.conf)."""

from __future__ import annotations

from pathlib import Path

from aether.config import AetherConfig

MANGOHUD_CONF = Path.home() / ".config" / "MangoHud" / "MangoHud.conf"

POSITIONS = [
    ("top-left", "Sol Üst"),
    ("top-right", "Sağ Üst"),
    ("top-center", "Üst Orta"),
    ("bottom-left", "Sol Alt"),
    ("bottom-right", "Sağ Alt"),
]


def write_mangohud_config(cfg: AetherConfig) -> Path:
    """Write a clean, sleek MangoHud.conf matching user preferences."""
    MANGOHUD_CONF.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Aether Control Center — Otomatik MangoHud Yapılandırması",
        f"position={cfg.mangohud_position}",
        f"font_size={cfg.mangohud_font_size}",
        "background_alpha=0.45",
        "round_corners=8",
        "toggle_hud=Shift_R+F12",
    ]
    if cfg.mangohud_horizontal:
        lines.append("horizontal")
        lines.append("horizontal_stretch=0")
    if cfg.mangohud_show_fps:
        lines.append("fps")
    if cfg.mangohud_show_1low:
        lines.append("show_fps_limit")
        lines.append("fps_metrics=avg,0.01")
    if cfg.mangohud_show_frametime:
        lines.append("frame_timing=1")
    if cfg.mangohud_show_cpu:
        lines.append("cpu_stats")
        lines.append("cpu_temp")
        lines.append("cpu_mhz")
    if cfg.mangohud_show_gpu:
        lines.append("gpu_stats")
        lines.append("gpu_temp")
        lines.append("gpu_core_clock")
    if cfg.mangohud_show_power:
        lines.append("gpu_power")
        lines.append("cpu_power")
    if cfg.mangohud_show_vram_ram:
        lines.append("vram")
        lines.append("ram")
    lines.append("gamemode")
    if cfg.fps_limit > 0:
        lines.append(f"fps_limit={cfg.fps_limit}")

    MANGOHUD_CONF.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return MANGOHUD_CONF


def build_mangohud_preview_text(cfg: AetherConfig) -> str:
    """Return a clean visual text preview of what MangoHud will render in-game."""
    parts: list[str] = []
    if cfg.mangohud_show_fps:
        parts.append("FPS  144")
    if cfg.mangohud_show_1low:
        parts.append("1% LOW  142")
    if cfg.mangohud_show_gpu:
        parts.append("GPU  64°C  78%" + ("  55W" if cfg.mangohud_show_power else ""))
    if cfg.mangohud_show_cpu:
        parts.append("CPU  71°C  38%")
    if cfg.mangohud_show_vram_ram:
        parts.append("VRAM 4.8G  •  RAM 10.2G")
    if cfg.mangohud_show_frametime:
        parts.append("FRAMETIME  6.1 ms  ▁▂▁▁▂▁▁")
    sep = "   |   " if cfg.mangohud_horizontal else "\n"
    return sep.join(parts) if parts else "(Tüm göstergeler kapalı)"
