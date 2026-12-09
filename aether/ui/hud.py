"""Redesigned Clean 3-Tab Wayland In-Game HUD Overlay (gtk4-layer-shell).

Zero overlap, zero text clipping, crisp 580px width, 3 segmented tabs:
  1. Performans  — 7 modes in clean 4-column FlowBox + ASUS Thermal + SCX
  2. Görsel      — Enchant (Kapalı / I–V) + All 8 ASUS GameVisual modes (4x2)
  3. Araçlar     — Audio/Mic Mute, Crosshair, Screenshot, Save Clip, Main App + Volume slider
"""

from __future__ import annotations

import subprocess
import threading
from pathlib import Path

import gi

gi.require_version("Gdk", "4.0")
gi.require_version("Gtk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")
from gi.repository import Gdk, GLib, Gtk, Gtk4LayerShell, Pango

from aether import APP_NAME
from aether.audio import AudioController
from aether.config import load_config, save_config
from aether.enchant import ENCHANT_LEVELS, sync_live_enchant
from aether.gamevisual import GAMEVISUAL_MODES, GAMEVISUAL_ORDER, apply_gamevisual
from aether.performance import (
    MODE_ORDER,
    PERFORMANCE_MODES,
    apply_performance_mode_async,
    set_asus_profile,
    set_scx_scheduler,
)
from aether.recorder import RecorderService
from aether.telemetry import SystemMetrics, TelemetryCollector
from aether.theme import ThemeManager

LAUNCH_SH = Path(__file__).resolve().parents[2] / "launch.sh"


class HudOverlayWindow(Gtk.ApplicationWindow):
    def __init__(self, app: Gtk.Application) -> None:
        super().__init__(application=app, title=f"{APP_NAME} HUD")
        self.add_css_class("aether-window")
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_default_size(580, -1)

        self.config = load_config()

        if Gtk4LayerShell.is_supported():
            Gtk4LayerShell.init_for_window(self)
            Gtk4LayerShell.set_namespace(self, "aether-hud")
            Gtk4LayerShell.set_layer(self, Gtk4LayerShell.Layer.OVERLAY)
            Gtk4LayerShell.set_keyboard_mode(self, Gtk4LayerShell.KeyboardMode.ON_DEMAND)
            self._apply_layer_position(self.config.hud_position)

        self.audio = AudioController()
        self.recorder = RecorderService()
        self.theme_manager = ThemeManager()
        self.theme_manager.apply_from_config(self.config)

        key_ctrl = Gtk.EventControllerKey()
        key_ctrl.connect("key-pressed", self._on_key_pressed)
        self.add_controller(key_ctrl)

        self._tab_btns: dict[str, Gtk.Button] = {}
        self._mode_btns: dict[str, Gtk.Button] = {}
        self._asus_btns: dict[str, Gtk.Button] = {}
        self._ench_btns: dict[int, Gtk.Button] = {}
        self._gv_btns: dict[str, Gtk.Button] = {}
        self._syncing = False

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        outer.add_css_class("aether-hud-shell")
        outer.set_size_request(580, -1)

        # --- Row 1: Minimal Header Bar ---
        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        brand = Gtk.Label(label=f"{APP_NAME.upper()}  •  OYUN HUD", xalign=0.0)
        brand.add_css_class("aether-metric-title")
        brand.set_hexpand(True)

        self.status_pill = Gtk.Label(label="Hazır")
        self.status_pill.add_css_class("aether-pill")
        self.status_pill.set_ellipsize(Pango.EllipsizeMode.END)
        self.status_pill.set_max_width_chars(28)

        close_btn = Gtk.Button(label="✕")
        close_btn.add_css_class("aether-ghost-btn")
        close_btn.set_cursor_from_name("pointer")
        close_btn.connect("clicked", lambda _b: self.close())

        hdr.append(brand)
        hdr.append(self.status_pill)
        hdr.append(close_btn)
        outer.append(hdr)

        # --- Row 2: Clean 3-Tile Live Telemetry Strip ---
        metrics_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        metrics_row.set_homogeneous(True)

        self.cpu_val, self.cpu_sub, cpu_box = self._make_mini_card("CPU")
        self.gpu_val, self.gpu_sub, gpu_box = self._make_mini_card("GPU")
        self.ram_val, self.ram_sub, ram_box = self._make_mini_card("BELLEK")

        metrics_row.append(cpu_box)
        metrics_row.append(gpu_box)
        metrics_row.append(ram_box)
        outer.append(metrics_row)

        # --- Row 3: 3-Tab Segmented Navigation ---
        tab_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        tab_bar.set_homogeneous(True)
        for tid, tlabel in (
            ("perf", "⚡ Performans"),
            ("visual", "◉ Görsel & Ekran"),
            ("tools", "🧰 Hızlı Araçlar"),
        ):
            b = Gtk.Button(label=tlabel)
            b.add_css_class("aether-hud-tab")
            b.set_cursor_from_name("pointer")
            b.connect("clicked", lambda _btn, k=tid: self._switch_tab(k))
            self._tab_btns[tid] = b
            tab_bar.append(b)
        outer.append(tab_bar)

        # --- Row 4: Clean Tab Stack ---
        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(100)
        self.stack.set_vhomogeneous(False)

        self.stack.add_named(self._build_perf_tab(), "perf")
        self.stack.add_named(self._build_visual_tab(), "visual")
        self.stack.add_named(self._build_tools_tab(), "tools")
        outer.append(self.stack)

        self.set_child(outer)
        self._switch_tab("perf")
        self._sync_buttons()

        self.telemetry = TelemetryCollector(on_update=self._on_metrics, interval_ms=800)
        self.telemetry.start()
        self.connect("close-request", lambda _w: (self.telemetry.stop(), False)[1])

    def _apply_layer_position(self, pos: str) -> None:
        E = Gtk4LayerShell.Edge
        for edge in (E.TOP, E.BOTTOM, E.LEFT, E.RIGHT):
            Gtk4LayerShell.set_anchor(self, edge, False)
        if pos == "top-left":
            Gtk4LayerShell.set_anchor(self, E.TOP, True)
            Gtk4LayerShell.set_anchor(self, E.LEFT, True)
            Gtk4LayerShell.set_margin(self, E.TOP, 20)
            Gtk4LayerShell.set_margin(self, E.LEFT, 20)
        elif pos == "top-right":
            Gtk4LayerShell.set_anchor(self, E.TOP, True)
            Gtk4LayerShell.set_anchor(self, E.RIGHT, True)
            Gtk4LayerShell.set_margin(self, E.TOP, 20)
            Gtk4LayerShell.set_margin(self, E.RIGHT, 20)
        elif pos == "bottom-center":
            Gtk4LayerShell.set_anchor(self, E.BOTTOM, True)
            Gtk4LayerShell.set_margin(self, E.BOTTOM, 24)
        else:
            Gtk4LayerShell.set_anchor(self, E.TOP, True)
            Gtk4LayerShell.set_margin(self, E.TOP, 20)

    def _build_perf_tab(self) -> Gtk.Box:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        lbl = Gtk.Label(label="ÇALIŞMA KİPİ", xalign=0.0)
        lbl.add_css_class("aether-metric-title")
        box.append(lbl)

        flow = Gtk.FlowBox()
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        flow.set_homogeneous(True)
        flow.set_row_spacing(6)
        flow.set_column_spacing(6)
        flow.set_min_children_per_line(4)
        flow.set_max_children_per_line(4)

        for mid in MODE_ORDER:
            mode = PERFORMANCE_MODES[mid]
            b = Gtk.Button()
            b.add_css_class("aether-mode-btn")
            b.set_cursor_from_name("pointer")
            tl = Gtk.Label(label=mode.title, xalign=0.5)
            tl.add_css_class("aether-mode-title")
            tl.set_ellipsize(Pango.EllipsizeMode.END)
            b.set_child(tl)
            b.connect("clicked", lambda _btn, k=mid: self._select_mode(k))
            self._mode_btns[mid] = b
            flow.append(b)
        box.append(flow)

        # Compact ASUS TUF / Power Profile + SCX Row
        from aether.sysinfo import get_system_profile
        from aether.performance import set_power_profile
        self._hud_prof = get_system_profile()
        self._pwr_btns: dict[str, Gtk.Button] = {}

        hw_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        if self._hud_prof.has_asusctl:
            a_lbl = Gtk.Label(label="ASUS:", xalign=0.0)
            a_lbl.add_css_class("aether-muted")
            hw_row.append(a_lbl)
            for prof, txt in (("Quiet", "Sessiz"), ("Balanced", "Dengeli"), ("Performance", "Turbo")):
                b = Gtk.Button(label=txt)
                b.add_css_class("aether-ghost-btn")
                b.set_cursor_from_name("pointer")
                b.connect("clicked", lambda _btn, p=prof: self._set_asus(p))
                self._asus_btns[prof] = b
                hw_row.append(b)
        else:
            p_lbl = Gtk.Label(label="Güç:", xalign=0.0)
            p_lbl.add_css_class("aether-muted")
            hw_row.append(p_lbl)
            for p_id, txt in (("power-saver", "Tasarruf"), ("balanced", "Dengeli"), ("performance", "Perf")):
                b = Gtk.Button(label=txt)
                b.add_css_class("aether-ghost-btn")
                b.set_cursor_from_name("pointer")
                b.connect(
                    "clicked",
                    lambda _btn, k=p_id, fn=set_power_profile: self._set_power_prof(k, fn),
                )
                self._pwr_btns[p_id] = b
                hw_row.append(b)

        sp = Gtk.Box()
        sp.set_hexpand(True)
        hw_row.append(sp)

        self.scx_btn = Gtk.Button(label="SCX: LAVD")
        self.scx_btn.add_css_class("aether-ghost-btn")
        self.scx_btn.set_cursor_from_name("pointer")
        self.scx_btn.connect("clicked", self._toggle_scx)
        hw_row.append(self.scx_btn)

        box.append(hw_row)
        return box

    def _build_visual_tab(self) -> Gtk.Box:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        e_lbl = Gtk.Label(label="ENCHANT SEVİYESİ", xalign=0.0)
        e_lbl.add_css_class("aether-metric-title")
        box.append(e_lbl)

        ench_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        ench_row.set_homogeneous(True)
        for lvl, lbl in ((0, "Kapalı"), (1, "I"), (2, "II"), (3, "III"), (4, "IV"), (5, "V")):
            b = Gtk.Button(label=lbl)
            b.add_css_class("aether-mode-btn")
            b.set_cursor_from_name("pointer")
            b.connect("clicked", lambda _btn, n=lvl: self._select_enchant(n))
            self._ench_btns[lvl] = b
            ench_row.append(b)
        box.append(ench_row)

        gv_lbl = Gtk.Label(label="ASUS GAMEVISUAL (8 EKRAN KİPİ)", xalign=0.0)
        gv_lbl.add_css_class("aether-metric-title")
        box.append(gv_lbl)

        gv_flow = Gtk.FlowBox()
        gv_flow.set_selection_mode(Gtk.SelectionMode.NONE)
        gv_flow.set_homogeneous(True)
        gv_flow.set_row_spacing(6)
        gv_flow.set_column_spacing(6)
        gv_flow.set_min_children_per_line(4)
        gv_flow.set_max_children_per_line(4)

        for gid in GAMEVISUAL_ORDER:
            gm = GAMEVISUAL_MODES[gid]
            b = Gtk.Button()
            b.add_css_class("aether-mode-btn")
            b.set_cursor_from_name("pointer")
            tl = Gtk.Label(label=gm.title, xalign=0.5)
            tl.add_css_class("aether-mode-title")
            tl.set_ellipsize(Pango.EllipsizeMode.END)
            b.set_child(tl)
            b.connect("clicked", lambda _btn, k=gid: self._select_gamevisual(k))
            self._gv_btns[gid] = b
            gv_flow.append(b)
        box.append(gv_flow)
        return box

    def _build_tools_tab(self) -> Gtk.Box:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        grid = Gtk.FlowBox()
        grid.set_selection_mode(Gtk.SelectionMode.NONE)
        grid.set_homogeneous(True)
        grid.set_row_spacing(6)
        grid.set_column_spacing(6)
        grid.set_min_children_per_line(3)
        grid.set_max_children_per_line(3)

        actions = [
            ("Ses Sustur", self._hud_toggle_out_mute),
            ("Mikrofon Sustur", self._hud_toggle_mic_mute),
            ("Crosshair Aç/Kapa", self._hud_toggle_crosshair),
            ("Ekran Görüntüsü", self._hud_take_shot),
            ("Son Klibi Kaydet", self._hud_save_clip),
            ("Ana Pencereyi Aç", self._hud_open_main),
        ]
        for label, handler in actions:
            b = Gtk.Button(label=label)
            b.add_css_class("aether-ghost-btn")
            b.set_cursor_from_name("pointer")
            b.connect("clicked", handler)
            grid.append(b)
        box.append(grid)

        # Clean Live Volume Slider
        vol_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.vol_lbl = Gtk.Label(label="Ses: —%", xalign=0.0)
        self.vol_lbl.add_css_class("aether-muted")
        self.vol_lbl.set_size_request(76, -1)

        self.vol_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 2)
        self.vol_scale.set_hexpand(True)
        st = self.audio.get_state()
        self._syncing = True
        self.vol_scale.set_value(min(100, st["out_vol"]))
        self.vol_lbl.set_text(f"Ses: %{st['out_vol']}")
        self._syncing = False
        self.vol_scale.connect("value-changed", self._on_vol_changed)

        vol_row.append(self.vol_lbl)
        vol_row.append(self.vol_scale)
        box.append(vol_row)
        return box

    @staticmethod
    def _make_mini_card(title: str) -> tuple[Gtk.Label, Gtk.Label, Gtk.Box]:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        box.add_css_class("aether-card-subtle")
        t = Gtk.Label(label=title, xalign=0.0)
        t.add_css_class("aether-metric-title")
        val = Gtk.Label(label="—%", xalign=0.0)
        val.add_css_class("aether-section-title")
        val.set_ellipsize(Pango.EllipsizeMode.END)
        sub = Gtk.Label(label="—", xalign=0.0)
        sub.add_css_class("aether-muted")
        sub.set_ellipsize(Pango.EllipsizeMode.END)
        box.append(t)
        box.append(val)
        box.append(sub)
        return val, sub, box

    def _switch_tab(self, tab_id: str) -> None:
        self.stack.set_visible_child_name(tab_id)
        for tid, b in self._tab_btns.items():
            b.add_css_class("active") if tid == tab_id else b.remove_css_class("active")

    def _on_key_pressed(self, _ctrl, keyval, _keycode, _state) -> bool:
        if keyval == Gdk.KEY_Escape:
            self.close()
            return True
        return False

    def _on_metrics(self, m: SystemMetrics) -> None:
        ct = f"{m.cpu_temp_c:.0f}°C" if m.cpu_temp_c is not None else "—°C"
        cfan = f" • {m.cpu_fan_rpm} RPM" if m.cpu_fan_rpm is not None else ""
        self.cpu_val.set_text(f"{m.cpu_percent:.0f}% • {ct}")
        self.cpu_sub.set_text(f"{m.cpu_freq_ghz:.2f} GHz{cfan}")

        gt = f"{m.gpu_temp_c:.0f}°C" if m.gpu_temp_c is not None else "—°C"
        pw = f"{m.gpu_power_w:.0f}W" if m.gpu_power_w is not None else "—W"
        self.gpu_val.set_text(f"{m.gpu_percent:.0f}% • {gt}")
        self.gpu_sub.set_text(f"{m.gpu_vram_used_mb/1024:.1f}GB • {pw}")

        self.ram_val.set_text(f"{m.ram_used_gb:.1f}/{m.ram_total_gb:.0f} GB")
        if self._hud_prof.has_asusctl:
            self.ram_sub.set_text(f"ASUS: {m.asus_profile}")
        else:
            self.ram_sub.set_text(f"Güç: {m.power_profile}")

        for prof, b in self._asus_btns.items():
            if prof.lower() == m.asus_profile.lower():
                b.add_css_class("aether-action-btn")
                b.remove_css_class("aether-ghost-btn")
            else:
                b.remove_css_class("aether-action-btn")
                b.add_css_class("aether-ghost-btn")

        for pid, b in self._pwr_btns.items():
            if pid.lower() == m.power_profile.lower():
                b.add_css_class("aether-action-btn")
                b.remove_css_class("aether-ghost-btn")
            else:
                b.remove_css_class("aether-action-btn")
                b.add_css_class("aether-ghost-btn")

        scx_on = "kapal" not in m.scx_scheduler.lower()
        self.scx_btn.set_label(f"SCX: {m.scx_scheduler}" if scx_on else "SCX: Kapalı")
        if scx_on:
            self.scx_btn.add_css_class("aether-action-btn")
            self.scx_btn.remove_css_class("aether-ghost-btn")
        else:
            self.scx_btn.remove_css_class("aether-action-btn")
            self.scx_btn.add_css_class("aether-ghost-btn")

    def _select_mode(self, mode_id: str) -> None:
        self.config.active_mode = mode_id
        save_config(self.config)
        self._sync_buttons()
        self.status_pill.set_text("Uygulanıyor...")
        apply_performance_mode_async(
            mode_id,
            scx_sched=self.config.scx_gaming_scheduler,
            on_done=lambda _ok, msg: self.status_pill.set_text(msg.split("(")[0].strip()),
        )

    def _select_enchant(self, level: int) -> None:
        if level == 0:
            self.config.enchant_enabled = False
        else:
            lv = ENCHANT_LEVELS[level]
            self.config.enchant_enabled = True
            self.config.enchant_level = level
            self.config.anti_aliasing = lv.default_aa
            self.config.tonemapping_enabled = lv.tonemap
            self.config.debanding_enabled = lv.deband
        save_config(self.config)
        ok, msg = sync_live_enchant(self.config)
        self.status_pill.set_text(msg if ok else msg[:30])
        self._sync_buttons()

    def _select_gamevisual(self, mode_id: str) -> None:
        self.config.gamevisual_mode = mode_id
        save_config(self.config)
        self._sync_buttons()
        temp = self.config.gamevisual_temp

        def _worker() -> None:
            _ok, msg = apply_gamevisual(mode_id, temp)
            GLib.idle_add(lambda: (self.status_pill.set_text(msg), False)[1])

        threading.Thread(target=_worker, daemon=True).start()

    def _set_asus(self, profile: str) -> None:
        ok, _ = set_asus_profile(profile)
        self.status_pill.set_text(f"ASUS: {profile}" if ok else "ASUS Hatası")
        self.telemetry.refresh_platform_now()

    def _set_power_prof(self, profile: str, setter) -> None:
        ok, _ = setter(profile)
        self.status_pill.set_text(f"Güç: {profile}" if ok else "Güç Hatası")
        self.telemetry.refresh_platform_now()

    def _toggle_scx(self, _btn: Gtk.Button) -> None:
        enable = "kapal" in self.scx_btn.get_label().lower()
        sched = self.config.scx_gaming_scheduler
        def _w() -> None:
            ok, msg = set_scx_scheduler(enable, sched)
            GLib.idle_add(lambda: (
                self.status_pill.set_text((f"SCX: {sched}" if enable else "SCX Kapalı") if ok else msg[:30]),
                self.telemetry.refresh_platform_now(),
                False,
            )[2])
        threading.Thread(target=_w, daemon=True).start()

    def _on_vol_changed(self, scale: Gtk.Scale) -> None:
        if self._syncing:
            return
        v = int(round(scale.get_value()))
        self.vol_lbl.set_text(f"Ses: %{v}")
        threading.Thread(target=lambda: self.audio.set_output_volume(v), daemon=True).start()

    def _hud_toggle_out_mute(self, _btn: Gtk.Button) -> None:
        muted = self.audio.toggle_output_mute()
        self.status_pill.set_text("Ses: Susturuldu" if muted else "Ses: Açık")

    def _hud_toggle_mic_mute(self, _btn: Gtk.Button) -> None:
        muted = self.audio.toggle_mic_mute()
        self.status_pill.set_text("Mikrofon: Kapalı" if muted else "Mikrofon: Açık")

    def _hud_toggle_crosshair(self, _btn: Gtk.Button) -> None:
        subprocess.Popen([str(LAUNCH_SH), "--crosshair"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.status_pill.set_text("Crosshair değiştirildi")

    def _hud_take_shot(self, _btn: Gtk.Button) -> None:
        def _w() -> None:
            ok, msg = self.recorder.take_screenshot()
            GLib.idle_add(lambda: (self.status_pill.set_text("Kare kaydedildi" if ok else msg[:30]), False)[1])
        threading.Thread(target=_w, daemon=True).start()

    def _hud_save_clip(self, _btn: Gtk.Button) -> None:
        res = subprocess.run(["pkill", "-SIGUSR1", "-x", "gpu-screen-recorder"], stderr=subprocess.DEVNULL)
        self.status_pill.set_text("Son klip kaydedildi!" if res.returncode == 0 else "Anlık Klip açık değil")

    def _hud_open_main(self, _btn: Gtk.Button) -> None:
        subprocess.Popen([str(LAUNCH_SH)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.close()

    def _sync_buttons(self) -> None:
        for mid, b in self._mode_btns.items():
            b.add_css_class("selected") if mid == self.config.active_mode else b.remove_css_class("selected")
        cur_ench = self.config.enchant_level if self.config.enchant_enabled else 0
        for lvl, b in self._ench_btns.items():
            b.add_css_class("selected") if lvl == cur_ench else b.remove_css_class("selected")
        for gid, b in self._gv_btns.items():
            b.add_css_class("selected") if gid == self.config.gamevisual_mode else b.remove_css_class("selected")
