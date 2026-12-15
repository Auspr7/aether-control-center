"""Background telemetry collector for Windows 10/11: CPU, GPU, RAM, Battery, Power Plan & sparkline history."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import threading
from collections import deque
from dataclasses import dataclass, field

import psutil
from PySide6.QtCore import QObject, Signal

from aether_win.sysinfo import get_system_profile, win_subprocess_kwargs

HISTORY_LEN = 45


@dataclass
class SystemMetrics:
    cpu_percent: float = 0.0
    cpu_freq_ghz: float = 0.0
    cpu_temp_c: float | None = None
    cpu_name: str = "CPU"

    gpu_name: str = "GPU"
    gpu_percent: float = 0.0
    gpu_vram_used_mb: int = 0
    gpu_vram_total_mb: int = 0
    gpu_temp_c: float | None = None
    gpu_power_w: float | None = None
    gpu_clock_mhz: int = 0
    gpu_available: bool = False

    ram_percent: float = 0.0
    ram_used_gb: float = 0.0
    ram_total_gb: float = 16.0
    swap_used_gb: float = 0.0
    swap_total_gb: float = 0.0

    battery_percent: int | None = None
    battery_status: str = ""
    power_plan_name: str = "Dengeli"
    gamemode_active: bool = True

    cpu_history: tuple[float, ...] = field(default_factory=tuple)
    gpu_history: tuple[float, ...] = field(default_factory=tuple)
    ram_history: tuple[float, ...] = field(default_factory=tuple)


def _find_nvidia_smi() -> str | None:
    smi = shutil.which("nvidia-smi")
    if smi:
        return smi
    if sys.platform == "win32":
        cand = os.path.join(
            os.environ.get("ProgramFiles", r"C:\Program Files"),
            "NVIDIA Corporation",
            "NVSMI",
            "nvidia-smi.exe",
        )
        if os.path.exists(cand):
            return cand
    return None


def _read_nvidia_metrics(smi_path: str | None) -> dict:
    if not smi_path:
        return {"gpu_available": False}
    try:
        out = subprocess.check_output(
            [
                smi_path,
                "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw,clocks.gr",
                "--format=csv,noheader,nounits",
            ],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=1.8,
            **win_subprocess_kwargs(),
        ).strip()
        if not out:
            return {"gpu_available": False}
        parts = [p.strip() for p in out.splitlines()[0].split(",")]
        if len(parts) < 7:
            return {"gpu_available": False}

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
            "gpu_vram_total_mb": _i(parts[3]),
            "gpu_temp_c": _f(parts[4]),
            "gpu_power_w": _f(parts[5]),
            "gpu_clock_mhz": _i(parts[6]),
        }
    except Exception:
        return {"gpu_available": False}


def _read_active_power_plan() -> str:
    if sys.platform != "win32":
        return "Balanced"
    try:
        out = subprocess.check_output(
            ["powercfg", "/getactivescheme"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=1.5,
            **win_subprocess_kwargs(),
        ).strip()
        m = re.search(r"\(([^)]+)\)\s*$", out)
        if m:
            return m.group(1)
    except Exception:
        pass
    return "Dengeli"


class TelemetryCollector(QObject):
    """Polls hardware metrics in a background daemon thread and emits Qt signals safely."""

    updated = Signal(object)

    def __init__(self, interval_ms: int = 1000, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._interval_s = max(0.4, interval_ms / 1000.0)
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        prof = get_system_profile()
        self._cpu_name = prof.cpu_name
        self._gpu_fallback_name = prof.gpu_name
        self._gpu_vram_fallback_mb = prof.gpu_vram_gb * 1024 if prof.gpu_vram_gb > 0 else 0
        self._smi_path = _find_nvidia_smi()
        self._tick = 0
        self._cached_plan = "Dengeli"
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

        mem = psutil.virtual_memory()
        swap = psutil.swap_memory()
        gpu = _read_nvidia_metrics(self._smi_path)

        bat = psutil.sensors_battery()
        bat_pct = int(round(bat.percent)) if bat else None
        bat_status = ("Şarj Oluyor" if bat.power_plugged else "Pilde") if bat else ""

        if self._tick % 3 == 0:
            self._cached_plan = _read_active_power_plan()
        self._tick += 1

        gpu_pct = float(gpu.get("gpu_percent", 0.0))
        self._cpu_hist.append(cpu_pct)
        self._gpu_hist.append(gpu_pct)
        self._ram_hist.append(mem.percent)

        return SystemMetrics(
            cpu_percent=cpu_pct,
            cpu_freq_ghz=cpu_ghz,
            cpu_temp_c=None,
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
            battery_percent=bat_pct,
            battery_status=bat_status,
            power_plan_name=self._cached_plan,
            cpu_history=tuple(self._cpu_hist),
            gpu_history=tuple(self._gpu_hist),
            ram_history=tuple(self._ram_hist),
        )

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            metrics = self._collect_once()
            if not self._stop_event.is_set():
                self.updated.emit(metrics)
            self._stop_event.wait(self._interval_s)
