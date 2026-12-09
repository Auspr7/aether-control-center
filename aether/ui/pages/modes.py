"""Detailed Performance Modes page."""

from __future__ import annotations

from typing import Callable

from gi.repository import Gtk

from aether.performance import MODE_ORDER, PERFORMANCE_MODES


class ModesPage(Gtk.ScrolledWindow):
    def __init__(self, active_mode: str, on_select_mode: Callable[[str], None]) -> None:
        super().__init__()
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.set_vexpand(True)

        self._on_select_mode = on_select_mode
        self._cards: dict[str, Gtk.Box] = {}
        self._buttons: dict[str, Gtk.Button] = {}

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        root.set_margin_top(2)
        root.set_margin_bottom(14)

        hdr = Gtk.Label(label="Performans Kipleri — Teknik Detaylar", xalign=0.0)
        hdr.add_css_class("aether-section-title")
        root.append(hdr)

        sub = Gtk.Label(
            label="Her kip donanım güç limiti (asusctl / powerprofilesctl), çekirdek zamanlayıcı (SCX) ve DLSS/FSR/Gamescope katmanlarını birlikte yönetir.",
            xalign=0.0,
        )
        sub.add_css_class("aether-muted")
        sub.set_wrap(True)
        root.append(sub)

        for mode_id in MODE_ORDER:
            mode = PERFORMANCE_MODES[mode_id]
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            card.add_css_class("aether-card")

            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            title_box.set_hexpand(True)

            t_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            t_lbl = Gtk.Label(label=mode.title, xalign=0.0)
            t_lbl.add_css_class("aether-section-title")
            b_lbl = Gtk.Label(label=mode.badge)
            b_lbl.add_css_class("aether-pill")
            f_lbl = Gtk.Label(label=mode.fps_impact)
            f_lbl.add_css_class("aether-pill")
            f_lbl.add_css_class("aether-pill-accent2")

            t_row.append(t_lbl)
            t_row.append(b_lbl)
            t_row.append(f_lbl)

            d_lbl = Gtk.Label(label=mode.short_desc, xalign=0.0)
            d_lbl.add_css_class("aether-muted")
            d_lbl.set_wrap(True)

            title_box.append(t_row)
            title_box.append(d_lbl)

            btn = Gtk.Button(label="Uygula")
            btn.set_valign(Gtk.Align.CENTER)
            btn.set_cursor_from_name("pointer")
            btn.connect("clicked", lambda _b, mid=mode_id: self._on_select_mode(mid))

            top.append(title_box)
            top.append(btn)
            card.append(top)

            specs = Gtk.Label(
                label=(
                    f"ASUS: {mode.asus_profile}   •   "
                    f"SCX Gaming: {'Açık' if mode.use_scx_gaming else 'Kapalı'}   •   "
                    f"GameMode: {'Açık' if mode.use_gamemode else 'Kapalı'}   •   "
                    f"DLSS: {mode.dlss_preset}   •   "
                    f"Ölçekleme: {mode.gamescope_scale}"
                ),
                xalign=0.0,
            )
            specs.add_css_class("aether-muted")
            specs.set_wrap(True)
            card.append(specs)

            self._cards[mode_id] = card
            self._buttons[mode_id] = btn
            root.append(card)

        self.set_child(root)
        self.sync_active(active_mode)

    def sync_active(self, active_mode: str) -> None:
        for mid, btn in self._buttons.items():
            if mid == active_mode:
                btn.set_label("Aktif")
                btn.add_css_class("aether-action-btn")
                btn.remove_css_class("aether-ghost-btn")
            else:
                btn.set_label("Uygula")
                btn.remove_css_class("aether-action-btn")
                btn.add_css_class("aether-ghost-btn")
