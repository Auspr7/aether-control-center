"""ASUS Armoury Crate GameVisual Engine for Windows 10/11 (Live GDI GammaRamp + Hz + Brightness)."""

from __future__ import annotations

import ctypes
import subprocess
import sys
from dataclasses import dataclass

from aether_win.sysinfo import get_system_profile, win_subprocess_kwargs


@dataclass(frozen=True)
class GameVisualMode:
    id: str
    title: str
    badge: str
    desc: str
    r_gain: float
    g_gain: float
    b_gain: float
    gamma: float
    contrast: float
    saturation: float


GAMEVISUAL_MODES: dict[str, GameVisualMode] = {
    "default": GameVisualMode(
        id="default",
        title="Default",
        badge="Orijinal sRGB",
        desc="Doğal, müdahalesiz kalibrasyon — günlük masaüstü ve genel kullanım.",
        r_gain=1.00, g_gain=1.00, b_gain=1.00, gamma=1.00, contrast=1.00, saturation=1.00,
    ),
    "racing": GameVisualMode(
        id="racing",
        title="Racing",
        badge="Yarış / Netlik",
        desc="Düşük gecikmeli hızlı tepki hissi, temiz yol dokuları ve net orta tonlar.",
        r_gain=1.01, g_gain=1.00, b_gain=1.02, gamma=0.96, contrast=1.06, saturation=1.04,
    ),
    "scenery": GameVisualMode(
        id="scenery",
        title="Scenery",
        badge="Manzara & Açık Dünya",
        desc="Gökyüzü, çimen ve su tonlarını genişleten canlı doğa kontrastı (Genshin/Minecraft).",
        r_gain=1.02, g_gain=1.04, b_gain=1.04, gamma=0.98, contrast=1.10, saturation=1.18,
    ),
    "rts_rpg": GameVisualMode(
        id="rts_rpg",
        title="RTS / RPG",
        badge="Strateji & Detay",
        desc="İzometrik haritalar, efektler ve karanlık zindan dokuları için yüksek netlik.",
        r_gain=1.03, g_gain=1.02, b_gain=0.99, gamma=0.95, contrast=1.12, saturation=1.12,
    ),
    "fps": GameVisualMode(
        id="fps",
        title="FPS",
        badge="Rekabetçi Görüş",
        desc="Karanlık köşeleri ve gölgeleri aydınlatarak rakipleri anında fark etmeni sağlar.",
        r_gain=1.00, g_gain=1.00, b_gain=1.00, gamma=0.82, contrast=1.08, saturation=1.05,
    ),
    "cinema": GameVisualMode(
        id="cinema",
        title="Cinema",
        badge="Film & AAA Hikaye",
        desc="Derin sinematik siyahlar, zengin gölgeler ve sıcak film tonu.",
        r_gain=1.05, g_gain=1.00, b_gain=0.93, gamma=1.06, contrast=1.16, saturation=1.08,
    ),
    "eyecare": GameVisualMode(
        id="eyecare",
        title="Eye Care",
        badge="Mavi Işık Filtresi",
        desc="Gece uzun oturumlar için zararlı mavi ışığı %32 azaltarak göz yorgunluğunu önler.",
        r_gain=1.04, g_gain=0.95, b_gain=0.72, gamma=1.02, contrast=0.98, saturation=0.92,
    ),
    "vivid": GameVisualMode(
        id="vivid",
        title="Vivid",
        badge="Canlı Renk Patlaması",
        desc="Anime, shader ve renkli dünyalar için maksimum renk canlılığı ve parlak kontrast.",
        r_gain=1.04, g_gain=1.03, b_gain=1.05, gamma=0.94, contrast=1.15, saturation=1.28,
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


def _clamp01(v: float) -> float:
    return 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)


def compute_gamma_ramp(mode: GameVisualMode, temp_offset: int = 0) -> tuple[list[int], list[int], list[int]]:
    """Compute 256-entry 16-bit RGB LUT ramps matching GameVisual profile + color temperature."""
    t = max(-50, min(50, int(temp_offset))) / 50.0
    r_g = mode.r_gain * (1.0 + 0.14 * max(0.0, t) - 0.10 * max(0.0, -t))
    g_g = mode.g_gain * (1.0 - 0.02 * abs(t))
    b_g = mode.b_gain * (1.0 + 0.14 * max(0.0, -t) - 0.22 * max(0.0, t))

    def _curve(x: float, gain: float) -> int:
        y = pow(max(1e-6, x), mode.gamma) if x > 0 else 0.0
        if mode.contrast != 1.0:
            y = (y - 0.5) * mode.contrast + 0.5
        y = _clamp01(y * gain)
        return int(round(y * 65535.0))

    r_ramp = [_curve(i / 255.0, r_g) for i in range(256)]
    g_ramp = [_curve(i / 255.0, g_g) for i in range(256)]
    b_ramp = [_curve(i / 255.0, b_g) for i in range(256)]
    return r_ramp, g_ramp, b_ramp


def apply_gamevisual(mode_id: str = "default", temp_offset: int = 0) -> tuple[bool, str]:
    mode = GAMEVISUAL_MODES.get(mode_id, GAMEVISUAL_MODES["default"])
    r_ramp, g_ramp, b_ramp = compute_gamma_ramp(mode, temp_offset)

    if sys.platform != "win32":
        return True, f"GameVisual: {mode.title} (Simülasyon)"

    try:
        RampArray = (ctypes.c_uint16 * 256) * 3
        ramp = RampArray()
        for i in range(256):
            ramp[0][i] = r_ramp[i]
            ramp[1][i] = g_ramp[i]
            ramp[2][i] = b_ramp[i]

        user32 = ctypes.windll.user32
        gdi32 = ctypes.windll.gdi32
        hdc = user32.GetDC(None)
        if not hdc:
            return False, "Ekran DC alınamadı"
        try:
            ok = bool(gdi32.SetDeviceGammaRamp(hdc, ctypes.byref(ramp)))
        finally:
            user32.ReleaseDC(None, hdc)

        if ok:
            return True, f"GameVisual: {mode.title}"
        return False, "Windows sürücüsü GammaRamp reddetti (HDR açık olabilir)"
    except Exception as e:
        return False, f"GameVisual hatası: {e}"


def get_display_info() -> dict:
    prof = get_system_profile()
    return {
        "output": prof.monitor_name,
        "native_res": prof.native_res,
        "refresh_hz": prof.max_hz,
        "available_hz": prof.available_hz,
        "brightness": 100,
    }


def set_refresh_rate(hz: int) -> tuple[bool, str]:
    prof = get_system_profile()
    if sys.platform != "win32":
        return True, f"Ekran tazeleme hızı: {hz} Hz"

    try:
        w, h = [int(x) for x in prof.native_res.split("x")[:2]]

        class DEVMODEW(ctypes.Structure):
            _fields_ = [
                ("dmDeviceName", ctypes.c_wchar * 32),
                ("dmSpecVersion", ctypes.c_uint16),
                ("dmDriverVersion", ctypes.c_uint16),
                ("dmSize", ctypes.c_uint16),
                ("dmDriverExtra", ctypes.c_uint16),
                ("dmFields", ctypes.c_uint32),
                ("dmPositionX", ctypes.c_int32),
                ("dmPositionY", ctypes.c_int32),
                ("dmDisplayOrientation", ctypes.c_uint32),
                ("dmDisplayFixedOutput", ctypes.c_uint32),
                ("dmColor", ctypes.c_int16),
                ("dmDuplex", ctypes.c_int16),
                ("dmYResolution", ctypes.c_int16),
                ("dmTTOption", ctypes.c_int16),
                ("dmCollate", ctypes.c_int16),
                ("dmFormName", ctypes.c_wchar * 32),
                ("dmLogPixels", ctypes.c_uint16),
                ("dmBitsPerPel", ctypes.c_uint32),
                ("dmPelsWidth", ctypes.c_uint32),
                ("dmPelsHeight", ctypes.c_uint32),
                ("dmDisplayFlags", ctypes.c_uint32),
                ("dmDisplayFrequency", ctypes.c_uint32),
                ("dmICMMethod", ctypes.c_uint32),
                ("dmICMIntent", ctypes.c_uint32),
                ("dmMediaType", ctypes.c_uint32),
                ("dmDitherType", ctypes.c_uint32),
                ("dmReserved1", ctypes.c_uint32),
                ("dmReserved2", ctypes.c_uint32),
                ("dmPanningWidth", ctypes.c_uint32),
                ("dmPanningHeight", ctypes.c_uint32),
            ]

        DM_PELSWIDTH = 0x00080000
        DM_PELSHEIGHT = 0x00100000
        DM_DISPLAYFREQUENCY = 0x00400000
        dm = DEVMODEW()
        dm.dmSize = ctypes.sizeof(DEVMODEW)
        user32 = ctypes.windll.user32
        user32.EnumDisplaySettingsW(None, -1, ctypes.byref(dm))
        dm.dmPelsWidth = w
        dm.dmPelsHeight = h
        dm.dmDisplayFrequency = int(hz)
        dm.dmFields = DM_PELSWIDTH | DM_PELSHEIGHT | DM_DISPLAYFREQUENCY
        rc = user32.ChangeDisplaySettingsW(ctypes.byref(dm), 0)
        if rc == 0:
            return True, f"Ekran tazeleme hızı: {hz} Hz ({prof.native_res})"
        return False, f"ChangeDisplaySettings hata kodu: {rc}"
    except Exception as e:
        return False, str(e)


def set_display_brightness(percent: int) -> tuple[bool, str]:
    val = max(10, min(100, int(percent)))
    if sys.platform != "win32":
        return True, f"Ekran parlaklığı: %{val}"
    try:
        subprocess.run(
            [
                "powershell", "-NoProfile", "-Command",
                f"(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1, {val})",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=3.0,
            **win_subprocess_kwargs(),
        )
        return True, f"Ekran parlaklığı: %{val}"
    except Exception as e:
        return False, str(e)
