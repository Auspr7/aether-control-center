"""Aether Stealth & Anonymity Engine — 3-Mode Network Privacy Controller + Isolated Browser Sandbox."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from gi.repository import GLib

from aether.config import CONFIG_DIR

RUN_STATUS_FILE = Path("/run/aether-stealth/status.json")
LOCAL_HELPER_PATH = Path(__file__).resolve().parents[1] / "aether_stealth_helper.py"
SYSTEM_HELPER_PATH = Path("/usr/local/libexec/aether-stealth-helper")

WG_PROFILES_DIR = CONFIG_DIR / "wireguard"
TOR_BRIDGES_FILE = CONFIG_DIR / "tor_bridges.txt"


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
        privacy_rating="Gizlilik: Standart + Pasif Kalkan",
        short_desc="Mevcut CachyOS ayarların, Zapret DPI ve tam internet hızın aynen çalışır.",
        details="Oyunlar, Discord sesli sohbet ve indirmeler için sıfır gecikme. Pasif giriş kalkanı isteğe bağlı olarak arka planda port taramalarını engeller.",
    ),
    "shield": StealthModeSpec(
        id="shield",
        title="Kalkan Modu (WireGuard)",
        badge="Dengeli VPN",
        speed_rating="Hız: Yüksek • Ses/Video Uygun",
        privacy_rating="Gizlilik: Yüksek • Kill-Switch",
        short_desc="WireGuard VPN tüneli + çekirdek seviyesi Kill-Switch ve DNS sızıntı koruması.",
        details="Gerçek IP adresini Discord panelcileri, IP grabber linkleri ve ISS'den gizler. Tünel koparsa internet anında kesilir, tek paket dışarı sızmaz.",
    ),
    "ghost": StealthModeSpec(
        id="ghost",
        title="Hayalet Modu (Tam Tor)",
        badge="Üst Düzey",
        speed_rating="Hız: Düşük (3 Katmanlı Tor)",
        privacy_rating="Anonimlik: Maksimum • Sıfır Sızıntı",
        short_desc="Sistem geneli şeffaf Tor yönlendirmesi, WebRTC/UDP/IPv6 bloklama ve Tor DNS.",
        details="Tüm TCP ve DNS trafiğini zorunlu olarak Tor ağına kilitler. WebRTC, UDP, IPv6 ve Tailscale/Zapret sızıntılarını tamamen keser. Tek tıkla yeni IP alabilirsin.",
    ),
}

STEALTH_MODE_ORDER: tuple[str, ...] = ("daily", "shield", "ghost")


@dataclass
class WgProfile:
    name: str
    path: str
    endpoint: str
    dns: str
    has_ipv6: bool
    managed: bool


@dataclass
class NetworkIdentity:
    ok: bool
    ip: str = "Bilinmiyor"
    country: str = "-"
    city: str = ""
    isp: str = "-"
    is_tor: bool = False
    dns_summary: str = "-"
    error: str = ""


def _file_sha256(p: Path) -> str:
    try:
        return hashlib.sha256(p.read_bytes()).hexdigest()
    except Exception:
        return ""


def _resolve_helper_path() -> Path:
    """Use root-owned /usr/local/libexec/aether-stealth-helper when installed & up to date."""
    if SYSTEM_HELPER_PATH.is_file() and os.access(SYSTEM_HELPER_PATH, os.X_OK):
        if not LOCAL_HELPER_PATH.is_file() or _file_sha256(SYSTEM_HELPER_PATH) == _file_sha256(LOCAL_HELPER_PATH):
            return SYSTEM_HELPER_PATH
    return LOCAL_HELPER_PATH


def is_passwordless_stealth_ready() -> bool:
    return (
        SYSTEM_HELPER_PATH.is_file()
        and Path("/usr/share/polkit-1/actions/org.aether.stealth.policy").is_file()
        and _file_sha256(SYSTEM_HELPER_PATH) == _file_sha256(LOCAL_HELPER_PATH)
    )


def _quick_cmd(cmd: list[str], timeout: int = 3) -> str:
    try:
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=timeout)
        return res.stdout.strip() if res.returncode == 0 else ""
    except Exception:
        return ""


def _detect_default_iface() -> str:
    out = _quick_cmd(["ip", "-4", "route", "show", "default"])
    for line in out.splitlines():
        m = re.search(r"\bdev\s+([a-zA-Z0-9_.-]+)", line)
        if m and m.group(1) != "aether-wg0":
            return m.group(1)
    return ""


def _read_mac(iface: str) -> str:
    if not iface:
        return ""
    p = Path(f"/sys/class/net/{iface}/address")
    try:
        return p.read_text(encoding="utf-8").strip().upper()
    except Exception:
        return ""


def read_live_status() -> dict[str, Any]:
    """Read current stealth runtime status without requiring root privileges."""
    status: dict[str, Any] = {
        "mode": "daily",
        "killswitch_active": False,
        "passive_shield_active": False,
        "tor_running": False,
        "tor_bootstrap": 0,
        "tor_bridge_mode": "none",
        "wg_active": False,
        "wg_profile_name": "",
        "wg_endpoint": "",
        "zapret_active": _quick_cmd(["systemctl", "is-active", "zapret.service"]) == "active",
        "zapret_paused_by_aether": False,
        "tailscale_active": _quick_cmd(["systemctl", "is-active", "tailscaled.service"]) == "active",
        "tailscale_paused_by_aether": False,
        "ufw_active": _quick_cmd(["systemctl", "is-active", "ufw.service"]) == "active",
        "ipv6_disabled": False,
        "dns_locked": Path("/run/systemd/resolved.conf.d/99-aether-tor.conf").exists()
        or Path("/run/systemd/resolved.conf.d/99-aether-wg.conf").exists(),
        "iface": "",
        "mac": "",
        "mac_randomized": False,
    }

    if RUN_STATUS_FILE.is_file():
        try:
            saved = json.loads(RUN_STATUS_FILE.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                status.update(saved)
        except Exception:
            pass

    # Cross-check live kernel / interface facts
    wg_up = Path("/sys/class/net/aether-wg0").exists()
    status["wg_active"] = wg_up
    if status["mode"] == "shield" and not wg_up:
        status["mode"] = "daily"

    iface = status.get("iface") or _detect_default_iface()
    status["iface"] = iface
    status["mac"] = _read_mac(iface)
    try:
        v6 = Path("/proc/sys/net/ipv6/conf/all/disable_ipv6").read_text(encoding="utf-8").strip()
        status["ipv6_disabled"] = v6 == "1"
    except Exception:
        pass
    status["zapret_active"] = _quick_cmd(["systemctl", "is-active", "zapret.service"]) == "active"
    status["tailscale_active"] = _quick_cmd(["systemctl", "is-active", "tailscaled.service"]) == "active"
    status["ufw_active"] = _quick_cmd(["systemctl", "is-active", "ufw.service"]) == "active"
    return status


def detect_stealth_capabilities() -> dict[str, bool]:
    home = Path.home()
    pt_dir = home / ".local/share/torbrowser/tbb/x86_64/tor-browser/Browser/TorBrowser/Tor/PluggableTransports"
    tbb_start = home / ".local/share/torbrowser/tbb/x86_64/tor-browser/Browser/start-tor-browser"
    return {
        "tor": bool(shutil.which("tor")),
        "wg": bool(shutil.which("wg-quick") and shutil.which("wg")),
        "nft": bool(shutil.which("nft")),
        "macchanger": bool(shutil.which("macchanger") or shutil.which("nmcli")),
        "bwrap": bool(shutil.which("bwrap")),
        "librewolf": bool(shutil.which("librewolf")),
        "firefox": bool(shutil.which("firefox")),
        "torbrowser": bool(shutil.which("torbrowser-launcher") or tbb_start.is_file()),
        "obfs4": bool(
            shutil.which("lyrebird")
            or shutil.which("obfs4proxy")
            or (pt_dir / "lyrebird").is_file()
            or (pt_dir / "obfs4proxy").is_file()
        ),
        "snowflake": bool(
            shutil.which("snowflake-client")
            or shutil.which("snowflake-pt-client")
            or (pt_dir / "snowflake-client").is_file()
        ),
    }


def _invoke_helper_async(
    args: list[str],
    on_done: Callable[[bool, str, dict[str, Any]], None],
    timeout: int = 75,
) -> None:
    def _worker() -> None:
        helper = _resolve_helper_path()
        cmd = ["pkexec", str(helper), *args]
        try:
            res = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=timeout,
            )
            out = (res.stdout or "").strip()
            err = (res.stderr or "").strip()
            payload: dict[str, Any] = {}
            if out:
                # Parse last JSON line in case anything printed earlier
                for line in reversed(out.splitlines()):
                    line = line.strip()
                    if line.startswith("{") and line.endswith("}"):
                        try:
                            payload = json.loads(line)
                            break
                        except Exception:
                            pass
            if payload.get("ok"):
                ok = True
                msg = str(payload.get("message", "İşlem tamamlandı."))
                st = payload.get("status") if isinstance(payload.get("status"), dict) else read_live_status()
            else:
                ok = False
                if res.returncode == 126 or "dismissed" in err.lower() or "not authorized" in err.lower():
                    msg = "Yetkilendirme iptal edildi."
                else:
                    msg = str(payload.get("error") or err or out or f"Hata (kod {res.returncode})")
                st = read_live_status()
        except subprocess.TimeoutExpired:
            ok = False
            msg = "İşlem zaman aşımına uğradı."
            st = read_live_status()
        except Exception as e:
            ok = False
            msg = f"Yardımcı çalıştırma hatası: {e}"
            st = read_live_status()

        GLib.idle_add(lambda: (on_done(ok, msg, st), False)[1])

    threading.Thread(target=_worker, daemon=True).start()


def apply_daily_mode_async(on_done: Callable[[bool, str, dict[str, Any]], None]) -> None:
    _invoke_helper_async(["daily"], on_done)


def apply_emergency_reset_async(on_done: Callable[[bool, str, dict[str, Any]], None]) -> None:
    _invoke_helper_async(["emergency-reset"], on_done)


def apply_shield_mode_async(
    profile_path: str,
    allow_lan: bool,
    randomize_mac: bool,
    pause_tailscale: bool,
    on_done: Callable[[bool, str, dict[str, Any]], None],
) -> None:
    _invoke_helper_async(
        [
            "shield",
            "--profile",
            profile_path,
            "--allow-lan",
            "1" if allow_lan else "0",
            "--randomize-mac",
            "1" if randomize_mac else "0",
            "--pause-tailscale",
            "1" if pause_tailscale else "0",
        ],
        on_done,
    )


def apply_ghost_mode_async(
    bridge_mode: str,
    allow_lan: bool,
    randomize_mac: bool,
    on_done: Callable[[bool, str, dict[str, Any]], None],
) -> None:
    args = [
        "ghost",
        "--bridge",
        bridge_mode if bridge_mode in ("none", "obfs4", "snowflake") else "none",
        "--allow-lan",
        "1" if allow_lan else "0",
        "--randomize-mac",
        "1" if randomize_mac else "0",
        "--user-home",
        str(Path.home()),
    ]
    if TOR_BRIDGES_FILE.is_file():
        args.extend(["--bridges-file", str(TOR_BRIDGES_FILE)])
    _invoke_helper_async(args, on_done, timeout=80)


def set_passive_shield_async(
    enabled: bool,
    on_done: Callable[[bool, str, dict[str, Any]], None],
) -> None:
    _invoke_helper_async(["passive", "on" if enabled else "off"], on_done)


def request_new_tor_identity_async(on_done: Callable[[bool, str, dict[str, Any]], None]) -> None:
    _invoke_helper_async(["newnym"], on_done, timeout=15)


# ---------------------------------------------------------------------------
# WireGuard Profile Management (Safe validation & sanitization)
# ---------------------------------------------------------------------------

def _inspect_wg_text(raw: str) -> tuple[bool, str, dict[str, Any]]:
    has_iface = False
    has_peer = False
    has_priv = False
    has_pub = False
    endpoint = ""
    dns = ""
    has_ipv6 = False
    section = ""
    for line in raw.splitlines():
        s = line.strip()
        if not s or s.startswith("#") or s.startswith(";"):
            continue
        low = s.lower()
        if low == "[interface]":
            section = "interface"
            has_iface = True
            continue
        if low == "[peer]":
            section = "peer"
            has_peer = True
            continue
        if "=" not in s:
            continue
        k, v = [p.strip() for p in s.split("=", 1)]
        kl = k.lower()
        if section == "interface":
            if kl == "privatekey" and v:
                has_priv = True
            elif kl == "dns":
                dns = v
            elif kl == "address" and ":" in v:
                has_ipv6 = True
        elif section == "peer":
            if kl == "publickey" and v:
                has_pub = True
            elif kl == "endpoint":
                endpoint = v

    if not (has_iface and has_peer and has_priv and has_pub and endpoint):
        return False, "Geçersiz WireGuard .conf dosyası ([Interface], [Peer], PrivateKey, PublicKey ve Endpoint gerekli).", {}
    return True, "ok", {"endpoint": endpoint, "dns": dns or "Otomatik (9.9.9.9)", "has_ipv6": has_ipv6}


def list_wg_profiles() -> list[WgProfile]:
    WG_PROFILES_DIR.mkdir(parents=True, exist_ok=True)
    profiles: list[WgProfile] = []
    seen: set[str] = set()

    for directory, managed in ((WG_PROFILES_DIR, True), (Path("/etc/wireguard"), False)):
        if not directory.is_dir():
            continue
        try:
            entries = sorted(directory.glob("*.conf"))
        except PermissionError:
            continue
        for p in entries:
            try:
                raw = p.read_text(encoding="utf-8")
            except Exception:
                continue
            ok, _err, info = _inspect_wg_text(raw)
            if not ok:
                continue
            key = str(p.resolve())
            if key in seen:
                continue
            seen.add(key)
            profiles.append(
                WgProfile(
                    name=p.stem,
                    path=key,
                    endpoint=info["endpoint"],
                    dns=info["dns"],
                    has_ipv6=info["has_ipv6"],
                    managed=managed,
                )
            )
    return profiles


def import_wg_profile(src_path: Path) -> tuple[bool, str, str]:
    try:
        raw = src_path.read_text(encoding="utf-8")
    except Exception as e:
        return False, f"Dosya okunamadı: {e}", ""
    return save_wg_profile_text(src_path.stem, raw)


def save_wg_profile_text(name: str, raw_text: str) -> tuple[bool, str, str]:
    ok, err, _info = _inspect_wg_text(raw_text)
    if not ok:
        return False, err, ""
    safe_name = re.sub(r"[^a-zA-Z0-9_.-]+", "_", name.strip()).strip("._") or "wireguard_profil"
    if not safe_name.endswith(".conf"):
        safe_name += ".conf"
    WG_PROFILES_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(WG_PROFILES_DIR, 0o700)
    dst = WG_PROFILES_DIR / safe_name
    dst.write_text(raw_text.strip() + "\n", encoding="utf-8")
    os.chmod(dst, 0o600)
    return True, f"WireGuard profili eklendi: {dst.stem}", str(dst.resolve())


def delete_wg_profile(path_str: str) -> tuple[bool, str]:
    try:
        p = Path(path_str).resolve()
        if WG_PROFILES_DIR.resolve() not in p.parents:
            return False, "Yalnızca Aether'a içe aktarılan profiller silinebilir."
        if p.exists():
            p.unlink()
        return True, f"Profil silindi: {p.stem}"
    except Exception as e:
        return False, f"Silinemedi: {e}"


# ---------------------------------------------------------------------------
# Tor Bridges Persistence
# ---------------------------------------------------------------------------

def load_tor_bridges() -> str:
    if not TOR_BRIDGES_FILE.is_file():
        return ""
    try:
        return TOR_BRIDGES_FILE.read_text(encoding="utf-8")
    except Exception:
        return ""


def save_tor_bridges(text: str) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    TOR_BRIDGES_FILE.write_text(text.strip() + ("\n" if text.strip() else ""), encoding="utf-8")


# ---------------------------------------------------------------------------
# Live Network Identity & Leak Verification
# ---------------------------------------------------------------------------

def _curl_json(url: str, use_tor_socks: bool, timeout: int = 12) -> dict[str, Any]:
    cmd = ["curl", "-fsSL", "--max-time", str(timeout)]
    if use_tor_socks:
        cmd.extend(["--socks5-hostname", "127.0.0.1:9050"])
    cmd.append(url)
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=timeout + 3)
    if res.returncode != 0 or not res.stdout.strip():
        return {}
    try:
        data = json.loads(res.stdout)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _get_dns_summary() -> str:
    if Path("/run/systemd/resolved.conf.d/99-aether-tor.conf").exists():
        return "Tor DNSPort (127.0.0.1:9053) • Sızıntı Kilitli"
    if Path("/run/systemd/resolved.conf.d/99-aether-wg.conf").exists():
        txt = Path("/run/systemd/resolved.conf.d/99-aether-wg.conf").read_text(encoding="utf-8", errors="ignore")
        m = re.search(r"^DNS=(.+)$", txt, re.M)
        return f"VPN DNS ({m.group(1).strip()}) • Kilitli" if m else "VPN DNS • Kilitli"
    out = _quick_cmd(["resolvectl", "status"])
    m = re.search(r"Current DNS Server:\s*(.+)", out)
    if m:
        return f"Sistem DNS ({m.group(1).strip()})"
    return "Standart Sistem DNS"


def verify_network_async(
    ghost_active: bool,
    on_done: Callable[[NetworkIdentity], None],
) -> None:
    def _worker() -> None:
        ident = NetworkIdentity(ok=False, dns_summary=_get_dns_summary())
        try:
            # Always test REAL system-wide routing (no SOCKS bypass) so Ghost/Shield
            # transparent redirection & DNS lock are genuinely end-to-end verified!
            tor_check = _curl_json("https://check.torproject.org/api/ip", use_tor_socks=False, timeout=16)
            if tor_check:
                ident.ip = str(tor_check.get("IP", "Bilinmiyor"))
                ident.is_tor = bool(tor_check.get("IsTor", False))
                ident.ok = True

            geo = _curl_json("https://ipwho.is/", use_tor_socks=False, timeout=14)
            if geo and geo.get("success", True) and geo.get("ip"):
                if not ident.ok:
                    ident.ip = str(geo.get("ip", "Bilinmiyor"))
                    ident.ok = True
                ident.country = str(geo.get("country", "-"))
                ident.city = str(geo.get("city", ""))
                conn = geo.get("connection") or {}
                ident.isp = str(conn.get("isp") or conn.get("org") or "-")
            elif not ident.ok:
                geo2 = _curl_json("https://ipapi.co/json/", use_tor_socks=False, timeout=14)
                if geo2 and geo2.get("ip"):
                    ident.ip = str(geo2.get("ip"))
                    ident.country = str(geo2.get("country_name", "-"))
                    ident.city = str(geo2.get("city", ""))
                    ident.isp = str(geo2.get("org", "-"))
                    ident.ok = True

            if not ident.ok:
                ident.error = "Dış IP sorgulanamadı (ağ bağlantısını veya Tor devresini kontrol edin)."
        except Exception as e:
            ident.error = f"Doğrulama hatası: {e}"

        GLib.idle_add(lambda: (on_done(ident), False)[1])

    threading.Thread(target=_worker, daemon=True).start()


# ---------------------------------------------------------------------------
# Isolated Sandbox Browser Launcher (Bubblewrap + Hardened LibreWolf / Firefox)
# ---------------------------------------------------------------------------

def _sanitize_url(raw_url: str) -> str:
    url = raw_url.strip()
    if not url:
        return ""
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    return url


def _build_hardened_user_js(use_tor_socks: bool) -> str:
    lines = [
        '// Aether Ephemeral Hardened Sandbox Profile (auto-deleted on close)',
        'user_pref("media.peerconnection.enabled", false);',
        'user_pref("media.peerconnection.ice.default_address_only", true);',
        'user_pref("media.peerconnection.ice.no_host", true);',
        'user_pref("media.navigator.enabled", false);',
        'user_pref("privacy.resistFingerprinting", true);',
        'user_pref("privacy.firstparty.isolate", true);',
        'user_pref("privacy.trackingprotection.enabled", true);',
        'user_pref("privacy.trackingprotection.socialtracking.enabled", true);',
        'user_pref("webgl.disabled", true);',
        'user_pref("geo.enabled", false);',
        'user_pref("dom.battery.enabled", false);',
        'user_pref("dom.security.https_only_mode", true);',
        'user_pref("network.dns.disablePrefetch", true);',
        'user_pref("network.prefetch-next", false);',
        'user_pref("network.predictor.enabled", false);',
        'user_pref("network.http.referer.XOriginPolicy", 2);',
        'user_pref("browser.cache.disk.enable", false);',
        'user_pref("browser.privatebrowsing.autostart", true);',
        'user_pref("browser.safebrowsing.downloads.remote.enabled", false);',
        'user_pref("datareporting.healthreport.uploadEnabled", false);',
        'user_pref("toolkit.telemetry.enabled", false);',
        'user_pref("browser.shell.checkDefaultBrowser", false);',
        'user_pref("browser.startup.homepage_override.mstone", "ignore");',
    ]
    if use_tor_socks:
        lines.extend([
            'user_pref("network.proxy.type", 1);',
            'user_pref("network.proxy.socks", "127.0.0.1");',
            'user_pref("network.proxy.socks_port", 9050);',
            'user_pref("network.proxy.socks_version", 5);',
            'user_pref("network.proxy.socks_remote_dns", true);',
            'user_pref("network.proxy.no_proxies_on", "");',
        ])
    return "\n".join(lines) + "\n"


def launch_isolated_browser(url: str = "", use_tor_socks: bool = False) -> tuple[bool, str]:
    """Launch LibreWolf (or Firefox) inside an ephemeral Bubblewrap sandbox with zero $HOME access."""
    browser_bin = shutil.which("librewolf") or shutil.which("firefox")
    if not browser_bin:
        return False, "İzole tarayıcı için LibreWolf veya Firefox bulunamadı."

    bwrap_bin = shutil.which("bwrap")
    sandbox_root = Path(tempfile.mkdtemp(prefix="aether-sandbox-"))
    os.chmod(sandbox_root, 0o700)
    fake_home = sandbox_root / "home"
    profile_dir = sandbox_root / "profile"
    fake_home.mkdir(parents=True, exist_ok=True)
    profile_dir.mkdir(parents=True, exist_ok=True)
    (profile_dir / "user.js").write_text(_build_hardened_user_js(use_tor_socks), encoding="utf-8")

    clean_url = _sanitize_url(url)
    browser_name = Path(browser_bin).name
    browser_args = [browser_bin, "--no-remote", "--profile", "/sandbox/profile", "--private-window"]
    if clean_url:
        browser_args.append(clean_url)
    else:
        browser_args.append("https://check.torproject.org/" if use_tor_socks else "https://browserleaks.com/ip")

    uid = os.getuid()
    xdg_rt = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{uid}")
    wayland_disp = os.environ.get("WAYLAND_DISPLAY", "")
    x11_disp = os.environ.get("DISPLAY", "")

    if bwrap_bin:
        cmd: list[str] = [
            bwrap_bin,
            "--die-with-parent",
            "--unshare-pid",
            "--unshare-uts",
            "--unshare-ipc",
            "--hostname",
            "aether-sandbox",
            "--ro-bind",
            "/usr",
            "/usr",
            "--ro-bind",
            "/etc",
            "/etc",
            "--symlink",
            "usr/bin",
            "/bin",
            "--symlink",
            "usr/lib",
            "/lib",
            "--symlink",
            "usr/lib",
            "/lib64",
            "--proc",
            "/proc",
            "--dev",
            "/dev",
            "--tmpfs",
            "/tmp",
            "--tmpfs",
            "/var",
            "--tmpfs",
            "/run",
            "--bind",
            str(fake_home),
            str(Path.home()),
            "--bind",
            str(profile_dir),
            "/sandbox/profile",
            "--dir",
            xdg_rt,
            "--setenv",
            "HOME",
            str(Path.home()),
            "--setenv",
            "XDG_RUNTIME_DIR",
            xdg_rt,
            "--setenv",
            "MOZ_ENABLE_WAYLAND",
            "1" if wayland_disp else "0",
        ]
        # Allow read-only DNS resolution via systemd-resolved inside sandbox
        if Path("/run/systemd/resolve").exists():
            cmd.extend(["--ro-bind", "/run/systemd/resolve", "/run/systemd/resolve"])
        # Pass GPU render node for smooth window compositing (no webcam /dev/video*!)
        if Path("/dev/dri").exists():
            cmd.extend(["--dev-bind", "/dev/dri", "/dev/dri"])
        if wayland_disp:
            wl_sock = Path(xdg_rt) / wayland_disp
            if wl_sock.exists():
                cmd.extend(["--ro-bind", str(wl_sock), str(wl_sock)])
        if x11_disp and Path("/tmp/.X11-unix").exists():
            cmd.extend(["--ro-bind", "/tmp/.X11-unix", "/tmp/.X11-unix"])
            xauth = os.environ.get("XAUTHORITY", "")
            if xauth and Path(xauth).is_file():
                cmd.extend(["--ro-bind", xauth, "/tmp/.Xauthority", "--setenv", "XAUTHORITY", "/tmp/.Xauthority"])
        # Shared system libraries / fonts / icons if separate
        for extra_ro in ("/opt", "/sys/devices/pci0000:00", "/sys/dev/char", "/sys/bus/pci"):
            if Path(extra_ro).exists():
                cmd.extend(["--ro-bind", extra_ro, extra_ro])
        cmd.extend(["--", *browser_args])
        mode_lbl = f"{browser_name} (Bubblewrap Sandbox — $HOME İzole)"
    else:
        browser_args[3] = str(profile_dir)
        cmd = browser_args
        mode_lbl = f"{browser_name} (Geçici Profil)"

    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        def _cleanup_on_exit() -> None:
            try:
                proc.wait()
            finally:
                shutil.rmtree(sandbox_root, ignore_errors=True)

        threading.Thread(target=_cleanup_on_exit, daemon=True).start()
        return True, f"İzole tarayıcı açıldı: {mode_lbl}. Kapanınca tüm izler otomatik silinecek."
    except Exception as e:
        shutil.rmtree(sandbox_root, ignore_errors=True)
        return False, f"İzole tarayıcı başlatılamadı: {e}"


def launch_tor_browser(url: str = "", ghost_active: bool = False) -> tuple[bool, str]:
    tbb_start = Path.home() / ".local/share/torbrowser/tbb/x86_64/tor-browser/Browser/start-tor-browser"
    launcher = shutil.which("torbrowser-launcher")
    env = os.environ.copy()
    if ghost_active:
        # Prevent Tor-over-Tor when system-wide Ghost Mode is already active!
        env["TOR_TRANSPROXY"] = "1"
        env["TOR_SKIP_LAUNCH"] = "1"
        env["TOR_SOCKS_HOST"] = "127.0.0.1"
        env["TOR_SOCKS_PORT"] = "9050"

    clean_url = _sanitize_url(url)
    if tbb_start.is_file():
        cmd = [str(tbb_start)]
        if clean_url:
            cmd.append(clean_url)
        subprocess.Popen(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True, "Tor Browser başlatıldı" + (" (Hayalet Mod SOCKS köprülü — Tor-over-Tor kapalı)." if ghost_active else ".")
    if launcher:
        subprocess.Popen([launcher], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True, "Tor Browser Launcher açıldı (ilk açılışta Tor Browser'ı doğrulayıp indirir)."
    return False, "Tor Browser kurulu değil. Aşağıdaki Bileşenler kartından tek tıkla kurabilirsin."
