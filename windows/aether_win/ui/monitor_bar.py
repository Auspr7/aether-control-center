"""Top 3 Telemetry Cards (CPU, GPU, RAM) with custom QPainter Radial Gauge & Sparkline."""

from __future__ import annotations

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from aether_win.telemetry import SystemMetrics
from aether_win.theme import ThemeInfo, resolve_theme


class _RadialGauge(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(62, 62)
        self._percent = 0.0
        self._accent = QColor("#38bdf8")
        self._track = QColor("#2a3244")
        self._text = QColor("#edf2f7")

    def set_value(self, pct: float, accent_hex: str) -> None:
        self._percent = max(0.0, min(100.0, float(pct)))
        self._accent = QColor(accent_hex)
        self.update()

    def set_theme_colors(self, accent_hex: str, track_hex: str, text_hex: str) -> None:
        self._accent = QColor(accent_hex)
        self._track = QColor(track_hex)
        self._text = QColor(text_hex)
        self.update()

    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect().adjusted(6, 6, -6, -6)

        pen_bg = QPen(self._track, 5.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(pen_bg)
        p.drawArc(rect, 0, 360 * 16)

        span = -int(round((self._percent / 100.0) * 360.0 * 16.0))
        pen_fg = QPen(self._accent, 5.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(pen_fg)
        p.drawArc(rect, 90 * 16, span)

        p.setPen(self._text)
        f = p.font()
        f.setBold(True)
        f.setPixelSize(13)
        p.setFont(f)
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, f"{self._percent:.0f}%")


class _Sparkline(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(28)
        self._samples: tuple[float, ...] = ()
        self._accent = QColor("#38bdf8")

    def set_data(self, samples: tuple[float, ...], accent_hex: str) -> None:
        self._samples = samples
        self._accent = QColor(accent_hex)
        self.update()

    def paintEvent(self, _ev) -> None:
        if len(self._samples) < 2:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        h = self.height() - 2
        n = len(self._samples)
        pts = [
            QPointF((i / max(1, n - 1)) * w, h - (max(0.0, min(100.0, v)) / 100.0) * (h - 4) - 2)
            for i, v in enumerate(self._samples)
        ]
        fill_path = QPainterPath()
        fill_path.moveTo(0, h)
        for pt in pts:
            fill_path.lineTo(pt)
        fill_path.lineTo(w, h)
        fill_path.closeSubpath()

        grad = QLinearGradient(0, 0, 0, h)
        c1 = QColor(self._accent)
        c1.setAlpha(70)
        c2 = QColor(self._accent)
        c2.setAlpha(0)
        grad.setColorAt(0.0, c1)
        grad.setColorAt(1.0, c2)
        p.fillPath(fill_path, grad)

        line_path = QPainterPath(pts[0])
        for pt in pts[1:]:
            line_path.lineTo(pt)
        p.setPen(QPen(self._accent, 1.8))
        p.drawPath(line_path)


class _MetricCard(QFrame):
    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("HeroCard")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 10)
        lay.setSpacing(6)

        hdr = QHBoxLayout()
        t = QLabel(title)
        t.setObjectName("MetricTitle")
        self.badge = QLabel("—")
        self.badge.setObjectName("Pill")
        hdr.addWidget(t)
        hdr.addStretch()
        hdr.addWidget(self.badge)
        lay.addLayout(hdr)

        mid = QHBoxLayout()
        mid.setSpacing(12)
        self.gauge = _RadialGauge()
        info = QVBoxLayout()
        info.setSpacing(2)
        self.val_lbl = QLabel("0%")
        self.val_lbl.setObjectName("MetricValue")
        self.sub_lbl = QLabel("—")
        self.sub_lbl.setObjectName("MutedLabel")
        self.spark = _Sparkline()
        info.addWidget(self.val_lbl)
        info.addWidget(self.sub_lbl)
        info.addWidget(self.spark)
        mid.addWidget(self.gauge)
        mid.addLayout(info, 1)
        lay.addLayout(mid)

        self.foot_lbl = QLabel("—")
        self.foot_lbl.setObjectName("MutedLabel")
        lay.addWidget(self.foot_lbl)


class MonitorBar(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._theme = resolve_theme("rog_crimson")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        self.cpu_card = _MetricCard("CPU")
        self.gpu_card = _MetricCard("GPU")
        self.ram_card = _MetricCard("BELLEK / SİSTEM")

        lay.addWidget(self.cpu_card, 1)
        lay.addWidget(self.gpu_card, 1)
        lay.addWidget(self.ram_card, 1)

    def apply_theme(self, info: ThemeInfo) -> None:
        self._theme = info
        c = info.colors
        for card in (self.cpu_card, self.gpu_card, self.ram_card):
            card.gauge.set_theme_colors(c["accent"], c["border"], c["text"])

    def update_metrics(self, m: SystemMetrics) -> None:
        c = self._theme.colors
        acc = c["accent"]
        acc2 = c["accent2"]
        warn = c["warn"]
        crit = c["crit"]

        # CPU
        c_col = crit if m.cpu_percent >= 90 else (warn if m.cpu_percent >= 75 else acc)
        self.cpu_card.gauge.set_value(m.cpu_percent, c_col)
        self.cpu_card.val_lbl.setText(f"{m.cpu_percent:.0f}%")
        self.cpu_card.badge.setText(f"{m.cpu_freq_ghz:.2f} GHz" if m.cpu_freq_ghz > 0 else "Aktif")
        self.cpu_card.sub_lbl.setText(m.cpu_name[:34])
        self.cpu_card.foot_lbl.setText(f"Plan: {m.power_plan_name[:28]}")
        self.cpu_card.spark.set_data(m.cpu_history, c_col)

        # GPU
        g_col = crit if (m.gpu_temp_c or 0) >= 87 else (warn if (m.gpu_temp_c or 0) >= 78 else acc)
        self.gpu_card.gauge.set_value(m.gpu_percent, g_col)
        self.gpu_card.val_lbl.setText(f"{m.gpu_percent:.0f}%")
        gt = f"{m.gpu_temp_c:.0f}°C" if m.gpu_temp_c is not None else "Aktif"
        self.gpu_card.badge.setText(gt)
        pwr = f"{m.gpu_power_w:.0f}W" if m.gpu_power_w is not None else "—"
        clk = f"{m.gpu_clock_mhz} MHz" if m.gpu_clock_mhz else "—"
        self.gpu_card.sub_lbl.setText(f"{pwr} • {clk}")
        vram_t = f"{m.gpu_vram_total_mb / 1024:.1f} GB" if m.gpu_vram_total_mb > 0 else "Paylaşımlı"
        self.gpu_card.foot_lbl.setText(f"{m.gpu_name[:22]} • VRAM {m.gpu_vram_used_mb / 1024:.1f} / {vram_t}")
        self.gpu_card.spark.set_data(m.gpu_history, g_col)

        # RAM
        self.ram_card.gauge.set_value(m.ram_percent, acc2)
        self.ram_card.val_lbl.setText(f"{m.ram_percent:.0f}%")
        bat_txt = f"Pil %{m.battery_percent}" if m.battery_percent is not None else "Masaüstü AC"
        self.ram_card.badge.setText(bat_txt)
        self.ram_card.sub_lbl.setText(f"{m.ram_used_gb:.1f} / {m.ram_total_gb:.0f} GB RAM")
        self.ram_card.foot_lbl.setText(f"Swap: {m.swap_used_gb:.1f} / {m.swap_total_gb:.0f} GB")
        self.ram_card.spark.set_data(m.ram_history, acc2)
