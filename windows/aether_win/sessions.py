"""Game session telemetry & thermal/FPS log recorder for Aether Windows."""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from typing import Any

from aether_win.config import CONFIG_DIR
from aether_win.telemetry import SystemMetrics

SESSIONS_FILE = CONFIG_DIR / "sessions.json"


@dataclass
class SessionRecord:
    game_name: str
    mode_id: str
    started_at: float
    duration_sec: int
    avg_cpu_pct: float
    avg_gpu_pct: float
    max_gpu_temp: float
    avg_gpu_power_w: float
    max_ram_gb: float


class SessionTracker:
    def __init__(self) -> None:
        self._active_game: str | None = None
        self._mode_id: str = "default"
        self._start_ts: float = 0.0
        self._samples: list[dict[str, Any]] = []

    def start_session(self, game_name: str, mode_id: str) -> None:
        if self._active_game == game_name:
            return
        if self._active_game:
            self.end_session()
        self._active_game = game_name
        self._mode_id = mode_id
        self._start_ts = time.time()
        self._samples.clear()

    def record_sample(self, m: SystemMetrics) -> None:
        if not self._active_game:
            return
        self._samples.append(
            {
                "cpu": m.cpu_percent,
                "gpu": m.gpu_percent,
                "g_temp": m.gpu_temp_c,
                "g_pwr": m.gpu_power_w,
                "ram": m.ram_used_gb,
            }
        )

    def end_session(self) -> SessionRecord | None:
        if not self._active_game:
            return None
        dur = max(1, int(time.time() - self._start_ts))
        g_name = self._active_game
        self._active_game = None
        if dur < 5 or not self._samples:
            self._samples.clear()
            return None

        n = len(self._samples)
        g_temps = [s["g_temp"] for s in self._samples if s["g_temp"] is not None]
        g_pwrs = [s["g_pwr"] for s in self._samples if s["g_pwr"] is not None]
        rec = SessionRecord(
            game_name=g_name,
            mode_id=self._mode_id,
            started_at=self._start_ts,
            duration_sec=dur,
            avg_cpu_pct=round(sum(s["cpu"] for s in self._samples) / n, 1),
            avg_gpu_pct=round(sum(s["gpu"] for s in self._samples) / n, 1),
            max_gpu_temp=round(max(g_temps), 1) if g_temps else 0.0,
            avg_gpu_power_w=round(sum(g_pwrs) / len(g_pwrs), 1) if g_pwrs else 0.0,
            max_ram_gb=round(max(s["ram"] for s in self._samples), 1),
        )
        self._samples.clear()
        history = load_sessions()
        history.insert(0, rec)
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        SESSIONS_FILE.write_text(json.dumps([asdict(r) for r in history[:50]], indent=2), encoding="utf-8")
        return rec


def load_sessions() -> list[SessionRecord]:
    if not SESSIONS_FILE.exists():
        return []
    try:
        raw = json.loads(SESSIONS_FILE.read_text(encoding="utf-8"))
        return [SessionRecord(**item) for item in raw if isinstance(item, dict)]
    except Exception:
        return []


def clear_sessions() -> None:
    if SESSIONS_FILE.exists():
        SESSIONS_FILE.unlink()
