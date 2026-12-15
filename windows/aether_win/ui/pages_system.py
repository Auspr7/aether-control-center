"""System UI Pages for Aether Windows: Stealth Engine, Sessions, HUD & Crosshair, Settings & Themes."""

from __future__ import annotations

import datetime
import threading

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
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
from aether_win.enchant import clear_shader_caches, scan_shader_caches
from aether_win.performance import check_system_tools
from aether_win.sessions import clear_sessions, load_sessions
from aether_win.stealth import (
    STEALTH_MODES,
    STEALTH_ORDER,
    check_public_ip_async,
    delete_wg_profile,
    get_stealth_status,
    import_wg_profile,
    launch_isolated_browser_async,
    list_wg_profiles,
    switch_stealth_mode_async,
)
from aether_win.sysinfo import get_system_profile
from aether_win.theme import ACCENT_PRESETS, BUILTIN_THEME_ORDER, BUILTIN_THEMES, ThemeInfo
from aether_win.ui.crosshair import CROSSHAIR_COLORS, CROSSHAIR_STYLES


def _set_selected(btn: QPushButton, active: bool) -> None:
    btn.setProperty("selected", active)
    btn.style().unpolish(btn)
    btn.style().polish(btn)


class StealthPage(QScrollArea):
    _mode_done_sig = Signal(bool, str)
    _ip_done_sig = Signal(dict)
    _browser_done_sig = Signal(bool, str)

    def __init__(self, config: AetherConfig, on_changed) -> None:
        super().__init__()
        self.setWidgetResizable(True)
        self._config = config
        self._on_changed = on_changed
        self._mode_btns: dict[str, QPushButton] = {}
        self._mode_done_sig.connect(self._on_mode_done)
        self._ip_done_sig.connect(self._on_ip_done)
        self._browser_done_sig.connect(lambda _ok, m: self.status_lbl.setText(m))

        inner = QWidget()
        root = QVBoxLayout(inner)
        root.setContentsMargins(2, 2, 8, 12)
        root.setSpacing(12)

        top = QFrame()
        top.setObjectName("HeroCard")
        tl = QVBoxLayout(top)
        tl.setContentsMargins(14, 14, 14, 14)
        tl.setSpacing(10)

        hdr = QHBoxLayout()
        t = QLabel("Gizlilik & Anonimlik Merkezi (Windows Stealth Engine)")
        t.setObjectName("SectionTitle")
        self.mode_pill = QLabel("Günlük Mod")
        self.mode_pill.setObjectName("Pill")
        hdr.addWidget(t, 1)
        hdr.addWidget(self.mode_pill)
        tl.addLayout(hdr)

        m_row = QHBoxLayout()
        for mid in STEALTH_ORDER:
            sp = STEALTH_MODES[mid]
            b = QPushButton(f"{sp.title}\n{sp.badge}\n{sp.speed_rating}")
            b.setToolTip(sp.details)
            b.clicked.connect(lambda _c=False, k=mid: self._switch_mode(k))
            self._mode_btns[mid] = b
            m_row.addWidget(b)
        tl.addLayout(m_row)

        self.status_lbl = QLabel("Hazır")
        self.status_lbl.setObjectName("MutedLabel")
        self.status_lbl.setWordWrap(True)
        tl.addWidget(self.status_lbl)
        root.addWidget(top)

        # IP Check + Isolated Browser
        ip_c = QFrame()
        ip_c.setObjectName("Card")
        ipl = QVBoxLayout(ip_c)
        ipl.setContentsMargins(14, 14, 14, 14)
        ipl.setSpacing(8)
        ip_hdr = QHBoxLayout()
        self.ip_lbl = QLabel("Dış IP & Tor Kontrolü: Henüz test edilmedi")
        self.ip_lbl.setObjectName("MutedLabel")
        ip_btn = QPushButton("IP & Tor Test Et")
        ip_btn.clicked.connect(self._check_ip)
        br_btn = QPushButton("İzole Geçici Tarayıcı Başlat")
        br_btn.setObjectName("ActionBtn")
        br_btn.clicked.connect(lambda: launch_isolated_browser_async(self._config.stealth_browser, lambda ok, m: self._browser_done_sig.emit(ok, m)))
        ip_hdr.addWidget(self.ip_lbl, 1)
        ip_hdr.addWidget(ip_btn)
        ip_hdr.addWidget(br_btn)
        ipl.addLayout(ip_hdr)
        root.addWidget(ip_c)

        # WireGuard Profiles
        wg_c = QFrame()
        wg_c.setObjectName("Card")
        wgl = QVBoxLayout(wg_c)
        wgl.setContentsMargins(14, 14, 14, 14)
        wg_hdr = QHBoxLayout()
        wg_hdr.addWidget(QLabel("WireGuard VPN Profilleri (.conf)"), 1)
        imp_btn = QPushButton("WireGuard .conf Ekle")
        imp_btn.clicked.connect(self._import_wg)
        wg_hdr.addWidget(imp_btn)
        wgl.addLayout(wg_hdr)

        self.wg_list_widget = QWidget()
        self.wg_list_lay = QVBoxLayout(self.wg_list_widget)
        self.wg_list_lay.setContentsMargins(0, 0, 0, 0)
        wgl.addWidget(self.wg_list_widget)
        root.addWidget(wg_c)

        root.addStretch()
        self.setWidget(inner)
        self.refresh()

    def _switch_mode(self, mid: str) -> None:
        self.status_lbl.setText("Gizlilik modu değiştiriliyor...")
        switch_stealth_mode_async(
            mid,
            self._config.stealth_active_wg_profile,
            on_done=lambda ok, msg: self._mode_done_sig.emit(ok, msg),
        )
        self._config.stealth_mode = mid
        self._on_changed()

    def _on_mode_done(self, _ok: bool, msg: str) -> None:
        self.status_lbl.setText(msg)
        self.refresh()

    def _check_ip(self) -> None:
        self.ip_lbl.setText("Dış IP sorgulanıyor...")
        check_public_ip_async(lambda info: self._ip_done_sig.emit(info))

    def _on_ip_done(self, info: dict) -> None:
        self.ip_lbl.setText(f"IP: {info.get('ip', '?')}  •  Tor Çıkışı: {info.get('is_tor', '?')}")

    def _import_wg(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "WireGuard Profili Seç", "", "WireGuard (*.conf);;All (*)")
        if path:
            ok, msg = import_wg_profile(path)
            self.status_lbl.setText(msg)
            if ok:
                self.refresh()

    def refresh(self) -> None:
        st = get_stealth_status()
        self.mode_pill.setText(st.message)
        for mid, b in self._mode_btns.items():
            _set_selected(b, mid == st.active_mode)

        while self.wg_list_lay.count():
            w = self.wg_list_lay.takeAt(0).widget()
            if w:
                w.deleteLater()
        profs = list_wg_profiles()
        if not profs:
            lbl = QLabel("Henüz WireGuard .conf profili eklenmedi.")
            lbl.setObjectName("MutedLabel")
            self.wg_list_lay.addWidget(lbl)
        else:
            for p in profs:
                r = QFrame()
                r.setObjectName("SubtleCard")
                rl = QHBoxLayout(r)
                rl.setContentsMargins(10, 6, 10, 6)
                rl.addWidget(QLabel(f"{p['name']}  ({p['endpoint']})"), 1)
                sel_b = QPushButton("Seçili ✓" if p["name"] == self._config.stealth_active_wg_profile else "Seç")
                sel_b.clicked.connect(lambda _c=False, nm=p["name"]: (setattr(self._config, "stealth_active_wg_profile", nm), self._on_changed(), self.refresh()))
                del_b = QPushButton("Sil")
                del_b.clicked.connect(lambda _c=False, nm=p["name"]: (delete_wg_profile(nm), self.refresh()))
                rl.addWidget(sel_b)
                rl.addWidget(del_b)
                self.wg_list_lay.addWidget(r)


class SessionsPage(QScrollArea):
    def __init__(self) -> None:
        super().__init__()
        self.setWidgetResizable(True)
        inner = QWidget()
        root = QVBoxLayout(inner)
        root.setContentsMargins(2, 2, 8, 12)
        root.setSpacing(10)

        hdr = QHBoxLayout()
        t = QLabel("Oyun Oturumu & Termal Raporlar")
        t.setObjectName("SectionTitle")
        clr = QPushButton("Geçmişi Temizle")
        clr.clicked.connect(lambda: (clear_sessions(), self.refresh()))
        ref = QPushButton("Yenile")
        ref.clicked.connect(self.refresh)
        hdr.addWidget(t, 1)
        hdr.addWidget(ref)
        hdr.addWidget(clr)
        root.addLayout(hdr)

        self.list_widget = QWidget()
        self.list_lay = QVBoxLayout(self.list_widget)
        self.list_lay.setContentsMargins(0, 0, 0, 0)
        self.list_lay.setSpacing(8)
        root.addWidget(self.list_widget)
        root.addStretch()
        self.setWidget(inner)
        self.refresh()

    def refresh(self) -> None:
        while self.list_lay.count():
            w = self.list_lay.takeAt(0).widget()
            if w:
                w.deleteLater()
        recs = load_sessions()
        if not recs:
            lbl = QLabel("Henüz tamamlanmış oyun oturumu kaydı yok. Oyun açıp kapattığında burada özetlenir.")
            lbl.setObjectName("MutedLabel")
            self.list_lay.addWidget(lbl)
            return
        for r in recs:
            c = QFrame()
            c.setObjectName("Card")
            cl = QHBoxLayout(c)
            cl.setContentsMargins(12, 10, 12, 10)
            dt = datetime.datetime.fromtimestamp(r.started_at).strftime("%d.%m %H:%M")
            mins = max(1, r.duration_sec // 60)
            cl.addWidget(QLabel(f"{r.game_name} ({dt} • {mins} dk • {r.mode_id})"), 1)
            cl.addWidget(QLabel(f"CPU %{r.avg_cpu_pct} • GPU %{r.avg_gpu_pct} • Maks {r.max_gpu_temp}°C • RAM {r.max_ram_gb} GB"))
            self.list_lay.addWidget(c)


class HudPage(QScrollArea):
    def __init__(self, config: AetherConfig, on_changed, on_toggle_hud, on_toggle_crosshair) -> None:
        super().__init__()
        self.setWidgetResizable(True)
        self._config = config
        self._on_changed = on_changed
        self._style_btns: dict[str, QPushButton] = {}
        self._col_btns: dict[str, QPushButton] = {}

        inner = QWidget()
        root = QVBoxLayout(inner)
        root.setContentsMargins(2, 2, 8, 12)
        root.setSpacing(12)

        hc = QFrame()
        hc.setObjectName("HeroCard")
        hl = QVBoxLayout(hc)
        hl.setContentsMargins(14, 14, 14, 14)
        hl.addWidget(QLabel("Oyun İçi HUD Katmanı (Alt+Z Global Kısayol)"))
        open_hud = QPushButton("◫ Oyun İçi HUD Aç / Kapat (Alt+Z)")
        open_hud.setObjectName("ActionBtn")
        open_hud.clicked.connect(on_toggle_hud)
        hl.addWidget(open_hud)
        root.addWidget(hc)

        cc = QFrame()
        cc.setObjectName("Card")
        cl = QVBoxLayout(cc)
        cl.setContentsMargins(14, 14, 14, 14)
        cl.addWidget(QLabel("Oyun İçi Nişangah (Click-Through Crosshair)"))

        st_row = QHBoxLayout()
        for sid, sname in CROSSHAIR_STYLES:
            b = QPushButton(sname)
            b.clicked.connect(lambda _c=False, k=sid: self._set_ch("crosshair_style", k, on_toggle_crosshair, reload_only=True))
            self._style_btns[sid] = b
            st_row.addWidget(b)
        cl.addLayout(st_row)

        col_row = QHBoxLayout()
        for hx, cname in CROSSHAIR_COLORS:
            b = QPushButton(cname)
            b.clicked.connect(lambda _c=False, k=hx: self._set_ch("crosshair_color", k, on_toggle_crosshair, reload_only=True))
            self._col_btns[hx] = b
            col_row.addWidget(b)
        cl.addLayout(col_row)

        ch_btn = QPushButton("Nişangahı Aç / Kapat")
        ch_btn.setObjectName("ActionBtn")
        ch_btn.clicked.connect(on_toggle_crosshair)
        cl.addWidget(ch_btn)
        root.addWidget(cc)

        root.addStretch()
        self.setWidget(inner)
        self._sync()

    def _set_ch(self, attr: str, val: str, cb, reload_only: bool = False) -> None:
        setattr(self._config, attr, val)
        self._on_changed()
        self._sync()
        if reload_only and self._config.crosshair_enabled:
            cb(refresh_only=True)

    def _sync(self) -> None:
        for k, b in self._style_btns.items():
            _set_selected(b, k == self._config.crosshair_style)
        for k, b in self._col_btns.items():
            _set_selected(b, k == self._config.crosshair_color)


class SettingsPage(QScrollArea):
    _cache_sig = Signal(str)

    def __init__(self, config: AetherConfig, on_theme_changed, on_config_changed, on_open_sys_check=None) -> None:
        super().__init__()
        self.setWidgetResizable(True)
        self._config = config
        self._on_theme_changed = on_theme_changed
        self._on_config_changed = on_config_changed
        self._theme_btns: dict[str, QPushButton] = {}
        self._acc_btns: dict[str, QPushButton] = {}
        self._round_btns: dict[int, QPushButton] = {}
        self._pos_btns: dict[str, QPushButton] = {}
        self._cache_sig.connect(lambda txt: self.cache_lbl.setText(txt))

        prof = get_system_profile()
        inner = QWidget()
        root = QVBoxLayout(inner)
        root.setContentsMargins(2, 2, 8, 12)
        root.setSpacing(12)

        # --- Theme Studio ---
        tc = QFrame()
        tc.setObjectName("HeroCard")
        tl = QVBoxLayout(tc)
        tl.setContentsMargins(14, 14, 14, 14)
        tl.setSpacing(10)

        t_hdr = QHBoxLayout()
        t_lbl = QLabel("Görünüm & Tema Stüdyosu (8 Dahili Tema)")
        t_lbl.setObjectName("SectionTitle")
        self.theme_pill = QLabel("")
        self.theme_pill.setObjectName("Pill")
        t_hdr.addWidget(t_lbl, 1)
        t_hdr.addWidget(self.theme_pill)
        tl.addLayout(t_hdr)

        tg = QGridLayout()
        for idx, tid in enumerate(BUILTIN_THEME_ORDER):
            sp = BUILTIN_THEMES[tid]
            b = QPushButton(f"{sp['label']}\n{sp['desc'][:40]}")
            b.clicked.connect(lambda _c=False, k=tid: self._sel_theme(k))
            self._theme_btns[tid] = b
            tg.addWidget(b, idx // 4, idx % 4)
        tl.addLayout(tg)

        op_row = QHBoxLayout()
        self.op_lbl = QLabel(f"Saydamlık: %{int(config.ui_opacity * 100)}")
        self.op_sl = QSlider(Qt.Orientation.Horizontal)
        self.op_sl.setRange(55, 100)
        self.op_sl.setValue(int(config.ui_opacity * 100))
        self.op_sl.valueChanged.connect(self._on_opacity)
        op_row.addWidget(self.op_lbl)
        op_row.addWidget(self.op_sl, 1)
        tl.addLayout(op_row)

        acc_row = QHBoxLayout()
        for hx, nm in ACCENT_PRESETS:
            b = QPushButton(nm if not hx else "●")
            if hx:
                b.setStyleSheet(f"color: {hx}; font-size: 16px;")
            b.setToolTip(nm)
            b.clicked.connect(lambda _c=False, c=hx: self._sel_acc(c))
            self._acc_btns[hx] = b
            acc_row.addWidget(b)
        tl.addLayout(acc_row)

        st_row = QHBoxLayout()
        for rv, rtxt in ((4, "Keskin"), (8, "Modern"), (14, "Yumuşak")):
            b = QPushButton(rtxt)
            b.clicked.connect(lambda _c=False, v=rv: self._sel_round(v))
            self._round_btns[rv] = b
            st_row.addWidget(b)
        for pid, ptxt in (("top-center", "Üst Orta"), ("top-left", "Sol Üst"), ("top-right", "Sağ Üst"), ("bottom-center", "Alt Orta")):
            b = QPushButton(ptxt)
            b.clicked.connect(lambda _c=False, p=pid: self._sel_pos(p))
            self._pos_btns[pid] = b
            st_row.addWidget(b)
        tl.addLayout(st_row)
        root.addWidget(tc)

        # --- Tray & Background ---
        tr_c = QFrame()
        tr_c.setObjectName("Card")
        trl = QVBoxLayout(tr_c)
        trl.setContentsMargins(14, 12, 14, 12)
        self.tray_chk = QCheckBox("Pencere kapatıldığında sistem tepsisinde (sağ altta) arka planda çalış (Sağ tık > Tamamen Kapat ile çıkılır)")
        self.tray_chk.setChecked(config.minimize_to_tray)
        self.tray_chk.toggled.connect(lambda st: (setattr(self._config, "minimize_to_tray", st), self._on_config_changed()))
        trl.addWidget(self.tray_chk)
        root.addWidget(tr_c)

        # --- Shader Cache Cleaner ---
        cc = QFrame()
        cc.setObjectName("Card")
        ccl = QVBoxLayout(cc)
        ccl.setContentsMargins(14, 12, 14, 12)
        c_hdr = QHBoxLayout()
        c_hdr.addWidget(QLabel("Windows Shader Önbellek Temizleyici (DXCache / AMD / D3DSCache)"), 1)
        clean_btn = QPushButton("Önbellekleri Temizle")
        clean_btn.setObjectName("ActionBtn")
        clean_btn.clicked.connect(self._clean_caches)
        c_hdr.addWidget(clean_btn)
        ccl.addLayout(c_hdr)
        self.cache_lbl = QLabel("Taranıyor...")
        self.cache_lbl.setObjectName("MutedLabel")
        ccl.addWidget(self.cache_lbl)
        root.addWidget(cc)

        # --- System Tools Status ---
        sc = QFrame()
        sc.setObjectName("Card")
        scl = QVBoxLayout(sc)
        scl.setContentsMargins(14, 12, 14, 12)
        s_hdr = QHBoxLayout()
        s_hdr.addWidget(QLabel(f"{prof.os_name} Sistem Araçları Durumu"), 1)
        if on_open_sys_check:
            wiz_b = QPushButton("Sistem & Bağımlılık Kontrolünü Aç")
            wiz_b.setObjectName("ActionBtn")
            wiz_b.clicked.connect(on_open_sys_check)
            s_hdr.addWidget(wiz_b)
        scl.addLayout(s_hdr)
        for tn, td, ok in check_system_tools():
            r = QHBoxLayout()
            r.addWidget(QLabel(tn))
            dl = QLabel(td)
            dl.setObjectName("MutedLabel")
            r.addWidget(dl, 1)
            bg = QLabel("Kurulu" if ok else "Eksik")
            bg.setObjectName("Pill" if ok else "PillWarn")
            r.addWidget(bg)
            scl.addLayout(r)
        root.addWidget(sc)

        root.addStretch()
        self.setWidget(inner)
        self._sync()
        self._scan_caches_async()

    def _sel_theme(self, tid: str) -> None:
        self._config.ui_theme = tid
        self._config.ui_opacity = float(BUILTIN_THEMES[tid].get("default_alpha", 1.0))
        self.op_sl.setValue(int(self._config.ui_opacity * 100))
        self._on_theme_changed()
        self._sync()

    def _on_opacity(self, v: int) -> None:
        self._config.ui_opacity = round(v / 100.0, 2)
        self.op_lbl.setText(f"Saydamlık: %{v}")
        self._on_theme_changed()

    def _sel_acc(self, hx: str) -> None:
        self._config.ui_accent_override = hx
        self._on_theme_changed()
        self._sync()

    def _sel_round(self, rv: int) -> None:
        self._config.ui_rounding = rv
        self._on_theme_changed()
        self._sync()

    def _sel_pos(self, pos: str) -> None:
        self._config.hud_position = pos
        self._on_config_changed()
        self._sync()

    def _scan_caches_async(self) -> None:
        def _w() -> None:
            items = scan_shader_caches()
            txt = " • ".join(f"{it.name}: {it.size_mb:.1f} MB" for it in items) if items else "Önbellek klasörü bulunamadı."
            self._cache_sig.emit(txt)
        threading.Thread(target=_w, daemon=True).start()

    def _clean_caches(self) -> None:
        _ok, msg = clear_shader_caches()
        self.cache_lbl.setText(msg)

    def _sync(self) -> None:
        for k, b in self._theme_btns.items():
            _set_selected(b, k == self._config.ui_theme)
        for k, b in self._acc_btns.items():
            _set_selected(b, k == self._config.ui_accent_override)
        for k, b in self._round_btns.items():
            _set_selected(b, k == self._config.ui_rounding)
        for k, b in self._pos_btns.items():
            _set_selected(b, k == self._config.hud_position)

    def on_theme_updated(self, info: ThemeInfo) -> None:
        self.theme_pill.setText(info.label)
