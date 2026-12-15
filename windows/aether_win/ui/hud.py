"""Frameless Always-On-Top 3-Tab Windows In-Game HUD Overlay (PySide6)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from aether_win import APP_NAME
from aether_win.config import load_config, save_config
from aether_win.enchant import ENCHANT_LEVELS, write_reshade_preset
from aether_win.gamevisual import GAMEVISUAL_MODES, GAMEVISUAL_ORDER, apply_gamevisual
from aether_win.media_audio import set_master_volume, take_screenshot, toggle_master_mute, trigger_windows_replay_clip
from aether_win.performance import MODE_ORDER, PERFORMANCE_MODES, apply_performance_mode_async
from aether_win.telemetry import SystemMetrics, TelemetryCollector
from aether_win.theme import build_qss, resolve_theme


class HudOverlayWindow(QWidget):
    _mode_done_sig = Signal(str)

    def __init__(self, on_open_main=None, on_toggle_crosshair=None) -> None:
        super().__init__()
        self._on_open_main = on_open_main
        self._on_toggle_crosshair = on_toggle_crosshair
        self.config = load_config()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setFixedWidth(580)
        self.setWindowTitle(f"{APP_NAME} HUD")

        self._tab_btns: dict[str, QPushButton] = {}
        self._mode_btns: dict[str, QPushButton] = {}
        self._ench_btns: dict[int, QPushButton] = {}
        self._gv_btns: dict[str, QPushButton] = {}
        self._mode_done_sig.connect(lambda txt: self.status_pill.setText(txt))

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        shell = QFrame()
        shell.setObjectName("HeroCard")
        lay = QVBoxLayout(shell)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(10)

        # Header
        hdr = QHBoxLayout()
        t_lbl = QLabel(f"{APP_NAME.upper()}  •  WINDOWS HUD")
        t_lbl.setObjectName("BrandTitle")
        self.status_pill = QLabel("Hazır")
        self.status_pill.setObjectName("Pill")
        close_btn = QPushButton("✕")
        close_btn.setFixedSize(28, 28)
        close_btn.clicked.connect(self.hide)
        hdr.addWidget(t_lbl)
        hdr.addStretch()
        hdr.addWidget(self.status_pill)
        hdr.addWidget(close_btn)
        lay.addLayout(hdr)

        # Top 3 Telemetry Cards
        t_row = QHBoxLayout()
        self.cpu_val, self.cpu_sub, c_box = self._mini_card("CPU")
        self.gpu_val, self.gpu_sub, g_box = self._mini_card("GPU")
        self.ram_val, self.ram_sub, r_box = self._mini_card("BELLEK")
        t_row.addWidget(c_box, 1)
        t_row.addWidget(g_box, 1)
        t_row.addWidget(r_box, 1)
        lay.addLayout(t_row)

        # Segmented Tabs
        tabs_row = QHBoxLayout()
        for tid, tname in (("perf", "⚡ Performans"), ("visual", "✦ Görsel & Ekran"), ("tools", "🛠 Hızlı Araçlar")):
            b = QPushButton(tname)
            b.clicked.connect(lambda _c=False, k=tid: self._switch_tab(k))
            self._tab_btns[tid] = b
            tabs_row.addWidget(b)
        lay.addLayout(tabs_row)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_perf_tab())
        self.stack.addWidget(self._build_visual_tab())
        self.stack.addWidget(self._build_tools_tab())
        lay.addWidget(self.stack)

        foot = QLabel("Esc / Alt+Z: Kapat • Ana Pencere: sağ alttaki Tepsi Simgesi")
        foot.setObjectName("MutedLabel")
        foot.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(foot)

        root.addWidget(shell)

        self.apply_theme()
        self._switch_tab("perf")
        self._sync_buttons()
        self._reposition()

        self.telemetry = TelemetryCollector(interval_ms=900, parent=self)
        self.telemetry.updated.connect(self._on_metrics)

    def showEvent(self, ev) -> None:
        self.config = load_config()
        self.apply_theme()
        self._sync_buttons()
        self._reposition()
        self.telemetry.start()
        super().showEvent(ev)

    def hideEvent(self, ev) -> None:
        self.telemetry.stop()
        super().hideEvent(ev)

    def keyPressEvent(self, ev) -> None:
        if ev.key() == Qt.Key.Key_Escape:
            self.hide()
            return
        super().keyPressEvent(ev)

    def apply_theme(self) -> None:
        info = resolve_theme(self.config.ui_theme, self.config.ui_accent_override, self.config.ui_rounding)
        self.setStyleSheet(build_qss(info, compact=True))
        self.setWindowOpacity(max(0.55, min(1.0, float(self.config.ui_opacity))))

    def _reposition(self) -> None:
        app = QApplication.instance()
        scr = app.primaryScreen() if app else None
        if not scr:
            return
        geo = scr.availableGeometry()
        self.adjustSize()
        pos = self.config.hud_position
        w, h = self.width(), self.height()
        x = geo.x() + (geo.width() - w) // 2
        y = geo.y() + 18
        if pos == "top-left":
            x = geo.x() + 18
        elif pos == "top-right":
            x = geo.x() + geo.width() - w - 18
        elif pos == "bottom-center":
            y = geo.y() + geo.height() - h - 18
        self.move(x, y)

    @staticmethod
    def _mini_card(title: str) -> tuple[QLabel, QLabel, QFrame]:
        box = QFrame()
        box.setObjectName("SubtleCard")
        l = QVBoxLayout(box)
        l.setContentsMargins(10, 8, 10, 8)
        l.setSpacing(2)
        t = QLabel(title)
        t.setObjectName("MetricTitle")
        v = QLabel("—%")
        v.setStyleSheet("font-size: 14px; font-weight: 800;")
        s = QLabel("—")
        s.setObjectName("MutedLabel")
        l.addWidget(t)
        l.addWidget(v)
        l.addWidget(s)
        return v, s, box

    def _build_perf_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        grid = QGridLayout()
        for idx, mid in enumerate(MODE_ORDER):
            m = PERFORMANCE_MODES[mid]
            b = QPushButton(m.title)
            b.clicked.connect(lambda _c=False, k=mid: self._select_mode(k))
            self._mode_btns[mid] = b
            grid.addWidget(b, idx // 4, idx % 4)
        lay.addLayout(grid)
        return w

    def _build_visual_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        e_row = QHBoxLayout()
        for lvl, lbl in ((0, "Kapalı"), (1, "I"), (2, "II"), (3, "III"), (4, "IV"), (5, "V")):
            b = QPushButton(lbl)
            b.clicked.connect(lambda _c=False, n=lvl: self._select_enchant(n))
            self._ench_btns[lvl] = b
            e_row.addWidget(b)
        lay.addLayout(e_row)

        gv_grid = QGridLayout()
        for idx, gid in enumerate(GAMEVISUAL_ORDER):
            b = QPushButton(GAMEVISUAL_MODES[gid].title)
            b.clicked.connect(lambda _c=False, k=gid: self._select_gv(k))
            self._gv_btns[gid] = b
            gv_grid.addWidget(b, idx // 4, idx % 4)
        lay.addLayout(gv_grid)
        return w

    def _build_tools_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        grid = QGridLayout()
        actions = [
            ("Ses Sustur / Aç", lambda: self.status_pill.setText(toggle_master_mute()[1])),
            ("Crosshair Aç/Kapa", lambda: self._on_toggle_crosshair() if self._on_toggle_crosshair else None),
            ("Ekran Görüntüsü", lambda: self.status_pill.setText(take_screenshot()[1])),
            ("Anlık Klip (GameBar)", lambda: self.status_pill.setText(trigger_windows_replay_clip()[1])),
            ("Ana Pencereyi Aç", lambda: self._on_open_main() if self._on_open_main else None),
            ("HUD Gizle", self.hide),
        ]
        for idx, (lbl, fn) in enumerate(actions):
            b = QPushButton(lbl)
            b.clicked.connect(lambda _c=False, f=fn: f())
            grid.addWidget(b, idx // 3, idx % 3)
        lay.addLayout(grid)

        v_row = QHBoxLayout()
        vl = QLabel("Ses Düzeyi:")
        vl.setObjectName("MutedLabel")
        sl = QSlider(Qt.Orientation.Horizontal)
        sl.setRange(0, 100)
        sl.setValue(80)
        sl.sliderReleased.connect(lambda: set_master_volume(sl.value()))
        v_row.addWidget(vl)
        v_row.addWidget(sl, 1)
        lay.addLayout(v_row)
        return w

    def _switch_tab(self, tid: str) -> None:
        idx = {"perf": 0, "visual": 1, "tools": 2}.get(tid, 0)
        self.stack.setCurrentIndex(idx)
        for k, b in self._tab_btns.items():
            b.setProperty("selected", k == tid)
            b.style().unpolish(b)
            b.style().polish(b)

    def _sync_buttons(self) -> None:
        for k, b in self._mode_btns.items():
            b.setProperty("selected", k == self.config.active_mode)
            b.style().unpolish(b)
            b.style().polish(b)
        cur_e = self.config.enchant_level if self.config.enchant_enabled else 0
        for lvl, b in self._ench_btns.items():
            b.setProperty("selected", lvl == cur_e)
            b.style().unpolish(b)
            b.style().polish(b)
        for gid, b in self._gv_btns.items():
            b.setProperty("selected", gid == self.config.gamevisual_mode)
            b.style().unpolish(b)
            b.style().polish(b)

    def _on_metrics(self, m: SystemMetrics) -> None:
        self.cpu_val.setText(f"{m.cpu_percent:.0f}%")
        self.cpu_sub.setText(f"{m.cpu_freq_ghz:.2f} GHz")
        gt = f" • {m.gpu_temp_c:.0f}°C" if m.gpu_temp_c is not None else ""
        pw = f"{m.gpu_power_w:.0f}W" if m.gpu_power_w is not None else "—"
        self.gpu_val.setText(f"{m.gpu_percent:.0f}%{gt}")
        self.gpu_sub.setText(f"{m.gpu_vram_used_mb / 1024:.1f}GB • {pw}")
        self.ram_val.setText(f"{m.ram_used_gb:.1f}/{m.ram_total_gb:.0f} GB")
        self.ram_sub.setText(m.power_plan_name[:18])

    def _select_mode(self, mode_id: str) -> None:
        self.config.active_mode = mode_id
        save_config(self.config)
        self._sync_buttons()
        self.status_pill.setText("Uygulanıyor...")
        apply_performance_mode_async(mode_id, on_done=lambda _ok, s: self._mode_done_sig.emit(s.split("(")[0].strip()))

    def _select_enchant(self, lvl: int) -> None:
        if lvl == 0:
            self.config.enchant_enabled = False
        else:
            sp = ENCHANT_LEVELS[lvl]
            self.config.enchant_enabled = True
            self.config.enchant_level = lvl
            self.config.anti_aliasing = sp.default_aa
            self.config.tonemapping_enabled = sp.tonemap
            self.config.debanding_enabled = sp.deband
            write_reshade_preset(lvl, sp.sharpness, sp.vibrance, sp.default_aa, sp.tonemap, sp.deband)
        save_config(self.config)
        self._sync_buttons()
        self.status_pill.setText("Enchant Kapalı" if lvl == 0 else f"Enchant Seviye {lvl}")

    def _select_gv(self, gid: str) -> None:
        self.config.gamevisual_mode = gid
        save_config(self.config)
        self._sync_buttons()
        _ok, msg = apply_gamevisual(gid, self.config.gamevisual_temp)
        self.status_pill.setText(msg)
