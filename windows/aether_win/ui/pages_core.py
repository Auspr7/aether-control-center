"""Core UI Pages for Aether Windows: Dashboard, Games & Optimizer, Modes, and GameVisual."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from aether_win.config import AetherConfig
from aether_win.games import GameEntry, launch_game, scan_all_games
from aether_win.gamevisual import GAMEVISUAL_MODES, GAMEVISUAL_ORDER, apply_gamevisual, set_display_brightness, set_refresh_rate
from aether_win.optimizer import GAME_GENRES, SLIDER_LABELS, generate_optimization_plan
from aether_win.performance import MODE_ORDER, PERFORMANCE_MODES, set_windows_gamemode, set_windows_power_plan
from aether_win.sysinfo import get_system_profile
from aether_win.telemetry import SystemMetrics


def _make_scroll_page() -> tuple[QScrollArea, QVBoxLayout]:
    area = QScrollArea()
    area.setWidgetResizable(True)
    inner = QWidget()
    lay = QVBoxLayout(inner)
    lay.setContentsMargins(2, 2, 8, 12)
    lay.setSpacing(12)
    area.setWidget(inner)
    return area, lay


def _set_selected(btn: QPushButton, active: bool) -> None:
    btn.setProperty("selected", active)
    btn.style().unpolish(btn)
    btn.style().polish(btn)


class DashboardPage(QScrollArea):
    def __init__(self, config: AetherConfig, on_select_mode, on_toggle_enchant, on_config_changed) -> None:
        super().__init__()
        self.setWidgetResizable(True)
        self._config = config
        self._on_select_mode = on_select_mode
        self._on_toggle_enchant = on_toggle_enchant
        self._on_config_changed = on_config_changed
        self._mode_btns: dict[str, QPushButton] = {}
        self._pwr_btns: dict[str, QPushButton] = {}

        prof = get_system_profile()
        self._prof = prof

        inner = QWidget()
        root = QVBoxLayout(inner)
        root.setContentsMargins(2, 2, 8, 12)
        root.setSpacing(12)

        # --- Section 1: 7 Performance Modes ---
        m_card = QFrame()
        m_card.setObjectName("Card")
        ml = QVBoxLayout(m_card)
        ml.setContentsMargins(14, 14, 14, 14)
        ml.setSpacing(10)

        m_hdr = QHBoxLayout()
        m_t = QLabel("Performans Kipleri")
        m_t.setObjectName("SectionTitle")
        self.status_lbl = QLabel("Hazır")
        self.status_lbl.setObjectName("Pill")
        m_hdr.addWidget(m_t)
        m_hdr.addStretch()
        m_hdr.addWidget(self.status_lbl)
        ml.addLayout(m_hdr)

        m_grid = QGridLayout()
        m_grid.setSpacing(8)
        for idx, mid in enumerate(MODE_ORDER):
            m = PERFORMANCE_MODES[mid]
            b = QPushButton(f"{m.title}\n{m.badge}")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _c=False, k=mid: self._on_select_mode(k))
            self._mode_btns[mid] = b
            m_grid.addWidget(b, idx // 4, idx % 4)
        ml.addLayout(m_grid)
        root.addWidget(m_card)

        # --- Section 2: 2-Column Hardware & Scenario Controls ---
        cols = QHBoxLayout()
        cols.setSpacing(12)

        # Left Card: Windows Power Plan & Hardware Summary
        left = QFrame()
        left.setObjectName("Card")
        ll = QVBoxLayout(left)
        ll.setContentsMargins(14, 14, 14, 14)
        ll.setSpacing(10)

        lt = QLabel("Windows Güç & Sistem Merkezi")
        lt.setObjectName("SectionTitle")
        ll.addWidget(lt)

        pwr_row = QHBoxLayout()
        for pid, plbl in (("power-saver", "Güç Tasarrufu"), ("balanced", "Dengeli"), ("high", "Yüksek Perf."), ("ultimate", "Nihai Perf.")):
            b = QPushButton(plbl)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _c=False, k=pid: self._set_power_plan(k))
            self._pwr_btns[pid] = b
            pwr_row.addWidget(b)
        ll.addLayout(pwr_row)

        hw = QFrame()
        hw.setObjectName("SubtleCard")
        hl = QVBoxLayout(hw)
        hl.setContentsMargins(12, 10, 12, 10)
        hl.setSpacing(5)
        vram_s = f"{prof.gpu_vram_gb} GB VRAM" if prof.gpu_vram_gb > 0 else "Paylaşımlı"
        for k, v in (
            ("Cihaz & İşletim Sistemi", f"{prof.device_model} ({prof.os_name})"),
            ("İşlemci", f"{prof.cpu_name} • {prof.cpu_cores} Çekirdek"),
            ("Ekran Kartı", f"{prof.gpu_name} ({vram_s})"),
            ("Ekran Paneli", f"{prof.native_res} @ {prof.max_hz} Hz"),
        ):
            r = QHBoxLayout()
            kl = QLabel(k)
            kl.setObjectName("MutedLabel")
            kl.setFixedWidth(135)
            vl = QLabel(v)
            vl.setStyleSheet("font-weight: 700;")
            r.addWidget(kl)
            r.addWidget(vl, 1)
            hl.addLayout(r)
        ll.addWidget(hw)
        ll.addStretch()
        cols.addWidget(left, 1)

        # Right Card: Auto-Game Scenario Profiles, Windows Game Mode & Refresh Rate
        right = QFrame()
        right.setObjectName("Card")
        rl = QVBoxLayout(right)
        rl.setContentsMargins(14, 14, 14, 14)
        rl.setSpacing(10)

        rt = QLabel("Otomatik Oyun Senaryosu & Hızlı Kontroller")
        rt.setObjectName("SectionTitle")
        rl.addWidget(rt)

        self.auto_pill = QLabel("Oyun Bekleniyor (Masaüstü)")
        self.auto_pill.setObjectName("Pill")
        rl.addWidget(self.auto_pill)

        self.auto_chk = QCheckBox("Otomatik Oyun Algılama (Oyun açılınca Performans kipine geç)")
        self.auto_chk.setChecked(config.auto_profile_enabled)
        self.auto_chk.toggled.connect(self._on_auto_toggled)
        rl.addWidget(self.auto_chk)

        self.gm_chk = QCheckBox("Windows Oyun Modu (Game Mode) Aktif")
        self.gm_chk.setChecked(config.gamemode_enabled)
        self.gm_chk.toggled.connect(self._on_gm_toggled)
        rl.addWidget(self.gm_chk)

        self.ench_chk = QCheckBox("Aether Enchant (ReShade / Minecraft Görsel İyileştirme)")
        self.ench_chk.setChecked(config.enchant_enabled)
        self.ench_chk.toggled.connect(lambda st: self._on_toggle_enchant(st))
        rl.addWidget(self.ench_chk)

        if prof.max_hz != prof.low_hz:
            hz_row = QHBoxLayout()
            b_hi = QPushButton(f"{prof.max_hz} Hz Oyun")
            b_hi.clicked.connect(lambda: self._set_hz(prof.max_hz))
            b_lo = QPushButton(f"{prof.low_hz} Hz Tasarruf")
            b_lo.clicked.connect(lambda: self._set_hz(prof.low_hz))
            hz_row.addWidget(b_hi)
            hz_row.addWidget(b_lo)
            rl.addLayout(hz_row)

        rl.addStretch()
        cols.addWidget(right, 1)
        root.addLayout(cols)
        root.addStretch()
        self.setWidget(inner)
        self.sync_state(config.active_mode)

    def _set_power_plan(self, key: str) -> None:
        _ok, msg = set_windows_power_plan(key)
        self.status_lbl.setText(msg)

    def _set_hz(self, hz: int) -> None:
        _ok, msg = set_refresh_rate(hz)
        self.status_lbl.setText(msg)

    def _on_auto_toggled(self, checked: bool) -> None:
        self._config.auto_profile_enabled = checked
        self._on_config_changed()

    def _on_gm_toggled(self, checked: bool) -> None:
        self._config.gamemode_enabled = checked
        set_windows_gamemode(checked)
        self._on_config_changed()

    def set_detected_game_label(self, game_name: str | None) -> None:
        if game_name:
            self.auto_pill.setText(f"Oyun Algılandı: {game_name} (Otomatik Aktif)")
            self.auto_pill.setObjectName("PillAccent2")
        else:
            self.auto_pill.setText("Oyun Bekleniyor (Masaüstü)")
            self.auto_pill.setObjectName("Pill")
        self.auto_pill.style().unpolish(self.auto_pill)
        self.auto_pill.style().polish(self.auto_pill)

    def sync_state(self, active_mode: str, status_text: str | None = None) -> None:
        for mid, b in self._mode_btns.items():
            _set_selected(b, mid == active_mode)
        if status_text:
            self.status_lbl.setText(status_text)
        else:
            self.status_lbl.setText(f"Aktif: {PERFORMANCE_MODES.get(active_mode, PERFORMANCE_MODES['default']).title}")

    def update_metrics(self, m: SystemMetrics) -> None:
        low = m.power_plan_name.lower()
        for k, b in self._pwr_btns.items():
            act = (
                (k == "power-saver" and ("saver" in low or "tasarruf" in low))
                or (k == "balanced" and ("balanced" in low or "dengeli" in low))
                or (k == "high" and ("high" in low or "yüksek" in low))
                or (k == "ultimate" and ("ultimate" in low or "nihai" in low))
            )
            _set_selected(b, act)


class GamesPage(QScrollArea):
    def __init__(self, config: AetherConfig, on_apply_global) -> None:
        super().__init__()
        self.setWidgetResizable(True)
        self._config = config
        self._on_apply_global = on_apply_global
        self._games: list[GameEntry] = []
        self._selected: GameEntry | None = None
        self._genre = "aaa_cinematic"
        self._tier = 3
        self._game_btns: dict[str, QPushButton] = {}
        self._genre_btns: dict[str, QPushButton] = {}

        prof = get_system_profile()
        vram_s = f" ({prof.gpu_vram_gb}GB)" if prof.gpu_vram_gb > 0 else ""

        inner = QWidget()
        root = QVBoxLayout(inner)
        root.setContentsMargins(2, 2, 8, 12)
        root.setSpacing(12)

        top = QFrame()
        top.setObjectName("Card")
        tl = QVBoxLayout(top)
        tl.setContentsMargins(14, 14, 14, 14)
        hdr = QHBoxLayout()
        t = QLabel("Oyunlarım & Akıllı Optimizasyon")
        t.setObjectName("SectionTitle")
        ref_btn = QPushButton("Yeniden Tara")
        ref_btn.clicked.connect(self.refresh_games)
        hdr.addWidget(t)
        hdr.addStretch()
        hdr.addWidget(ref_btn)
        tl.addLayout(hdr)

        sub = QLabel(f"Bir oyun seç; {prof.gpu_name}{vram_s} + {prof.cpu_name} donanımına göre ayar önerisi oluştur.")
        sub.setObjectName("MutedLabel")
        sub.setWordWrap(True)
        tl.addWidget(sub)

        self.games_grid_widget = QWidget()
        self.games_grid = QGridLayout(self.games_grid_widget)
        self.games_grid.setContentsMargins(0, 0, 0, 0)
        self.games_grid.setSpacing(8)
        tl.addWidget(self.games_grid_widget)
        root.addWidget(top)

        studio = QFrame()
        studio.setObjectName("HeroCard")
        sl = QVBoxLayout(studio)
        sl.setContentsMargins(14, 14, 14, 14)
        sl.setSpacing(10)

        g_hdr = QHBoxLayout()
        self.sel_title = QLabel("Oyun Seçin")
        self.sel_title.setObjectName("SectionTitle")
        self.play_btn = QPushButton("Oyunu Başlat")
        self.play_btn.setObjectName("ActionBtn")
        self.play_btn.clicked.connect(self._launch_selected)
        g_hdr.addWidget(self.sel_title, 1)
        g_hdr.addWidget(self.play_btn)
        sl.addLayout(g_hdr)

        gen_row = QHBoxLayout()
        for g in GAME_GENRES:
            b = QPushButton(g.label)
            b.clicked.connect(lambda _c=False, gid=g.id: self._select_genre(gid))
            self._genre_btns[g.id] = b
            gen_row.addWidget(b)
        sl.addLayout(gen_row)

        s_box = QFrame()
        s_box.setObjectName("SubtleCard")
        sbl = QVBoxLayout(s_box)
        sbl.setContentsMargins(12, 10, 12, 10)
        s_top = QHBoxLayout()
        self.tier_pill = QLabel("Dengeli")
        self.tier_pill.setObjectName("Pill")
        self.fps_pill = QLabel("Tahmini FPS: —")
        self.fps_pill.setObjectName("Pill")
        self.lat_pill = QLabel("Gecikme: —")
        self.lat_pill.setObjectName("PillAccent2")
        s_top.addWidget(QLabel("Performans"))
        s_top.addStretch()
        s_top.addWidget(self.tier_pill)
        s_top.addWidget(self.fps_pill)
        s_top.addWidget(self.lat_pill)
        s_top.addStretch()
        s_top.addWidget(QLabel("Kalite"))
        sbl.addLayout(s_top)

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(1, 5)
        self.slider.setValue(3)
        self.slider.valueChanged.connect(self._on_tier_changed)
        sbl.addWidget(self.slider)

        ap_row = QHBoxLayout()
        self.summary_lbl = QLabel("")
        self.summary_lbl.setObjectName("MutedLabel")
        self.summary_lbl.setWordWrap(True)
        apply_btn = QPushButton("Öneriyi Tek Tıkla Uygula")
        apply_btn.setObjectName("ActionBtn")
        apply_btn.clicked.connect(self._apply_rec)
        ap_row.addWidget(self.summary_lbl, 1)
        ap_row.addWidget(apply_btn)
        sbl.addLayout(ap_row)
        sl.addWidget(s_box)

        self.rows_widget = QWidget()
        self.rows_lay = QVBoxLayout(self.rows_widget)
        self.rows_lay.setContentsMargins(0, 0, 0, 0)
        self.rows_lay.setSpacing(6)
        sl.addWidget(self.rows_widget)

        root.addWidget(studio)
        root.addStretch()
        self.setWidget(inner)
        self.refresh_games()

    def refresh_games(self) -> None:
        while self.games_grid.count():
            w = self.games_grid.takeAt(0).widget()
            if w:
                w.deleteLater()
        self._game_btns.clear()
        self._games = scan_all_games()
        for idx, g in enumerate(self._games[:16]):
            b = QPushButton(f"{g.name}\n[{g.platform.upper()}]")
            b.clicked.connect(lambda _c=False, ge=g: self._select_game(ge))
            self._game_btns[g.id] = b
            self.games_grid.addWidget(b, idx // 4, idx % 4)
        if self._games:
            self._select_game(self._games[0])

    def _select_game(self, g: GameEntry) -> None:
        self._selected = g
        for gid, b in self._game_btns.items():
            _set_selected(b, gid == g.id)
        self.sel_title.setText(g.name)
        self.play_btn.setEnabled(bool(g.launch_cmd))
        saved = self._config.game_profiles.get(g.id, {})
        self._genre = saved.get("genre", g.recommended_genre)
        self._tier = int(saved.get("quality_tier", 3))
        self.slider.setValue(self._tier)
        self._rebuild_plan()

    def _select_genre(self, gid: str) -> None:
        self._genre = gid
        self._rebuild_plan()

    def _on_tier_changed(self, v: int) -> None:
        self._tier = int(v)
        self._rebuild_plan()

    def _rebuild_plan(self) -> None:
        for gid, b in self._genre_btns.items():
            _set_selected(b, gid == self._genre)
        plan = generate_optimization_plan(self._genre, self._tier)
        self.tier_pill.setText(SLIDER_LABELS.get(self._tier, "Dengeli"))
        self.fps_pill.setText(f"Tahmini: {plan.estimated_fps}")
        self.lat_pill.setText(f"Gecikme: {plan.latency_note}")
        self.summary_lbl.setText(plan.summary)

        while self.rows_lay.count():
            w = self.rows_lay.takeAt(0).widget()
            if w:
                w.deleteLater()
        for name, val, reason in plan.rows:
            r = QFrame()
            r.setObjectName("SubtleCard")
            rl = QHBoxLayout(r)
            rl.setContentsMargins(10, 6, 10, 6)
            l1 = QLabel(name)
            l1.setStyleSheet("font-weight: 700;")
            l1.setFixedWidth(185)
            l2 = QLabel(val)
            l2.setObjectName("Pill")
            l2.setFixedWidth(200)
            l3 = QLabel(reason)
            l3.setObjectName("MutedLabel")
            rl.addWidget(l1)
            rl.addWidget(l2)
            rl.addWidget(l3, 1)
            self.rows_lay.addWidget(r)

    def _apply_rec(self) -> None:
        if not self._selected:
            return
        plan = generate_optimization_plan(self._genre, self._tier)
        self._config.game_profiles[self._selected.id] = dict(plan.apply_payload)
        self._on_apply_global(plan.apply_payload)

    def _launch_selected(self) -> None:
        if self._selected:
            _ok, msg = launch_game(self._selected)
            self.summary_lbl.setText(msg)


class ModesPage(QScrollArea):
    def __init__(self, active_mode: str, on_select_mode) -> None:
        super().__init__()
        self.setWidgetResizable(True)
        self._on_select = on_select_mode
        self._btns: dict[str, QPushButton] = {}

        inner = QWidget()
        root = QVBoxLayout(inner)
        root.setContentsMargins(2, 2, 8, 12)
        root.setSpacing(10)

        t = QLabel("Performans Kipleri — Windows Teknik Detaylar")
        t.setObjectName("SectionTitle")
        root.addWidget(t)

        for mid in MODE_ORDER:
            m = PERFORMANCE_MODES[mid]
            c = QFrame()
            c.setObjectName("Card")
            cl = QVBoxLayout(c)
            cl.setContentsMargins(14, 12, 14, 12)
            top = QHBoxLayout()
            tl = QLabel(f"{m.title}  —  {m.badge}")
            tl.setStyleSheet("font-weight: 700; font-size: 14px;")
            b = QPushButton("Uygula")
            b.clicked.connect(lambda _c=False, k=mid: self._on_select(k))
            self._btns[mid] = b
            top.addWidget(tl, 1)
            top.addWidget(b)
            cl.addLayout(top)
            d = QLabel(f"{m.short_desc}\nPlan: {m.power_plan} • Oyun Modu: {'Açık' if m.use_gamemode else 'Kapalı'} • Etki: {m.fps_impact}")
            d.setObjectName("MutedLabel")
            d.setWordWrap(True)
            cl.addWidget(d)
            root.addWidget(c)

        root.addStretch()
        self.setWidget(inner)
        self.sync_active(active_mode)

    def sync_active(self, mode_id: str) -> None:
        for mid, b in self._btns.items():
            _set_selected(b, mid == mode_id)
            b.setText("Aktif ✓" if mid == mode_id else "Uygula")


class GameVisualPage(QScrollArea):
    def __init__(self, config: AetherConfig, on_changed) -> None:
        super().__init__()
        self.setWidgetResizable(True)
        self._config = config
        self._on_changed = on_changed
        self._gv_btns: dict[str, QPushButton] = {}
        prof = get_system_profile()

        inner = QWidget()
        root = QVBoxLayout(inner)
        root.setContentsMargins(2, 2, 8, 12)
        root.setSpacing(12)

        gv_card = QFrame()
        gv_card.setObjectName("HeroCard")
        gl = QVBoxLayout(gv_card)
        gl.setContentsMargins(14, 14, 14, 14)
        gl.setSpacing(10)

        hdr = QHBoxLayout()
        t = QLabel("ASUS GameVisual (8 Resmi Ekran Görüntü Kipi — Canlı GammaRamp)")
        t.setObjectName("SectionTitle")
        self.status_lbl = QLabel("Hazır")
        self.status_lbl.setObjectName("Pill")
        hdr.addWidget(t, 1)
        hdr.addWidget(self.status_lbl)
        gl.addLayout(hdr)

        grid = QGridLayout()
        grid.setSpacing(8)
        for idx, gid in enumerate(GAMEVISUAL_ORDER):
            m = GAMEVISUAL_MODES[gid]
            b = QPushButton(f"{m.title}\n{m.badge}")
            b.setToolTip(m.desc)
            b.clicked.connect(lambda _c=False, k=gid: self._select_gv(k))
            self._gv_btns[gid] = b
            grid.addWidget(b, idx // 4, idx % 4)
        gl.addLayout(grid)
        root.addWidget(gv_card)

        cols = QHBoxLayout()
        cols.setSpacing(12)

        temp_c = QFrame()
        temp_c.setObjectName("Card")
        tcl = QVBoxLayout(temp_c)
        tcl.setContentsMargins(14, 14, 14, 14)
        self.temp_lbl = QLabel(f"Renk Sıcaklığı: {config.gamevisual_temp:+d}")
        self.temp_lbl.setObjectName("SectionTitle")
        self.temp_sl = QSlider(Qt.Orientation.Horizontal)
        self.temp_sl.setRange(-50, 50)
        self.temp_sl.setValue(config.gamevisual_temp)
        self.temp_sl.valueChanged.connect(self._on_temp_changed)
        rst = QPushButton("Doğala Sıfırla (0)")
        rst.clicked.connect(lambda: self.temp_sl.setValue(0))
        tcl.addWidget(self.temp_lbl)
        tcl.addWidget(self.temp_sl)
        tcl.addWidget(rst)
        cols.addWidget(temp_c, 1)

        pan_c = QFrame()
        pan_c.setObjectName("Card")
        pcl = QVBoxLayout(pan_c)
        pcl.setContentsMargins(14, 14, 14, 14)
        pcl.addWidget(QLabel(f"Panel & Tazeleme Hızı ({prof.native_res})"))
        hz_row = QHBoxLayout()
        choices = ((prof.max_hz, f"{prof.max_hz} Hz (Oyun)"), (prof.low_hz, f"{prof.low_hz} Hz (Tasarruf)")) if prof.max_hz != prof.low_hz else ((prof.max_hz, f"{prof.max_hz} Hz (Doğal)"),)
        for hz, txt in choices:
            b = QPushButton(txt)
            b.clicked.connect(lambda _c=False, v=hz: self.status_lbl.setText(set_refresh_rate(v)[1]))
            hz_row.addWidget(b)
        pcl.addLayout(hz_row)
        self.br_lbl = QLabel("Ekran Parlaklığı: %100")
        br_sl = QSlider(Qt.Orientation.Horizontal)
        br_sl.setRange(10, 100)
        br_sl.setValue(100)
        br_sl.valueChanged.connect(lambda v: (self.br_lbl.setText(f"Ekran Parlaklığı: %{v}"), set_display_brightness(v)))
        pcl.addWidget(self.br_lbl)
        pcl.addWidget(br_sl)
        cols.addWidget(pan_c, 1)

        root.addLayout(cols)
        root.addStretch()
        self.setWidget(inner)
        self.sync_ui()

    def _select_gv(self, gid: str) -> None:
        self._config.gamevisual_mode = gid
        self._on_changed()
        self.sync_ui()
        _ok, msg = apply_gamevisual(gid, self._config.gamevisual_temp)
        self.status_lbl.setText(msg)

    def _on_temp_changed(self, v: int) -> None:
        self._config.gamevisual_temp = int(v)
        self.temp_lbl.setText(f"Renk Sıcaklığı: {int(v):+d}")
        self._on_changed()
        _ok, msg = apply_gamevisual(self._config.gamevisual_mode, self._config.gamevisual_temp)
        self.status_lbl.setText(msg)

    def sync_ui(self) -> None:
        for gid, b in self._gv_btns.items():
            _set_selected(b, gid == self._config.gamevisual_mode)
