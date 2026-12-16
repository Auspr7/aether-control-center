"""ASUS Armoury Crate GameVisual — All 8 Official Display Modes + Color Temp + Refresh Rate & Brightness.

Generates genuine ICC v2 profiles (with custom VCGT + RGB tone curves + chromaticity matrices)
and applies them LIVE on KDE Plasma 6 Wayland via `kscreen-doctor` (or Hyprland via live GLSL shader).
"""

from __future__ import annotations

import math
import re
import shutil
import struct
import subprocess
from dataclasses import dataclass
from pathlib import Path

from aether.config import CONFIG_DIR
from aether.desktop import get_desktop_env

ICC_DIR = CONFIG_DIR / "icc"


@dataclass(frozen=True)
class GameVisualMode:
    id: str
    title: str
    badge: str
    desc: str
    gamma: float
    shadow_lift: float
    contrast: float
    saturation: float
    rgb_gain: tuple[float, float, float]


# All 8 Official Windows ASUS Armoury Crate GameVisual Modes
GAMEVISUAL_MODES: dict[str, GameVisualMode] = {
    "default": GameVisualMode(
        id="default",
        title="Default",
        badge="Varsayılan",
        desc="Fabrika kalibrasyonu — doğal sRGB renkler ve standart gama.",
        gamma=1.0,
        shadow_lift=0.0,
        contrast=0.0,
        saturation=1.0,
        rgb_gain=(1.0, 1.0, 1.0),
    ),
    "racing": GameVisualMode(
        id="racing",
        title="Racing",
        badge="Yarış",
        desc="Hızlı aksiyon ve yarış oyunları için yüksek kontrast, net yol dokusu ve temiz karanlık tonlar.",
        gamma=0.96,
        shadow_lift=0.03,
        contrast=0.14,
        saturation=1.08,
        rgb_gain=(1.0, 1.0, 1.02),
    ),
    "scenery": GameVisualMode(
        id="scenery",
        title="Scenery",
        badge="Manzara",
        desc="Açık dünya ve manzara sahneleri için geniş parlaklık aralığı, canlı yeşil ve gökyüzü mavisi.",
        gamma=0.95,
        shadow_lift=0.02,
        contrast=0.12,
        saturation=1.24,
        rgb_gain=(0.98, 1.04, 1.06),
    ),
    "rts_rpg": GameVisualMode(
        id="rts_rpg",
        title="RTS / RPG",
        badge="Strateji & RPG",
        desc="Zengin renk doygunluğu, net arayüz/harita okunabilirliği ve keskin kontrast.",
        gamma=0.97,
        shadow_lift=0.04,
        contrast=0.16,
        saturation=1.18,
        rgb_gain=(1.03, 1.02, 0.99),
    ),
    "fps": GameVisualMode(
        id="fps",
        title="FPS",
        badge="Karanlık Aydınlatma",
        desc="Black Boost ile gölgeli köşelerdeki rakipleri ortaya çıkarır, yüksek görünürlük sağlar.",
        gamma=0.84,
        shadow_lift=0.13,
        contrast=0.08,
        saturation=1.06,
        rgb_gain=(1.01, 1.02, 1.02),
    ),
    "cinema": GameVisualMode(
        id="cinema",
        title="Cinema",
        badge="Sinema",
        desc="Film ve AAA hikaye oyunları için derin siyahlar, sinematik S-eğrisi kontrast ve sıcak ton.",
        gamma=1.07,
        shadow_lift=0.0,
        contrast=0.22,
        saturation=1.14,
        rgb_gain=(1.03, 0.99, 0.95),
    ),
    "eyecare": GameVisualMode(
        id="eyecare",
        title="Eyecare",
        badge="Göz Koruma",
        desc="Mavi ışığı azaltarak uzun oturumlarda ve gece kullanımında göz yorgunluğunu önler.",
        gamma=1.02,
        shadow_lift=0.01,
        contrast=-0.04,
        saturation=0.92,
        rgb_gain=(1.0, 0.91, 0.74),
    ),
    "vivid": GameVisualMode(
        id="vivid",
        title="Vivid",
        badge="Canlı",
        desc="Anime, Genshin Impact ve Minecraft için maksimum renk canlılığı ve parlak vurgu.",
        gamma=0.94,
        shadow_lift=0.02,
        contrast=0.18,
        saturation=1.30,
        rgb_gain=(1.03, 1.02, 1.05),
    ),
}

GAMEVISUAL_ORDER = [
    "default",
    "racing",
    "scenery",
    "rts_rpg",
    "fps",
    "cinema",
    "eyecare",
    "vivid",
]


def _s15fixed16(val: float) -> bytes:
    return struct.pack(">i", int(round(val * 65536.0)))


def _eval_channel_curve(x: float, mode: GameVisualMode, gain: float) -> float:
    """Compute perceptual tone curve output in [0.0, 1.0] for input x in [0.0, 1.0]."""
    v = max(0.0, min(1.0, x))
    if mode.shadow_lift > 0.0:
        v = v + mode.shadow_lift * math.pow(1.0 - v, 2.6) * math.sqrt(v + 0.04)
    v = math.pow(max(0.0, min(1.0, v)), mode.gamma)
    if abs(mode.contrast) > 0.001:
        s_curve = v * v * (3.0 - 2.0 * v)
        if mode.contrast > 0:
            v = v * (1.0 - mode.contrast) + s_curve * mode.contrast
        else:
            v = v * (1.0 + mode.contrast) + 0.5 * (-mode.contrast)
    v = v * gain
    return max(0.0, min(1.0, v))


def _build_icc_v2_bytes(mode: GameVisualMode, temp_offset: int = 0) -> bytes:
    """Build a spec-compliant ICC v2.4 display profile with custom primaries, TRC & VCGT LUT."""
    t = max(-50, min(50, int(temp_offset))) / 50.0
    r_gain = mode.rgb_gain[0] * (1.0 + max(0.0, t) * 0.08 - max(0.0, -t) * 0.09)
    g_gain = mode.rgb_gain[1] * (1.0 - abs(t) * 0.02)
    b_gain = mode.rgb_gain[2] * (1.0 + max(0.0, -t) * 0.08 - max(0.0, t) * 0.16)
    mx_g = max(r_gain, g_gain, b_gain, 1.0)
    r_gain /= mx_g
    g_gain /= mx_g
    b_gain /= mx_g

    inv_s = max(0.76, min(1.18, 1.0 / mode.saturation))
    base = [
        (0.43607, 0.22250, 0.01393),
        (0.38506, 0.71687, 0.09710),
        (0.14307, 0.06062, 0.71417),
    ]
    w_d50 = (0.96420, 1.00000, 0.82490)
    primaries = []
    for px, py, pz in base:
        nx = w_d50[0] / 3.0 + (px - w_d50[0] / 3.0) * inv_s
        ny = w_d50[1] / 3.0 + (py - w_d50[1] / 3.0) * inv_s
        nz = w_d50[2] / 3.0 + (pz - w_d50[2] / 3.0) * inv_s
        primaries.append((max(0.001, nx), max(0.001, ny), max(0.001, nz)))

    def _xyz_tag(xyz: tuple[float, float, float]) -> bytes:
        return b"XYZ " + b"\x00\x00\x00\x00" + _s15fixed16(xyz[0]) + _s15fixed16(xyz[1]) + _s15fixed16(xyz[2])

    def _curv_tag() -> bytes:
        entries = [int(round(math.pow(i / 255.0, 2.2) * 65535.0)) for i in range(256)]
        return b"curv" + b"\x00\x00\x00\x00" + struct.pack(">I", 256) + b"".join(struct.pack(">H", e) for e in entries)

    def _vcgt_tag() -> bytes:
        header = b"vcgt" + b"\x00\x00\x00\x00" + struct.pack(">IHHH", 0, 3, 256, 2)
        tables = []
        for g_val in (r_gain, g_gain, b_gain):
            for i in range(256):
                y = _eval_channel_curve(i / 255.0, mode, g_val)
                tables.append(struct.pack(">H", int(round(y * 65535.0))))
        return header + b"".join(tables)

    def _desc_tag(text: str) -> bytes:
        b = text.encode("ascii", errors="ignore") + b"\x00"
        return (
            b"desc"
            + b"\x00\x00\x00\x00"
            + struct.pack(">I", len(b))
            + b
            + struct.pack(">II", 0, 0)
            + b"\x00\x00"
            + b"\x00"
            + b"\x00" * 67
        )

    def _text_tag(text: str) -> bytes:
        return b"text" + b"\x00\x00\x00\x00" + text.encode("ascii", errors="ignore") + b"\x00"

    curv_bytes = _curv_tag()
    tags: list[tuple[bytes, bytes]] = [
        (b"desc", _desc_tag(f"Aether GameVisual - {mode.title}")),
        (b"cprt", _text_tag("Aether Control Center")),
        (b"wtpt", _xyz_tag(w_d50)),
        (b"rXYZ", _xyz_tag(primaries[0])),
        (b"gXYZ", _xyz_tag(primaries[1])),
        (b"bXYZ", _xyz_tag(primaries[2])),
        (b"rTRC", curv_bytes),
        (b"gTRC", curv_bytes),
        (b"bTRC", curv_bytes),
        (b"vcgt", _vcgt_tag()),
    ]

    header_size = 128
    table_size = 4 + 12 * len(tags)
    offset = header_size + table_size
    if offset % 4 != 0:
        offset += 4 - (offset % 4)

    table_entries = [struct.pack(">I", len(tags))]
    payloads: list[bytes] = []
    cur = offset
    for sig, data in tags:
        table_entries.append(struct.pack(">4sII", sig, cur, len(data)))
        pad = (4 - (len(data) % 4)) % 4
        payloads.append(data + b"\x00" * pad)
        cur += len(data) + pad

    total_size = cur
    hdr = bytearray(128)
    struct.pack_into(">I", hdr, 0, total_size)
    hdr[4:8] = b"AETH"
    struct.pack_into(">I", hdr, 8, 0x02400000)
    hdr[12:16] = b"mntr"
    hdr[16:20] = b"RGB "
    hdr[20:24] = b"XYZ "
    struct.pack_into(">HHHHHH", hdr, 24, 2026, 12, 9, 0, 0, 0)
    hdr[36:40] = b"acsp"
    hdr[40:44] = b"APPL"
    hdr[68:80] = _s15fixed16(0.9642) + _s15fixed16(1.0) + _s15fixed16(0.8249)
    hdr[80:84] = b"AETH"

    body = bytes(hdr) + b"".join(table_entries)
    if len(body) < offset:
        body += b"\x00" * (offset - len(body))
    return body + b"".join(payloads)


def parse_kscreen_outputs() -> list[dict]:
    """Parse all outputs from `kscreen-doctor -o` cleanly for multi-monitor setups."""
    if not shutil.which("kscreen-doctor"):
        return []
    try:
        out = subprocess.check_output(
            ["kscreen-doctor", "-o"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=2.5,
        )
    except Exception:
        return []

    clean = re.sub(r"\x1b\[[0-9;]*m", "", out)
    blocks = re.split(r"(?=^Output:\s+\d+\s+)", clean, flags=re.MULTILINE)
    outputs: list[dict] = []

    for blk in blocks:
        m_hdr = re.match(r"^Output:\s+\d+\s+(\S+)", blk.strip())
        if not m_hdr:
            continue
        name = m_hdr.group(1)
        enabled = bool(re.search(r"^\s*enabled\b", blk, re.MULTILINE))
        connected = bool(re.search(r"^\s*connected\b", blk, re.MULTILINE))
        m_prio = re.search(r"^\s*priority\s+(\d+)", blk, re.MULTILINE)
        priority = int(m_prio.group(1)) if m_prio else 99
        is_panel = bool(re.search(r"^\s*Panel\b", blk, re.MULTILINE)) or name.lower().startswith("edp")

        m_modes_line = re.search(r"^\s*Modes:\s*(.+)$", blk, re.MULTILINE)
        modes_raw = m_modes_line.group(1) if m_modes_line else ""
        # Match tokens like: 12:1920x1200@165.00*!
        parsed_modes = re.findall(r"(\d+):(\d+x\d+)@(\d+(?:\.\d+)?)(\*?!?\*?)", modes_raw)

        # Native resolution: preferred (!) -> Geometry -> active (*) -> 1920x1080
        native_res = ""
        active_hz = 0
        for _mid, res, hz_s, flags in parsed_modes:
            if "!" in flags:
                native_res = res
                break
        if not native_res:
            m_geo = re.search(r"Geometry:\s+\S+\s+(\d+x\d+)", blk)
            if m_geo:
                native_res = m_geo.group(1)
        for _mid, res, hz_s, flags in parsed_modes:
            if "*" in flags:
                if not native_res:
                    native_res = res
                active_hz = int(round(float(hz_s)))
                break
        if not native_res:
            native_res = "1920x1080"

        modes_by_hz: dict[int, str] = {}
        for mid, res, hz_s, _flags in parsed_modes:
            if res == native_res:
                hz_int = int(round(float(hz_s)))
                if 24 <= hz_int <= 540 and hz_int not in modes_by_hz:
                    modes_by_hz[hz_int] = mid

        avail_hz = tuple(sorted(modes_by_hz.keys())) if modes_by_hz else ((active_hz,) if active_hz else (60,))
        if active_hz <= 0:
            active_hz = avail_hz[-1]
        max_hz = avail_hz[-1]
        low_hz = 60 if 60 in avail_hz else avail_hz[0]

        m_br = re.search(r"set to\s+(\d+)%", blk)
        brightness = int(m_br.group(1)) if m_br else 100

        outputs.append(
            {
                "output": name,
                "enabled": enabled,
                "connected": connected,
                "priority": priority,
                "is_panel": is_panel,
                "native_res": native_res,
                "refresh_hz": active_hz,
                "available_hz": avail_hz,
                "modes_by_hz": modes_by_hz,
                "max_hz": max_hz,
                "low_hz": low_hz,
                "brightness": brightness,
            }
        )

    return outputs


def get_primary_kde_output_info() -> dict | None:
    """Select primary KDE display (priority 1 / built-in Panel / highest Hz)."""
    outputs = parse_kscreen_outputs()
    active = [o for o in outputs if o["enabled"] and o["connected"]]
    if not active:
        active = [o for o in outputs if o["connected"]] or outputs
    if not active:
        return None
    active.sort(key=lambda o: (o["priority"], 0 if o["is_panel"] else 1, -o["max_hz"]))
    return active[0]


def get_primary_kde_output() -> str:
    """Detect primary display output name (e.g. eDP-1) via kscreen-doctor."""
    info = get_primary_kde_output_info()
    return str(info["output"]) if info else "eDP-1"


def get_display_info() -> dict:
    """Read primary output, native resolution, refresh rate (Hz), modes, and brightness (%)."""
    de = get_desktop_env()
    if de == "kde" and shutil.which("kscreen-doctor"):
        kde_info = get_primary_kde_output_info()
        if kde_info:
            return {
                "output": kde_info["output"],
                "native_res": kde_info["native_res"],
                "refresh_hz": kde_info["refresh_hz"],
                "available_hz": kde_info["available_hz"],
                "modes_by_hz": kde_info["modes_by_hz"],
                "brightness": kde_info["brightness"],
            }

    from aether.sysinfo import get_system_profile
    prof = get_system_profile()
    info: dict = {
        "output": prof.monitor_name,
        "native_res": prof.native_res,
        "refresh_hz": prof.max_hz,
        "available_hz": prof.available_hz,
        "modes_by_hz": {},
        "brightness": 100,
    }
    if de == "hyprland" and shutil.which("hyprctl"):
        try:
            import json
            out = subprocess.check_output(
                ["hyprctl", "monitors", "-j"],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=2.0,
            )
            mons = json.loads(out)
            if isinstance(mons, list) and mons:
                mons.sort(
                    key=lambda m: (
                        0 if m.get("focused") else 1,
                        0 if str(m.get("name", "")).lower().startswith("edp") else 1,
                        -float(m.get("refreshRate") or 0),
                    )
                )
                m0 = mons[0]
                info["output"] = str(m0.get("name") or info["output"])
                info["native_res"] = f"{int(m0.get('width', 1920))}x{int(m0.get('height', 1080))}"
                info["refresh_hz"] = int(round(float(m0.get("refreshRate") or info["refresh_hz"])))
        except Exception:
            pass
    return info


def set_refresh_rate(hz: int) -> tuple[bool, str]:
    """Switch primary display panel to requested Hz using exact mode ID or native resolution."""
    de = get_desktop_env()
    dinfo = get_display_info()
    out_name = str(dinfo.get("output") or "eDP-1")
    res_str = str(dinfo.get("native_res") or "1920x1080")
    target_hz = int(hz)

    if de == "hyprland" and shutil.which("hyprctl"):
        res = subprocess.run(
            ["hyprctl", "keyword", "monitor", f"{out_name},{res_str}@{target_hz},auto,auto"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=3.0,
        )
        if res.returncode == 0:
            return True, f"Ekran tazeleme hızı: {target_hz} Hz ({res_str})"

    if not shutil.which("kscreen-doctor"):
        return False, "kscreen-doctor bulunamadı"

    modes_by_hz: dict[int, str] = dinfo.get("modes_by_hz") or {}
    mode_token = modes_by_hz.get(target_hz)
    if not mode_token and modes_by_hz:
        closest = min(modes_by_hz.keys(), key=lambda k: abs(k - target_hz))
        if abs(closest - target_hz) <= 2:
            mode_token = modes_by_hz[closest]
    if not mode_token:
        mode_token = f"{res_str}@{target_hz}"

    res = subprocess.run(
        ["kscreen-doctor", f"output.{out_name}.mode.{mode_token}"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=4.0,
    )
    if res.returncode == 0:
        return True, f"Ekran tazeleme hızı: {target_hz} Hz ({out_name})"
    return False, (res.stderr or res.stdout or "Değiştirilemedi").strip()[:60]


def set_display_brightness(percent: int) -> tuple[bool, str]:
    if not shutil.which("kscreen-doctor"):
        return False, "kscreen-doctor bulunamadı"
    out_name = get_primary_kde_output()
    val = max(10, min(100, int(percent)))
    res = subprocess.run(
        ["kscreen-doctor", f"output.{out_name}.brightness.{val}"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=3.0,
    )
    return (res.returncode == 0), f"Ekran parlaklığı: %{val}"


def apply_gamevisual(mode_id: str = "default", temp_offset: int = 0) -> tuple[bool, str]:
    """Apply ASUS Armoury Crate GameVisual mode LIVE on KDE Plasma 6 or Hyprland."""
    mode = GAMEVISUAL_MODES.get(mode_id, GAMEVISUAL_MODES["default"])
    de = get_desktop_env()

    if de == "kde" and shutil.which("kscreen-doctor"):
        outputs = [o["output"] for o in parse_kscreen_outputs() if o["enabled"] and o["connected"]]
        if not outputs:
            outputs = [get_primary_kde_output()]

        if mode.id == "default" and abs(temp_offset) < 3:
            args = ["kscreen-doctor"] + [f"output.{n}.colorProfileSource.sRGB" for n in outputs]
            res = subprocess.run(
                args,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=4.0,
            )
            if res.returncode == 0:
                return True, "GameVisual: Default (Doğal sRGB)"
            return False, (res.stderr or "sRGB sıfırlama hatası").strip()[:60]

        ICC_DIR.mkdir(parents=True, exist_ok=True)
        icc_path = ICC_DIR / f"aether_gv_{mode.id}_{temp_offset:+d}.icc"
        for old in ICC_DIR.glob("aether_gv_*.icc"):
            if old != icc_path:
                old.unlink(missing_ok=True)

        icc_path.write_bytes(_build_icc_v2_bytes(mode, temp_offset=temp_offset))
        args = ["kscreen-doctor"]
        for n in outputs:
            args.append(f"output.{n}.iccprofile.{icc_path}")
            args.append(f"output.{n}.colorProfileSource.ICC")
        res = subprocess.run(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=4.0,
        )
        if res.returncode == 0:
            return True, f"GameVisual: {mode.title} ({mode.badge}) canlı uygulandı"
        return False, (res.stderr or res.stdout or "ICC uygulama hatası").strip()[:70]

    if de == "hyprland":
        from aether.live_shader import apply_live_enchant_shader
        if mode.id == "default" and abs(temp_offset) < 3:
            return apply_live_enchant_shader(enabled=False)
        lvl_map = {"racing": 2, "scenery": 3, "rts_rpg": 3, "fps": 2, "cinema": 4, "eyecare": 1, "vivid": 5}
        return apply_live_enchant_shader(
            enabled=True,
            level=lvl_map.get(mode.id, 3),
            sharpness=0.55 if mode.id in ("fps", "racing", "rts_rpg") else 0.40,
            vibrance=max(0.0, (mode.saturation - 0.9) * 1.4),
            preset="genshin" if mode.id in ("vivid", "scenery") else "universal",
            tonemapping=(mode.contrast >= 0.16),
        )

    return False, "Desteklenen ekran yöneticisi bulunamadı"
