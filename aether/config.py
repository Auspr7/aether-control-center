"""Persistent configuration management for Aether."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

CONFIG_DIR = Path.home() / ".config" / "aether"
CONFIG_FILE = CONFIG_DIR / "config.json"


@dataclass
class AetherConfig:
    active_mode: str = "default"

    # ASUS GameVisual (all 8 Armoury Crate display modes)
    gamevisual_mode: str = "default"       # default | racing | scenery | rts_rpg | fps | cinema | eyecare | vivid
    gamevisual_temp: int = 0               # -50 (Soğuk) .. 0 (Doğal) .. +50 (Sıcak)

    # Hardware Center (ASUS ROG/TUF when asusctl is available)
    fan_curve_preset: str = "default"      # default | quiet_night | balanced_game | max_cool
    aura_effect: str = "static"            # static | breathe | rainbow-cycle | pulse
    aura_color: str = "7dcfff"             # 6-hex RGB without '#'

    # Auto-Game Scenario Profiles
    auto_profile_enabled: bool = True
    auto_gaming_mode: str = "performance"
    auto_idle_mode: str = "default"
    auto_gamevisual_enabled: bool = False

    # Enchant — Visual Quality Enhancers
    enchant_enabled: bool = False
    enchant_level: int = 2
    enchant_preset: str = "universal"
    enchant_sharpness: float = 0.45
    enchant_vibrance: float = 0.25
    anti_aliasing: str = "smaa"
    anisotropic_filtering: str = "16x"
    tonemapping_enabled: bool = False
    debanding_enabled: bool = False

    # FPS Boosters
    reflex_mode: str = "on"
    resolution_scale: int = 100
    fps_limit: int = 0
    shader_cache_boost: bool = True
    engine_light_profile: bool = False

    # DLSS & Mod settings
    dlss_version: str = "auto_dlss4"
    dlss_quality: str = "balanced"
    dlss_frame_gen: str = "off"
    optiscaler_enabled: bool = False
    dll_overrides: str = ""

    # MangoHud Visual Configurator
    mangohud_enabled: bool = True
    mangohud_position: str = "top-left"    # top-left | top-right | top-center | bottom-left | bottom-right
    mangohud_horizontal: bool = False
    mangohud_show_fps: bool = True
    mangohud_show_frametime: bool = True
    mangohud_show_1low: bool = True
    mangohud_show_cpu: bool = True
    mangohud_show_gpu: bool = True
    mangohud_show_vram_ram: bool = True
    mangohud_show_power: bool = True
    mangohud_font_size: int = 20

    # App & Telemetry
    poll_interval_ms: int = 1000
    follow_hypr_theme: bool = True
    manual_theme: str = ""
    ui_theme: str = "system"               # system | true_oled | pure_white | glass_transparent | rog_crimson | nord_frost | emerald_matrix | amber_gold | hypr:<name>
    ui_opacity: float = 1.0                # 0.55 .. 1.00
    ui_accent_override: str = ""           # "" = theme default, or #rrggbb
    ui_rounding: int = 8                   # 4 | 8 | 14
    ui_compact: bool = False
    hud_position: str = "top-center"       # top-center | top-left | top-right | bottom-center
    hud_hotkey: str = "Alt+Z"
    gamemode_enabled: bool = True
    scx_gaming_scheduler: str = "lavd"
    minimize_to_tray: bool = True

    # Recorder / Instant Replay
    replay_seconds: int = 60               # 30 | 60 | 120
    replay_fps: int = 60                   # 60 | 120
    replay_quality: str = "high"           # medium | high | very_high

    # Audio & Mic Noise Cancellation
    mic_noise_cancel: bool = False
    audio_eq_profile: str = "flat"         # flat | fps_footsteps | cinema | music

    # Crosshair & Auto DND
    crosshair_enabled: bool = False
    crosshair_style: str = "cross"         # dot | cross | circle_dot | t_shape
    crosshair_color: str = "#00ff88"
    crosshair_size: int = 12
    crosshair_thickness: int = 2
    crosshair_gap: int = 3
    auto_dnd_enabled: bool = True

    # Privacy & Anonymity Center (3-Mode Network Stealth)
    stealth_passive_shield: bool = False
    stealth_wg_profile: str = ""
    stealth_tor_bridge: str = "none"       # none | snowflake | obfs4
    stealth_allow_lan: bool = False
    stealth_randomize_mac: bool = False
    stealth_pause_tailscale_in_shield: bool = True

    # First-launch universal system wizard
    first_run_done: bool = False

    # Per-game overrides
    game_profiles: dict[str, dict[str, Any]] = field(default_factory=dict)
    custom_games: list[dict[str, Any]] = field(default_factory=list)


def load_config() -> AetherConfig:
    if not CONFIG_FILE.exists():
        cfg = AetherConfig()
        save_config(cfg)
        return cfg
    try:
        data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        valid = {k: v for k, v in data.items() if k in AetherConfig.__dataclass_fields__}
        return AetherConfig(**valid)
    except Exception:
        return AetherConfig()


def save_config(cfg: AetherConfig) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(
        json.dumps(asdict(cfg), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
