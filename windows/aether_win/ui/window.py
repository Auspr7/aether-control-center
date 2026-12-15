"""Main PySide6 ApplicationWindow for Aether Windows 10/11 Control Center."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QPushButton,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from aether_win import APP_NAME, APP_VERSION
from aether_win.autoprofile import AutoProfileDaemon, DetectedGame
from aether_win.config import AetherConfig, load_config, save_config
from aether_win.deps import FEATURE_TITLES, get_all_core_missing, get_missing_deps
from aether_win.gamevisual import GAMEVISUAL_MODES, apply_gamevisual
from aether_win.hotkey import WindowsHotkeyManager
from aether_win.performance import PERFORMANCE_MODES, apply_performance_mode_async
from aether_win.sessions import SessionTracker
from aether_win.sysinfo import get_system_profile
from aether_win.telemetry import SystemMetrics, TelemetryCollector
from aether_win.theme import build_qss, resolve_theme
from aether_win.ui.crosshair import CrosshairOverlayWindow
from aether_win.ui.dep_modal import TranslucentModalOverlay
from aether_win.ui.hud import HudOverlayWindow
from aether_win.ui.monitor_bar import MonitorBar
from aether_win.ui.pages_core import DashboardPage, GamesPage, GameVisualPage, ModesPage
from aether_win.ui.pages_gaming import DlssPage, EnchantPage, McShadersPage, MediaAudioPage
from aether_win.ui.pages_system import HudPage, SessionsPage, SettingsPage, StealthPage


def _build_tray_icon(accent_hex: str) -> QIcon:
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor("#0d0f16"))
    p.setPen(QColor(accent_hex))
    p.drawRoundedRect(4, 4, 56, 56, 14, 14)
    p.setPen(QColor(accent_hex))
    f = p.font()
    f.setBold(True)
    f.setPixelSize(34)
    p.setFont(f)
    p.drawText(pix.rect(), Qt.AlignmentFlag.AlignCenter, "A")
    p.end()
    return QIcon(pix)


class AetherMainWindow(QMainWindow):
    _mode_done_sig = Signal(str, str)

    def __init__(self) -> None:
        super().__init__()
        self.config: AetherConfig = load_config()
        self.profile = get_system_profile()
        self._quitting = False
        self._auto_switched = False
        self._dismissed_dep_tabs: set[str] = set()
        self._nav_buttons: dict[str, QPushButton] = {}
        self._mode_done_sig.connect(self._on_mode_finished)

        self.setWindowTitle(f"{APP_NAME}  •  {self.profile.device_model} & {self.profile.os_name}")
        self.resize(1240, 820)
        self.setMinimumSize(940, 660)

        root = QWidget()
        root.setObjectName("AetherRoot")
        root_v = QVBoxLayout(root)
        root_v.setContentsMargins(0, 0, 0, 0)
        root_v.setSpacing(0)

        # Header Bar
        header = QFrame()
        header.setObjectName("HeaderBar")
        header.setFixedHeight(48)
        hl = QHBoxLayout(header)
        hl.setContentsMargins(14, 6, 14, 6)
        self.hdr_mode_pill = QLabel("Kip: Default")
        self.hdr_mode_pill.setObjectName("Pill")
        self.hdr_gv_pill = QLabel("Ekran: Default")
        self.hdr_gv_pill.setObjectName("Pill")
        title_lbl = QLabel(f"{APP_NAME}  •  {self.profile.device_model} & {self.profile.os_name}")
        title_lbl.setObjectName("MutedLabel")
        self.hdr_game_pill = QLabel("")
        self.hdr_game_pill.setObjectName("PillAccent2")
        self.hdr_game_pill.setVisible(False)
        hud_btn = QPushButton("◫ HUD Aç (Alt+Z)")
        hud_btn.setObjectName("ActionBtn")
        hud_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        hud_btn.clicked.connect(self.toggle_hud)
        hl.addWidget(self.hdr_mode_pill)
        hl.addWidget(self.hdr_gv_pill)
        hl.addStretch()
        hl.addWidget(title_lbl)
        hl.addStretch()
        hl.addWidget(self.hdr_game_pill)
        hl.addWidget(hud_btn)
        root_v.addWidget(header)

        # Split Sidebar + Content
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(234)
        sl = QVBoxLayout(sidebar)
        sl.setContentsMargins(10, 14, 10, 12)
        sl.setSpacing(3)

        b_title = QLabel(APP_NAME.upper())
        b_title.setObjectName("BrandTitle")
        self.theme_sub_lbl = QLabel(f"v{APP_VERSION} • Windows")
        self.theme_sub_lbl.setObjectName("MutedLabel")
        sl.addWidget(b_title)
        sl.addWidget(self.theme_sub_lbl)

        self._add_section(sl, "KONTROL MERKEZİ")
        self._add_nav(sl, "dashboard", "◈  Genel Bakış")
        self._add_nav(sl, "games", "◎  Oyunlar & Optimizasyon")

        self._add_section(sl, "PERFORMANS & GÖRÜNTÜ")
        self._add_nav(sl, "modes", "⚡  Performans Kipleri")
        self._add_nav(sl, "gamevisual", "◉  Ekran & GameVisual")
        self._add_nav(sl, "enchant", "✦  Enchant & FPS Motoru")
        self._add_nav(sl, "mc_shaders", "❖  Minecraft Shaders")
        self._add_nav(sl, "dlss", "▣  DLSS 4 & Modlar")

        self._add_section(sl, "ARAYÜZ, MEDYA & GİZLİLİK")
        self._add_nav(sl, "media_audio", "🎙  Ses, Kayıt & Klip")
        self._add_nav(sl, "stealth", "🛡  Gizlilik & Anonimlik")
        self._add_nav(sl, "sessions", "◔  Oturum Raporları")
        self._add_nav(sl, "hud", "◫  Oyun İçi HUD")

        sl.addStretch()
        self._add_nav(sl, "settings", "⚙  Ayarlar & Temalar")

        quit_btn = QPushButton("⏻  Çıkış")
        quit_btn.setObjectName("NavBtn")
        quit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        quit_btn.clicked.connect(self.force_quit)
        sl.addWidget(quit_btn)

        body.addWidget(sidebar)

        # Right Main Content
        content = QWidget()
        cl = QVBoxLayout(content)
        cl.setContentsMargins(16, 12, 16, 10)
        cl.setSpacing(12)

        self.monitor_bar = MonitorBar()
        cl.addWidget(self.monitor_bar)

        self.stack = QStackedWidget()
        self.session_tracker = SessionTracker()
        self.hud_win = HudOverlayWindow(on_open_main=self.show_and_raise, on_toggle_crosshair=self.toggle_crosshair)
        self.crosshair_win = CrosshairOverlayWindow()

        self.dashboard_page = DashboardPage(self.config, self._on_select_mode, self._on_toggle_enchant, self._on_config_changed)
        self.games_page = GamesPage(self.config, self._on_apply_optimizer_payload)
        self.modes_page = ModesPage(self.config.active_mode, self._on_select_mode)
        self.gamevisual_page = GameVisualPage(self.config, self._on_config_changed)
        self.enchant_page = EnchantPage(self.config, self._on_feature_changed)
        self.mc_shaders_page = McShadersPage(self.config, self._on_feature_changed)
        self.dlss_page = DlssPage(self.config, self._on_feature_changed)
        self.media_audio_page = MediaAudioPage(self.config, self._on_config_changed)
        self.stealth_page = StealthPage(self.config, self._on_config_changed)
        self.sessions_page = SessionsPage()
        self.hud_page = HudPage(self.config, self._on_config_changed, self.toggle_hud, self.toggle_crosshair)
        self.settings_page = SettingsPage(self.config, self.apply_theme_from_config, self._on_config_changed, self._open_first_launch_manual)

        self._page_map = {
            "dashboard": self.dashboard_page,
            "games": self.games_page,
            "modes": self.modes_page,
            "gamevisual": self.gamevisual_page,
            "enchant": self.enchant_page,
            "mc_shaders": self.mc_shaders_page,
            "dlss": self.dlss_page,
            "media_audio": self.media_audio_page,
            "stealth": self.stealth_page,
            "sessions": self.sessions_page,
            "hud": self.hud_page,
            "settings": self.settings_page,
        }
        for w in self._page_map.values():
            self.stack.addWidget(w)

        cl.addWidget(self.stack, 1)
        body.addWidget(content, 1)
        root_v.addLayout(body, 1)

        self.setCentralWidget(root)

        # Translucent Overlay covering entire window
        self.dep_modal = TranslucentModalOverlay(self)
        self.dep_modal.setGeometry(self.rect())

        # System Tray with Right-Click "Tamamen Kapat (Çıkış)" Menu
        self._tray = QSystemTrayIcon(self)
        self._tray.activated.connect(self._on_tray_activated)
        tray_menu = QMenu()
        act_show = QAction("Aether'ı Göster / Gizle", self)
        act_show.triggered.connect(self._toggle_visibility)
        act_hud = QAction("Oyun İçi HUD Aç (Alt+Z)", self)
        act_hud.triggered.connect(self.toggle_hud)
        act_quit = QAction("Tamamen Kapat (Çıkış)", self)
        act_quit.triggered.connect(self.force_quit)
        tray_menu.addAction(act_show)
        tray_menu.addAction(act_hud)
        tray_menu.addSeparator()
        tray_menu.addAction(act_quit)
        self._tray.setContextMenu(tray_menu)

        # Apply theme, select dashboard, start telemetry & AutoProfile & Global Alt+Z Hotkey
        self.apply_theme_from_config()
        self._tray.show()
        self._sync_header_pills()
        self._switch_page("dashboard")

        self.telemetry = TelemetryCollector(interval_ms=self.config.poll_interval_ms, parent=self)
        self.telemetry.updated.connect(self._on_metrics)
        self.telemetry.start()

        self.auto_daemon = AutoProfileDaemon(parent=self)
        self.auto_daemon.set_enabled(self.config.auto_profile_enabled)
        self.auto_daemon.game_state_changed.connect(self._on_auto_game)
        self.auto_daemon.start()

        self._hotkey = WindowsHotkeyManager(self.toggle_hud)
        self._hotkey.register_alt_z()

        if not self.config.first_run_done:
            QTimer.singleShot(120, self._open_first_launch_manual)

    def resizeEvent(self, ev) -> None:
        super().resizeEvent(ev)
        if hasattr(self, "dep_modal"):
            self.dep_modal.setGeometry(self.rect())

    def closeEvent(self, ev) -> None:
        if not self._quitting and self.config.minimize_to_tray:
            ev.ignore()
            self.hide()
            return
        self._cleanup_services()
        ev.accept()

    def _add_section(self, lay: QVBoxLayout, text: str) -> None:
        lbl = QLabel(text)
        lbl.setObjectName("NavSection")
        lay.addWidget(lbl)

    def _add_nav(self, lay: QVBoxLayout, pid: str, label: str) -> None:
        b = QPushButton(label)
        b.setObjectName("NavBtn")
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(lambda _c=False, k=pid: self._switch_page(k))
        self._nav_buttons[pid] = b
        lay.addWidget(b)

    def _switch_page(self, page_id: str) -> None:
        w = self._page_map.get(page_id)
        if w:
            self.stack.setCurrentWidget(w)
        for pid, b in self._nav_buttons.items():
            b.setProperty("active", pid == page_id)
            b.style().unpolish(b)
            b.style().polish(b)
        if page_id == "stealth":
            self.stealth_page.refresh()

        if page_id in FEATURE_TITLES and page_id not in self._dismissed_dep_tabs and not self.dep_modal.isVisible():
            missing = get_missing_deps(page_id)
            if missing:
                self.dep_modal.setGeometry(self.rect())
                self.dep_modal.show_feature_prompt(
                    FEATURE_TITLES[page_id],
                    missing,
                    on_dismiss=lambda pid=page_id: self._dismissed_dep_tabs.add(pid),
                )

    def _open_first_launch_manual(self) -> None:
        prof = get_system_profile(refresh=True)
        missing = get_all_core_missing()

        def _done() -> None:
            if not self.config.first_run_done:
                self.config.first_run_done = True
                save_config(self.config)

        self.dep_modal.setGeometry(self.rect())
        self.dep_modal.show_first_launch(prof, missing, on_finish=_done)

    def apply_theme_from_config(self) -> None:
        info = resolve_theme(self.config.ui_theme, self.config.ui_accent_override, self.config.ui_rounding)
        self.setStyleSheet(build_qss(info, compact=self.config.ui_compact))
        self.setWindowOpacity(max(0.55, min(1.0, float(self.config.ui_opacity))))
        self.theme_sub_lbl.setText(f"v{APP_VERSION} • {info.label}")
        self.monitor_bar.apply_theme(info)
        self.settings_page.on_theme_updated(info)
        self.hud_win.apply_theme()
        self._tray.setIcon(_build_tray_icon(info.colors["accent"]))
        save_config(self.config)

    def _sync_header_pills(self) -> None:
        mode = PERFORMANCE_MODES.get(self.config.active_mode, PERFORMANCE_MODES["default"])
        gv = GAMEVISUAL_MODES.get(self.config.gamevisual_mode, GAMEVISUAL_MODES["default"])
        self.hdr_mode_pill.setText(f"Kip: {mode.title}")
        self.hdr_gv_pill.setText(f"Ekran: {gv.title}")
        self._tray.setToolTip(f"Aether • {mode.title} • {gv.title}")

    def show_and_raise(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _toggle_visibility(self) -> None:
        if self.isVisible():
            self.hide()
        else:
            self.show_and_raise()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self._toggle_visibility()
        elif reason == QSystemTrayIcon.ActivationReason.MiddleClick:
            self.toggle_hud()

    def toggle_hud(self) -> None:
        if self.hud_win.isVisible():
            self.hud_win.hide()
        else:
            self.hud_win.show()
            self.hud_win.raise_()

    def toggle_crosshair(self, refresh_only: bool = False) -> None:
        if refresh_only:
            self.crosshair_win.reload_and_center()
            return
        if self.crosshair_win.isVisible():
            self.crosshair_win.hide()
            self.config.crosshair_enabled = False
        else:
            self.crosshair_win.reload_and_center()
            self.crosshair_win.show()
            self.config.crosshair_enabled = True
        save_config(self.config)

    def _on_metrics(self, m: SystemMetrics) -> None:
        self.monitor_bar.update_metrics(m)
        self.dashboard_page.update_metrics(m)
        self.session_tracker.record_sample(m)

    def _on_auto_game(self, game: DetectedGame | None) -> None:
        if game is not None:
            self.hdr_game_pill.setText(f"Oyun: {game.name}")
            self.hdr_game_pill.setVisible(True)
            self.dashboard_page.set_detected_game_label(game.name)
            self.session_tracker.start_session(game.name, self.config.auto_gaming_mode)
            if self.config.auto_profile_enabled:
                self._auto_switched = True
                self._on_select_mode(self.config.auto_gaming_mode)
                if self.config.auto_gamevisual_enabled:
                    self.config.gamevisual_mode = game.recommended_gamevisual
                    apply_gamevisual(game.recommended_gamevisual, self.config.gamevisual_temp)
                    self.gamevisual_page.sync_ui()
                    self._sync_header_pills()
        else:
            self.hdr_game_pill.setVisible(False)
            self.dashboard_page.set_detected_game_label(None)
            if self.session_tracker.end_session():
                self.sessions_page.refresh()
            if self._auto_switched and self.config.auto_profile_enabled:
                self._auto_switched = False
                self._on_select_mode(self.config.auto_idle_mode)

    def _on_select_mode(self, mode_id: str) -> None:
        self.config.active_mode = mode_id
        save_config(self.config)
        self.dashboard_page.sync_state(mode_id, "Uygulanıyor...")
        self.modes_page.sync_active(mode_id)
        self._sync_header_pills()
        apply_performance_mode_async(mode_id, on_done=lambda _ok, summary: self._mode_done_sig.emit(mode_id, summary))

    def _on_mode_finished(self, mode_id: str, summary: str) -> None:
        self.dashboard_page.sync_state(mode_id, summary)
        self.telemetry.refresh_platform_now()

    def _on_apply_optimizer_payload(self, payload: dict) -> None:
        for k in ("enchant_enabled", "enchant_level", "enchant_preset", "anti_aliasing", "anisotropic_filtering", "tonemapping_enabled", "debanding_enabled", "dlss_version", "dlss_quality", "dlss_frame_gen", "reflex_mode", "resolution_scale", "fps_limit", "engine_light_profile"):
            if k in payload:
                setattr(self.config, k, payload[k])
        self.enchant_page.sync_ui()
        self.dlss_page.sync_ui()
        self._on_select_mode(payload.get("mode", self.config.active_mode))

    def _on_toggle_enchant(self, enabled: bool) -> None:
        self.config.enchant_enabled = enabled
        save_config(self.config)
        self.enchant_page.sync_ui()

    def _on_feature_changed(self) -> None:
        save_config(self.config)
        self.dashboard_page.ench_chk.setChecked(self.config.enchant_enabled)
        self._sync_header_pills()

    def _on_config_changed(self) -> None:
        save_config(self.config)
        self.telemetry.set_interval_ms(self.config.poll_interval_ms)
        self.auto_daemon.set_enabled(self.config.auto_profile_enabled)
        self._sync_header_pills()

    def _cleanup_services(self) -> None:
        self.telemetry.stop()
        self.auto_daemon.stop()
        self.session_tracker.end_session()
        self._hotkey.unregister()
        self.hud_win.close()
        self.crosshair_win.close()
        self._tray.hide()

    def force_quit(self) -> None:
        self._quitting = True
        self._cleanup_services()
        self.close()
        app = QApplication.instance()
        if app is not None:
            app.quit()
