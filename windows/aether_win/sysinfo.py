"""Universal Windows 10/11 hardware, OS, GPU, and display detector."""

from __future__ import annotations

import ctypes
import os
import platform
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass

import psutil

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def win_subprocess_kwargs() -> dict:
    return {"creationflags": CREATE_NO_WINDOW} if sys.platform == "win32" else {}


@dataclass
class SystemProfile:
    os_name: str = "Windows 11"
    os_build: str = ""
    device_model: str = "Windows PC"
    is_asus: bool = False
    cpu_name: str = "CPU"
    cpu_cores: int = 8
    gpu_vendor: str = "unknown"        # nvidia | amd | intel | unknown
    gpu_name: str = "GPU"
    gpu_vram_gb: int = 0
    is_rtx50: bool = False
    ram_gb: int = 16
    has_battery: bool = False
    has_winget: bool = False
    monitor_name: str = r"\\.\DISPLAY1"
    native_res: str = "1920x1080"
    max_hz: int = 60
    low_hz: int = 60
    available_hz: tuple[int, ...] = (60,)


_cached_profile: SystemProfile | None = None


def _run_ps(script: str, timeout: float = 4.0) -> str:
    if sys.platform != "win32":
        return ""
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=timeout,
            **win_subprocess_kwargs(),
        )
        return out.strip()
    except Exception:
        return ""


def _detect_os_and_device() -> tuple[str, str, str, bool]:
    if sys.platform != "win32":
        return f"{platform.system()} (Win-Compat)", platform.release(), "Windows PC", False

    win_ver = sys.getwindowsversion()
    os_name = "Windows 11" if win_ver.build >= 22000 else "Windows 10"
    os_build = f"Build {win_ver.build}"
    model = "Windows PC"
    is_asus = False

    ps_out = _run_ps(
        "$cs = Get-CimInstance Win32_ComputerSystem; "
        "Write-Output ($cs.Manufacturer + '|' + $cs.Model)"
    )
    if "|" in ps_out:
        mfg, mdl = [p.strip() for p in ps_out.split("|", 1)]
        low = (mfg + " " + mdl).lower()
        is_asus = "asus" in low or "rog" in low or "tuf" in low
        if mdl and mdl.lower() not in ("system product name", "to be filled by o.e.m."):
            if mfg and mfg.split()[0].lower() not in mdl.lower():
                prefix = "ASUS" if "asustek" in mfg.lower() else mfg.split()[0]
                model = f"{prefix} {mdl}"
            else:
                model = mdl
    return os_name, os_build, model, is_asus


def _detect_cpu_name() -> str:
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            ) as k:
                val, _ = winreg.QueryValueEx(k, "ProcessorNameString")
                clean = str(val).replace("(R)", "").replace("(TM)", "").replace("CPU", "")
                clean = re.sub(r"\s+@.*$", "", clean)
                return re.sub(r"\s+", " ", clean).strip() or "CPU"
        except Exception:
            pass
    return platform.processor() or "CPU"


def _detect_gpu() -> tuple[str, str, int, bool]:
    smi = shutil.which("nvidia-smi")
    if not smi and sys.platform == "win32":
        cand = os.path.join(
            os.environ.get("ProgramFiles", r"C:\Program Files"),
            "NVIDIA Corporation",
            "NVSMI",
            "nvidia-smi.exe",
        )
        if os.path.exists(cand):
            smi = cand

    if smi:
        try:
            out = subprocess.check_output(
                [smi, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=2.5,
                **win_subprocess_kwargs(),
            ).strip()
            if out:
                parts = [p.strip() for p in out.splitlines()[0].split(",")]
                clean = parts[0].replace("NVIDIA GeForce ", "").replace(" Laptop GPU", "").strip()
                vram_mb = int(float(parts[1])) if len(parts) > 1 and parts[1].replace(".", "").isdigit() else 0
                vram_gb = max(1, round(vram_mb / 1024)) if vram_mb > 0 else 0
                is_rtx50 = bool(re.search(r"\bRTX\s*50\d{2}\b", clean, re.IGNORECASE))
                return "nvidia", clean, vram_gb, is_rtx50
        except Exception:
            pass

    if sys.platform == "win32":
        ps_out = _run_ps(
            "Get-CimInstance Win32_VideoController | "
            "ForEach-Object { $_.Name + '|' + [string]$_.AdapterRAM }"
        )
        lines = [ln.strip() for ln in ps_out.splitlines() if "|" in ln]
        # Prefer discrete NVIDIA/AMD over Intel/Microsoft Basic
        chosen = ""
        for ln in lines:
            if any(k in ln.lower() for k in ("nvidia", "radeon", "amd", "arc")):
                chosen = ln
                break
        if not chosen and lines:
            chosen = lines[0]
        if chosen:
            name, ram_s = chosen.split("|", 1)
            name = name.strip()
            low = name.lower()
            vendor = "nvidia" if "nvidia" in low else ("amd" if ("amd" in low or "radeon" in low) else ("intel" if "intel" in low else "unknown"))
            try:
                vram_gb = max(0, round(int(ram_s) / (1024**3)))
            except Exception:
                vram_gb = 0
            clean = name.replace("NVIDIA GeForce ", "").replace(" Laptop GPU", "")
            is_rtx50 = bool(re.search(r"\bRTX\s*50\d{2}\b", clean, re.IGNORECASE))
            return vendor, clean, vram_gb, is_rtx50

    return "unknown", "GPU", 0, False


def _detect_display() -> tuple[str, str, int, int, tuple[int, ...]]:
    if sys.platform != "win32":
        return r"\\.\DISPLAY1", "1920x1080", 60, 60, (60,)

    try:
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

        user32 = ctypes.windll.user32
        cur = DEVMODEW()
        cur.dmSize = ctypes.sizeof(DEVMODEW)
        w, h = 1920, 1080
        hz_set: set[int] = set()
        if user32.EnumDisplaySettingsW(None, -1, ctypes.byref(cur)):
            w, h = int(cur.dmPelsWidth), int(cur.dmPelsHeight)
            if 24 <= cur.dmDisplayFrequency <= 540:
                hz_set.add(int(cur.dmDisplayFrequency))

        idx = 0
        while True:
            dm = DEVMODEW()
            dm.dmSize = ctypes.sizeof(DEVMODEW)
            if not user32.EnumDisplaySettingsW(None, idx, ctypes.byref(dm)):
                break
            if int(dm.dmPelsWidth) == w and int(dm.dmPelsHeight) == h and 24 <= dm.dmDisplayFrequency <= 540:
                hz_set.add(int(dm.dmDisplayFrequency))
            idx += 1

        sorted_hz = tuple(sorted(hz_set)) if hz_set else (60,)
        max_hz = sorted_hz[-1]
        low_hz = 60 if 60 in sorted_hz else sorted_hz[0]
        return r"\\.\DISPLAY1", f"{w}x{h}", max_hz, low_hz, sorted_hz
    except Exception:
        return r"\\.\DISPLAY1", "1920x1080", 60, 60, (60,)


def detect_system_profile() -> SystemProfile:
    os_name, os_build, device_model, is_asus = _detect_os_and_device()
    cpu_name = _detect_cpu_name()
    cpu_cores = os.cpu_count() or 8
    gpu_vendor, gpu_name, gpu_vram_gb, is_rtx50 = _detect_gpu()
    ram_gb = max(1, round(psutil.virtual_memory().total / (1024**3)))
    bat = psutil.sensors_battery()
    has_battery = bat is not None
    has_winget = shutil.which("winget") is not None
    mon_name, native_res, max_hz, low_hz, avail_hz = _detect_display()

    return SystemProfile(
        os_name=os_name,
        os_build=os_build,
        device_model=device_model,
        is_asus=is_asus,
        cpu_name=cpu_name,
        cpu_cores=cpu_cores,
        gpu_vendor=gpu_vendor,
        gpu_name=gpu_name,
        gpu_vram_gb=gpu_vram_gb,
        is_rtx50=is_rtx50,
        ram_gb=ram_gb,
        has_battery=has_battery,
        has_winget=has_winget,
        monitor_name=mon_name,
        native_res=native_res,
        max_hz=max_hz,
        low_hz=low_hz,
        available_hz=avail_hz,
    )


def get_system_profile(refresh: bool = False) -> SystemProfile:
    global _cached_profile
    if _cached_profile is None or refresh:
        _cached_profile = detect_system_profile()
    return _cached_profile
