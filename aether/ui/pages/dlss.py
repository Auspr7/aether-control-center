"""DLSS & Mods page — DLSS 4 Transformer / DLSS 3.8 CNN selector, Frame Gen, OptiScaler, LSFG."""

from __future__ import annotations

import subprocess
from typing import Callable

from gi.repository import Gtk, Pango

from aether.config import AetherConfig
from aether.dlss import (
    DLSS_QUALITIES,
    DLSS_VERSIONS,
    FRAME_GEN_MODES,
    build_dlss_env,
)
from aether.lsfg import (
    LSFG_CONF,
    is_lsfg_installed,
    load_lsfg_config,
    remove_lsfg_profile,
    upsert_lsfg_profile,
)
from aether.swapper import (
    DLSS_LIBRARY_DIR,
    OPTISCALER_DIR,
    ensure_swapper_dirs,
    list_library_dlss_dlls,
    list_optiscaler_files,
)


class DlssPage(Gtk.ScrolledWindow):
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
        self._ver_buttons: dict[str, Gtk.Button] = {}
        self._qual_buttons: dict[str, Gtk.Button] = {}
        self._fg_buttons: dict[str, Gtk.Button] = {}
        self._lsfg_mult_btns: dict[int, Gtk.Button] = {}
        self._lsfg_mult = 2

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        root.set_margin_top(2)
        root.set_margin_bottom(14)

        # --- DLSS Version & Model Selector ---
        from aether.sysinfo import get_system_profile
        prof = get_system_profile()

        ver_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        ver_card.add_css_class("aether-card")

        v_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        v_title = Gtk.Label(label=f"DLSS / AI Ölçekleme & Modlar ({prof.gpu_name})", xalign=0.0)
        v_title.add_css_class("aether-section-title")
        v_title.set_hexpand(True)
        if prof.is_rtx50:
            badge_txt = f"{prof.gpu_name} • DLSS 4 + MFG Destekli"
        elif prof.gpu_vendor == "nvidia":
            badge_txt = f"{prof.gpu_name} • DLSS Destekli"
        else:
            badge_txt = f"{prof.gpu_name} • OptiScaler / FSR / LSFG Önerilir"
        rtx_pill = Gtk.Label(label=badge_txt)
        rtx_pill.add_css_class("aether-pill")
        rtx_pill.add_css_class("aether-pill-accent2")
        v_hdr.append(v_title)
        v_hdr.append(rtx_pill)
        ver_card.append(v_hdr)

        if prof.gpu_vendor in ("amd", "intel"):
            amd_note = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            amd_note.add_css_class("aether-card-warn")
            nl = Gtk.Label(
                label=(
                    f"Sisteminde NVIDIA dışı GPU ({prof.gpu_name}) algılandı. "
                    "DLSS 4 yerine aşağıdan OptiScaler Mod Köprüsü + Lossless Scaling (lsfg-vk) kullanarak FSR 3 / XeSS ve Frame Gen açabilirsin."
                ),
                xalign=0.0,
            )
            nl.add_css_class("aether-muted")
            nl.set_wrap(True)
            amd_note.append(nl)
            ver_card.append(amd_note)

        v_sub = Gtk.Label(
            label="Oyunların kullandığı DLSS sürümünü NVIDIA sürücü katmanından (NVAPI DRS) canlı olarak yükseltebilir veya seçebilirsin.",
            xalign=0.0,
        )
        v_sub.add_css_class("aether-muted")
        v_sub.set_wrap(True)
        ver_card.append(v_sub)

        v_grid = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        v_grid.set_homogeneous(True)
        for opt in DLSS_VERSIONS:
            b = Gtk.Button()
            b.add_css_class("aether-mode-btn")
            b.set_cursor_from_name("pointer")
            bx = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            l1 = Gtk.Label(label=opt.title, xalign=0.0)
            l1.add_css_class("aether-mode-title")
            l1.set_wrap(True)
            l2 = Gtk.Label(label=opt.badge, xalign=0.0)
            l2.add_css_class("aether-mode-desc")
            l3 = Gtk.Label(label=opt.desc, xalign=0.0)
            l3.add_css_class("aether-muted")
            l3.set_wrap(True)
            bx.append(l1)
            bx.append(l2)
            bx.append(l3)
            b.set_child(bx)
            b.connect("clicked", lambda _btn, vid=opt.id: self._select_version(vid))
            self._ver_buttons[opt.id] = b
            v_grid.append(b)
        ver_card.append(v_grid)
        root.append(ver_card)

        # --- Quality & Frame Gen Row ---
        mid_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        mid_row.set_homogeneous(True)

        # Quality card
        q_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        q_card.add_css_class("aether-card")
        q_title = Gtk.Label(label="DLSS Ölçekleme Kalitesi", xalign=0.0)
        q_title.add_css_class("aether-section-title")
        q_card.append(q_title)

        for qid, qlabel, qdesc in DLSS_QUALITIES:
            b = Gtk.Button()
            b.add_css_class("aether-mode-btn")
            b.set_cursor_from_name("pointer")
            bx = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            l1 = Gtk.Label(label=qlabel, xalign=0.0)
            l1.add_css_class("aether-mode-title")
            l2 = Gtk.Label(label=qdesc, xalign=0.0)
            l2.add_css_class("aether-muted")
            bx.append(l1)
            bx.append(l2)
            b.set_child(bx)
            b.connect("clicked", lambda _btn, k=qid: self._select_quality(k))
            self._qual_buttons[qid] = b
            q_card.append(b)
        mid_row.append(q_card)

        # Frame Gen & OptiScaler card
        fg_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        fg_card.add_css_class("aether-card")
        fg_title = Gtk.Label(label="Frame Generation & OptiScaler", xalign=0.0)
        fg_title.add_css_class("aether-section-title")
        fg_card.append(fg_title)

        for fid, flabel, fdesc in FRAME_GEN_MODES:
            b = Gtk.Button()
            b.add_css_class("aether-mode-btn")
            b.set_cursor_from_name("pointer")
            bx = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            l1 = Gtk.Label(label=flabel, xalign=0.0)
            l1.add_css_class("aether-mode-title")
            l2 = Gtk.Label(label=fdesc, xalign=0.0)
            l2.add_css_class("aether-muted")
            bx.append(l1)
            bx.append(l2)
            b.set_child(bx)
            b.connect("clicked", lambda _btn, k=fid: self._select_fg(k))
            self._fg_buttons[fid] = b
            fg_card.append(b)

        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        fg_card.append(sep)

        # OptiScaler toggle
        opt_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        opt_txt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        opt_txt.set_hexpand(True)
        ol1 = Gtk.Label(label="OptiScaler Mod Köprüsü (dxgi=n,b)", xalign=0.0)
        ol1.add_css_class("aether-mode-title")
        ol2 = Gtk.Label(
            label="DLSS desteklemeyen oyunlarda FSR/XeSS üzerinden DLSS & Frame Gen enjeksiyonu için.",
            xalign=0.0,
        )
        ol2.add_css_class("aether-muted")
        ol2.set_wrap(True)
        opt_txt.append(ol1)
        opt_txt.append(ol2)

        self.opti_switch = Gtk.Switch()
        self.opti_switch.set_active(config.optiscaler_enabled)
        self.opti_switch.set_valign(Gtk.Align.CENTER)
        self.opti_switch.connect("state-set", self._on_opti_toggle)

        opt_row.append(opt_txt)
        opt_row.append(self.opti_switch)
        fg_card.append(opt_row)

        # Custom DLL overrides entry
        ov_lbl = Gtk.Label(label="Özel Mod DLL Override (WINEDLLOVERRIDES)", xalign=0.0)
        ov_lbl.add_css_class("aether-muted")
        fg_card.append(ov_lbl)

        self.dll_entry = Gtk.Entry()
        self.dll_entry.set_placeholder_text("Örn: dinput8=n,b;version=n,b")
        self.dll_entry.set_text(config.dll_overrides)
        self.dll_entry.connect("changed", self._on_dll_changed)
        fg_card.append(self.dll_entry)

        mid_row.append(fg_card)
        root.append(mid_row)

        # --- Generated NVAPI / Proton Env Preview ---
        env_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        env_card.add_css_class("aether-card-subtle")
        e_title = Gtk.Label(label="Üretilen DLSS / Mod Ortam Değişkenleri", xalign=0.0)
        e_title.add_css_class("aether-metric-title")
        env_card.append(e_title)

        self.env_preview_lbl = Gtk.Label(label="", xalign=0.0)
        self.env_preview_lbl.set_selectable(True)
        self.env_preview_lbl.set_wrap(True)
        self.env_preview_lbl.set_wrap_mode(Pango.WrapMode.CHAR)
        self.env_preview_lbl.set_max_width_chars(60)
        self.env_preview_lbl.add_css_class("aether-muted")
        env_card.append(self.env_preview_lbl)

        root.append(env_card)

        # --- DLSS Swapper & OptiScaler Local Library ---
        ensure_swapper_dirs()
        swap_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        swap_card.add_css_class("aether-card")
        s_title = Gtk.Label(label="DLSS Swapper & OptiScaler Kütüphanesi", xalign=0.0)
        s_title.add_css_class("aether-section-title")
        swap_card.append(s_title)

        dlls = list_library_dlss_dlls()
        optis = list_optiscaler_files()
        s_desc = Gtk.Label(
            label=f"Kütüphanedeki DLSS DLL: {len(dlls)} dosya   •   OptiScaler dosyası: {len(optis)} dosya",
            xalign=0.0,
        )
        s_desc.add_css_class("aether-muted")
        swap_card.append(s_desc)

        s_btns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        b_dll = Gtk.Button(label="DLSS DLL Klasörünü Aç")
        b_dll.add_css_class("aether-ghost-btn")
        b_dll.set_cursor_from_name("pointer")
        b_dll.connect("clicked", lambda _b: subprocess.Popen(["xdg-open", str(DLSS_LIBRARY_DIR)]))

        b_opti = Gtk.Button(label="OptiScaler Klasörünü Aç")
        b_opti.add_css_class("aether-ghost-btn")
        b_opti.set_cursor_from_name("pointer")
        b_opti.connect("clicked", lambda _b: subprocess.Popen(["xdg-open", str(OPTISCALER_DIR)]))

        s_btns.append(b_dll)
        s_btns.append(b_opti)
        swap_card.append(s_btns)
        root.append(swap_card)

        # --- Lossless Scaling Vulkan (lsfg-vk v2) Frame Generation Card ---
        lsfg_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        lsfg_card.add_css_class("aether-card-hero")

        l_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        lt_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        lt_box.set_hexpand(True)
        lt = Gtk.Label(label="Lossless Scaling (lsfg-vk) — Evrensel Frame Generation", xalign=0.0)
        lt.add_css_class("aether-section-title")
        ld = Gtk.Label(
            label=f"DLSS Frame Gen olmayan oyunlarda (Genshin Impact, Steam, emülatörler) 2x/3x/4x kare üretimi sağlar. Yapılandırma: {LSFG_CONF}",
            xalign=0.0,
        )
        ld.add_css_class("aether-muted")
        ld.set_wrap(True)
        lt_box.append(lt)
        lt_box.append(ld)

        lsfg_ok = is_lsfg_installed()
        lsfg_pill = Gtk.Label(label="lsfg-vk Kurulu ✓" if lsfg_ok else "lsfg-vk Eksik")
        lsfg_pill.add_css_class("aether-pill")
        if not lsfg_ok:
            lsfg_pill.add_css_class("aether-pill-warn")
        lsfg_pill.set_valign(Gtk.Align.START)

        l_hdr.append(lt_box)
        l_hdr.append(lsfg_pill)
        lsfg_card.append(l_hdr)

        # Existing profiles list
        self.lsfg_list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        lsfg_card.append(self.lsfg_list_box)

        # Add / Update profile form
        form_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.lsfg_exe_entry = Gtk.Entry()
        self.lsfg_exe_entry.set_placeholder_text("Oyun / Exe adı (örn: GenshinImpact.exe, cs2, java)")
        self.lsfg_exe_entry.set_hexpand(True)
        form_row.append(self.lsfg_exe_entry)

        for mult in (2, 3, 4):
            b = Gtk.Button(label=f"{mult}x FG")
            b.add_css_class("aether-ghost-btn")
            b.set_cursor_from_name("pointer")
            b.connect("clicked", lambda _btn, m=mult: self._set_lsfg_mult(m))
            self._lsfg_mult_btns[mult] = b
            form_row.append(b)
        lsfg_card.append(form_row)

        opts_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.lsfg_flow_lbl = Gtk.Label(label="Flow Scale: %85", xalign=0.0)
        self.lsfg_flow_lbl.add_css_class("aether-muted")
        self.lsfg_flow_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 50, 100, 5)
        self.lsfg_flow_scale.set_value(85)
        self.lsfg_flow_scale.set_hexpand(True)
        self.lsfg_flow_scale.connect(
            "value-changed",
            lambda sc: self.lsfg_flow_lbl.set_text(f"Flow Scale: %{int(round(sc.get_value()))}"),
        )

        self.lsfg_perf_sw = Gtk.Switch()
        self.lsfg_perf_sw.set_active(True)
        self.lsfg_perf_sw.set_valign(Gtk.Align.CENTER)
        p_lbl = Gtk.Label(label="Performance Mode", xalign=0.0)
        p_lbl.add_css_class("aether-muted")

        save_lsfg_btn = Gtk.Button(label="Profili Kaydet (conf.toml)")
        save_lsfg_btn.add_css_class("aether-action-btn")
        save_lsfg_btn.set_cursor_from_name("pointer")
        save_lsfg_btn.connect("clicked", self._save_lsfg_profile)

        opts_row.append(self.lsfg_flow_lbl)
        opts_row.append(self.lsfg_flow_scale)
        opts_row.append(p_lbl)
        opts_row.append(self.lsfg_perf_sw)
        opts_row.append(save_lsfg_btn)
        lsfg_card.append(opts_row)

        root.append(lsfg_card)

        self.set_child(root)
        self.sync_ui()
        self._refresh_lsfg_ui()

    def _select_version(self, vid: str) -> None:
        self._config.dlss_version = vid
        self._on_changed()
        self.sync_ui()

    def _select_quality(self, qid: str) -> None:
        self._config.dlss_quality = qid
        self._on_changed()
        self.sync_ui()

    def _select_fg(self, fid: str) -> None:
        self._config.dlss_frame_gen = fid
        self._on_changed()
        self.sync_ui()

    def _on_opti_toggle(self, _sw: Gtk.Switch, state: bool) -> bool:
        self._config.optiscaler_enabled = state
        self._on_changed()
        self._refresh_preview()
        return False

    def _on_dll_changed(self, entry: Gtk.Entry) -> None:
        self._config.dll_overrides = entry.get_text().strip()
        self._on_changed()
        self._refresh_preview()

    def _refresh_preview(self) -> None:
        env = build_dlss_env(
            dlss_version=self._config.dlss_version,
            dlss_quality=self._config.dlss_quality,
            frame_gen=self._config.dlss_frame_gen,
            optiscaler=self._config.optiscaler_enabled,
            dll_overrides=self._config.dll_overrides,
        )
        if not env:
            self.env_preview_lbl.set_text("Oyun varsayılanı aktif (ek DLSS/mod bayrağı yok).")
        else:
            self.env_preview_lbl.set_text(" ".join(f"{k}={v}" for k, v in env.items()))

    def sync_ui(self) -> None:
        for k, b in self._ver_buttons.items():
            b.add_css_class("selected") if k == self._config.dlss_version else b.remove_css_class("selected")
        for k, b in self._qual_buttons.items():
            b.add_css_class("selected") if k == self._config.dlss_quality else b.remove_css_class("selected")
        for k, b in self._fg_buttons.items():
            b.add_css_class("selected") if k == self._config.dlss_frame_gen else b.remove_css_class("selected")
        self._refresh_preview()

    def _set_lsfg_mult(self, mult: int) -> None:
        self._lsfg_mult = mult
        self._sync_lsfg_mult_btns()

    def _sync_lsfg_mult_btns(self) -> None:
        for m, b in self._lsfg_mult_btns.items():
            if m == self._lsfg_mult:
                b.add_css_class("aether-action-btn")
                b.remove_css_class("aether-ghost-btn")
            else:
                b.remove_css_class("aether-action-btn")
                b.add_css_class("aether-ghost-btn")

    def _save_lsfg_profile(self, _btn: Gtk.Button) -> None:
        exe = self.lsfg_exe_entry.get_text().strip()
        if not exe:
            return
        flow = round(self.lsfg_flow_scale.get_value() / 100.0, 2)
        upsert_lsfg_profile(
            exe_name=exe,
            multiplier=self._lsfg_mult,
            flow_scale=flow,
            perf_mode=self.lsfg_perf_sw.get_active(),
        )
        self.lsfg_exe_entry.set_text("")
        self._refresh_lsfg_ui()

    def _delete_lsfg_profile(self, idx: int) -> None:
        remove_lsfg_profile(idx)
        self._refresh_lsfg_ui()

    def _refresh_lsfg_ui(self) -> None:
        self._sync_lsfg_mult_btns()
        child = self.lsfg_list_box.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            self.lsfg_list_box.remove(child)
            child = nxt

        cfg = load_lsfg_config()
        if not cfg.profiles:
            lbl = Gtk.Label(label="Kayıtlı lsfg-vk profili yok. Aşağıdan ekleyebilirsin.", xalign=0.0)
            lbl.add_css_class("aether-muted")
            self.lsfg_list_box.append(lbl)
            return

        for idx, p in enumerate(cfg.profiles):
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            row.add_css_class("aether-opt-row")
            act_str = ", ".join(p.active_in) if isinstance(p.active_in, list) else str(p.active_in)
            lbl = Gtk.Label(label=f"{p.name}  ({act_str})", xalign=0.0)
            lbl.add_css_class("aether-mode-title")
            lbl.set_hexpand(True)
            lbl.set_ellipsize(3)

            badge = Gtk.Label(label=f"{p.multiplier}x • %{int(round(p.flow_scale*100))}")
            badge.add_css_class("aether-pill")

            del_btn = Gtk.Button(label="Sil")
            del_btn.add_css_class("aether-ghost-btn")
            del_btn.set_cursor_from_name("pointer")
            del_btn.connect("clicked", lambda _b, i=idx: self._delete_lsfg_profile(i))

            row.append(lbl)
            row.append(badge)
            row.append(del_btn)
            self.lsfg_list_box.append(row)
