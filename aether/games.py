"""Game library discovery: Steam (VDF/ACF), Minecraft (.minecraft / Prism), Genshin Impact, custom."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from aether.dlss import scan_game_dlss_files

STEAM_ROOTS = [
    Path.home() / ".local" / "share" / "Steam",
    Path.home() / ".steam" / "steam",
]

# Filter out non-game Steam tools & runtimes
IGNORED_APP_IDS = {
    "228980",   # Steamworks Common Redistributables
    "1070560",  # Steam Linux Runtime 1.0
    "1391110",  # Steam Linux Runtime 2.0
    "1628350",  # Steam Linux Runtime 3.0
    "1493710",  # Proton Experimental
    "1887720",  # Proton 7
    "2348590",  # Proton 8
    "2805730",  # Proton 9
}

IGNORED_NAME_KEYWORDS = (
    "proton ",
    "steam linux runtime",
    "steamworks common",
)


@dataclass
class GameEntry:
    id: str                     # e.g. "steam_730", "minecraft_default", "genshin_default"
    name: str
    platform: str               # "Steam" | "Minecraft" | "Genshin" | "Özel"
    install_dir: Path | None = None
    steam_appid: str | None = None
    size_gb: float = 0.0
    dlss_files: list[str] = field(default_factory=list)
    extra_info: str = ""


def _parse_vdf_paths(vdf_file: Path) -> list[Path]:
    paths: list[Path] = []
    if not vdf_file.exists():
        return paths
    text = vdf_file.read_text(encoding="utf-8", errors="ignore")
    for m in re.finditer(r'"path"\s+"([^"]+)"', text):
        p = Path(m.group(1).replace("\\\\", "/"))
        if p.is_dir() and p not in paths:
            paths.append(p)
    return paths


def _parse_acf(acf_file: Path) -> dict[str, str]:
    data: dict[str, str] = {}
    try:
        text = acf_file.read_text(encoding="utf-8", errors="ignore")
        for key in ("appid", "name", "installdir", "SizeOnDisk"):
            m = re.search(rf'"{key}"\s+"([^"]+)"', text)
            if m:
                data[key] = m.group(1)
    except Exception:
        pass
    return data


def scan_steam_games() -> list[GameEntry]:
    games: list[GameEntry] = []
    seen_ids: set[str] = set()
    library_roots: list[Path] = []

    for root in STEAM_ROOTS:
        if root.is_dir():
            if root not in library_roots:
                library_roots.append(root)
            vdf = root / "steamapps" / "libraryfolders.vdf"
            for lp in _parse_vdf_paths(vdf):
                if lp not in library_roots:
                    library_roots.append(lp)

    for lib in library_roots:
        steamapps = lib / "steamapps"
        if not steamapps.is_dir():
            continue
        for acf in sorted(steamapps.glob("appmanifest_*.acf")):
            info = _parse_acf(acf)
            appid = info.get("appid", "")
            name = info.get("name", "")
            if not appid or not name or appid in seen_ids or appid in IGNORED_APP_IDS:
                continue
            lower_name = name.lower()
            if any(k in lower_name for k in IGNORED_NAME_KEYWORDS):
                continue

            seen_ids.add(appid)
            install_dir = steamapps / "common" / info.get("installdir", "")
            size_bytes = int(info.get("SizeOnDisk", "0") or 0)
            dlss_files = scan_game_dlss_files(install_dir) if install_dir.is_dir() else []

            games.append(
                GameEntry(
                    id=f"steam_{appid}",
                    name=name,
                    platform="Steam",
                    install_dir=install_dir if install_dir.is_dir() else None,
                    steam_appid=appid,
                    size_gb=size_bytes / (1024**3),
                    dlss_files=dlss_files,
                    extra_info=f"AppID: {appid}",
                )
            )
    return games


def scan_minecraft() -> list[GameEntry]:
    entries: list[GameEntry] = []
    mc_dir = Path.home() / ".minecraft"
    if mc_dir.is_dir():
        mods_dir = mc_dir / "mods"
        shaders_dir = mc_dir / "shaderpacks"
        mod_files = list(mods_dir.glob("*.jar")) if mods_dir.is_dir() else []
        shader_files = list(shaders_dir.iterdir()) if shaders_dir.is_dir() else []

        has_sodium = any("sodium" in f.name.lower() for f in mod_files)
        has_iris = any("iris" in f.name.lower() for f in mod_files)
        tags: list[str] = [f"{len(mod_files)} mod", f"{len(shader_files)} shader"]
        if has_sodium:
            tags.append("Sodium ✓")
        if has_iris:
            tags.append("Iris ✓")

        entries.append(
            GameEntry(
                id="minecraft_default",
                name="Minecraft (Java Edition)",
                platform="Minecraft",
                install_dir=mc_dir,
                extra_info=" • ".join(tags),
            )
        )
    return entries


def scan_genshin() -> list[GameEntry]:
    entries: list[GameEntry] = []
    candidates = [
        Path.home() / ".local" / "share" / "anime-game-launcher",
        Path.home() / "Games" / "genshin-impact",
    ]
    for path in candidates:
        if path.is_dir():
            entries.append(
                GameEntry(
                    id="genshin_default",
                    name="Genshin Impact",
                    platform="Genshin",
                    install_dir=path,
                    extra_info="Anime Enchant + FPS/Ölçekleme hazır",
                )
            )
            break
    return entries


def scan_all_games() -> list[GameEntry]:
    games: list[GameEntry] = []
    games.extend(scan_steam_games())
    games.extend(scan_minecraft())
    games.extend(scan_genshin())
    return games


def launch_steam_game(appid: str) -> None:
    subprocess.Popen(
        ["steam", f"steam://rungameid/{appid}"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def find_minecraft_launcher() -> list[str] | None:
    """Detect installed Minecraft launcher (Legacy Launcher JAR, Prism, official)."""
    import shutil

    if shutil.which("java"):
        for jar in (
            Path.home() / "İndirilenler" / "LegacyLauncher.jar",
            Path.home() / "Downloads" / "LegacyLauncher.jar",
            Path.home() / ".tlauncher" / "bin" / "legacy.jar",
        ):
            if jar.exists():
                return ["java", "-jar", str(jar)]
    for bin_name in ("prismlauncher", "minecraft-launcher", "modrinth-app", "tlauncher"):
        path = shutil.which(bin_name)
        if path:
            return [path]
    return None


def launch_minecraft(cfg=None) -> tuple[bool, str]:
    """Launch Minecraft via detected launcher with Aether's active mode, NVIDIA offload & Live Enchant."""
    import os
    import shutil

    cmd = find_minecraft_launcher()
    if not cmd:
        return False, "Minecraft başlatıcısı bulunamadı (~/.tlauncher/bin/legacy.jar)."

    env = os.environ.copy()
    env["__NV_PRIME_RENDER_OFFLOAD"] = "1"
    env["__GLX_VENDOR_LIBRARY_NAME"] = "nvidia"
    env["__GL_SHADER_DISK_CACHE"] = "1"
    env["__GL_SHADER_DISK_CACHE_SKIP_CLEANUP"] = "1"

    final_cmd: list[str] = []
    if cfg is not None:
        from aether.enchant import sync_live_enchant
        from aether.performance import PERFORMANCE_MODES, apply_performance_mode_async

        mode = PERFORMANCE_MODES.get(cfg.active_mode, PERFORMANCE_MODES["default"])
        apply_performance_mode_async(cfg.active_mode, scx_sched=cfg.scx_gaming_scheduler)
        if cfg.enchant_enabled:
            sync_live_enchant(cfg)
        if cfg.mangohud_enabled:
            env["MANGOHUD"] = "1"
        if mode.use_gamemode and shutil.which("gamemoderun"):
            final_cmd.append("gamemoderun")

    final_cmd.extend(cmd)
    subprocess.Popen(
        final_cmd,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    return True, "Minecraft (Legacy Launcher) Aether profiliyle başlatıldı!"
