"""Auto-Profile Game Watcher & Session Telemetry Tracker.

Monitors running processes for CS2, Minecraft, Genshin Impact, and installed Steam games.
Automatically applies the game's saved Performance Mode on launch, tracks peak temps / avg
usage during the session, and restores the default profile + records a session summary on exit.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Callable

import psutil
from gi.repository import GLib

from aether.telemetry import SystemMetrics


@dataclass
class ActiveSession:
    game_id: str
    game_name: str
    started_at: float
    samples: int = 0
    cpu_sum: float = 0.0
    gpu_sum: float = 0.0
    watt_sum: float = 0.0
    peak_cpu_temp: float = 0.0
    peak_gpu_temp: float = 0.0

    def record(self, m: SystemMetrics) -> None:
        self.samples += 1
        self.cpu_sum += m.cpu_percent
        self.gpu_sum += m.gpu_percent
        if m.gpu_power_w is not None:
            self.watt_sum += m.gpu_power_w
        if m.cpu_temp_c is not None and m.cpu_temp_c > self.peak_cpu_temp:
            self.peak_cpu_temp = m.cpu_temp_c
        if m.gpu_temp_c is not None and m.gpu_temp_c > self.peak_gpu_temp:
            self.peak_gpu_temp = m.gpu_temp_c

    def to_summary(self) -> dict:
        dur_min = max(1, int((time.time() - self.started_at) / 60))
        n = max(1, self.samples)
        return {
            "game_id": self.game_id,
            "game_name": self.game_name,
            "ended_at": datetime.now().strftime("%H:%M"),
            "duration_min": dur_min,
            "avg_cpu": round(self.cpu_sum / n, 1),
            "avg_gpu": round(self.gpu_sum / n, 1),
            "avg_watt": round(self.watt_sum / n, 1),
            "peak_cpu_temp": round(self.peak_cpu_temp, 0),
            "peak_gpu_temp": round(self.peak_gpu_temp, 0),
        }


KNOWN_PROCESS_MATCHERS: list[tuple[str, str, Callable[[str, str], bool]]] = [
    ("steam_730", "Counter-Strike 2", lambda name, cmd: name == "cs2" or "/cs2" in cmd),
    (
        "minecraft_default",
        "Minecraft (Java Edition)",
        lambda name, cmd: "java" in name and ("minecraft" in cmd or "net.fabricmc" in cmd or "net.minecraftforge" in cmd),
    ),
    (
        "genshin_default",
        "Genshin Impact",
        lambda name, cmd: "genshinimpact" in name or "genshinimpact.exe" in cmd,
    ),
]


def detect_running_game() -> tuple[str, str] | None:
    try:
        for proc in psutil.process_iter(["name", "cmdline"]):
            name = (proc.info.get("name") or "").lower()
            cmdline = " ".join(proc.info.get("cmdline") or []).lower()
            for gid, gname, matcher in KNOWN_PROCESS_MATCHERS:
                if matcher(name, cmdline):
                    return gid, gname
    except Exception:
        pass
    return None


class GameWatcher:
    """Lightweight background watcher for automatic per-game mode switching & session stats."""

    def __init__(
        self,
        on_game_started: Callable[[str, str], None],
        on_game_stopped: Callable[[dict], None],
        interval_s: float = 2.5,
    ) -> None:
        self._on_started = on_game_started
        self._on_stopped = on_game_stopped
        self._interval_s = interval_s
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.active_session: ActiveSession | None = None
        self.enabled: bool = True

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def feed_metrics(self, m: SystemMetrics) -> None:
        if self.active_session is not None:
            self.active_session.record(m)

    def _loop(self) -> None:
        while not self._stop.is_set():
            if self.enabled:
                detected = detect_running_game()
                if detected and self.active_session is None:
                    gid, gname = detected
                    self.active_session = ActiveSession(
                        game_id=gid,
                        game_name=gname,
                        started_at=time.time(),
                    )
                    GLib.idle_add(lambda g=gid, n=gname: (self._on_started(g, n), False)[1])
                elif not detected and self.active_session is not None:
                    summary = self.active_session.to_summary()
                    self.active_session = None
                    GLib.idle_add(lambda s=summary: (self._on_stopped(s), False)[1])
            self._stop.wait(self._interval_s)
