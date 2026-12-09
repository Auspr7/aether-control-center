"""Game Session Performance & Thermal History Page."""

from __future__ import annotations

from gi.repository import Gtk

from aether.performance import PERFORMANCE_MODES
from aether.sessions import SessionTracker, clear_sessions, load_sessions


def _fmt_duration(sec: int) -> str:
    if sec < 60:
        return f"{sec} sn"
    mins, s = divmod(sec, 60)
    if mins < 60:
        return f"{mins} dk {s} sn"
    hrs, m = divmod(mins, 60)
    return f"{hrs} sa {m} dk"


class SessionsPage(Gtk.ScrolledWindow):
    def __init__(self, tracker: SessionTracker) -> None:
        super().__init__()
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.set_vexpand(True)
        self._tracker = tracker

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        root.set_margin_top(2)
        root.set_margin_bottom(14)

        # --- Header + KPI Summary ---
        top_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        top_card.add_css_class("aether-card-hero")

        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        t_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        t_box.set_hexpand(True)
        title = Gtk.Label(label="Oyun Oturumu Performans & Termal Raporları", xalign=0.0)
        title.add_css_class("aether-section-title")
        sub = Gtk.Label(
            label="Oyun açıldığında arka planda otomatik kaydedilen sıcaklık, güç tüketimi ve VRAM/RAM tepe değerleri.",
            xalign=0.0,
        )
        sub.add_css_class("aether-muted")
        sub.set_wrap(True)
        t_box.append(title)
        t_box.append(sub)

        ref_btn = Gtk.Button(label="Yenile")
        ref_btn.add_css_class("aether-ghost-btn")
        ref_btn.set_valign(Gtk.Align.CENTER)
        ref_btn.set_cursor_from_name("pointer")
        ref_btn.connect("clicked", lambda _b: self.refresh())

        clr_btn = Gtk.Button(label="Geçmişi Temizle")
        clr_btn.add_css_class("aether-ghost-btn")
        clr_btn.set_valign(Gtk.Align.CENTER)
        clr_btn.set_cursor_from_name("pointer")
        clr_btn.connect("clicked", self._on_clear)

        hdr.append(t_box)
        hdr.append(ref_btn)
        hdr.append(clr_btn)
        top_card.append(hdr)

        # Active Session Live Banner
        self.live_banner = Gtk.Label(label="Şu an aktif oyun oturumu yok.", xalign=0.0)
        self.live_banner.add_css_class("aether-pill")
        self.live_banner.set_halign(Gtk.Align.START)
        top_card.append(self.live_banner)

        # 3 Summary KPI tiles
        kpi_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        kpi_row.set_homogeneous(True)
        self.kpi_total = self._make_kpi(kpi_row, "TOPLAM KAYITLI SÜRE", "0 dk")
        self.kpi_gpu = self._make_kpi(kpi_row, "ORT. TEPE GPU °C", "—°C")
        self.kpi_cpu = self._make_kpi(kpi_row, "ORT. TEPE CPU °C", "—°C")
        top_card.append(kpi_row)

        root.append(top_card)

        # --- Past Sessions List ---
        self.list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        root.append(self.list_box)

        self.set_child(root)
        self.refresh()

    @staticmethod
    def _make_kpi(parent: Gtk.Box, title: str, val: str) -> Gtk.Label:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        box.add_css_class("aether-card-subtle")
        t = Gtk.Label(label=title, xalign=0.0)
        t.add_css_class("aether-metric-title")
        v = Gtk.Label(label=val, xalign=0.0)
        v.add_css_class("aether-stat-grid-val")
        box.append(t)
        box.append(v)
        parent.append(box)
        return v

    def _on_clear(self, _btn: Gtk.Button) -> None:
        clear_sessions()
        self.refresh()

    def refresh(self) -> None:
        snap = self._tracker.current_snapshot()
        if snap:
            self.live_banner.set_text(
                f"Canlı Oturum: {snap.game_name}  •  {_fmt_duration(snap.duration_sec)}  •  "
                f"Tepe CPU: {snap.max_cpu_temp:.0f}°C  •  Tepe GPU: {snap.max_gpu_temp:.0f}°C"
            )
            self.live_banner.add_css_class("aether-pill-accent2")
        else:
            self.live_banner.set_text("Şu an aktif oyun oturumu yok.")
            self.live_banner.remove_css_class("aether-pill-accent2")

        sessions = load_sessions()
        if sessions:
            total_s = sum(s.duration_sec for s in sessions)
            avg_g = sum(s.max_gpu_temp for s in sessions) / len(sessions)
            avg_c = sum(s.max_cpu_temp for s in sessions) / len(sessions)
            self.kpi_total.set_text(f"{_fmt_duration(total_s)} ({len(sessions)} oturum)")
            self.kpi_gpu.set_text(f"{avg_g:.1f}°C")
            self.kpi_cpu.set_text(f"{avg_c:.1f}°C")
        else:
            self.kpi_total.set_text("0 dk (0 oturum)")
            self.kpi_gpu.set_text("—°C")
            self.kpi_cpu.set_text("—°C")

        child = self.list_box.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            self.list_box.remove(child)
            child = nxt

        if not sessions:
            empty = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            empty.add_css_class("aether-card")
            el = Gtk.Label(
                label="Henüz kaydedilmiş oyun oturumu yok. Bir oyun açtığında Aether sıcaklık, Watt ve süreyi otomatik kaydedecek.",
                xalign=0.0,
            )
            el.add_css_class("aether-muted")
            el.set_wrap(True)
            empty.append(el)
            self.list_box.append(empty)
            return

        for s in sessions:
            card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            card.add_css_class("aether-card")

            left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            left.set_hexpand(True)
            mode_title = PERFORMANCE_MODES.get(s.mode_id, PERFORMANCE_MODES["default"]).title
            top_l = Gtk.Label(label=f"{s.game_name}  •  {mode_title}", xalign=0.0)
            top_l.add_css_class("aether-mode-title")
            sub_l = Gtk.Label(label=f"{s.started_at}  •  Süre: {_fmt_duration(s.duration_sec)}", xalign=0.0)
            sub_l.add_css_class("aether-muted")
            left.append(top_l)
            left.append(sub_l)

            stats = Gtk.Label(
                label=(
                    f"CPU Maks: {s.max_cpu_temp:.0f}°C (Ort {s.avg_cpu_temp:.0f}°C)   •   "
                    f"GPU Maks: {s.max_gpu_temp:.0f}°C (Ort {s.avg_gpu_temp:.0f}°C)   •   "
                    f"Ort Güç: {s.avg_gpu_power_w:.0f}W   •   "
                    f"Tepe VRAM: {s.peak_vram_gb:.1f} GB"
                ),
                xalign=1.0,
            )
            stats.add_css_class("aether-opt-val")
            stats.set_wrap(True)

            card.append(left)
            card.append(stats)
            self.list_box.append(card)
