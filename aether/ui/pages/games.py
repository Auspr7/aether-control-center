"""Games & NVIDIA App-style Smart Optimization Studio page."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from gi.repository import Gdk, Gtk

from aether.config import AetherConfig
from aether.games import GameEntry, launch_minecraft, launch_steam_game, scan_all_games
from aether.minecraft import apply_minecraft_enchant
from aether.optimizer import (
    GAME_GENRES,
    SLIDER_LABELS,
    generate_optimization_plan,
    guess_genre,
)

AETHER_RUNNER = Path(__file__).resolve().parents[3] / "launch.sh"


class GamesPage(Gtk.ScrolledWindow):
    def __init__(
        self,
        config: AetherConfig,
        on_changed: Callable[[], None],
        on_apply_global: Callable[[dict], None],
    ) -> None:
        super().__init__()
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.set_vexpand(True)

        self._config = config
        self._on_changed = on_changed
        self._on_apply_global = on_apply_global
        self._games: list[GameEntry] = []
        self._selected_game: GameEntry | None = None
        self._game_buttons: dict[str, Gtk.Button] = {}
        self._genre_buttons: dict[str, Gtk.Button] = {}
        self._current_genre: str = "aaa_cinematic"
        self._current_tier: int = 3

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        root.set_margin_top(2)
        root.set_margin_bottom(14)

        # --- Header + Game Selector Strip ---
        top_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        top_card.add_css_class("aether-card")

        from aether.sysinfo import get_system_profile
        prof = get_system_profile()
        vram_s = f" ({prof.gpu_vram_gb}GB)" if prof.gpu_vram_gb > 0 else ""

        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        t_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        t_box.set_hexpand(True)
        title = Gtk.Label(label="Oyunlarım & Akıllı Optimizasyon", xalign=0.0)
        title.add_css_class("aether-section-title")
        sub = Gtk.Label(
            label=f"Bir oyun seç; {prof.gpu_name}{vram_s} + {prof.cpu_name} donanımına göre oyun türüne özel ayar önerilerini oluşturup tek tıkla uygula.",
            xalign=0.0,
        )
        sub.add_css_class("aether-muted")
        sub.set_wrap(True)
        t_box.append(title)
        t_box.append(sub)

        refresh_btn = Gtk.Button(label="Yeniden Tara")
        refresh_btn.add_css_class("aether-ghost-btn")
        refresh_btn.set_valign(Gtk.Align.CENTER)
        refresh_btn.set_cursor_from_name("pointer")
        refresh_btn.connect("clicked", lambda _b: self.refresh_games())

        hdr.append(t_box)
        hdr.append(refresh_btn)
        top_card.append(hdr)

        self._games_flow = Gtk.FlowBox()
        self._games_flow.set_selection_mode(Gtk.SelectionMode.NONE)
        self._games_flow.set_row_spacing(8)
        self._games_flow.set_column_spacing(8)
        self._games_flow.set_max_children_per_line(4)
        top_card.append(self._games_flow)
        root.append(top_card)

        # --- NVIDIA App Style Optimization Studio ---
        studio = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        studio.add_css_class("aether-card-hero")

        # Selected Game Top Bar
        g_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        g_info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        g_info.set_hexpand(True)
        self.sel_title_lbl = Gtk.Label(label="Oyun Seçin", xalign=0.0)
        self.sel_title_lbl.add_css_class("aether-section-title")
        self.sel_meta_lbl = Gtk.Label(label="", xalign=0.0)
        self.sel_meta_lbl.add_css_class("aether-muted")
        g_info.append(self.sel_title_lbl)
        g_info.append(self.sel_meta_lbl)

        self.copy_steam_btn = Gtk.Button(label="Steam Komutu")
        self.copy_steam_btn.add_css_class("aether-ghost-btn")
        self.copy_steam_btn.set_valign(Gtk.Align.CENTER)
        self.copy_steam_btn.set_cursor_from_name("pointer")
        self.copy_steam_btn.connect("clicked", self._copy_steam_wrapper)

        self.play_btn = Gtk.Button(label="Oyunu Başlat")
        self.play_btn.add_css_class("aether-action-btn")
        self.play_btn.set_valign(Gtk.Align.CENTER)
        self.play_btn.set_cursor_from_name("pointer")
        self.play_btn.connect("clicked", self._launch_selected)

        g_hdr.append(g_info)
        g_hdr.append(self.copy_steam_btn)
        g_hdr.append(self.play_btn)
        studio.append(g_hdr)

        # Genre Picker
        genre_lbl = Gtk.Label(label="OYUN TÜRÜ (OTOMATİK ALGILANDI — DEĞİŞTİREBİLİRSİN)", xalign=0.0)
        genre_lbl.add_css_class("aether-metric-title")
        studio.append(genre_lbl)

        genre_flow = Gtk.FlowBox()
        genre_flow.set_selection_mode(Gtk.SelectionMode.NONE)
        genre_flow.set_row_spacing(6)
        genre_flow.set_column_spacing(6)
        genre_flow.set_max_children_per_line(6)
        for g in GAME_GENRES:
            b = Gtk.Button(label=g.label)
            b.add_css_class("aether-ghost-btn")
            b.set_cursor_from_name("pointer")
            b.set_tooltip_text(g.desc)
            b.connect("clicked", lambda _btn, gid=g.id: self._select_genre(gid))
            self._genre_buttons[g.id] = b
            genre_flow.append(b)
        studio.append(genre_flow)

        # Performance <---> Quality Slider (NVIDIA App signature!)
        slider_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        slider_box.add_css_class("aether-card-subtle")

        s_top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        s_left = Gtk.Label(label="Performans", xalign=0.0)
        s_left.add_css_class("aether-mode-title")
        self.tier_pill = Gtk.Label(label="Dengeli (Donanım Önerilen)")
        self.tier_pill.add_css_class("aether-pill")
        self.tier_pill.set_hexpand(True)
        self.tier_pill.set_halign(Gtk.Align.CENTER)
        s_right = Gtk.Label(label="Kalite", xalign=1.0)
        s_right.add_css_class("aether-mode-title")

        s_top.append(s_left)
        s_top.append(self.tier_pill)
        s_top.append(s_right)
        slider_box.append(s_top)

        self.quality_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 1, 5, 1)
        self.quality_scale.set_digits(0)
        self.quality_scale.set_value(3)
        for i in range(1, 6):
            self.quality_scale.add_mark(i, Gtk.PositionType.BOTTOM, None)
        self.quality_scale.connect("value-changed", self._on_slider_changed)
        slider_box.append(self.quality_scale)

        # Estimated FPS + Latency + Apply Button Row
        est_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.fps_pill = Gtk.Label(label="Tahmini FPS: —")
        self.fps_pill.add_css_class("aether-pill")
        self.lat_pill = Gtk.Label(label="Gecikme: —")
        self.lat_pill.add_css_class("aether-pill")
        self.lat_pill.add_css_class("aether-pill-accent2")

        spacer = Gtk.Box()
        spacer.set_hexpand(True)

        self.apply_btn = Gtk.Button(label="Öneriyi Tek Tıkla Uygula")
        self.apply_btn.add_css_class("aether-action-btn")
        self.apply_btn.set_cursor_from_name("pointer")
        self.apply_btn.connect("clicked", self._apply_recommendation)

        est_row.append(self.fps_pill)
        est_row.append(self.lat_pill)
        est_row.append(spacer)
        est_row.append(self.apply_btn)
        slider_box.append(est_row)

        self.summary_lbl = Gtk.Label(label="", xalign=0.0)
        self.summary_lbl.add_css_class("aether-muted")
        self.summary_lbl.set_wrap(True)
        slider_box.append(self.summary_lbl)

        studio.append(slider_box)

        # Setting-by-Setting Recommendation Table
        tbl_lbl = Gtk.Label(label=f"ÖNERİLEN AYAR DETAYLARI ({prof.gpu_name}{vram_s})", xalign=0.0)
        tbl_lbl.add_css_class("aether-metric-title")
        studio.append(tbl_lbl)

        self.rows_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        studio.append(self.rows_box)

        root.append(studio)
        self.set_child(root)
        self.refresh_games()

    def refresh_games(self) -> None:
        self._games = scan_all_games()
        # Add virtual Genshin Impact profile so user can optimize it even if installed outside standard paths
        if not any(g.id == "genshin_default" for g in self._games):
            self._games.append(
                GameEntry(
                    id="genshin_default",
                    name="Genshin Impact",
                    platform="Genshin",
                    extra_info="Anime Enchant + Akıllı Profil",
                )
            )

        self._game_buttons.clear()
        child = self._games_flow.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            self._games_flow.remove(child)
            child = nxt

        for game in self._games:
            b = Gtk.Button()
            b.add_css_class("aether-mode-btn")
            b.set_cursor_from_name("pointer")
            bx = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            l1 = Gtk.Label(label=game.name, xalign=0.0)
            l1.add_css_class("aether-mode-title")
            meta = f"{game.platform}" + (f" • {game.size_gb:.0f} GB" if game.size_gb > 0 else "")
            l2 = Gtk.Label(label=meta, xalign=0.0)
            l2.add_css_class("aether-muted")
            bx.append(l1)
            bx.append(l2)
            b.set_child(bx)
            b.connect("clicked", lambda _btn, g=game: self._select_game(g))
            self._game_buttons[game.id] = b
            self._games_flow.append(b)

        if self._games:
            self._select_game(self._games[0])

    def _select_game(self, game: GameEntry) -> None:
        self._selected_game = game
        for gid, btn in self._game_buttons.items():
            btn.add_css_class("selected") if gid == game.id else btn.remove_css_class("selected")

        saved = self._config.game_profiles.get(game.id, {})
        self._current_genre = saved.get("genre") or guess_genre(game.name, game.platform)
        self._current_tier = int(saved.get("quality_tier", 3))
        self.quality_scale.set_value(self._current_tier)

        self.sel_title_lbl.set_text(game.name)
        meta_parts = [game.platform]
        if game.size_gb > 0:
            meta_parts.append(f"{game.size_gb:.1f} GB")
        if game.extra_info:
            meta_parts.append(game.extra_info)
        if game.dlss_files:
            meta_parts.append("DLSS DLL ✓")
        self.sel_meta_lbl.set_text("  •  ".join(meta_parts))

        is_steam = bool(game.steam_appid)
        is_mc = game.platform.lower() == "minecraft"
        self.copy_steam_btn.set_visible(is_steam)
        self.play_btn.set_visible(is_steam or is_mc)
        self.play_btn.set_label("Minecraft'ı Başlat" if is_mc else "Oyunu Başlat")
        self.copy_steam_btn.set_label("Steam Komutu")
        self.apply_btn.set_label("Öneriyi Tek Tıkla Uygula")

        self._render_plan()

    def _select_genre(self, genre_id: str) -> None:
        self._current_genre = genre_id
        self.apply_btn.set_label("Öneriyi Tek Tıkla Uygula")
        self._render_plan()

    def _on_slider_changed(self, scale: Gtk.Scale) -> None:
        val = int(round(scale.get_value()))
        if val != self._current_tier:
            self._current_tier = val
            self.apply_btn.set_label("Öneriyi Tek Tıkla Uygula")
            self._render_plan()

    def _render_plan(self) -> None:
        for gid, b in self._genre_buttons.items():
            if gid == self._current_genre:
                b.add_css_class("aether-action-btn")
                b.remove_css_class("aether-ghost-btn")
            else:
                b.remove_css_class("aether-action-btn")
                b.add_css_class("aether-ghost-btn")

        plan = generate_optimization_plan(self._current_genre, self._current_tier)
        self.tier_pill.set_text(SLIDER_LABELS.get(self._current_tier, "Dengeli"))
        self.fps_pill.set_text(f"Tahmini: {plan.estimated_fps}")
        self.lat_pill.set_text(f"Gecikme: {plan.latency_note}")
        self.summary_lbl.set_text(plan.summary)

        # Rebuild setting-by-setting rows
        child = self.rows_box.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            self.rows_box.remove(child)
            child = nxt

        for name, val, reason in plan.rows:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            row.add_css_class("aether-opt-row")

            l_name = Gtk.Label(label=name, xalign=0.0)
            l_name.add_css_class("aether-mode-title")
            l_name.set_size_request(195, -1)

            l_val = Gtk.Label(label=val, xalign=0.0)
            l_val.add_css_class("aether-opt-val")
            l_val.set_size_request(220, -1)

            l_reason = Gtk.Label(label=reason, xalign=0.0)
            l_reason.add_css_class("aether-muted")
            l_reason.set_hexpand(True)
            l_reason.set_ellipsize(3)

            row.append(l_name)
            row.append(l_val)
            row.append(l_reason)
            self.rows_box.append(row)

    def _apply_recommendation(self, _btn: Gtk.Button) -> None:
        if not self._selected_game:
            return
        plan = generate_optimization_plan(self._current_genre, self._current_tier)
        self._config.game_profiles[self._selected_game.id] = dict(plan.apply_payload)
        self._on_apply_global(plan.apply_payload)
        if self._selected_game.platform.lower() == "minecraft":
            apply_minecraft_enchant(
                enchant_level=int(plan.apply_payload.get("enchant_level", 3)),
                mode_id=str(plan.apply_payload.get("mode", "normal")),
                fps_limit=int(plan.apply_payload.get("fps_limit", 0)),
            )
        self._on_changed()
        self.apply_btn.set_label("Uygulandı ✓ (Canlı Shader + Oyun Profili)")

    def _copy_steam_wrapper(self, _btn: Gtk.Button) -> None:
        if not self._selected_game:
            return
        cmd = f'"{AETHER_RUNNER}" run --game {self._selected_game.id} -- %command%'
        display = Gdk.Display.get_default()
        if display:
            display.get_clipboard().set(cmd)
            self.copy_steam_btn.set_label("Kopyalandı ✓")

    def _launch_selected(self, _btn: Gtk.Button) -> None:
        if not self._selected_game:
            return
        if self._selected_game.steam_appid:
            launch_steam_game(self._selected_game.steam_appid)
        elif self._selected_game.platform.lower() == "minecraft":
            ok, msg = launch_minecraft(self._config)
            self.play_btn.set_label("Başlatıldı ✓" if ok else "Bulunamadı")
            self.summary_lbl.set_text(msg)
