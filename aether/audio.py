"""PipeWire Audio Controller: Output/Mic Volume, WebRTC Fan-Noise Cancellation, and Game EQ Profiles."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from aether.config import CONFIG_DIR

AUDIO_STATE_FILE = CONFIG_DIR / "audio_state.json"

EQ_PROFILES: list[tuple[str, str, str]] = [
    ("flat", "Doğal / Düz", "Sıfır işlem — doğrudan ses çıkışı"),
    ("fps_footsteps", "FPS Ayak Sesi", "2–4 kHz ayak seslerini öne çıkarır, patlama basını dengeler"),
    ("cinema", "Sinema", "Derin alt bas ve net diyalog frekansları"),
    ("music", "Müzik", "Canlı bas & tiz dengeli V-eğrisi"),
]


class AudioController:
    """Manages PipeWire volume, WebRTC mic fan-noise cancellation, and filter-chain EQ."""

    def __init__(self) -> None:
        self._eq_proc: subprocess.Popen | None = None
        self._state = self._load_state()

    def _load_state(self) -> dict:
        if AUDIO_STATE_FILE.exists():
            try:
                return json.loads(AUDIO_STATE_FILE.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {}

    def _save_state(self) -> None:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        AUDIO_STATE_FILE.write_text(json.dumps(self._state), encoding="utf-8")

    @staticmethod
    def _parse_wpctl_vol(target: str) -> tuple[int, bool]:
        if not shutil.which("wpctl"):
            return 50, False
        try:
            out = subprocess.check_output(
                ["wpctl", "get-volume", target],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=1.5,
            ).strip()
            m = re.search(r"([0-9]+\.[0-9]+)", out)
            vol = int(round(float(m.group(1)) * 100)) if m else 50
            muted = "MUTED" in out.upper()
            return max(0, min(150, vol)), muted
        except Exception:
            return 50, False

    def get_state(self) -> dict:
        out_vol, out_muted = self._parse_wpctl_vol("@DEFAULT_AUDIO_SINK@")
        mic_vol, mic_muted = self._parse_wpctl_vol("@DEFAULT_AUDIO_SOURCE@")
        return {
            "out_vol": out_vol,
            "out_muted": out_muted,
            "mic_vol": mic_vol,
            "mic_muted": mic_muted,
        }

    def set_output_volume(self, pct: int) -> None:
        if shutil.which("wpctl"):
            val = max(0, min(100, int(pct))) / 100.0
            subprocess.run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{val:.2f}"], stderr=subprocess.DEVNULL)

    def toggle_output_mute(self) -> bool:
        if shutil.which("wpctl"):
            subprocess.run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"], stderr=subprocess.DEVNULL)
        return self.get_state()["out_muted"]

    def set_mic_volume(self, pct: int) -> None:
        if shutil.which("wpctl"):
            val = max(0, min(100, int(pct))) / 100.0
            subprocess.run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SOURCE@", f"{val:.2f}"], stderr=subprocess.DEVNULL)

    def toggle_mic_mute(self) -> bool:
        if shutil.which("wpctl"):
            subprocess.run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SOURCE@", "toggle"], stderr=subprocess.DEVNULL)
        return self.get_state()["mic_muted"]

    def set_mic_noise_cancel(self, enable: bool) -> tuple[bool, str]:
        """Toggle PipeWire Pulse WebRTC echo/fan-noise cancellation source."""
        if not shutil.which("pactl"):
            return False, "pactl bulunamadı"

        prev_mod = self._state.get("aec_module_id")
        if prev_mod is not None:
            subprocess.run(["pactl", "unload-module", str(prev_mod)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self._state.pop("aec_module_id", None)

        if not enable:
            prev_src = self._state.pop("prev_default_source", None)
            if prev_src:
                subprocess.run(["pactl", "set-default-source", prev_src], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self._save_state()
            return True, "Mikrofon gürültü engelleme kapatıldı"

        try:
            cur_src = subprocess.check_output(["pactl", "get-default-source"], stderr=subprocess.DEVNULL, text=True).strip()
            if cur_src and "aether_clean_mic" not in cur_src:
                self._state["prev_default_source"] = cur_src
        except Exception:
            pass

        res = subprocess.run(
            [
                "pactl",
                "load-module",
                "module-echo-cancel",
                "aec_method=webrtc",
                "source_name=aether_clean_mic",
                "source_properties=device.description=Aether_Temiz_Mikrofon",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=4.0,
        )
        if res.returncode == 0:
            mod_id = res.stdout.strip()
            self._state["aec_module_id"] = mod_id
            self._save_state()
            subprocess.run(["pactl", "set-default-source", "aether_clean_mic"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True, "Fan Gürültü Engelleme (WebRTC) aktif!"
        return False, (res.stderr or "Modül yüklenemedi").strip()[:60]

    def _stop_eq_proc(self) -> None:
        if self._eq_proc is not None:
            try:
                if self._eq_proc.poll() is None:
                    self._eq_proc.terminate()
                    self._eq_proc.wait(timeout=2.5)
            except Exception:
                try:
                    self._eq_proc.kill()
                except Exception:
                    pass
            self._eq_proc = None

    def set_eq_profile(self, profile_id: str) -> tuple[bool, str]:
        """Apply PipeWire filter-chain EQ profile via a clean managed pipewire child process."""
        self._stop_eq_proc()
        if profile_id == "flat":
            return True, "Ses Profili: Doğal / Düz"

        if not shutil.which("pipewire"):
            return False, "pipewire bulunamadı"

        bands = {
            "fps_footsteps": [(120.0, 1.0, -3.0), (2000.0, 1.4, 4.5), (4000.0, 1.4, 5.0)],
            "cinema": [(80.0, 0.9, 4.0), (3000.0, 1.1, 2.0), (10000.0, 1.0, 2.5)],
            "music": [(70.0, 0.9, 3.5), (1000.0, 1.0, 0.5), (8000.0, 1.0, 3.0)],
        }.get(profile_id)
        if not bands:
            return False, "Bilinmeyen EQ profili"

        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        conf_path = CONFIG_DIR / f"eq_{profile_id}.conf"
        conf_path.write_text(
            f"""# Aether Audio EQ — {profile_id}
context.properties = {{
    log.level = 0
}}
context.spa-libs = {{
    audio.convert.* = audioconvert/libspa-audioconvert
    support.*       = support/libspa-support
}}
context.modules = [
    {{ name = libpipewire-module-rt }}
    {{ name = libpipewire-module-protocol-native }}
    {{ name = libpipewire-module-client-node }}
    {{ name = libpipewire-module-adapter }}
    {{ name = libpipewire-module-filter-chain
        args = {{
            node.description = "Aether EQ ({profile_id})"
            media.name       = "Aether EQ ({profile_id})"
            filter.graph = {{
                nodes = [
                    {{
                        type   = builtin
                        name   = eq_band_1
                        label  = bq_peaking
                        control = {{ "Freq" = {bands[0][0]} "Q" = {bands[0][1]} "Gain" = {bands[0][2]} }}
                    }}
                    {{
                        type   = builtin
                        name   = eq_band_2
                        label  = bq_peaking
                        control = {{ "Freq" = {bands[1][0]} "Q" = {bands[1][1]} "Gain" = {bands[1][2]} }}
                    }}
                    {{
                        type   = builtin
                        name   = eq_band_3
                        label  = bq_peaking
                        control = {{ "Freq" = {bands[2][0]} "Q" = {bands[2][1]} "Gain" = {bands[2][2]} }}
                    }}
                ]
                links = [
                    {{ output = "eq_band_1:Out" input = "eq_band_2:In" }}
                    {{ output = "eq_band_2:Out" input = "eq_band_3:In" }}
                ]
            }}
            audio.channels = 2
            audio.position = [ FL FR ]
            capture.props = {{
                node.name      = "aether_eq_sink"
                media.class    = Audio/Sink
            }}
            playback.props = {{
                node.name      = "aether_eq_out"
                node.passive   = true
            }}
        }}
    }}
]
""",
            encoding="utf-8",
        )
        try:
            self._eq_proc = subprocess.Popen(
                ["pipewire", "-c", str(conf_path)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            label = next((lbl for pid, lbl, _ in EQ_PROFILES if pid == profile_id), profile_id)
            return True, f"Ses EQ aktif: {label}"
        except Exception as e:
            return False, f"EQ hatası: {e}"

    def cleanup(self) -> None:
        self._stop_eq_proc()
