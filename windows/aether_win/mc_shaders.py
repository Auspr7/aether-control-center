"""Minecraft Shader & Render Engine Center for Windows (%APPDATA%\\.minecraft)."""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import threading
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable


def _mc_dir() -> Path:
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        if appdata:
            return Path(appdata) / ".minecraft"
    return Path.home() / ".minecraft"


MODRINTH_API = "https://api.modrinth.com/v2"
USER_AGENT = "AetherControlCenterWin/1.1.0"

SHADER_PRESETS: dict[str, dict[str, str]] = {
    "fps": {"label": "Yüksek FPS (180+ FPS)", "SHADOW_QUALITY": "1", "CLOUD_QUALITY": "1", "WATER_STYLE": "1", "COLORED_LIGHTING": "0"},
    "balanced": {"label": "Dengeli Euphoria (Önerilen • 120–165 FPS)", "SHADOW_QUALITY": "2", "CLOUD_QUALITY": "2", "WATER_STYLE": "3", "COLORED_LIGHTING": "12"},
    "high": {"label": "Yüksek Kalite (90–130 FPS)", "SHADOW_QUALITY": "3", "CLOUD_QUALITY": "3", "WATER_STYLE": "3", "COLORED_LIGHTING": "16"},
    "ultra": {"label": "Ultra Euphoria Sinematik (65–95 FPS)", "SHADOW_QUALITY": "4", "CLOUD_QUALITY": "3", "WATER_STYLE": "3", "COLORED_LIGHTING": "20"},
}


@dataclass
class McRenderStatus:
    mc_version: str = "26.1.2"
    engine_mode: str = "none"
    installed_mods: list[str] | None = None
    installed_shaders: list[str] | None = None
    active_shader: str = ""
    euphoria_installed: bool = False


def get_mc_render_status() -> McRenderStatus:
    mc = _mc_dir()
    mods_dir = mc / "mods"
    disabled_dir = mc / "mods_disabled_aether"
    shaders_dir = mc / "shaderpacks"
    iris_props = mc / "config" / "iris.properties"

    mc_ver = "26.1.2"
    if (mc / "versions").is_dir():
        for d in sorted((mc / "versions").iterdir()):
            if "fabric-loader-" in d.name:
                m = re.search(r"(\d+\.\d+(?:\.\d+)?)", d.name.split("fabric-loader-")[-1])
                if m:
                    mc_ver = m.group(1)
                    break

    mods = [p.name for p in sorted(mods_dir.glob("*.jar"))] if mods_dir.is_dir() else []
    low = [m.lower() for m in mods]
    has_vk = any("vulkanmod" in m for m in low)
    has_iris = any(m.startswith("iris-") or "iris-fabric" in m for m in low)
    has_euph = any("euphoria" in m for m in low) or (
        disabled_dir.is_dir() and any("euphoria" in p.name.lower() for p in disabled_dir.glob("*.jar"))
    )
    shaders = [p.name for p in sorted(shaders_dir.iterdir()) if p.suffix == ".zip" or p.is_dir()] if shaders_dir.is_dir() else []
    active_sh = ""
    if iris_props.exists():
        for ln in iris_props.read_text(encoding="utf-8", errors="ignore").splitlines():
            if ln.startswith("shaderPack="):
                active_sh = ln.split("=", 1)[1].strip()
                break

    mode = "vulkan" if (has_vk and not has_iris) else ("iris" if has_iris else "none")
    return McRenderStatus(mc_version=mc_ver, engine_mode=mode, installed_mods=mods, installed_shaders=shaders, active_shader=active_sh, euphoria_installed=has_euph)


def switch_render_engine(target_mode: str) -> tuple[bool, str]:
    mc = _mc_dir()
    mods_dir = mc / "mods"
    disabled_dir = mc / "mods_disabled_aether"
    mods_dir.mkdir(parents=True, exist_ok=True)
    disabled_dir.mkdir(parents=True, exist_ok=True)

    if target_mode == "vulkan":
        for p in list(mods_dir.glob("*.jar")):
            n = p.name.lower()
            if any(k in n for k in ("sodium", "iris", "euphoria")):
                shutil.move(str(p), str(disabled_dir / p.name))
        for p in list(disabled_dir.glob("*.jar")):
            if "vulkan" in p.name.lower() or "flawless" in p.name.lower():
                shutil.move(str(p), str(mods_dir / p.name))
        return True, "VulkanMod Motoru (Saf Maks. FPS) aktif edildi!"

    for p in list(mods_dir.glob("*.jar")):
        if "vulkan" in p.name.lower():
            shutil.move(str(p), str(disabled_dir / p.name))
    for p in list(disabled_dir.glob("*.jar")):
        n = p.name.lower()
        if any(k in n for k in ("sodium", "iris", "euphoria")):
            shutil.move(str(p), str(mods_dir / p.name))
    return True, "Sodium + Iris + Euphoria Shader Motoru aktif edildi!"


def apply_shader_preset(shader_name: str, preset_id: str = "balanced") -> tuple[bool, str]:
    mc = _mc_dir()
    shaders_dir = mc / "shaderpacks"
    iris_props = mc / "config" / "iris.properties"
    shaders_dir.mkdir(parents=True, exist_ok=True)
    iris_props.parent.mkdir(parents=True, exist_ok=True)

    iris_props.write_text(f"shaderPack={shader_name}\nenableShaders=true\n", encoding="utf-8")
    preset = SHADER_PRESETS.get(preset_id, SHADER_PRESETS["balanced"])
    sh_cfg = shaders_dir / f"{shader_name}.txt"
    lines = [f"{k}={v}" for k, v in preset.items() if k != "label"]
    sh_cfg.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return True, f"{shader_name} + {preset['label']} uygulandı."


def install_euphoria_bundle_async(
    style: str = "unbound",
    preset_id: str = "balanced",
    on_progress: Callable[[str], None] | None = None,
    on_done: Callable[[bool, str], None] | None = None,
) -> None:
    def _emit(fn, *args):
        if fn:
            fn(*args)

    def _download_latest(slug: str, dest_dir: Path, loader: str | None = "fabric") -> Path:
        mc_ver = get_mc_render_status().mc_version
        params = {}
        if loader:
            params["loaders"] = json.dumps([loader])
        params["game_versions"] = json.dumps([mc_ver])
        url = f"{MODRINTH_API}/project/{slug}/version?{urllib.parse.urlencode(params)}"
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=20) as r:
            versions = json.loads(r.read().decode("utf-8"))
        if not versions and loader:
            req2 = urllib.request.Request(f"{MODRINTH_API}/project/{slug}/version", headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req2, timeout=20) as r:
                versions = json.loads(r.read().decode("utf-8"))
        finfo = versions[0]["files"][0]
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / finfo["filename"]
        req_dl = urllib.request.Request(finfo["url"], headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req_dl, timeout=45) as r:
            dest.write_bytes(r.read())
        return dest

    def _worker() -> None:
        try:
            mc = _mc_dir()
            mods_dir = mc / "mods"
            shaders_dir = mc / "shaderpacks"
            _emit(on_progress, "Modrinth üzerinden Sodium indiriliyor...")
            _download_latest("sodium", mods_dir, "fabric")
            _emit(on_progress, "Modrinth üzerinden Iris Shaders indiriliyor...")
            _download_latest("iris", mods_dir, "fabric")
            _emit(on_progress, "Euphoria Patches indiriliyor...")
            _download_latest("euphoria-patches", mods_dir, "fabric")
            sh_slug = "complementary-reimagined" if style == "reimagined" else "complementary-unbound"
            _emit(on_progress, f"{sh_slug} indiriliyor...")
            sh_path = _download_latest(sh_slug, shaders_dir, None)
            switch_render_engine("iris")
            apply_shader_preset(sh_path.name, preset_id)
            _emit(on_done, True, f"Tamamlandı! Sodium + Iris + Euphoria + {sh_path.name} kuruldu.")
        except Exception as e:
            _emit(on_done, False, f"İndirme hatası: {e}")

    threading.Thread(target=_worker, daemon=True).start()
