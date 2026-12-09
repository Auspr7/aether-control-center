"""Minecraft 26.1.2 Fabric Shader & Render Engine Manager.

Supports seamless 1-click switching (zero file deletion!) between:
  1) VulkanMod Mode  — VulkanMod + not-enough-vulkan active (maximum raw FPS + Aether Live GPU Enchant)
  2) Iris Shader Mode — Sodium + Iris + Euphoria Patches + Complementary Shaders (Unbound / Reimagined)
     automatically downloaded from Modrinth API for Minecraft 26.1.2 Fabric.
"""

from __future__ import annotations

import json
import shutil
import threading
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

MC_DIR = Path.home() / ".minecraft"
MODS_DIR = MC_DIR / "mods"
DISABLED_MODS_DIR = MC_DIR / "mods_disabled_aether"
SHADERPACKS_DIR = MC_DIR / "shaderpacks"
IRIS_PROPS = MC_DIR / "config" / "iris.properties"

MODRINTH_UA = "Aether-ControlCenter/1.0 (CachyOS)"

# Patterns used when safely parking incompatible render engines
VULKAN_MOD_PATTERNS = ("vulkanmod", "not-enough-vulkan", "beryl")
IRIS_STACK_PATTERNS = ("sodium-fabric", "iris-fabric", "euphoriapatcher", "euphoria_patcher", "euphoriapatch", "euphoria-patches")


def detect_minecraft_version(default: str = "26.1") -> str:
    """Detect installed Fabric Minecraft version from Legacy Launcher or ~/.minecraft/versions."""
    import re

    legacy_props = Path.home() / ".tlauncher" / "legacy.properties"
    if legacy_props.exists():
        text = legacy_props.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r"^login\.version=.*?(\d+\.\d+(?:\.\d+)?)", text, re.MULTILINE)
        if m:
            return m.group(1)
    versions_dir = MC_DIR / "versions"
    if versions_dir.is_dir():
        for d in sorted(versions_dir.iterdir()):
            m = re.search(r"(\d+\.\d+(?:\.\d+)?)", d.name)
            if m:
                return m.group(1)
    return default

SHADER_PRESETS: dict[str, dict[str, str]] = {
    "fps": {
        "label": "Yüksek FPS (180+ FPS)",
        "SHADOW_QUALITY": "1",
        "CLOUD_QUALITY": "1",
        "WATER_STYLE": "1",
        "GLOWING_ORE_MASTER": "2",
        "RAIN_PUDDLES": "0",
        "AURORA_STYLE": "1",
        "COLORED_LIGHTING": "0",
    },
    "balanced": {
        "label": "Dengeli Euphoria (Önerilen • 120–165 FPS)",
        "SHADOW_QUALITY": "2",
        "CLOUD_QUALITY": "2",
        "WATER_STYLE": "3",
        "GLOWING_ORE_MASTER": "2",
        "RAIN_PUDDLES": "1",
        "AURORA_STYLE": "2",
        "COLORED_LIGHTING": "12",
    },
    "high": {
        "label": "Yüksek Kalite (90–130 FPS)",
        "SHADOW_QUALITY": "3",
        "CLOUD_QUALITY": "3",
        "WATER_STYLE": "3",
        "GLOWING_ORE_MASTER": "2",
        "RAIN_PUDDLES": "2",
        "AURORA_STYLE": "2",
        "COLORED_LIGHTING": "16",
    },
    "ultra": {
        "label": "Ultra Euphoria Sinematik (65–95 FPS)",
        "SHADOW_QUALITY": "4",
        "CLOUD_QUALITY": "3",
        "WATER_STYLE": "3",
        "GLOWING_ORE_MASTER": "2",
        "RAIN_PUDDLES": "3",
        "AURORA_STYLE": "2",
        "COLORED_LIGHTING": "20",
    },
}


@dataclass
class McRenderState:
    active_engine: str                 # "vulkan" | "iris" | "conflict" | "vanilla"
    vulkan_mods_active: list[str]
    iris_mods_active: list[str]
    vulkan_mods_parked: list[str]
    iris_mods_parked: list[str]
    shaderpacks: list[str]
    active_shaderpack: str
    shaders_enabled: bool
    duplicate_mods: list[str]


def _matches_any(filename: str, patterns: tuple[str, ...]) -> bool:
    low = filename.lower()
    return any(p in low for p in patterns)


def read_iris_properties() -> tuple[str, bool]:
    if not IRIS_PROPS.exists():
        return "", False
    pack = ""
    enabled = True
    for line in IRIS_PROPS.read_text(encoding="utf-8", errors="ignore").splitlines():
        if line.startswith("shaderPack="):
            pack = line.split("=", 1)[1].strip()
        elif line.startswith("enableShaders="):
            enabled = line.split("=", 1)[1].strip().lower() == "true"
    return pack, enabled


def write_iris_properties(shaderpack_name: str, enabled: bool = True) -> None:
    IRIS_PROPS.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    if IRIS_PROPS.exists():
        lines = IRIS_PROPS.read_text(encoding="utf-8", errors="ignore").splitlines()

    updates = {
        "shaderPack": shaderpack_name,
        "enableShaders": "true" if enabled else "false",
    }
    seen: set[str] = set()
    out: list[str] = []
    for line in lines:
        if "=" in line and not line.lstrip().startswith("#"):
            k = line.split("=", 1)[0].strip()
            if k in updates:
                out.append(f"{k}={updates[k]}")
                seen.add(k)
                continue
        out.append(line)
    for k, v in updates.items():
        if k not in seen:
            out.append(f"{k}={v}")
    IRIS_PROPS.write_text("\n".join(out) + "\n", encoding="utf-8")


def write_complementary_preset(shaderpack_name: str, preset_id: str = "balanced") -> Path:
    """Write Complementary + Euphoria Patches .txt override file next to the shaderpack."""
    SHADERPACKS_DIR.mkdir(parents=True, exist_ok=True)
    preset = SHADER_PRESETS.get(preset_id, SHADER_PRESETS["balanced"])
    cfg_file = SHADERPACKS_DIR / f"{shaderpack_name}.txt"
    lines = [
        f"# Aether Complementary + Euphoria Patches Preset ({preset_id})",
        f"shadowDistance=128.0" if preset_id in ("fps", "balanced") else "shadowDistance=192.0",
    ]
    for k, v in preset.items():
        if k == "label":
            continue
        lines.append(f"{k}={v}")
    cfg_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return cfg_file


def inspect_mc_render_state() -> McRenderState:
    MODS_DIR.mkdir(parents=True, exist_ok=True)
    DISABLED_MODS_DIR.mkdir(parents=True, exist_ok=True)
    SHADERPACKS_DIR.mkdir(parents=True, exist_ok=True)

    active_jars = sorted(p.name for p in MODS_DIR.glob("*.jar"))
    parked_jars = sorted(p.name for p in DISABLED_MODS_DIR.glob("*.jar"))

    vk_act = [f for f in active_jars if _matches_any(f, VULKAN_MOD_PATTERNS)]
    ir_act = [f for f in active_jars if _matches_any(f, IRIS_STACK_PATTERNS)]
    vk_park = [f for f in parked_jars if _matches_any(f, VULKAN_MOD_PATTERNS)]
    ir_park = [f for f in parked_jars if _matches_any(f, IRIS_STACK_PATTERNS)]

    dups = [f for f in active_jars if "(1)" in f or "(2)" in f]

    if vk_act and ir_act:
        engine = "conflict"
    elif vk_act:
        engine = "vulkan"
    elif ir_act:
        engine = "iris"
    else:
        engine = "vanilla"

    packs = sorted(
        p.name
        for p in SHADERPACKS_DIR.iterdir()
        if (p.is_file() and p.suffix.lower() == ".zip") or p.is_dir()
    )
    active_pack, shaders_on = read_iris_properties()

    return McRenderState(
        active_engine=engine,
        vulkan_mods_active=vk_act,
        iris_mods_active=ir_act,
        vulkan_mods_parked=vk_park,
        iris_mods_parked=ir_park,
        shaderpacks=packs,
        active_shaderpack=active_pack,
        shaders_enabled=shaders_on,
        duplicate_mods=dups,
    )


def switch_engine(target: str) -> tuple[bool, str]:
    """Safely park incompatible engine jars and restore target engine jars ('vulkan' or 'iris')."""
    MODS_DIR.mkdir(parents=True, exist_ok=True)
    DISABLED_MODS_DIR.mkdir(parents=True, exist_ok=True)

    moved_out = 0
    moved_in = 0

    if target == "vulkan":
        # Park Iris/Sodium/Euphoria
        for p in list(MODS_DIR.glob("*.jar")):
            if _matches_any(p.name, IRIS_STACK_PATTERNS):
                shutil.move(str(p), str(DISABLED_MODS_DIR / p.name))
                moved_out += 1
        # Restore VulkanMod
        for p in list(DISABLED_MODS_DIR.glob("*.jar")):
            if _matches_any(p.name, VULKAN_MOD_PATTERNS):
                shutil.move(str(p), str(MODS_DIR / p.name))
                moved_in += 1
        return True, f"VulkanMod motoru aktif edildi ({moved_in} mod geri alındı, {moved_out} mod kenara alındı)."

    elif target == "iris":
        # Park VulkanMod
        for p in list(MODS_DIR.glob("*.jar")):
            if _matches_any(p.name, VULKAN_MOD_PATTERNS):
                shutil.move(str(p), str(DISABLED_MODS_DIR / p.name))
                moved_out += 1
        # Restore Iris/Sodium/Euphoria
        for p in list(DISABLED_MODS_DIR.glob("*.jar")):
            if _matches_any(p.name, IRIS_STACK_PATTERNS):
                shutil.move(str(p), str(MODS_DIR / p.name))
                moved_in += 1
        return True, f"Sodium + Iris Shader motoru aktif edildi ({moved_in} mod geri alındı, {moved_out} Vulkan modu kenara alındı)."

    return False, "Geçersiz motor hedefi"


def _resolve_modrinth_file(
    slug: str,
    mc_version: str = "26.1",
    loader: str | None = "fabric",
) -> tuple[str, str]:
    """Query Modrinth API and return (filename, download_url) for the best exact-matching version."""
    url = f"https://api.modrinth.com/v2/project/{slug}/version"
    req = urllib.request.Request(url, headers={"User-Agent": MODRINTH_UA})
    with urllib.request.urlopen(req, timeout=15) as r:
        versions = json.loads(r.read().decode("utf-8"))

    candidates = []
    for v in versions:
        gvs = v.get("game_versions", [])
        loaders = v.get("loaders", [])
        if mc_version not in gvs:
            continue
        if loader and loader not in loaders:
            continue
        files = v.get("files", [])
        if not files:
            continue
        primary = next((f for f in files if f.get("primary")), files[0])
        is_release = 0 if v.get("version_type") == "release" else 1
        candidates.append((is_release, primary["filename"], primary["url"], v))

    if not candidates:
        raise RuntimeError(f"Modrinth'te {slug} için Minecraft {mc_version} ({loader}) sürümü bulunamadı.")

    candidates.sort(key=lambda x: x[0])
    _, fname, dl_url, _ = candidates[0]
    return fname, dl_url


def _resolve_iris_and_sodium(mc_version: str = "26.1") -> list[tuple[str, str]]:
    """Pick the newest Iris version whose required Sodium version ALSO supports mc_version."""
    def _fetch(slug: str) -> list[dict]:
        req = urllib.request.Request(
            f"https://api.modrinth.com/v2/project/{slug}/version",
            headers={"User-Agent": MODRINTH_UA},
        )
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.loads(r.read().decode("utf-8"))

    iris_vers = _fetch("iris")
    sodium_vers = _fetch("sodium")
    sodium_by_id = {v["id"]: v for v in sodium_vers}

    for iv in iris_vers:
        if mc_version not in iv.get("game_versions", []) or "fabric" not in iv.get("loaders", []):
            continue
        req_sod_id = next(
            (d.get("version_id") for d in iv.get("dependencies", []) if d.get("dependency_type") == "required" and d.get("version_id")),
            None,
        )
        if req_sod_id and req_sod_id in sodium_by_id:
            sv = sodium_by_id[req_sod_id]
            if mc_version in sv.get("game_versions", []):
                if_file = next((f for f in iv["files"] if f.get("primary")), iv["files"][0])
                sf_file = next((f for f in sv["files"] if f.get("primary")), sv["files"][0])
                return [
                    (sf_file["filename"], sf_file["url"]),
                    (if_file["filename"], if_file["url"]),
                ]

    # Fallback: resolve independently
    return [
        _resolve_modrinth_file("sodium", mc_version=mc_version, loader="fabric"),
        _resolve_modrinth_file("iris", mc_version=mc_version, loader="fabric"),
    ]


def _download_file(url: str, dest: Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": MODRINTH_UA})
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(req, timeout=45) as resp, open(tmp, "wb") as out:
        shutil.copyfileobj(resp, out)
    tmp.replace(dest)


def install_iris_euphoria_stack_async(
    style: str = "unbound",         # "unbound" | "reimagined"
    preset_id: str = "balanced",
    mc_version: str | None = None,
    on_progress: Callable[[str], None] | None = None,
    on_done: Callable[[bool, str], None] | None = None,
) -> None:
    """Download & install Sodium + Iris + Euphoria Patches + Complementary Shaders
    matching the detected Minecraft version and safely switch from VulkanMod to Iris."""

    def _emit_prog(msg: str) -> None:
        if on_progress:
            from gi.repository import GLib
            GLib.idle_add(lambda: (on_progress(msg), False)[1])

    def _emit_done(ok: bool, msg: str) -> None:
        if on_done:
            from gi.repository import GLib
            GLib.idle_add(lambda: (on_done(ok, msg), False)[1])

    def _worker() -> None:
        try:
            MODS_DIR.mkdir(parents=True, exist_ok=True)
            SHADERPACKS_DIR.mkdir(parents=True, exist_ok=True)
            target_ver = mc_version or detect_minecraft_version()

            # 1. Park VulkanMod + Beryl safely first so there is zero conflict
            _emit_prog(f"1/5: Minecraft {target_ver} için VulkanMod & Beryl kenara alınıyor...")
            switch_engine("iris")

            # Remove any mismatched old sodium/iris jars before installing exact-version ones
            for old in list(MODS_DIR.glob("*.jar")):
                low = old.name.lower()
                if low.startswith("sodium-fabric-") or low.startswith("iris-fabric-"):
                    old.unlink(missing_ok=True)

            # 2. Download compatible Sodium + Iris pair + Euphoria Patches
            _emit_prog(f"2/5: Sodium + Iris ({target_ver} uyumlu) indiriliyor...")
            for fname, dl_url in _resolve_iris_and_sodium(mc_version=target_ver):
                target = MODS_DIR / fname
                if not target.exists():
                    _download_file(dl_url, target)

            _emit_prog(f"4/5: Euphoria Patches ({target_ver} Fabric) indiriliyor...")
            e_fname, e_url = _resolve_modrinth_file("euphoria-patches", mc_version=target_ver, loader="fabric")
            if not (MODS_DIR / e_fname).exists():
                _download_file(e_url, MODS_DIR / e_fname)

            # 3. Download Complementary Shaders (Unbound or Reimagined)
            comp_slug = "complementary-reimagined" if style == "reimagined" else "complementary-unbound"
            _emit_prog(f"5/5: Complementary ({style.title()}) indiriliyor...")
            sh_fname, sh_url = _resolve_modrinth_file(comp_slug, mc_version=target_ver, loader="iris")
            sh_target = SHADERPACKS_DIR / sh_fname
            if not sh_target.exists():
                _download_file(sh_url, sh_target)

            # 4. Activate shaderpack in iris.properties + write Euphoria preset
            write_iris_properties(sh_fname, enabled=True)
            write_complementary_preset(sh_fname, preset_id=preset_id)

            _emit_done(
                True,
                f"Tamamlandı ({target_ver})! Sodium + Iris + Euphoria + {sh_fname} kuruldu. Minecraft'ı açabilirsin!",
            )
        except Exception as e:
            _emit_done(False, f"Kurulum hatası: {e}")

    threading.Thread(target=_worker, daemon=True).start()


def clean_duplicate_mods() -> tuple[bool, str]:
    """Move obvious '(1)' duplicate jars out of ~/.minecraft/mods into backup dir."""
    DISABLED_MODS_DIR.mkdir(parents=True, exist_ok=True)
    moved = []
    for p in list(MODS_DIR.glob("*.jar")):
        if "(1)" in p.name or "(2)" in p.name:
            shutil.move(str(p), str(DISABLED_MODS_DIR / p.name))
            moved.append(p.name)
    if moved:
        return True, f"Kopya mod temizlendi: {', '.join(moved)}"
    return False, "Kopya mod bulunamadı."
