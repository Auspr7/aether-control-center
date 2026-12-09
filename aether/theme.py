"""Aether Theme Engine — Built-in Palettes (True OLED, Pure White, Frosted Glass, ROG Crimson, etc.)
+ Live KDE Plasma & Hyprland theme synchronization.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from gi.repository import Gdk, Gio, GLib, Gtk

from aether.desktop import get_desktop_env

HYPR_THEMES_DIR = Path.home() / ".config" / "hypr" / "themes"
CURRENT_THEME_FILE = HYPR_THEMES_DIR / ".current"
THEME_SWITCH_SCRIPT = Path.home() / ".config" / "hypr" / "scripts" / "theme-switch.sh"
KDE_GLOBALS_FILE = Path.home() / ".config" / "kdeglobals"

DEFAULT_COLORS = {
    "wb-bg": "rgba(20, 22, 30, 0.98)",
    "wb-surface": "rgba(30, 34, 48, 0.96)",
    "wb-border": "rgba(125, 207, 255, 0.28)",
    "wb-accent": "#7dcfff",
    "wb-accent2": "#bb9af7",
    "wb-text": "#d8e0ff",
    "wb-muted": "#8e99bf",
    "wb-dark": "#12141c",
    "wb-warn": "#e0af68",
    "wb-crit": "#f7768e",
}

BUILTIN_THEMES: dict[str, dict] = {
    "system": {
        "label": "Masaüstü (Otomatik)",
        "desc": "KDE Plasma veya Hyprland temanı canlı takip eder",
        "is_light": False,
        "default_alpha": 0.98,
        "colors": dict(DEFAULT_COLORS),
    },
    "true_oled": {
        "label": "True OLED (Saf Siyah)",
        "desc": "000000 saf siyah arka plan — OLED / Mini-LED için sıfır ışık sızması",
        "is_light": False,
        "default_alpha": 1.0,
        "colors": {
            "wb-bg": "#000000",
            "wb-surface": "#090a0f",
            "wb-dark": "#000000",
            "wb-border": "rgba(255, 255, 255, 0.14)",
            "wb-accent": "#38bdf8",
            "wb-accent2": "#a855f7",
            "wb-text": "#f8fafc",
            "wb-muted": "#94a3b8",
            "wb-warn": "#f59e0b",
            "wb-crit": "#ef4444",
        },
    },
    "pure_white": {
        "label": "Saf Beyaz (Light Pro)",
        "desc": "Gündüz kullanımı için yüksek kontrastlı temiz beyaz arayüz",
        "is_light": True,
        "default_alpha": 1.0,
        "colors": {
            "wb-bg": "#f4f6f9",
            "wb-surface": "#ffffff",
            "wb-dark": "#eaeef4",
            "wb-border": "rgba(15, 23, 42, 0.14)",
            "wb-accent": "#2563eb",
            "wb-accent2": "#7c3aed",
            "wb-text": "#0f172a",
            "wb-muted": "#475569",
            "wb-warn": "#d97706",
            "wb-crit": "#dc2626",
        },
    },
    "glass_transparent": {
        "label": "Şeffaf Cam (Frosted)",
        "desc": "Arka planı gösteren yarı saydam cam arayüz",
        "is_light": False,
        "default_alpha": 0.68,
        "colors": {
            "wb-bg": "rgba(14, 17, 24, 0.68)",
            "wb-surface": "rgba(24, 29, 42, 0.66)",
            "wb-dark": "rgba(10, 12, 18, 0.72)",
            "wb-border": "rgba(255, 255, 255, 0.18)",
            "wb-accent": "#7dcfff",
            "wb-accent2": "#c084fc",
            "wb-text": "#f1f5f9",
            "wb-muted": "#94a3b8",
            "wb-warn": "#f59e0b",
            "wb-crit": "#f43f5e",
        },
    },
    "rog_crimson": {
        "label": "ASUS ROG Crimson",
        "desc": "Klasik ROG siyah-kırmızı zırhlı estetik",
        "is_light": False,
        "default_alpha": 0.98,
        "colors": {
            "wb-bg": "#0a0b0f",
            "wb-surface": "#13151d",
            "wb-dark": "#07080b",
            "wb-border": "rgba(255, 30, 66, 0.30)",
            "wb-accent": "#ff1e42",
            "wb-accent2": "#00e5ff",
            "wb-text": "#f8fafc",
            "wb-muted": "#8b93a7",
            "wb-warn": "#f59e0b",
            "wb-crit": "#ff1e42",
        },
    },
    "nord_frost": {
        "label": "Nord Frost",
        "desc": "Göz yormayan soğuk İskandinav mavisi & arduvaz tonları",
        "is_light": False,
        "default_alpha": 0.98,
        "colors": {
            "wb-bg": "#1e222a",
            "wb-surface": "#262b36",
            "wb-dark": "#181b22",
            "wb-border": "rgba(136, 192, 208, 0.26)",
            "wb-accent": "#88c0d0",
            "wb-accent2": "#b48ead",
            "wb-text": "#eceff4",
            "wb-muted": "#9aa5b8",
            "wb-warn": "#ebcb8b",
            "wb-crit": "#bf616a",
        },
    },
    "emerald_matrix": {
        "label": "Zümrüt Dark",
        "desc": "Derin yeşil-siyah yüksek kontrastlı siber tema",
        "is_light": False,
        "default_alpha": 0.98,
        "colors": {
            "wb-bg": "#07100c",
            "wb-surface": "#0e1d16",
            "wb-dark": "#050b08",
            "wb-border": "rgba(16, 185, 129, 0.28)",
            "wb-accent": "#10b981",
            "wb-accent2": "#34d399",
            "wb-text": "#ecfdf5",
            "wb-muted": "#86a89a",
            "wb-warn": "#f59e0b",
            "wb-crit": "#ef4444",
        },
    },
    "amber_gold": {
        "label": "Obsidyen & Altın",
        "desc": "Sıcak amber ve koyu obsidyen lüks görünüm",
        "is_light": False,
        "default_alpha": 0.98,
        "colors": {
            "wb-bg": "#0d0c0b",
            "wb-surface": "#171513",
            "wb-dark": "#090807",
            "wb-border": "rgba(245, 158, 11, 0.28)",
            "wb-accent": "#f59e0b",
            "wb-accent2": "#fbbf24",
            "wb-text": "#faf7f2",
            "wb-muted": "#a8a29e",
            "wb-warn": "#f97316",
            "wb-crit": "#ef4444",
        },
    },
}

BUILTIN_THEME_ORDER = [
    "system",
    "true_oled",
    "pure_white",
    "glass_transparent",
    "rog_crimson",
    "nord_frost",
    "emerald_matrix",
    "amber_gold",
]

ACCENT_PRESETS: list[tuple[str, str]] = [
    ("", "Tema Varsayılanı"),
    ("#38bdf8", "Buz Mavisi"),
    ("#ff1e42", "ROG Kırmızı"),
    ("#a855f7", "Mor"),
    ("#10b981", "Zümrüt"),
    ("#f59e0b", "Altın"),
    ("#ec4899", "Pembe"),
    ("#2563eb", "Kraliyet Mavisi"),
]


@dataclass
class ThemeInfo:
    name: str
    label: str
    rounding: int
    colors: dict[str, str]
    is_light: bool = False


def parse_color_rgba(color_str: str) -> tuple[float, float, float, float]:
    """Convert #rrggbb or rgba(r,g,b,a) into Cairo-friendly (r, g, b, a) floats 0..1."""
    s = color_str.strip()
    m_hex = re.match(r"^#([0-9a-fA-F]{6})$", s)
    if m_hex:
        h = m_hex.group(1)
        return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0, 1.0)
    m_rgba = re.match(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)(?:\s*,\s*([0-9.]+))?\s*\)", s)
    if m_rgba:
        r, g, b, a = m_rgba.groups()
        return (int(r) / 255.0, int(g) / 255.0, int(b) / 255.0, float(a) if a is not None else 1.0)
    return (0.49, 0.81, 1.0, 1.0)


def _with_alpha(color_str: str, alpha: float) -> str:
    r, g, b, _ = parse_color_rgba(color_str)
    a = max(0.05, min(1.0, alpha))
    return f"rgba({int(round(r * 255))}, {int(round(g * 255))}, {int(round(b * 255))}, {a:.2f})"


def list_available_themes() -> list[tuple[str, str]]:
    """Return list of Hyprland (theme_dir_name, human_label) sorted alphabetically."""
    themes: list[tuple[str, str]] = []
    if not HYPR_THEMES_DIR.is_dir():
        return themes
    for entry in sorted(HYPR_THEMES_DIR.iterdir()):
        if not entry.is_dir() or entry.name.startswith("."):
            continue
        meta = entry / "meta.sh"
        if not meta.exists():
            continue
        label = entry.name.replace("-", " ").title()
        try:
            text = meta.read_text(encoding="utf-8", errors="ignore")
            m = re.search(r'^THEME_LABEL="([^"]+)"', text, re.MULTILINE)
            if m:
                label = m.group(1)
        except Exception:
            pass
        themes.append((entry.name, label))
    return themes


def get_active_hypr_theme_name() -> str:
    if CURRENT_THEME_FILE.exists():
        name = CURRENT_THEME_FILE.read_text(encoding="utf-8", errors="ignore").strip()
        if name:
            return name
    return "tokyonight"


def _rgb_triplet_to_hex(val: str, fallback: str) -> str:
    parts = [p.strip() for p in val.split(",")]
    if len(parts) >= 3 and all(p.isdigit() for p in parts[:3]):
        r, g, b = (max(0, min(255, int(x))) for x in parts[:3])
        return f"#{r:02x}{g:02x}{b:02x}"
    return fallback


def load_kde_theme_info() -> ThemeInfo:
    """Read active KDE Plasma color scheme from ~/.config/kdeglobals."""
    colors = dict(DEFAULT_COLORS)
    scheme_name = "KDE Plasma"
    is_light = False
    if KDE_GLOBALS_FILE.exists():
        section = ""
        win_c: dict[str, str] = {}
        view_c: dict[str, str] = {}
        for raw in KDE_GLOBALS_FILE.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("[") and line.endswith("]"):
                section = line[1:-1]
                continue
            if "=" in line:
                k, v = line.split("=", 1)
                k, v = k.strip(), v.strip()
                if section == "General" and k == "ColorScheme":
                    scheme_name = v
                elif section == "Colors:Window":
                    win_c[k] = v
                elif section == "Colors:View":
                    view_c[k] = v

        bg_hex = _rgb_triplet_to_hex(win_c.get("BackgroundNormal", ""), "#202326")
        surf_hex = _rgb_triplet_to_hex(win_c.get("BackgroundAlternate", ""), "#292c30")
        dark_hex = _rgb_triplet_to_hex(view_c.get("BackgroundNormal", ""), "#141618")
        accent_hex = _rgb_triplet_to_hex(win_c.get("DecorationFocus", ""), "#3daee9")
        accent2_hex = _rgb_triplet_to_hex(win_c.get("ForegroundLink", ""), "#1d99f3")
        text_hex = _rgb_triplet_to_hex(win_c.get("ForegroundNormal", ""), "#fcfcfc")
        muted_hex = _rgb_triplet_to_hex(win_c.get("ForegroundInactive", ""), "#a1a9b1")
        warn_hex = _rgb_triplet_to_hex(win_c.get("ForegroundNeutral", ""), "#f67400")
        crit_hex = _rgb_triplet_to_hex(win_c.get("ForegroundNegative", ""), "#da4453")

        r, g, b, _ = parse_color_rgba(bg_hex)
        is_light = (0.299 * r + 0.587 * g + 0.114 * b) > 0.55

        colors.update(
            {
                "wb-bg": bg_hex,
                "wb-surface": surf_hex,
                "wb-dark": dark_hex,
                "wb-border": _with_alpha(accent_hex, 0.32),
                "wb-accent": accent_hex,
                "wb-accent2": accent2_hex,
                "wb-text": text_hex,
                "wb-muted": muted_hex,
                "wb-warn": warn_hex,
                "wb-crit": crit_hex,
            }
        )
    return ThemeInfo(name="kde-plasma", label=f"Plasma ({scheme_name})", rounding=8, colors=colors, is_light=is_light)


def load_hypr_theme_info(theme_name: str | None = None) -> ThemeInfo:
    name = theme_name or get_active_hypr_theme_name()
    theme_dir = HYPR_THEMES_DIR / name
    colors = dict(DEFAULT_COLORS)
    label = name.replace("-", " ").title()
    rounding = 8

    meta_file = theme_dir / "meta.sh"
    if meta_file.exists():
        text = meta_file.read_text(encoding="utf-8", errors="ignore")
        m_label = re.search(r'^THEME_LABEL="([^"]+)"', text, re.MULTILINE)
        if m_label:
            label = m_label.group(1)
        m_round = re.search(r"^ROUNDING=(\d+)", text, re.MULTILINE)
        if m_round:
            rounding = max(4, min(14, int(m_round.group(1))))

    waybar_css = theme_dir / "waybar.css"
    if waybar_css.exists():
        css_text = waybar_css.read_text(encoding="utf-8", errors="ignore")
        for key, val in re.findall(r"@define-color\s+([a-zA-Z0-9_-]+)\s+([^;]+);", css_text):
            colors[key.strip()] = val.strip()

    return ThemeInfo(name=name, label=label, rounding=rounding, colors=colors, is_light=False)


def load_theme_info(theme_id: str | None = None) -> ThemeInfo:
    tid = theme_id or "system"
    if tid in BUILTIN_THEMES and tid != "system":
        spec = BUILTIN_THEMES[tid]
        return ThemeInfo(
            name=tid,
            label=str(spec["label"]),
            rounding=8,
            colors=dict(spec["colors"]),
            is_light=bool(spec.get("is_light", False)),
        )
    if tid.startswith("hypr:"):
        return load_hypr_theme_info(tid.split(":", 1)[1])
    if tid == "system":
        if get_desktop_env() == "kde" and KDE_GLOBALS_FILE.exists():
            return load_kde_theme_info()
        return load_hypr_theme_info(None)
    return load_hypr_theme_info(tid)


def build_gtk_css(
    info: ThemeInfo,
    opacity: float = 1.0,
    rounding: int | None = None,
    compact: bool = False,
) -> str:
    c = info.colors
    op = max(0.50, min(1.0, float(opacity)))

    raw_bg = c.get("wb-bg", DEFAULT_COLORS["wb-bg"])
    raw_surf = c.get("wb-surface", DEFAULT_COLORS["wb-surface"])
    raw_dark = c.get("wb-dark", DEFAULT_COLORS["wb-dark"])

    bg = _with_alpha(raw_bg, op * 0.98)
    surface = _with_alpha(raw_surf, min(1.0, op * 0.96))
    dark = _with_alpha(raw_dark, min(1.0, op * 0.98))

    border = c.get("wb-border", DEFAULT_COLORS["wb-border"])
    accent = c.get("wb-accent", DEFAULT_COLORS["wb-accent"])
    accent2 = c.get("wb-accent2", DEFAULT_COLORS["wb-accent2"])
    text = c.get("wb-text", DEFAULT_COLORS["wb-text"])
    muted = c.get("wb-muted", DEFAULT_COLORS["wb-muted"])
    warn = c.get("wb-warn", DEFAULT_COLORS["wb-warn"])
    crit = c.get("wb-crit", DEFAULT_COLORS["wb-crit"])

    r = max(2, min(16, rounding if rounding is not None else info.rounding))
    r_sm = max(2, r - 2)

    card_pad = "10px 12px" if compact else "14px 16px"
    nav_pad = "7px 10px" if compact else "9px 12px"
    mode_pad = "8px 10px" if compact else "11px 12px"

    shadow_card = (
        "0 2px 10px rgba(15, 23, 42, 0.08)"
        if info.is_light
        else "inset 0 1px 0 alpha(@aether_text, 0.05), 0 4px 14px rgba(0, 0, 0, 0.20)"
    )
    shadow_hero = (
        "0 4px 14px rgba(15, 23, 42, 0.10)"
        if info.is_light
        else "inset 0 1px 0 alpha(@aether_accent, 0.12), 0 6px 18px rgba(0, 0, 0, 0.25)"
    )

    return f"""
@define-color aether_bg {bg};
@define-color aether_surface {surface};
@define-color aether_dark {dark};
@define-color aether_border {border};
@define-color aether_accent {accent};
@define-color aether_accent2 {accent2};
@define-color aether_text {text};
@define-color aether_muted {muted};
@define-color aether_warn {warn};
@define-color aether_crit {crit};

window.aether-window {{
    background-color: @aether_bg;
    color: @aether_text;
    font-family: "Inter", "JetBrainsMono Nerd Font", "Cantarell", sans-serif;
}}

.aether-headerbar {{
    background-color: @aether_dark;
    color: @aether_text;
    border-bottom: 1px solid alpha(@aether_border, 0.45);
    min-height: 44px;
    padding: 0 14px;
    box-shadow: none;
}}

.aether-sidebar {{
    background-color: @aether_dark;
    border-right: 1px solid alpha(@aether_border, 0.4);
    padding: 14px 10px;
}}

.aether-brand-title {{
    font-size: 17px;
    font-weight: 800;
    letter-spacing: 1.4px;
    color: @aether_text;
}}

.aether-brand-sub {{
    font-size: 11px;
    color: @aether_muted;
}}

.aether-nav-btn {{
    background: transparent;
    border: 1px solid transparent;
    border-left: 3px solid transparent;
    border-radius: {r_sm}px;
    padding: {nav_pad};
    color: @aether_muted;
    font-size: 13px;
    font-weight: 500;
    transition: all 140ms ease;
}}

.aether-nav-btn:hover {{
    background-color: alpha(@aether_surface, 0.72);
    color: @aether_text;
}}

.aether-nav-btn.active {{
    background-color: alpha(@aether_accent, 0.14);
    border-color: alpha(@aether_accent, 0.30);
    border-left: 3px solid @aether_accent;
    color: @aether_accent;
    font-weight: 700;
}}

.aether-nav-section {{
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 1.2px;
    color: alpha(@aether_muted, 0.65);
    margin: 10px 10px 4px 10px;
}}

.aether-card {{
    background-color: @aether_surface;
    border: 1px solid alpha(@aether_border, 0.50);
    border-radius: {r}px;
    padding: {card_pad};
    box-shadow: {shadow_card};
}}

.aether-card-hero {{
    background-color: @aether_surface;
    border: 1px solid alpha(@aether_accent, 0.38);
    border-radius: {r}px;
    padding: {card_pad};
    box-shadow: {shadow_hero};
}}

.aether-hud-shell {{
    background-color: @aether_bg;
    border: 1px solid alpha(@aether_accent, 0.45);
    border-radius: {r + 2}px;
    padding: 14px 16px;
    box-shadow: 0 12px 32px rgba(0, 0, 0, 0.45);
}}

.aether-hud-tab {{
    background-color: alpha(@aether_dark, 0.60);
    border: 1px solid alpha(@aether_border, 0.35);
    border-radius: {r_sm}px;
    padding: 7px 12px;
    color: @aether_muted;
    font-size: 12px;
    font-weight: 600;
}}

.aether-hud-tab:hover {{
    color: @aether_text;
    border-color: alpha(@aether_accent, 0.45);
}}

.aether-hud-tab.active {{
    background-color: alpha(@aether_accent, 0.18);
    border-color: @aether_accent;
    color: @aether_accent;
    font-weight: 700;
}}

.aether-header-pill {{
    background-color: alpha(@aether_surface, 0.85);
    color: @aether_text;
    border: 1px solid alpha(@aether_border, 0.45);
    border-radius: 999px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
}}

.aether-swatch-btn {{
    min-width: 28px;
    min-height: 28px;
    padding: 0;
    border-radius: 999px;
    border: 2px solid alpha(@aether_border, 0.55);
    transition: all 120ms ease;
}}

.aether-swatch-btn.selected {{
    border: 2px solid @aether_text;
    box-shadow: 0 0 0 2px @aether_accent;
}}

.aether-preview-box {{
    background-color: alpha(@aether_dark, 0.88);
    border: 1px solid alpha(@aether_accent, 0.35);
    border-radius: {r_sm}px;
    padding: 10px 14px;
    font-family: "JetBrainsMono Nerd Font", monospace;
    font-size: 12px;
    color: @aether_text;
}}

window.aether-transparent-win {{
    background: transparent;
    box-shadow: none;
}}

.aether-stat-grid-val {{
    font-size: 20px;
    font-weight: 800;
    color: @aether_accent;
}}

.aether-card-subtle {{
    background-color: alpha(@aether_dark, 0.65);
    border: 1px solid alpha(@aether_border, 0.35);
    border-radius: {r}px;
    padding: 10px 12px;
}}

.aether-card-warn {{
    background-color: alpha(@aether_warn, 0.12);
    border: 1px solid alpha(@aether_warn, 0.45);
    border-radius: {r}px;
    padding: 10px 14px;
}}

.aether-metric-title {{
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1px;
    color: @aether_muted;
}}

.aether-metric-value {{
    font-size: 24px;
    font-weight: 800;
    color: @aether_text;
}}

.aether-metric-sub {{
    font-size: 12px;
    color: @aether_muted;
}}

.aether-pill {{
    background-color: alpha(@aether_accent, 0.14);
    color: @aether_accent;
    border: 1px solid alpha(@aether_accent, 0.35);
    border-radius: 999px;
    padding: 2px 9px;
    font-size: 11px;
    font-weight: 600;
}}

.aether-pill-warn {{
    background-color: alpha(@aether_warn, 0.15);
    color: @aether_warn;
    border-color: alpha(@aether_warn, 0.42);
}}

.aether-pill-crit {{
    background-color: alpha(@aether_crit, 0.16);
    color: @aether_crit;
    border-color: alpha(@aether_crit, 0.45);
}}

.aether-pill-accent2 {{
    background-color: alpha(@aether_accent2, 0.15);
    color: @aether_accent2;
    border-color: alpha(@aether_accent2, 0.4);
}}

progressbar.aether-bar trough {{
    background-color: alpha(@aether_dark, 0.9);
    border-radius: 999px;
    min-height: 5px;
}}

progressbar.aether-bar progress {{
    background-color: @aether_accent;
    border-radius: 999px;
    min-height: 5px;
}}

.aether-section-title {{
    font-size: 15px;
    font-weight: 700;
    color: @aether_text;
}}

.aether-muted {{
    color: @aether_muted;
    font-size: 12px;
}}

.aether-mode-btn {{
    background-color: alpha(@aether_dark, 0.65);
    border: 1px solid alpha(@aether_border, 0.45);
    border-radius: {r}px;
    padding: {mode_pad};
    color: @aether_text;
    transition: all 140ms ease;
}}

.aether-mode-btn:hover {{
    border-color: alpha(@aether_accent, 0.65);
    background-color: alpha(@aether_surface, 0.95);
}}

.aether-mode-btn.selected {{
    background-color: alpha(@aether_accent, 0.16);
    border: 1px solid @aether_accent;
}}

.aether-mode-title {{
    font-size: 13px;
    font-weight: 700;
    color: @aether_text;
}}

.aether-mode-desc {{
    font-size: 11px;
    color: @aether_muted;
}}

.aether-opt-row {{
    background-color: alpha(@aether_dark, 0.45);
    border: 1px solid alpha(@aether_border, 0.24);
    border-radius: {r_sm}px;
    padding: 8px 12px;
}}

.aether-opt-val {{
    font-size: 12px;
    font-weight: 700;
    color: @aether_accent;
}}

.aether-action-btn {{
    background-color: alpha(@aether_accent, 0.18);
    border: 1px solid alpha(@aether_accent, 0.58);
    border-radius: {r_sm}px;
    color: @aether_accent;
    font-weight: 700;
    padding: 7px 14px;
}}

.aether-action-btn:hover {{
    background-color: alpha(@aether_accent, 0.28);
}}

.aether-ghost-btn {{
    background-color: alpha(@aether_dark, 0.62);
    border: 1px solid alpha(@aether_border, 0.45);
    border-radius: {r_sm}px;
    color: @aether_text;
    padding: 6px 12px;
}}

.aether-ghost-btn:hover {{
    border-color: alpha(@aether_accent, 0.58);
}}

scale trough {{
    background-color: alpha(@aether_dark, 0.9);
    border-radius: 999px;
    min-height: 6px;
}}

scale highlight {{
    background-color: @aether_accent;
    border-radius: 999px;
}}

scale slider {{
    background-color: @aether_accent;
    border: 2px solid @aether_dark;
    border-radius: 999px;
    min-width: 16px;
    min-height: 16px;
}}

entry {{
    background-color: alpha(@aether_dark, 0.85);
    color: @aether_text;
    border: 1px solid alpha(@aether_border, 0.45);
    border-radius: {r_sm}px;
    padding: 6px 10px;
}}

entry:focus {{
    border-color: @aether_accent;
}}

separator {{
    background-color: alpha(@aether_border, 0.28);
}}

.aether-modal-backdrop {{
    background-color: rgba(6, 9, 14, 0.72);
}}

.aether-modal-card {{
    background-color: alpha(@aether_surface, 0.96);
    border: 1px solid alpha(@aether_accent, 0.50);
    border-radius: {r + 4}px;
    padding: 20px 24px;
    box-shadow: 0 24px 64px rgba(0, 0, 0, 0.55);
}}
"""


class ThemeManager:
    """Applies built-in or desktop themes to GTK4 and watches for live system switches."""

    def __init__(self, on_change: Callable[[ThemeInfo], None] | None = None) -> None:
        self._provider = Gtk.CssProvider()
        self._monitor: Gio.FileMonitor | None = None
        self._on_change = on_change
        self.current: ThemeInfo = load_theme_info("system")
        self._follow_system = True
        self._last_cfg = None

        display = Gdk.Display.get_default()
        if display is not None:
            Gtk.StyleContext.add_provider_for_display(
                display,
                self._provider,
                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
            )

    def apply_from_config(self, cfg) -> ThemeInfo:
        self._last_cfg = cfg
        tid = getattr(cfg, "ui_theme", "system") or "system"
        if tid == "system" and not getattr(cfg, "follow_hypr_theme", True) and getattr(cfg, "manual_theme", ""):
            tid = f"hypr:{cfg.manual_theme}"

        self._follow_system = (tid == "system")
        info = load_theme_info(tid)

        # Apply user accent override if chosen
        accent_ov = (getattr(cfg, "ui_accent_override", "") or "").strip()
        if accent_ov:
            info.colors["wb-accent"] = accent_ov
            info.colors["wb-border"] = _with_alpha(accent_ov, 0.34)

        opacity = float(getattr(cfg, "ui_opacity", 1.0))
        if tid == "glass_transparent" and opacity > 0.96:
            opacity = 0.68

        rounding = getattr(cfg, "ui_rounding", 8)
        compact = bool(getattr(cfg, "ui_compact", False))

        self.current = info
        css = build_gtk_css(info, opacity=opacity, rounding=rounding, compact=compact)
        self._provider.load_from_data(css.encode("utf-8"))
        if self._on_change:
            self._on_change(info)
        return info

    def apply(self, follow_hypr: bool = True, manual_theme: str = "") -> ThemeInfo:
        tid = "system" if follow_hypr else (f"hypr:{manual_theme}" if manual_theme else "system")
        self._follow_system = follow_hypr
        info = load_theme_info(tid)
        self.current = info
        css = build_gtk_css(info)
        self._provider.load_from_data(css.encode("utf-8"))
        if self._on_change:
            self._on_change(info)
        return info

    def start_watching(self) -> None:
        watch_path = KDE_GLOBALS_FILE if get_desktop_env() == "kde" else CURRENT_THEME_FILE
        if not watch_path.exists():
            return
        gfile = Gio.File.new_for_path(str(watch_path))
        try:
            self._monitor = gfile.monitor_file(Gio.FileMonitorFlags.NONE, None)
            self._monitor.connect("changed", self._on_file_changed)
        except Exception:
            self._monitor = None

    def _on_file_changed(self, _monitor, _file, _other, event_type) -> None:
        if not self._follow_system:
            return
        if event_type in (
            Gio.FileMonitorEvent.CHANGED,
            Gio.FileMonitorEvent.CREATED,
            Gio.FileMonitorEvent.CHANGES_DONE_HINT,
        ):
            GLib.idle_add(self._reload_idle)

    def _reload_idle(self) -> bool:
        if self._last_cfg is not None:
            self.apply_from_config(self._last_cfg)
        else:
            self.apply(follow_hypr=True)
        return False

    @staticmethod
    def switch_system_theme(theme_name: str) -> bool:
        if not THEME_SWITCH_SCRIPT.exists():
            return False
        try:
            subprocess.Popen(
                [str(THEME_SWITCH_SCRIPT), theme_name],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return True
        except Exception:
            return False
