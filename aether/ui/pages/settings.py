"""Settings (Ayarlar) page: Appearance & Theme Studio (OLED, White, Glass, ROG, etc.),
Polkit Permissions, Tray, Shader Cache Cleaner, Polling & Tools.
"""

from __future__ import annotations

import threading
from typing import Callable

from gi.repository import GLib, Gtk

from aether.cleaner import clear_shader_caches, scan_shader_caches
from aether.config import AetherConfig
from aether.performance import check_system_tools
from aether.permissions import (
    POLKIT_RULE_PATH,
    are_permissions_installed,
    install_permissions_async,
)
from aether.theme import (
    ACCENT_PRESETS,
    BUILTIN_THEME_ORDER,
    BUILTIN_THEMES,
    ThemeInfo,
    ThemeManager,
    list_available_themes,
)


class SettingsPage(Gtk.ScrolledWindow):
    def __init__(
        self,
        config: AetherConfig,
        theme_manager: ThemeManager,
        on_config_changed: Callable[[], None],
        on_open_sys_check: Callable[[], None] | None = None,
    ) -> None:
        super().__init__()
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.set_vexpand(True)

        self._config = config
        self._theme_manager = theme_manager
        self._on_config_changed = on_config_changed
        self._themes = list_available_themes()

        self._theme_btns: dict[str, Gtk.Button] = {}
        self._accent_btns: dict[str, Gtk.Button] = {}
        self._round_btns: dict[int, Gtk.Button] = {}
        self._hud_pos_btns: dict[str, Gtk.Button] = {}
        self._syncing = False

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        root.set_margin_top(2)
        root.set_margin_bottom(14)

        # --- Card 1: Appearance & Built-in Theme Studio ---
        theme_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        theme_card.add_css_class("aether-card-hero")

        t_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        t_title = Gtk.Label(label="Görünüm & Tema Stüdyosu", xalign=0.0)
        t_title.add_css_class("aether-section-title")
        t_title.set_hexpand(True)

        self.active_theme_pill = Gtk.Label(label=theme_manager.current.label)
        self.active_theme_pill.add_css_class("aether-pill")

        t_hdr.append(t_title)
        t_hdr.append(self.active_theme_pill)
        theme_card.append(t_hdr)

        # 8 Built-in Theme Cards (System, True OLED, Saf Beyaz, Şeffaf Cam, ROG Crimson, Nord, Zümrüt, Altın)
        theme_flow = Gtk.FlowBox()
        theme_flow.set_selection_mode(Gtk.SelectionMode.NONE)
        theme_flow.set_homogeneous(True)
        theme_flow.set_row_spacing(8)
        theme_flow.set_column_spacing(8)
        theme_flow.set_min_children_per_line(2)
        theme_flow.set_max_children_per_line(4)

        for tid in BUILTIN_THEME_ORDER:
            spec = BUILTIN_THEMES[tid]
            cols = spec["colors"]
            btn = Gtk.Button()
            btn.add_css_class("aether-mode-btn")
            btn.set_cursor_from_name("pointer")

            bx = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)

            # 3 mini color preview dots (bg, surface, accent)
            dots = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=3)
            for c_val in (cols["wb-bg"], cols["wb-surface"], cols["wb-accent"]):
                dot = Gtk.Box()
                dot.set_size_request(11, 11)
                dot.set_valign(Gtk.Align.CENTER)
                prov = Gtk.CssProvider()
                prov.load_from_data(
                    f"box {{ background: {c_val}; border-radius: 99px; border: 1px solid rgba(128,128,128,0.45); }}".encode()
                )
                dot.get_style_context().add_provider(prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
                dots.append(dot)

            lbl = Gtk.Label(label=str(spec["label"]), xalign=0.0)
            lbl.add_css_class("aether-mode-title")
            lbl.set_hexpand(True)
            top.append(dots)
            top.append(lbl)

            desc = Gtk.Label(label=str(spec["desc"]), xalign=0.0)
            desc.add_css_class("aether-muted")
            desc.set_wrap(True)

            bx.append(top)
            bx.append(desc)
            btn.set_child(bx)
            btn.connect("clicked", lambda _b, k=tid: self._select_builtin_theme(k))
            self._theme_btns[tid] = btn
            theme_flow.append(btn)

        theme_card.append(theme_flow)

        # Opacity + Accent Color Row
        op_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        op_lbl = Gtk.Label(label="Pencere & HUD Saydamlığı:", xalign=0.0)
        op_lbl.add_css_class("aether-mode-title")
        self.opacity_pill = Gtk.Label(label=f"%{int(round(config.ui_opacity * 100))}")
        self.opacity_pill.add_css_class("aether-pill")
        self.opacity_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 55, 100, 2)
        self.opacity_scale.set_value(int(round(config.ui_opacity * 100)))
        self.opacity_scale.set_hexpand(True)
        self.opacity_scale.connect("value-changed", self._on_opacity_changed)
        op_row.append(op_lbl)
        op_row.append(self.opacity_scale)
        op_row.append(self.opacity_pill)
        theme_card.append(op_row)

        # Accent Color Swatches
        acc_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        acc_lbl = Gtk.Label(label="Vurgu Rengi:", xalign=0.0)
        acc_lbl.add_css_class("aether-mode-title")
        acc_row.append(acc_lbl)
        for hx, cname in ACCENT_PRESETS:
            b = Gtk.Button()
            b.set_tooltip_text(cname)
            b.set_cursor_from_name("pointer")
            if hx == "":
                b.set_label("Oto")
                b.add_css_class("aether-ghost-btn")
            else:
                b.add_css_class("aether-swatch-btn")
                prov = Gtk.CssProvider()
                prov.load_from_data(f"button {{ background: {hx}; }}".encode())
                b.get_style_context().add_provider(prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            b.connect("clicked", lambda _btn, c=hx: self._select_accent(c))
            self._accent_btns[hx] = b
            acc_row.append(b)
        theme_card.append(acc_row)

        # Rounding + Compact + HUD Position Row
        style_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)

        r_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        r_lbl = Gtk.Label(label="Köşeler:", xalign=0.0)
        r_lbl.add_css_class("aether-muted")
        r_box.append(r_lbl)
        for rv, rtxt in ((4, "Keskin"), (8, "Modern"), (14, "Yumuşak")):
            b = Gtk.Button(label=rtxt)
            b.add_css_class("aether-ghost-btn")
            b.set_cursor_from_name("pointer")
            b.connect("clicked", lambda _btn, val=rv: self._select_rounding(val))
            self._round_btns[rv] = b
            r_box.append(b)

        hp_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        hp_lbl = Gtk.Label(label="HUD Konumu:", xalign=0.0)
        hp_lbl.add_css_class("aether-muted")
        hp_box.append(hp_lbl)
        for pid, ptxt in (("top-center", "Üst Orta"), ("top-left", "Sol Üst"), ("top-right", "Sağ Üst"), ("bottom-center", "Alt Orta")):
            b = Gtk.Button(label=ptxt)
            b.add_css_class("aether-ghost-btn")
            b.set_cursor_from_name("pointer")
            b.connect("clicked", lambda _btn, val=pid: self._select_hud_pos(val))
            self._hud_pos_btns[pid] = b
            hp_box.append(b)

        comp_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        comp_box.set_hexpand(True)
        comp_box.set_halign(Gtk.Align.END)
        c_lbl = Gtk.Label(label="Kompakt:", xalign=0.0)
        c_lbl.add_css_class("aether-muted")
        self.compact_switch = Gtk.Switch()
        self.compact_switch.set_active(config.ui_compact)
        self.compact_switch.set_valign(Gtk.Align.CENTER)
        self.compact_switch.connect("state-set", self._on_compact_toggle)
        comp_box.append(c_lbl)
        comp_box.append(self.compact_switch)

        style_row.append(r_box)
        style_row.append(hp_box)
        style_row.append(comp_box)
        theme_card.append(style_row)

        # Optional Hyprland Themes Quick Row
        if self._themes:
            h_lbl = Gtk.Label(label="Özel Paletler (Hyprland Tema Koleksiyonun)", xalign=0.0)
            h_lbl.add_css_class("aether-muted")
            theme_card.append(h_lbl)
            flow = Gtk.FlowBox()
            flow.set_selection_mode(Gtk.SelectionMode.NONE)
            flow.set_row_spacing(6)
            flow.set_column_spacing(6)
            flow.set_max_children_per_line(6)
            for name, label in self._themes:
                b = Gtk.Button(label=label.split("(")[0].strip())
                b.add_css_class("aether-ghost-btn")
                b.set_cursor_from_name("pointer")
                b.connect("clicked", lambda _btn, n=name: self._select_hypr_palette(n))
                flow.append(b)
            theme_card.append(flow)

        root.append(theme_card)

        # --- Card 2: One-Time Passwordless Hardware Permissions ---
        perm_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        perm_card.add_css_class("aether-card")

        p_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        p_title = Gtk.Label(label="Yönetici & Şifresiz Donanım İzinleri (Polkit)", xalign=0.0)
        p_title.add_css_class("aether-section-title")
        p_title.set_hexpand(True)

        self.perm_badge = Gtk.Label(label="")
        self.perm_badge.add_css_class("aether-pill")
        p_hdr.append(p_title)
        p_hdr.append(self.perm_badge)
        perm_card.append(p_hdr)

        p_act_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.perm_status_lbl = Gtk.Label(label="", xalign=0.0)
        self.perm_status_lbl.add_css_class("aether-muted")
        self.perm_status_lbl.set_hexpand(True)

        self.perm_btn = Gtk.Button(label="İzinleri Tek Seferlik Kur")
        self.perm_btn.add_css_class("aether-action-btn")
        self.perm_btn.set_cursor_from_name("pointer")
        self.perm_btn.connect("clicked", self._on_install_perms)

        p_act_row.append(self.perm_status_lbl)
        p_act_row.append(self.perm_btn)
        perm_card.append(p_act_row)
        root.append(perm_card)

        # --- Card 3: System Tray & Background Mode ---
        tray_card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        tray_card.add_css_class("aether-card")
        t_txt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        t_txt.set_hexpand(True)
        tr_t = Gtk.Label(label="Sistem Tepsisinde (Tray) Arka Planda Çalış", xalign=0.0)
        tr_t.add_css_class("aether-mode-title")
        tr_d = Gtk.Label(
            label="Pencere kapatıldığında (X) Aether kapanmaz, KDE sistem tepsisinde bekleyip Otomatik Oyun Algılama'yı sürdürür.",
            xalign=0.0,
        )
        tr_d.add_css_class("aether-muted")
        tr_d.set_wrap(True)
        t_txt.append(tr_t)
        t_txt.append(tr_d)

        self.tray_switch = Gtk.Switch()
        self.tray_switch.set_active(config.minimize_to_tray)
        self.tray_switch.set_valign(Gtk.Align.CENTER)
        self.tray_switch.connect("state-set", self._on_tray_toggle)
        tray_card.append(t_txt)
        tray_card.append(self.tray_switch)
        root.append(tray_card)

        # --- Card 4: Shader Cache Cleaner ---
        cache_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        cache_card.add_css_class("aether-card")

        c_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        c_title = Gtk.Label(label="Shader Önbellek Temizleyici (NVIDIA / Mesa / Steam)", xalign=0.0)
        c_title.add_css_class("aether-section-title")
        c_title.set_hexpand(True)

        self.cache_refresh_btn = Gtk.Button(label="Tara")
        self.cache_refresh_btn.add_css_class("aether-ghost-btn")
        self.cache_refresh_btn.set_cursor_from_name("pointer")
        self.cache_refresh_btn.connect("clicked", lambda _b: self._scan_caches_async())

        self.cache_clean_btn = Gtk.Button(label="Önbellekleri Temizle")
        self.cache_clean_btn.add_css_class("aether-action-btn")
        self.cache_clean_btn.set_cursor_from_name("pointer")
        self.cache_clean_btn.connect("clicked", self._clean_caches)

        c_hdr.append(c_title)
        c_hdr.append(self.cache_refresh_btn)
        c_hdr.append(self.cache_clean_btn)
        cache_card.append(c_hdr)

        self.cache_list_lbl = Gtk.Label(label="Önbellek boyutları taranıyor...", xalign=0.0)
        self.cache_list_lbl.add_css_class("aether-muted")
        self.cache_list_lbl.set_wrap(True)
        cache_card.append(self.cache_list_lbl)
        root.append(cache_card)

        # --- Card 5: Telemetry Refresh Rate ---
        poll_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        poll_card.add_css_class("aether-card")

        p2_title = Gtk.Label(label="Telemetri Yenileme Hızı", xalign=0.0)
        p2_title.add_css_class("aether-section-title")
        poll_card.append(p2_title)

        p_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._poll_btns: dict[int, Gtk.Button] = {}
        for ms, text in ((500, "0.5 sn (Hızlı)"), (1000, "1.0 sn (Önerilen)"), (2000, "2.0 sn (Hafif)")):
            b = Gtk.Button(label=text)
            b.set_cursor_from_name("pointer")
            b.connect("clicked", lambda _btn, v=ms: self._set_poll(v))
            self._poll_btns[ms] = b
            p_row.append(b)
        poll_card.append(p_row)
        root.append(poll_card)

        # --- Card 6: System Tools Check ---
        from aether.sysinfo import get_system_profile
        prof = get_system_profile()
        tools_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        tools_card.add_css_class("aether-card")

        tools_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        tools_title = Gtk.Label(label=f"{prof.distro_name} Sistem Araçları Durumu", xalign=0.0)
        tools_title.add_css_class("aether-section-title")
        tools_title.set_hexpand(True)
        tools_hdr.append(tools_title)

        if on_open_sys_check is not None:
            wiz_btn = Gtk.Button(label="Sistem & Bağımlılık Kontrolünü Aç")
            wiz_btn.add_css_class("aether-action-btn")
            wiz_btn.set_cursor_from_name("pointer")
            wiz_btn.connect("clicked", lambda _b: on_open_sys_check())
            tools_hdr.append(wiz_btn)

        tools_card.append(tools_hdr)

        for tool_name, desc, installed in check_system_tools():
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            name_lbl = Gtk.Label(label=tool_name, xalign=0.0)
            name_lbl.add_css_class("aether-mode-title")
            name_lbl.set_size_request(140, -1)

            desc_lbl = Gtk.Label(label=desc, xalign=0.0)
            desc_lbl.add_css_class("aether-muted")
            desc_lbl.set_hexpand(True)

            badge = Gtk.Label(label="Kurulu" if installed else "Eksik")
            badge.add_css_class("aether-pill")
            if not installed:
                badge.add_css_class("aether-pill-warn")

            row.append(name_lbl)
            row.append(desc_lbl)
            row.append(badge)
            tools_card.append(row)

        root.append(tools_card)
        self.set_child(root)
        self._sync_appearance_ui()
        self._sync_poll_buttons()
        self.refresh_permissions_ui()
        self._scan_caches_async()

    def _select_builtin_theme(self, tid: str) -> None:
        self._config.ui_theme = tid
        self._config.ui_opacity = float(BUILTIN_THEMES[tid].get("default_alpha", 1.0))
        self._syncing = True
        self.opacity_scale.set_value(int(round(self._config.ui_opacity * 100)))
        self._syncing = False
        self.opacity_pill.set_text(f"%{int(round(self._config.ui_opacity * 100))}")
        self._apply_appearance()

    def _select_hypr_palette(self, name: str) -> None:
        self._config.ui_theme = f"hypr:{name}"
        self._config.ui_opacity = 0.98
        self._syncing = True
        self.opacity_scale.set_value(98)
        self._syncing = False
        self.opacity_pill.set_text("%98")
        self._apply_appearance()

    def _on_opacity_changed(self, scale: Gtk.Scale) -> None:
        if self._syncing:
            return
        pct = int(round(scale.get_value()))
        self._config.ui_opacity = round(pct / 100.0, 2)
        self.opacity_pill.set_text(f"%{pct}")
        self._apply_appearance()

    def _select_accent(self, hex_c: str) -> None:
        self._config.ui_accent_override = hex_c
        self._apply_appearance()

    def _select_rounding(self, val: int) -> None:
        self._config.ui_rounding = val
        self._apply_appearance()

    def _select_hud_pos(self, pos: str) -> None:
        self._config.hud_position = pos
        self._sync_appearance_ui()
        self._on_config_changed()

    def _on_compact_toggle(self, _sw: Gtk.Switch, state: bool) -> bool:
        if not self._syncing:
            self._config.ui_compact = state
            self._apply_appearance()
        return False

    def _apply_appearance(self) -> None:
        self._theme_manager.apply_from_config(self._config)
        self._sync_appearance_ui()
        self._on_config_changed()

    def _sync_appearance_ui(self) -> None:
        for tid, b in self._theme_btns.items():
            b.add_css_class("selected") if tid == self._config.ui_theme else b.remove_css_class("selected")
        for hx, b in self._accent_btns.items():
            b.add_css_class("selected") if hx == self._config.ui_accent_override else b.remove_css_class("selected")
        for rv, b in self._round_btns.items():
            if rv == self._config.ui_rounding:
                b.add_css_class("aether-action-btn")
                b.remove_css_class("aether-ghost-btn")
            else:
                b.remove_css_class("aether-action-btn")
                b.add_css_class("aether-ghost-btn")
        for pid, b in self._hud_pos_btns.items():
            if pid == self._config.hud_position:
                b.add_css_class("aether-action-btn")
                b.remove_css_class("aether-ghost-btn")
            else:
                b.remove_css_class("aether-action-btn")
                b.add_css_class("aether-ghost-btn")

    def _scan_caches_async(self) -> None:
        def _worker() -> None:
            items = scan_shader_caches()
            if not items:
                txt = "Önbellek klasörü bulunamadı."
            else:
                parts = [f"{it.name}: {it.size_mb:.1f} MB" for it in items]
                tot = sum(it.size_mb for it in items)
                txt = "  •  ".join(parts) + f"  (Toplam: {tot:.1f} MB)"
            GLib.idle_add(lambda: (self.cache_list_lbl.set_text(txt), False)[1])

        threading.Thread(target=_worker, daemon=True).start()

    def _clean_caches(self, _btn: Gtk.Button) -> None:
        self.cache_clean_btn.set_sensitive(False)

        def _worker() -> None:
            _ok, msg = clear_shader_caches()
            def _ui() -> bool:
                self.cache_clean_btn.set_sensitive(True)
                self.cache_list_lbl.set_text(msg)
                return False
            GLib.idle_add(_ui)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_tray_toggle(self, _sw: Gtk.Switch, state: bool) -> bool:
        self._config.minimize_to_tray = state
        self._on_config_changed()
        return False

    def refresh_permissions_ui(self) -> None:
        ok = are_permissions_installed()
        self.perm_badge.remove_css_class("aether-pill-warn")
        if ok:
            self.perm_badge.set_text("Aktif (Şifresiz)")
            self.perm_status_lbl.set_text(f"Kural kurulu: {POLKIT_RULE_PATH}")
            self.perm_btn.set_label("Yeniden Kur")
        else:
            self.perm_badge.set_text("Kurulmadı")
            self.perm_badge.add_css_class("aether-pill-warn")
            self.perm_status_lbl.set_text("Tek sefer şifre girerek SCX & Güç izinlerini kalıcı aç.")
            self.perm_btn.set_label("İzinleri Tek Seferlik Kur")

    def _on_install_perms(self, _btn: Gtk.Button) -> None:
        self.perm_btn.set_sensitive(False)
        self.perm_btn.set_label("Yetkilendirme Bekleniyor...")

        def _done(_ok: bool, msg: str) -> None:
            self.perm_btn.set_sensitive(True)
            self.perm_status_lbl.set_text(msg)
            self.refresh_permissions_ui()
            self._on_config_changed()

        install_permissions_async(_done)

    def _set_poll(self, ms: int) -> None:
        self._config.poll_interval_ms = ms
        self._sync_poll_buttons()
        self._on_config_changed()

    def _sync_poll_buttons(self) -> None:
        for ms, btn in self._poll_btns.items():
            if ms == self._config.poll_interval_ms:
                btn.add_css_class("aether-action-btn")
                btn.remove_css_class("aether-ghost-btn")
            else:
                btn.remove_css_class("aether-action-btn")
                btn.add_css_class("aether-ghost-btn")

    def on_theme_updated(self, info: ThemeInfo) -> None:
        self.active_theme_pill.set_text(info.label)
