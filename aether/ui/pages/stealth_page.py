"""Aether Privacy & Anonymity Center (3-Mode Network Stealth + Isolated Sandbox Browser)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from gi.repository import Gio, GLib, Gtk

from aether.config import AetherConfig
from aether.deps import ALL_DEPS, install_deps_async
from aether.permissions import install_permissions_async
from aether.stealth import (
    STEALTH_MODE_ORDER,
    STEALTH_MODES,
    NetworkIdentity,
    WgProfile,
    apply_daily_mode_async,
    apply_emergency_reset_async,
    apply_ghost_mode_async,
    apply_shield_mode_async,
    delete_wg_profile,
    detect_stealth_capabilities,
    import_wg_profile,
    is_passwordless_stealth_ready,
    launch_isolated_browser,
    launch_tor_browser,
    list_wg_profiles,
    load_tor_bridges,
    read_live_status,
    request_new_tor_identity_async,
    save_tor_bridges,
    save_wg_profile_text,
    set_passive_shield_async,
    verify_network_async,
)


class StealthPage(Gtk.ScrolledWindow):
    def __init__(
        self,
        config: AetherConfig,
        on_config_changed: Callable[[], None],
        on_stealth_status_changed: Callable[[dict[str, Any]], None],
    ) -> None:
        super().__init__()
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.set_vexpand(True)

        self._config = config
        self._on_config_changed = on_config_changed
        self._on_stealth_status_changed = on_stealth_status_changed
        self._busy = False
        self._syncing = False
        self._status: dict[str, Any] = read_live_status()
        self._wg_profiles: list[WgProfile] = []
        self._mode_buttons: dict[str, Gtk.Button] = {}
        self._mode_badges: dict[str, Gtk.Label] = {}
        self._bridge_buttons: dict[str, Gtk.Button] = {}
        self._cap_pills: dict[str, Gtk.Label] = {}

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        root.set_margin_top(2)
        root.set_margin_bottom(16)

        # ====================================================================
        # CARD 1: HERO — Live Network Anonymity Status & Verification
        # ====================================================================
        hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        hero.add_css_class("aether-card-hero")

        h_top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        h_titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        h_titles.set_hexpand(True)

        h_title = Gtk.Label(label="Gizlilik & Anonimlik Merkezi", xalign=0.0)
        h_title.add_css_class("aether-section-title")
        h_sub = Gtk.Label(
            label="Günlük oyun hızını bozmadan tek tıkla WireGuard Kalkanı veya Sistem Geneli Tor Hayalet Moduna geç.",
            xalign=0.0,
        )
        h_sub.add_css_class("aether-muted")
        h_sub.set_wrap(True)
        h_titles.append(h_title)
        h_titles.append(h_sub)

        pills_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        pills_box.set_valign(Gtk.Align.START)
        self.active_mode_pill = Gtk.Label(label="GÜNLÜK MOD")
        self.active_mode_pill.add_css_class("aether-pill")
        self.ks_pill = Gtk.Label(label="Kill-Switch: Pasif")
        self.ks_pill.add_css_class("aether-pill")
        pills_box.append(self.active_mode_pill)
        pills_box.append(self.ks_pill)

        h_top.append(h_titles)
        h_top.append(pills_box)
        hero.append(h_top)

        # 4-Column Live Telemetry Strip
        stat_grid = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        stat_grid.set_homogeneous(True)

        self.val_ip, c_ip = self._stat_tile("ÇIKIŞ IP ADRESİ", "Doğrulanmadı")
        self.val_loc, c_loc = self._stat_tile("KONUM & ISS", "-")
        self.val_tor, c_tor = self._stat_tile("TOR & DNS KİLİDİ", "Standart DNS")
        self.val_net, c_net = self._stat_tile("ARAYÜZ & MAC", "-")
        for tile in (c_ip, c_loc, c_tor, c_net):
            stat_grid.append(tile)
        hero.append(stat_grid)

        # Service compatibility strip (Zapret, Tailscale, UFW, IPv6)
        self.compat_lbl = Gtk.Label(label="", xalign=0.0)
        self.compat_lbl.add_css_class("aether-muted")
        self.compat_lbl.set_wrap(True)
        hero.append(self.compat_lbl)

        # Quick action bar
        act_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.verify_btn = Gtk.Button(label="⟳  IP & Sızıntı Doğrula")
        self.verify_btn.add_css_class("aether-action-btn")
        self.verify_btn.set_cursor_from_name("pointer")
        self.verify_btn.connect("clicked", lambda _b: self.refresh_identity())

        self.newnym_btn = Gtk.Button(label="✦  Yeni Tor Kimliği (IP Değiştir)")
        self.newnym_btn.add_css_class("aether-ghost-btn")
        self.newnym_btn.set_cursor_from_name("pointer")
        self.newnym_btn.set_sensitive(False)
        self.newnym_btn.connect("clicked", lambda _b: self._on_new_identity())

        self.reset_btn = Gtk.Button(label="⟲  Acil Günlük Moda Dön")
        self.reset_btn.add_css_class("aether-ghost-btn")
        self.reset_btn.set_cursor_from_name("pointer")
        self.reset_btn.set_tooltip_text("Tüm Aether ağ kurallarını temizler ve orijinal Günlük Mod + Zapret ayarlarını geri yükler.")
        self.reset_btn.connect("clicked", lambda _b: self._on_emergency_reset())

        act_row.append(self.verify_btn)
        act_row.append(self.newnym_btn)
        act_row.append(self.reset_btn)
        hero.append(act_row)

        # Live Feedback / Status Banner
        self.status_banner = Gtk.Label(
            label="Hazır. Değişiklikler yalnızca RAM (tmpfs) üzerinde çalışır; yeniden başlatmada sistem her zaman temiz Günlük Moda döner.",
            xalign=0.0,
        )
        self.status_banner.add_css_class("aether-muted")
        self.status_banner.set_wrap(True)
        hero.append(self.status_banner)

        root.append(hero)

        # ====================================================================
        # CARD 2: 3-MODE SELECTOR (Günlük / Kalkan WireGuard / Hayalet Tor)
        # ====================================================================
        modes_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        modes_card.add_css_class("aether-card")

        m_hdr = Gtk.Label(label="Ağ Koruma Modu Seçimi (3 Kademeli)", xalign=0.0)
        m_hdr.add_css_class("aether-section-title")
        modes_card.append(m_hdr)

        m_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        m_row.set_homogeneous(True)

        for mid in STEALTH_MODE_ORDER:
            spec = STEALTH_MODES[mid]
            btn = Gtk.Button()
            btn.add_css_class("aether-mode-btn")
            btn.set_cursor_from_name("pointer")

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            box.set_margin_top(6)
            box.set_margin_bottom(6)
            box.set_margin_start(6)
            box.set_margin_end(6)

            top_r = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            t_lbl = Gtk.Label(label=spec.title, xalign=0.0)
            t_lbl.add_css_class("aether-mode-title")
            t_lbl.set_hexpand(True)
            t_lbl.set_wrap(True)

            b_lbl = Gtk.Label(label=spec.badge)
            b_lbl.add_css_class("aether-pill")
            if mid == "shield":
                b_lbl.add_css_class("aether-pill-accent2")
            elif mid == "ghost":
                b_lbl.add_css_class("aether-pill-warn")

            top_r.append(t_lbl)
            top_r.append(b_lbl)
            box.append(top_r)

            s_lbl = Gtk.Label(label=f"{spec.speed_rating}\n{spec.privacy_rating}", xalign=0.0)
            s_lbl.add_css_class("aether-muted")
            s_lbl.set_wrap(True)
            box.append(s_lbl)

            d_lbl = Gtk.Label(label=spec.short_desc, xalign=0.0)
            d_lbl.add_css_class("aether-mode-desc")
            d_lbl.set_wrap(True)
            box.append(d_lbl)

            btn.set_child(box)
            btn.connect("clicked", lambda _b, mode_id=mid: self._on_select_stealth_mode(mode_id))
            self._mode_buttons[mid] = btn
            self._mode_badges[mid] = b_lbl
            m_row.append(btn)

        modes_card.append(m_row)
        root.append(modes_card)

        # ====================================================================
        # CARD 3: KALKAN MODU — WireGuard Profile Manager
        # ====================================================================
        wg_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        wg_card.add_css_class("aether-card")

        wg_top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        wg_tbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        wg_tbox.set_hexpand(True)
        wg_title = Gtk.Label(label="Kalkan Modu (WireGuard VPN) Profilleri", xalign=0.0)
        wg_title.add_css_class("aether-section-title")
        wg_sub = Gtk.Label(
            label="Mullvad, ProtonVPN, IVPN, Cloudflare WARP veya kendi VPS sunucundan aldığın .conf dosyasını içe aktar. Güvenlik filtresi zararlı PreUp/PostUp betiklerini otomatik temizler.",
            xalign=0.0,
        )
        wg_sub.add_css_class("aether-muted")
        wg_sub.set_wrap(True)
        wg_tbox.append(wg_title)
        wg_tbox.append(wg_sub)

        wg_import_btn = Gtk.Button(label="+  .conf İçe Aktar")
        wg_import_btn.add_css_class("aether-action-btn")
        wg_import_btn.set_valign(Gtk.Align.CENTER)
        wg_import_btn.set_cursor_from_name("pointer")
        wg_import_btn.connect("clicked", lambda _b: self._on_import_wg_file())

        wg_paste_btn = Gtk.Button(label="✎  Yapıştırarak Ekle")
        wg_paste_btn.add_css_class("aether-ghost-btn")
        wg_paste_btn.set_valign(Gtk.Align.CENTER)
        wg_paste_btn.set_cursor_from_name("pointer")
        wg_paste_btn.connect("clicked", lambda _b: self._toggle_wg_paste_box())

        wg_top.append(wg_tbox)
        wg_top.append(wg_import_btn)
        wg_top.append(wg_paste_btn)
        wg_card.append(wg_top)

        # Profile selector row
        wg_sel_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.wg_dropdown = Gtk.DropDown.new_from_strings(["Profil yok — .conf içe aktarın"])
        self.wg_dropdown.set_hexpand(True)
        self.wg_dropdown.connect("notify::selected", self._on_wg_profile_selected)

        self.wg_del_btn = Gtk.Button(label="Sil")
        self.wg_del_btn.add_css_class("aether-ghost-btn")
        self.wg_del_btn.set_cursor_from_name("pointer")
        self.wg_del_btn.connect("clicked", lambda _b: self._on_delete_wg_profile())

        wg_sel_row.append(self.wg_dropdown)
        wg_sel_row.append(self.wg_del_btn)
        wg_card.append(wg_sel_row)

        self.wg_meta_lbl = Gtk.Label(label="", xalign=0.0)
        self.wg_meta_lbl.add_css_class("aether-muted")
        self.wg_meta_lbl.set_wrap(True)
        wg_card.append(self.wg_meta_lbl)

        # Collapsible Paste Box for WireGuard .conf
        self.wg_paste_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.wg_paste_box.add_css_class("aether-card-subtle")
        self.wg_paste_box.set_visible(False)

        paste_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.wg_name_entry = Gtk.Entry()
        self.wg_name_entry.set_placeholder_text("Profil adı (örn: mullvad-de)")
        self.wg_name_entry.set_hexpand(True)
        save_paste_btn = Gtk.Button(label="Profili Kaydet")
        save_paste_btn.add_css_class("aether-action-btn")
        save_paste_btn.set_cursor_from_name("pointer")
        save_paste_btn.connect("clicked", lambda _b: self._on_save_wg_paste())
        paste_hdr.append(self.wg_name_entry)
        paste_hdr.append(save_paste_btn)
        self.wg_paste_box.append(paste_hdr)

        wg_sw = Gtk.ScrolledWindow()
        wg_sw.set_min_content_height(110)
        self.wg_paste_view = Gtk.TextView()
        self.wg_paste_view.set_monospace(True)
        self.wg_paste_view.set_wrap_mode(Gtk.WrapMode.NONE)
        wg_sw.set_child(self.wg_paste_view)
        self.wg_paste_box.append(wg_sw)
        wg_card.append(self.wg_paste_box)

        root.append(wg_card)

        # ====================================================================
        # CARD 4: ISOLATED SANDBOX BROWSER & SUSPICIOUS LINK SHIELD
        # ====================================================================
        iso_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        iso_card.add_css_class("aether-card")

        iso_title = Gtk.Label(label="İzole Tarayıcı & Şüpheli Link Kalkanı (Discord Panelci Koruması)", xalign=0.0)
        iso_title.add_css_class("aether-section-title")
        iso_sub = Gtk.Label(
            label="Discord'dan gelen şüpheli linkleri asla normal tarayıcında açma. Bubblewrap Sandbox tarayıcı gerçek ev dizinini, Discord tokenlarını, kamera/mikrofonu görmez; WebRTC ve parmak izini kapatır; kapanınca tüm izleri anında siler.",
            xalign=0.0,
        )
        iso_sub.add_css_class("aether-muted")
        iso_sub.set_wrap(True)
        iso_card.append(iso_title)
        iso_card.append(iso_sub)

        url_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.iso_url_entry = Gtk.Entry()
        self.iso_url_entry.set_placeholder_text("İsteğe bağlı: Şüpheli URL yapıştır (boş bırakırsan sızıntı test sayfası açılır)...")
        self.iso_url_entry.set_hexpand(True)

        iso_bwrap_btn = Gtk.Button(label="🛡  İzole Tarayıcı Aç (Sandbox)")
        iso_bwrap_btn.add_css_class("aether-action-btn")
        iso_bwrap_btn.set_cursor_from_name("pointer")
        iso_bwrap_btn.connect("clicked", lambda _b: self._on_launch_isolated())

        iso_tbb_btn = Gtk.Button(label="🧅  Tor Browser Aç")
        iso_tbb_btn.add_css_class("aether-ghost-btn")
        iso_tbb_btn.set_cursor_from_name("pointer")
        iso_tbb_btn.connect("clicked", lambda _b: self._on_launch_tor_browser())

        url_row.append(self.iso_url_entry)
        url_row.append(iso_bwrap_btn)
        url_row.append(iso_tbb_btn)
        iso_card.append(url_row)

        root.append(iso_card)

        # ====================================================================
        # CARD 5: HAYALET MODU (TOR BRIDGES) & ADVANCED SECURITY SWITCHES
        # ====================================================================
        adv_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        adv_card.add_css_class("aether-card")

        adv_title = Gtk.Label(label="Tor Köprüleri & İleri Düzey Kalkan Ayarları", xalign=0.0)
        adv_title.add_css_class("aether-section-title")
        adv_card.append(adv_title)

        # Tor Bridge Selector Row
        br_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        br_lbl = Gtk.Label(
            label="Tor Köprü Modu (ISS Tor'u engelliyor veya yavaşlatıyorsa Snowflake veya obfs4 seçin):",
            xalign=0.0,
        )
        br_lbl.add_css_class("aether-muted")
        br_lbl.set_wrap(True)
        br_box.append(br_lbl)

        br_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        br_row.set_homogeneous(True)
        for bid, blbl in (
            ("none", "Doğrudan Tor (En Hızlı)"),
            ("snowflake", "Snowflake Köprüsü (Otomatik)"),
            ("obfs4", "obfs4 Köprüsü (Özel Satır)"),
        ):
            b = Gtk.Button(label=blbl)
            b.add_css_class("aether-ghost-btn")
            b.set_cursor_from_name("pointer")
            b.connect("clicked", lambda _btn, v=bid: self._on_select_bridge_mode(v))
            self._bridge_buttons[bid] = b
            br_row.append(b)
        br_box.append(br_row)

        # Custom obfs4 bridges editor (shown when obfs4 selected)
        self.obfs4_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.obfs4_box.add_css_class("aether-card-subtle")
        ob_lbl = Gtk.Label(
            label="obfs4 Köprü Satırları (bridges.torproject.org adresinden aldığın satırları yapıştır):",
            xalign=0.0,
        )
        ob_lbl.add_css_class("aether-muted")
        self.obfs4_box.append(ob_lbl)

        ob_sw = Gtk.ScrolledWindow()
        ob_sw.set_min_content_height(78)
        self.bridges_view = Gtk.TextView()
        self.bridges_view.set_monospace(True)
        self.bridges_view.get_buffer().set_text(load_tor_bridges())
        ob_sw.set_child(self.bridges_view)
        self.obfs4_box.append(ob_sw)

        ob_save = Gtk.Button(label="Köprü Satırlarını Kaydet")
        ob_save.add_css_class("aether-ghost-btn")
        ob_save.set_halign(Gtk.Align.START)
        ob_save.set_cursor_from_name("pointer")
        ob_save.connect("clicked", lambda _b: self._on_save_bridges())
        self.obfs4_box.append(ob_save)
        br_box.append(self.obfs4_box)
        adv_card.append(br_box)

        adv_card.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

        # Switches
        self.passive_sw = Gtk.Switch()
        self.passive_sw.set_valign(Gtk.Align.CENTER)
        self.passive_sw.connect("state-set", self._on_toggle_passive)
        adv_card.append(
            self._toggle_row(
                "Her Zaman Açık Pasif Giriş Kalkanı (Port-Scan Stealth)",
                "Günlük oyun modunda bile dışarıdan gelen yetkisiz port taramalarını ve ping isteklerini sessizce düşürür. İnternet hızını ve pingi etkilemez.",
                self.passive_sw,
            )
        )

        self.mac_sw = Gtk.Switch()
        self.mac_sw.set_valign(Gtk.Align.CENTER)
        self.mac_sw.connect("state-set", self._on_toggle_mac)
        adv_card.append(
            self._toggle_row(
                "MAC Adresi Rastgeleleştirme (Kalkan & Hayalet Modda)",
                "Aktif Wi-Fi/Ethernet kartının donanım kimliğini geçici olarak değiştirir; Günlük Moda dönünce orijinal MAC'e geri döner (Wi-Fi 2-3 sn yenilenir).",
                self.mac_sw,
            )
        )

        self.lan_sw = Gtk.Switch()
        self.lan_sw.set_valign(Gtk.Align.CENTER)
        self.lan_sw.connect("state-set", self._on_toggle_lan)
        adv_card.append(
            self._toggle_row(
                "Yerel Ağ (LAN) Cihazlarına İzin Ver",
                "Modem arayüzü (192.168.x.x) veya yerel yazıcı erişimi için izin verir. Maksimum izolasyon için Hayalet Modda kapalı tutman önerilir.",
                self.lan_sw,
            )
        )

        self.ts_sw = Gtk.Switch()
        self.ts_sw.set_valign(Gtk.Align.CENTER)
        self.ts_sw.connect("state-set", self._on_toggle_pause_ts)
        adv_card.append(
            self._toggle_row(
                "Kalkan Modunda Tailscale'i Geçici Duraklat",
                "WireGuard tüneli ile Tailscale DNS/routing çakışmasını önler; Günlük Moda dönünce Tailscale otomatik yeniden başlatılır. (Hayalet Modda her zaman duraklatılır.)",
                self.ts_sw,
            )
        )

        root.append(adv_card)

        # ====================================================================
        # CARD 6: COMPONENTS, BRIDGES & PERMISSIONS STATUS
        # ====================================================================
        pkg_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        pkg_card.add_css_class("aether-card")

        p_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        p_t = Gtk.Label(label="Bileşenler, Paketler & Tek Seferlik İzin Durumu", xalign=0.0)
        p_t.add_css_class("aether-section-title")
        p_t.set_hexpand(True)

        self.install_missing_btn = Gtk.Button(label="⬇  Eksik Paketleri Kur (Tor / MAC / Tor Browser)")
        self.install_missing_btn.add_css_class("aether-action-btn")
        self.install_missing_btn.set_cursor_from_name("pointer")
        self.install_missing_btn.connect("clicked", lambda _b: self._on_install_stealth_deps())

        self.polkit_btn = Gtk.Button(label="🔑  Şifresiz Geçiş İzni Kur")
        self.polkit_btn.add_css_class("aether-ghost-btn")
        self.polkit_btn.set_cursor_from_name("pointer")
        self.polkit_btn.connect("clicked", lambda _b: self._on_install_polkit())

        p_hdr.append(p_t)
        p_hdr.append(self.polkit_btn)
        p_hdr.append(self.install_missing_btn)
        pkg_card.append(p_hdr)

        cap_flow = Gtk.FlowBox()
        cap_flow.set_selection_mode(Gtk.SelectionMode.NONE)
        cap_flow.set_max_children_per_line(5)
        cap_flow.set_row_spacing(6)
        cap_flow.set_column_spacing(6)
        for key, label in (
            ("tor", "Tor Ağı"),
            ("wg", "WireGuard"),
            ("nft", "nftables"),
            ("bwrap", "Bubblewrap"),
            ("librewolf", "LibreWolf"),
            ("macchanger", "MAC Değiştirici"),
            ("torbrowser", "Tor Browser"),
            ("obfs4", "obfs4 Köprü"),
            ("snowflake", "Snowflake Köprü"),
            ("polkit", "Şifresiz Geçiş"),
        ):
            pill = Gtk.Label(label=f"{label}: ...")
            pill.add_css_class("aether-pill")
            self._cap_pills[key] = pill
            cap_flow.append(pill)
        pkg_card.append(cap_flow)

        self.pkg_log_lbl = Gtk.Label(
            label="İpucu: Şifresiz mod geçişi için Ayarlar & İzinler sekmesinden Polkit iznini tek seferde kurabilirsin (kurmadan da pkexec ile sorunsuz çalışır).",
            xalign=0.0,
        )
        self.pkg_log_lbl.add_css_class("aether-muted")
        self.pkg_log_lbl.set_wrap(True)
        pkg_card.append(self.pkg_log_lbl)

        root.append(pkg_card)

        self.set_child(root)
        self._reload_wg_profiles()
        self.sync_ui()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _stat_tile(title: str, initial: str) -> tuple[Gtk.Label, Gtk.Box]:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        box.add_css_class("aether-card-subtle")
        t = Gtk.Label(label=title, xalign=0.0)
        t.add_css_class("aether-metric-title")
        v = Gtk.Label(label=initial, xalign=0.0)
        v.add_css_class("aether-section-title")
        v.set_wrap(True)
        v.set_selectable(True)
        box.append(t)
        box.append(v)
        return v, box

    @staticmethod
    def _toggle_row(title: str, desc: str, sw: Gtk.Switch) -> Gtk.Box:
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        row.add_css_class("aether-opt-row")
        tbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        tbox.set_hexpand(True)
        tl = Gtk.Label(label=title, xalign=0.0)
        tl.add_css_class("aether-mode-title")
        dl = Gtk.Label(label=desc, xalign=0.0)
        dl.add_css_class("aether-muted")
        dl.set_wrap(True)
        tbox.append(tl)
        tbox.append(dl)
        row.append(tbox)
        row.append(sw)
        return row

    def _set_busy(self, busy: bool, msg: str = "") -> None:
        self._busy = busy
        for b in self._mode_buttons.values():
            b.set_sensitive(not busy)
        self.reset_btn.set_sensitive(not busy)
        self.verify_btn.set_sensitive(not busy)
        if msg:
            self.status_banner.set_text(msg)

    # ------------------------------------------------------------------
    # UI Sync
    # ------------------------------------------------------------------

    def sync_ui(self) -> None:
        self._syncing = True
        self._status = read_live_status()
        mode = self._status.get("mode", "daily")

        # Mode pill & buttons
        for cls in ("aether-pill-accent2", "aether-pill-warn", "aether-pill-crit"):
            self.active_mode_pill.remove_css_class(cls)
            self.ks_pill.remove_css_class(cls)

        if mode == "ghost":
            self.active_mode_pill.set_text("👻 HAYALET MODU (TOR)")
            self.active_mode_pill.add_css_class("aether-pill-warn")
        elif mode == "shield":
            self.active_mode_pill.set_text("🛡 KALKAN MODU (WG)")
            self.active_mode_pill.add_css_class("aether-pill-accent2")
        else:
            self.active_mode_pill.set_text("⚡ GÜNLÜK MOD")

        if self._status.get("killswitch_active"):
            self.ks_pill.set_text("Kill-Switch: KİLİTLİ ✓")
            self.ks_pill.add_css_class("aether-pill-accent2")
        elif self._status.get("passive_shield_active"):
            self.ks_pill.set_text("Pasif Kalkan: AÇIK ✓")
        else:
            self.ks_pill.set_text("Kill-Switch: Pasif")

        for mid, btn in self._mode_buttons.items():
            if mid == mode:
                btn.add_css_class("selected")
            else:
                btn.remove_css_class("selected")

        self.newnym_btn.set_sensitive(mode == "ghost" and not self._busy)

        # Interface & MAC tile
        iface = self._status.get("iface") or "-"
        mac = self._status.get("mac") or "-"
        mac_tag = " (Rastgele)" if self._status.get("mac_randomized") else ""
        self.val_net.set_text(f"{iface}\n{mac}{mac_tag}")

        # DNS / Tor tile
        if mode == "ghost":
            br = self._status.get("tor_bridge_mode", "none")
            br_str = f" • Köprü: {br}" if br != "none" else ""
            self.val_tor.set_text(f"Tor Aktif (%{self._status.get('tor_bootstrap', 100)}){br_str}\nDNS Kilitli (Tor :9053)")
        elif mode == "shield":
            self.val_tor.set_text(f"WireGuard: {self._status.get('wg_profile_name', 'aether-wg0')}\nDNS VPN Kilitli")
        else:
            self.val_tor.set_text("Tor: Kapalı\nStandart CachyOS DNS")

        # Compatibility status line
        z_txt = "Açık" if self._status.get("zapret_active") else ("Duraklatıldı (Aether)" if self._status.get("zapret_paused_by_aether") else "Kapalı")
        t_txt = "Açık" if self._status.get("tailscale_active") else ("Duraklatıldı (Aether)" if self._status.get("tailscale_paused_by_aether") else "Kapalı")
        u_txt = "Açık" if self._status.get("ufw_active") else "Kapalı"
        v6_txt = "Kapalı (Sızıntı Yok)" if self._status.get("ipv6_disabled") else "Açık"
        self.compat_lbl.set_text(
            f"Sistem Uyumu  •  Zapret DPI: {z_txt}   •   Tailscale: {t_txt}   •   UFW: {u_txt}   •   IPv6: {v6_txt}"
        )

        # Bridge buttons
        br_mode = self._config.stealth_tor_bridge
        for bid, btn in self._bridge_buttons.items():
            if bid == br_mode:
                btn.add_css_class("aether-action-btn")
                btn.remove_css_class("aether-ghost-btn")
            else:
                btn.remove_css_class("aether-action-btn")
                btn.add_css_class("aether-ghost-btn")
        self.obfs4_box.set_visible(br_mode == "obfs4")

        # Switches
        self.passive_sw.set_active(bool(self._status.get("passive_shield_active")))
        self.mac_sw.set_active(bool(self._config.stealth_randomize_mac))
        self.lan_sw.set_active(bool(self._config.stealth_allow_lan))
        self.ts_sw.set_active(bool(self._config.stealth_pause_tailscale_in_shield))

        # Capabilities pills
        caps = detect_stealth_capabilities()
        caps["polkit"] = is_passwordless_stealth_ready()
        labels_map = {
            "tor": "Tor Ağı",
            "wg": "WireGuard",
            "nft": "nftables",
            "bwrap": "Bubblewrap",
            "librewolf": "LibreWolf",
            "macchanger": "MAC",
            "torbrowser": "Tor Browser",
            "obfs4": "obfs4",
            "snowflake": "Snowflake",
            "polkit": "Şifresiz Geçiş",
        }
        missing_core = []
        for key, pill in self._cap_pills.items():
            ok = caps.get(key, False)
            pill.set_text(f"{labels_map[key]}: {'Hazır ✓' if ok else 'Eksik'}")
            pill.remove_css_class("aether-pill-accent2")
            pill.remove_css_class("aether-pill-warn")
            pill.add_css_class("aether-pill-accent2" if ok else "aether-pill-warn")
            if key in ("tor", "macchanger", "torbrowser") and not ok:
                missing_core.append(key)

        self.install_missing_btn.set_visible(bool(missing_core))
        self.polkit_btn.set_visible(not caps["polkit"])

        self._syncing = False
        self._on_stealth_status_changed(self._status)

    def _reload_wg_profiles(self) -> None:
        self._wg_profiles = list_wg_profiles()
        if not self._wg_profiles:
            self.wg_dropdown.set_model(Gtk.StringList.new(["Profil yok — yukarıdan .conf içe aktarın"]))
            self.wg_dropdown.set_selected(0)
            self.wg_del_btn.set_sensitive(False)
            self.wg_meta_lbl.set_text("Henüz WireGuard profili eklenmedi. Mullvad / ProtonVPN / IVPN / WARP .conf dosyanı ekleyebilirsin.")
            return

        labels = [f"{p.name}  ({p.endpoint})" for p in self._wg_profiles]
        self.wg_dropdown.set_model(Gtk.StringList.new(labels))

        sel_idx = 0
        for idx, p in enumerate(self._wg_profiles):
            if p.path == self._config.stealth_wg_profile:
                sel_idx = idx
                break
        self._config.stealth_wg_profile = self._wg_profiles[sel_idx].path
        self.wg_dropdown.set_selected(sel_idx)
        self._update_wg_meta()

    def _selected_wg_profile(self) -> WgProfile | None:
        if not self._wg_profiles:
            return None
        idx = self.wg_dropdown.get_selected()
        if 0 <= idx < len(self._wg_profiles):
            return self._wg_profiles[idx]
        return self._wg_profiles[0]

    def _update_wg_meta(self) -> None:
        p = self._selected_wg_profile()
        if p is None:
            self.wg_del_btn.set_sensitive(False)
            return
        self.wg_del_btn.set_sensitive(p.managed)
        v6 = "Var" if p.has_ipv6 else "Yok (IPv6 otomatik kapatılır)"
        self.wg_meta_lbl.set_text(f"Sunucu: {p.endpoint}   •   DNS: {p.dns}   •   IPv6: {v6}")

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def _on_select_stealth_mode(self, mode_id: str) -> None:
        if self._busy:
            return

        if mode_id == "daily":
            self._set_busy(True, "Günlük Moda dönülüyor — kurallar temizleniyor, Zapret & DNS geri yükleniyor...")
            apply_daily_mode_async(self._on_helper_finished)
            return

        if mode_id == "shield":
            caps = detect_stealth_capabilities()
            if not caps.get("wg"):
                self.status_banner.set_text("Hata: wireguard-tools kurulu değil.")
                return
            prof = self._selected_wg_profile()
            if prof is None:
                self.status_banner.set_text("Önce Kalkan Modu bölümünden bir WireGuard (.conf) profili içe aktarın.")
                return
            self._set_busy(True, f"Kalkan Modu başlatılıyor ({prof.name}) — WireGuard + Kill-Switch uygulanıyor...")
            apply_shield_mode_async(
                profile_path=prof.path,
                allow_lan=self._config.stealth_allow_lan,
                randomize_mac=self._config.stealth_randomize_mac,
                pause_tailscale=self._config.stealth_pause_tailscale_in_shield,
                on_done=self._on_helper_finished,
            )
            return

        if mode_id == "ghost":
            caps = detect_stealth_capabilities()
            if not caps.get("tor"):
                self.status_banner.set_text(
                    "Tor paketi kurulu değil! Aşağıdaki 'Eksik Paketleri Kur' butonuna tıklayarak tek tıkla kurabilirsin."
                )
                return
            if self._config.stealth_tor_bridge == "obfs4":
                self._on_save_bridges(quiet=True)
            self._set_busy(
                True,
                "Hayalet Mod başlatılıyor — Tor devresi kuruluyor (%100 olunca Kill-Switch kilitlenecek, 10-30 sn sürebilir)...",
            )
            apply_ghost_mode_async(
                bridge_mode=self._config.stealth_tor_bridge,
                allow_lan=self._config.stealth_allow_lan,
                randomize_mac=self._config.stealth_randomize_mac,
                on_done=self._on_helper_finished,
            )

    def _on_helper_finished(self, ok: bool, msg: str, status: dict[str, Any]) -> None:
        self._status = status
        self._set_busy(False, ("✓ " if ok else "✕ ") + msg)
        self.sync_ui()
        if ok:
            # Automatically verify new exit IP after mode switch
            GLib.timeout_add(900, lambda: (self.refresh_identity(), False)[1])

    def refresh_identity(self) -> None:
        if self._busy:
            return
        self.val_ip.set_text("Sorgulanıyor...")
        self.verify_btn.set_sensitive(False)
        ghost_active = self._status.get("mode") == "ghost"

        def _done(ident: NetworkIdentity) -> None:
            self.verify_btn.set_sensitive(True)
            if ident.ok:
                self.val_ip.set_text(ident.ip)
                loc = f"{ident.country} ({ident.city})" if ident.city else ident.country
                self.val_loc.set_text(f"{loc}\n{ident.isp}")
                tor_str = "Tor Doğrulandı ✓" if ident.is_tor else "Doğrudan / VPN"
                self.val_tor.set_text(f"{tor_str}\n{ident.dns_summary}")
            else:
                self.val_ip.set_text("Erişilemedi")
                self.val_loc.set_text(ident.error or "Bağlantı kontrol edilemedi")

        verify_network_async(ghost_active=ghost_active, on_done=_done)

    def _on_new_identity(self) -> None:
        if self._busy:
            return
        self._set_busy(True, "Yeni Tor devresi (Yeni Çıkış IP) isteniyor...")

        def _done(ok: bool, msg: str, status: dict[str, Any]) -> None:
            self._set_busy(False, ("✓ " if ok else "✕ ") + msg)
            self.sync_ui()
            if ok:
                GLib.timeout_add(1500, lambda: (self.refresh_identity(), False)[1])

        request_new_tor_identity_async(_done)

    def _on_emergency_reset(self) -> None:
        if self._busy:
            return
        self._set_busy(True, "Acil sıfırlama çalışıyor — tüm Aether kuralları kaldırılıyor...")
        apply_emergency_reset_async(self._on_helper_finished)

    def _on_toggle_passive(self, _sw: Gtk.Switch, state: bool) -> bool:
        if self._syncing:
            return False
        self._config.stealth_passive_shield = state
        self._on_config_changed()
        self.status_banner.set_text("Pasif giriş kalkanı güncelleniyor...")

        def _done(ok: bool, msg: str, status: dict[str, Any]) -> None:
            self._status = status
            self.status_banner.set_text(("✓ " if ok else "✕ ") + msg)
            self.sync_ui()

        set_passive_shield_async(state, _done)
        return False

    def _on_toggle_mac(self, _sw: Gtk.Switch, state: bool) -> bool:
        if self._syncing:
            return False
        self._config.stealth_randomize_mac = state
        self._on_config_changed()
        return False

    def _on_toggle_lan(self, _sw: Gtk.Switch, state: bool) -> bool:
        if self._syncing:
            return False
        self._config.stealth_allow_lan = state
        self._on_config_changed()
        return False

    def _on_toggle_pause_ts(self, _sw: Gtk.Switch, state: bool) -> bool:
        if self._syncing:
            return False
        self._config.stealth_pause_tailscale_in_shield = state
        self._on_config_changed()
        return False

    def _on_select_bridge_mode(self, mode: str) -> None:
        self._config.stealth_tor_bridge = mode
        self._on_config_changed()
        self.sync_ui()

    def _on_save_bridges(self, quiet: bool = False) -> None:
        buf = self.bridges_view.get_buffer()
        txt = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True)
        save_tor_bridges(txt)
        if not quiet:
            self.status_banner.set_text("✓ Tor obfs4 köprü satırları kaydedildi.")

    # ------------------------------------------------------------------
    # WireGuard UI handlers
    # ------------------------------------------------------------------

    def _on_wg_profile_selected(self, _dd: Gtk.DropDown, _pspec) -> None:
        p = self._selected_wg_profile()
        if p is not None:
            self._config.stealth_wg_profile = p.path
            self._on_config_changed()
        self._update_wg_meta()

    def _on_import_wg_file(self) -> None:
        dialog = Gtk.FileDialog()
        dialog.set_title("WireGuard (.conf) Profili Seç")
        filt = Gtk.FileFilter()
        filt.set_name("WireGuard Profilleri (*.conf)")
        filt.add_pattern("*.conf")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(filt)
        dialog.set_filters(filters)

        parent = self.get_root()
        win = parent if isinstance(parent, Gtk.Window) else None

        def _on_open_done(dlg: Gtk.FileDialog, res: Gio.AsyncResult) -> None:
            try:
                gfile = dlg.open_finish(res)
                if gfile and gfile.get_path():
                    ok, msg, saved_path = import_wg_profile(Path(gfile.get_path()))
                    self.status_banner.set_text(("✓ " if ok else "✕ ") + msg)
                    if ok:
                        self._config.stealth_wg_profile = saved_path
                        self._on_config_changed()
                        self._reload_wg_profiles()
            except Exception:
                pass

        dialog.open(win, None, _on_open_done)

    def _toggle_wg_paste_box(self) -> None:
        self.wg_paste_box.set_visible(not self.wg_paste_box.get_visible())

    def _on_save_wg_paste(self) -> None:
        name = self.wg_name_entry.get_text().strip() or "wireguard_profil"
        buf = self.wg_paste_view.get_buffer()
        raw = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True)
        ok, msg, saved_path = save_wg_profile_text(name, raw)
        self.status_banner.set_text(("✓ " if ok else "✕ ") + msg)
        if ok:
            self.wg_name_entry.set_text("")
            buf.set_text("")
            self.wg_paste_box.set_visible(False)
            self._config.stealth_wg_profile = saved_path
            self._on_config_changed()
            self._reload_wg_profiles()

    def _on_delete_wg_profile(self) -> None:
        p = self._selected_wg_profile()
        if p is None:
            return
        ok, msg = delete_wg_profile(p.path)
        self.status_banner.set_text(("✓ " if ok else "✕ ") + msg)
        self._reload_wg_profiles()

    # ------------------------------------------------------------------
    # Isolated Browser & Package Installer
    # ------------------------------------------------------------------

    def _on_launch_isolated(self) -> None:
        url = self.iso_url_entry.get_text().strip()
        use_tor = self._status.get("mode") == "ghost"
        ok, msg = launch_isolated_browser(url=url, use_tor_socks=use_tor)
        self.status_banner.set_text(("✓ " if ok else "✕ ") + msg)

    def _on_launch_tor_browser(self) -> None:
        url = self.iso_url_entry.get_text().strip()
        ghost = self._status.get("mode") == "ghost"
        ok, msg = launch_tor_browser(url=url, ghost_active=ghost)
        self.status_banner.set_text(("✓ " if ok else "✕ ") + msg)

    def _on_install_stealth_deps(self) -> None:
        caps = detect_stealth_capabilities()
        wanted_ids: list[str] = []
        if not caps.get("tor"):
            wanted_ids.append("tor")
        if not caps.get("macchanger"):
            wanted_ids.append("macchanger")
        if not caps.get("torbrowser"):
            wanted_ids.append("torbrowser-launcher")
        if not caps.get("wg"):
            wanted_ids.append("wireguard-tools")
        if not caps.get("bwrap"):
            wanted_ids.append("bubblewrap")

        deps = [ALL_DEPS[k] for k in wanted_ids if k in ALL_DEPS]
        if not deps:
            self.pkg_log_lbl.set_text("✓ Tüm temel gizlilik paketleri zaten kurulu!")
            return

        self.install_missing_btn.set_sensitive(False)
        self.pkg_log_lbl.set_text("Paketler kuruluyor (pkexec pacman)...")

        def _on_log(line: str) -> None:
            self.pkg_log_lbl.set_text(line[:110])

        def _on_done(ok: bool, msg: str) -> None:
            self.install_missing_btn.set_sensitive(True)
            self.pkg_log_lbl.set_text(("✓ " if ok else "✕ ") + msg)
            self.sync_ui()

        install_deps_async(deps, on_log=_on_log, on_done=_on_done)

    def _on_install_polkit(self) -> None:
        self.polkit_btn.set_sensitive(False)
        self.pkg_log_lbl.set_text("Polkit şifresiz geçiş izni ve Stealth Helper kuruluyor (tek seferlik şifre)...")

        def _done(ok: bool, msg: str) -> None:
            self.polkit_btn.set_sensitive(True)
            self.pkg_log_lbl.set_text(("✓ " if ok else "✕ ") + msg)
            self.sync_ui()

        install_permissions_async(_done)
