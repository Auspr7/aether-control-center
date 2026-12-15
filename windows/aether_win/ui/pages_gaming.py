"""Gaming UI Pages for Aether Windows: Enchant, Minecraft Shaders, DLSS/Mods, Media & Audio."""

from __future__ import annotations

import os
import subprocess
import sys

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from aether_win.config import AetherConfig
from aether_win.dlss import (
    DLSS_QUALITIES,
    DLSS_VERSIONS,
    FRAME_GEN_MODES,
    DLSS_LIBRARY_DIR,
    OPTISCALER_DIR,
    ensure_swapper_dirs,
    list_library_dlss_dlls,
    list_optiscaler_files,
)
from aether_win.enchant import (
    AA_OPTIONS,
    ENCHANT_LEVELS,
    FPS_LIMIT_OPTIONS,
    RESHADE_PRESET,
    apply_enchant_to_minecraft,
    restore_minecraft_backup,
    write_reshade_preset,
)
from aether_win.mc_shaders import SHADER_PRESETS, apply_shader_preset, get_mc_render_status, install_euphoria_bundle_async, switch_render_engine
from aether_win.media_audio import AUDIO_EQ_PROFILES, open_windows_sound_mixer, set_master_volume, take_screenshot, toggle_master_mute, trigger_windows_replay_clip
from aether_win.sysinfo import get_system_profile


def _set_selected(btn: QPushButton, active: bool) -> None:
    btn.setProperty("selected", active)
    btn.style().unpolish(btn)
    btn.style().polish(btn)


class EnchantPage(QScrollArea):
    def __init__(self, config: AetherConfig, on_changed) -> None:
        super().__init__()
        self.setWidgetResizable(True)
        self._config = config
        self._on_changed = on_changed
        self._lvl_btns: dict[int, QPushButton] = {}
        self._aa_btns: dict[str, QPushButton] = {}
        self._fps_btns: dict[int, QPushButton] = {}

        inner = QWidget()
        root = QVBoxLayout(inner)
        root.setContentsMargins(2, 2, 8, 12)
        root.setSpacing(12)

        card = QFrame()
        card.setObjectName("HeroCard")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(14, 14, 14, 14)
        cl.setSpacing(10)

        hdr = QHBoxLayout()
        t = QLabel("Aether Enchant & FPS Motoru (ReShade + Minecraft)")
        t.setObjectName("SectionTitle")
        self.ench_chk = QCheckBox("Enchant Aktif")
        self.ench_chk.setChecked(config.enchant_enabled)
        self.ench_chk.toggled.connect(self._toggle_ench)
        hdr.addWidget(t, 1)
        hdr.addWidget(self.ench_chk)
        cl.addLayout(hdr)

        lvl_row = QHBoxLayout()
        for lvl, sp in ENCHANT_LEVELS.items():
            b = QPushButton(f"Seviye {sp.roman}")
            b.setToolTip(sp.desc)
            b.clicked.connect(lambda _c=False, k=lvl: self._select_lvl(k))
            self._lvl_btns[lvl] = b
            lvl_row.addWidget(b)
        cl.addLayout(lvl_row)

        self.sharp_lbl = QLabel(f"Keskinlik (CAS): {config.enchant_sharpness:.2f}")
        self.sharp_sl = QSlider(Qt.Orientation.Horizontal)
        self.sharp_sl.setRange(0, 100)
        self.sharp_sl.setValue(int(config.enchant_sharpness * 100))
        self.sharp_sl.valueChanged.connect(lambda v: self._set_val("enchant_sharpness", v / 100.0))

        self.vib_lbl = QLabel(f"Renk Canlılığı (Vibrance): {config.enchant_vibrance:.2f}")
        self.vib_sl = QSlider(Qt.Orientation.Horizontal)
        self.vib_sl.setRange(0, 100)
        self.vib_sl.setValue(int(config.enchant_vibrance * 100))
        self.vib_sl.valueChanged.connect(lambda v: self._set_val("enchant_vibrance", v / 100.0))

        cl.addWidget(self.sharp_lbl)
        cl.addWidget(self.sharp_sl)
        cl.addWidget(self.vib_lbl)
        cl.addWidget(self.vib_sl)

        aa_row = QHBoxLayout()
        for code, lbl, _d in AA_OPTIONS:
            b = QPushButton(lbl)
            b.clicked.connect(lambda _c=False, k=code: self._set_aa(k))
            self._aa_btns[code] = b
            aa_row.addWidget(b)
        cl.addLayout(aa_row)

        fps_row = QHBoxLayout()
        for lim, lbl in FPS_LIMIT_OPTIONS:
            b = QPushButton(lbl)
            b.clicked.connect(lambda _c=False, k=lim: self._set_fps(k))
            self._fps_btns[lim] = b
            fps_row.addWidget(b)
        cl.addLayout(fps_row)

        act_row = QHBoxLayout()
        mc_btn = QPushButton("Minecraft'a Doğrudan Uygula")
        mc_btn.setObjectName("ActionBtn")
        mc_btn.clicked.connect(lambda: self.status_lbl.setText(apply_enchant_to_minecraft(self._config.enchant_level, True)[1]))
        rst_btn = QPushButton("Minecraft Yedeğe Dön")
        rst_btn.clicked.connect(lambda: self.status_lbl.setText(restore_minecraft_backup()[1]))
        rs_btn = QPushButton("ReShade Preset Yaz")
        rs_btn.clicked.connect(self._write_rs)
        act_row.addWidget(mc_btn)
        act_row.addWidget(rst_btn)
        act_row.addWidget(rs_btn)
        cl.addLayout(act_row)

        self.status_lbl = QLabel(f"ReShade Preset Konumu: {RESHADE_PRESET}")
        self.status_lbl.setObjectName("MutedLabel")
        self.status_lbl.setWordWrap(True)
        cl.addWidget(self.status_lbl)

        root.addWidget(card)
        root.addStretch()
        self.setWidget(inner)
        self.sync_ui()

    def _toggle_ench(self, st: bool) -> None:
        self._config.enchant_enabled = st
        self._write_rs()
        self._on_changed()

    def _select_lvl(self, lvl: int) -> None:
        sp = ENCHANT_LEVELS[lvl]
        self._config.enchant_level = lvl
        self._config.enchant_sharpness = sp.sharpness
        self._config.enchant_vibrance = sp.vibrance
        self._config.anti_aliasing = sp.default_aa
        self._config.tonemapping_enabled = sp.tonemap
        self._config.debanding_enabled = sp.deband
        self.sharp_sl.setValue(int(sp.sharpness * 100))
        self.vib_sl.setValue(int(sp.vibrance * 100))
        self._write_rs()
        self.sync_ui()
        self._on_changed()

    def _set_val(self, attr: str, val: float) -> None:
        setattr(self._config, attr, val)
        self.sharp_lbl.setText(f"Keskinlik (CAS): {self._config.enchant_sharpness:.2f}")
        self.vib_lbl.setText(f"Renk Canlılığı (Vibrance): {self._config.enchant_vibrance:.2f}")
        self._write_rs()
        self._on_changed()

    def _set_aa(self, code: str) -> None:
        self._config.anti_aliasing = code
        self._write_rs()
        self.sync_ui()
        self._on_changed()

    def _set_fps(self, lim: int) -> None:
        self._config.fps_limit = lim
        self.sync_ui()
        self._on_changed()

    def _write_rs(self) -> None:
        p = write_reshade_preset(
            self._config.enchant_level,
            self._config.enchant_sharpness,
            self._config.enchant_vibrance,
            self._config.anti_aliasing,
            self._config.tonemapping_enabled,
            self._config.debanding_enabled,
        )
        self.status_lbl.setText(f"ReShade preset güncellendi: {p}")

    def sync_ui(self) -> None:
        self.ench_chk.setChecked(self._config.enchant_enabled)
        for lvl, b in self._lvl_btns.items():
            _set_selected(b, lvl == self._config.enchant_level)
        for k, b in self._aa_btns.items():
            _set_selected(b, k == self._config.anti_aliasing)
        for k, b in self._fps_btns.items():
            _set_selected(b, k == self._config.fps_limit)


class McShadersPage(QScrollArea):
    _prog_sig = Signal(str)
    _done_sig = Signal(bool, str)

    def __init__(self, config: AetherConfig, on_changed) -> None:
        super().__init__()
        self.setWidgetResizable(True)
        self._config = config
        self._on_changed = on_changed
        self._style = "unbound"
        self._preset = "balanced"
        self._prog_sig.connect(lambda m: self.status_lbl.setText(m))
        self._done_sig.connect(self._on_inst_done)

        inner = QWidget()
        root = QVBoxLayout(inner)
        root.setContentsMargins(2, 2, 8, 12)
        root.setSpacing(12)

        c1 = QFrame()
        c1.setObjectName("Card")
        c1l = QVBoxLayout(c1)
        c1l.setContentsMargins(14, 14, 14, 14)
        c1l.addWidget(QLabel("Minecraft Render Motoru Değiştirici (Windows %APPDATA%\\.minecraft)"))
        sw = QHBoxLayout()
        self.vk_btn = QPushButton("VulkanMod (Saf Maks. FPS)")
        self.vk_btn.clicked.connect(lambda: self._switch("vulkan"))
        self.ir_btn = QPushButton("Sodium + Iris + Euphoria (Gerçek Shader)")
        self.ir_btn.clicked.connect(lambda: self._switch("iris"))
        sw.addWidget(self.vk_btn)
        sw.addWidget(self.ir_btn)
        c1l.addLayout(sw)
        root.addWidget(c1)

        c2 = QFrame()
        c2.setObjectName("HeroCard")
        c2l = QVBoxLayout(c2)
        c2l.setContentsMargins(14, 14, 14, 14)
        c2l.addWidget(QLabel("Tek Tıkla Complementary Shaders + Euphoria Patches Kurulumu (Modrinth)"))

        st_row = QHBoxLayout()
        self.ub_btn = QPushButton("Complementary Unbound")
        self.ub_btn.clicked.connect(lambda: self._set_style("unbound"))
        self.ri_btn = QPushButton("Complementary Reimagined")
        self.ri_btn.clicked.connect(lambda: self._set_style("reimagined"))
        st_row.addWidget(self.ub_btn)
        st_row.addWidget(self.ri_btn)
        c2l.addLayout(st_row)

        pr_row = QHBoxLayout()
        self._pr_btns: dict[str, QPushButton] = {}
        for pid, pdata in SHADER_PRESETS.items():
            b = QPushButton(pdata["label"].split("(")[0].strip())
            b.clicked.connect(lambda _c=False, k=pid: self._set_preset(k))
            self._pr_btns[pid] = b
            pr_row.addWidget(b)
        c2l.addLayout(pr_row)

        self.inst_btn = QPushButton("Sodium + Iris + Euphoria + Complementary İndir & Kur")
        self.inst_btn.setObjectName("ActionBtn")
        self.inst_btn.clicked.connect(self._install)
        c2l.addWidget(self.inst_btn)

        self.status_lbl = QLabel("Hazır")
        self.status_lbl.setObjectName("MutedLabel")
        self.status_lbl.setWordWrap(True)
        c2l.addWidget(self.status_lbl)
        root.addWidget(c2)

        root.addStretch()
        self.setWidget(inner)
        self.refresh()

    def _switch(self, mode: str) -> None:
        _ok, msg = switch_render_engine(mode)
        self.status_lbl.setText(msg)
        self.refresh()

    def _set_style(self, s: str) -> None:
        self._style = s
        _set_selected(self.ub_btn, s == "unbound")
        _set_selected(self.ri_btn, s == "reimagined")

    def _set_preset(self, p: str) -> None:
        self._preset = p
        for k, b in self._pr_btns.items():
            _set_selected(b, k == p)
        st = get_mc_render_status()
        if st.active_shader:
            apply_shader_preset(st.active_shader, p)

    def _install(self) -> None:
        self.inst_btn.setEnabled(False)
        install_euphoria_bundle_async(
            self._style,
            self._preset,
            on_progress=lambda m: self._prog_sig.emit(m),
            on_done=lambda ok, m: self._done_sig.emit(ok, m),
        )

    def _on_inst_done(self, _ok: bool, msg: str) -> None:
        self.inst_btn.setEnabled(True)
        self.status_lbl.setText(msg)
        self.refresh()

    def refresh(self) -> None:
        st = get_mc_render_status()
        _set_selected(self.vk_btn, st.engine_mode == "vulkan")
        _set_selected(self.ir_btn, st.engine_mode == "iris")
        self._set_style(self._style)
        for k, b in self._pr_btns.items():
            _set_selected(b, k == self._preset)


class DlssPage(QScrollArea):
    def __init__(self, config: AetherConfig, on_changed) -> None:
        super().__init__()
        self.setWidgetResizable(True)
        self._config = config
        self._on_changed = on_changed
        self._ver_btns: dict[str, QPushButton] = {}
        self._qual_btns: dict[str, QPushButton] = {}
        self._fg_btns: dict[str, QPushButton] = {}

        prof = get_system_profile()
        inner = QWidget()
        root = QVBoxLayout(inner)
        root.setContentsMargins(2, 2, 8, 12)
        root.setSpacing(12)

        vc = QFrame()
        vc.setObjectName("Card")
        vl = QVBoxLayout(vc)
        vl.setContentsMargins(14, 14, 14, 14)
        hdr = QHBoxLayout()
        t = QLabel(f"DLSS / AI Ölçekleme & Modlar ({prof.gpu_name})")
        t.setObjectName("SectionTitle")
        badge = QLabel(f"{prof.gpu_name} • {'DLSS 4 + MFG' if prof.is_rtx50 else ('DLSS Destekli' if prof.gpu_vendor == 'nvidia' else 'OptiScaler / FSR / Lossless')}")
        badge.setObjectName("PillAccent2")
        hdr.addWidget(t, 1)
        hdr.addWidget(badge)
        vl.addLayout(hdr)

        v_row = QHBoxLayout()
        for opt in DLSS_VERSIONS:
            b = QPushButton(f"{opt.title}\n{opt.badge}")
            b.clicked.connect(lambda _c=False, k=opt.id: self._set_cfg("dlss_version", k))
            self._ver_btns[opt.id] = b
            v_row.addWidget(b)
        vl.addLayout(v_row)

        q_row = QHBoxLayout()
        for qid, qname, _qd in DLSS_QUALITIES:
            b = QPushButton(qname)
            b.clicked.connect(lambda _c=False, k=qid: self._set_cfg("dlss_quality", k))
            self._qual_btns[qid] = b
            q_row.addWidget(b)
        vl.addLayout(q_row)

        fg_row = QHBoxLayout()
        for fid, fname, _fd in FRAME_GEN_MODES:
            b = QPushButton(fname)
            b.clicked.connect(lambda _c=False, k=fid: self._set_cfg("dlss_frame_gen", k))
            self._fg_btns[fid] = b
            fg_row.addWidget(b)
        vl.addLayout(fg_row)
        root.addWidget(vc)

        sw_c = QFrame()
        sw_c.setObjectName("Card")
        swl = QVBoxLayout(sw_c)
        swl.setContentsMargins(14, 14, 14, 14)
        ensure_swapper_dirs()
        self.lib_lbl = QLabel(f"Kütüphanedeki DLSS DLL: {len(list_library_dlss_dlls())} • OptiScaler Dosyası: {len(list_optiscaler_files())}")
        self.lib_lbl.setObjectName("MutedLabel")
        swl.addWidget(self.lib_lbl)
        btn_row = QHBoxLayout()
        b1 = QPushButton("DLSS DLL Klasörünü Aç")
        b1.clicked.connect(lambda: os.startfile(str(DLSS_LIBRARY_DIR)) if sys.platform == "win32" else None)
        b2 = QPushButton("OptiScaler Klasörünü Aç")
        b2.clicked.connect(lambda: os.startfile(str(OPTISCALER_DIR)) if sys.platform == "win32" else None)
        btn_row.addWidget(b1)
        btn_row.addWidget(b2)
        swl.addLayout(btn_row)
        root.addWidget(sw_c)

        root.addStretch()
        self.setWidget(inner)
        self.sync_ui()

    def _set_cfg(self, attr: str, val: str) -> None:
        setattr(self._config, attr, val)
        self.sync_ui()
        self._on_changed()

    def sync_ui(self) -> None:
        for k, b in self._ver_btns.items():
            _set_selected(b, k == self._config.dlss_version)
        for k, b in self._qual_btns.items():
            _set_selected(b, k == self._config.dlss_quality)
        for k, b in self._fg_btns.items():
            _set_selected(b, k == self._config.dlss_frame_gen)


class MediaAudioPage(QScrollArea):
    def __init__(self, config: AetherConfig, on_changed) -> None:
        super().__init__()
        self.setWidgetResizable(True)
        self._config = config
        self._on_changed = on_changed
        self._eq_btns: dict[str, QPushButton] = {}

        inner = QWidget()
        root = QVBoxLayout(inner)
        root.setContentsMargins(2, 2, 8, 12)
        root.setSpacing(12)

        rc = QFrame()
        rc.setObjectName("HeroCard")
        rl = QVBoxLayout(rc)
        rl.setContentsMargins(14, 14, 14, 14)
        rl.addWidget(QLabel("Anlık Klip & Windows Ekran Yakalama"))
        btn_row = QHBoxLayout()
        b_shot = QPushButton("Ekran Görüntüsü Al (PNG)")
        b_shot.setObjectName("ActionBtn")
        b_shot.clicked.connect(lambda: self.status_lbl.setText(take_screenshot()[1]))
        b_clip = QPushButton("Son 30sn Klip Kaydet (Win+Alt+G)")
        b_clip.clicked.connect(lambda: self.status_lbl.setText(trigger_windows_replay_clip()[1]))
        btn_row.addWidget(b_shot)
        btn_row.addWidget(b_clip)
        rl.addLayout(btn_row)
        self.status_lbl = QLabel("Hazır")
        self.status_lbl.setObjectName("MutedLabel")
        rl.addWidget(self.status_lbl)
        root.addWidget(rc)

        ac = QFrame()
        ac.setObjectName("Card")
        al = QVBoxLayout(ac)
        al.setContentsMargins(14, 14, 14, 14)
        al.addWidget(QLabel("Windows Ses Kontrolü & EQ Profilleri"))

        ar = QHBoxLayout()
        m_btn = QPushButton("Sesi Sustur / Aç")
        m_btn.clicked.connect(lambda: self.status_lbl.setText(toggle_master_mute()[1]))
        mix_btn = QPushButton("Windows Ses Karıştırıcısını Aç")
        mix_btn.clicked.connect(open_windows_sound_mixer)
        ar.addWidget(m_btn)
        ar.addWidget(mix_btn)
        al.addLayout(ar)

        sl = QSlider(Qt.Orientation.Horizontal)
        sl.setRange(0, 100)
        sl.setValue(80)
        sl.sliderReleased.connect(lambda: self.status_lbl.setText(set_master_volume(sl.value())[1]))
        al.addWidget(sl)

        eq_row = QHBoxLayout()
        for pid, pname, pdesc in AUDIO_EQ_PROFILES:
            b = QPushButton(pname)
            b.setToolTip(pdesc)
            b.clicked.connect(lambda _c=False, k=pid: self._set_eq(k))
            self._eq_btns[pid] = b
            eq_row.addWidget(b)
        al.addLayout(eq_row)
        root.addWidget(ac)

        root.addStretch()
        self.setWidget(inner)
        self._sync_eq()

    def _set_eq(self, pid: str) -> None:
        self._config.audio_eq_profile = pid
        self._sync_eq()
        self._on_changed()

    def _sync_eq(self) -> None:
        for k, b in self._eq_btns.items():
            _set_selected(b, k == self._config.audio_eq_profile)
