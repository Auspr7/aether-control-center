"""Auto-Game Profile Daemon (ASUS Scenario Profiles) — detects running games & switches modes automatically."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Callable

import psutil
from gi.repository import GLib


@dataclass(frozen=True)
class DetectedGame:
    name: str
    genre: str
    recommended_gamevisual: str


KNOWN_GAMES: list[tuple[tuple[str, ...], DetectedGame]] = [
    (("cs2", "csgo_linux64"), DetectedGame("Counter-Strike 2", "fps_competitive", "fps")),
    (("genshinimpact", "yuanshen"), DetectedGame("Genshin Impact", "open_world_anime", "vivid")),
    (("minecraft", "net.minecraft", "fabricmc"), DetectedGame("Minecraft", "sandbox_voxel", "scenery")),
    (("cyberpunk2077",), DetectedGame("Cyberpunk 2077", "aaa_cinematic", "cinema")),
    (("eldenring",), DetectedGame("Elden Ring", "aaa_cinematic", "cinema")),
    (("witcher3",), DetectedGame("The Witcher 3", "aaa_cinematic", "scenery")),
    (("rdr2",), DetectedGame("Red Dead Redemption 2", "aaa_cinematic", "cinema")),
    (("forzahorizon", "assettocorsa"), DetectedGame("Yarış Oyunu", "racing_sim", "racing")),
    (("dota2", "league of legends"), DetectedGame("MOBA / Strateji", "strategy_indie", "rts_rpg")),
]


def detect_running_game() -> DetectedGame | None:
    """Scan running processes cleanly for known games or Steam Proton/Native game binaries."""
    try:
        for proc in psutil.process_iter(["name", "cmdline"]):
            name = (proc.info.get("name") or "").lower()
            cmd_list = proc.info.get("cmdline") or []
            cmd = " ".join(cmd_list).lower()
            if not name:
                continue
            if "aether" in cmd or "legacylauncher" in cmd:
                continue

            for patterns, game in KNOWN_GAMES:
                if any(p in name or p in cmd for p in patterns):
                    return game

            if "steamapps/common/" in cmd and "proton" not in name and "steam" not in name:
                try:
                    after = cmd.split("steamapps/common/", 1)[1]
                    folder = after.split("/", 1)[0].strip()
                    if folder and "proton" not in folder and "steamlinuxruntime" not in folder:
                        return DetectedGame(folder.title(), "aaa_cinematic", "racing")
                except Exception:
                    pass
    except Exception:
        pass
    return None


class AutoProfileDaemon:
    """Watches for active games in the background and fires on_game_state(DetectedGame | None)."""

    def __init__(self, on_game_state: Callable[[DetectedGame | None], None]) -> None:
        self._on_game_state = on_game_state
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._enabled = True
        self._current: DetectedGame | None = None

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled
        if not enabled and self._current is not None:
            self._current = None
            GLib.idle_add(lambda: (self._on_game_state(None), False)[1])

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.is_set():
            if self._enabled:
                found = detect_running_game()
                cur_name = self._current.name if self._current else None
                new_name = found.name if found else None
                if cur_name != new_name:
                    self._current = found
                    GLib.idle_add(lambda g=found: (self._on_game_state(g), False)[1])
            self._stop.wait(2.5)
