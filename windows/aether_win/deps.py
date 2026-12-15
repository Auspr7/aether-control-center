"""Windows optional tool checker & async winget dependency installer."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from aether_win.sysinfo import win_subprocess_kwargs


@dataclass(frozen=True)
class DepSpec:
    id: str
    name: str
    desc: str
    winget_id: str = ""
    check_cmds: tuple[str, ...] = ()
    check_paths: tuple[str, ...] = ()


ALL_DEPS: dict[str, DepSpec] = {
    "wireguard": DepSpec(
        id="wireguard",
        name="WireGuard VPN (Windows)",
        desc="Kalkan Modu (VPN + Kill-Switch) tünel bağlantısı için gerekli",
        winget_id="WireGuard.WireGuard",
        check_cmds=("wireguard", "wg"),
        check_paths=(r"C:\Program Files\WireGuard\wireguard.exe",),
    ),
    "tor": DepSpec(
        id="tor",
        name="Tor Expert Bundle / Tor Browser",
        desc="Hayalet Mod (Tor SOCKS5 tüneli & anonim internet çıkışı) için gerekli",
        winget_id="TorProject.TorBrowser",
        check_cmds=("tor",),
        check_paths=(
            r"C:\Tor\tor\tor.exe",
            os.path.expandvars(r"%USERPROFILE%\Desktop\Tor Browser\Browser\firefox.exe"),
            os.path.expandvars(r"%LOCALAPPDATA%\Tor Browser\Browser\firefox.exe"),
        ),
    ),
    "rtss": DepSpec(
        id="rtss",
        name="RivaTuner Statistics Server (RTSS)",
        desc="DirectX/Vulkan oyun içi FPS kilidi ve donanım HUD göstergesi (isteğe bağlı)",
        winget_id="Guru3D.Afterburner",
        check_paths=(
            r"C:\Program Files (x86)\RivaTuner Statistics Server\RTSS.exe",
        ),
    ),
}

FEATURE_DEPS: dict[str, tuple[str, ...]] = {
    "core": (),
    "stealth": ("wireguard", "tor"),
    "hud": ("rtss",),
}

FEATURE_TITLES: dict[str, str] = {
    "stealth": "Gizlilik & Anonimlik Merkezi",
    "hud": "Oyun İçi HUD & FPS Sınırlayıcı",
}


def is_dep_installed(dep: DepSpec) -> bool:
    for cmd in dep.check_cmds:
        if shutil.which(cmd):
            return True
    for p in dep.check_paths:
        if p and Path(p).exists():
            return True
    return False


def get_missing_deps(feature_id: str) -> list[DepSpec]:
    keys = FEATURE_DEPS.get(feature_id, ())
    return [ALL_DEPS[k] for k in keys if k in ALL_DEPS and not is_dep_installed(ALL_DEPS[k])]


def get_all_core_missing() -> list[DepSpec]:
    return get_missing_deps("core")


def install_deps_async(
    deps: list[DepSpec],
    on_log: Callable[[str], None],
    on_done: Callable[[bool, str], None],
) -> None:
    """Install missing Windows packages silently via winget in a background thread."""

    def _worker() -> None:
        if sys.platform != "win32":
            on_log("Winget kurulumu yalnızca Windows 10/11 üzerinde çalışır.")
            on_done(False, "Windows ortamı algılanamadı.")
            return

        if not shutil.which("winget"):
            on_done(False, "winget bulunamadı (Microsoft Store -> App Installer yükleyin).")
            return

        to_install = [d for d in deps if d.winget_id]
        if not to_install:
            on_done(True, "Kurulacak eksik paket yok.")
            return

        for d in to_install:
            cmd = [
                "winget",
                "install",
                "--id",
                d.winget_id,
                "-e",
                "--silent",
                "--accept-package-agreements",
                "--accept-source-agreements",
            ]
            on_log(f"Kuruluyor: {d.name} ({d.winget_id})...")
            try:
                proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    **win_subprocess_kwargs(),
                )
                assert proc.stdout is not None
                for line in proc.stdout:
                    s = line.strip()
                    if s:
                        on_log(s)
                rc = proc.wait()
                if rc != 0:
                    on_done(False, f"{d.name} kurulumu başarısız (kod: {rc}).")
                    return
            except Exception as e:
                on_done(False, f"Kurulum hatası: {e}")
                return

        on_done(True, "Seçili bileşenler başarıyla kuruldu!")

    threading.Thread(target=_worker, daemon=True).start()
