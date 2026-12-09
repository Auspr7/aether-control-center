"""ShadowPlay-style Instant Replay (NVENC via gpu-screen-recorder) + Recording + Instant Screenshot."""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
from datetime import datetime
from pathlib import Path

VIDEOS_DIR = Path.home() / "Videolar" / "Aether"
SHOTS_DIR = Path.home() / "Resimler" / "Aether"


def is_gsr_installed() -> bool:
    return shutil.which("gpu-screen-recorder") is not None


class RecorderService:
    """Manages gpu-screen-recorder Instant Replay & video recording processes + Spectacle screenshots."""

    def __init__(self) -> None:
        self._replay_proc: subprocess.Popen | None = None
        self._rec_proc: subprocess.Popen | None = None

    @property
    def is_replay_running(self) -> bool:
        return self._replay_proc is not None and self._replay_proc.poll() is None

    @property
    def is_recording_running(self) -> bool:
        return self._rec_proc is not None and self._rec_proc.poll() is None

    def start_replay(self, seconds: int = 60, fps: int = 60, quality: str = "high") -> tuple[bool, str]:
        if not is_gsr_installed():
            return False, "gpu-screen-recorder kurulu değil (paru -S gpu-screen-recorder)"
        if self.is_replay_running:
            self.stop_replay()
        VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
        cmd = [
            "gpu-screen-recorder",
            "-w", "screen",
            "-f", str(fps),
            "-a", "default_output",
            "-c", "mp4",
            "-r", str(seconds),
            "-q", quality,
            "-o", str(VIDEOS_DIR),
        ]
        try:
            self._replay_proc = subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return True, f"Anlık Klip Aktif ({seconds} sn • {fps} FPS)"
        except Exception as e:
            return False, f"Başlatma hatası: {e}"

    def save_replay_clip(self) -> tuple[bool, str]:
        if not self.is_replay_running or self._replay_proc is None:
            return False, "Önce Anlık Klip tamponunu başlatmalısın"
        try:
            self._replay_proc.send_signal(signal.SIGUSR1)
            return True, f"Son klip kaydedildi → {VIDEOS_DIR}"
        except Exception as e:
            return False, f"Klip kaydetme hatası: {e}"

    def stop_replay(self) -> tuple[bool, str]:
        if self._replay_proc is not None:
            try:
                if self._replay_proc.poll() is None:
                    self._replay_proc.send_signal(signal.SIGINT)
                    self._replay_proc.wait(timeout=3.0)
            except Exception:
                try:
                    self._replay_proc.kill()
                except Exception:
                    pass
            self._replay_proc = None
        return True, "Anlık Klip durduruldu"

    def start_recording(self, fps: int = 60, quality: str = "high") -> tuple[bool, str]:
        if not is_gsr_installed():
            return False, "gpu-screen-recorder kurulu değil (paru -S gpu-screen-recorder)"
        if self.is_recording_running:
            return True, "Video kaydı zaten devam ediyor"
        VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        out_file = VIDEOS_DIR / f"aether_rec_{ts}.mp4"
        cmd = [
            "gpu-screen-recorder",
            "-w", "screen",
            "-f", str(fps),
            "-a", "default_output",
            "-c", "mp4",
            "-q", quality,
            "-o", str(out_file),
        ]
        try:
            self._rec_proc = subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return True, f"Kayıt başladı → {out_file.name}"
        except Exception as e:
            return False, f"Kayıt hatası: {e}"

    def stop_recording(self) -> tuple[bool, str]:
        if self._rec_proc is not None:
            try:
                if self._rec_proc.poll() is None:
                    self._rec_proc.send_signal(signal.SIGINT)
                    self._rec_proc.wait(timeout=4.0)
            except Exception:
                try:
                    self._rec_proc.kill()
                except Exception:
                    pass
            self._rec_proc = None
            return True, f"Video kaydı kaydedildi → {VIDEOS_DIR}"
        return False, "Aktif video kaydı yok"

    def take_screenshot(self) -> tuple[bool, str]:
        SHOTS_DIR.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        out_file = SHOTS_DIR / f"aether_{ts}.png"

        if shutil.which("spectacle"):
            try:
                res = subprocess.run(
                    ["spectacle", "-b", "-n", "-f", "-o", str(out_file)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    text=True,
                    timeout=5.0,
                )
                if res.returncode == 0 and out_file.exists():
                    return True, f"Ekran görüntüsü kaydedildi: {out_file.name}"
            except Exception:
                pass

        if shutil.which("grim") and os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
            try:
                res = subprocess.run(["grim", str(out_file)], timeout=4.0)
                if res.returncode == 0 and out_file.exists():
                    return True, f"Ekran görüntüsü kaydedildi: {out_file.name}"
            except Exception:
                pass

        return False, "Ekran görüntüsü alınamadı (spectacle / grim bulunamadı)"

    def cleanup(self) -> None:
        self.stop_replay()
        if self.is_recording_running:
            self.stop_recording()
