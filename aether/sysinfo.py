"""Universal Linux hardware, OS, desktop environment, and display detector for Aether."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import psutil


@dataclass
class SystemProfile:
    distro_id: str = "linux"
    distro_name: str = "Linux"
    pkg_manager: str = "unknown"       # paru | yay | pacman | dnf | apt | unknown
    desktop: str = "other"             # kde | hyprland | gnome | other
    device_model: str = "Linux PC"
    cpu_name: str = "CPU"
    cpu_cores: int = 8
    gpu_vendor: str = "unknown"        # nvidia | amd | intel | unknown
    gpu_name: str = "GPU"
    gpu_vram_gb: int = 0
    is_rtx50: bool = False
    ram_gb: int = 16
    has_asusctl: bool = False
    has_scxctl: bool = False
    has_powerprofilesctl: bool = False
    has_battery: bool = False
    monitor_name: str = "eDP-1"
    native_res: str = "1920x1080"
    max_hz: int = 60
    low_hz: int = 60
    available_hz: tuple[int, ...] = (60,)


_cached_profile: SystemProfile | None = None


def _detect_os() -> tuple[str, str]:
    os_rel = Path("/etc/os-release")
    distro_id = "linux"
    distro_name = "Linux"
    if os_rel.exists():
        try:
            for line in os_rel.read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.startswith("ID="):
                    distro_id = line.split("=", 1)[1].strip().strip('"').lower()
                elif line.startswith("PRETTY_NAME="):
                    distro_name = line.split("=", 1)[1].strip().strip('"')
        except Exception:
            pass
    return distro_id, distro_name


def _detect_pkg_manager() -> str:
    for mgr in ("paru", "yay", "pacman", "dnf", "apt-get", "apt"):
        if shutil.which(mgr):
            return "apt" if mgr.startswith("apt") else mgr
    return "unknown"


def _detect_device_model() -> str:
    dmi = Path("/sys/devices/virtual/dmi/id")
    prod = ""
    vendor = ""
    try:
        pf = dmi / "product_name"
        vf = dmi / "sys_vendor"
        if pf.exists():
            prod = pf.read_text(encoding="utf-8", errors="ignore").strip()
        if vf.exists():
            vendor = vf.read_text(encoding="utf-8", errors="ignore").strip()
    except Exception:
        pass
    invalid = {"to be filled by o.e.m.", "default string", "system product name", ""}
    if prod.lower() in invalid:
        prod = ""
    if "_" in prod and " " in prod:
        # Clean DMI suffixes like "ASUS TUF Gaming F16 FX608JHR_FX608JHR"
        parts = prod.split("_", 1)[0].strip().rsplit(" ", 1)
        if len(parts) == 2 and any(c.isdigit() for c in parts[1]):
            prod = parts[0]
    if prod and vendor and vendor.split()[0].lower() not in prod.lower():
        if "asustek" in vendor.lower():
            if "asus" not in prod.lower():
                return f"ASUS {prod}"
        else:
            return f"{vendor.split()[0]} {prod}"
    return prod or "Linux PC"


def _detect_cpu_name() -> str:
    try:
        with open("/proc/cpuinfo", "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                if line.startswith("model name"):
                    raw = line.split(":", 1)[1].strip()
                    clean = (
                        raw.replace("(R)", "")
                        .replace("(TM)", "")
                        .replace("CPU", "")
                    )
                    clean = re.sub(r"\b\d+th Gen\s+", "", clean)
                    clean = re.sub(r"\s+@.*$", "", clean)
                    return re.sub(r"\s+", " ", clean).strip() or "CPU"
    except Exception:
        pass
    return "CPU"


def _detect_gpu() -> tuple[str, str, int, bool]:
    """Detect primary GPU vendor, clean name, VRAM (GB), and RTX 50 Blackwell flag."""
    if shutil.which("nvidia-smi"):
        try:
            out = subprocess.check_output(
                ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=2.0,
            ).strip()
            if out:
                parts = [p.strip() for p in out.splitlines()[0].split(",")]
                raw_name = parts[0]
                vram_mb = int(float(parts[1])) if len(parts) > 1 and parts[1].isdigit() else 0
                clean = raw_name.replace("NVIDIA GeForce ", "").replace(" Laptop GPU", "").strip()
                vram_gb = max(1, round(vram_mb / 1024)) if vram_mb > 0 else 0
                is_rtx50 = bool(re.search(r"\bRTX\s*50\d{2}\b", clean, re.IGNORECASE))
                return "nvidia", clean, vram_gb, is_rtx50
        except Exception:
            pass

    drm_root = Path("/sys/class/drm")
    vendor_code = ""
    vram_gb = 0
    if drm_root.is_dir():
        candidates: list[tuple[int, str, Path]] = []
        for card in sorted(drm_root.glob("card[0-9]*")):
            dev = card / "device"
            vf = dev / "vendor"
            if not vf.exists():
                continue
            try:
                vc = vf.read_text(encoding="utf-8", errors="ignore").strip().lower()
                # Prefer discrete AMD/NVIDIA over Intel iGPU if both exist
                prio = 2 if vc in ("0x10de", "0x1002") else (1 if vc == "0x8086" else 0)
                candidates.append((prio, vc, dev))
            except Exception:
                continue
        if candidates:
            candidates.sort(key=lambda x: x[0], reverse=True)
            _, vendor_code, dev = candidates[0]
            vram_f = dev / "mem_info_vram_total"
            if vram_f.exists():
                try:
                    vram_bytes = int(vram_f.read_text().strip())
                    vram_gb = max(1, round(vram_bytes / (1024**3)))
                except Exception:
                    pass

    vendor_map = {"0x10de": "nvidia", "0x1002": "amd", "0x8086": "intel"}
    gpu_vendor = vendor_map.get(vendor_code, "unknown")

    gpu_name = ""
    if shutil.which("lspci"):
        try:
            out = subprocess.check_output(["lspci", "-mm"], stderr=subprocess.DEVNULL, text=True, timeout=2.0)
            vga_lines = [
                ln for ln in out.splitlines()
                if '"VGA' in ln or '"3D' in ln or '"Display' in ln
            ]
            # Pick discrete GPU if multiple
            chosen = ""
            for ln in vga_lines:
                if "NVIDIA" in ln or "AMD" in ln or "Radeon" in ln:
                    chosen = ln
                    break
            if not chosen and vga_lines:
                chosen = vga_lines[0]
            if chosen:
                fields = re.findall(r'"([^"]*)"', chosen)
                if len(fields) >= 4:
                    raw_dev = re.sub(r"\[([^\]]+)\]", r"\1", fields[3]).strip()
                    gpu_name = raw_dev[:48]
                    if gpu_vendor == "unknown":
                        low = (fields[2] + " " + raw_dev).lower()
                        if "nvidia" in low:
                            gpu_vendor = "nvidia"
                        elif "amd" in low or "ati" in low or "radeon" in low:
                            gpu_vendor = "amd"
                        elif "intel" in low:
                            gpu_vendor = "intel"
        except Exception:
            pass

    if not gpu_name:
        fallback_names = {"nvidia": "NVIDIA GPU", "amd": "AMD Radeon GPU", "intel": "Intel Graphics"}
        gpu_name = fallback_names.get(gpu_vendor, "GPU")

    is_rtx50 = bool(re.search(r"\bRTX\s*50\d{2}\b", gpu_name, re.IGNORECASE))
    return gpu_vendor, gpu_name, vram_gb, is_rtx50


def _detect_display(desktop: str) -> tuple[str, str, int, int, tuple[int, ...]]:
    """Detect primary output name, native resolution, max Hz, low Hz, and all unique Hz."""
    mon_name = "eDP-1"
    native_res = "1920x1080"
    hz_set: set[int] = set()

    if desktop == "kde" and shutil.which("kscreen-doctor"):
        try:
            out = subprocess.check_output(
                ["kscreen-doctor", "-o"],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=2.5,
            )
            clean = re.sub(r"\x1b\[[0-9;]*m", "", out)
            m_out = re.search(r"Output:\s+\d+\s+(\S+)", clean)
            if m_out:
                mon_name = m_out.group(1)
            # Geometry or current active mode (*) gives native resolution
            m_cur = re.search(r"(\d+x\d+)@(\d+)(?:\.\d+)?\*", clean)
            if m_cur:
                native_res = m_cur.group(1)
            else:
                m_geo = re.search(r"Geometry:\s+\S+\s+(\d+x\d+)", clean)
                if m_geo:
                    native_res = m_geo.group(1)
            for m_mode in re.finditer(rf"{re.escape(native_res)}@(\d+)(?:\.\d+)?", clean):
                hz_val = int(round(float(m_mode.group(1))))
                if 24 <= hz_val <= 540:
                    hz_set.add(hz_val)
        except Exception:
            pass

    elif desktop == "hyprland" and shutil.which("hyprctl"):
        try:
            out = subprocess.check_output(
                ["hyprctl", "monitors", "-j"],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=2.0,
            )
            mons = json.loads(out)
            if isinstance(mons, list) and mons:
                m0 = mons[0]
                mon_name = str(m0.get("name") or mon_name)
                w = int(m0.get("width") or 1920)
                h = int(m0.get("height") or 1080)
                native_res = f"{w}x{h}"
                rr = int(round(float(m0.get("refreshRate") or 60)))
                if 24 <= rr <= 540:
                    hz_set.add(rr)
                for av in m0.get("availableModes") or []:
                    m_av = re.search(rf"{w}x{h}@(\d+)(?:\.\d+)?", str(av))
                    if m_av:
                        hv = int(m_av.group(1))
                        if 24 <= hv <= 540:
                            hz_set.add(hv)
        except Exception:
            pass

    if not hz_set:
        hz_set = {60}
    sorted_hz = tuple(sorted(hz_set))
    max_hz = sorted_hz[-1]
    low_hz = 60 if 60 in sorted_hz else sorted_hz[0]
    return mon_name, native_res, max_hz, low_hz, sorted_hz


def _detect_battery() -> bool:
    ps_root = Path("/sys/class/power_supply")
    if not ps_root.is_dir():
        return False
    return any(True for _ in ps_root.glob("BAT*"))


def detect_system_profile() -> SystemProfile:
    """Inspect current Linux hardware, distro, desktop, GPU, and monitor."""
    from aether.desktop import get_desktop_env

    distro_id, distro_name = _detect_os()
    pkg_manager = _detect_pkg_manager()
    desktop = get_desktop_env()
    device_model = _detect_device_model()
    cpu_name = _detect_cpu_name()
    cpu_cores = os.cpu_count() or 8
    gpu_vendor, gpu_name, gpu_vram_gb, is_rtx50 = _detect_gpu()
    ram_gb = max(1, round(psutil.virtual_memory().total / (1024**3)))
    has_asusctl = shutil.which("asusctl") is not None
    has_scxctl = shutil.which("scxctl") is not None
    has_powerprofilesctl = shutil.which("powerprofilesctl") is not None
    has_battery = _detect_battery()
    mon_name, native_res, max_hz, low_hz, avail_hz = _detect_display(desktop)

    return SystemProfile(
        distro_id=distro_id,
        distro_name=distro_name,
        pkg_manager=pkg_manager,
        desktop=desktop,
        device_model=device_model,
        cpu_name=cpu_name,
        cpu_cores=cpu_cores,
        gpu_vendor=gpu_vendor,
        gpu_name=gpu_name,
        gpu_vram_gb=gpu_vram_gb,
        is_rtx50=is_rtx50,
        ram_gb=ram_gb,
        has_asusctl=has_asusctl,
        has_scxctl=has_scxctl,
        has_powerprofilesctl=has_powerprofilesctl,
        has_battery=has_battery,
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
