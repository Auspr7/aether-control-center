"""Universal feature-to-package dependency checker and async pkexec/AUR installer."""

from __future__ import annotations

import shutil
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from gi.repository import GLib

from aether.sysinfo import get_system_profile


@dataclass(frozen=True)
class DepSpec:
    id: str
    name: str
    desc: str
    check_cmds: tuple[str, ...] = ()
    check_paths: tuple[str, ...] = ()
    pkg_arch: str = ""
    pkg_fedora: str = ""
    pkg_debian: str = ""
    aur_only: bool = False


ALL_DEPS: dict[str, DepSpec] = {
    "gtk4-layer-shell": DepSpec(
        id="gtk4-layer-shell",
        name="gtk4-layer-shell",
        desc="Oyun İçi HUD ve Nişangah (Crosshair) üst katmanı için gerekli",
        check_paths=(
            "/usr/lib/libgtk4-layer-shell.so",
            "/usr/lib64/libgtk4-layer-shell.so",
            "/usr/lib/x86_64-linux-gnu/libgtk4-layer-shell.so",
            "/usr/lib/libgtk4-layer-shell.so.0",
            "/usr/lib64/libgtk4-layer-shell.so.0",
        ),
        pkg_arch="gtk4-layer-shell",
        pkg_fedora="gtk4-layer-shell",
        pkg_debian="libgtk4-layer-shell0",
    ),
    "gamemode": DepSpec(
        id="gamemode",
        name="Feral GameMode",
        desc="Oyun başlatırken CPU işlem önceliğini ve gecikmeyi optimize eder",
        check_cmds=("gamemoderun",),
        pkg_arch="gamemode",
        pkg_fedora="gamemode",
        pkg_debian="gamemode",
    ),
    "mangohud": DepSpec(
        id="mangohud",
        name="MangoHud",
        desc="Oyun içi FPS, %1 Low, CPU/GPU sıcaklık ve güç göstergesi",
        check_cmds=("mangohud",),
        pkg_arch="mangohud",
        pkg_fedora="mangohud",
        pkg_debian="mangohud",
    ),
    "gamescope": DepSpec(
        id="gamescope",
        name="Gamescope",
        desc="FSR ölçekleme, VRR ve mikro-kompozitör FPS kilidi motoru",
        check_cmds=("gamescope",),
        pkg_arch="gamescope",
        pkg_fedora="gamescope",
        pkg_debian="gamescope",
    ),
    "vkbasalt": DepSpec(
        id="vkbasalt",
        name="vkBasalt",
        desc="Enchant GPU keskinleştirme (CAS), SMAA/FXAA ve renk filtre katmanı",
        check_cmds=("vkbasalt",),
        check_paths=(
            "/usr/lib/libvkbasalt.so",
            "/usr/lib64/libvkbasalt.so",
            "/usr/lib/x86_64-linux-gnu/libvkbasalt.so",
            "/usr/share/vulkan/implicit_layer.d/vkBasalt.json",
        ),
        pkg_arch="vkbasalt",
        pkg_fedora="vkBasalt",
        pkg_debian="vkbasalt",
    ),
    "gpu-screen-recorder": DepSpec(
        id="gpu-screen-recorder",
        name="GPU Screen Recorder",
        desc="ShadowPlay tarzı Anlık Klip (Instant Replay) ve donanım video kaydı",
        check_cmds=("gpu-screen-recorder",),
        pkg_arch="gpu-screen-recorder",
        pkg_fedora="gpu-screen-recorder",
        pkg_debian="gpu-screen-recorder",
        aur_only=True,
    ),
    "pipewire": DepSpec(
        id="pipewire",
        name="PipeWire & WirePlumber",
        desc="Mikrofon fan gürültü engelleme ve oyun ses EQ profilleri",
        check_cmds=("pw-cli",),
        pkg_arch="pipewire",
        pkg_fedora="pipewire",
        pkg_debian="pipewire",
    ),
    "power-profiles-daemon": DepSpec(
        id="power-profiles-daemon",
        name="Power Profiles Daemon",
        desc="Sessiz / Dengeli / Performans sistem güç profilleri kontrolü",
        check_cmds=("powerprofilesctl",),
        pkg_arch="power-profiles-daemon",
        pkg_fedora="power-profiles-daemon",
        pkg_debian="power-profiles-daemon",
    ),
    "screenshot": DepSpec(
        id="screenshot",
        name="Ekran Görüntüsü Aracı (Spectacle / Grim)",
        desc="Tek tıkla masaüstü ve oyun ekran görüntüsü yakalama",
        check_cmds=("spectacle", "grim", "gnome-screenshot"),
        pkg_arch="spectacle",
        pkg_fedora="spectacle",
        pkg_debian="grim",
    ),
    "tor": DepSpec(
        id="tor",
        name="Tor Ağı (Anonim Yönlendirme)",
        desc="Hayalet Mod için sistem geneli 3 katmanlı şifreli Tor ağı ve Tor DNS",
        check_cmds=("tor",),
        pkg_arch="tor",
        pkg_fedora="tor",
        pkg_debian="tor",
    ),
    "wireguard-tools": DepSpec(
        id="wireguard-tools",
        name="WireGuard Araçları (wg-quick)",
        desc="Kalkan Modu (yüksek hızlı dengeli VPN tüneli) için gerekli",
        check_cmds=("wg-quick",),
        pkg_arch="wireguard-tools",
        pkg_fedora="wireguard-tools",
        pkg_debian="wireguard-tools",
    ),
    "macchanger": DepSpec(
        id="macchanger",
        name="MAC Adresi Değiştirici",
        desc="Kalkan ve Hayalet modlarında ağ kartı MAC kimliğini rastgeleleştirir",
        check_cmds=("macchanger",),
        pkg_arch="macchanger",
        pkg_fedora="macchanger",
        pkg_debian="macchanger",
    ),
    "bubblewrap": DepSpec(
        id="bubblewrap",
        name="Bubblewrap (Sandbox)",
        desc="Şüpheli linkler için gerçek ev dizinini ve tokenları gizleyen izole tarayıcı sandbox'ı",
        check_cmds=("bwrap",),
        pkg_arch="bubblewrap",
        pkg_fedora="bubblewrap",
        pkg_debian="bubblewrap",
    ),
    "torbrowser-launcher": DepSpec(
        id="torbrowser-launcher",
        name="Tor Browser Başlatıcı",
        desc="Resmi Tor Browser'ı imzalı olarak indirip doğrulayan başlatıcı",
        check_cmds=("torbrowser-launcher",),
        pkg_arch="torbrowser-launcher",
        pkg_fedora="torbrowser-launcher",
        pkg_debian="torbrowser-launcher",
    ),
}


FEATURE_DEPS: dict[str, tuple[str, ...]] = {
    "core": ("gtk4-layer-shell", "gamemode", "mangohud"),
    "hud": ("gtk4-layer-shell", "mangohud"),
    "enchant": ("gamescope", "vkbasalt"),
    "media_audio": ("gpu-screen-recorder", "pipewire", "screenshot"),
    "modes": ("power-profiles-daemon", "gamemode"),
    "stealth": ("tor", "wireguard-tools", "macchanger", "bubblewrap"),
}


FEATURE_TITLES: dict[str, str] = {
    "hud": "Oyun İçi HUD & MangoHud",
    "enchant": "Enchant & FPS Motoru",
    "media_audio": "Ses, Kayıt & Anlık Klip",
    "modes": "Performans Kipleri",
    "stealth": "Gizlilik & Anonimlik Merkezi",
}


def is_dep_installed(dep: DepSpec) -> bool:
    for cmd in dep.check_cmds:
        if shutil.which(cmd):
            return True
    for p in dep.check_paths:
        if Path(p).exists():
            return True
    return False


def get_missing_deps(feature_id: str) -> list[DepSpec]:
    keys = FEATURE_DEPS.get(feature_id, ())
    prof = get_system_profile()
    missing: list[DepSpec] = []
    for k in keys:
        spec = ALL_DEPS.get(k)
        if not spec:
            continue
        # For screenshot on Hyprland prefer grim
        if k == "screenshot" and prof.desktop == "hyprland":
            spec = DepSpec(
                id="screenshot",
                name="Grim Ekran Görüntüsü",
                desc=spec.desc,
                check_cmds=spec.check_cmds,
                pkg_arch="grim",
                pkg_fedora="grim",
                pkg_debian="grim",
            )
        if not is_dep_installed(spec):
            missing.append(spec)
    return missing


def get_all_core_missing() -> list[DepSpec]:
    return get_missing_deps("core")


def _pkg_for_distro(spec: DepSpec, pkg_manager: str) -> str:
    if pkg_manager in ("paru", "yay", "pacman"):
        return spec.pkg_arch
    if pkg_manager == "dnf":
        return spec.pkg_fedora
    if pkg_manager == "apt":
        return spec.pkg_debian
    return spec.pkg_arch


def install_deps_async(
    deps: list[DepSpec],
    on_log: Callable[[str], None],
    on_done: Callable[[bool, str], None],
) -> None:
    """Install missing packages asynchronously via pkexec (repo) + AUR helper (if needed)."""
    prof = get_system_profile()
    mgr = prof.pkg_manager

    repo_pkgs: list[str] = []
    aur_pkgs: list[str] = []
    for d in deps:
        pname = _pkg_for_distro(d, mgr)
        if not pname:
            continue
        if d.aur_only and mgr in ("paru", "yay", "pacman"):
            aur_pkgs.append(pname)
        else:
            repo_pkgs.append(pname)

    def _emit_log(txt: str) -> None:
        GLib.idle_add(on_log, txt)

    def _finish(ok: bool, msg: str) -> None:
        GLib.idle_add(on_done, ok, msg)

    def _worker() -> None:
        if mgr == "unknown":
            _finish(False, "Desteklenen paket yöneticisi (pacman/dnf/apt) bulunamadı.")
            return

        if not repo_pkgs and not aur_pkgs:
            _finish(True, "Kurulacak eksik paket yok.")
            return

        # 1. Install official repo packages via pkexec
        if repo_pkgs:
            if mgr in ("paru", "yay", "pacman"):
                cmd = ["pkexec", "pacman", "-S", "--needed", "--noconfirm", *repo_pkgs]
            elif mgr == "dnf":
                cmd = ["pkexec", "dnf", "install", "-y", *repo_pkgs]
            elif mgr == "apt":
                cmd = ["pkexec", "bash", "-c", f"apt-get update && apt-get install -y {' '.join(repo_pkgs)}"]
            else:
                _finish(False, f"Bilinmeyen paket yöneticisi: {mgr}")
                return

            _emit_log(f"Çalıştırılıyor: {' '.join(cmd)}")
            try:
                proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                )
                assert proc.stdout is not None
                for line in proc.stdout:
                    s = line.strip()
                    if s:
                        _emit_log(s)
                rc = proc.wait()
                if rc != 0:
                    _finish(False, f"Paket kurulumu iptal edildi veya hata verdi (kod: {rc}).")
                    return
            except Exception as e:
                _finish(False, f"Kurulum hatası: {e}")
                return

        # 2. Install AUR packages if helper exists
        if aur_pkgs:
            helper = shutil.which("paru") or shutil.which("yay")
            if not helper:
                _emit_log(f"Not: {', '.join(aur_pkgs)} AUR deposunda bulunuyor (paru/yay bulunamadı).")
                _finish(
                    True,
                    f"Temel paketler kuruldu! AUR için manuel kur: paru -S {' '.join(aur_pkgs)}",
                )
                return
            cmd_aur = [helper, "-S", "--needed", "--noconfirm", *aur_pkgs]
            _emit_log(f"AUR kuruluyor: {' '.join(cmd_aur)}")
            try:
                proc = subprocess.Popen(
                    cmd_aur,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                )
                assert proc.stdout is not None
                for line in proc.stdout:
                    s = line.strip()
                    if s:
                        _emit_log(s)
                rc = proc.wait()
                if rc != 0:
                    _finish(False, f"AUR kurulumu başarısız oldu (kod: {rc}). İstersen elle dene: {' '.join(cmd_aur)}")
                    return
            except Exception as e:
                _finish(False, f"AUR kurulum hatası: {e}")
                return

        _finish(True, "Tüm seçili bileşenler başarıyla kuruldu!")

    threading.Thread(target=_worker, daemon=True).start()
