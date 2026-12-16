"""ASUS Armoury Crate GameVisual & Display Control Center (All 8 Display Modes)."""

from __future__ import annotations

import threading
from typing import Callable

from gi.repository import GLib, Gtk

from aether.config import AetherConfig
from aether.gamevisual import (
    GAMEVISUAL_MODES,
    GAMEVISUAL_ORDER,
    apply_gamevisual,
    get_display_info,
    set_display_brightness,
    set_refresh_rate,
)
from aether.performance import set_panel_overdrive


class GameVisualPage(Gtk.ScrolledWindow):
    def __init__(
        self,
        config: AetherConfig,
        on_changed: Callable[[], None],
    ) -> None:
        super().__init__()
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.set_vexpand(True)

        self._config = config
        self._on_changed = on_changed
        self._mode_btns: dict[str, Gtk.Button] = {}
        self._hz_btns: dict[int, Gtk.Button] = {}
        self._syncing = False

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        root.set_margin_top(2)
        root.set_margin_bottom(14)

        # --- Card 1: Official 8 Armoury Crate GameVisual Modes ---
        gv_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        gv_card.add_css_class("aether-card-hero")

        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        t_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        t_box.set_hexpand(True)
        title = Gtk.Label(label="ASUS GameVisual — Ekran Görünüm Kipleri (8 Mod)", xalign=0.0)
        title.add_css_class("aether-section-title")
        sub = Gtk.Label(
            label="Windows Armoury Crate'teki tüm 8 ekran profili (ICC v2 + VCGT renk eğrisi) KDE Plasma ve Hyprland üzerinde anında uygulanır.",
            xalign=0.0,
        )
        sub.add_css_class("aether-muted")
        sub.set_wrap(True)
        t_box.append(title)
        t_box.append(sub)

        self.status_pill = Gtk.Label(label="Hazır")
        self.status_pill.add_css_class("aether-pill")
        self.status_pill.set_valign(Gtk.Align.START)

        hdr.append(t_box)
        hdr.append(self.status_pill)
        gv_card.append(hdr)

        # Responsive 4x2 FlowBox for all 8 modes
        flow = Gtk.FlowBox()
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        flow.set_homogeneous(True)
        flow.set_row_spacing(8)
        flow.set_column_spacing(8)
        flow.set_min_children_per_line(2)
        flow.set_max_children_per_line(4)

        for mid in GAMEVISUAL_ORDER:
            mode = GAMEVISUAL_MODES[mid]
            btn = Gtk.Button()
            btn.add_css_class("aether-mode-btn")
            btn.set_cursor_from_name("pointer")

            bx = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            t_lbl = Gtk.Label(label=mode.title, xalign=0.0)
            t_lbl.add_css_class("aether-mode-title")
            t_lbl.set_hexpand(True)
            b_lbl = Gtk.Label(label=mode.badge)
            b_lbl.add_css_class("aether-pill")
            top.append(t_lbl)
            top.append(b_lbl)

            d_lbl = Gtk.Label(label=mode.desc, xalign=0.0)
            d_lbl.add_css_class("aether-muted")
            d_lbl.set_wrap(True)

            bx.append(top)
            bx.append(d_lbl)
            btn.set_child(bx)
            btn.connect("clicked", lambda _b, k=mid: self._select_mode(k))
            self._mode_btns[mid] = btn
            flow.append(btn)

        gv_card.append(flow)
        root.append(gv_card)

        # --- Card 2: Color Temperature + Display Panel Controls ---
        cols = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        cols.set_homogeneous(True)

        # Left: Color Temperature
        temp_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        temp_card.add_css_class("aether-card")

        t_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        tt = Gtk.Label(label="Renk Sıcaklığı (Color Temperature)", xalign=0.0)
        tt.add_css_class("aether-section-title")
        tt.set_hexpand(True)
        self.temp_pill = Gtk.Label(label="0 (Doğal)")
        self.temp_pill.add_css_class("aether-pill")
        t_hdr.append(tt)
        t_hdr.append(self.temp_pill)
        temp_card.append(t_hdr)

        lbl_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        c_lbl = Gtk.Label(label="Soğuk (-50)", xalign=0.0)
        c_lbl.add_css_class("aether-muted")
        c_lbl.set_hexpand(True)
        w_lbl = Gtk.Label(label="Sıcak (+50)", xalign=1.0)
        w_lbl.add_css_class("aether-muted")
        lbl_row.append(c_lbl)
        lbl_row.append(w_lbl)
        temp_card.append(lbl_row)

        self.temp_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, -50, 50, 5)
        self.temp_scale.set_value(config.gamevisual_temp)
        self.temp_scale.add_mark(0, Gtk.PositionType.BOTTOM, None)
        self.temp_scale.connect("value-changed", self._on_temp_changed)
        temp_card.append(self.temp_scale)

        reset_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        reset_btn = Gtk.Button(label="Doğala Sıfırla (0)")
        reset_btn.add_css_class("aether-ghost-btn")
        reset_btn.set_cursor_from_name("pointer")
        reset_btn.connect("clicked", self._reset_temp)
        reset_row.append(reset_btn)
        temp_card.append(reset_row)
        cols.append(temp_card)

        # Right: Dynamic Panel Power Saver (max Hz / low Hz), Brightness, Overdrive
        from aether.sysinfo import get_system_profile
        prof = get_system_profile()
        panel_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        panel_card.add_css_class("aether-card")

        pt_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        pt = Gtk.Label(label="Panel & Tazeleme Hızı", xalign=0.0)
        pt.add_css_class("aether-section-title")
        pt.set_hexpand(True)
        ref_disp_btn = Gtk.Button(label="Yenile")
        ref_disp_btn.add_css_class("aether-ghost-btn")
        ref_disp_btn.set_cursor_from_name("pointer")
        ref_disp_btn.connect("clicked", lambda _b: self._reload_display_modes())
        pt_hdr.append(pt)
        pt_hdr.append(ref_disp_btn)
        panel_card.append(pt_hdr)

        self.hz_lbl = Gtk.Label(label=f"Panel Güç Tasarrufu / Oyun Tazeleme Hızı ({prof.monitor_name} • {prof.native_res})", xalign=0.0)
        self.hz_lbl.add_css_class("aether-muted")
        panel_card.append(self.hz_lbl)

        self.hz_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.hz_row.set_homogeneous(True)
        self._populate_hz_buttons(prof)
        panel_card.append(self.hz_row)

        br_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        br_t = Gtk.Label(label="Ekran Parlaklığı", xalign=0.0)
        br_t.add_css_class("aether-mode-title")
        br_t.set_hexpand(True)
        self.br_pill = Gtk.Label(label="%100")
        self.br_pill.add_css_class("aether-pill")
        br_row.append(br_t)
        br_row.append(self.br_pill)
        panel_card.append(br_row)

        self.br_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 10, 100, 5)
        self.br_scale.set_value(100)
        self.br_scale.connect("value-changed", self._on_brightness_changed)
        panel_card.append(self.br_scale)

        od_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        od_txt = Gtk.Label(label="Panel Overdrive (Düşük Tepki Süresi)", xalign=0.0)
        od_txt.add_css_class("aether-mode-title")
        od_txt.set_hexpand(True)
        self.od_switch = Gtk.Switch()
        self.od_switch.set_active(True)
        self.od_switch.connect("state-set", self._on_overdrive)
        od_row.append(od_txt)
        od_row.append(self.od_switch)
        panel_card.append(od_row)

        cols.append(panel_card)
        root.append(cols)

        self.set_child(root)
        self.sync_ui()
        self._refresh_display_state()

    def _select_mode(self, mode_id: str) -> None:
        self._config.gamevisual_mode = mode_id
        self._on_changed()
        self.sync_ui()
        self._apply_async()

    def _on_temp_changed(self, scale: Gtk.Scale) -> None:
        if self._syncing:
            return
        val = int(round(scale.get_value()))
        self._config.gamevisual_temp = val
        self._update_temp_label()
        self._on_changed()
        self._apply_async()

    def _reset_temp(self, _btn: Gtk.Button) -> None:
        self._config.gamevisual_temp = 0
        self._syncing = True
        self.temp_scale.set_value(0)
        self._syncing = False
        self._update_temp_label()
        self._on_changed()
        self._apply_async()

    def _apply_async(self) -> None:
        mode_id = self._config.gamevisual_mode
        temp = self._config.gamevisual_temp
        self.status_pill.set_text("Uygulanıyor...")

        def _worker() -> None:
            _ok, msg = apply_gamevisual(mode_id, temp)
            GLib.idle_add(lambda: (self.status_pill.set_text(msg), False)[1])

        threading.Thread(target=_worker, daemon=True).start()

    def _populate_hz_buttons(self, prof) -> None:
        child = self.hz_row.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            self.hz_row.remove(child)
            child = nxt
        self._hz_btns.clear()
        hz_choices = (
            ((prof.max_hz, f"{prof.max_hz} Hz (Oyun)"), (prof.low_hz, f"{prof.low_hz} Hz (Pil Tasarrufu)"))
            if prof.max_hz != prof.low_hz
            else ((prof.max_hz, f"{prof.max_hz} Hz (Doğal)"),)
        )
        for hz, txt in hz_choices:
            b = Gtk.Button(label=txt)
            b.add_css_class("aether-ghost-btn")
            b.set_cursor_from_name("pointer")
            b.connect("clicked", lambda _btn, val=hz: self._set_hz(val))
            self._hz_btns[hz] = b
            self.hz_row.append(b)

    def _reload_display_modes(self) -> None:
        from aether.sysinfo import get_system_profile
        prof = get_system_profile(refresh=True)
        self.hz_lbl.set_text(f"Panel Güç Tasarrufu / Oyun Tazeleme Hızı ({prof.monitor_name} • {prof.native_res})")
        self._populate_hz_buttons(prof)
        self._refresh_display_state()

    def _set_hz(self, hz: int) -> None:
        def _worker() -> None:
            _ok, msg = set_refresh_rate(hz)
            GLib.idle_add(lambda: (self.status_pill.set_text(msg), self._sync_hz_btns(hz), False)[2])

        threading.Thread(target=_worker, daemon=True).start()

    def _on_brightness_changed(self, scale: Gtk.Scale) -> None:
        if self._syncing:
            return
        val = int(round(scale.get_value()))
        self.br_pill.set_text(f"%{val}")
        threading.Thread(target=lambda: set_display_brightness(val), daemon=True).start()

    def _on_overdrive(self, _sw: Gtk.Switch, state: bool) -> bool:
        if not self._syncing:
            threading.Thread(target=lambda: set_panel_overdrive(state), daemon=True).start()
        return False

    def _refresh_display_state(self) -> None:
        def _worker() -> None:
            info = get_display_info()
            def _ui() -> bool:
                self._syncing = True
                self.br_scale.set_value(info["brightness"])
                self.br_pill.set_text(f"%{info['brightness']}")
                self._syncing = False
                self._sync_hz_btns(info["refresh_hz"])
                return False
            GLib.idle_add(_ui)

        threading.Thread(target=_worker, daemon=True).start()

    def _sync_hz_btns(self, active_hz: int) -> None:
        for hz, b in self._hz_btns.items():
            if hz == active_hz:
                b.add_css_class("aether-action-btn")
                b.remove_css_class("aether-ghost-btn")
            else:
                b.remove_css_class("aether-action-btn")
                b.add_css_class("aether-ghost-btn")

    def _update_temp_label(self) -> None:
        t = self._config.gamevisual_temp
        if t == 0:
            self.temp_pill.set_text("0 (Doğal)")
        elif t > 0:
            self.temp_pill.set_text(f"+{t} (Sıcak)")
        else:
            self.temp_pill.set_text(f"{t} (Soğuk)")

    def sync_ui(self) -> None:
        self._syncing = True
        self.temp_scale.set_value(self._config.gamevisual_temp)
        self._syncing = False
        self._update_temp_label()

        for mid, btn in self._mode_btns.items():
            btn.add_css_class("selected") if mid == self._config.gamevisual_mode else btn.remove_css_class("selected")
        mode = GAMEVISUAL_MODES.get(self._config.gamevisual_mode, GAMEVISUAL_MODES["default"])
        self.status_pill.set_text(f"Aktif: {mode.title}")
