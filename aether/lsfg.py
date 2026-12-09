"""Lossless Scaling Vulkan (lsfg-vk v2) profile manager (~/.config/lsfg-vk/conf.toml)."""

from __future__ import annotations

import shutil
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

LSFG_CONF = Path.home() / ".config" / "lsfg-vk" / "conf.toml"
LSFG_BAK = Path.home() / ".config" / "lsfg-vk" / "conf.toml.aether.bak"


@dataclass
class LsfgProfile:
    name: str
    active_in: str | list[str]
    multiplier: int = 2
    flow_scale: float = 0.85
    performance_mode: bool = True
    pacing_mode: str = "vsync"
    override_present_mode: bool = True
    preserve_swapchain_image_count: bool = False


@dataclass
class LsfgConfig:
    allow_fp16: bool = True
    log_level: str = "info"
    profiles: list[LsfgProfile] = field(default_factory=list)


def is_lsfg_installed() -> bool:
    desktop = Path.home() / ".local" / "share" / "applications" / "gay.pancake.lsfg-vk-ui.desktop"
    return LSFG_CONF.exists() or shutil.which("lsfg-vk-ui") is not None or desktop.exists()


def load_lsfg_config() -> LsfgConfig:
    if not LSFG_CONF.exists():
        return LsfgConfig()
    try:
        raw = tomllib.loads(LSFG_CONF.read_text(encoding="utf-8"))
        glob = raw.get("global", {})
        profiles: list[LsfgProfile] = []
        for p in raw.get("profile", []):
            profiles.append(
                LsfgProfile(
                    name=str(p.get("name", "Profile")),
                    active_in=p.get("active_in", ""),
                    multiplier=int(p.get("multiplier", 2)),
                    flow_scale=float(p.get("flow_scale", 0.85)),
                    performance_mode=bool(p.get("performance_mode", True)),
                    pacing_mode=str(p.get("pacing_mode", "vsync")),
                    override_present_mode=bool(p.get("override_present_mode", True)),
                    preserve_swapchain_image_count=bool(p.get("preserve_swapchain_image_count", False)),
                )
            )
        return LsfgConfig(
            allow_fp16=bool(glob.get("allow_fp16", True)),
            log_level=str(glob.get("log_level", "info")),
            profiles=profiles,
        )
    except Exception:
        return LsfgConfig()


def _toml_str(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def save_lsfg_config(cfg: LsfgConfig) -> Path:
    LSFG_CONF.parent.mkdir(parents=True, exist_ok=True)
    if LSFG_CONF.exists() and not LSFG_BAK.exists():
        shutil.copy2(LSFG_CONF, LSFG_BAK)

    lines = [
        "version = 2",
        "",
        "[global]",
        f"allow_fp16 = {'true' if cfg.allow_fp16 else 'false'}",
        f"log_level = {_toml_str(cfg.log_level)}",
        "",
    ]
    for p in cfg.profiles:
        if isinstance(p.active_in, list):
            act = "[ " + ", ".join(_toml_str(x) for x in p.active_in) + " ]"
        else:
            act = _toml_str(str(p.active_in))
        lines.extend([
            "[[profile]]",
            f"active_in = {act}",
            f"flow_scale = {p.flow_scale:.2f}",
            f"multiplier = {int(p.multiplier)}",
            f"name = {_toml_str(p.name)}",
            f"override_present_mode = {'true' if p.override_present_mode else 'false'}",
            f"pacing_mode = {_toml_str(p.pacing_mode)}",
            f"performance_mode = {'true' if p.performance_mode else 'false'}",
            f"preserve_swapchain_image_count = {'true' if p.preserve_swapchain_image_count else 'false'}",
            "",
        ])

    LSFG_CONF.write_text("\n".join(lines), encoding="utf-8")
    return LSFG_CONF


def upsert_lsfg_profile(
    exe_name: str,
    multiplier: int = 2,
    flow_scale: float = 0.85,
    perf_mode: bool = True,
) -> LsfgConfig:
    target = exe_name.strip()
    if not target:
        return load_lsfg_config()
    cfg = load_lsfg_config()
    tag = f"{multiplier}x FG / {int(round(flow_scale * 100))}%" + (" [Perf]" if perf_mode else "")

    updated = False
    for p in cfg.profiles:
        if isinstance(p.active_in, str) and p.active_in.lower() == target.lower():
            p.multiplier = multiplier
            p.flow_scale = flow_scale
            p.performance_mode = perf_mode
            p.name = f"{target} • {tag}"
            updated = True
            break
    if not updated:
        cfg.profiles.append(
            LsfgProfile(
                name=f"{target} • {tag}",
                active_in=target,
                multiplier=multiplier,
                flow_scale=flow_scale,
                performance_mode=perf_mode,
            )
        )
    save_lsfg_config(cfg)
    return cfg


def remove_lsfg_profile(index: int) -> LsfgConfig:
    cfg = load_lsfg_config()
    if 0 <= index < len(cfg.profiles):
        cfg.profiles.pop(index)
        save_lsfg_config(cfg)
    return cfg
