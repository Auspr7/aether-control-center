"""Click-through Always-On-Top Windows Crosshair Overlay (PySide6)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QApplication, QWidget

from aether_win import APP_NAME
from aether_win.config import load_config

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


class CrosshairOverlayWindow(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} Crosshair")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.Tool
        )
        self.setFixedSize(96, 96)
        self.config = load_config()
        self._center_on_screen()

    def reload_and_center(self) -> None:
        self.config = load_config()
        self._center_on_screen()
        self.update()

    def _center_on_screen(self) -> None:
        app = QApplication.instance()
        scr = app.primaryScreen() if app else None
        if scr:
            geo = scr.geometry()
            self.move(geo.x() + (geo.width() - self.width()) // 2, geo.y() + (geo.height() - self.height()) // 2)

    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width() / 2.0, self.height() / 2.0
        col = QColor(self.config.crosshair_color)
        sz = float(max(4, min(28, self.config.crosshair_size)))
        th = float(max(1, min(6, self.config.crosshair_thickness)))
        gap = float(max(0, min(12, self.config.crosshair_gap)))
        style = self.config.crosshair_style

        # Dark crisp outline
        p.setPen(QPen(QColor(0, 0, 0, 190), th + 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        self._draw_shape(p, cx, cy, style, sz, gap, th)
        p.setPen(QPen(col, th, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        self._draw_shape(p, cx, cy, style, sz, gap, th)

    @staticmethod
    def _draw_shape(p: QPainter, cx: float, cy: float, style: str, sz: float, gap: float, th: float) -> None:
        if style == "dot":
            p.drawEllipse(int(cx - th), int(cy - th), int(th * 2), int(th * 2))
        elif style == "circle_dot":
            r = sz * 0.75
            p.drawEllipse(int(cx - r), int(cy - r), int(r * 2), int(r * 2))
            p.drawPoint(int(cx), int(cy))
        elif style == "t_shape":
            p.drawLine(int(cx - sz), int(cy), int(cx - gap), int(cy))
            p.drawLine(int(cx + gap), int(cy), int(cx + sz), int(cy))
            p.drawLine(int(cx), int(cy + gap), int(cx), int(cy + sz))
        else:
            p.drawLine(int(cx - sz), int(cy), int(cx - gap), int(cy))
            p.drawLine(int(cx + gap), int(cy), int(cx + sz), int(cy))
            p.drawLine(int(cx), int(cy - sz), int(cx), int(cy - gap))
            p.drawLine(int(cx), int(cy + gap), int(cx), int(cy + sz))
