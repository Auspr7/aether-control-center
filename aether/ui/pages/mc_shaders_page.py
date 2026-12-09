"""Minecraft 26.1.2 Fabric — Shaders & Render Engine Manager UI page."""

from __future__ import annotations

from typing import Callable

from gi.repository import Gtk

from aether.config import AetherConfig
from aether.enchant import ENCHANT_LEVELS, sync_live_enchant
from aether.games import launch_minecraft
from aether.mc_shaders import (
    SHADER_PRESETS,
    clean_duplicate_mods,
    inspect_mc_render_state,
    install_iris_euphoria_stack_async,
    switch_engine,
    write_complementary_preset,
    write_iris_properties,
)


class McShadersPage(Gtk.ScrolledWindow):
    def __init__(
        self,
        config: AetherConfig,
        on_changed: Callable[[], None],
    ) -> None:
        super().__init__()
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.set_vexpand(True)

        self._config = config
        self._on_changed = on_changed
        self._style = "unbound"
        self._preset = "balanced"
        self._style_btns: dict[str, Gtk.Button] = {}
        self._preset_btns: dict[str, Gtk.Button] = {}
        self._vk_ench_btns: dict[int, Gtk.Button] = {}

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        root.set_margin_top(2)
        root.set_margin_bottom(14)

        # --- Duplicate Mod Warning Banner (auto-hides if none) ---
        self.dup_banner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.dup_banner.add_css_class("aether-card-warn")
        self.dup_lbl = Gtk.Label(label="", xalign=0.0)
        self.dup_lbl.add_css_class("aether-muted")
        self.dup_lbl.set_hexpand(True)
        self.dup_lbl.set_wrap(True)
        dup_btn = Gtk.Button(label="Kopyayı Temizle")
        dup_btn.add_css_class("aether-ghost-btn")
        dup_btn.set_cursor_from_name("pointer")
        dup_btn.connect("clicked", self._on_clean_dups)
        self.dup_banner.append(self.dup_lbl)
        self.dup_banner.append(dup_btn)
        root.append(self.dup_banner)

        # --- Card 1: Render Engine Switcher (VulkanMod <-> Sodium + Iris + Euphoria) ---
        eng_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        eng_card.add_css_class("aether-card-hero")

        e_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        e_txt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        e_txt.set_hexpand(True)
        et = Gtk.Label(label="Minecraft 26.1.2 Fabric — Render Motoru & Shader Merkezi", xalign=0.0)
        et.add_css_class("aether-section-title")
        es = Gtk.Label(
            label=(
                "Teknik Bilgi: VulkanMod 0.6.8 (26.1.2), Iris/Complementary shader paketlerini doğrudan çalıştıramaz. "
                "Aether ile hiçbir modun silinmeden tek tıkla VulkanMod (Saf FPS) ↔ Sodium + Iris + Euphoria Patches (Gerçek Shader) arasında geçiş yapabilirsin."
            ),
            xalign=0.0,
        )
        es.add_css_class("aether-muted")
        es.set_wrap(True)
        e_txt.append(et)
        e_txt.append(es)

        self.engine_pill = Gtk.Label(label="Taranıyor...")
        self.engine_pill.add_css_class("aether-pill")
        self.engine_pill.set_valign(Gtk.Align.START)

        self.launch_mc_btn = Gtk.Button(label="Minecraft'ı Başlat")
        self.launch_mc_btn.add_css_class("aether-action-btn")
        self.launch_mc_btn.set_valign(Gtk.Align.START)
        self.launch_mc_btn.set_cursor_from_name("pointer")
        self.launch_mc_btn.connect("clicked", self._on_launch_mc)

        e_hdr.append(e_txt)
        e_hdr.append(self.engine_pill)
        e_hdr.append(self.launch_mc_btn)
        eng_card.append(e_hdr)

        # Two big engine switcher cards
        sw_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        sw_row.set_homogeneous(True)

        self.vk_mode_btn = Gtk.Button()
        self.vk_mode_btn.add_css_class("aether-mode-btn")
        self.vk_mode_btn.set_cursor_from_name("pointer")
        vk_bx = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        vk_t = Gtk.Label(label="VulkanMod Motoru (Saf Maks. FPS)", xalign=0.0)
        vk_t.add_css_class("aether-mode-title")
        vk_d = Gtk.Label(
            label="VulkanMod + not-enough-vulkan aktif • Görsel iyileştirme için Aether Canlı GPU Enchant Shader kullanılır.",
            xalign=0.0,
        )
        vk_d.add_css_class("aether-muted")
        vk_d.set_wrap(True)
        vk_bx.append(vk_t)
        vk_bx.append(vk_d)
        self.vk_mode_btn.set_child(vk_bx)
        self.vk_mode_btn.connect("clicked", lambda _b: self._switch_engine("vulkan"))

        self.iris_mode_btn = Gtk.Button()
        self.iris_mode_btn.add_css_class("aether-mode-btn")
        self.iris_mode_btn.set_cursor_from_name("pointer")
        ir_bx = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        ir_t = Gtk.Label(label="Sodium + Iris + Euphoria Motoru (Gerçek Shader)", xalign=0.0)
        ir_t.add_css_class("aether-mode-title")
        from aether.sysinfo import get_system_profile
        prof = get_system_profile()
        ir_d = Gtk.Label(
            label=f"Complementary Shaders + Euphoria Patches (26.1.2 Fabric) • {prof.gpu_name} ile akıcı gerçek gölge, su ve aurora.",
            xalign=0.0,
        )
        ir_d.add_css_class("aether-muted")
        ir_d.set_wrap(True)
        ir_bx.append(ir_t)
        ir_bx.append(ir_d)
        self.iris_mode_btn.set_child(ir_bx)
        self.iris_mode_btn.connect("clicked", lambda _b: self._switch_engine("iris"))

        sw_row.append(self.vk_mode_btn)
        sw_row.append(self.iris_mode_btn)
        eng_card.append(sw_row)

        self.engine_status_lbl = Gtk.Label(label="", xalign=0.0)
        self.engine_status_lbl.add_css_class("aether-muted")
        eng_card.append(self.engine_status_lbl)
        root.append(eng_card)

        # --- Card 2: 1-Click Installer (Complementary + Euphoria Patches 26.1.2) ---
        inst_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        inst_card.add_css_class("aether-card")

        i_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        it = Gtk.Label(label="Tek Tıkla Kurulum: Complementary Shaders + Euphoria Patches (26.1.2)", xalign=0.0)
        it.add_css_class("aether-section-title")
        it.set_hexpand(True)
        mr_pill = Gtk.Label(label="Modrinth Resmi • Fabric 26.1.2")
        mr_pill.add_css_class("aether-pill")
        mr_pill.add_css_class("aether-pill-accent2")
        i_hdr.append(it)
        i_hdr.append(mr_pill)
        inst_card.append(i_hdr)

        # Style row: Unbound vs Reimagined
        st_lbl = Gtk.Label(label="1. Complementary Stili Seç", xalign=0.0)
        st_lbl.add_css_class("aether-muted")
        inst_card.append(st_lbl)

        st_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        st_row.set_homogeneous(True)
        for sid, title, desc in (
            ("unbound", "Complementary Unbound", "Gerçekçi su dalgaları, sinematik bulutlar ve doğal ışıklandırma"),
            ("reimagined", "Complementary Reimagined", "Minecraft'ın orijinal blok ruhunu koruyan modern, parlak tarz"),
        ):
            b = Gtk.Button()
            b.add_css_class("aether-mode-btn")
            b.set_cursor_from_name("pointer")
            bx = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            l1 = Gtk.Label(label=title, xalign=0.0)
            l1.add_css_class("aether-mode-title")
            l2 = Gtk.Label(label=desc, xalign=0.0)
            l2.add_css_class("aether-muted")
            l2.set_wrap(True)
            bx.append(l1)
            bx.append(l2)
            b.set_child(bx)
            b.connect("clicked", lambda _btn, k=sid: self._select_style(k))
            self._style_btns[sid] = b
            st_row.append(b)
        inst_card.append(st_row)

        # Preset row
        pr_lbl = Gtk.Label(label="2. Euphoria Kalite / FPS Profili", xalign=0.0)
        pr_lbl.add_css_class("aether-muted")
        inst_card.append(pr_lbl)

        pr_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        pr_row.set_homogeneous(True)
        for pid, pinfo in SHADER_PRESETS.items():
            short = pinfo["label"].split("(")[0].strip()
            b = Gtk.Button(label=short)
            b.add_css_class("aether-ghost-btn")
            b.set_tooltip_text(pinfo["label"])
            b.set_cursor_from_name("pointer")
            b.connect("clicked", lambda _btn, k=pid: self._select_preset(k))
            self._preset_btns[pid] = b
            pr_row.append(b)
        inst_card.append(pr_row)

        # Install button + live progress
        act_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.install_status_lbl = Gtk.Label(
            label="Sodium 0.9.2 + Iris 1.11.4 + Euphoria Patches + Complementary r5.10.1 otomatik kurulur.",
            xalign=0.0,
        )
        self.install_status_lbl.add_css_class("aether-muted")
        self.install_status_lbl.set_hexpand(True)
        self.install_status_lbl.set_wrap(True)

        self.install_btn = Gtk.Button(label="İndir, Kur & Aktif Et")
        self.install_btn.add_css_class("aether-action-btn")
        self.install_btn.set_cursor_from_name("pointer")
        self.install_btn.connect("clicked", self._on_install_stack)

        act_row.append(self.install_status_lbl)
        act_row.append(self.install_btn)
        inst_card.append(act_row)
        root.append(inst_card)

        # --- Card 3: Two Columns — Installed Shaderpacks + Vulkan Live GPU Shader ---
        bottom_cols = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        bottom_cols.set_homogeneous(True)

        # Left: Installed Shaderpacks
        packs_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        packs_card.add_css_class("aether-card")
        p_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        pt = Gtk.Label(label="Kurulu Shader Paketleri (~/.minecraft/shaderpacks)", xalign=0.0)
        pt.add_css_class("aether-section-title")
        pt.set_hexpand(True)
        ref_btn = Gtk.Button(label="Yenile")
        ref_btn.add_css_class("aether-ghost-btn")
        ref_btn.set_cursor_from_name("pointer")
        ref_btn.connect("clicked", lambda _b: self.refresh_state())
        p_hdr.append(pt)
        p_hdr.append(ref_btn)
        packs_card.append(p_hdr)

        self.packs_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        packs_card.append(self.packs_box)
        bottom_cols.append(packs_card)

        # Right: VulkanMod Live GPU Shader Panel
        vk_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        vk_card.add_css_class("aether-card")
        vkt = Gtk.Label(label="VulkanMod İçin Canlı GPU Shader (Aether Enchant)", xalign=0.0)
        vkt.add_css_class("aether-section-title")
        vkd = Gtk.Label(
            label="VulkanMod açıkken gerçek zamanlı GLSL keskinlik, canlı renk, kenar yumuşatma ve ışık parıltısı uygular (oyunu kapatmadan anında çalışır).",
            xalign=0.0,
        )
        vkd.add_css_class("aether-muted")
        vkd.set_wrap(True)
        vk_card.append(vkt)
        vk_card.append(vkd)

        vk_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        vk_row.set_homogeneous(True)
        for lvl, lbl in ((0, "Kapalı"), (1, "I"), (2, "II"), (3, "III"), (4, "IV"), (5, "V")):
            b = Gtk.Button(label=lbl)
            b.add_css_class("aether-mode-btn")
            b.set_cursor_from_name("pointer")
            b.connect("clicked", lambda _btn, n=lvl: self._set_vk_enchant(n))
            self._vk_ench_btns[lvl] = b
            vk_row.append(b)
        vk_card.append(vk_row)

        self.vk_ench_lbl = Gtk.Label(label="", xalign=0.0)
        self.vk_ench_lbl.add_css_class("aether-muted")
        vk_card.append(self.vk_ench_lbl)
        bottom_cols.append(vk_card)

        root.append(bottom_cols)
        self.set_child(root)
        self._sync_style_preset()
        self.refresh_state()

    def _select_style(self, style: str) -> None:
        self._style = style
        self._sync_style_preset()

    def _select_preset(self, preset: str) -> None:
        self._preset = preset
        self._sync_style_preset()
        state = inspect_mc_render_state()
        if state.active_shaderpack:
            write_complementary_preset(state.active_shaderpack, preset_id=preset)
            self.install_status_lbl.set_text(
                f"Preset güncellendi: {state.active_shaderpack} → {SHADER_PRESETS[preset]['label']}"
            )

    def _sync_style_preset(self) -> None:
        for k, b in self._style_btns.items():
            b.add_css_class("selected") if k == self._style else b.remove_css_class("selected")
        for k, b in self._preset_btns.items():
            if k == self._preset:
                b.add_css_class("aether-action-btn")
                b.remove_css_class("aether-ghost-btn")
            else:
                b.remove_css_class("aether-action-btn")
                b.add_css_class("aether-ghost-btn")

    def _switch_engine(self, target: str) -> None:
        _ok, msg = switch_engine(target)
        self.engine_status_lbl.set_text(msg)
        self.refresh_state()

    def _on_clean_dups(self, _btn: Gtk.Button) -> None:
        _ok, msg = clean_duplicate_mods()
        self.engine_status_lbl.set_text(msg)
        self.refresh_state()

    def _on_launch_mc(self, _btn: Gtk.Button) -> None:
        ok, msg = launch_minecraft(self._config)
        self.engine_status_lbl.set_text(msg)
        if ok:
            self.launch_mc_btn.set_label("Başlatıldı ✓")

    def _on_install_stack(self, _btn: Gtk.Button) -> None:
        self.install_btn.set_sensitive(False)
        self.install_btn.set_label("Kuruluyor...")

        def _prog(msg: str) -> None:
            self.install_status_lbl.set_text(msg)

        def _done(ok: bool, msg: str) -> None:
            self.install_btn.set_sensitive(True)
            self.install_btn.set_label("Kuruldu ✓" if ok else "Tekrar Dene")
            self.install_status_lbl.set_text(msg)
            self.refresh_state()

        install_iris_euphoria_stack_async(
            style=self._style,
            preset_id=self._preset,
            mc_version=None,
            on_progress=_prog,
            on_done=_done,
        )

    def _activate_pack(self, pack_name: str) -> None:
        write_iris_properties(pack_name, enabled=True)
        write_complementary_preset(pack_name, preset_id=self._preset)
        self.engine_status_lbl.set_text(f"Aktif shader seçildi: {pack_name}")
        self.refresh_state()

    def _set_vk_enchant(self, level: int) -> None:
        if level == 0:
            self._config.enchant_enabled = False
        else:
            lv = ENCHANT_LEVELS[level]
            self._config.enchant_enabled = True
            self._config.enchant_level = level
            self._config.enchant_preset = "minecraft"
            self._config.anti_aliasing = lv.default_aa
            self._config.tonemapping_enabled = lv.tonemap
            self._config.debanding_enabled = lv.deband
        ok, msg = sync_live_enchant(self._config)
        self.vk_ench_lbl.set_text(msg if ok else f"Uyarı: {msg}")
        self._on_changed()
        self._sync_vk_enchant_btns()

    def _sync_vk_enchant_btns(self) -> None:
        cur = self._config.enchant_level if self._config.enchant_enabled else 0
        for lvl, b in self._vk_ench_btns.items():
            b.add_css_class("selected") if lvl == cur else b.remove_css_class("selected")

    def refresh_state(self) -> None:
        st = inspect_mc_render_state()

        # Duplicate warning
        if st.duplicate_mods:
            self.dup_lbl.set_text(
                f"Kopya mod tespit edildi ({', '.join(st.duplicate_mods)}). Çakışmayı önlemek için temizleyebilirsin."
            )
            self.dup_banner.set_visible(True)
        else:
            self.dup_banner.set_visible(False)

        # Engine status badge & selection
        self.engine_pill.remove_css_class("aether-pill-warn")
        self.engine_pill.remove_css_class("aether-pill-crit")
        if st.active_engine == "vulkan":
            self.engine_pill.set_text("Aktif: VulkanMod")
        elif st.active_engine == "iris":
            self.engine_pill.set_text("Aktif: Sodium + Iris")
        elif st.active_engine == "conflict":
            self.engine_pill.set_text("Çakışma! (Motor Seç)")
            self.engine_pill.add_css_class("aether-pill-crit")
        else:
            self.engine_pill.set_text("Vanilla / Modsuz")
            self.engine_pill.add_css_class("aether-pill-warn")

        self.vk_mode_btn.add_css_class("selected") if st.active_engine == "vulkan" else self.vk_mode_btn.remove_css_class("selected")
        self.iris_mode_btn.add_css_class("selected") if st.active_engine == "iris" else self.iris_mode_btn.remove_css_class("selected")

        if not self.engine_status_lbl.get_text():
            self.engine_status_lbl.set_text(
                f"Aktif Vulkan modları: {len(st.vulkan_mods_active)}  •  "
                f"Aktif Iris/Euphoria modları: {len(st.iris_mods_active)}  •  "
                f"Kenarda saklanan: {len(st.vulkan_mods_parked) + len(st.iris_mods_parked)}"
            )

        # Rebuild installed shaderpacks list
        child = self.packs_box.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            self.packs_box.remove(child)
            child = nxt

        if not st.shaderpacks:
            empty = Gtk.Label(
                label="Henüz shader paketi yok. Yukarıdan tek tıkla Complementary + Euphoria Patches kurabilirsin.",
                xalign=0.0,
            )
            empty.add_css_class("aether-muted")
            empty.set_wrap(True)
            self.packs_box.append(empty)
        else:
            for pack in st.shaderpacks:
                row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                row.add_css_class("aether-opt-row")
                lbl = Gtk.Label(label=pack, xalign=0.0)
                lbl.add_css_class("aether-mode-title")
                lbl.set_hexpand(True)
                lbl.set_ellipsize(3)

                is_active = (pack == st.active_shaderpack) and st.shaders_enabled
                btn = Gtk.Button(label="Aktif ✓" if is_active else "Seç")
                btn.add_css_class("aether-action-btn" if is_active else "aether-ghost-btn")
                btn.set_cursor_from_name("pointer")
                btn.connect("clicked", lambda _b, p=pack: self._activate_pack(p))

                row.append(lbl)
                row.append(btn)
                self.packs_box.append(row)

        self._sync_vk_enchant_btns()
