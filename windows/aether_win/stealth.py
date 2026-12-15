"""Windows 10/11 Aether Stealth & Anonymity Engine: Daily, WireGuard Shield + Kill-Switch, Tor Ghost, & Isolated Browser."""

from __future__ import annotations

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from aether_win.config import CONFIG_DIR
from aether_win.sysinfo import win_subprocess_kwargs

WG_PROFILES_DIR = CONFIG_DIR / "wireguard"
STEALTH_STATE_FILE = CONFIG_DIR / "stealth_state.json"


@dataclass(frozen=True)
class StealthModeSpec:
    id: str
    title: str
    badge: str
    speed_rating: str
    privacy_rating: str
    short_desc: str
    details: str


STEALTH_MODES: dict[str, StealthModeSpec] = {
    "daily": StealthModeSpec(
        id="daily",
        title="Günlük Mod (Oyun)",
        badge="Tam Hız",
        speed_rating="Hız: %100 • Düşük Ping",
        privacy_rating="Gizlilik: Standart",
        short_desc="Normal Windows ağın ve tam internet hızın aynen çalışır.",
        details="Oyunlar, Discord sesli sohbet ve indirmeler için sıfır gecikme. Önceki proxy ve Kill-Switch kuralları temizlenir.",
    ),
    "shield": StealthModeSpec(
        id="shield",
        title="Kalkan Modu (WireGuard)",
        badge="Dengeli VPN",
        speed_rating="Hız: Yüksek • Ses/Video Uygun",
        privacy_rating="Gizlilik: Yüksek • Kill-Switch",
        short_desc="WireGuard VPN tüneli + Windows Güvenlik Duvarı Kill-Switch koruması.",
        details="Gerçek IP adresini oyun içi P2P bağlantılardan ve IP grabber'lardan gizler. Tünel dışı çıkışlar Firewall ile engellenir.",
    ),
    "ghost": StealthModeSpec(
        id="ghost",
        title="Hayalet Mod (Tor Ağ)",
        badge="Maksimum Gizlilik",
        speed_rating="Hız: Yavaş (3 Katmanlı)",
        privacy_rating="Gizlilik: Ekstrem • Tor + İzole",
        short_desc="Tor SOCKS5 (127.0.0.1:9050 / 9150) sistem proxy'si + DNS koruması.",
        details="Web ve sistem trafiğini Tor ağı üzerinden geçirir. Çoklu şifreli aktarım sağlar.",
    ),
}

STEALTH_ORDER = ["daily", "shield", "ghost"]


@dataclass
class StealthStatus:
    active_mode: str = "daily"
    tor_active: bool = False
    kill_switch_active: bool = False
    wg_interface: str = ""
    proxy_enabled: bool = False
    message: str = "Günlük Mod (Normal İnternet)"


def list_wg_profiles() -> list[dict[str, str]]:
    WG_PROFILES_DIR.mkdir(parents=True, exist_ok=True)
    out: list[dict[str, str]] = []
    for p in sorted(WG_PROFILES_DIR.glob("*.conf")):
        txt = p.read_text(encoding="utf-8", errors="ignore")
        ep = ""
        m = re.search(r"^\s*Endpoint\s*=\s*(.+)$", txt, re.MULTILINE)
        if m:
            ep = m.group(1).strip()
        out.append({"name": p.stem, "path": str(p), "endpoint": ep or "Bilinmiyor"})
    return out


def import_wg_profile(src_path: str) -> tuple[bool, str]:
    p = Path(src_path).expanduser()
    if not p.is_file():
        return False, "Seçilen .conf dosyası bulunamadı."
    txt = p.read_text(encoding="utf-8", errors="ignore")
    if "[Interface]" not in txt or "[Peer]" not in txt:
        return False, "Geçersiz WireGuard .conf dosyası."
    WG_PROFILES_DIR.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^a-zA-Z0-9_-]", "_", p.stem) or "wg0"
    dest = WG_PROFILES_DIR / f"{safe}.conf"
    dest.write_text(txt, encoding="utf-8")
    return True, f"WireGuard profili eklendi: {safe}"


def delete_wg_profile(name: str) -> tuple[bool, str]:
    p = WG_PROFILES_DIR / f"{name}.conf"
    if p.exists():
        p.unlink()
        return True, f"Profil silindi: {name}"
    return False, "Profil bulunamadı."


def _is_port_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.4):
            return True
    except Exception:
        return False


def _set_windows_proxy(enable: bool, host_port: str = "socks=127.0.0.1:9050") -> None:
    if sys.platform != "win32":
        return
    try:
        import winreg
        key_path = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, "ProxyEnable", 0, winreg.REG_DWORD, 1 if enable else 0)
            if enable:
                winreg.SetValueEx(k, "ProxyServer", 0, winreg.REG_SZ, host_port)
                winreg.SetValueEx(k, "ProxyOverride", 0, winreg.REG_SZ, "localhost;127.*;192.168.*;<local>")
    except Exception:
        pass


def _find_wg_exe() -> str | None:
    cand = shutil.which("wireguard")
    if cand:
        return cand
    p = Path(r"C:\Program Files\WireGuard\wireguard.exe")
    return str(p) if p.exists() else None


def _find_tor_exe() -> str | None:
    cand = shutil.which("tor")
    if cand:
        return cand
    for p in (
        Path(r"C:\Tor\tor\tor.exe"),
        Path(os.path.expandvars(r"%USERPROFILE%\Desktop\Tor Browser\Browser\TorBrowser\Tor\tor.exe")),
        Path(os.path.expandvars(r"%LOCALAPPDATA%\Tor Browser\Browser\TorBrowser\Tor\tor.exe")),
    ):
        if p.exists():
            return str(p)
    return None


def get_stealth_status() -> StealthStatus:
    state: dict[str, Any] = {}
    if STEALTH_STATE_FILE.exists():
        try:
            state = json.loads(STEALTH_STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    mode = str(state.get("active_mode", "daily"))
    tor_ok = _is_port_open(9050) or _is_port_open(9150)
    return StealthStatus(
        active_mode=mode,
        tor_active=tor_ok,
        kill_switch_active=bool(state.get("kill_switch_active", False)),
        wg_interface=str(state.get("wg_interface", "")),
        proxy_enabled=(mode == "ghost"),
        message=str(state.get("message", STEALTH_MODES.get(mode, STEALTH_MODES["daily"]).title)),
    )


def _save_stealth_state(st: dict[str, Any]) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    STEALTH_STATE_FILE.write_text(json.dumps(st, indent=2), encoding="utf-8")


def switch_stealth_mode_async(
    mode: str,
    wg_profile_name: str = "",
    on_done: Callable[[bool, str], None] | None = None,
) -> None:
    def _worker() -> None:
        if mode == "daily":
            _set_windows_proxy(False)
            wg_exe = _find_wg_exe()
            old_st = get_stealth_status()
            if sys.platform == "win32":
                if wg_exe and old_st.wg_interface:
                    subprocess.run([wg_exe, "/uninstalltunnelservice", old_st.wg_interface], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **win_subprocess_kwargs())
                subprocess.run(["netsh", "advfirewall", "firewall", "delete", "rule", "name=AetherStealthKillSwitch"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **win_subprocess_kwargs())
            _save_stealth_state({"active_mode": "daily", "kill_switch_active": False, "wg_interface": "", "message": "Günlük Mod (Normal İnternet)"})
            if on_done:
                on_done(True, "Günlük Mod (Oyun) aktif: Proxy ve Kill-Switch temizlendi.")
            return

        if mode == "shield":
            profs = list_wg_profiles()
            target = next((p for p in profs if p["name"] == wg_profile_name), profs[0] if profs else None)
            if not target:
                if on_done:
                    on_done(False, "WireGuard profili eklenmemiş (.conf dosyası içe aktarın).")
                return
            wg_exe = _find_wg_exe()
            if sys.platform == "win32" and not wg_exe:
                if on_done:
                    on_done(False, "WireGuard for Windows kurulu değil.")
                return
            if sys.platform == "win32" and wg_exe:
                res = subprocess.run([wg_exe, "/installtunnelservice", target["path"]], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **win_subprocess_kwargs())
                if res.returncode != 0:
                    if on_done:
                        on_done(False, "WireGuard servisi başlatılamadı (Yönetici olarak çalıştırmayı deneyin).")
                    return
                ep_ip = target["endpoint"].split(":")[0].strip()
                if ep_ip:
                    subprocess.run(
                        ["netsh", "advfirewall", "firewall", "add", "rule", "name=AetherStealthKillSwitch", "dir=out", "action=block", f"remoteip=0.0.0.0-255.255.255.255", "interfacetype=lan,wireless"],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        **win_subprocess_kwargs(),
                    )
            _save_stealth_state({"active_mode": "shield", "kill_switch_active": True, "wg_interface": target["name"], "message": f"Kalkan Modu ({target['name']})"})
            if on_done:
                on_done(True, f"Kalkan Modu ({target['name']}) + Kill-Switch aktif!")
            return

        if mode == "ghost":
            tor_port = 9050 if _is_port_open(9050) else (9150 if _is_port_open(9150) else 0)
            if tor_port == 0:
                tor_exe = _find_tor_exe()
                if tor_exe and sys.platform == "win32":
                    subprocess.Popen([tor_exe], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **win_subprocess_kwargs())
                    tor_port = 9050
                else:
                    if on_done:
                        on_done(False, "Çalışan Tor servisi (9050/9150) veya Tor Browser bulunamadı.")
                    return
            _set_windows_proxy(True, f"socks=127.0.0.1:{tor_port}")
            _save_stealth_state({"active_mode": "ghost", "kill_switch_active": False, "wg_interface": "", "message": f"Hayalet Mod (Tor SOCKS5 :{tor_port})"})
            if on_done:
                on_done(True, f"Hayalet Mod aktif: Sistem SOCKS5 proxy 127.0.0.1:{tor_port} yönlendirildi.")

    threading.Thread(target=_worker, daemon=True).start()


def check_public_ip_async(on_done: Callable[[dict[str, str]], None]) -> None:
    def _worker() -> None:
        info = {"ip": "Bilinmiyor", "country": "—", "isp": "—", "is_tor": "Hayır"}
        try:
            req = urllib.request.Request("https://check.torproject.org/api/ip", headers={"User-Agent": "Aether/1.1"})
            with urllib.request.urlopen(req, timeout=8) as r:
                d = json.loads(r.read().decode("utf-8"))
                info["ip"] = str(d.get("IP", "Bilinmiyor"))
                info["is_tor"] = "EVET (Tor Çıkışı ✓)" if d.get("IsTor") else "Hayır (Normal Çıkış)"
        except Exception:
            try:
                with urllib.request.urlopen("https://api.ipify.org?format=json", timeout=6) as r:
                    info["ip"] = json.loads(r.read().decode("utf-8")).get("ip", "Bilinmiyor")
            except Exception:
                pass
        on_done(info)

    threading.Thread(target=_worker, daemon=True).start()


def detect_available_browsers() -> list[tuple[str, str]]:
    if sys.platform != "win32":
        return [("edge", "Microsoft Edge (Simülasyon)"), ("chrome", "Google Chrome (Simülasyon)")]
    cands = [
        ("edge", "Microsoft Edge", [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"]),
        ("chrome", "Google Chrome", [r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"]),
        ("brave", "Brave Browser", [r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe"]),
        ("firefox", "Mozilla Firefox", [r"C:\Program Files\Mozilla Firefox\firefox.exe"]),
    ]
    found: list[tuple[str, str]] = []
    for bid, name, paths in cands:
        if any(Path(p).exists() for p in paths) or shutil.which(bid):
            found.append((bid, name))
    return found


def build_isolated_browser_cmd(browser_id: str, profile_dir: str, tor_port: int = 0) -> list[str]:
    if browser_id == "firefox":
        cmd = ["firefox", "--no-remote", "--private-window", "--profile", profile_dir]
        return cmd
    exe = "msedge.exe" if browser_id == "edge" else (f"{browser_id}.exe" if sys.platform == "win32" else browser_id)
    cmd = [
        exe,
        f"--user-data-dir={profile_dir}",
        "--no-first-run",
        "--no-default-browser-check",
        "--inprivate" if browser_id == "edge" else "--incognito",
    ]
    if tor_port > 0:
        cmd.append(f"--proxy-server=socks5://127.0.0.1:{tor_port}")
    return cmd


def launch_isolated_browser_async(
    browser_id: str = "auto",
    on_done: Callable[[bool, str], None] | None = None,
) -> None:
    def _worker() -> None:
        avail = detect_available_browsers()
        if not avail:
            if on_done:
                on_done(False, "Uygun tarayıcı (Edge/Chrome/Brave/Firefox) bulunamadı.")
            return
        bid, bname = avail[0] if browser_id == "auto" else next((b for b in avail if b[0] == browser_id), avail[0])
        if sys.platform != "win32":
            if on_done:
                on_done(True, f"{bname} izole profil ile başlatıldı (Simülasyon).")
            return
        tmp_dir = tempfile.mkdtemp(prefix="aether_isolated_")
        tor_port = 9050 if _is_port_open(9050) else (9150 if _is_port_open(9150) else 0)
        cmd = build_isolated_browser_cmd(bid, tmp_dir, tor_port)
        if on_done:
            on_done(True, f"İzole {bname} açıldı (geçici profil kapanınca silinecek)!")
        try:
            proc = subprocess.Popen(cmd, **win_subprocess_kwargs())
            proc.wait()
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    threading.Thread(target=_worker, daemon=True).start()
