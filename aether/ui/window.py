"""Main GTK4 ApplicationWindow for Aether — Universal Linux Gaming Control Center."""

from __future__ import annotations

import subprocess
from pathlib import Path

from gi.repository import Gdk, GLib, Gtk

from aether import APP_NAME, APP_VERSION
from aether.audio import AudioController
from aether.autoprofile import AutoProfileDaemon, DetectedGame
from aether.config import AetherConfig, load_config, save_config
from aether.deps import FEATURE_TITLES, get_all_core_missing, get_missing_deps
from aether.dnd import DndController
from aether.enchant import sync_live_enchant
from aether.gamevisual import GAMEVISUAL_MODES, apply_gamevisual
from aether.performance import PERFORMANCE_MODES, apply_performance_mode_async
from aether.recorder import RecorderService
from aether.sessions import SessionTracker
from aether.sysinfo import get_system_profile
from aether.telemetry import SystemMetrics, TelemetryCollector
from aether.theme import ThemeInfo, ThemeManager
from aether.tray import TrayService
from aether.ui.dep_modal import TranslucentModalOverlay
from aether.ui.monitor_bar import MonitorBar
from aether.ui.pages.dashboard import DashboardPage
from aether.ui.pages.dlss import DlssPage
from aether.ui.pages.enchant import EnchantPage
from aether.ui.pages.games import GamesPage
from aether.ui.pages.gamevisual_page import GameVisualPage
from aether.ui.pages.hud_page import HudPage
from aether.ui.pages.mc_shaders_page import McShadersPage
from aether.ui.pages.media_audio_page import MediaAudioPage
from aether.ui.pages.modes import ModesPage
from aether.ui.pages.sessions_page import SessionsPage
from aether.ui.pages.settings import SettingsPage
from aether.ui.pages.stealth_page import StealthPage

LAUNCH_SH = Path(__file__).resolve().parents[2] / "launch.sh"


class AetherWindow(Gtk.ApplicationWindow):
    def __init__(self, app: Gtk.Application) -> None:
        super().__init__(application=app, title=APP_NAME)
        self.add_css_class("aether-window")
        self.set_default_size(1240, 810)
        self.set_size_request(940, 660)

        self.config: AetherConfig = load_config()
        self.profile = get_system_profile()
        self._nav_buttons: dict[str, Gtk.Button] = {}
        self._dismissed_dep_tabs: set[str] = set()
        self._quitting = False
        self._auto_switched = False
        self._stealth_mode = "daily"

        # Theme Manager (live KDE Plasma / Hyprland sync)
        self.theme_manager = ThemeManager(on_change=self._on_theme_changed)

        # --- Flagship HeaderBar with live status pills + 1-click HUD launch ---
        header = Gtk.HeaderBar()
        header.add_css_class("aether-headerbar")
        header.set_show_title_buttons(True)

        title_lbl = Gtk.Label(
            label=f"{APP_NAME}  •  {self.profile.device_model} & {self.profile.distro_name}"
        )
        title_lbl.add_css_class("aether-muted")
        header.set_title_widget(title_lbl)

        self.hdr_mode_pill = Gtk.Label(label="Kip: Default")
        self.hdr_mode_pill.add_css_class("aether-header-pill")

        self.hdr_gv_pill = Gtk.Label(label="Ekran: Default")
        self.hdr_gv_pill.add_css_class("aether-header-pill")

        self.hdr_stealth_pill = Gtk.Label(label="Ağ: Günlük")
        self.hdr_stealth_pill.add_css_class("aether-header-pill")

        self.hdr_game_pill = Gtk.Label(label="")
        self.hdr_game_pill.add_css_class("aether-pill")
        self.hdr_game_pill.add_css_class("aether-pill-accent2")
        self.hdr_game_pill.set_visible(False)

        hud_quick_btn = Gtk.Button(label="◫ HUD Aç")
        hud_quick_btn.add_css_class("aether-action-btn")
        hud_quick_btn.set_cursor_from_name("pointer")
        hud_quick_btn.connect("clicked", lambda _b: self._toggle_hud())

        header.pack_start(self.hdr_mode_pill)
        header.pack_start(self.hdr_gv_pill)
        header.pack_start(self.hdr_stealth_pill)
        header.pack_end(hud_quick_btn)
        header.pack_end(self.hdr_game_pill)
        self.set_titlebar(header)

        # Ctrl+Q truly quits
        key_ctrl = Gtk.EventControllerKey()
        key_ctrl.connect("key-pressed", self._on_key_pressed)
        self.add_controller(key_ctrl)

        # Root horizontal split: Left Sidebar + Right Content
        root = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)

        # --- Left Sidebar ---
        sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        sidebar.add_css_class("aether-sidebar")
        sidebar.set_size_request(232, -1)

        brand_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        brand_box.set_margin_start(10)
        brand_box.set_margin_bottom(8)
        b_title = Gtk.Label(label=APP_NAME.upper(), xalign=0.0)
        b_title.add_css_class("aether-brand-title")
        self.theme_sub_lbl = Gtk.Label(label=f"v{APP_VERSION}", xalign=0.0)
        self.theme_sub_lbl.add_css_class("aether-brand-sub")
        brand_box.append(b_title)
        brand_box.append(self.theme_sub_lbl)
        sidebar.append(brand_box)

        self._add_nav_section(sidebar, "KONTROL MERKEZİ")
        self._add_nav_btn(sidebar, "dashboard", "◈  Genel Bakış")
        self._add_nav_btn(sidebar, "games", "◎  Oyunlar & Optimizasyon")

        self._add_nav_section(sidebar, "PERFORMANS & GÖRÜNTÜ")
        self._add_nav_btn(sidebar, "modes", "⚡  Performans Kipleri")
        self._add_nav_btn(sidebar, "gamevisual", "◉  Ekran & GameVisual")
        self._add_nav_btn(sidebar, "enchant", "✦  Enchant & FPS Motoru")
        self._add_nav_btn(sidebar, "mc_shaders", "❖  Minecraft Shaders")
        self._add_nav_btn(sidebar, "dlss", "▣  DLSS 4 & Modlar")

        self._add_nav_section(sidebar, "ARAYÜZ & MEDYA")
        self._add_nav_btn(sidebar, "media_audio", "🎙  Ses, Kayıt & Klip")
        self._add_nav_btn(sidebar, "sessions", "◔  Oturum Raporları")
        self._add_nav_btn(sidebar, "hud", "◫  Oyun İçi HUD")

        self._add_nav_section(sidebar, "GİZLİLİK & GÜVENLİK")
        self._add_nav_btn(sidebar, "stealth", "🛡  Gizlilik & Anonimlik")

        spacer = Gtk.Box()
        spacer.set_vexpand(True)
        sidebar.append(spacer)

        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        sep.set_margin_top(6)
        sep.set_margin_bottom(6)
        sidebar.append(sep)
        self._add_nav_btn(sidebar, "settings", "⚙  Ayarlar & İzinler")

        quit_btn = Gtk.Button()
        quit_btn.add_css_class("aether-nav-btn")
        quit_btn.set_cursor_from_name("pointer")
        quit_btn.set_child(Gtk.Label(label="⏻  Çıkış", xalign=0.0))
        quit_btn.connect("clicked", lambda _b: self.force_quit())
        sidebar.append(quit_btn)

        root.append(sidebar)

        # --- Right Main Content ---
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        content.set_hexpand(True)
        content.set_vexpand(True)
        content.set_margin_top(12)
        content.set_margin_bottom(10)
        content.set_margin_start(16)
        content.set_margin_end(16)

        self.monitor_bar = MonitorBar()
        content.append(self.monitor_bar)

        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(130)
        self.stack.set_vexpand(True)
        self.stack.set_hexpand(True)

        # Pro Services (Recorder, PipeWire Audio, KDE DND, Session Tracker)
        self.recorder = RecorderService()
        self.audio = AudioController()
        self.dnd = DndController()
        self.session_tracker = SessionTracker()

        # Pages
        self.dashboard_page = DashboardPage(
            config=self.config,
            on_select_mode=self._on_select_mode,
            on_toggle_enchant=self._on_toggle_enchant,
            on_toggle_mangohud=self._on_toggle_mangohud,
            on_hardware_changed=self._on_hardware_changed,
            on_config_changed=self._on_config_changed,
        )
        self.games_page = GamesPage(
            config=self.config,
            on_changed=self._on_config_changed,
            on_apply_global=self._on_apply_optimizer_payload,
        )
        self.modes_page = ModesPage(
            active_mode=self.config.active_mode,
            on_select_mode=self._on_select_mode,
        )
        self.gamevisual_page = GameVisualPage(
            config=self.config,
            on_changed=self._on_config_changed,
        )
        self.enchant_page = EnchantPage(
            config=self.config,
            on_changed=self._on_feature_config_changed,
        )
        self.mc_shaders_page = McShadersPage(
            config=self.config,
            on_changed=self._on_feature_config_changed,
        )
        self.dlss_page = DlssPage(
            config=self.config,
            on_changed=self._on_feature_config_changed,
        )
        self.media_audio_page = MediaAudioPage(
            config=self.config,
            recorder=self.recorder,
            audio=self.audio,
            on_changed=self._on_config_changed,
        )
        self.sessions_page = SessionsPage(tracker=self.session_tracker)
        self.hud_page = HudPage(
            config=self.config,
            on_changed=self._on_config_changed,
        )
        self.stealth_page = StealthPage(
            config=self.config,
            on_config_changed=self._on_config_changed,
            on_stealth_status_changed=self._on_stealth_status_changed,
        )
        self.settings_page = SettingsPage(
            config=self.config,
            theme_manager=self.theme_manager,
            on_config_changed=self._on_config_changed,
            on_open_sys_check=self._open_first_launch_manual,
        )

        self.stack.add_named(self.dashboard_page, "dashboard")
        self.stack.add_named(self.games_page, "games")
        self.stack.add_named(self.modes_page, "modes")
        self.stack.add_named(self.gamevisual_page, "gamevisual")
        self.stack.add_named(self.enchant_page, "enchant")
        self.stack.add_named(self.mc_shaders_page, "mc_shaders")
        self.stack.add_named(self.dlss_page, "dlss")
        self.stack.add_named(self.media_audio_page, "media_audio")
        self.stack.add_named(self.sessions_page, "sessions")
        self.stack.add_named(self.hud_page, "hud")
        self.stack.add_named(self.stealth_page, "stealth")
        self.stack.add_named(self.settings_page, "settings")

        content.append(self.stack)
        root.append(content)

        overlay = Gtk.Overlay()
        overlay.set_child(root)
        self.dep_modal = TranslucentModalOverlay()
        overlay.add_overlay(self.dep_modal)
        self.set_child(overlay)

        # Apply active built-in or desktop theme & start live file watcher
        self.theme_manager.apply_from_config(self.config)
        self.theme_manager.start_watching()
        self._sync_header_pills()
        self._switch_page("dashboard")

        if not self.config.first_run_done:
            GLib.idle_add(self._maybe_show_first_launch)

        # Start Telemetry, Auto-Game Daemon & KDE System Tray
        self.telemetry = TelemetryCollector(
            on_update=self._on_metrics,
            interval_ms=self.config.poll_interval_ms,
        )
        self.telemetry.start()

        self.auto_daemon = AutoProfileDaemon(on_game_state=self._on_auto_game_detected)
        self.auto_daemon.set_enabled(self.config.auto_profile_enabled)
        self.auto_daemon.start()

        self.tray = TrayService(
            on_toggle_window=self._toggle_window_visibility,
            on_toggle_hud=self._toggle_hud,
            on_quit=self.force_quit,
        )
        self.tray.start()

        self.connect("close-request", self._on_close)

    def _add_nav_section(self, sidebar: Gtk.Box, label: str) -> None:
        lbl = Gtk.Label(label=label, xalign=0.0)
        lbl.add_css_class("aether-nav-section")
        sidebar.append(lbl)

    def _add_nav_btn(self, sidebar: Gtk.Box, page_id: str, label: str) -> None:
        btn = Gtk.Button()
        btn.add_css_class("aether-nav-btn")
        btn.set_cursor_from_name("pointer")
        btn.set_child(Gtk.Label(label=label, xalign=0.0))
        btn.connect("clicked", lambda _b, pid=page_id: self._switch_page(pid))
        self._nav_buttons[page_id] = btn
        sidebar.append(btn)

    def _switch_page(self, page_id: str) -> None:
        self.stack.set_visible_child_name(page_id)
        for pid, btn in self._nav_buttons.items():
            btn.add_css_class("active") if pid == page_id else btn.remove_css_class("active")
        if page_id == "stealth" and hasattr(self, "stealth_page"):
            self.stealth_page.sync_ui()

        if (
            page_id in FEATURE_TITLES
            and page_id not in self._dismissed_dep_tabs
            and not self.dep_modal.get_visible()
        ):
            missing = get_missing_deps(page_id)
            if missing:
                def _dismiss(pid: str = page_id) -> None:
                    self._dismissed_dep_tabs.add(pid)

                self.dep_modal.show_feature_prompt(
                    FEATURE_TITLES[page_id],
                    missing,
                    on_dismiss=_dismiss,
                )

    def _maybe_show_first_launch(self) -> bool:
        self._open_first_launch_manual()
        return False

    def _open_first_launch_manual(self) -> None:
        prof = get_system_profile(refresh=True)
        missing = get_all_core_missing()

        def _done() -> None:
            if not self.config.first_run_done:
                self.config.first_run_done = True
                save_config(self.config)

        self.dep_modal.show_first_launch(prof, missing, on_finish=_done)

    def _sync_header_pills(self) -> None:
        mode = PERFORMANCE_MODES.get(self.config.active_mode, PERFORMANCE_MODES["default"])
        gv = GAMEVISUAL_MODES.get(self.config.gamevisual_mode, GAMEVISUAL_MODES["default"])
        self.hdr_mode_pill.set_text(f"Kip: {mode.title}")
        self.hdr_gv_pill.set_text(f"Ekran: {gv.title}")
        stealth_lbl = {
            "daily": "Ağ: Günlük",
            "shield": "🛡 Ağ: Kalkan (WG)",
            "ghost": "👻 Ağ: Hayalet (Tor)",
        }.get(self._stealth_mode, "Ağ: Günlük")
        self.hdr_stealth_pill.set_text(stealth_lbl)
        if hasattr(self, "tray"):
            self.tray.set_tooltip(f"Kip: {mode.title} • Ekran: {gv.title} • {stealth_lbl}")

    def _on_stealth_status_changed(self, status: dict) -> None:
        self._stealth_mode = str(status.get("mode", "daily"))
        self.hdr_stealth_pill.remove_css_class("aether-pill-accent2")
        self.hdr_stealth_pill.remove_css_class("aether-pill-warn")
        if self._stealth_mode == "shield":
            self.hdr_stealth_pill.add_css_class("aether-pill-accent2")
        elif self._stealth_mode == "ghost":
            self.hdr_stealth_pill.add_css_class("aether-pill-warn")
        self._sync_header_pills()

    def _toggle_hud(self) -> None:
        subprocess.Popen(
            [str(LAUNCH_SH), "--hud"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def _toggle_window_visibility(self) -> None:
        if self.get_visible():
            self.set_visible(False)
        else:
            self.set_visible(True)
            self.present()

    def _on_key_pressed(self, _ctrl, keyval, _keycode, state) -> bool:
        if (state & Gdk.ModifierType.CONTROL_MASK) and keyval in (Gdk.KEY_q, Gdk.KEY_Q):
            self.force_quit()
            return True
        return False

    def _on_theme_changed(self, info: ThemeInfo) -> None:
        self.theme_sub_lbl.set_text(f"Tema: {info.name}")
        if hasattr(self, "monitor_bar"):
            self.monitor_bar.apply_theme(info)
        if hasattr(self, "settings_page"):
            self.settings_page.on_theme_updated(info)

    def _on_metrics(self, metrics: SystemMetrics) -> None:
        self.monitor_bar.update(metrics)
        self.dashboard_page.update_metrics(metrics)
        self.session_tracker.record_sample(metrics)

    def _on_auto_game_detected(self, game: DetectedGame | None) -> None:
        if game is not None:
            self.hdr_game_pill.set_text(f"Oyun: {game.name}")
            self.hdr_game_pill.set_visible(True)
            self.dashboard_page.set_detected_game_label(game.name)
            target_mode = self.config.auto_gaming_mode if self.config.auto_profile_enabled else self.config.active_mode
            self.session_tracker.start_session(game.name, target_mode)
            if self.config.auto_dnd_enabled:
                self.dnd.enable(f"Aether Oyun: {game.name}")
            if self.config.auto_profile_enabled:
                self._auto_switched = True
                self._on_select_mode(self.config.auto_gaming_mode)
                if self.config.auto_gamevisual_enabled:
                    self.config.gamevisual_mode = game.recommended_gamevisual
                    apply_gamevisual(game.recommended_gamevisual, self.config.gamevisual_temp)
                    self.gamevisual_page.sync_ui()
                    self._sync_header_pills()
        else:
            self.hdr_game_pill.set_visible(False)
            self.dashboard_page.set_detected_game_label(None)
            rec = self.session_tracker.end_session()
            if rec is not None:
                self.sessions_page.refresh()
            self.dnd.disable()
            if self._auto_switched and self.config.auto_profile_enabled:
                self._auto_switched = False
                self._on_select_mode(self.config.auto_idle_mode)
                if self.config.auto_gamevisual_enabled:
                    self.config.gamevisual_mode = "default"
                    apply_gamevisual("default", 0)
                    self.gamevisual_page.sync_ui()
                    self._sync_header_pills()

    def _on_select_mode(self, mode_id: str) -> None:
        self.config.active_mode = mode_id
        save_config(self.config)
        self.dashboard_page.sync_state(mode_id, status_text="Uygulanıyor...")
        self.modes_page.sync_active(mode_id)
        self._sync_header_pills()

        def _done(_ok: bool, summary: str) -> None:
            self.dashboard_page.sync_state(mode_id, status_text=summary)
            self.telemetry.refresh_platform_now()

        apply_performance_mode_async(
            mode_id,
            scx_sched=self.config.scx_gaming_scheduler,
            on_done=_done,
        )

    def _on_apply_optimizer_payload(self, payload: dict) -> None:
        for key in (
            "enchant_enabled",
            "enchant_level",
            "enchant_preset",
            "anti_aliasing",
            "anisotropic_filtering",
            "tonemapping_enabled",
            "debanding_enabled",
            "dlss_version",
            "dlss_quality",
            "dlss_frame_gen",
            "reflex_mode",
            "resolution_scale",
            "fps_limit",
            "engine_light_profile",
        ):
            if key in payload:
                setattr(self.config, key, payload[key])

        self.enchant_page.sync_ui()
        self.dlss_page.sync_ui()
        sync_live_enchant(self.config)
        mode_id = payload.get("mode", self.config.active_mode)
        self._on_select_mode(mode_id)

    def _on_toggle_enchant(self, enabled: bool) -> None:
        self.config.enchant_enabled = enabled
        save_config(self.config)
        ok, msg = sync_live_enchant(self.config)
        self.dashboard_page.status_lbl.set_text(msg if ok else msg[:48])
        self.enchant_page.sync_ui()

    def _on_toggle_mangohud(self, enabled: bool) -> None:
        self.config.mangohud_enabled = enabled
        save_config(self.config)

    def _on_feature_config_changed(self) -> None:
        save_config(self.config)
        self.dashboard_page.enchant_switch.set_active(self.config.enchant_enabled)
        self.dashboard_page.sync_state(self.config.active_mode)

    def _on_hardware_changed(self, msg: str) -> None:
        self.dashboard_page.status_lbl.set_text(msg)
        self.telemetry.refresh_platform_now()

    def _on_config_changed(self) -> None:
        save_config(self.config)
        self.telemetry.set_interval_ms(self.config.poll_interval_ms)
        self.auto_daemon.set_enabled(self.config.auto_profile_enabled)
        self.dashboard_page.sync_state(self.config.active_mode)
        self._sync_header_pills()

    def force_quit(self) -> None:
        self._quitting = True
        self.telemetry.stop()
        self.auto_daemon.stop()
        self.session_tracker.end_session()
        self.dnd.disable()
        self.recorder.cleanup()
        self.audio.cleanup()
        self.tray.stop()
        app = self.get_application()
        self.destroy()
        if app is not None:
            app.quit()

    def _on_close(self, _win) -> bool:
        if not self._quitting and self.config.minimize_to_tray:
            self.set_visible(False)
            return True
        self.telemetry.stop()
        self.auto_daemon.stop()
        self.session_tracker.end_session()
        self.dnd.disable()
        self.recorder.cleanup()
        self.audio.cleanup()
        self.tray.stop()
        return False
