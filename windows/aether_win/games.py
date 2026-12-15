"""Windows Game Discovery: Steam (Registry + VDF/ACF), Epic Games, and Minecraft."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from aether_win.sysinfo import win_subprocess_kwargs


@dataclass
class GameEntry:
    id: str
    name: str
    platform: str               # steam | epic | minecraft | custom
    appid: str = ""
    install_dir: str = ""
    launch_cmd: str = ""
    recommended_genre: str = "aaa_cinematic"


def _mc_dir() -> Path:
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        if appdata:
            return Path(appdata) / ".minecraft"
    return Path.home() / ".minecraft"


def _find_steam_roots() -> list[Path]:
    roots: list[Path] = []
    candidates: list[Path] = []
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
                sp, _ = winreg.QueryValueEx(k, "SteamPath")
                candidates.append(Path(str(sp)))
        except Exception:
            pass
        candidates.extend([
            Path(r"C:\Program Files (x86)\Steam"),
            Path(r"C:\Program Files\Steam"),
            Path(r"D:\SteamLibrary"),
        ])

    seen: set[str] = set()
    for base in candidates:
        if not base.is_dir():
            continue
        sa = base / "steamapps" if (base / "steamapps").is_dir() else base
        if sa.is_dir() and str(sa) not in seen:
            seen.add(str(sa))
            roots.append(sa)
        lib_vdf = sa / "libraryfolders.vdf"
        if lib_vdf.exists():
            txt = lib_vdf.read_text(encoding="utf-8", errors="ignore")
            for m in re.finditer(r'"path"\s+"([^"]+)"', txt):
                p = Path(m.group(1).replace("\\\\", "\\")) / "steamapps"
                if p.is_dir() and str(p) not in seen:
                    seen.add(str(p))
                    roots.append(p)
    return roots


def _guess_genre(name: str, platform: str = "") -> str:
    n = name.lower()
    if "minecraft" in n or platform == "minecraft":
        return "sandbox_voxel"
    if any(k in n for k in ("genshin", "wuthering", "honkai", "zenless", "anime", "persona")):
        return "open_world_anime"
    if any(k in n for k in ("counter-strike", "cs2", "valorant", "apex", "overwatch", "warzone", "pubg")):
        return "fps_competitive"
    if any(k in n for k in ("forza", "assetto", "f1 ", "dirt", "rally", "need for speed")):
        return "racing_sim"
    if any(k in n for k in ("dota", "league", "civilization", "factorio", "stardew", "hades", "balatro")):
        return "strategy_indie"
    return "aaa_cinematic"


def scan_steam_games() -> list[GameEntry]:
    games: list[GameEntry] = []
    ignore_prefixes = ("Proton", "Steam Linux Runtime", "Steamworks Common")
    for sa in _find_steam_roots():
        for acf in sorted(sa.glob("appmanifest_*.acf")):
            try:
                txt = acf.read_text(encoding="utf-8", errors="ignore")
                m_id = re.search(r'"appid"\s+"(\d+)"', txt)
                m_nm = re.search(r'"name"\s+"([^"]+)"', txt)
                m_dr = re.search(r'"installdir"\s+"([^"]+)"', txt)
                if not m_id or not m_nm:
                    continue
                appid = m_id.group(1)
                name = m_nm.group(1).strip()
                if any(name.startswith(p) for p in ignore_prefixes):
                    continue
                inst = str((sa / "common" / m_dr.group(1)).resolve()) if m_dr else ""
                games.append(
                    GameEntry(
                        id=f"steam_{appid}",
                        name=name,
                        platform="steam",
                        appid=appid,
                        install_dir=inst,
                        launch_cmd=f"steam://rungameid/{appid}",
                        recommended_genre=_guess_genre(name, "steam"),
                    )
                )
            except Exception:
                continue
    return games


def scan_epic_games() -> list[GameEntry]:
    games: list[GameEntry] = []
    if sys.platform != "win32":
        return games
    manifests = Path(r"C:\ProgramData\Epic\EpicGamesLauncher\Data\Manifests")
    if not manifests.is_dir():
        return games
    for item in sorted(manifests.glob("*.item")):
        try:
            data = json.loads(item.read_text(encoding="utf-8", errors="ignore"))
            name = data.get("DisplayName") or ""
            app_name = data.get("AppName") or ""
            inst = data.get("InstallLocation") or ""
            if name and app_name:
                games.append(
                    GameEntry(
                        id=f"epic_{app_name}",
                        name=name,
                        platform="epic",
                        appid=app_name,
                        install_dir=inst,
                        launch_cmd=f"com.epicgames.launcher://apps/{app_name}?action=launch&silent=true",
                        recommended_genre=_guess_genre(name, "epic"),
                    )
                )
        except Exception:
            continue
    return games


def scan_all_games() -> list[GameEntry]:
    found = scan_steam_games() + scan_epic_games()
    mc = _mc_dir()
    if mc.exists():
        found.append(
            GameEntry(
                id="minecraft_default",
                name="Minecraft Java Edition",
                platform="minecraft",
                install_dir=str(mc),
                launch_cmd="",
                recommended_genre="sandbox_voxel",
            )
        )
    if not any("genshin" in g.name.lower() for g in found):
        found.append(
            GameEntry(
                id="genshin_default",
                name="Genshin Impact",
                platform="custom",
                launch_cmd="",
                recommended_genre="open_world_anime",
            )
        )
    return found


def launch_game(game: GameEntry) -> tuple[bool, str]:
    if sys.platform != "win32":
        return True, f"Simülasyon başlatıldı: {game.name}"
    if game.launch_cmd:
        try:
            if game.launch_cmd.startswith(("steam://", "com.epicgames.")):
                os.startfile(game.launch_cmd)  # type: ignore[attr-defined]
            else:
                subprocess.Popen(game.launch_cmd, shell=True, **win_subprocess_kwargs())
            return True, f"{game.name} başlatılıyor..."
        except Exception as e:
            return False, str(e)
    return False, f"{game.name} için başlatma komutu bulunamadı"
