"""HUD & Overlay page — In-game Layer-Shell HUD, KDE/Hyprland Shortcuts, and Live MangoHud Visual Editor."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Callable

from gi.repository import Gdk, Gtk

from aether.config import AetherConfig
from aether.desktop import (
    get_desktop_env,
    install_kde_hud_shortcut,
    is_kde_shortcut_installed,
)
from aether.mangohud import (
    POSITIONS,
    build_mangohud_preview_text,
    write_mangohud_config,
)
from aether.ui.crosshair import CROSSHAIR_COLORS, CROSSHAIR_STYLES

LAUNCH_SH = Path(__file__).resolve().parents[3] / "launch.sh"


class HudPage(Gtk.ScrolledWindow):
    def __init__(self, config: AetherConfig, on_changed: Callable[[], None] | None = None) -> None:
        super().__init__()
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.set_vexpand(True)
        self._config = config
        self._on_changed = on_changed
        self._pos_btns: dict[str, Gtk.Button] = {}
        self._font_btns: dict[int, Gtk.Button] = {}
        self._ch_style_btns: dict[str, Gtk.Button] = {}
        self._ch_swatch_btns: dict[str, Gtk.Button] = {}
        self._syncing = False

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        root.set_margin_top(2)
        root.set_margin_bottom(14)

        # --- Launch / Test HUD Card ---
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        card.add_css_class("aether-card")

        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        t_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        t_box.set_hexpand(True)
        title = Gtk.Label(label="Butonlu Oyun İçi HUD (Wayland Layer-Shell)", xalign=0.0)
        title.add_css_class("aether-section-title")
        sub = Gtk.Label(
            label="Hem KDE Plasma (KWin) hem Hyprland üzerinde tam ekran oyunların üstünde açılan, üstte 3'lü CPU/GPU/RAM göstergeli ve altta Kip/Enchant/GameVisual butonlu kontrol paneli.",
            xalign=0.0,
        )
        sub.add_css_class("aether-muted")
        sub.set_wrap(True)
        t_box.append(title)
        t_box.append(sub)

        test_btn = Gtk.Button(label="HUD'u Şimdi Aç")
        test_btn.add_css_class("aether-action-btn")
        test_btn.set_valign(Gtk.Align.CENTER)
        test_btn.set_cursor_from_name("pointer")
        test_btn.connect("clicked", self._launch_hud)

        hdr.append(t_box)
        hdr.append(test_btn)
        card.append(hdr)
        root.append(card)

        # --- Live MangoHud Visual Configurator Card ---
        mh_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        mh_card.add_css_class("aether-card-hero")

        mh_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        mh_title = Gtk.Label(label="Canlı MangoHud Düzenleyici (~/.config/MangoHud/MangoHud.conf)", xalign=0.0)
        mh_title.add_css_class("aether-section-title")
        mh_title.set_hexpand(True)
        mh_pill = Gtk.Label(label="Aç/Kapa: Sağ Shift + F12")
        mh_pill.add_css_class("aether-pill")
        mh_hdr.append(mh_title)
        mh_hdr.append(mh_pill)
        mh_card.append(mh_hdr)

        # Position Row
        pos_lbl = Gtk.Label(label="Ekran Konumu", xalign=0.0)
        pos_lbl.add_css_class("aether-muted")
        mh_card.append(pos_lbl)

        pos_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        pos_row.set_homogeneous(True)
        for pid, plbl in POSITIONS:
            b = Gtk.Button(label=plbl)
            b.add_css_class("aether-ghost-btn")
            b.set_cursor_from_name("pointer")
            b.connect("clicked", lambda _btn, k=pid: self._set_mh_attr("mangohud_position", k))
            self._pos_btns[pid] = b
            pos_row.append(b)
        mh_card.append(pos_row)

        # Metric Toggles + Font Size
        cols = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        cols.set_homogeneous(True)

        left_toggles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        for attr, lbl in (
            ("mangohud_horizontal", "Yatay Şerit Modu (Üst Bar)"),
            ("mangohud_show_fps", "Anlık FPS"),
            ("mangohud_show_1low", "%1 Low FPS"),
            ("mangohud_show_frametime", "Frame-Time Grafiği"),
        ):
            left_toggles.append(self._make_mh_switch(attr, lbl))

        right_toggles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        for attr, lbl in (
            ("mangohud_show_cpu", "CPU Sıcaklık & Frekans"),
            ("mangohud_show_gpu", "GPU Sıcaklık & Saat"),
            ("mangohud_show_power", "CPU / GPU Watt Tüketimi"),
            ("mangohud_show_vram_ram", "VRAM & RAM Kullanımı"),
        ):
            right_toggles.append(self._make_mh_switch(attr, lbl))

        cols.append(left_toggles)
        cols.append(right_toggles)
        mh_card.append(cols)

        # Font Size + Live Preview
        font_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        f_lbl = Gtk.Label(label="Yazı Boyutu:", xalign=0.0)
        f_lbl.add_css_class("aether-muted")
        font_row.append(f_lbl)
        for sz in (16, 20, 24):
            b = Gtk.Button(label=f"{sz} px")
            b.add_css_class("aether-ghost-btn")
            b.set_cursor_from_name("pointer")
            b.connect("clicked", lambda _btn, v=sz: self._set_mh_attr("mangohud_font_size", v))
            self._font_btns[sz] = b
            font_row.append(b)
        mh_card.append(font_row)

        self.mh_preview_lbl = Gtk.Label(label="", xalign=0.0)
        self.mh_preview_lbl.add_css_class("aether-preview-box")
        self.mh_preview_lbl.set_wrap(True)
        mh_card.append(self.mh_preview_lbl)

        root.append(mh_card)

        # --- KDE Plasma Shortcut Setup Card ---
        kde_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        kde_card.add_css_class("aether-card")

        kde_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        kde_title = Gtk.Label(label="KDE Plasma — HUD Kısayol Tuşu (Çakışmasız)", xalign=0.0)
        kde_title.add_css_class("aether-section-title")
        kde_title.set_hexpand(True)

        env_pill = Gtk.Label(
            label="Aktif Ortam: KDE Plasma" if get_desktop_env() == "kde" else "Aktif Ortam: Hyprland"
        )
        env_pill.add_css_class("aether-pill")
        kde_hdr.append(kde_title)
        kde_hdr.append(env_pill)
        kde_card.append(kde_hdr)

        kde_desc = Gtk.Label(
            label="Meta+G masaüstü geçişini bozmamak için boşta olan bir kısayol seç (önerilen: Alt + Z):",
            xalign=0.0,
        )
        kde_desc.add_css_class("aether-muted")
        kde_desc.set_wrap(True)
        kde_card.append(kde_desc)

        btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        btn_row.set_homogeneous(True)
        for sc, lbl in (
            ("Alt+Z", "Alt + Z (Önerilen)"),
            ("Meta+Shift+G", "Win + Shift + G"),
            ("Meta+H", "Win + H"),
            ("F8", "F8"),
        ):
            b = Gtk.Button(label=lbl)
            b.add_css_class("aether-action-btn" if is_kde_shortcut_installed(sc) else "aether-ghost-btn")
            b.set_cursor_from_name("pointer")
            b.connect("clicked", lambda _btn, k=sc: self._on_install_kde(k))
            btn_row.append(b)
        kde_card.append(btn_row)

        self.kde_status_lbl = Gtk.Label(
            label="Durum: Kurulu ve Aktif ✓" if is_kde_shortcut_installed("Alt+Z") else "Durum: Kısayol seçip uygula",
            xalign=0.0,
        )
        self.kde_status_lbl.add_css_class("aether-muted")
        kde_card.append(self.kde_status_lbl)
        root.append(kde_card)

        # --- Hyprland Keybind Helper Card ---
        kb_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        kb_card.add_css_class("aether-card")

        kb_title = Gtk.Label(label="Hyprland Kısayol Tuşu (Super + G)", xalign=0.0)
        kb_title.add_css_class("aether-section-title")
        kb_card.append(kb_title)

        bind_cmd = f'bind = SUPER, G, exec, "{LAUNCH_SH}" --hud'
        cmd_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        cmd_lbl = Gtk.Label(label=bind_cmd, xalign=0.0)
        cmd_lbl.set_selectable(True)
        cmd_lbl.set_hexpand(True)
        cmd_lbl.add_css_class("aether-mode-desc")

        copy_btn = Gtk.Button(label="Kopyala")
        copy_btn.add_css_class("aether-ghost-btn")
        copy_btn.set_cursor_from_name("pointer")
        copy_btn.connect("clicked", lambda _b: self._copy(bind_cmd, copy_btn))

        cmd_row.append(cmd_lbl)
        cmd_row.append(copy_btn)
        kb_card.append(cmd_row)

        root.append(kb_card)

        # --- Click-Through In-Game Crosshair & Auto DND Card ---
        ch_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        ch_card.add_css_class("aether-card-hero")

        ch_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        ch_t_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        ch_t_box.set_hexpand(True)
        ch_title = Gtk.Label(label="Oyun İçi Crosshair (Tıklama Geçiren) & Rahatsız Etme", xalign=0.0)
        ch_title.add_css_class("aether-section-title")
        ch_sub = Gtk.Label(
            label="FPS oyunlarında tam ortaya fare tıklamalarını engellemeyen nişangah çizer; oyun algılandığında KDE bildirimlerini otomatik susturur.",
            xalign=0.0,
        )
        ch_sub.add_css_class("aether-muted")
        ch_sub.set_wrap(True)
        ch_t_box.append(ch_title)
        ch_t_box.append(ch_sub)

        ch_toggle_btn = Gtk.Button(label="Crosshair Aç / Kapat")
        ch_toggle_btn.add_css_class("aether-action-btn")
        ch_toggle_btn.set_valign(Gtk.Align.CENTER)
        ch_toggle_btn.set_cursor_from_name("pointer")
        ch_toggle_btn.connect("clicked", self._toggle_crosshair)

        ch_hdr.append(ch_t_box)
        ch_hdr.append(ch_toggle_btn)
        ch_card.append(ch_hdr)

        # Style row
        st_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        st_row.set_homogeneous(True)
        for sid, slbl in CROSSHAIR_STYLES:
            b = Gtk.Button(label=slbl)
            b.add_css_class("aether-ghost-btn")
            b.set_cursor_from_name("pointer")
            b.connect("clicked", lambda _btn, k=sid: self._set_ch_attr("crosshair_style", k))
            self._ch_style_btns[sid] = b
            st_row.append(b)
        ch_card.append(st_row)

        # Color swatches + Size/Thickness sliders
        sw_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        sw_lbl = Gtk.Label(label="Renk:", xalign=0.0)
        sw_lbl.add_css_class("aether-muted")
        sw_row.append(sw_lbl)
        for hx, cname in CROSSHAIR_COLORS:
            b = Gtk.Button()
            b.add_css_class("aether-swatch-btn")
            b.set_tooltip_text(cname)
            b.set_cursor_from_name("pointer")
            prov = Gtk.CssProvider()
            prov.load_from_data(f"button {{ background: {hx}; }}".encode())
            b.get_style_context().add_provider(prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            b.connect("clicked", lambda _btn, c=hx: self._set_ch_attr("crosshair_color", c))
            self._ch_swatch_btns[hx] = b
            sw_row.append(b)

        sz_lbl = Gtk.Label(label="Boyut:", xalign=0.0)
        sz_lbl.add_css_class("aether-muted")
        sz_lbl.set_margin_start(10)
        self.ch_size_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 6, 26, 2)
        self.ch_size_scale.set_value(config.crosshair_size)
        self.ch_size_scale.set_hexpand(True)
        self.ch_size_scale.connect("value-changed", self._on_ch_sliders)

        th_lbl = Gtk.Label(label="Kalınlık:", xalign=0.0)
        th_lbl.add_css_class("aether-muted")
        self.ch_thick_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 1, 4, 1)
        self.ch_thick_scale.set_value(config.crosshair_thickness)
        self.ch_thick_scale.set_size_request(90, -1)
        self.ch_thick_scale.connect("value-changed", self._on_ch_sliders)

        sw_row.append(sz_lbl)
        sw_row.append(self.ch_size_scale)
        sw_row.append(th_lbl)
        sw_row.append(self.ch_thick_scale)
        ch_card.append(sw_row)

        # Auto DND switch
        dnd_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        dnd_txt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        dnd_txt.set_hexpand(True)
        dt1 = Gtk.Label(label="Oyun Sırasında Bildirimleri Sustur (KDE Rahatsız Etme)", xalign=0.0)
        dt1.add_css_class("aether-mode-title")
        dt2 = Gtk.Label(label="Oyun açıldığında bildirimleri gizler, kapandığında tekrar açar", xalign=0.0)
        dt2.add_css_class("aether-muted")
        dnd_txt.append(dt1)
        dnd_txt.append(dt2)
        self.dnd_switch = Gtk.Switch()
        self.dnd_switch.set_active(config.auto_dnd_enabled)
        self.dnd_switch.set_valign(Gtk.Align.CENTER)
        self.dnd_switch.connect("state-set", self._on_dnd_toggle)
        dnd_row.append(dnd_txt)
        dnd_row.append(self.dnd_switch)
        ch_card.append(dnd_row)

        root.append(ch_card)

        self.set_child(root)
        self._sync_mangohud_ui()
        self._sync_crosshair_ui()

    def _make_mh_switch(self, attr: str, label: str) -> Gtk.Box:
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        lbl = Gtk.Label(label=label, xalign=0.0)
        lbl.add_css_class("aether-mode-desc")
        lbl.set_hexpand(True)
        sw = Gtk.Switch()
        sw.set_active(bool(getattr(self._config, attr, True)))
        sw.set_valign(Gtk.Align.CENTER)
        sw.connect("state-set", lambda _s, st, a=attr: self._on_mh_switch(a, st))
        row.append(lbl)
        row.append(sw)
        return row

    def _on_mh_switch(self, attr: str, state: bool) -> bool:
        if not self._syncing:
            setattr(self._config, attr, state)
            self._save_mangohud()
        return False

    def _set_mh_attr(self, attr: str, value) -> None:
        setattr(self._config, attr, value)
        self._save_mangohud()

    def _save_mangohud(self) -> None:
        write_mangohud_config(self._config)
        self._sync_mangohud_ui()
        if self._on_changed:
            self._on_changed()

    def _sync_mangohud_ui(self) -> None:
        for pid, b in self._pos_btns.items():
            if pid == self._config.mangohud_position:
                b.add_css_class("aether-action-btn")
                b.remove_css_class("aether-ghost-btn")
            else:
                b.remove_css_class("aether-action-btn")
                b.add_css_class("aether-ghost-btn")
        for sz, b in self._font_btns.items():
            if sz == self._config.mangohud_font_size:
                b.add_css_class("aether-action-btn")
                b.remove_css_class("aether-ghost-btn")
            else:
                b.remove_css_class("aether-action-btn")
                b.add_css_class("aether-ghost-btn")
        self.mh_preview_lbl.set_text(build_mangohud_preview_text(self._config))

    def _on_install_kde(self, shortcut: str = "Alt+Z") -> None:
        _ok, msg = install_kde_hud_shortcut(shortcut)
        self.kde_status_lbl.set_text(msg)

    def _launch_hud(self, _btn: Gtk.Button) -> None:
        subprocess.Popen(
            [str(LAUNCH_SH), "--hud"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def _copy(self, text: str, btn: Gtk.Button) -> None:
        display = Gdk.Display.get_default()
        if display:
            display.get_clipboard().set(text)
            btn.set_label("Kopyalandı ✓")

    def _toggle_crosshair(self, _btn: Gtk.Button) -> None:
        subprocess.Popen(
            [str(LAUNCH_SH), "--crosshair"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def _set_ch_attr(self, attr: str, value) -> None:
        setattr(self._config, attr, value)
        self._sync_crosshair_ui()
        if self._on_changed:
            self._on_changed()

    def _on_ch_sliders(self, _scale: Gtk.Scale) -> None:
        if self._syncing:
            return
        self._config.crosshair_size = int(round(self.ch_size_scale.get_value()))
        self._config.crosshair_thickness = int(round(self.ch_thick_scale.get_value()))
        if self._on_changed:
            self._on_changed()

    def _on_dnd_toggle(self, _sw: Gtk.Switch, state: bool) -> bool:
        if not self._syncing:
            self._config.auto_dnd_enabled = state
            if self._on_changed:
                self._on_changed()
        return False

    def _sync_crosshair_ui(self) -> None:
        for sid, b in self._ch_style_btns.items():
            if sid == self._config.crosshair_style:
                b.add_css_class("aether-action-btn")
                b.remove_css_class("aether-ghost-btn")
            else:
                b.remove_css_class("aether-action-btn")
                b.add_css_class("aether-ghost-btn")
        for hx, b in self._ch_swatch_btns.items():
            b.add_css_class("selected") if hx == self._config.crosshair_color else b.remove_css_class("selected")
