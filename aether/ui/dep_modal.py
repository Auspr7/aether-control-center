"""Translucent overlay modal for First-Launch System Check and On-Demand Dependency Installer."""

from __future__ import annotations

from typing import Callable

from gi.repository import Gtk

from aether.deps import DepSpec, install_deps_async
from aether.sysinfo import SystemProfile


class TranslucentModalOverlay(Gtk.Box):
    """Centered translucent card over a dimmed backdrop inside Gtk.Overlay."""

    def __init__(self) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.add_css_class("aether-modal-backdrop")
        self.set_hexpand(True)
        self.set_vexpand(True)
        self.set_halign(Gtk.Align.FILL)
        self.set_valign(Gtk.Align.FILL)
        self.set_visible(False)

        self._deps_to_install: list[DepSpec] = []
        self._on_dismiss: Callable[[], None] | None = None
        self._installing = False

        # Centering container
        center = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        center.set_hexpand(True)
        center.set_vexpand(True)
        center.set_halign(Gtk.Align.CENTER)
        center.set_valign(Gtk.Align.CENTER)

        self.card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.card.add_css_class("aether-modal-card")
        self.card.set_size_request(540, -1)

        # Header
        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.title_lbl = Gtk.Label(label="", xalign=0.0)
        self.title_lbl.add_css_class("aether-section-title")
        self.title_lbl.set_hexpand(True)
        self.badge_lbl = Gtk.Label(label="")
        self.badge_lbl.add_css_class("aether-pill")
        hdr.append(self.title_lbl)
        hdr.append(self.badge_lbl)
        self.card.append(hdr)

        self.subtitle_lbl = Gtk.Label(label="", xalign=0.0)
        self.subtitle_lbl.add_css_class("aether-muted")
        self.subtitle_lbl.set_wrap(True)
        self.subtitle_lbl.set_max_width_chars(62)
        self.card.append(self.subtitle_lbl)

        # Dynamic body container (hardware grid and/or missing package list)
        self.body_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.card.append(self.body_box)

        # Live installation log area (hidden until install starts)
        self.log_scroll = Gtk.ScrolledWindow()
        self.log_scroll.set_min_content_height(110)
        self.log_scroll.set_max_content_height(140)
        self.log_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.log_scroll.add_css_class("aether-card-subtle")
        self.log_lbl = Gtk.Label(label="", xalign=0.0, yalign=0.0)
        self.log_lbl.add_css_class("aether-muted")
        self.log_lbl.set_wrap(True)
        self.log_lbl.set_selectable(True)
        self.log_scroll.set_child(self.log_lbl)
        self.log_scroll.set_visible(False)
        self.card.append(self.log_scroll)

        self.status_lbl = Gtk.Label(label="", xalign=0.0)
        self.status_lbl.add_css_class("aether-muted")
        self.status_lbl.set_wrap(True)
        self.status_lbl.set_visible(False)
        self.card.append(self.status_lbl)

        # Action Buttons
        btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        btn_row.set_halign(Gtk.Align.END)

        self.no_btn = Gtk.Button(label="Hayır, Geç")
        self.no_btn.add_css_class("aether-ghost-btn")
        self.no_btn.set_cursor_from_name("pointer")
        self.no_btn.connect("clicked", lambda _b: self._close())

        self.yes_btn = Gtk.Button(label="Evet, Otomatik Kur")
        self.yes_btn.add_css_class("aether-action-btn")
        self.yes_btn.set_cursor_from_name("pointer")
        self.yes_btn.connect("clicked", lambda _b: self._start_install())

        btn_row.append(self.no_btn)
        btn_row.append(self.yes_btn)
        self.card.append(btn_row)

        center.append(self.card)
        self.append(center)

    def _clear_body(self) -> None:
        child = self.body_box.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            self.body_box.remove(child)
            child = nxt

    def _reset_common(self) -> None:
        self._clear_body()
        self._installing = False
        self.log_lbl.set_text("")
        self.log_scroll.set_visible(False)
        self.status_lbl.set_text("")
        self.status_lbl.set_visible(False)
        self.yes_btn.set_sensitive(True)
        self.no_btn.set_sensitive(True)

    def _add_dep_rows(self, deps: list[DepSpec]) -> None:
        for d in deps:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            row.add_css_class("aether-opt-row")
            left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            left.set_hexpand(True)
            t = Gtk.Label(label=d.name, xalign=0.0)
            t.add_css_class("aether-mode-title")
            desc = Gtk.Label(label=d.desc, xalign=0.0)
            desc.add_css_class("aether-muted")
            desc.set_wrap(True)
            desc.set_max_width_chars(52)
            left.append(t)
            left.append(desc)

            pill = Gtk.Label(label="AUR" if d.aur_only else "Eksik")
            pill.add_css_class("aether-pill")
            pill.add_css_class("aether-pill-warn")
            pill.set_valign(Gtk.Align.CENTER)

            row.append(left)
            row.append(pill)
            self.body_box.append(row)

    def show_first_launch(
        self,
        profile: SystemProfile,
        missing: list[DepSpec],
        on_finish: Callable[[], None] | None = None,
    ) -> None:
        """Display detected hardware profile and optional missing core dependency installer."""
        self._reset_common()
        self._deps_to_install = list(missing)
        self._on_dismiss = on_finish

        self.title_lbl.set_text("Aether Sistem Taraması & Hoş Geldin")
        self.badge_lbl.set_text(profile.distro_name[:22])
        self.subtitle_lbl.set_text(
            "Aether bilgisayarını taradı ve tüm ayarları aşağıdaki donanım profiline göre otomatik uyarladı:"
        )

        # Compact detected hardware grid
        hw_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        hw_card.add_css_class("aether-card-subtle")
        vram_txt = f" ({profile.gpu_vram_gb} GB VRAM)" if profile.gpu_vram_gb > 0 else ""
        asus_txt = "ASUS ROG/TUF (asusctl aktif)" if profile.has_asusctl else "Evrensel Linux Güç Kontrolü"
        specs = [
            ("Cihaz / Masaüstü", f"{profile.device_model}  •  {profile.desktop.upper()}"),
            ("İşlemci (CPU)", f"{profile.cpu_name} ({profile.cpu_cores} Çekirdek)"),
            ("Ekran Kartı (GPU)", f"{profile.gpu_name}{vram_txt}"),
            ("Bellek & Ekran", f"{profile.ram_gb} GB RAM  •  {profile.native_res} @ {profile.max_hz} Hz"),
            ("Donanım Profili", asus_txt),
        ]
        for k, v in specs:
            r = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            kl = Gtk.Label(label=k, xalign=0.0)
            kl.add_css_class("aether-muted")
            kl.set_size_request(145, -1)
            vl = Gtk.Label(label=v, xalign=0.0)
            vl.add_css_class("aether-mode-title")
            vl.set_hexpand(True)
            vl.set_wrap(True)
            r.append(kl)
            r.append(vl)
            hw_card.append(r)
        self.body_box.append(hw_card)

        if missing:
            m_lbl = Gtk.Label(
                label=f"Tam oyun deneyimi için {len(missing)} yardımcı araç eksik (tek tıkla kurulabilir):",
                xalign=0.0,
            )
            m_lbl.add_css_class("aether-muted")
            m_lbl.set_margin_top(4)
            self.body_box.append(m_lbl)
            self._add_dep_rows(missing)
            self.yes_btn.set_label("Evet, Eksikleri Kur")
            self.yes_btn.set_visible(True)
            self.no_btn.set_label("Hayır, Şimdilik Geç")
        else:
            ok_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            ok_row.add_css_class("aether-opt-row")
            ok_lbl = Gtk.Label(label="Tüm temel oyun araçları sisteminde kurulu ve kullanıma hazır!", xalign=0.0)
            ok_lbl.add_css_class("aether-mode-title")
            ok_lbl.set_hexpand(True)
            ok_pill = Gtk.Label(label="Hazır ✓")
            ok_pill.add_css_class("aether-pill")
            ok_row.append(ok_lbl)
            ok_row.append(ok_pill)
            self.body_box.append(ok_row)
            self.yes_btn.set_visible(False)
            self.no_btn.set_label("Başla")

        self.set_visible(True)

    def show_feature_prompt(
        self,
        feature_title: str,
        missing: list[DepSpec],
        on_dismiss: Callable[[], None] | None = None,
    ) -> None:
        """Display translucent prompt asking Yes/No to install missing tools for a specific page."""
        self._reset_common()
        self._deps_to_install = list(missing)
        self._on_dismiss = on_dismiss

        self.title_lbl.set_text(f"{feature_title} — Kurulum Gerekli")
        self.badge_lbl.set_text(f"{len(missing)} Eksik")
        self.subtitle_lbl.set_text(
            "Bu sayfadaki özellikleri sisteminde eksiksiz çalıştırmak için aşağıdaki yardımcı paketler gerekiyor. "
            "Şimdi otomatik olarak kurulsun mu?"
        )
        self._add_dep_rows(missing)

        self.yes_btn.set_label("Evet, Kur")
        self.yes_btn.set_visible(True)
        self.no_btn.set_label("Hayır")
        self.set_visible(True)

    def _start_install(self) -> None:
        if self._installing or not self._deps_to_install:
            return
        self._installing = True
        self.yes_btn.set_sensitive(False)
        self.no_btn.set_sensitive(False)
        self.log_scroll.set_visible(True)
        self.status_lbl.set_visible(True)
        self.status_lbl.set_text("Yetki isteniyor ve paketler kuruluyor...")
        lines: list[str] = []

        def _on_log(line: str) -> None:
            lines.append(line)
            self.log_lbl.set_text("\n".join(lines[-40:]))
            adj = self.log_scroll.get_vadjustment()
            adj.set_value(adj.get_upper())

        def _on_done(ok: bool, msg: str) -> None:
            self._installing = False
            self.no_btn.set_sensitive(True)
            self.status_lbl.set_text(msg)
            if ok:
                self.yes_btn.set_visible(False)
                self.no_btn.set_label("Tamam, Devam Et")
                self.badge_lbl.set_text("Kuruldu ✓")
            else:
                self.yes_btn.set_sensitive(True)
                self.yes_btn.set_label("Tekrar Dene")
                self.no_btn.set_label("Kapat")

        install_deps_async(self._deps_to_install, on_log=_on_log, on_done=_on_done)

    def _close(self) -> None:
        if self._installing:
            return
        self.set_visible(False)
        if self._on_dismiss:
            cb = self._on_dismiss
            self._on_dismiss = None
            cb()
