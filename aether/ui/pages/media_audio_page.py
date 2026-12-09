"""Audio, Fan-Noise Cancellation, Instant Replay (NVENC), Video Recording & Screenshot page."""

from __future__ import annotations

import threading
from typing import Callable

from gi.repository import Gdk, GLib, Gtk

from aether.audio import EQ_PROFILES, AudioController
from aether.config import AetherConfig
from aether.recorder import SHOTS_DIR, VIDEOS_DIR, RecorderService, is_gsr_installed


class MediaAudioPage(Gtk.ScrolledWindow):
    def __init__(
        self,
        config: AetherConfig,
        recorder: RecorderService,
        audio: AudioController,
        on_changed: Callable[[], None],
    ) -> None:
        super().__init__()
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.set_vexpand(True)

        self._config = config
        self._recorder = recorder
        self._audio = audio
        self._on_changed = on_changed
        self._sec_btns: dict[int, Gtk.Button] = {}
        self._fps_btns: dict[int, Gtk.Button] = {}
        self._qual_btns: dict[str, Gtk.Button] = {}
        self._eq_btns: dict[str, Gtk.Button] = {}
        self._syncing = False

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        root.set_margin_top(2)
        root.set_margin_bottom(14)

        # --- Card 1: ShadowPlay-style Instant Replay, Video Recording & Screenshot ---
        rec_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        rec_card.add_css_class("aether-card-hero")

        r_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        rt_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        rt_box.set_hexpand(True)
        from aether.sysinfo import get_system_profile
        prof = get_system_profile()
        enc_lbl = "NVENC" if prof.gpu_vendor == "nvidia" else "VA-API / Donanım"
        r_title = Gtk.Label(label="Anlık Klip (Instant Replay) & Ekran Kaydı", xalign=0.0)
        r_title.add_css_class("aether-section-title")
        r_sub = Gtk.Label(
            label=f"{prof.gpu_name} ({enc_lbl}) ile sıfıra yakın FPS kaybıyla klip al. Videolar: {VIDEOS_DIR} • Kareler: {SHOTS_DIR}",
            xalign=0.0,
        )
        r_sub.add_css_class("aether-muted")
        r_sub.set_wrap(True)
        rt_box.append(r_title)
        rt_box.append(r_sub)

        gsr_ok = is_gsr_installed()
        self.gsr_pill = Gtk.Label(label=f"{enc_lbl} Kayıt Hazır ✓" if gsr_ok else "gpu-screen-recorder Eksik")
        self.gsr_pill.add_css_class("aether-pill")
        if not gsr_ok:
            self.gsr_pill.add_css_class("aether-pill-warn")
        self.gsr_pill.set_valign(Gtk.Align.START)

        r_hdr.append(rt_box)
        r_hdr.append(self.gsr_pill)
        rec_card.append(r_hdr)

        if not gsr_ok:
            warn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            warn_row.add_css_class("aether-card-warn")
            wl = Gtk.Label(
                label="Anlık Klip / Video kaydı için kur: paru -S gpu-screen-recorder  (Ekran görüntüsü Spectacle ile şimdi çalışır)",
                xalign=0.0,
            )
            wl.add_css_class("aether-muted")
            wl.set_hexpand(True)
            wl.set_wrap(True)
            cp = Gtk.Button(label="Kopyala")
            cp.add_css_class("aether-ghost-btn")
            cp.set_cursor_from_name("pointer")
            cp.connect("clicked", lambda _b: self._copy("paru -S gpu-screen-recorder", cp))
            warn_row.append(wl)
            warn_row.append(cp)
            rec_card.append(warn_row)

        # Config strip: Duration + FPS + Quality
        cfg_grid = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        cfg_grid.set_homogeneous(True)

        dur_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        dur_box.append(self._sublabel("Klip Tampon Süresi"))
        dur_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        dur_row.set_homogeneous(True)
        for sec, lbl in ((30, "30 sn"), (60, "60 sn"), (120, "120 sn")):
            b = Gtk.Button(label=lbl)
            b.add_css_class("aether-ghost-btn")
            b.set_cursor_from_name("pointer")
            b.connect("clicked", lambda _btn, v=sec: self._set_cfg("replay_seconds", v))
            self._sec_btns[sec] = b
            dur_row.append(b)
        dur_box.append(dur_row)
        cfg_grid.append(dur_box)

        fps_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        fps_box.append(self._sublabel("Kayıt FPS"))
        fps_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        fps_row.set_homogeneous(True)
        for fps in (60, 120):
            b = Gtk.Button(label=f"{fps} FPS")
            b.add_css_class("aether-ghost-btn")
            b.set_cursor_from_name("pointer")
            b.connect("clicked", lambda _btn, v=fps: self._set_cfg("replay_fps", v))
            self._fps_btns[fps] = b
            fps_row.append(b)
        fps_box.append(fps_row)
        cfg_grid.append(fps_box)

        q_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        q_box.append(self._sublabel("Video Kalitesi"))
        q_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        q_row.set_homogeneous(True)
        for qid, qlbl in (("medium", "Orta"), ("high", "Yüksek"), ("very_high", "Çok Yüksek")):
            b = Gtk.Button(label=qlbl)
            b.add_css_class("aether-ghost-btn")
            b.set_cursor_from_name("pointer")
            b.connect("clicked", lambda _btn, k=qid: self._set_cfg("replay_quality", k))
            self._qual_btns[qid] = b
            q_row.append(b)
        q_box.append(q_row)
        cfg_grid.append(q_box)
        rec_card.append(cfg_grid)

        # Action Buttons Row
        act_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        act_row.set_homogeneous(True)

        self.replay_toggle_btn = Gtk.Button(label="Anlık Klibi Başlat")
        self.replay_toggle_btn.add_css_class("aether-action-btn")
        self.replay_toggle_btn.set_cursor_from_name("pointer")
        self.replay_toggle_btn.connect("clicked", self._toggle_replay)

        self.save_clip_btn = Gtk.Button(label="Son Klibi Kaydet")
        self.save_clip_btn.add_css_class("aether-ghost-btn")
        self.save_clip_btn.set_cursor_from_name("pointer")
        self.save_clip_btn.connect("clicked", self._save_clip)

        self.rec_toggle_btn = Gtk.Button(label="Video Kaydı Başlat")
        self.rec_toggle_btn.add_css_class("aether-ghost-btn")
        self.rec_toggle_btn.set_cursor_from_name("pointer")
        self.rec_toggle_btn.connect("clicked", self._toggle_recording)

        self.shot_btn = Gtk.Button(label="Ekran Görüntüsü Al")
        self.shot_btn.add_css_class("aether-action-btn")
        self.shot_btn.set_cursor_from_name("pointer")
        self.shot_btn.connect("clicked", self._take_shot)

        act_row.append(self.replay_toggle_btn)
        act_row.append(self.save_clip_btn)
        act_row.append(self.rec_toggle_btn)
        act_row.append(self.shot_btn)
        rec_card.append(act_row)

        self.rec_status_lbl = Gtk.Label(label="Hazır", xalign=0.0)
        self.rec_status_lbl.add_css_class("aether-muted")
        rec_card.append(self.rec_status_lbl)
        root.append(rec_card)

        # --- Card 2: Fan-Noise Cancellation & PipeWire Audio EQ ---
        aud_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        aud_card.add_css_class("aether-card")

        a_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        a_title = Gtk.Label(label="Mikrofon Fan Gürültü Engelleme & Oyun Ses Merkezi", xalign=0.0)
        a_title.add_css_class("aether-section-title")
        a_title.set_hexpand(True)
        self.aud_pill = Gtk.Label(label="PipeWire Aktif")
        self.aud_pill.add_css_class("aether-pill")
        a_hdr.append(a_title)
        a_hdr.append(self.aud_pill)
        aud_card.append(a_hdr)

        # Mic Noise Cancellation Switch
        nc_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        nc_txt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        nc_txt.set_hexpand(True)
        nct1 = Gtk.Label(label="WebRTC Fan Gürültü Engelleme (Two-Way AI Karşılığı)", xalign=0.0)
        nct1.add_css_class("aether-mode-title")
        nct2 = Gtk.Label(
            label="Turbo fan açıldığında bile arka plan fan ve uğultu sesini filtreleyip temiz mikrofon çıkışı oluşturur.",
            xalign=0.0,
        )
        nct2.add_css_class("aether-muted")
        nct2.set_wrap(True)
        nc_txt.append(nct1)
        nc_txt.append(nct2)

        self.nc_switch = Gtk.Switch()
        self.nc_switch.set_active(config.mic_noise_cancel)
        self.nc_switch.set_valign(Gtk.Align.CENTER)
        self.nc_switch.connect("state-set", self._on_nc_toggle)
        nc_row.append(nc_txt)
        nc_row.append(self.nc_switch)
        aud_card.append(nc_row)

        # EQ Profiles
        aud_card.append(self._sublabel("Oyun Ses EQ Profili (PipeWire Filter-Chain)"))
        eq_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        eq_row.set_homogeneous(True)
        for pid, plbl, pdesc in EQ_PROFILES:
            b = Gtk.Button(label=plbl)
            b.add_css_class("aether-ghost-btn")
            b.set_tooltip_text(pdesc)
            b.set_cursor_from_name("pointer")
            b.connect("clicked", lambda _btn, k=pid: self._select_eq(k))
            self._eq_btns[pid] = b
            eq_row.append(b)
        aud_card.append(eq_row)

        # Output & Mic Volume Sliders + Mute
        vol_cols = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        vol_cols.set_homogeneous(True)

        # Output volume
        out_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        out_top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.out_lbl = Gtk.Label(label="Çıkış Sesi: —%", xalign=0.0)
        self.out_lbl.add_css_class("aether-mode-title")
        self.out_lbl.set_hexpand(True)
        self.out_mute_btn = Gtk.Button(label="Sustur")
        self.out_mute_btn.add_css_class("aether-ghost-btn")
        self.out_mute_btn.set_cursor_from_name("pointer")
        self.out_mute_btn.connect("clicked", self._toggle_out_mute)
        out_top.append(self.out_lbl)
        out_top.append(self.out_mute_btn)
        self.out_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 2)
        self.out_scale.connect("value-changed", self._on_out_vol)
        out_box.append(out_top)
        out_box.append(self.out_scale)

        # Mic volume
        mic_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        mic_top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.mic_lbl = Gtk.Label(label="Mikrofon: —%", xalign=0.0)
        self.mic_lbl.add_css_class("aether-mode-title")
        self.mic_lbl.set_hexpand(True)
        self.mic_mute_btn = Gtk.Button(label="Sustur")
        self.mic_mute_btn.add_css_class("aether-ghost-btn")
        self.mic_mute_btn.set_cursor_from_name("pointer")
        self.mic_mute_btn.connect("clicked", self._toggle_mic_mute)
        mic_top.append(self.mic_lbl)
        mic_top.append(self.mic_mute_btn)
        self.mic_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 2)
        self.mic_scale.connect("value-changed", self._on_mic_vol)
        mic_box.append(mic_top)
        mic_box.append(self.mic_scale)

        vol_cols.append(out_box)
        vol_cols.append(mic_box)
        aud_card.append(vol_cols)

        root.append(aud_card)
        self.set_child(root)
        self.sync_ui()

    @staticmethod
    def _sublabel(text: str) -> Gtk.Label:
        l = Gtk.Label(label=text, xalign=0.0)
        l.add_css_class("aether-muted")
        return l

    def _copy(self, text: str, btn: Gtk.Button) -> None:
        display = Gdk.Display.get_default()
        if display:
            display.get_clipboard().set(text)
            btn.set_label("Kopyalandı ✓")

    def _set_cfg(self, attr: str, value) -> None:
        setattr(self._config, attr, value)
        self._on_changed()
        self.sync_ui()

    def _toggle_replay(self, _btn: Gtk.Button) -> None:
        if self._recorder.is_replay_running:
            _ok, msg = self._recorder.stop_replay()
        else:
            _ok, msg = self._recorder.start_replay(
                seconds=self._config.replay_seconds,
                fps=self._config.replay_fps,
                quality=self._config.replay_quality,
            )
        self.rec_status_lbl.set_text(msg)
        self.sync_ui()

    def _save_clip(self, _btn: Gtk.Button) -> None:
        _ok, msg = self._recorder.save_replay_clip()
        self.rec_status_lbl.set_text(msg)

    def _toggle_recording(self, _btn: Gtk.Button) -> None:
        if self._recorder.is_recording_running:
            _ok, msg = self._recorder.stop_recording()
        else:
            _ok, msg = self._recorder.start_recording(
                fps=self._config.replay_fps,
                quality=self._config.replay_quality,
            )
        self.rec_status_lbl.set_text(msg)
        self.sync_ui()

    def _take_shot(self, _btn: Gtk.Button) -> None:
        self.shot_btn.set_sensitive(False)

        def _worker() -> None:
            _ok, msg = self._recorder.take_screenshot()
            def _ui() -> bool:
                self.shot_btn.set_sensitive(True)
                self.rec_status_lbl.set_text(msg)
                return False
            GLib.idle_add(_ui)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_nc_toggle(self, _sw: Gtk.Switch, state: bool) -> bool:
        if self._syncing:
            return False
        self._config.mic_noise_cancel = state
        self._on_changed()

        def _worker() -> None:
            _ok, msg = self._audio.set_mic_noise_cancel(state)
            GLib.idle_add(lambda: (self.aud_pill.set_text(msg), False)[1])

        threading.Thread(target=_worker, daemon=True).start()
        return False

    def _select_eq(self, profile_id: str) -> None:
        self._config.audio_eq_profile = profile_id
        self._on_changed()
        self.sync_ui()

        def _worker() -> None:
            _ok, msg = self._audio.set_eq_profile(profile_id)
            GLib.idle_add(lambda: (self.aud_pill.set_text(msg), False)[1])

        threading.Thread(target=_worker, daemon=True).start()

    def _on_out_vol(self, scale: Gtk.Scale) -> None:
        if self._syncing:
            return
        v = int(round(scale.get_value()))
        self.out_lbl.set_text(f"Çıkış Sesi: %{v}")
        threading.Thread(target=lambda: self._audio.set_output_volume(v), daemon=True).start()

    def _on_mic_vol(self, scale: Gtk.Scale) -> None:
        if self._syncing:
            return
        v = int(round(scale.get_value()))
        self.mic_lbl.set_text(f"Mikrofon: %{v}")
        threading.Thread(target=lambda: self._audio.set_mic_volume(v), daemon=True).start()

    def _toggle_out_mute(self, _btn: Gtk.Button) -> None:
        muted = self._audio.toggle_output_mute()
        self.out_mute_btn.set_label("Sesi Aç" if muted else "Sustur")

    def _toggle_mic_mute(self, _btn: Gtk.Button) -> None:
        muted = self._audio.toggle_mic_mute()
        self.mic_mute_btn.set_label("Mikrofon Aç" if muted else "Sustur")

    @staticmethod
    def _highlight(btn_map: dict, active) -> None:
        for k, b in btn_map.items():
            if k == active:
                b.add_css_class("aether-action-btn")
                b.remove_css_class("aether-ghost-btn")
            else:
                b.remove_css_class("aether-action-btn")
                b.add_css_class("aether-ghost-btn")

    def sync_ui(self) -> None:
        self._highlight(self._sec_btns, self._config.replay_seconds)
        self._highlight(self._fps_btns, self._config.replay_fps)
        self._highlight(self._qual_btns, self._config.replay_quality)
        self._highlight(self._eq_btns, self._config.audio_eq_profile)

        self.replay_toggle_btn.set_label(
            "Anlık Klibi Durdur" if self._recorder.is_replay_running else "Anlık Klibi Başlat"
        )
        self.rec_toggle_btn.set_label(
            "Video Kaydını Durdur" if self._recorder.is_recording_running else "Video Kaydı Başlat"
        )

        st = self._audio.get_state()
        self._syncing = True
        self.nc_switch.set_active(self._config.mic_noise_cancel)
        self.out_scale.set_value(min(100, st["out_vol"]))
        self.mic_scale.set_value(min(100, st["mic_vol"]))
        self._syncing = False

        self.out_lbl.set_text(f"Çıkış Sesi: %{st['out_vol']}")
        self.out_mute_btn.set_label("Sesi Aç" if st["out_muted"] else "Sustur")
        self.mic_lbl.set_text(f"Mikrofon: %{st['mic_vol']}")
        self.mic_mute_btn.set_label("Mikrofon Aç" if st["mic_muted"] else "Sustur")
