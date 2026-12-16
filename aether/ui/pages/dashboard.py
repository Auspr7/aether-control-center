"""Universal Linux Control Center / Armoury Crate style Home Dashboard for Aether."""

from __future__ import annotations

import threading
from typing import Callable

from gi.repository import Gdk, GLib, Gtk, Pango

from aether.config import AetherConfig
from aether.dlss import build_dlss_env
from aether.enchant import build_enchant_and_fps_env, build_gamescope_prefix
from aether.gamevisual import get_display_info, set_refresh_rate
from aether.performance import (
    AURA_COLORS,
    AURA_EFFECTS,
    FAN_CURVE_PRESETS,
    MODE_ORDER,
    PERFORMANCE_MODES,
    apply_aura_effect,
    apply_fan_curve_preset,
    set_asus_profile,
    set_battery_bypass,
    set_battery_limit,
    set_kbd_brightness,
    set_panel_overdrive,
    set_power_profile,
    set_scx_scheduler,
)
from aether.permissions import are_permissions_installed, install_permissions_async
from aether.sysinfo import get_system_profile
from aether.telemetry import SystemMetrics


class DashboardPage(Gtk.ScrolledWindow):
    def __init__(
        self,
        config: AetherConfig,
        on_select_mode: Callable[[str], None],
        on_toggle_enchant: Callable[[bool], None],
        on_toggle_mangohud: Callable[[bool], None],
        on_hardware_changed: Callable[[str], None],
        on_config_changed: Callable[[], None],
    ) -> None:
        super().__init__()
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.set_vexpand(True)

        self._config = config
        self._on_select_mode = on_select_mode
        self._on_toggle_enchant = on_toggle_enchant
        self._on_toggle_mangohud = on_toggle_mangohud
        self._on_hardware_changed = on_hardware_changed
        self._on_config_changed = on_config_changed

        self._mode_buttons: dict[str, Gtk.Button] = {}
        self._asus_buttons: dict[str, Gtk.Button] = {}
        self._fan_curve_buttons: dict[str, Gtk.Button] = {}
        self._aura_fx_buttons: dict[str, Gtk.Button] = {}
        self._aura_swatch_buttons: dict[str, Gtk.Button] = {}
        self._bat_buttons: dict[int, Gtk.Button] = {}
        self._kbd_buttons: dict[str, Gtk.Button] = {}
        self._scx_buttons: dict[str, Gtk.Button] = {}
        self._hz_buttons: dict[int, Gtk.Button] = {}
        self._syncing_switches = False
        self._cur_asus_profile = "Balanced"
        self._bypass_active = False
        self._prev_bat_limit = 100
        self._cur_bat_pct: int | None = None
        self._cur_bat_limit = 100

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        root.set_margin_top(2)
        root.set_margin_bottom(14)

        # --- One-time Polkit Permission Banner ---
        self.perm_banner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.perm_banner.add_css_class("aether-card-warn")
        p_txt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        p_txt.set_hexpand(True)
        pt1 = Gtk.Label(label="Şifresiz Yönetici Donanım Kontrolü (Tek Seferlik)", xalign=0.0)
        pt1.add_css_class("aether-mode-title")
        pt2 = Gtk.Label(
            label="SCX oyun zamanlayıcısı ve güç profillerinin her seferinde şifre sormaması için Polkit iznini 1 kez kur.",
            xalign=0.0,
        )
        pt2.add_css_class("aether-muted")
        pt2.set_wrap(True)
        p_txt.append(pt1)
        p_txt.append(pt2)

        self.perm_btn = Gtk.Button(label="İzinleri Kur (1 Kez)")
        self.perm_btn.add_css_class("aether-action-btn")
        self.perm_btn.set_valign(Gtk.Align.CENTER)
        self.perm_btn.set_cursor_from_name("pointer")
        self.perm_btn.connect("clicked", self._install_perms)

        self.perm_banner.append(p_txt)
        self.perm_banner.append(self.perm_btn)
        self.perm_banner.set_visible(not are_permissions_installed())
        root.append(self.perm_banner)

        # --- Section 1: Operating Modes (Responsive FlowBox!) ---
        mode_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        mode_card.add_css_class("aether-card")

        header_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        title = Gtk.Label(label="Çalışma & Performans Kipleri", xalign=0.0)
        title.add_css_class("aether-section-title")
        title.set_hexpand(True)

        self.status_lbl = Gtk.Label(label="Hazır")
        self.status_lbl.add_css_class("aether-pill")

        header_row.append(title)
        header_row.append(self.status_lbl)
        mode_card.append(header_row)

        mode_flow = Gtk.FlowBox()
        mode_flow.set_selection_mode(Gtk.SelectionMode.NONE)
        mode_flow.set_homogeneous(True)
        mode_flow.set_row_spacing(8)
        mode_flow.set_column_spacing(8)
        mode_flow.set_min_children_per_line(3)
        mode_flow.set_max_children_per_line(7)

        for mode_id in MODE_ORDER:
            mode = PERFORMANCE_MODES[mode_id]
            btn = Gtk.Button()
            btn.add_css_class("aether-mode-btn")
            btn.set_cursor_from_name("pointer")

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            box.set_valign(Gtk.Align.CENTER)

            t_lbl = Gtk.Label(label=mode.title, xalign=0.0)
            t_lbl.add_css_class("aether-mode-title")
            b_lbl = Gtk.Label(label=mode.badge, xalign=0.0)
            b_lbl.add_css_class("aether-mode-desc")
            f_lbl = Gtk.Label(label=mode.fps_impact, xalign=0.0)
            f_lbl.add_css_class("aether-muted")

            box.append(t_lbl)
            box.append(b_lbl)
            box.append(f_lbl)
            btn.set_child(box)
            btn.connect("clicked", lambda _b, mid=mode_id: self._on_select_mode(mid))

            self._mode_buttons[mode_id] = btn
            mode_flow.append(btn)

        mode_card.append(mode_flow)
        root.append(mode_card)

        # --- Section 2: Hardware Center (2 Columns: ASUS ROG/TUF or Universal Power Center) ---
        prof = get_system_profile()
        self._sys_profile = prof
        self._pwr_buttons: dict[str, Gtk.Button] = {}

        armoury_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        armoury_row.set_homogeneous(True)

        # Left Card: ASUS Hardware Controls OR Generic Linux Power & Hardware Card
        asus_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9)
        asus_card.add_css_class("aether-card")

        a_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        a_title = Gtk.Label(
            label="ASUS ROG / TUF Donanım Merkezi" if prof.has_asusctl else "Sistem Güç & Donanım Profili",
            xalign=0.0,
        )
        a_title.add_css_class("aether-section-title")
        a_title.set_hexpand(True)
        self.mux_pill = Gtk.Label(label="MUX: Ultimate")
        self.mux_pill.add_css_class("aether-pill")
        self.mux_pill.add_css_class("aether-pill-accent2")
        self.mux_pill.set_visible(prof.has_asusctl)
        a_hdr.append(a_title)
        a_hdr.append(self.mux_pill)
        asus_card.append(a_hdr)

        # ASUS-only block (shown when asusctl exists)
        asus_only_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9)
        asus_only_box.set_visible(prof.has_asusctl)

        # Thermal Profile
        asus_only_box.append(self._make_sublabel("Termal & Güç Profili (asusctl)"))
        asus_btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        asus_btn_row.set_homogeneous(True)
        for p_id, label in (("Quiet", "Sessiz"), ("Balanced", "Dengeli"), ("Performance", "Turbo / Perf")):
            b = Gtk.Button(label=label)
            b.add_css_class("aether-ghost-btn")
            b.set_cursor_from_name("pointer")
            b.connect("clicked", lambda _btn, p=p_id: self._run_hw(lambda: set_asus_profile(p), f"ASUS: {p}"))
            self._asus_buttons[p_id] = b
            asus_btn_row.append(b)
        asus_only_box.append(asus_btn_row)

        # Fan Curve Presets
        asus_only_box.append(self._make_sublabel("Özel Fan Eğrisi (asusctl fan-curve)"))
        fc_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        fc_row.set_homogeneous(True)
        for fid, fdata in FAN_CURVE_PRESETS.items():
            b = Gtk.Button(label=fdata["label"])
            b.add_css_class("aether-ghost-btn")
            b.set_cursor_from_name("pointer")
            b.connect("clicked", lambda _btn, k=fid: self._click_fan_curve(k))
            self._fan_curve_buttons[fid] = b
            fc_row.append(b)
        asus_only_box.append(fc_row)

        # Aura Keyboard RGB (Effects + Color Swatches + Brightness)
        asus_only_box.append(self._make_sublabel("ASUS Aura Klavye RGB & Parlaklık"))
        aura_fx_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        aura_fx_row.set_homogeneous(True)
        for fx_id, fx_lbl in AURA_EFFECTS:
            b = Gtk.Button(label=fx_lbl)
            b.add_css_class("aether-ghost-btn")
            b.set_cursor_from_name("pointer")
            b.connect("clicked", lambda _btn, k=fx_id: self._click_aura(effect=k))
            self._aura_fx_buttons[fx_id] = b
            aura_fx_row.append(b)
        asus_only_box.append(aura_fx_row)

        swatch_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        sw_lbl = Gtk.Label(label="Renk:", xalign=0.0)
        sw_lbl.add_css_class("aether-muted")
        swatch_row.append(sw_lbl)
        for hex_c, c_name in AURA_COLORS:
            b = Gtk.Button()
            b.add_css_class("aether-swatch-btn")
            b.set_tooltip_text(c_name)
            b.set_cursor_from_name("pointer")
            prov = Gtk.CssProvider()
            prov.load_from_data(f"button {{ background: #{hex_c}; }}".encode())
            b.get_style_context().add_provider(prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            b.connect("clicked", lambda _btn, c=hex_c: self._click_aura(color=c))
            self._aura_swatch_buttons[hex_c] = b
            swatch_row.append(b)
        asus_only_box.append(swatch_row)

        kbd_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        kbd_row.set_homogeneous(True)
        for lvl, label in (("off", "Kapalı"), ("low", "Düşük"), ("med", "Orta"), ("high", "Yüksek")):
            b = Gtk.Button(label=label)
            b.add_css_class("aether-ghost-btn")
            b.set_cursor_from_name("pointer")
            b.connect("clicked", lambda _btn, v=lvl: self._run_hw(lambda: set_kbd_brightness(v), f"Klavye: {label}"))
            self._kbd_buttons[lvl] = b
            kbd_row.append(b)
        asus_only_box.append(kbd_row)

        # Battery Health Limit + Direct AC Bypass (ASUS + Battery only)
        bat_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        bat_box.set_visible(prof.has_battery)
        bat_box.append(self._make_sublabel("Pil Sağlığı Limiti & Direkt AC"))
        bat_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bat_row.set_homogeneous(True)
        for pct, label in ((60, "%60 Ömür"), (80, "%80 Dengeli"), (100, "%100 Tam")):
            b = Gtk.Button(label=label)
            b.add_css_class("aether-ghost-btn")
            b.set_cursor_from_name("pointer")
            b.connect("clicked", lambda _btn, v=pct: self._select_bat_limit(v))
            self._bat_buttons[pct] = b
            bat_row.append(b)
        self.bypass_btn = Gtk.Button(label="Direkt AC: Kapalı")
        self.bypass_btn.add_css_class("aether-ghost-btn")
        self.bypass_btn.set_tooltip_text("Açıkken şarjı mevcut pil yüzdesinde durdurup cihazı adaptörden besler; tekrar basınca şarjı açar")
        self.bypass_btn.set_cursor_from_name("pointer")
        self.bypass_btn.connect("clicked", lambda _b: self._toggle_bypass())
        bat_row.append(self.bypass_btn)
        bat_box.append(bat_row)

        self.bat_status_detail = Gtk.Label(label="Durum: Kontrol ediliyor...", xalign=0.0)
        self.bat_status_detail.add_css_class("aether-muted")
        bat_box.append(self.bat_status_detail)
        asus_only_box.append(bat_box)
        asus_card.append(asus_only_box)

        # Universal Linux Power + Hardware Summary block (shown when asusctl is absent)
        if not prof.has_asusctl:
            gen_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            gen_box.append(self._make_sublabel("Sistem Güç Profili (powerprofilesctl)"))
            pwr_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            pwr_row.set_homogeneous(True)
            for pid, plbl in (("power-saver", "Güç Tasarrufu"), ("balanced", "Dengeli"), ("performance", "Performans")):
                b = Gtk.Button(label=plbl)
                b.add_css_class("aether-ghost-btn")
                b.set_cursor_from_name("pointer")
                b.connect("clicked", lambda _btn, k=pid: self._run_hw(lambda: set_power_profile(k), f"Güç: {k}"))
                self._pwr_buttons[pid] = b
                pwr_row.append(b)
            gen_box.append(pwr_row)

            hw_summary = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            hw_summary.add_css_class("aether-card-subtle")
            vram_s = f"{prof.gpu_vram_gb} GB VRAM" if prof.gpu_vram_gb > 0 else "Paylaşımlı"
            for k, v in (
                ("Cihaz & Masaüstü", f"{prof.device_model} ({prof.desktop.upper()})"),
                ("İşlemci", f"{prof.cpu_name} • {prof.cpu_cores} Çekirdek"),
                ("Ekran Kartı", f"{prof.gpu_name} ({vram_s})"),
                ("Panel", f"{prof.native_res} @ {prof.max_hz} Hz ({prof.monitor_name})"),
            ):
                r = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                kl = Gtk.Label(label=k, xalign=0.0)
                kl.add_css_class("aether-muted")
                kl.set_size_request(120, -1)
                vl = Gtk.Label(label=v, xalign=0.0)
                vl.add_css_class("aether-mode-title")
                vl.set_hexpand(True)
                vl.set_ellipsize(Pango.EllipsizeMode.END)
                r.append(kl)
                r.append(vl)
                hw_summary.append(r)
            gen_box.append(hw_summary)
            asus_card.append(gen_box)

        armoury_row.append(asus_card)

        # Right Card: Cooling, Auto-Game Scenario Profiles, CachyOS SCX & Quick Toggles
        right_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9)
        right_card.add_css_class("aether-card")

        r_title = Gtk.Label(label="Soğutma, Otomatik Senaryo & SCX", xalign=0.0)
        r_title.add_css_class("aether-section-title")
        right_card.append(r_title)

        # Dual Fan + Battery Readout Strip
        fan_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        fan_box.set_homogeneous(True)
        self.cpu_fan_lbl = self._make_stat_tile(fan_box, "CPU FAN", "— RPM")
        self.gpu_fan_lbl = self._make_stat_tile(fan_box, "GPU / SİSTEM FAN", "— RPM")
        self.bat_stat_lbl = self._make_stat_tile(fan_box, "BATARYA" if prof.has_battery else "GÜÇ KİPİ", "—")
        right_card.append(fan_box)

        # Auto-Game Scenario Profiles Card
        auto_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        auto_box.add_css_class("aether-card-subtle")
        self.auto_game_pill = Gtk.Label(label="Oyun Bekleniyor (Masaüstü)")
        self.auto_game_pill.add_css_class("aether-pill")
        self.auto_game_pill.set_halign(Gtk.Align.START)

        self.auto_switch = Gtk.Switch()
        self.auto_switch.set_active(config.auto_profile_enabled)
        self.auto_switch.connect("state-set", self._handle_auto_profile)
        auto_box.append(
            self._make_toggle_row(
                "Otomatik Oyun Algılama (Scenario Profiles)",
                "Oyun açılınca otomatik Performans + SCX'e geçer, kapanınca geri döner",
                self.auto_switch,
            )
        )
        auto_box.append(self.auto_game_pill)
        right_card.append(auto_box)

        # SCX Gaming Scheduler Selector
        right_card.append(self._make_sublabel("SCX Çekirdek Zamanlayıcısı (CachyOS / sched_ext)"))
        scx_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        scx_row.set_homogeneous(True)
        for sid, label in (("off", "Kapalı"), ("lavd", "LAVD (Oyun)"), ("bpfland", "BPFLand"), ("rusty", "Rusty")):
            b = Gtk.Button(label=label)
            b.add_css_class("aether-ghost-btn")
            b.set_cursor_from_name("pointer")
            b.connect("clicked", lambda _btn, k=sid: self._click_scx(k))
            self._scx_buttons[sid] = b
            scx_row.append(b)
        right_card.append(scx_row)

        # Dynamic Panel Hz Quick Row (hidden if monitor only reports a single Hz)
        disp_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        disp_row.set_homogeneous(True)
        b_hi = Gtk.Button(label=f"{prof.max_hz} Hz Oyun")
        b_hi.add_css_class("aether-ghost-btn")
        b_hi.set_cursor_from_name("pointer")
        b_hi.connect("clicked", lambda _b, hz=prof.max_hz: self._click_hz(hz))
        b_lo = Gtk.Button(label=f"{prof.low_hz} Hz Tasarruf")
        b_lo.add_css_class("aether-ghost-btn")
        b_lo.set_cursor_from_name("pointer")
        b_lo.connect("clicked", lambda _b, hz=prof.low_hz: self._click_hz(hz))
        self._hz_buttons[prof.max_hz] = b_hi
        self._hz_buttons[prof.low_hz] = b_lo
        disp_row.append(b_hi)
        disp_row.append(b_lo)
        disp_row.set_visible(prof.max_hz != prof.low_hz)
        self.disp_row = disp_row
        right_card.append(disp_row)

        self.od_switch = Gtk.Switch()
        self.od_switch.set_active(True)
        self.od_switch.connect("state-set", self._handle_overdrive)
        od_row_widget = self._make_toggle_row(
            "Panel Overdrive",
            "Ekran tepki süresini hızlandırır",
            self.od_switch,
        )
        od_row_widget.set_visible(prof.has_asusctl)
        right_card.append(od_row_widget)

        self.enchant_switch = Gtk.Switch()
        self.enchant_switch.set_active(config.enchant_enabled)
        self.enchant_switch.connect("state-set", self._handle_enchant_toggle)
        right_card.append(
            self._make_toggle_row(
                "Enchant Görsel Kalite",
                f"Seviye {config.enchant_level} • AA: {config.anti_aliasing.upper()}",
                self.enchant_switch,
            )
        )

        self.mango_switch = Gtk.Switch()
        self.mango_switch.set_active(config.mangohud_enabled)
        self.mango_switch.connect("state-set", self._handle_mango_toggle)
        right_card.append(
            self._make_toggle_row(
                "MangoHud FPS & Telemetri",
                "Oyunlarda hafif FPS & frame-time göstergesi",
                self.mango_switch,
            )
        )

        armoury_row.append(right_card)
        root.append(armoury_row)

        # --- Section 3: Active Steam Launch Preview ---
        launch_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        launch_card.add_css_class("aether-card-subtle")

        l_top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        l_title = Gtk.Label(label="AKTİF STEAM BAŞLATMA PARAMETRESİ (TÜM KATMANLAR DAHİL)", xalign=0.0)
        l_title.add_css_class("aether-metric-title")
        l_title.set_hexpand(True)

        self.copy_btn = Gtk.Button(label="Kopyala")
        self.copy_btn.add_css_class("aether-ghost-btn")
        self.copy_btn.set_cursor_from_name("pointer")
        self.copy_btn.connect("clicked", self._copy_launch_cmd)

        l_top.append(l_title)
        l_top.append(self.copy_btn)
        launch_card.append(l_top)

        self.launch_lbl = Gtk.Label(label="", xalign=0.0)
        self.launch_lbl.set_selectable(True)
        self.launch_lbl.set_wrap(True)
        self.launch_lbl.set_wrap_mode(Pango.WrapMode.CHAR)
        self.launch_lbl.set_max_width_chars(60)
        self.launch_lbl.add_css_class("aether-muted")
        launch_card.append(self.launch_lbl)

        root.append(launch_card)

        self.set_child(root)
        self.sync_state(config.active_mode)

    @staticmethod
    def _make_sublabel(text: str) -> Gtk.Label:
        lbl = Gtk.Label(label=text, xalign=0.0)
        lbl.add_css_class("aether-muted")
        return lbl

    @staticmethod
    def _make_stat_tile(parent: Gtk.Box, title: str, value: str) -> Gtk.Label:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        box.add_css_class("aether-card-subtle")
        t = Gtk.Label(label=title, xalign=0.0)
        t.add_css_class("aether-metric-title")
        v = Gtk.Label(label=value, xalign=0.0)
        v.add_css_class("aether-section-title")
        box.append(t)
        box.append(v)
        parent.append(box)
        return v

    @staticmethod
    def _make_toggle_row(title: str, desc: str, switch: Gtk.Switch) -> Gtk.Box:
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        row.set_valign(Gtk.Align.CENTER)
        text_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        text_box.set_hexpand(True)

        lbl_t = Gtk.Label(label=title, xalign=0.0)
        lbl_t.add_css_class("aether-mode-title")
        lbl_d = Gtk.Label(label=desc, xalign=0.0)
        lbl_d.add_css_class("aether-muted")
        lbl_d.set_wrap(True)

        text_box.append(lbl_t)
        text_box.append(lbl_d)
        switch.set_valign(Gtk.Align.CENTER)
        row.append(text_box)
        row.append(switch)
        return row

    def _run_hw(self, fn: Callable[[], tuple[bool, str]], ok_label: str) -> None:
        def _worker() -> None:
            ok, msg = fn()
            txt = ok_label if ok else f"Hata: {msg[:38]}"
            GLib.idle_add(lambda: (self._on_hardware_changed(txt), False)[1])

        threading.Thread(target=_worker, daemon=True).start()

    def _select_bat_limit(self, pct: int) -> None:
        self._bypass_active = False
        self._prev_bat_limit = pct
        self._run_hw(lambda: set_battery_limit(pct), f"Pil Limiti: %{pct}")

    def _toggle_bypass(self) -> None:
        turning_on = not self._bypass_active
        if turning_on:
            if self._cur_bat_limit in (60, 80, 100) and (self._cur_bat_pct is None or self._cur_bat_limit > self._cur_bat_pct):
                self._prev_bat_limit = self._cur_bat_limit
            else:
                self._prev_bat_limit = 100
            self._bypass_active = True
            self._run_hw(lambda: set_battery_bypass(True), "Direkt AC: AÇIK")
        else:
            restore = self._prev_bat_limit
            if self._cur_bat_pct is not None and restore <= self._cur_bat_pct:
                restore = 100
            self._bypass_active = False
            self._run_hw(
                lambda: set_battery_bypass(False, restore_limit=restore),
                f"Direkt AC Kapalı (Limit %{restore})",
            )

    def _click_fan_curve(self, preset_id: str) -> None:
        self._config.fan_curve_preset = preset_id
        self._on_config_changed()
        self._sync_asus_extras()
        prof = self._cur_asus_profile if self._cur_asus_profile in ("Quiet", "Balanced", "Performance") else "Performance"
        self._run_hw(
            lambda: apply_fan_curve_preset(preset_id, profile=prof),
            f"Fan Eğrisi: {FAN_CURVE_PRESETS[preset_id]['label']}",
        )

    def _click_aura(self, effect: str | None = None, color: str | None = None) -> None:
        if effect is not None:
            self._config.aura_effect = effect
        if color is not None:
            self._config.aura_color = color
        self._on_config_changed()
        self._sync_asus_extras()
        fx = self._config.aura_effect
        col = self._config.aura_color
        self._run_hw(lambda: apply_aura_effect(fx, col), f"Aura RGB: {fx}")

    def _click_scx(self, sched_id: str) -> None:
        if sched_id != "off":
            self._config.scx_gaming_scheduler = sched_id

        def _worker() -> None:
            ok, msg = set_scx_scheduler(sched_id != "off", sched_id if sched_id != "off" else "lavd")
            txt = f"SCX: {'Kapalı' if sched_id == 'off' else 'scx_' + sched_id}" if ok else msg[:48]
            GLib.idle_add(lambda: (self._on_hardware_changed(txt), False)[1])

        threading.Thread(target=_worker, daemon=True).start()

    def _handle_auto_profile(self, _sw: Gtk.Switch, state: bool) -> bool:
        if not self._syncing_switches:
            self._config.auto_profile_enabled = state
            self._on_config_changed()
        return False

    def _handle_overdrive(self, _sw: Gtk.Switch, state: bool) -> bool:
        if not self._syncing_switches:
            self._run_hw(
                lambda: set_panel_overdrive(state),
                f"Panel Overdrive: {'Açık' if state else 'Kapalı'}",
            )
        return False

    def _install_perms(self, _btn: Gtk.Button) -> None:
        self.perm_btn.set_sensitive(False)
        self.perm_btn.set_label("Kuruluyor...")

        def _done(ok: bool, msg: str) -> None:
            self.perm_btn.set_sensitive(True)
            self.perm_btn.set_label("İzinleri Kur (1 Kez)")
            self.status_lbl.set_text(msg[:52])
            if ok:
                self.perm_banner.set_visible(False)

        install_permissions_async(_done)

    def _handle_enchant_toggle(self, _sw: Gtk.Switch, state: bool) -> bool:
        if not self._syncing_switches:
            self._on_toggle_enchant(state)
            self._refresh_launch_preview()
        return False

    def _handle_mango_toggle(self, _sw: Gtk.Switch, state: bool) -> bool:
        if not self._syncing_switches:
            self._on_toggle_mangohud(state)
            self._refresh_launch_preview()
        return False

    def _copy_launch_cmd(self, _btn: Gtk.Button) -> None:
        display = Gdk.Display.get_default()
        if display:
            display.get_clipboard().set(self.launch_lbl.get_text())
            self.copy_btn.set_label("Kopyalandı ✓")

    def _refresh_launch_preview(self) -> None:
        mode = PERFORMANCE_MODES.get(self._config.active_mode, PERFORMANCE_MODES["default"])
        env: dict[str, str] = {}
        env.update(mode.env_vars)
        env.update(
            build_dlss_env(
                dlss_version=self._config.dlss_version,
                dlss_quality=self._config.dlss_quality,
                frame_gen=self._config.dlss_frame_gen,
                optiscaler=self._config.optiscaler_enabled,
                dll_overrides=self._config.dll_overrides,
            )
        )
        env.update(
            build_enchant_and_fps_env(
                enchant_enabled=self._config.enchant_enabled,
                enchant_level=self._config.enchant_level,
                sharpness=self._config.enchant_sharpness,
                vibrance=self._config.enchant_vibrance,
                preset=self._config.enchant_preset,
                anti_aliasing=self._config.anti_aliasing,
                anisotropic=self._config.anisotropic_filtering,
                tonemapping=self._config.tonemapping_enabled,
                debanding=self._config.debanding_enabled,
                reflex_mode=self._config.reflex_mode,
                fps_limit=self._config.fps_limit,
                shader_cache_boost=self._config.shader_cache_boost,
                engine_light=self._config.engine_light_profile,
            )
        )
        if self._config.mangohud_enabled:
            env["MANGOHUD"] = "1"
        parts = [f"{k}={v}" for k, v in env.items()]
        if mode.use_gamemode:
            parts.append("gamemoderun")
        gs = build_gamescope_prefix(self._config.resolution_scale)
        if gs:
            parts.extend(gs)
        elif mode.id == "low_fps":
            nw, nh = (self._sys_profile.native_res.split("x") + ["1080"])[:2]
            parts.append(f"gamescope -w 1280 -h 720 -W {nw} -H {nh} -F fsr -f --")
        parts.append("%command%")
        self.launch_lbl.set_text(" ".join(parts))
        self.copy_btn.set_label("Kopyala")

    def _click_hz(self, hz: int) -> None:
        self._sync_hz_buttons(hz)
        self._run_hw(lambda: set_refresh_rate(hz), f"Panel: {hz} Hz")

    def _sync_hz_buttons(self, active_hz: int) -> None:
        for hval, btn in self._hz_buttons.items():
            if hval == active_hz:
                btn.add_css_class("aether-action-btn")
                btn.remove_css_class("aether-ghost-btn")
            else:
                btn.remove_css_class("aether-action-btn")
                btn.add_css_class("aether-ghost-btn")

    def _refresh_hz_async(self) -> None:
        def _w() -> None:
            info = get_display_info()
            hz = int(info.get("refresh_hz") or 0)
            if hz > 0:
                GLib.idle_add(lambda: (self._sync_hz_buttons(hz), False)[1])

        threading.Thread(target=_w, daemon=True).start()

    def _sync_asus_extras(self) -> None:
        for fid, b in self._fan_curve_buttons.items():
            if fid == self._config.fan_curve_preset:
                b.add_css_class("aether-action-btn")
                b.remove_css_class("aether-ghost-btn")
            else:
                b.remove_css_class("aether-action-btn")
                b.add_css_class("aether-ghost-btn")
        for fx_id, b in self._aura_fx_buttons.items():
            if fx_id == self._config.aura_effect:
                b.add_css_class("aether-action-btn")
                b.remove_css_class("aether-ghost-btn")
            else:
                b.remove_css_class("aether-action-btn")
                b.add_css_class("aether-ghost-btn")
        for hx, b in self._aura_swatch_buttons.items():
            b.add_css_class("selected") if hx == self._config.aura_color else b.remove_css_class("selected")

    def set_detected_game_label(self, game_name: str | None) -> None:
        if game_name:
            self.auto_game_pill.set_text(f"Oyun Algılandı: {game_name} (Otomatik Aktif)")
            self.auto_game_pill.add_css_class("aether-pill-accent2")
        else:
            self.auto_game_pill.set_text("Oyun Bekleniyor (Masaüstü)")
            self.auto_game_pill.remove_css_class("aether-pill-accent2")

    def sync_state(self, active_mode: str, status_text: str | None = None) -> None:
        for mid, btn in self._mode_buttons.items():
            btn.add_css_class("selected") if mid == active_mode else btn.remove_css_class("selected")
        if status_text:
            self.status_lbl.set_text(status_text)
        else:
            mode = PERFORMANCE_MODES.get(active_mode, PERFORMANCE_MODES["default"])
            self.status_lbl.set_text(f"Aktif: {mode.title}")
        self.perm_banner.set_visible(not are_permissions_installed())
        self._sync_asus_extras()
        self._refresh_hz_async()
        self._refresh_launch_preview()

    def update_metrics(self, m: SystemMetrics) -> None:
        self._cur_asus_profile = m.asus_profile
        self._cur_bat_pct = m.battery_percent
        self._cur_bat_limit = m.battery_limit
        self.cpu_fan_lbl.set_text(f"{m.cpu_fan_rpm} RPM" if m.cpu_fan_rpm is not None else "— RPM")
        self.gpu_fan_lbl.set_text(f"{m.gpu_fan_rpm} RPM" if m.gpu_fan_rpm is not None else "— RPM")
        if self._sys_profile.has_battery:
            self.bat_stat_lbl.set_text(f"%{m.battery_percent}" if m.battery_percent is not None else "—%")
        else:
            self.bat_stat_lbl.set_text(m.power_profile.capitalize())
        if m.gpu_mux_mode:
            self.mux_pill.set_text(f"MUX: {m.gpu_mux_mode}")

        for pid, btn in self._pwr_buttons.items():
            if pid.lower() == m.power_profile.lower():
                btn.add_css_class("aether-action-btn")
                btn.remove_css_class("aether-ghost-btn")
            else:
                btn.remove_css_class("aether-action-btn")
                btn.add_css_class("aether-ghost-btn")

        for prof, btn in self._asus_buttons.items():
            if prof.lower() == m.asus_profile.lower():
                btn.add_css_class("aether-action-btn")
                btn.remove_css_class("aether-ghost-btn")
            else:
                btn.remove_css_class("aether-action-btn")
                btn.add_css_class("aether-ghost-btn")

        holding = (
            m.battery_status.lower() == "not charging"
            and m.battery_percent is not None
            and m.battery_limit <= m.battery_percent
        )
        self._bypass_active = holding
        if holding:
            self.bypass_btn.set_label("Direkt AC: AÇIK ✓")
            self.bypass_btn.add_css_class("aether-action-btn")
            self.bypass_btn.remove_css_class("aether-ghost-btn")
            self.bat_status_detail.set_text(
                f"Durum: Direkt AC AÇIK (%{m.battery_percent}'de sabit • adaptörden besleniyor)"
            )
        else:
            self.bypass_btn.set_label("Direkt AC: Kapalı")
            self.bypass_btn.remove_css_class("aether-action-btn")
            self.bypass_btn.add_css_class("aether-ghost-btn")
            st_map = {
                "charging": "Şarj Oluyor",
                "full": "Tam Dolu",
                "discharging": "Pilde Kullanılıyor",
                "not charging": "Şarj Limiti Aktif",
            }
            st_tr = st_map.get(m.battery_status.lower(), m.battery_status or "Bilinmiyor")
            pct_str = f"%{m.battery_percent}" if m.battery_percent is not None else "—%"
            self.bat_status_detail.set_text(
                f"Durum: {st_tr} ({pct_str} • Limit %{m.battery_limit})"
            )

        for pct, btn in self._bat_buttons.items():
            if not holding and abs(m.battery_limit - pct) <= 5:
                btn.add_css_class("aether-action-btn")
                btn.remove_css_class("aether-ghost-btn")
            else:
                btn.remove_css_class("aether-action-btn")
                btn.add_css_class("aether-ghost-btn")

        for lvl, btn in self._kbd_buttons.items():
            if lvl == m.kbd_brightness.lower():
                btn.add_css_class("aether-action-btn")
                btn.remove_css_class("aether-ghost-btn")
            else:
                btn.remove_css_class("aether-action-btn")
                btn.add_css_class("aether-ghost-btn")

        scx_low = m.scx_scheduler.lower()
        for sid, btn in self._scx_buttons.items():
            active = (sid == "off" and "kapal" in scx_low) or (sid != "off" and sid in scx_low)
            if active:
                btn.add_css_class("aether-action-btn")
                btn.remove_css_class("aether-ghost-btn")
            else:
                btn.remove_css_class("aether-action-btn")
                btn.add_css_class("aether-ghost-btn")

        self._syncing_switches = True
        self.od_switch.set_active(m.panel_overdrive)
        self._syncing_switches = False
