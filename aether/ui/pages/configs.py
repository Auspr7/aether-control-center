"""Game Config Editor page — Real editors for Minecraft options.txt, CS2 cfg, and Unreal Engine.ini."""

from __future__ import annotations

from pathlib import Path

from gi.repository import Gtk

from aether.game_configs import (
    MINECRAFT_OPTIONS,
    MINECRAFT_PRESETS,
    apply_cs2_autoexec,
    apply_unreal_engine_ini,
    read_minecraft_options,
    restore_backup,
    write_minecraft_options,
)


class ConfigsPage(Gtk.ScrolledWindow):
    def __init__(self) -> None:
        super().__init__()
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.set_vexpand(True)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        root.set_margin_top(2)
        root.set_margin_bottom(14)

        # --- Minecraft options.txt Card ---
        mc_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        mc_card.add_css_class("aether-card")

        mc_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        mc_t = Gtk.Label(label="Minecraft — options.txt Düzenleyici", xalign=0.0)
        mc_t.add_css_class("aether-section-title")
        mc_t.set_hexpand(True)
        self.mc_status = Gtk.Label(
            label="Bulundu ✓" if MINECRAFT_OPTIONS.exists() else "Bulunamadı"
        )
        self.mc_status.add_css_class("aether-pill")
        mc_hdr.append(mc_t)
        mc_hdr.append(self.mc_status)
        mc_card.append(mc_hdr)

        # Quick presets row
        p_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        p_row.set_homogeneous(True)
        for pid, label in (("max_fps", "Maks. FPS"), ("balanced", "Dengeli"), ("quality", "Kalite / Shader")):
            b = Gtk.Button(label=label)
            b.add_css_class("aether-ghost-btn")
            b.set_cursor_from_name("pointer")
            b.connect("clicked", lambda _btn, k=pid: self._apply_mc_preset(k))
            p_row.append(b)
        restore_mc = Gtk.Button(label="Yedekten Geri Yükle")
        restore_mc.add_css_class("aether-ghost-btn")
        restore_mc.set_cursor_from_name("pointer")
        restore_mc.connect("clicked", self._restore_mc)
        p_row.append(restore_mc)
        mc_card.append(p_row)

        # Live sliders for Render Distance & Max FPS
        opts = read_minecraft_options()
        cur_rd = int(opts.get("renderDistance", "12") or 12)
        cur_fps = int(opts.get("maxFps", "144") or 144)

        sliders_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        sliders_row.set_homogeneous(True)

        self.rd_lbl = Gtk.Label(label=f"Render Distance: {cur_rd} chunk", xalign=0.0)
        self.rd_lbl.add_css_class("aether-muted")
        self.rd_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 4, 24, 1)
        self.rd_scale.set_value(cur_rd)
        self.rd_scale.connect(
            "value-changed",
            lambda s: self.rd_lbl.set_text(f"Render Distance: {int(s.get_value())} chunk"),
        )
        rd_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        rd_box.append(self.rd_lbl)
        rd_box.append(self.rd_scale)

        self.fps_lbl = Gtk.Label(label=f"Maks. FPS: {cur_fps}", xalign=0.0)
        self.fps_lbl.add_css_class("aether-muted")
        self.fps_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 60, 260, 10)
        self.fps_scale.set_value(min(260, max(60, cur_fps)))
        self.fps_scale.connect(
            "value-changed",
            lambda s: self.fps_lbl.set_text(f"Maks. FPS: {int(s.get_value())}"),
        )
        fps_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        fps_box.append(self.fps_lbl)
        fps_box.append(self.fps_scale)

        sliders_row.append(rd_box)
        sliders_row.append(fps_box)
        mc_card.append(sliders_row)

        # Toggles + Apply button
        mc_bot = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.mc_shadows = Gtk.CheckButton(label="Entity Gölgeleri")
        self.mc_shadows.set_active(opts.get("entityShadows", "false") == "true")
        self.mc_vsync = Gtk.CheckButton(label="VSync")
        self.mc_vsync.set_active(opts.get("enableVsync", "false") == "true")
        self.mc_ao = Gtk.CheckButton(label="Smooth Lighting (AO)")
        self.mc_ao.set_active(opts.get("ao", "true") == "true")

        save_mc = Gtk.Button(label="Minecraft'a Kaydet")
        save_mc.add_css_class("aether-action-btn")
        save_mc.set_cursor_from_name("pointer")
        save_mc.set_halign(Gtk.Align.END)
        save_mc.set_hexpand(True)
        save_mc.connect("clicked", self._save_mc_custom)

        mc_bot.append(self.mc_shadows)
        mc_bot.append(self.mc_vsync)
        mc_bot.append(self.mc_ao)
        mc_bot.append(save_mc)
        mc_card.append(mc_bot)

        root.append(mc_card)

        # --- CS2 & Unreal Engine Row ---
        row2 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        row2.set_homogeneous(True)

        # CS2 card
        cs_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        cs_card.add_css_class("aether-card")
        cs_t = Gtk.Label(label="Counter-Strike 2 — Rekabetçi CFG", xalign=0.0)
        cs_t.add_css_class("aether-section-title")
        cs_d = Gtk.Label(
            label="Düşük gecikme ve limitsiz FPS için CS2 cfg klasörüne aether_perf.cfg yazar.",
            xalign=0.0,
        )
        cs_d.add_css_class("aether-muted")
        cs_d.set_wrap(True)
        self.cs_status = Gtk.Label(label="Hazır", xalign=0.0)
        self.cs_status.add_css_class("aether-muted")

        cs_btn = Gtk.Button(label="aether_perf.cfg Oluştur")
        cs_btn.add_css_class("aether-action-btn")
        cs_btn.set_cursor_from_name("pointer")
        cs_btn.connect("clicked", self._apply_cs2)

        cs_card.append(cs_t)
        cs_card.append(cs_d)
        cs_card.append(cs_btn)
        cs_card.append(self.cs_status)
        row2.append(cs_card)

        # Unreal Engine card
        ue_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        ue_card.add_css_class("aether-card")
        ue_t = Gtk.Label(label="Unreal Engine — Engine.ini Optimizasyonu", xalign=0.0)
        ue_t.add_css_class("aether-section-title")
        ue_d = Gtk.Label(
            label="Motion Blur, Volumetrik Sis, DOF ve ağır gölgeleri kapatarak +20–40 FPS kazandırır (otomatik yedekli).",
            xalign=0.0,
        )
        ue_d.add_css_class("aether-muted")
        ue_d.set_wrap(True)

        self.ue_entry = Gtk.Entry()
        self.ue_entry.set_placeholder_text("/path/to/Saved/Config/WindowsNoEditor/Engine.ini")

        ue_btns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        ue_apply = Gtk.Button(label="Optimize Et")
        ue_apply.add_css_class("aether-action-btn")
        ue_apply.set_cursor_from_name("pointer")
        ue_apply.connect("clicked", self._apply_ue)

        ue_rest = Gtk.Button(label="Geri Yükle")
        ue_rest.add_css_class("aether-ghost-btn")
        ue_rest.set_cursor_from_name("pointer")
        ue_rest.connect("clicked", self._restore_ue)

        ue_btns.append(ue_apply)
        ue_btns.append(ue_rest)

        self.ue_status = Gtk.Label(label="", xalign=0.0)
        self.ue_status.add_css_class("aether-muted")

        ue_card.append(ue_t)
        ue_card.append(ue_d)
        ue_card.append(self.ue_entry)
        ue_card.append(ue_btns)
        ue_card.append(self.ue_status)
        row2.append(ue_card)

        root.append(row2)
        self.set_child(root)

    def _apply_mc_preset(self, preset_id: str) -> None:
        preset = MINECRAFT_PRESETS[preset_id]
        ok, msg = write_minecraft_options(preset)
        self.mc_status.set_text(msg if ok else f"Hata: {msg}")
        if ok:
            self.rd_scale.set_value(int(preset["renderDistance"]))
            self.fps_scale.set_value(int(preset["maxFps"]))
            self.mc_shadows.set_active(preset["entityShadows"] == "true")
            self.mc_vsync.set_active(preset["enableVsync"] == "true")
            self.mc_ao.set_active(preset["ao"] == "true")

    def _save_mc_custom(self, _btn: Gtk.Button) -> None:
        updates = {
            "renderDistance": str(int(self.rd_scale.get_value())),
            "maxFps": str(int(self.fps_scale.get_value())),
            "entityShadows": "true" if self.mc_shadows.get_active() else "false",
            "enableVsync": "true" if self.mc_vsync.get_active() else "false",
            "ao": "true" if self.mc_ao.get_active() else "false",
        }
        ok, msg = write_minecraft_options(updates)
        self.mc_status.set_text(msg if ok else f"Hata: {msg}")

    def _restore_mc(self, _btn: Gtk.Button) -> None:
        ok, msg = restore_backup(MINECRAFT_OPTIONS, ".txt.aether.bak")
        self.mc_status.set_text(msg)

    def _apply_cs2(self, _btn: Gtk.Button) -> None:
        ok, msg = apply_cs2_autoexec()
        self.cs_status.set_text(msg)

    def _apply_ue(self, _btn: Gtk.Button) -> None:
        raw = self.ue_entry.get_text().strip()
        if not raw:
            self.ue_status.set_text("Önce Engine.ini dosya yolunu gir.")
            return
        _ok, msg = apply_unreal_engine_ini(Path(raw).expanduser())
        self.ue_status.set_text(msg)

    def _restore_ue(self, _btn: Gtk.Button) -> None:
        raw = self.ue_entry.get_text().strip()
        if not raw:
            return
        _ok, msg = restore_backup(Path(raw).expanduser(), ".ini.aether.bak")
        self.ue_status.set_text(msg)
