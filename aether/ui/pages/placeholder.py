"""Clean preview pages for Phase 2 & Phase 3 modules."""

from __future__ import annotations

from gi.repository import Gtk


class PhasePreviewPage(Gtk.ScrolledWindow):
    def __init__(self, title: str, phase_tag: str, description: str, bullets: list[str]) -> None:
        super().__init__()
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.set_vexpand(True)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        root.set_margin_top(2)
        root.set_margin_bottom(14)

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        card.add_css_class("aether-card")

        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        t_lbl = Gtk.Label(label=title, xalign=0.0)
        t_lbl.add_css_class("aether-section-title")
        t_lbl.set_hexpand(True)

        pill = Gtk.Label(label=phase_tag)
        pill.add_css_class("aether-pill")
        pill.add_css_class("aether-pill-accent2")

        top.append(t_lbl)
        top.append(pill)
        card.append(top)

        d_lbl = Gtk.Label(label=description, xalign=0.0)
        d_lbl.add_css_class("aether-muted")
        d_lbl.set_wrap(True)
        card.append(d_lbl)

        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        card.append(sep)

        for item in bullets:
            row = Gtk.Label(label=f"•  {item}", xalign=0.0)
            row.add_css_class("aether-mode-desc")
            row.set_wrap(True)
            card.append(row)

        root.append(card)
        self.set_child(root)
