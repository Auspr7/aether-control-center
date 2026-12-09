"""Top 3-card Armoury-style live telemetry bar with Cairo radial gauges, gradient sparklines & thermal alerts."""

from __future__ import annotations

import math

import cairo
from gi.repository import Gtk

from aether.telemetry import SystemMetrics
from aether.theme import ThemeInfo, parse_color_rgba


class _RadialGauge(Gtk.DrawingArea):
    """Crisp 54x54 circular arc gauge showing utilization % in the center."""

    def __init__(self) -> None:
        super().__init__()
        self.set_content_width(54)
        self.set_content_height(54)
        self.set_valign(Gtk.Align.CENTER)
        self._ratio: float = 0.0
        self._text: str = "0%"
        self._accent: tuple[float, float, float, float] = (0.49, 0.81, 1.0, 1.0)
        self._warn: tuple[float, float, float, float] = (0.88, 0.69, 0.41, 1.0)
        self._crit: tuple[float, float, float, float] = (0.97, 0.46, 0.56, 1.0)
        self._text_rgba: tuple[float, float, float, float] = (0.9, 0.93, 1.0, 1.0)
        self.set_draw_func(self._draw)

    def set_theme_colors(
        self,
        accent: tuple[float, float, float, float],
        warn: tuple[float, float, float, float],
        crit: tuple[float, float, float, float],
        text: tuple[float, float, float, float],
    ) -> None:
        self._accent = accent
        self._warn = warn
        self._crit = crit
        self._text_rgba = text
        self.queue_draw()

    def set_value(self, ratio: float, label: str) -> None:
        self._ratio = max(0.0, min(1.0, ratio))
        self._text = label
        self.queue_draw()

    def _draw(self, _area, cr: cairo.Context, width: int, height: int) -> None:
        cx, cy = width / 2.0, height / 2.0
        radius = min(cx, cy) - 4.5
        if radius <= 2:
            return

        start_angle = 0.75 * math.pi
        full_sweep = 1.5 * math.pi

        if self._ratio >= 0.88:
            r, g, b, _ = self._crit
        elif self._ratio >= 0.75:
            r, g, b, _ = self._warn
        else:
            r, g, b, _ = self._accent

        # Background track
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_width(4.5)
        cr.set_source_rgba(r, g, b, 0.16)
        cr.arc(cx, cy, radius, start_angle, start_angle + full_sweep)
        cr.stroke()

        # Active arc
        if self._ratio > 0.005:
            cr.set_source_rgba(r, g, b, 0.95)
            cr.arc(cx, cy, radius, start_angle, start_angle + full_sweep * self._ratio)
            cr.stroke()

        # Centered percentage label
        tr, tg, tb, _ = self._text_rgba
        cr.set_source_rgba(tr, tg, tb, 0.95)
        cr.select_font_face("Inter", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(12.5)
        ext = cr.text_extents(self._text)
        cr.move_to(cx - (ext.width / 2.0 + ext.x_bearing), cy - (ext.height / 2.0 + ext.y_bearing))
        cr.show_text(self._text)


class _Sparkline(Gtk.DrawingArea):
    """Smooth live Cairo gradient area sparkline colored dynamically by the active theme."""

    def __init__(self) -> None:
        super().__init__()
        self.set_content_height(36)
        self.set_hexpand(True)
        self._values: tuple[float, ...] = ()
        self._rgba: tuple[float, float, float, float] = (0.49, 0.81, 1.0, 1.0)
        self.set_draw_func(self._draw)

    def set_color(self, rgba: tuple[float, float, float, float]) -> None:
        self._rgba = rgba
        self.queue_draw()

    def set_values(self, values: tuple[float, ...]) -> None:
        self._values = values
        self.queue_draw()

    def _draw(self, _area, cr: cairo.Context, width: int, height: int) -> None:
        if width <= 2 or height <= 2:
            return
        r, g, b, _ = self._rgba

        # Subtle baseline grid
        cr.set_source_rgba(r, g, b, 0.10)
        cr.set_line_width(1.0)
        cr.move_to(0, height - 1)
        cr.line_to(width, height - 1)
        cr.stroke()

        vals = self._values
        if len(vals) < 2:
            return

        step = width / float(len(vals) - 1)
        pad_top = 3.0
        usable_h = max(2.0, height - pad_top - 2.0)

        # Vertical gradient area fill
        cr.move_to(0, height)
        for i, v in enumerate(vals):
            clamped = max(0.0, min(100.0, v)) / 100.0
            x = i * step
            y = height - 2.0 - (clamped * usable_h)
            cr.line_to(x, y)
        cr.line_to(width, height)
        cr.close_path()

        pat = cairo.LinearGradient(0, 0, 0, height)
        pat.add_color_stop_rgba(0.0, r, g, b, 0.30)
        pat.add_color_stop_rgba(1.0, r, g, b, 0.02)
        cr.set_source(pat)
        cr.fill()

        # Crisp top stroke
        for i, v in enumerate(vals):
            clamped = max(0.0, min(100.0, v)) / 100.0
            x = i * step
            y = height - 2.0 - (clamped * usable_h)
            if i == 0:
                cr.move_to(x, y)
            else:
                cr.line_to(x, y)
        cr.set_source_rgba(r, g, b, 0.95)
        cr.set_line_width(2.0)
        cr.stroke()


class _MetricCard(Gtk.Box):
    def __init__(self, title: str, subtitle: str) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.add_css_class("aether-card-hero")
        self.set_hexpand(True)

        top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.title_lbl = Gtk.Label(label=title, xalign=0.0)
        self.title_lbl.add_css_class("aether-metric-title")
        self.title_lbl.set_hexpand(True)

        self.pill_lbl = Gtk.Label(label="—")
        self.pill_lbl.add_css_class("aether-pill")

        top_row.append(self.title_lbl)
        top_row.append(self.pill_lbl)
        self.append(top_row)

        mid_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        mid_row.set_valign(Gtk.Align.CENTER)

        self.gauge = _RadialGauge()
        mid_row.append(self.gauge)

        right_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        right_col.set_hexpand(True)

        self.detail_lbl = Gtk.Label(label=subtitle, xalign=1.0)
        self.detail_lbl.add_css_class("aether-metric-sub")
        self.detail_lbl.set_ellipsize(3)

        self.sparkline = _Sparkline()

        right_col.append(self.detail_lbl)
        right_col.append(self.sparkline)
        mid_row.append(right_col)
        self.append(mid_row)

        self.footer_lbl = Gtk.Label(label="", xalign=0.0)
        self.footer_lbl.add_css_class("aether-muted")
        self.footer_lbl.set_ellipsize(3)
        self.append(self.footer_lbl)

    def set_pill_level(self, ratio: float) -> None:
        self.pill_lbl.remove_css_class("aether-pill-warn")
        self.pill_lbl.remove_css_class("aether-pill-crit")
        if ratio >= 0.88:
            self.pill_lbl.add_css_class("aether-pill-crit")
        elif ratio >= 0.72:
            self.pill_lbl.add_css_class("aether-pill-warn")


class MonitorBar(Gtk.Box):
    """Horizontal 3-card Armoury telemetry bar (CPU / GPU / RAM) with radial gauges & sparklines."""

    def __init__(self) -> None:
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.set_homogeneous(True)

        self.cpu_card = _MetricCard("CPU", "— GHz")
        self.gpu_card = _MetricCard("GPU", "— W")
        self.ram_card = _MetricCard("BELLEK / SİSTEM", "— / — GB")

        self.append(self.cpu_card)
        self.append(self.gpu_card)
        self.append(self.ram_card)

    def apply_theme(self, info: ThemeInfo) -> None:
        c1 = parse_color_rgba(info.colors.get("wb-accent", "#7dcfff"))
        c2 = parse_color_rgba(info.colors.get("wb-accent2", "#bb9af7"))
        warn = parse_color_rgba(info.colors.get("wb-warn", "#e0af68"))
        crit = parse_color_rgba(info.colors.get("wb-crit", "#f7768e"))
        txt = parse_color_rgba(info.colors.get("wb-text", "#d8e0ff"))

        self.cpu_card.sparkline.set_color(c1)
        self.cpu_card.gauge.set_theme_colors(c1, warn, crit, txt)

        self.gpu_card.sparkline.set_color(c2)
        self.gpu_card.gauge.set_theme_colors(c2, warn, crit, txt)

        self.ram_card.sparkline.set_color(c1)
        self.ram_card.gauge.set_theme_colors(c1, warn, crit, txt)

    def update(self, m: SystemMetrics) -> None:
        # CPU
        cpu_frac = max(0.0, min(1.0, m.cpu_percent / 100.0))
        self.cpu_card.gauge.set_value(cpu_frac, f"{m.cpu_percent:.0f}%")
        fan_cpu = f" • {m.cpu_fan_rpm} RPM" if m.cpu_fan_rpm is not None else ""
        self.cpu_card.detail_lbl.set_text(f"{m.cpu_freq_ghz:.2f} GHz{fan_cpu}")
        self.cpu_card.sparkline.set_values(m.cpu_history)
        if m.cpu_temp_c is not None:
            hot = "⚠ " if m.cpu_temp_c >= 92.0 else ""
            self.cpu_card.pill_lbl.set_text(f"{hot}{m.cpu_temp_c:.0f}°C")
            self.cpu_card.set_pill_level(m.cpu_temp_c / 100.0)
        else:
            self.cpu_card.pill_lbl.set_text("—°C")
        self.cpu_card.footer_lbl.set_text(f"{m.cpu_name}  •  SCX: {m.scx_scheduler}")

        # GPU
        gpu_frac = max(0.0, min(1.0, m.gpu_percent / 100.0))
        self.gpu_card.gauge.set_value(gpu_frac, f"{m.gpu_percent:.0f}%")
        power_str = f"{m.gpu_power_w:.0f}W" if m.gpu_power_w is not None else "—W"
        fan_gpu = f" • {m.gpu_fan_rpm} RPM" if m.gpu_fan_rpm is not None else ""
        self.gpu_card.detail_lbl.set_text(f"{power_str} • {m.gpu_clock_mhz} MHz{fan_gpu}")
        self.gpu_card.sparkline.set_values(m.gpu_history)
        if m.gpu_temp_c is not None:
            hot = "⚠ " if m.gpu_temp_c >= 85.0 else ""
            self.gpu_card.pill_lbl.set_text(f"{hot}{m.gpu_temp_c:.0f}°C")
            self.gpu_card.set_pill_level(m.gpu_temp_c / 95.0)
        else:
            self.gpu_card.pill_lbl.set_text("—°C")
        vram_used_gb = m.gpu_vram_used_mb / 1024.0
        vram_tot_gb = m.gpu_vram_total_mb / 1024.0
        self.gpu_card.footer_lbl.set_text(
            f"{m.gpu_name}  •  VRAM {vram_used_gb:.1f} / {vram_tot_gb:.1f} GB"
        )

        # RAM + System
        ram_frac = max(0.0, min(1.0, m.ram_percent / 100.0))
        self.ram_card.gauge.set_value(ram_frac, f"{m.ram_percent:.0f}%")
        self.ram_card.detail_lbl.set_text(f"{m.ram_used_gb:.1f} / {m.ram_total_gb:.0f} GB")
        self.ram_card.sparkline.set_values(m.ram_history)
        self.ram_card.pill_lbl.set_text(f"ASUS: {m.asus_profile}")
        bat_str = f"Pil: %{m.battery_percent} (Limit %{m.battery_limit})" if m.battery_percent is not None else ""
        swap_str = f"Swap: {m.swap_used_gb:.1f} GB" if m.swap_total_gb > 0 else ""
        self.ram_card.footer_lbl.set_text("  •  ".join(x for x in (bat_str, swap_str) if x) or "Sistem Hazır")
