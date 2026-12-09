"""Enchant & FPS Booster Engineering Center — Visual Quality (AA, AF, CAS, Vibrance) + FPS Boosters."""

from __future__ import annotations

from typing import Callable

from gi.repository import Gdk, Gtk

from aether.config import AetherConfig
from aether.enchant import (
    AA_OPTIONS,
    AF_OPTIONS,
    ENCHANT_LEVELS,
    ENCHANT_PRESETS,
    FPS_LIMIT_OPTIONS,
    REFLEX_OPTIONS,
    RES_SCALE_OPTIONS,
    VKBASALT_CONF,
    is_vkbasalt_installed,
    sync_live_enchant,
)
from aether.minecraft import (
    apply_minecraft_enchant,
    inspect_minecraft,
    restore_minecraft_backup,
)


class EnchantPage(Gtk.ScrolledWindow):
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
        self._level_buttons: dict[int, Gtk.Button] = {}
        self._preset_buttons: dict[str, Gtk.Button] = {}
        self._aa_buttons: dict[str, Gtk.Button] = {}
        self._af_buttons: dict[str, Gtk.Button] = {}
        self._reflex_buttons: dict[str, Gtk.Button] = {}
        self._scale_buttons: dict[int, Gtk.Button] = {}
        self._fps_buttons: dict[int, Gtk.Button] = {}
        self._syncing = False

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        root.set_margin_top(2)
        root.set_margin_bottom(14)

        # --- Master Enchant Card ---
        top_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        top_card.add_css_class("aether-card")

        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        t_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        t_box.set_hexpand(True)
        title = Gtk.Label(label="Enchant & FPS Mühendislik Merkezi", xalign=0.0)
        title.add_css_class("aether-section-title")
        sub = Gtk.Label(
            label="Hem görsel kalite artırıcıları (5 katman Enchant, Anti-Aliasing, 16x AF, Tonlama) hem de gerçek FPS artırıcıları (Reflex, FSR Ölçekleme, Frame Pacing) tek yerden yönet.",
            xalign=0.0,
        )
        sub.add_css_class("aether-muted")
        sub.set_wrap(True)
        t_box.append(title)
        t_box.append(sub)

        self.master_switch = Gtk.Switch()
        self.master_switch.set_active(config.enchant_enabled)
        self.master_switch.set_valign(Gtk.Align.CENTER)
        self.master_switch.connect("state-set", self._on_master_toggle)

        hdr.append(t_box)
        hdr.append(self.master_switch)
        top_card.append(hdr)

        # Live Hyprland GPU Shader status row (works IMMEDIATELY in Minecraft, Genshin, Steam!)
        status_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.live_badge = Gtk.Label(label="Canlı Hyprland GPU Shader: Hazır")
        self.live_badge.add_css_class("aether-pill")
        status_row.append(self.live_badge)

        live_hint = Gtk.Label(
            label="Minecraft (VulkanMod/OpenGL), Genshin ve tüm oyunlarda oyunu kapatmadan anında çalışır.",
            xalign=0.0,
        )
        live_hint.add_css_class("aether-muted")
        live_hint.set_hexpand(True)
        live_hint.set_wrap(True)
        status_row.append(live_hint)
        top_card.append(status_row)
        root.append(top_card)

        # --- Direct Minecraft + VulkanMod Enchant Card ---
        mc_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        mc_card.add_css_class("aether-card-hero")

        mc_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        mc_txt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        mc_txt.set_hexpand(True)
        mc_t = Gtk.Label(label="Minecraft (Java + VulkanMod) Doğrudan Enchant & Motor Ayarı", xalign=0.0)
        mc_t.add_css_class("aether-section-title")
        self.mc_status_lbl = Gtk.Label(label="", xalign=0.0)
        self.mc_status_lbl.add_css_class("aether-muted")
        self.mc_status_lbl.set_wrap(True)
        mc_txt.append(mc_t)
        mc_txt.append(self.mc_status_lbl)

        self.mc_restore_btn = Gtk.Button(label="Yedeğe Dön")
        self.mc_restore_btn.add_css_class("aether-ghost-btn")
        self.mc_restore_btn.set_valign(Gtk.Align.CENTER)
        self.mc_restore_btn.set_cursor_from_name("pointer")
        self.mc_restore_btn.connect("clicked", self._on_restore_mc)

        self.mc_apply_btn = Gtk.Button(label="Minecraft'a Uygula")
        self.mc_apply_btn.add_css_class("aether-action-btn")
        self.mc_apply_btn.set_valign(Gtk.Align.CENTER)
        self.mc_apply_btn.set_cursor_from_name("pointer")
        self.mc_apply_btn.connect("clicked", self._on_apply_mc)

        mc_hdr.append(mc_txt)
        mc_hdr.append(self.mc_restore_btn)
        mc_hdr.append(self.mc_apply_btn)
        mc_card.append(mc_hdr)
        root.append(mc_card)

        # --- 5-Level Enchant Katman Selector ---
        lvl_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        lvl_card.add_css_class("aether-card")

        lvl_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        lvl_title = Gtk.Label(label="Enchant Seviyesi (Katman Sayısı)", xalign=0.0)
        lvl_title.add_css_class("aether-section-title")
        lvl_title.set_hexpand(True)
        self.lvl_badge = Gtk.Label(label="")
        self.lvl_badge.add_css_class("aether-pill")
        self.lvl_badge.add_css_class("aether-pill-accent2")
        lvl_hdr.append(lvl_title)
        lvl_hdr.append(self.lvl_badge)
        lvl_card.append(lvl_hdr)

        grid = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        grid.set_homogeneous(True)
        for lvl_num in range(1, 6):
            lv = ENCHANT_LEVELS[lvl_num]
            btn = Gtk.Button()
            btn.add_css_class("aether-mode-btn")
            btn.set_cursor_from_name("pointer")
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            r_lbl = Gtk.Label(label=lv.roman, xalign=0.0)
            r_lbl.add_css_class("aether-mode-title")
            k_lbl = Gtk.Label(label=f"{lvl_num} Katman", xalign=0.0)
            k_lbl.add_css_class("aether-mode-desc")
            c_lbl = Gtk.Label(label=lv.fps_cost, xalign=0.0)
            c_lbl.add_css_class("aether-muted")
            box.append(r_lbl)
            box.append(k_lbl)
            box.append(c_lbl)
            btn.set_child(box)
            btn.connect("clicked", lambda _b, n=lvl_num: self._select_level(n))
            self._level_buttons[lvl_num] = btn
            grid.append(btn)
        lvl_card.append(grid)

        self.lvl_desc_lbl = Gtk.Label(label="", xalign=0.0)
        self.lvl_desc_lbl.add_css_class("aether-muted")
        self.lvl_desc_lbl.set_wrap(True)
        lvl_card.append(self.lvl_desc_lbl)

        self.layers_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        lvl_card.append(self.layers_box)

        # Quick Game Presets Strip
        p_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        p_row.set_homogeneous(True)
        for pid, pinfo in ENCHANT_PRESETS.items():
            b = Gtk.Button(label=str(pinfo["label"]))
            b.add_css_class("aether-ghost-btn")
            b.set_cursor_from_name("pointer")
            b.connect("clicked", lambda _btn, k=pid: self._select_preset(k))
            self._preset_buttons[pid] = b
            p_row.append(b)
        lvl_card.append(p_row)
        root.append(lvl_card)

        # --- Two-Column Engineering Panel: Left = Visual Quality Enhancers, Right = FPS Boosters ---
        cols = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        cols.set_homogeneous(True)

        # LEFT: KALİTE ARTIRICI UNSURLAR
        qual_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        qual_card.add_css_class("aether-card")

        qt = Gtk.Label(label="Kalite Artırıcı Unsurlar (Görsel)", xalign=0.0)
        qt.add_css_class("aether-section-title")
        qual_card.append(qt)

        qual_card.append(self._sublabel("Anti-Aliasing (Kenar Yumuşatma)"))
        aa_flow = Gtk.FlowBox()
        aa_flow.set_selection_mode(Gtk.SelectionMode.NONE)
        aa_flow.set_row_spacing(6)
        aa_flow.set_column_spacing(6)
        aa_flow.set_max_children_per_line(3)
        for aid, albl, adesc in AA_OPTIONS:
            b = Gtk.Button(label=albl)
            b.add_css_class("aether-ghost-btn")
            b.set_tooltip_text(adesc)
            b.set_cursor_from_name("pointer")
            b.connect("clicked", lambda _btn, k=aid: self._set_attr("anti_aliasing", k))
            self._aa_buttons[aid] = b
            aa_flow.append(b)
        qual_card.append(aa_flow)

        qual_card.append(self._sublabel("Anisotropic Filtering (Uzak Doku Netliği — %0 FPS Kaybı)"))
        af_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        af_row.set_homogeneous(True)
        for afid, aflbl in AF_OPTIONS:
            b = Gtk.Button(label=aflbl)
            b.add_css_class("aether-ghost-btn")
            b.set_cursor_from_name("pointer")
            b.connect("clicked", lambda _btn, k=afid: self._set_attr("anisotropic_filtering", k))
            self._af_buttons[afid] = b
            af_row.append(b)
        qual_card.append(af_row)

        # Sliders
        self.sharp_val_lbl = Gtk.Label(label="")
        self.sharp_val_lbl.add_css_class("aether-pill")
        self.sharp_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.1, 1.0, 0.05)
        self.sharp_scale.set_value(config.enchant_sharpness)
        self.sharp_scale.connect("value-changed", self._on_slider_changed)
        qual_card.append(self._slider_block("Keskinleştirme (CAS)", self.sharp_val_lbl, self.sharp_scale))

        self.vib_val_lbl = Gtk.Label(label="")
        self.vib_val_lbl.add_css_class("aether-pill")
        self.vib_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.05, 0.85, 0.05)
        self.vib_scale.set_value(config.enchant_vibrance)
        self.vib_scale.connect("value-changed", self._on_slider_changed)
        qual_card.append(self._slider_block("Renk Canlılığı (Vibrance)", self.vib_val_lbl, self.vib_scale))

        self.tone_switch = Gtk.Switch()
        self.tone_switch.set_active(config.tonemapping_enabled)
        self.tone_switch.connect("state-set", lambda _s, st: self._set_bool("tonemapping_enabled", st))
        qual_card.append(self._toggle_row("Sinematik Kontrast & Tonlama", "Karanlık/aydınlık derinliğini artırır", self.tone_switch))

        self.deband_switch = Gtk.Switch()
        self.deband_switch.set_active(config.debanding_enabled)
        self.deband_switch.connect("state-set", lambda _s, st: self._set_bool("debanding_enabled", st))
        qual_card.append(self._toggle_row("De-Banding (Gökyüzü Yumuşatma)", "Renk şeritlenmesini temizler", self.deband_switch))

        cols.append(qual_card)

        # RIGHT: FPS ARTIRICI UNSURLAR
        fps_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        fps_card.add_css_class("aether-card")

        ft = Gtk.Label(label="FPS Artırıcı Unsurlar (Gerçek Performans)", xalign=0.0)
        ft.add_css_class("aether-section-title")
        fps_card.append(ft)

        fps_card.append(self._sublabel("NVIDIA Reflex / Düşük Gecikme Modu"))
        ref_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        ref_row.set_homogeneous(True)
        for rid, rlbl in REFLEX_OPTIONS:
            b = Gtk.Button(label=rlbl)
            b.add_css_class("aether-ghost-btn")
            b.set_cursor_from_name("pointer")
            b.connect("clicked", lambda _btn, k=rid: self._set_attr("reflex_mode", k))
            self._reflex_buttons[rid] = b
            ref_row.append(b)
        fps_card.append(ref_row)

        fps_card.append(self._sublabel("Gamescope İç Çözünürlük Ölçekleme (FSR — Büyük FPS Artışı)"))
        sc_flow = Gtk.FlowBox()
        sc_flow.set_selection_mode(Gtk.SelectionMode.NONE)
        sc_flow.set_row_spacing(6)
        sc_flow.set_column_spacing(6)
        sc_flow.set_max_children_per_line(3)
        for sval, slbl in RES_SCALE_OPTIONS:
            b = Gtk.Button(label=slbl)
            b.add_css_class("aether-ghost-btn")
            b.set_cursor_from_name("pointer")
            b.connect("clicked", lambda _btn, k=sval: self._set_attr("resolution_scale", k))
            self._scale_buttons[sval] = b
            sc_flow.append(b)
        fps_card.append(sc_flow)

        fps_card.append(self._sublabel("FPS Limiti & Frame Pacing (Stutter / Isınma Kontrolü)"))
        fl_flow = Gtk.FlowBox()
        fl_flow.set_selection_mode(Gtk.SelectionMode.NONE)
        fl_flow.set_row_spacing(6)
        fl_flow.set_column_spacing(6)
        fl_flow.set_max_children_per_line(3)
        for fval, flbl in FPS_LIMIT_OPTIONS:
            b = Gtk.Button(label=flbl)
            b.add_css_class("aether-ghost-btn")
            b.set_cursor_from_name("pointer")
            b.connect("clicked", lambda _btn, k=fval: self._set_attr("fps_limit", k))
            self._fps_buttons[fval] = b
            fl_flow.append(b)
        fps_card.append(fl_flow)

        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        fps_card.append(sep)

        self.shader_switch = Gtk.Switch()
        self.shader_switch.set_active(config.shader_cache_boost)
        self.shader_switch.connect("state-set", lambda _s, st: self._set_bool("shader_cache_boost", st))
        fps_card.append(
            self._toggle_row(
                "Shader Disk Cache + DXVK Async",
                "Oyun içi shader takılmalarını (stutter) azaltır",
                self.shader_switch,
            )
        )

        self.light_switch = Gtk.Switch()
        self.light_switch.set_active(config.engine_light_profile)
        self.light_switch.connect("state-set", lambda _s, st: self._set_bool("engine_light_profile", st))
        fps_card.append(
            self._toggle_row(
                "Agresif DXVK Pipeline & Bellek Optimizasyonu",
                "Ağır oyunlarda draw-call ve CPU darboğazını düşürür",
                self.light_switch,
            )
        )

        cols.append(fps_card)
        root.append(cols)

        self.set_child(root)
        self.sync_ui()

    @staticmethod
    def _sublabel(text: str) -> Gtk.Label:
        l = Gtk.Label(label=text, xalign=0.0)
        l.add_css_class("aether-muted")
        return l

    @staticmethod
    def _slider_block(label: str, val_pill: Gtk.Label, scale: Gtk.Scale) -> Gtk.Box:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        lbl = Gtk.Label(label=label, xalign=0.0)
        lbl.add_css_class("aether-mode-title")
        lbl.set_hexpand(True)
        row.append(lbl)
        row.append(val_pill)
        box.append(row)
        box.append(scale)
        return box

    @staticmethod
    def _toggle_row(title: str, desc: str, sw: Gtk.Switch) -> Gtk.Box:
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        tb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        tb.set_hexpand(True)
        t = Gtk.Label(label=title, xalign=0.0)
        t.add_css_class("aether-mode-title")
        d = Gtk.Label(label=desc, xalign=0.0)
        d.add_css_class("aether-muted")
        d.set_wrap(True)
        tb.append(t)
        tb.append(d)
        sw.set_valign(Gtk.Align.CENTER)
        row.append(tb)
        row.append(sw)
        return row

    def _copy_text(self, text: str, btn: Gtk.Button) -> None:
        display = Gdk.Display.get_default()
        if display:
            display.get_clipboard().set(text)
            btn.set_label("Kopyalandı ✓")

    def _on_master_toggle(self, _sw: Gtk.Switch, state: bool) -> bool:
        if not self._syncing:
            self._config.enchant_enabled = state
            self._persist()
        return False

    def _set_bool(self, attr: str, state: bool) -> bool:
        if not self._syncing:
            setattr(self._config, attr, state)
            self._persist()
        return False

    def _set_attr(self, attr: str, value) -> None:
        setattr(self._config, attr, value)
        self._persist()
        self.sync_ui()

    def _select_level(self, level: int) -> None:
        lv = ENCHANT_LEVELS[level]
        self._config.enchant_level = level
        self._config.anti_aliasing = lv.default_aa
        self._config.anisotropic_filtering = lv.default_af
        self._config.tonemapping_enabled = lv.tonemap
        self._config.debanding_enabled = lv.deband
        self._persist()
        self.sync_ui()

    def _select_preset(self, preset_id: str) -> None:
        self._config.enchant_preset = preset_id
        p = ENCHANT_PRESETS.get(preset_id)
        if p:
            self._config.enchant_sharpness = float(p["sharpness"])
            self._config.enchant_vibrance = float(p["vibrance"])
        self._persist()
        self.sync_ui()

    def _on_slider_changed(self, _scale: Gtk.Scale) -> None:
        if self._syncing:
            return
        self._config.enchant_sharpness = round(self.sharp_scale.get_value(), 2)
        self._config.enchant_vibrance = round(self.vib_scale.get_value(), 2)
        self._persist()
        self._update_slider_labels()

    def _persist(self) -> None:
        ok, msg = sync_live_enchant(self._config)
        self.live_badge.set_text(msg if ok else f"Uyarı: {msg[:44]}")
        self._on_changed()

    def _refresh_mc_card(self) -> None:
        mc = inspect_minecraft()
        if not mc.installed:
            self.mc_status_lbl.set_text("~/.minecraft/options.txt bulunamadı.")
            self.mc_apply_btn.set_sensitive(False)
            self.mc_restore_btn.set_visible(False)
            return
        vm_tag = f"VulkanMod ✓ (AO:{mc.vm_ao})" if mc.has_vulkanmod else "Standart OpenGL"
        self.mc_status_lbl.set_text(
            f"Mevcut: {mc.render_distance} Chunk • Smooth Light: {'Açık' if mc.ao_enabled else 'Kapalı'} • "
            f"Mipmap: {mc.mipmap_levels}x • Biome Blend: {mc.biome_blend} • {vm_tag}"
        )
        self.mc_apply_btn.set_sensitive(True)
        self.mc_restore_btn.set_visible(mc.has_backup)

    def _on_apply_mc(self, _btn: Gtk.Button) -> None:
        # Turn on Minecraft preset + Live GPU Shader + patch options.txt & vulkanmod_settings.json
        self._config.enchant_enabled = True
        self._config.enchant_preset = "minecraft"
        ok_mc, msg_mc = apply_minecraft_enchant(
            enchant_level=self._config.enchant_level,
            mode_id=self._config.active_mode,
            fps_limit=self._config.fps_limit,
        )
        self._persist()
        self.sync_ui()
        self.mc_status_lbl.set_text(msg_mc)
        self.mc_apply_btn.set_label("Uygulandı ✓" if ok_mc else "Hata")

    def _on_restore_mc(self, _btn: Gtk.Button) -> None:
        _ok, msg = restore_minecraft_backup()
        self._refresh_mc_card()
        self.mc_status_lbl.set_text(msg)

    def _update_slider_labels(self) -> None:
        self.sharp_val_lbl.set_text(f"%{int(self._config.enchant_sharpness * 100)}")
        self.vib_val_lbl.set_text(f"%{int(self._config.enchant_vibrance * 100)}")

    @staticmethod
    def _highlight(btn_map: dict, active_key) -> None:
        for k, b in btn_map.items():
            if k == active_key:
                b.add_css_class("aether-action-btn")
                b.remove_css_class("aether-ghost-btn")
            else:
                b.remove_css_class("aether-action-btn")
                b.add_css_class("aether-ghost-btn")

    def sync_ui(self) -> None:
        self._syncing = True
        self.master_switch.set_active(self._config.enchant_enabled)
        self.sharp_scale.set_value(self._config.enchant_sharpness)
        self.vib_scale.set_value(self._config.enchant_vibrance)
        self.tone_switch.set_active(self._config.tonemapping_enabled)
        self.deband_switch.set_active(self._config.debanding_enabled)
        self.shader_switch.set_active(self._config.shader_cache_boost)
        self.light_switch.set_active(self._config.engine_light_profile)
        self._syncing = False

        lvl = ENCHANT_LEVELS.get(self._config.enchant_level, ENCHANT_LEVELS[2])
        self.lvl_badge.set_text(f"{lvl.roman} • {lvl.title}")
        self.lvl_desc_lbl.set_text(f"{lvl.description}  •  Minecraft: {lvl.minecraft_hint}")

        for n, btn in self._level_buttons.items():
            btn.add_css_class("selected") if n == lvl.level else btn.remove_css_class("selected")

        self._highlight(self._preset_buttons, self._config.enchant_preset)
        self._highlight(self._aa_buttons, self._config.anti_aliasing)
        self._highlight(self._af_buttons, self._config.anisotropic_filtering)
        self._highlight(self._reflex_buttons, self._config.reflex_mode)
        self._highlight(self._scale_buttons, self._config.resolution_scale)
        self._highlight(self._fps_buttons, self._config.fps_limit)

        # Layer chips
        child = self.layers_box.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            self.layers_box.remove(child)
            child = nxt
        for i, layer_name in enumerate(lvl.layers, start=1):
            chip = Gtk.Label(label=f"Katman {i}: {layer_name}")
            chip.add_css_class("aether-pill")
            self.layers_box.append(chip)

        self._update_slider_labels()
        self._refresh_mc_card()
        if self._config.enchant_enabled:
            self.live_badge.set_text(f"Canlı GPU Shader: Aktif ({lvl.roman})")
        else:
            self.live_badge.set_text("Canlı GPU Shader: Kapalı")
