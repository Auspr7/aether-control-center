#!/usr/bin/env python3
"""Aether — Universal Linux Gaming Performance & Control Center entrypoint.

Usage:
  aether.py                              Launch main GUI
  aether.py --hud                        Toggle Wayland Layer-Shell in-game HUD
  aether.py --quit                       Quit any running background Aether instance
  aether.py run [--game ID] -- <cmd...>  Launch a game with Mode, DLSS, Enchant & FPS Boosters
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys


def _run_game_wrapper(argv: list[str]) -> int:
    from aether.config import load_config
    from aether.dlss import build_dlss_env
    from aether.enchant import build_enchant_and_fps_env, build_gamescope_prefix
    from aether.performance import PERFORMANCE_MODES, set_asus_profile, set_scx_scheduler

    game_id = ""
    cmd: list[str] = []
    if "--" in argv:
        sep = argv.index("--")
        opts = argv[:sep]
        cmd = argv[sep + 1 :]
    else:
        opts = []
        cmd = argv

    for i, tok in enumerate(opts):
        if tok == "--game" and i + 1 < len(opts):
            game_id = opts[i + 1]

    if not cmd:
        print("Kullanım: aether.py run [--game ID] -- <komut>", file=sys.stderr)
        return 2

    cfg = load_config()
    prof = cfg.game_profiles.get(game_id, {})

    def _get(key: str, default):
        return prof.get(key, default)

    mode_id = _get("mode", cfg.active_mode)
    mode = PERFORMANCE_MODES.get(mode_id, PERFORMANCE_MODES["default"])

    # Apply hardware profile safely (never blocks on password if Polkit not yet installed)
    set_asus_profile(mode.asus_profile)
    set_scx_scheduler(mode.use_scx_gaming, cfg.scx_gaming_scheduler)

    env = os.environ.copy()
    env.pop("__EGL_VENDOR_LIBRARY_FILENAMES", None)
    env.update(mode.env_vars)
    env.update(
        build_dlss_env(
            dlss_version=_get("dlss_version", cfg.dlss_version),
            dlss_quality=_get("dlss_quality", cfg.dlss_quality),
            frame_gen=_get("dlss_frame_gen", cfg.dlss_frame_gen),
            optiscaler=cfg.optiscaler_enabled,
            dll_overrides=cfg.dll_overrides,
        )
    )
    env.update(
        build_enchant_and_fps_env(
            enchant_enabled=bool(_get("enchant_enabled", cfg.enchant_enabled)),
            enchant_level=int(_get("enchant_level", cfg.enchant_level)),
            sharpness=cfg.enchant_sharpness,
            vibrance=cfg.enchant_vibrance,
            preset=str(_get("enchant_preset", cfg.enchant_preset)),
            anti_aliasing=str(_get("anti_aliasing", cfg.anti_aliasing)),
            anisotropic=str(_get("anisotropic_filtering", cfg.anisotropic_filtering)),
            tonemapping=bool(_get("tonemapping_enabled", cfg.tonemapping_enabled)),
            debanding=bool(_get("debanding_enabled", cfg.debanding_enabled)),
            reflex_mode=str(_get("reflex_mode", cfg.reflex_mode)),
            fps_limit=int(_get("fps_limit", cfg.fps_limit)),
            shader_cache_boost=cfg.shader_cache_boost,
            engine_light=bool(_get("engine_light_profile", cfg.engine_light_profile)),
        )
    )
    if cfg.mangohud_enabled:
        env["MANGOHUD"] = "1"

    final_cmd: list[str] = []
    if mode.use_gamemode and shutil.which("gamemoderun"):
        final_cmd.append("gamemoderun")

    res_scale = int(_get("resolution_scale", cfg.resolution_scale))
    gs = build_gamescope_prefix(res_scale)
    if gs and shutil.which("gamescope"):
        final_cmd.extend(gs)
    elif mode.id == "low_fps" and shutil.which("gamescope"):
        final_cmd.extend(["gamescope", "-w", "1280", "-h", "720", "-W", "1920", "-H", "1200", "-F", "fsr", "-f", "--"])

    final_cmd.extend(cmd)
    return subprocess.call(final_cmd, env=env)


def _run_hud() -> int:
    import gi

    gi.require_version("Gdk", "4.0")
    gi.require_version("Gtk", "4.0")
    gi.require_version("Gtk4LayerShell", "1.0")
    from gi.repository import Gtk

    from aether import APP_ID
    from aether.ui.hud import HudOverlayWindow

    class AetherHudApp(Gtk.Application):
        def __init__(self) -> None:
            super().__init__(application_id=f"{APP_ID}.HUD")

        def do_activate(self) -> None:
            win = self.props.active_window
            if win:
                win.close()
                return
            win = HudOverlayWindow(self)
            win.present()

    return AetherHudApp().run([])


def _run_crosshair() -> int:
    import gi

    gi.require_version("Gdk", "4.0")
    gi.require_version("Gtk", "4.0")
    gi.require_version("Gtk4LayerShell", "1.0")
    from gi.repository import Gtk

    from aether import APP_ID
    from aether.ui.crosshair import CrosshairOverlayWindow

    class AetherCrosshairApp(Gtk.Application):
        def __init__(self) -> None:
            super().__init__(application_id=f"{APP_ID}.Crosshair")

        def do_activate(self) -> None:
            win = self.props.active_window
            if win:
                win.close()
                return
            win = CrosshairOverlayWindow(self)
            win.present()

    return AetherCrosshairApp().run([])


def _quit_running() -> int:
    import signal

    my_pid = os.getpid()
    killed = 0
    try:
        out = subprocess.check_output(["pgrep", "-f", "aether\\.py"], text=True, stderr=subprocess.DEVNULL)
        for line in out.splitlines():
            try:
                pid = int(line.strip())
                if pid != my_pid:
                    os.kill(pid, signal.SIGTERM)
                    killed += 1
            except Exception:
                pass
    except Exception:
        pass
    print(f"Aether arka plan süreci kapatıldı ({killed} işlem)." if killed else "Çalışan Aether süreci bulunamadı.")
    return 0


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "run":
        return _run_game_wrapper(sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == "--hud":
        return _run_hud()
    if len(sys.argv) > 1 and sys.argv[1] == "--crosshair":
        return _run_crosshair()
    if len(sys.argv) > 1 and sys.argv[1] == "--quit":
        return _quit_running()

    import gi

    gi.require_version("Gdk", "4.0")
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gtk

    from aether import APP_ID
    from aether.ui.window import AetherWindow

    class AetherApplication(Gtk.Application):
        def __init__(self) -> None:
            super().__init__(application_id=APP_ID)

        def do_activate(self) -> None:
            windows = self.get_windows()
            win = windows[0] if windows else AetherWindow(self)
            win.set_visible(True)
            win.present()

    return AetherApplication().run(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
