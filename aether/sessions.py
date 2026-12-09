"""Game Session Performance & Thermal History Tracker (~/.config/aether/sessions.json)."""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from aether.config import CONFIG_DIR
from aether.telemetry import SystemMetrics

SESSIONS_FILE = CONFIG_DIR / "sessions.json"
MAX_SESSIONS = 50


@dataclass
class SessionRecord:
    game_name: str
    mode_id: str
    started_at: str
    duration_sec: int
    max_cpu_temp: float
    max_gpu_temp: float
    avg_cpu_temp: float
    avg_gpu_temp: float
    avg_gpu_power_w: float
    peak_vram_gb: float
    peak_ram_gb: float


def load_sessions() -> list[SessionRecord]:
    if not SESSIONS_FILE.exists():
        return []
    try:
        raw = json.loads(SESSIONS_FILE.read_text(encoding="utf-8"))
        out: list[SessionRecord] = []
        for item in raw:
            valid = {k: v for k, v in item.items() if k in SessionRecord.__dataclass_fields__}
            out.append(SessionRecord(**valid))
        return out
    except Exception:
        return []


def clear_sessions() -> None:
    if SESSIONS_FILE.exists():
        SESSIONS_FILE.unlink(missing_ok=True)


class SessionTracker:
    """Tracks live thermal, power, and memory telemetry for the active game session."""

    def __init__(self) -> None:
        self.active_game: str | None = None
        self.active_mode: str = "default"
        self._start_ts: float = 0.0
        self._started_iso: str = ""
        self._samples: int = 0
        self._max_cpu_t: float = 0.0
        self._max_gpu_t: float = 0.0
        self._sum_cpu_t: float = 0.0
        self._sum_gpu_t: float = 0.0
        self._sum_gpu_w: float = 0.0
        self._cpu_t_count: int = 0
        self._gpu_t_count: int = 0
        self._gpu_w_count: int = 0
        self._peak_vram: float = 0.0
        self._peak_ram: float = 0.0

    def start_session(self, game_name: str, mode_id: str) -> None:
        self.active_game = game_name
        self.active_mode = mode_id
        self._start_ts = time.monotonic()
        self._started_iso = datetime.now().strftime("%Y-%m-%d %H:%M")
        self._samples = 0
        self._max_cpu_t = 0.0
        self._max_gpu_t = 0.0
        self._sum_cpu_t = 0.0
        self._sum_gpu_t = 0.0
        self._sum_gpu_w = 0.0
        self._cpu_t_count = 0
        self._gpu_t_count = 0
        self._gpu_w_count = 0
        self._peak_vram = 0.0
        self._peak_ram = 0.0

    def record_sample(self, m: SystemMetrics) -> None:
        if not self.active_game:
            return
        self._samples += 1
        if m.cpu_temp_c is not None:
            self._max_cpu_t = max(self._max_cpu_t, m.cpu_temp_c)
            self._sum_cpu_t += m.cpu_temp_c
            self._cpu_t_count += 1
        if m.gpu_temp_c is not None:
            self._max_gpu_t = max(self._max_gpu_t, m.gpu_temp_c)
            self._sum_gpu_t += m.gpu_temp_c
            self._gpu_t_count += 1
        if m.gpu_power_w is not None:
            self._sum_gpu_w += m.gpu_power_w
            self._gpu_w_count += 1
        self._peak_vram = max(self._peak_vram, m.gpu_vram_used_mb / 1024.0)
        self._peak_ram = max(self._peak_ram, m.ram_used_gb)

    def current_snapshot(self) -> SessionRecord | None:
        if not self.active_game:
            return None
        dur = max(1, int(time.monotonic() - self._start_ts))
        return SessionRecord(
            game_name=self.active_game,
            mode_id=self.active_mode,
            started_at=self._started_iso,
            duration_sec=dur,
            max_cpu_temp=round(self._max_cpu_t, 1),
            max_gpu_temp=round(self._max_gpu_t, 1),
            avg_cpu_temp=round(self._sum_cpu_t / self._cpu_t_count, 1) if self._cpu_t_count else 0.0,
            avg_gpu_temp=round(self._sum_gpu_t / self._gpu_t_count, 1) if self._gpu_t_count else 0.0,
            avg_gpu_power_w=round(self._sum_gpu_w / self._gpu_w_count, 1) if self._gpu_w_count else 0.0,
            peak_vram_gb=round(self._peak_vram, 2),
            peak_ram_gb=round(self._peak_ram, 2),
        )

    def end_session(self, force: bool = False, persist: bool = True) -> SessionRecord | None:
        snap = self.current_snapshot()
        self.active_game = None
        if snap is None:
            return None
        if not force and (snap.duration_sec < 5 or self._samples == 0):
            return None
        if persist:
            items = load_sessions()
            items.insert(0, snap)
            items = items[:MAX_SESSIONS]
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            SESSIONS_FILE.write_text(
                json.dumps([asdict(x) for x in items], indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        return snap
