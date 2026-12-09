"""Enhanced background telemetry collector: CPU, NVIDIA/AMD/Intel GPU, RAM, fans, battery & sparkline history."""

from __future__ import annotations

import re
import shutil
import subprocess
import threading
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import psutil
from gi.repository import GLib

HISTORY_LEN = 45


@dataclass
class SystemMetrics:
    # CPU
    cpu_percent: float = 0.0
    cpu_freq_ghz: float = 0.0
    cpu_temp_c: float | None = None
    cpu_name: str = "CPU"

    # GPU
    gpu_name: str = "GPU"
    gpu_percent: float = 0.0
    gpu_vram_used_mb: int = 0
    gpu_vram_total_mb: int = 0
    gpu_temp_c: float | None = None
    gpu_power_w: float | None = None
    gpu_clock_mhz: int = 0
    gpu_available: bool = False

    # RAM
    ram_percent: float = 0.0
    ram_used_gb: float = 0.0
    ram_total_gb: float = 16.0
    swap_used_gb: float = 0.0
    swap_total_gb: float = 0.0

    # Hardware / Laptop telemetry
    cpu_fan_rpm: int | None = None
    gpu_fan_rpm: int | None = None
    battery_percent: int | None = None
    battery_status: str = ""
    battery_limit: int = 100
    kbd_brightness: str = "Low"
    panel_overdrive: bool = True
    gpu_mux_mode: str = ""

    # Platform controls
    asus_profile: str = "Balanced"
    power_profile: str = "balanced"
    scx_scheduler: str = "Kapalı"

    # Rolling sparkline history (0.0..100.0)
    cpu_history: tuple[float, ...] = field(default_factory=tuple)
    gpu_history: tuple[float, ...] = field(default_factory=tuple)
    ram_history: tuple[float, ...] = field(default_factory=tuple)


def _detect_cpu_name() -> str:
    try:
        with open("/proc/cpuinfo", "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                if line.startswith("model name"):
                    raw = line.split(":", 1)[1].strip()
                    return (
                        raw.replace("(R)", "")
                        .replace("(TM)", "")
                        .replace("14th Gen ", "")
                        .replace("CPU", "")
                        .strip()
                    )
    except Exception:
        pass
    return "CPU"


def _read_cpu_temp() -> float | None:
    try:
        temps = psutil.sensors_temperatures()
        for key in ("coretemp", "k10temp", "zenpower", "acpitz"):
            if key in temps and temps[key]:
                return float(temps[key][0].current)
    except Exception:
        pass
    return None


def _read_fans() -> tuple[int | None, int | None]:
    """Read ASUS hwmon fan1_input/fan2_input first, fallback to any generic hwmon fans."""
    cpu_rpm: int | None = None
    gpu_rpm: int | None = None
    hwmon_root = Path("/sys/class/hwmon")
    if not hwmon_root.is_dir():
        return None, None
    try:
        fallback_rpms: list[int] = []
        for hdir in sorted(hwmon_root.iterdir()):
            name_file = hdir / "name"
            name = name_file.read_text(encoding="utf-8", errors="ignore").strip().lower() if name_file.exists() else ""
            f1 = hdir / "fan1_input"
            f2 = hdir / "fan2_input"
            if "asus" in name:
                if f1.exists():
                    cpu_rpm = int(f1.read_text().strip())
                if f2.exists():
                    gpu_rpm = int(f2.read_text().strip())
                return cpu_rpm, gpu_rpm
            for fp in sorted(hdir.glob("fan*_input")):
                try:
                    fallback_rpms.append(int(fp.read_text().strip()))
                except Exception:
                    pass
        if fallback_rpms:
            cpu_rpm = fallback_rpms[0]
            if len(fallback_rpms) > 1:
                gpu_rpm = fallback_rpms[1]
    except Exception:
        pass
    return cpu_rpm, gpu_rpm


def _read_battery_sysfs() -> tuple[int | None, str, int]:
    pct: int | None = None
    status = ""
    limit = 100
    ps_root = Path("/sys/class/power_supply")
    if not ps_root.is_dir():
        return pct, status, limit
    try:
        for bat in ps_root.glob("BAT*"):
            cap_f = bat / "capacity"
            st_f = bat / "status"
            lim_f = bat / "charge_control_end_threshold"
            if cap_f.exists():
                pct = int(cap_f.read_text().strip())
            if st_f.exists():
                status = st_f.read_text().strip()
            if lim_f.exists():
                limit = int(lim_f.read_text().strip())
            break
    except Exception:
        pass
    return pct, status, limit


def _read_nvidia_metrics() -> dict:
    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw,clocks.gr",
                "--format=csv,noheader,nounits",
            ],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=1.5,
        ).strip()
        if not out:
            return {}
        parts = [p.strip() for p in out.splitlines()[0].split(",")]
        if len(parts) < 7:
            return {}

        def _f(v: str) -> float | None:
            try:
                return float(v)
            except Exception:
                return None

        def _i(v: str) -> int:
            try:
                return int(float(v))
            except Exception:
                return 0

        name = parts[0].replace("NVIDIA GeForce ", "").replace(" Laptop GPU", "")
        return {
            "gpu_available": True,
            "gpu_name": name,
            "gpu_percent": _f(parts[1]) or 0.0,
            "gpu_vram_used_mb": _i(parts[2]),
            "gpu_vram_total_mb": _i(parts[3]) or 8192,
            "gpu_temp_c": _f(parts[4]),
            "gpu_power_w": _f(parts[5]),
            "gpu_clock_mhz": _i(parts[6]),
        }
    except Exception:
        return {"gpu_available": False}


def _read_drm_gpu_metrics(fallback_name: str) -> dict:
    """Fallback telemetry reader for AMD / Intel GPUs via Linux DRM sysfs."""
    drm_root = Path("/sys/class/drm")
    if not drm_root.is_dir():
        return {"gpu_available": False}

    # Pick discrete AMD (0x1002) first, otherwise Intel (0x8086)
    chosen_dev: Path | None = None
    chosen_prio = -1
    for card in sorted(drm_root.glob("card[0-9]*")):
        dev = card / "device"
        vf = dev / "vendor"
        if not vf.exists():
            continue
        try:
            vc = vf.read_text(encoding="utf-8", errors="ignore").strip().lower()
            prio = 2 if vc == "0x1002" else (1 if vc == "0x8086" else 0)
            if prio > chosen_prio and (
                (dev / "gpu_busy_percent").exists()
                or (dev / "mem_info_vram_total").exists()
                or (dev / "hwmon").is_dir()
            ):
                chosen_prio = prio
                chosen_dev = dev
        except Exception:
            continue

    if chosen_dev is None:
        return {"gpu_available": False}

    gpu_pct = 0.0
    vram_used_mb = 0
    vram_total_mb = 0
    gpu_temp: float | None = None
    gpu_power: float | None = None

    try:
        busy_f = chosen_dev / "gpu_busy_percent"
        if busy_f.exists():
            gpu_pct = float(busy_f.read_text().strip())
    except Exception:
        pass

    try:
        vt = chosen_dev / "mem_info_vram_total"
        vu = chosen_dev / "mem_info_vram_used"
        if vt.exists():
            vram_total_mb = int(int(vt.read_text().strip()) / (1024 * 1024))
        if vu.exists():
            vram_used_mb = int(int(vu.read_text().strip()) / (1024 * 1024))
    except Exception:
        pass

    try:
        hw_dir = chosen_dev / "hwmon"
        if hw_dir.is_dir():
            for h in hw_dir.iterdir():
                tf = h / "temp1_input"
                pf = h / "power1_average"
                if tf.exists() and gpu_temp is None:
                    gpu_temp = int(tf.read_text().strip()) / 1000.0
                if pf.exists() and gpu_power is None:
                    gpu_power = int(pf.read_text().strip()) / 1_000_000.0
    except Exception:
        pass

    return {
        "gpu_available": True,
        "gpu_name": fallback_name,
        "gpu_percent": gpu_pct,
        "gpu_vram_used_mb": vram_used_mb,
        "gpu_vram_total_mb": vram_total_mb,
        "gpu_temp_c": gpu_temp,
        "gpu_power_w": gpu_power,
        "gpu_clock_mhz": 0,
    }


def _read_gpu_metrics(fallback_name: str = "GPU") -> dict:
    if shutil.which("nvidia-smi"):
        nv = _read_nvidia_metrics()
        if nv.get("gpu_available"):
            return nv
    return _read_drm_gpu_metrics(fallback_name)


def _read_platform_state() -> dict:
    has_asus = shutil.which("asusctl") is not None
    state = {
        "asus_profile": "Balanced",
        "power_profile": "balanced",
        "scx_scheduler": "Kapalı",
        "kbd_brightness": "Low",
        "panel_overdrive": False,
        "gpu_mux_mode": "Ultimate (dGPU)" if has_asus else "",
    }

    if has_asus:
        try:
            out = subprocess.check_output(
                ["asusctl", "profile", "get"],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=1.2,
            )
            for line in out.splitlines():
                if "Active profile" in line:
                    state["asus_profile"] = line.split(":", 1)[1].strip()
                    break
        except Exception:
            pass

        try:
            out = subprocess.check_output(
                ["asusctl", "leds", "get"],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=1.0,
            )
            m = re.search(r"brightness:\s*(\w+)", out, re.IGNORECASE)
            if m:
                state["kbd_brightness"] = m.group(1).capitalize()
        except Exception:
            pass

        try:
            out = subprocess.check_output(
                ["asusctl", "armoury", "list"],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=1.2,
            )
            m_od = re.search(r"panel_overdrive:\s*\n\s*current:\s*\[([^\]]+)\]", out)
            if m_od:
                state["panel_overdrive"] = "(1)" in m_od.group(1)
            m_mux = re.search(r"gpu_mux_mode:\s*\n\s*current:\s*\[([^\]]+)\]", out)
            if m_mux:
                state["gpu_mux_mode"] = "Ultimate (dGPU)" if "(0)" in m_mux.group(1) else "Standart (Hibrit)"
        except Exception:
            pass

    if shutil.which("powerprofilesctl"):
        try:
            out = subprocess.check_output(
                ["powerprofilesctl", "get"],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=1.0,
            ).strip()
            if out:
                state["power_profile"] = out
        except Exception:
            pass

    if shutil.which("scxctl"):
        try:
            out = subprocess.check_output(
                ["scxctl", "get"],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=1.0,
            ).strip()
            if out and "no scx" not in out.lower():
                state["scx_scheduler"] = out
        except Exception:
            pass

    return state


class TelemetryCollector:
    """Polls hardware metrics in a background thread and pushes updates onto the GTK main loop."""

    def __init__(
        self,
        on_update: Callable[[SystemMetrics], None],
        interval_ms: int = 1000,
    ) -> None:
        self._on_update = on_update
        self._interval_s = max(0.4, interval_ms / 1000.0)
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._cpu_name = _detect_cpu_name()
        from aether.sysinfo import get_system_profile
        prof = get_system_profile()
        self._gpu_fallback_name = prof.gpu_name
        self._gpu_vram_fallback_mb = prof.gpu_vram_gb * 1024 if prof.gpu_vram_gb > 0 else 0
        self._tick = 0
        self._cached_platform: dict = {
            "asus_profile": "Balanced",
            "power_profile": "balanced",
            "scx_scheduler": "Kapalı",
            "kbd_brightness": "Low",
            "panel_overdrive": False,
            "gpu_mux_mode": "Ultimate (dGPU)" if prof.has_asusctl else "",
        }
        self._cpu_hist: deque[float] = deque([0.0] * HISTORY_LEN, maxlen=HISTORY_LEN)
        self._gpu_hist: deque[float] = deque([0.0] * HISTORY_LEN, maxlen=HISTORY_LEN)
        self._ram_hist: deque[float] = deque([0.0] * HISTORY_LEN, maxlen=HISTORY_LEN)

    def set_interval_ms(self, interval_ms: int) -> None:
        self._interval_s = max(0.4, interval_ms / 1000.0)

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        psutil.cpu_percent(interval=None)
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()

    def refresh_platform_now(self) -> None:
        self._tick = 0

    def _collect_once(self) -> SystemMetrics:
        cpu_pct = psutil.cpu_percent(interval=None)
        freq = psutil.cpu_freq()
        cpu_ghz = (freq.current / 1000.0) if freq else 0.0
        cpu_temp = _read_cpu_temp()

        mem = psutil.virtual_memory()
        swap = psutil.swap_memory()
        gpu = _read_gpu_metrics(self._gpu_fallback_name)
        cpu_fan, gpu_fan = _read_fans()
        bat_pct, bat_status, bat_lim = _read_battery_sysfs()

        if self._tick % 3 == 0:
            self._cached_platform = _read_platform_state()
        self._tick += 1

        gpu_pct = gpu.get("gpu_percent", 0.0)
        self._cpu_hist.append(cpu_pct)
        self._gpu_hist.append(gpu_pct)
        self._ram_hist.append(mem.percent)

        p = self._cached_platform
        return SystemMetrics(
            cpu_percent=cpu_pct,
            cpu_freq_ghz=cpu_ghz,
            cpu_temp_c=cpu_temp,
            cpu_name=self._cpu_name,
            gpu_name=gpu.get("gpu_name", self._gpu_fallback_name),
            gpu_percent=gpu_pct,
            gpu_vram_used_mb=gpu.get("gpu_vram_used_mb", 0),
            gpu_vram_total_mb=gpu.get("gpu_vram_total_mb", self._gpu_vram_fallback_mb),
            gpu_temp_c=gpu.get("gpu_temp_c"),
            gpu_power_w=gpu.get("gpu_power_w"),
            gpu_clock_mhz=gpu.get("gpu_clock_mhz", 0),
            gpu_available=gpu.get("gpu_available", False),
            ram_percent=mem.percent,
            ram_used_gb=mem.used / (1024**3),
            ram_total_gb=mem.total / (1024**3),
            swap_used_gb=swap.used / (1024**3),
            swap_total_gb=swap.total / (1024**3),
            cpu_fan_rpm=cpu_fan,
            gpu_fan_rpm=gpu_fan,
            battery_percent=bat_pct,
            battery_status=bat_status,
            battery_limit=bat_lim,
            kbd_brightness=p["kbd_brightness"],
            panel_overdrive=p["panel_overdrive"],
            gpu_mux_mode=p["gpu_mux_mode"],
            asus_profile=p["asus_profile"],
            power_profile=p["power_profile"],
            scx_scheduler=p["scx_scheduler"],
            cpu_history=tuple(self._cpu_hist),
            gpu_history=tuple(self._gpu_hist),
            ram_history=tuple(self._ram_hist),
        )

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            metrics = self._collect_once()
            GLib.idle_add(self._emit, metrics)
            self._stop_event.wait(self._interval_s)

    def _emit(self, metrics: SystemMetrics) -> bool:
        self._on_update(metrics)
        return False
