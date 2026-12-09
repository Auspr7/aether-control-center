"""Click-through Wayland Layer-Shell In-Game Crosshair Overlay."""

from __future__ import annotations

import math

import cairo
import gi

gi.require_version("Gdk", "4.0")
gi.require_version("Gtk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")
from gi.repository import Gdk, Gtk, Gtk4LayerShell

from aether import APP_NAME
from aether.config import load_config
from aether.theme import parse_color_rgba

CROSSHAIR_STYLES = [
    ("dot", "Nokta"),
    ("cross", "Artı (+)"),
    ("circle_dot", "Daire + Nokta"),
    ("t_shape", "T-Nişangah"),
]

CROSSHAIR_COLORS = [
    ("#00ff88", "Neon Yeşil"),
    ("#00e5ff", "Camgöbeği"),
    ("#ff3b5c", "Kırmızı"),
    ("#ffd60a", "Sarı"),
    ("#ffffff", "Beyaz"),
]


class CrosshairOverlayWindow(Gtk.ApplicationWindow):
    def __init__(self, app: Gtk.Application) -> None:
        super().__init__(application=app, title=f"{APP_NAME} Crosshair")
        self.add_css_class("aether-transparent-win")
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_default_size(64, 64)

        if Gtk4LayerShell.is_supported():
            Gtk4LayerShell.init_for_window(self)
            Gtk4LayerShell.set_namespace(self, "aether-crosshair")
            Gtk4LayerShell.set_layer(self, Gtk4LayerShell.Layer.OVERLAY)
            Gtk4LayerShell.set_keyboard_mode(self, Gtk4LayerShell.KeyboardMode.NONE)

        self.config = load_config()

        # Apply transparent CSS cleanly even when launched standalone
        prov = Gtk.CssProvider()
        prov.load_from_data(b"window.aether-transparent-win { background: transparent; box-shadow: none; }")
        display = Gdk.Display.get_default()
        if display:
            Gtk.StyleContext.add_provider_for_display(display, prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        area = Gtk.DrawingArea()
        area.set_content_width(64)
        area.set_content_height(64)
        area.set_draw_func(self._draw)
        self.set_child(area)

        # Guarantee 100% click-through once mapped to a Wayland surface
        self.connect("map", self._on_map)

    def _on_map(self, _win) -> None:
        surf = self.get_surface()
        if surf is not None:
            surf.set_input_region(cairo.Region())

    def _draw(self, _area, cr: cairo.Context, width: int, height: int) -> None:
        cx, cy = width / 2.0, height / 2.0
        style = self.config.crosshair_style
        size = max(4, min(28, int(self.config.crosshair_size)))
        thick = max(1, min(4, int(self.config.crosshair_thickness)))
        gap = max(0, min(8, int(self.config.crosshair_gap)))
        r, g, b, _ = parse_color_rgba(self.config.crosshair_color)

        def _render_shape(lw: float, rgba: tuple[float, float, float, float]) -> None:
            cr.set_source_rgba(*rgba)
            cr.set_line_width(lw)
            cr.set_line_cap(cairo.LINE_CAP_ROUND)

            if style in ("dot", "circle_dot"):
                cr.arc(cx, cy, max(1.8, lw * 0.85), 0, 2 * math.pi)
                cr.fill()
            if style == "circle_dot":
                cr.arc(cx, cy, max(6.0, size * 0.75), 0, 2 * math.pi)
                cr.stroke()
            if style in ("cross", "t_shape"):
                # Left, Right, Bottom arms
                cr.move_to(cx - gap - size, cy)
                cr.line_to(cx - gap, cy)
                cr.move_to(cx + gap, cy)
                cr.line_to(cx + gap + size, cy)
                cr.move_to(cx, cy + gap)
                cr.line_to(cx, cy + gap + size)
                if style == "cross":
                    cr.move_to(cx, cy - gap - size)
                    cr.line_to(cx, cy - gap)
                cr.stroke()

        # Crisp dark 1px outline under foreground color for visibility on bright skies
        _render_shape(thick + 2.0, (0.0, 0.0, 0.0, 0.72))
        _render_shape(float(thick), (r, g, b, 0.96))
