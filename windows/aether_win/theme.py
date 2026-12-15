"""Built-in 8 Theme Studio & Dynamic QSS Generator for Aether Windows (PySide6)."""

from __future__ import annotations

from dataclasses import dataclass


BUILTIN_THEMES: dict[str, dict] = {
    "system": {
        "label": "Sistem Teması",
        "desc": "Modern koyu Windows 11/10 uyumlu cam görünümü",
        "is_light": False,
        "default_alpha": 0.96,
        "colors": {
            "bg": "#11131a",
            "surface": "#1a1e28",
            "dark": "#0c0e14",
            "border": "#313b52",
            "accent": "#38bdf8",
            "accent2": "#a78bfa",
            "text": "#edf2f7",
            "muted": "#8e9bb3",
            "warn": "#f59e0b",
            "crit": "#ef4444",
        },
    },
    "true_oled": {
        "label": "True OLED (Saf Siyah)",
        "desc": "Saf #000000 siyah zemin, keskin kontrast ve sıfır parıltı",
        "is_light": False,
        "default_alpha": 1.0,
        "colors": {
            "bg": "#000000",
            "surface": "#08080a",
            "dark": "#000000",
            "border": "#262830",
            "accent": "#00e5ff",
            "accent2": "#7c4dff",
            "text": "#f5f7fa",
            "muted": "#8a919e",
            "warn": "#ffb020",
            "crit": "#ff4466",
        },
    },
    "pure_white": {
        "label": "Saf Beyaz (Light)",
        "desc": "Gündüz kullanımı için ferah, yüksek okunaklı beyaz arayüz",
        "is_light": True,
        "default_alpha": 1.0,
        "colors": {
            "bg": "#f5f7fb",
            "surface": "#ffffff",
            "dark": "#ebeff7",
            "border": "#cfd8e3",
            "accent": "#2563eb",
            "accent2": "#7c3aed",
            "text": "#0f172a",
            "muted": "#475569",
            "warn": "#d97706",
            "crit": "#dc2626",
        },
    },
    "glass_transparent": {
        "label": "Şeffaf Cam",
        "desc": "Arka planı yarı şeffaf gösteren modern buzlu cam HUD teması",
        "is_light": False,
        "default_alpha": 0.80,
        "colors": {
            "bg": "#0b0f18",
            "surface": "#141b2b",
            "dark": "#080b12",
            "border": "#3b4c6b",
            "accent": "#38bdf8",
            "accent2": "#c084fc",
            "text": "#f1f5f9",
            "muted": "#94a3b8",
            "warn": "#fbbf24",
            "crit": "#f87171",
        },
    },
    "rog_crimson": {
        "label": "ROG Crimson",
        "desc": "ASUS Armoury Crate ruhunu taşıyan agresif kırmızı & karbon koyu tema",
        "is_light": False,
        "default_alpha": 0.98,
        "colors": {
            "bg": "#0d090c",
            "surface": "#181016",
            "dark": "#080507",
            "border": "#521c2a",
            "accent": "#ff1e42",
            "accent2": "#ff6b35",
            "text": "#faf5f7",
            "muted": "#a68c94",
            "warn": "#f59e0b",
            "crit": "#ef4444",
        },
    },
    "nord_frost": {
        "label": "Nord Frost",
        "desc": "Göz yormayan soğuk İskandinav grisi ve buzul mavisi palet",
        "is_light": False,
        "default_alpha": 0.98,
        "colors": {
            "bg": "#1e222a",
            "surface": "#262b36",
            "dark": "#181b22",
            "border": "#3c4556",
            "accent": "#88c0d0",
            "accent2": "#b48ead",
            "text": "#eceff4",
            "muted": "#9aa5b8",
            "warn": "#ebcb8b",
            "crit": "#bf616a",
        },
    },
    "emerald_matrix": {
        "label": "Zümrüt Dark",
        "desc": "Derin yeşil-siyah yüksek kontrastlı siber tema",
        "is_light": False,
        "default_alpha": 0.98,
        "colors": {
            "bg": "#07100c",
            "surface": "#0e1d16",
            "dark": "#050b08",
            "border": "#194735",
            "accent": "#10b981",
            "accent2": "#34d399",
            "text": "#ecfdf5",
            "muted": "#86a89a",
            "warn": "#f59e0b",
            "crit": "#ef4444",
        },
    },
    "amber_gold": {
        "label": "Obsidyen & Altın",
        "desc": "Sıcak amber ve koyu obsidyen lüks görünüm",
        "is_light": False,
        "default_alpha": 0.98,
        "colors": {
            "bg": "#0d0c0b",
            "surface": "#171513",
            "dark": "#090807",
            "border": "#4a3818",
            "accent": "#f59e0b",
            "accent2": "#fbbf24",
            "text": "#faf7f2",
            "muted": "#a8a29e",
            "warn": "#f97316",
            "crit": "#ef4444",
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
    id: str
    label: str
    rounding: int
    colors: dict[str, str]
    is_light: bool = False


def resolve_theme(theme_id: str, accent_override: str = "", rounding: int = 8) -> ThemeInfo:
    spec = BUILTIN_THEMES.get(theme_id, BUILTIN_THEMES["rog_crimson"])
    cols = dict(spec["colors"])
    if accent_override.startswith("#") and len(accent_override) in (7, 9):
        cols["accent"] = accent_override
    return ThemeInfo(
        id=theme_id if theme_id in BUILTIN_THEMES else "rog_crimson",
        label=spec["label"],
        rounding=rounding,
        colors=cols,
        is_light=bool(spec.get("is_light", False)),
    )


def _rgba(hex_str: str, alpha: float) -> str:
    h = hex_str.lstrip("#")
    if len(h) != 6:
        return hex_str
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"rgba({r}, {g}, {b}, {alpha:.2f})"


def build_qss(info: ThemeInfo, compact: bool = False) -> str:
    c = info.colors
    r = max(4, min(14, int(info.rounding)))
    r_sm = max(4, r - 3)
    pad = "10px" if compact else "14px"

    return f"""
    QMainWindow, QWidget#AetherRoot {{
        background-color: {c['bg']};
        color: {c['text']};
        font-family: "Segoe UI", "Inter", sans-serif;
        font-size: 13px;
    }}
    QFrame#HeaderBar, QFrame#Sidebar {{
        background-color: {c['dark']};
        border-color: {c['border']};
    }}
    QFrame#HeaderBar {{
        border-bottom: 1px solid {c['border']};
    }}
    QFrame#Sidebar {{
        border-right: 1px solid {c['border']};
    }}
    QLabel {{
        color: {c['text']};
        background: transparent;
    }}
    QLabel#BrandTitle {{
        font-size: 18px;
        font-weight: 800;
        letter-spacing: 2px;
        color: {c['text']};
    }}
    QLabel#MutedLabel, QLabel#NavSection {{
        color: {c['muted']};
        font-size: 12px;
    }}
    QLabel#NavSection {{
        font-size: 10px;
        font-weight: 700;
        letter-spacing: 1px;
        padding-top: 8px;
        padding-left: 8px;
    }}
    QLabel#SectionTitle {{
        font-size: 15px;
        font-weight: 700;
        color: {c['text']};
    }}
    QLabel#MetricValue {{
        font-size: 22px;
        font-weight: 800;
        color: {c['text']};
    }}
    QLabel#MetricTitle {{
        font-size: 11px;
        font-weight: 700;
        letter-spacing: 1px;
        color: {c['muted']};
    }}
    QLabel#Pill {{
        background-color: {_rgba(c['accent'], 0.16)};
        color: {c['accent']};
        border: 1px solid {_rgba(c['accent'], 0.40)};
        border-radius: 10px;
        padding: 3px 10px;
        font-size: 11px;
        font-weight: 600;
    }}
    QLabel#PillWarn {{
        background-color: {_rgba(c['warn'], 0.16)};
        color: {c['warn']};
        border: 1px solid {_rgba(c['warn'], 0.45)};
        border-radius: 10px;
        padding: 3px 10px;
        font-size: 11px;
        font-weight: 600;
    }}
    QLabel#PillAccent2 {{
        background-color: {_rgba(c['accent2'], 0.16)};
        color: {c['accent2']};
        border: 1px solid {_rgba(c['accent2'], 0.42)};
        border-radius: 10px;
        padding: 3px 10px;
        font-size: 11px;
        font-weight: 600;
    }}
    QFrame#Card, QFrame#HeroCard, QFrame#SubtleCard, QFrame#WarnCard, QFrame#ModalCard {{
        background-color: {c['surface']};
        border: 1px solid {c['border']};
        border-radius: {r}px;
    }}
    QFrame#HeroCard {{
        border: 1px solid {_rgba(c['accent'], 0.50)};
    }}
    QFrame#SubtleCard {{
        background-color: {c['dark']};
        border-radius: {r_sm}px;
    }}
    QFrame#WarnCard {{
        background-color: {_rgba(c['warn'], 0.12)};
        border: 1px solid {_rgba(c['warn'], 0.50)};
    }}
    QFrame#ModalBackdrop {{
        background-color: rgba(6, 9, 14, 0.74);
    }}
    QFrame#ModalCard {{
        background-color: {c['surface']};
        border: 1px solid {c['accent']};
        border-radius: {r + 4}px;
    }}
    QPushButton {{
        background-color: {c['dark']};
        color: {c['text']};
        border: 1px solid {c['border']};
        border-radius: {r_sm}px;
        padding: 7px 12px;
        font-weight: 600;
    }}
    QPushButton:hover {{
        border-color: {c['accent']};
        background-color: {_rgba(c['accent'], 0.10)};
    }}
    QPushButton[selected="true"], QPushButton#ActionBtn {{
        background-color: {_rgba(c['accent'], 0.20)};
        border: 1px solid {c['accent']};
        color: {c['accent']};
        font-weight: 700;
    }}
    QPushButton#ActionBtn:hover {{
        background-color: {_rgba(c['accent'], 0.30)};
    }}
    QPushButton#NavBtn {{
        background: transparent;
        border: 1px solid transparent;
        border-left: 3px solid transparent;
        text-align: left;
        padding: 8px 10px;
        color: {c['muted']};
        font-weight: 500;
    }}
    QPushButton#NavBtn:hover {{
        background-color: {c['surface']};
        color: {c['text']};
    }}
    QPushButton#NavBtn[active="true"] {{
        background-color: {_rgba(c['accent'], 0.15)};
        border-left: 3px solid {c['accent']};
        color: {c['accent']};
        font-weight: 700;
    }}
    QScrollArea {{
        border: none;
        background: transparent;
    }}
    QScrollArea > QWidget > QWidget {{
        background: transparent;
    }}
    QLineEdit, QPlainTextEdit {{
        background-color: {c['dark']};
        color: {c['text']};
        border: 1px solid {c['border']};
        border-radius: {r_sm}px;
        padding: 6px 10px;
    }}
    QLineEdit:focus, QPlainTextEdit:focus {{
        border-color: {c['accent']};
    }}
    QSlider::groove:horizontal {{
        background: {c['dark']};
        height: 6px;
        border-radius: 3px;
    }}
    QSlider::sub-page:horizontal {{
        background: {c['accent']};
        border-radius: 3px;
    }}
    QSlider::handle:horizontal {{
        background: {c['accent']};
        border: 2px solid {c['dark']};
        width: 16px;
        height: 16px;
        margin: -5px 0;
        border-radius: 8px;
    }}
    QCheckBox {{
        color: {c['text']};
        spacing: 8px;
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 8px;
    }}
    QScrollBar::handle:vertical {{
        background: {c['border']};
        border-radius: 4px;
        min-height: 24px;
    }}
    """
