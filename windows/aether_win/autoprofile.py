"""Windows Auto-Game Scenario Profile Daemon: detects running game .exe and emits Qt signals."""

from __future__ import annotations

import threading
from dataclasses import dataclass

import psutil
from PySide6.QtCore import QObject, Signal

KNOWN_GAMES = {
    "cs2.exe": ("Counter-Strike 2", "fps"),
    "valorant-win64-shipping.exe": ("VALORANT", "fps"),
    "genshinimpact.exe": ("Genshin Impact", "scenery"),
    "yuanshen.exe": ("Genshin Impact", "scenery"),
    "client-win64-shipping.exe": ("Wuthering Waves", "scenery"),
    "cyberpunk2077.exe": ("Cyberpunk 2077", "cinema"),
    "eldenring.exe": ("Elden Ring", "cinema"),
    "rdr2.exe": ("Red Dead Redemption 2", "cinema"),
    "witcher3.exe": ("The Witcher 3", "cinema"),
    "forzahorizon5.exe": ("Forza Horizon 5", "racing"),
    "javaw.exe": ("Minecraft Java", "scenery"),
    "minecraft.windows.exe": ("Minecraft Bedrock", "scenery"),
    "r5apex.exe": ("Apex Legends", "fps"),
    "overwatch.exe": ("Overwatch 2", "fps"),
    "league of legends.exe": ("League of Legends", "rts_rpg"),
    "dota2.exe": ("Dota 2", "rts_rpg"),
}


@dataclass(frozen=True)
class DetectedGame:
    name: str
    exe: str
    recommended_gamevisual: str


class AutoProfileDaemon(QObject):
    game_state_changed = Signal(object)  # DetectedGame | None

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._enabled = True
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_game: str | None = None

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()

    def _scan_once(self) -> DetectedGame | None:
        try:
            for proc in psutil.process_iter(["name"]):
                nm = (proc.info.get("name") or "").lower()
                if nm in KNOWN_GAMES:
                    title, gv = KNOWN_GAMES[nm]
                    return DetectedGame(name=title, exe=nm, recommended_gamevisual=gv)
        except Exception:
            pass
        return None

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            found = self._scan_once() if self._enabled else None
            cur = found.name if found else None
            if cur != self._last_game:
                self._last_game = cur
                self.game_state_changed.emit(found)
            self._stop_event.wait(3.0)
