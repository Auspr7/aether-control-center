#!/usr/bin/env python3
"""Aether Stealth Helper — Atomic, non-destructive root network & anonymity controller.

Designed for CachyOS / Arch Linux (and universal systemd + nftables Linux systems):
  - NEVER flushes global firewall rules (all rules live in dedicated tables:
    `inet aether_stealth` and `inet aether_passive_shield`).
  - NEVER modifies /etc/resolv.conf or /etc/tor/torrc on disk; all runtime
    state lives under /run/aether-stealth/ and /run/systemd/resolved.conf.d/
    (tmpfs), guaranteeing a 100% clean Daily Mode boot even after power loss.
  - Safely pauses & restores zapret.service and tailscaled.service if active.
  - Sanitizes WireGuard profiles to reject arbitrary PreUp/PostUp shell hooks.
"""

from __future__ import annotations

import argparse
import grp
import json
import os
import pwd
import random
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

RUN_DIR = Path("/run/aether-stealth")
TOR_RUN_DIR = RUN_DIR / "tor"
PT_RUN_DIR = RUN_DIR / "pt"
STATE_FILE = RUN_DIR / "state.json"
STATUS_FILE = RUN_DIR / "status.json"
TOR_DATA_DIR = Path("/var/lib/aether-stealth/tor-data")
TOR_RC_FILE = RUN_DIR / "torrc"
TOR_PID_FILE = TOR_RUN_DIR / "tor.pid"
TOR_LOG_FILE = TOR_RUN_DIR / "tor.log"
TOR_COOKIE_FILE = TOR_RUN_DIR / "control_auth_cookie"
WG_IFACE = "aether-wg0"
WG_CONF_FILE = RUN_DIR / f"{WG_IFACE}.conf"
RESOLVED_DROPIN_DIR = Path("/run/systemd/resolved.conf.d")
RESOLVED_TOR_DROPIN = RESOLVED_DROPIN_DIR / "99-aether-tor.conf"
RESOLVED_WG_DROPIN = RESOLVED_DROPIN_DIR / "99-aether-wg.conf"
NFT_TABLE_STEALTH = "aether_stealth"
NFT_TABLE_PASSIVE = "aether_passive_shield"

TOR_TRANS_PORT = 9040
TOR_SOCKS_PORT = 9050
TOR_CONTROL_PORT = 9051
TOR_DNS_PORT = 9053

# Built-in official Tor Project Snowflake bridge lines (public, from Tor Browser)
SNOWFLAKE_BRIDGES = [
    "Bridge snowflake 192.0.2.3:80 2B280B23E1107BB62ABFC40DDCC8824814F80A72 "
    "fingerprint=2B280B23E1107BB62ABFC40DDCC8824814F80A72 "
    "url=https://1098762253.rsc.cdn77.org/ fronts=www.cdn77.com,www.phpmyadmin.net "
    "ice=stun:stun.l.google.com:19302,stun:stun.antisip.com:3478,stun:stun.bluesip.net:3478,"
    "stun:stun.dus.net:3478,stun:stun.epygi.com:3478,stun:stun.sonetel.com:3478,"
    "stun:stun.uls.co.za:3478,stun:stun.voipgate.com:3478,stun:stun.voys.nl:3478 "
    "utls-imitate=hellorandomizedalpn",
    "Bridge snowflake 192.0.2.4:80 8838024498816A039FCBBAB14E6F40A0843051FA "
    "fingerprint=8838024498816A039FCBBAB14E6F40A0843051FA "
    "url=https://1098762253.rsc.cdn77.org/ fronts=www.cdn77.com,www.phpmyadmin.net "
    "ice=stun:stun.l.google.com:19302,stun:stun.antisip.com:3478,stun:stun.bluesip.net:3478,"
    "stun:stun.dus.net:3478,stun:stun.epygi.com:3478,stun:stun.sonetel.net:3478,"
    "stun:stun.uls.co.za:3478,stun:stun.voipgate.com:3478,stun:stun.voys.nl:3478 "
    "utls-imitate=hellorandomizedalpn",
]

ALLOWED_WG_INTERFACE_KEYS = {
    "privatekey",
    "address",
    "dns",
    "mtu",
    "listenport",
    "fwmark",
}
ALLOWED_WG_PEER_KEYS = {
    "publickey",
    "presharedkey",
    "allowedips",
    "endpoint",
    "persistentkeepalive",
}


def _run(
    cmd: list[str],
    *,
    input_text: str | None = None,
    timeout: int = 25,
    check: bool = False,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        input=input_text,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=timeout,
        check=check,
    )


def _require_root() -> None:
    if os.geteuid() != 0:
        print(json.dumps({"ok": False, "error": "Root yetkisi gerekiyor (pkexec)."}))
        sys.exit(1)


def _ensure_run_dir() -> None:
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(RUN_DIR, 0o755)


def _load_state() -> dict[str, Any]:
    if not STATE_FILE.exists():
        return {}
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_state(state: dict[str, Any]) -> None:
    _ensure_run_dir()
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(STATE_FILE)


def _write_status(status: dict[str, Any]) -> None:
    _ensure_run_dir()
    tmp = STATUS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(status, indent=2, ensure_ascii=False), encoding="utf-8")
    os.chmod(tmp, 0o644)
    tmp.replace(STATUS_FILE)


def _sysctl_get(key: str) -> str:
    res = _run(["sysctl", "-n", key])
    return res.stdout.strip() if res.returncode == 0 else "0"


def _sysctl_set(key: str, value: str) -> None:
    _run(["sysctl", "-w", f"{key}={value}"])


def _service_is_active(name: str) -> bool:
    res = _run(["systemctl", "is-active", name])
    return res.returncode == 0 and res.stdout.strip() == "active"


def _service_is_enabled(name: str) -> bool:
    res = _run(["systemctl", "is-enabled", name])
    return res.returncode == 0 and res.stdout.strip() in ("enabled", "static")


def _service_stop(name: str) -> None:
    _run(["systemctl", "stop", name], timeout=20)


def _service_start(name: str) -> None:
    _run(["systemctl", "start", name], timeout=20)


def _nft_table_exists(table_name: str) -> bool:
    res = _run(["nft", "list", "table", "inet", table_name])
    return res.returncode == 0


def _nft_delete_table(table_name: str) -> None:
    if _nft_table_exists(table_name):
        _run(["nft", "delete", "table", "inet", table_name])


def _nft_apply(ruleset: str) -> tuple[bool, str]:
    res = _run(["nft", "-f", "-"], input_text=ruleset)
    if res.returncode != 0:
        return False, (res.stderr or res.stdout or "nftables kuralı uygulanamadı").strip()
    return True, "ok"


def _get_default_iface() -> str:
    res = _run(["ip", "-4", "route", "show", "default"])
    if res.returncode == 0:
        for line in res.stdout.splitlines():
            m = re.search(r"\bdev\s+([a-zA-Z0-9_.-]+)", line)
            if m and m.group(1) != WG_IFACE:
                return m.group(1)
    # Fallback to first UP non-lo non-wg non-tailscale iface
    res2 = _run(["ip", "-br", "link", "show", "up"])
    if res2.returncode == 0:
        for line in res2.stdout.splitlines():
            parts = line.split()
            if parts:
                iface = parts[0].split("@")[0]
                if iface not in ("lo", WG_IFACE) and not iface.startswith(("tailscale", "virbr", "docker", "br-")):
                    return iface
    return ""


def _get_iface_mac(iface: str) -> str:
    if not iface:
        return ""
    p = Path(f"/sys/class/net/{iface}/address")
    if p.exists():
        return p.read_text(encoding="utf-8").strip().upper()
    return ""


def _get_nm_connection_uuid(iface: str) -> tuple[str, str]:
    """Return (uuid, type) for active NetworkManager connection on iface."""
    if not iface or not shutil.which("nmcli"):
        return "", ""
    res = _run(["nmcli", "-t", "-f", "UUID,TYPE,DEVICE", "con", "show", "--active"])
    if res.returncode != 0:
        return "", ""
    for line in res.stdout.splitlines():
        parts = line.split(":")
        if len(parts) >= 3 and parts[2] == iface:
            return parts[0], parts[1]
    return "", ""


def _randomize_mac(iface: str, state: dict[str, Any]) -> tuple[bool, str]:
    if not iface or not re.fullmatch(r"[a-zA-Z0-9_.-]+", iface):
        return False, "Geçerli ağ arayüzü bulunamadı."
    if state.get("mac_randomized"):
        return True, "MAC zaten rastgeleleştirilmiş."

    orig_mac = _get_iface_mac(iface)
    uuid, conn_type = _get_nm_connection_uuid(iface)
    if uuid and conn_type in ("802-11-wireless", "802-3-ethernet"):
        prop = f"{conn_type}.cloned-mac-address"
        prev_res = _run(["nmcli", "-g", prop, "con", "show", uuid])
        prev_val = prev_res.stdout.strip() if prev_res.returncode == 0 else ""
        mod = _run(["nmcli", "con", "mod", uuid, prop, "random"])
        if mod.returncode == 0:
            up = _run(["nmcli", "con", "up", uuid], timeout=25)
            if up.returncode == 0:
                state["mac_randomized"] = True
                state["mac_method"] = "nmcli"
                state["mac_iface"] = iface
                state["mac_nm_uuid"] = uuid
                state["mac_nm_prop"] = prop
                state["mac_nm_prev"] = prev_val
                state["mac_original"] = orig_mac
                return True, f"MAC rastgeleleştirildi ({_get_iface_mac(iface)})"
            # Rollback NM setting on reconnect failure
            _run(["nmcli", "con", "mod", uuid, prop, prev_val or "permanent"])
            _run(["nmcli", "con", "up", uuid], timeout=20)
            return False, "Wi-Fi/Ağ yeniden bağlanamadı; orijinal MAC korundu."

    # Fallback: direct ip link (locally administered unicast MAC)
    rand_octets = [
        (random.randint(0, 255) & 0xFE) | 0x02,
        *[random.randint(0, 255) for _ in range(5)],
    ]
    new_mac = ":".join(f"{b:02x}" for b in rand_octets)
    _run(["ip", "link", "set", "dev", iface, "down"])
    r = _run(["ip", "link", "set", "dev", iface, "address", new_mac])
    _run(["ip", "link", "set", "dev", iface, "up"])
    if r.returncode == 0:
        state["mac_randomized"] = True
        state["mac_method"] = "iplink"
        state["mac_iface"] = iface
        state["mac_original"] = orig_mac
        return True, f"MAC rastgeleleştirildi ({new_mac.upper()})"
    return False, "MAC değiştirilemedi."


def _restore_mac(state: dict[str, Any]) -> None:
    if not state.get("mac_randomized"):
        return
    method = state.get("mac_method", "")
    iface = state.get("mac_iface", "")
    if method == "nmcli":
        uuid = state.get("mac_nm_uuid", "")
        prop = state.get("mac_nm_prop", "")
        prev = state.get("mac_nm_prev", "")
        if uuid and prop:
            _run(["nmcli", "con", "mod", uuid, prop, prev if prev else "permanent"])
            _run(["nmcli", "con", "up", uuid], timeout=25)
    elif method == "iplink" and iface:
        orig = state.get("mac_original", "")
        if orig:
            _run(["ip", "link", "set", "dev", iface, "down"])
            _run(["ip", "link", "set", "dev", iface, "address", orig.lower()])
            _run(["ip", "link", "set", "dev", iface, "up"])
    for k in ("mac_randomized", "mac_method", "mac_iface", "mac_nm_uuid", "mac_nm_prop", "mac_nm_prev"):
        state.pop(k, None)


def _reload_resolved() -> None:
    if _service_is_active("systemd-resolved"):
        _run(["systemctl", "restart", "systemd-resolved"], timeout=15)
        time.sleep(0.35)
        if shutil.which("resolvectl"):
            _run(["resolvectl", "flush-caches"])


def _clear_resolved_dropins() -> None:
    changed = False
    for p in (RESOLVED_TOR_DROPIN, RESOLVED_WG_DROPIN):
        if p.exists():
            try:
                p.unlink()
                changed = True
            except Exception:
                pass
    if changed:
        _reload_resolved()


def _write_resolved_dropin(path: Path, dns_servers: list[str], iface: str = "") -> None:
    RESOLVED_DROPIN_DIR.mkdir(parents=True, exist_ok=True)
    dns_line = " ".join(dns_servers)
    # Empty `DNS=` line first is REQUIRED by systemd-resolved drop-ins to clear
    # existing Global DNS servers (e.g. 1.1.1.1 / 9.9.9.9) instead of appending!
    content = (
        "# Managed dynamically by Aether Stealth Helper (tmpfs — auto-cleared on reboot)\n"
        "[Resolve]\n"
        "DNS=\n"
        f"DNS={dns_line}\n"
        "FallbackDNS=\n"
        "Domains=~.\n"
        "DNSOverTLS=no\n"
        "DNSSEC=no\n"
        "LLMNR=no\n"
        "MulticastDNS=no\n"
    )
    path.write_text(content, encoding="utf-8")
    os.chmod(path, 0o644)
    _reload_resolved()
    # Disable per-link DHCP DNS on physical interface so systemd-resolved never
    # routes DNS queries to router/ISP DHCP DNS while stealth mode is active.
    if iface and shutil.which("resolvectl"):
        _run(["resolvectl", "default-route", iface, "no"])
        _run(["resolvectl", "dns", iface, ""])
        _run(["resolvectl", "flush-caches"])


def _find_tor_user() -> tuple[str, int, int]:
    for uname in ("tor", "debian-tor", "_tor", "nobody"):
        try:
            pw = pwd.getpwnam(uname)
            return uname, pw.pw_uid, pw.pw_gid
        except KeyError:
            continue
    return "root", 0, 0


def _tor_pid() -> int | None:
    if not TOR_PID_FILE.exists():
        return None
    try:
        pid = int(TOR_PID_FILE.read_text(encoding="utf-8").strip())
        os.kill(pid, 0)
        return pid
    except Exception:
        return None


def _stop_aether_tor() -> None:
    pid = _tor_pid()
    if pid is not None:
        try:
            os.kill(pid, signal.SIGTERM)
            for _ in range(30):
                time.sleep(0.1)
                try:
                    os.kill(pid, 0)
                except OSError:
                    break
            else:
                os.kill(pid, signal.SIGKILL)
        except Exception:
            pass
    for p in (TOR_PID_FILE, TOR_COOKIE_FILE, TOR_RC_FILE):
        if p.exists():
            try:
                p.unlink()
            except Exception:
                pass


def _stop_aether_wg() -> None:
    if Path(f"/sys/class/net/{WG_IFACE}").exists():
        if WG_CONF_FILE.exists() and shutil.which("wg-quick"):
            _run(["wg-quick", "down", str(WG_CONF_FILE)], timeout=15)
        if Path(f"/sys/class/net/{WG_IFACE}").exists():
            _run(["ip", "link", "del", "dev", WG_IFACE])
    if WG_CONF_FILE.exists():
        try:
            WG_CONF_FILE.unlink()
        except Exception:
            pass


def _find_pluggable_transport(kind: str, user_home: str = "") -> str:
    """Locate obfs4 (lyrebird/obfs4proxy) or snowflake-client binary."""
    candidates: list[str] = []
    if kind == "obfs4":
        for name in ("lyrebird", "obfs4proxy"):
            found = shutil.which(name)
            if found:
                return found
        candidates.extend([
            "/usr/bin/lyrebird",
            "/usr/bin/obfs4proxy",
        ])
    elif kind == "snowflake":
        for name in ("snowflake-client", "snowflake-pt-client"):
            found = shutil.which(name)
            if found:
                return found
        candidates.extend([
            "/usr/bin/snowflake-client",
            "/usr/bin/snowflake-pt-client",
        ])

    # Also check Tor Browser bundled PluggableTransports in user's home if provided
    homes = [Path(user_home)] if user_home else []
    for h in homes:
        pt_dir = h / ".local/share/torbrowser/tbb/x86_64/tor-browser/Browser/TorBrowser/Tor/PluggableTransports"
        if kind == "obfs4":
            candidates.extend([str(pt_dir / "lyrebird"), str(pt_dir / "obfs4proxy")])
        elif kind == "snowflake":
            candidates.append(str(pt_dir / "snowflake-client"))

    for c in candidates:
        if os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    return ""


def _capture_daily_snapshot(state: dict[str, Any]) -> None:
    """Save original Daily Mode state ONCE when transitioning out of daily."""
    if state.get("snapshot_captured"):
        return
    state["snapshot_captured"] = True
    state["orig_ipv6_all"] = _sysctl_get("net.ipv6.conf.all.disable_ipv6")
    state["orig_ipv6_default"] = _sysctl_get("net.ipv6.conf.default.disable_ipv6")
    state["zapret_was_active"] = _service_is_active("zapret.service")
    state["tailscale_was_active"] = _service_is_active("tailscaled.service")
    state["default_iface"] = _get_default_iface()
    state["orig_mac"] = _get_iface_mac(state["default_iface"])


def _build_status_dict(state: dict[str, Any] | None = None) -> dict[str, Any]:
    st = state if state is not None else _load_state()
    tor_running = _tor_pid() is not None
    wg_up = Path(f"/sys/class/net/{WG_IFACE}").exists()
    killswitch = _nft_table_exists(NFT_TABLE_STEALTH)
    passive = _nft_table_exists(NFT_TABLE_PASSIVE)
    iface = st.get("default_iface") or _get_default_iface()
    mac = _get_iface_mac(iface)

    mode = st.get("mode", "daily")
    if mode == "ghost" and not tor_running:
        mode = "daily"
    elif mode == "shield" and not wg_up:
        mode = "daily"

    bootstrap = 0
    if tor_running and TOR_LOG_FILE.exists():
        try:
            text = TOR_LOG_FILE.read_text(encoding="utf-8", errors="ignore")
            matches = re.findall(r"Bootstrapped\s+(\d+)%", text)
            if matches:
                bootstrap = int(matches[-1])
        except Exception:
            pass

    return {
        "mode": mode,
        "killswitch_active": killswitch,
        "passive_shield_active": passive,
        "tor_running": tor_running,
        "tor_bootstrap": bootstrap,
        "tor_bridge_mode": st.get("tor_bridge_mode", "none") if mode == "ghost" else "none",
        "wg_active": wg_up,
        "wg_profile_name": st.get("wg_profile_name", "") if mode == "shield" else "",
        "wg_endpoint": st.get("wg_endpoint", "") if mode == "shield" else "",
        "zapret_active": _service_is_active("zapret.service"),
        "zapret_paused_by_aether": bool(st.get("zapret_paused", False)),
        "tailscale_active": _service_is_active("tailscaled.service"),
        "tailscale_paused_by_aether": bool(st.get("tailscale_paused", False)),
        "ufw_active": _service_is_active("ufw.service"),
        "ipv6_disabled": _sysctl_get("net.ipv6.conf.all.disable_ipv6") == "1",
        "dns_locked": RESOLVED_TOR_DROPIN.exists() or RESOLVED_WG_DROPIN.exists(),
        "iface": iface,
        "mac": mac,
        "mac_randomized": bool(st.get("mac_randomized", False)),
        "timestamp": int(time.time()),
    }


def cmd_passive(enabled: bool) -> dict[str, Any]:
    _require_root()
    _nft_delete_table(NFT_TABLE_PASSIVE)
    if enabled:
        ruleset = f"""
table inet {NFT_TABLE_PASSIVE} {{
    chain input {{
        type filter hook input priority filter - 5; policy accept;
        iifname "lo" accept
        ct state established,related accept
        ct state invalid drop
        # Allow local LAN / Tailscale / libvirt bridge if needed for local discovery
        iifname "tailscale0" accept
        iifname "virbr0" accept
        # Stealth against port scans & unsolicited pings from outside
        icmp type echo-request drop
        icmpv6 type echo-request drop
        # Drop all unsolicited inbound packets without replying (stealth mode)
        drop
    }}
}}
"""
        ok, err = _nft_apply(ruleset)
        if not ok:
            return {"ok": False, "error": f"Pasif kalkan uygulanamadı: {err}"}
    st = _load_state()
    status = _build_status_dict(st)
    _write_status(status)
    return {
        "ok": True,
        "message": "Pasif giriş kalkanı etkinleştirildi (gelen portlar gizlendi)." if enabled else "Pasif giriş kalkanı kapatıldı.",
        "status": status,
    }


def _teardown_active_stealth_layers(state: dict[str, Any]) -> None:
    """Tear down Ghost/Shield runtime layers without restoring daily snapshot yet."""
    _nft_delete_table(NFT_TABLE_STEALTH)
    _stop_aether_tor()
    _stop_aether_wg()
    _clear_resolved_dropins()
    iface = state.get("default_iface") or _get_default_iface()
    if iface and shutil.which("resolvectl"):
        _run(["resolvectl", "revert", iface])
        _run(["resolvectl", "flush-caches"])


def cmd_daily(emergency: bool = False) -> dict[str, Any]:
    _require_root()
    state = _load_state()

    _teardown_active_stealth_layers(state)
    if emergency:
        _nft_delete_table(NFT_TABLE_PASSIVE)

    # Restore IPv6
    orig_v6_all = state.get("orig_ipv6_all", "0")
    orig_v6_def = state.get("orig_ipv6_default", "0")
    _sysctl_set("net.ipv6.conf.all.disable_ipv6", orig_v6_all if not emergency else "0")
    _sysctl_set("net.ipv6.conf.default.disable_ipv6", orig_v6_def if not emergency else "0")

    # Restore MAC if randomized
    _restore_mac(state)

    # Restore Zapret if paused by Aether (or if emergency and enabled)
    if state.get("zapret_paused") or (emergency and _service_is_enabled("zapret.service")):
        _service_start("zapret.service")

    # Restore Tailscale if paused by Aether (or if emergency and enabled)
    if state.get("tailscale_paused") or (emergency and _service_is_enabled("tailscaled.service")):
        _service_start("tailscaled.service")

    # Clean state
    new_state: dict[str, Any] = {"mode": "daily"}
    _save_state(new_state)
    status = _build_status_dict(new_state)
    _write_status(status)
    msg = (
        "Acil sıfırlama tamamlandı — tüm kurallar temizlendi ve Günlük Moda dönüldü."
        if emergency
        else "Günlük Mod aktif — tam hız ve orijinal ağ ayarların geri yüklendi."
    )
    return {"ok": True, "message": msg, "status": status}


def _parse_and_sanitize_wg_conf(profile_path: Path) -> tuple[bool, str, dict[str, Any]]:
    """Parse WireGuard .conf safely, rejecting PreUp/PostUp/PreDown/PostDown shell hooks."""
    if not profile_path.is_file():
        return False, f"WireGuard profili bulunamadı: {profile_path}", {}
    try:
        raw = profile_path.read_text(encoding="utf-8")
    except Exception as e:
        return False, f"Profil okunamadı: {e}", {}

    section = ""
    interface_lines: list[str] = []
    peer_lines: list[str] = []
    dns_list: list[str] = []
    has_ipv6_addr = False
    endpoint_raw = ""
    stripped_hooks: list[str] = []

    for orig_line in raw.splitlines():
        line = orig_line.strip()
        if not line or line.startswith("#") or line.startswith(";"):
            continue
        low = line.lower()
        if low == "[interface]":
            section = "interface"
            continue
        if low == "[peer]":
            section = "peer"
            continue
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        key_clean = key.strip()
        key_low = key_clean.lower()
        val_clean = val.strip()

        if key_low in ("preup", "postup", "predown", "postdown", "saveconfig"):
            stripped_hooks.append(key_clean)
            continue

        if section == "interface":
            if key_low not in ALLOWED_WG_INTERFACE_KEYS:
                continue
            if key_low == "dns":
                for d in val_clean.split(","):
                    d = d.strip()
                    if d:
                        dns_list.append(d)
                # We manage DNS via systemd-resolved drop-in + kill-switch cleanly
                continue
            if key_low == "address" and ":" in val_clean:
                has_ipv6_addr = True
            interface_lines.append(f"{key_clean} = {val_clean}")
        elif section == "peer":
            if key_low not in ALLOWED_WG_PEER_KEYS:
                continue
            if key_low == "endpoint":
                endpoint_raw = val_clean
            peer_lines.append(f"{key_clean} = {val_clean}")

    # If profile has no IPv6 Address, strip IPv6 CIDRs from AllowedIPs so wg-quick
    # never fails while IPv6 is disabled at sysctl level.
    if not has_ipv6_addr:
        fixed_peer_lines: list[str] = []
        for pl in peer_lines:
            k, v = pl.split("=", 1)
            if k.strip().lower() == "allowedips":
                v4_only = [c.strip() for c in v.split(",") if c.strip() and ":" not in c]
                if v4_only:
                    fixed_peer_lines.append(f"AllowedIPs = {', '.join(v4_only)}")
                    continue
            fixed_peer_lines.append(pl)
        peer_lines = fixed_peer_lines

    if not interface_lines or not peer_lines:
        return False, "Geçersiz WireGuard profili: [Interface] veya [Peer] eksik.", {}
    if not endpoint_raw:
        return False, "WireGuard profilinde Endpoint adresi bulunamadı.", {}

    # Parse endpoint host & port (handles IPv4 host:port and [IPv6]:port)
    m_v6 = re.fullmatch(r"\[([^\]]+)\]:(\d+)", endpoint_raw)
    if m_v6:
        ep_host, ep_port_str = m_v6.group(1), m_v6.group(2)
    elif ":" in endpoint_raw:
        ep_host, ep_port_str = endpoint_raw.rsplit(":", 1)
    else:
        return False, f"Geçersiz Endpoint biçimi: {endpoint_raw}", {}

    try:
        ep_port = int(ep_port_str)
        if not (1 <= ep_port <= 65535):
            raise ValueError()
    except ValueError:
        return False, f"Geçersiz Endpoint portu: {ep_port_str}", {}

    # Resolve endpoint IP BEFORE kill-switch activates
    ep_ips_v4: list[str] = []
    ep_ips_v6: list[str] = []
    try:
        infos = socket.getaddrinfo(ep_host, ep_port, type=socket.SOCK_DGRAM)
        for family, _stype, _proto, _canon, sockaddr in infos:
            ip_str = str(sockaddr[0])
            if family == socket.AF_INET and ip_str not in ep_ips_v4:
                ep_ips_v4.append(ip_str)
            elif family == socket.AF_INET6 and ip_str not in ep_ips_v6:
                ep_ips_v6.append(ip_str)
    except Exception as e:
        return False, f"WireGuard Endpoint çözümlenemedi ({ep_host}): {e}", {}

    if not ep_ips_v4 and not ep_ips_v6:
        return False, f"WireGuard Endpoint IP adresi bulunamadı: {ep_host}", {}

    sanitized_conf = "[Interface]\n" + "\n".join(interface_lines) + "\n\n[Peer]\n" + "\n".join(peer_lines) + "\n"
    return True, "ok", {
        "sanitized_conf": sanitized_conf,
        "dns_list": dns_list,
        "has_ipv6_addr": has_ipv6_addr,
        "endpoint_raw": endpoint_raw,
        "ep_port": ep_port,
        "ep_ips_v4": ep_ips_v4,
        "ep_ips_v6": ep_ips_v6,
        "stripped_hooks": stripped_hooks,
    }


def cmd_shield(
    profile_path_str: str,
    allow_lan: bool = True,
    randomize_mac: bool = False,
    pause_tailscale: bool = True,
) -> dict[str, Any]:
    _require_root()
    if not shutil.which("wg-quick") or not shutil.which("wg"):
        return {"ok": False, "error": "wireguard-tools (wg-quick) kurulu değil."}

    profile_path = Path(profile_path_str).resolve()
    ok_parse, err_parse, parsed = _parse_and_sanitize_wg_conf(profile_path)
    if not ok_parse:
        return {"ok": False, "error": err_parse}

    state = _load_state()
    _capture_daily_snapshot(state)
    _teardown_active_stealth_layers(state)

    try:
        # Pause Zapret (DPI bypass conflicts with WG NFQUEUE and is redundant inside VPN)
        if _service_is_active("zapret.service"):
            _service_stop("zapret.service")
            state["zapret_paused"] = True

        # Optionally pause Tailscale to prevent DNS/routing conflict
        if pause_tailscale and _service_is_active("tailscaled.service"):
            _service_stop("tailscaled.service")
            state["tailscale_paused"] = True

        if randomize_mac:
            _randomize_mac(state.get("default_iface", ""), state)

        # Disable IPv6 if profile doesn't carry IPv6 to guarantee zero IPv6 leak
        if not parsed["has_ipv6_addr"]:
            _sysctl_set("net.ipv6.conf.all.disable_ipv6", "1")
            _sysctl_set("net.ipv6.conf.default.disable_ipv6", "1")

        # Write sanitized WG config to runtime dir
        _ensure_run_dir()
        WG_CONF_FILE.write_text(parsed["sanitized_conf"], encoding="utf-8")
        os.chmod(WG_CONF_FILE, 0o600)

        # Bring up WireGuard tunnel
        up = _run(["wg-quick", "up", str(WG_CONF_FILE)], timeout=25)
        if up.returncode != 0:
            raise RuntimeError(f"wg-quick başlatılamadı: {(up.stderr or up.stdout).strip()[:200]}")

        # Apply DNS lock via systemd-resolved tmpfs drop-in (fallback to Quad9/Cloudflare inside tunnel if WG profile omits DNS)
        dns_servers = [d for d in parsed["dns_list"] if ":" not in d or parsed["has_ipv6_addr"]]
        if not dns_servers:
            dns_servers = ["9.9.9.9", "1.1.1.1"]
        _write_resolved_dropin(RESOLVED_WG_DROPIN, dns_servers, iface=state.get("default_iface", ""))

        # Build strict nftables WireGuard Kill-Switch
        ep_port = parsed["ep_port"]
        ep_rules: list[str] = []
        for ip4 in parsed["ep_ips_v4"]:
            ep_rules.append(f"        ip daddr {ip4} udp dport {ep_port} accept")
        for ip6 in parsed["ep_ips_v6"]:
            ep_rules.append(f"        ip6 daddr {ip6} udp dport {ep_port} accept")
        ep_rules_str = "\n".join(ep_rules)

        lan_rules = ""
        if allow_lan:
            lan_rules = """
        # Allow local LAN subnets (router, printer, local devices)
        ip daddr { 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16 } accept
"""
        ts_rules = ""
        if not pause_tailscale:
            ts_rules = '        oifname "tailscale0" accept\n'

        ipv6_block = "        meta nfproto ipv6 drop\n" if not parsed["has_ipv6_addr"] else ""

        ruleset = f"""
table inet {NFT_TABLE_STEALTH} {{
    chain input_filter {{
        type filter hook input priority filter - 10; policy accept;
        iifname "lo" accept
        ct state established,related accept
        iifname "{WG_IFACE}" ct state established,related accept
        drop
    }}

    chain output_filter {{
        type filter hook output priority filter - 10; policy accept;
        oifname "lo" accept
        oifname "{WG_IFACE}" accept
{ts_rules}
        # Allow encrypted WireGuard tunnel to Endpoint ONLY
{ep_rules_str}
        # Allow DHCP client renewal
        udp sport 68 udp dport 67 accept
{lan_rules}
{ipv6_block}
        # Immediately reset pre-existing direct WAN TCP connections so browsers
        # reconnect through WireGuard instead of leaking or hanging
        meta l4proto tcp reject with tcp reset
        # Strict Kill-Switch: drop all traffic escaping outside WireGuard
        drop
    }}
}}
"""
        ok_nft, err_nft = _nft_apply(ruleset)
        if not ok_nft:
            raise RuntimeError(f"Kill-Switch uygulanamadı: {err_nft}")

        state["mode"] = "shield"
        state["wg_profile_name"] = profile_path.name
        state["wg_endpoint"] = parsed["endpoint_raw"]
        _save_state(state)
        status = _build_status_dict(state)
        _write_status(status)
        return {
            "ok": True,
            "message": f"Kalkan Modu aktif ({profile_path.name}) — WireGuard + Kill-Switch devrede.",
            "status": status,
        }
    except Exception as e:
        # Clean rollback to Daily Mode so user is NEVER stuck without internet!
        cmd_daily(emergency=False)
        return {"ok": False, "error": str(e)}


def cmd_ghost(
    bridge_mode: str = "none",
    bridges_file: str = "",
    allow_lan: bool = False,
    randomize_mac: bool = False,
    user_home: str = "",
) -> dict[str, Any]:
    _require_root()
    if not shutil.which("tor"):
        return {"ok": False, "error": "Tor paketi kurulu değil. Önce 'tor' paketini kurun."}

    state = _load_state()
    _capture_daily_snapshot(state)
    _teardown_active_stealth_layers(state)

    tor_user, tor_uid, tor_gid = _find_tor_user()

    try:
        # Pause Zapret and Tailscale cleanly
        if _service_is_active("zapret.service"):
            _service_stop("zapret.service")
            state["zapret_paused"] = True
        if _service_is_active("tailscaled.service"):
            _service_stop("tailscaled.service")
            state["tailscale_paused"] = True

        if randomize_mac:
            _randomize_mac(state.get("default_iface", ""), state)

        # Disable IPv6 at runtime (zero IPv6 leak)
        _sysctl_set("net.ipv6.conf.all.disable_ipv6", "1")
        _sysctl_set("net.ipv6.conf.default.disable_ipv6", "1")

        # Prepare dedicated Tor runtime & data dirs owned by tor user
        _ensure_run_dir()
        TOR_RUN_DIR.mkdir(parents=True, exist_ok=True)
        os.chown(TOR_RUN_DIR, tor_uid, tor_gid)
        os.chmod(TOR_RUN_DIR, 0o750)

        TOR_DATA_DIR.mkdir(parents=True, exist_ok=True)
        os.chown(TOR_DATA_DIR, tor_uid, tor_gid)
        os.chmod(TOR_DATA_DIR, 0o700)

        if TOR_LOG_FILE.exists():
            TOR_LOG_FILE.unlink()
        TOR_LOG_FILE.touch()
        os.chown(TOR_LOG_FILE, tor_uid, tor_gid)
        os.chmod(TOR_LOG_FILE, 0o644)

        def _stage_pt(src_bin: str) -> str:
            if src_bin.startswith("/usr/") or src_bin.startswith("/bin/"):
                return src_bin
            PT_RUN_DIR.mkdir(parents=True, exist_ok=True)
            os.chmod(PT_RUN_DIR, 0o755)
            dst = PT_RUN_DIR / Path(src_bin).name
            shutil.copy2(src_bin, dst)
            os.chmod(dst, 0o755)
            return str(dst)

        bridge_cfg_lines: list[str] = []
        if bridge_mode == "obfs4":
            pt_bin = _find_pluggable_transport("obfs4", user_home=user_home)
            if not pt_bin:
                raise RuntimeError(
                    "obfs4 köprüsü için 'lyrebird' veya 'obfs4proxy' bulunamadı (AUR: paru -S lyrebird veya Tor Browser kur)."
                )
            pt_bin = _stage_pt(pt_bin)
            custom_lines: list[str] = []
            if bridges_file and Path(bridges_file).is_file():
                for ln in Path(bridges_file).read_text(encoding="utf-8").splitlines():
                    ln = ln.strip()
                    if not ln or ln.startswith("#"):
                        continue
                    if not ln.lower().startswith("bridge "):
                        ln = f"Bridge {ln}"
                    custom_lines.append(ln)
            if not custom_lines:
                raise RuntimeError(
                    "obfs4 modu seçildi ancak köprü satırı girilmedi. bridges.torproject.org adresinden köprü satırı ekleyin."
                )
            bridge_cfg_lines.append("UseBridges 1")
            bridge_cfg_lines.append(f"ClientTransportPlugin obfs4 exec {pt_bin}")
            bridge_cfg_lines.extend(custom_lines)
        elif bridge_mode == "snowflake":
            pt_bin = _find_pluggable_transport("snowflake", user_home=user_home)
            if not pt_bin:
                raise RuntimeError(
                    "Snowflake köprüsü için 'snowflake-client' bulunamadı (AUR: paru -S snowflake-pt-client veya Tor Browser kur)."
                )
            pt_bin = _stage_pt(pt_bin)
            bridge_cfg_lines.append("UseBridges 1")
            bridge_cfg_lines.append(f"ClientTransportPlugin snowflake exec {pt_bin}")
            bridge_cfg_lines.extend(SNOWFLAKE_BRIDGES)

        torrc = (
            "# Managed dynamically by Aether Stealth Helper (tmpfs — auto-cleared on reboot)\n"
            f"User {tor_user}\n"
            f"DataDirectory {TOR_DATA_DIR}\n"
            f"PidFile {TOR_PID_FILE}\n"
            f"Log notice file {TOR_LOG_FILE}\n"
            "VirtualAddrNetworkIPv4 10.192.0.0/10\n"
            "AutomapHostsOnResolve 1\n"
            f"TransPort 127.0.0.1:{TOR_TRANS_PORT}\n"
            f"DNSPort 127.0.0.1:{TOR_DNS_PORT}\n"
            f"SocksPort 127.0.0.1:{TOR_SOCKS_PORT} IsolateClientAddr IsolateSOCKSAuth IsolateClientProtocol IsolateDestPort IsolateDestAddr\n"
            f"ControlPort 127.0.0.1:{TOR_CONTROL_PORT}\n"
            "CookieAuthentication 1\n"
            f"CookieAuthFile {TOR_COOKIE_FILE}\n"
            "CookieAuthFileGroupReadable 1\n"
            "AvoidDiskWrites 1\n"
            "RunAsDaemon 1\n"
            + ("\n".join(bridge_cfg_lines) + "\n" if bridge_cfg_lines else "")
        )
        TOR_RC_FILE.write_text(torrc, encoding="utf-8")
        os.chmod(TOR_RC_FILE, 0o644)

        # Start dedicated Tor daemon
        tor_res = _run(["tor", "-f", str(TOR_RC_FILE)], timeout=20)
        if tor_res.returncode != 0:
            raise RuntimeError(f"Tor başlatılamadı: {(tor_res.stderr or tor_res.stdout).strip()[:220]}")

        # Wait for Tor bootstrap 100% BEFORE engaging full system lock (so failure never locks out internet!)
        deadline = time.monotonic() + (55 if bridge_mode != "none" else 35)
        bootstrapped = False
        last_pct = 0
        while time.monotonic() < deadline:
            if _tor_pid() is None:
                log_tail = TOR_LOG_FILE.read_text(encoding="utf-8", errors="ignore")[-300:] if TOR_LOG_FILE.exists() else ""
                raise RuntimeError(f"Tor süreci erken kapandı: {log_tail.strip()}")
            if TOR_LOG_FILE.exists():
                txt = TOR_LOG_FILE.read_text(encoding="utf-8", errors="ignore")
                matches = re.findall(r"Bootstrapped\s+(\d+)%", txt)
                if matches:
                    last_pct = int(matches[-1])
                    if last_pct >= 100:
                        bootstrapped = True
                        break
            time.sleep(0.4)

        if not bootstrapped:
            hint = " ISS Tor'u yavaşlatıyor olabilir; Köprü (Snowflake / obfs4) deneyin." if bridge_mode == "none" else ""
            raise RuntimeError(f"Tor ağına bağlanılamadı (son durum: %{last_pct}).{hint}")

        # Apply systemd-resolved drop-in pointing strictly to Tor DNSPort (tmpfs only!)
        _write_resolved_dropin(RESOLVED_TOR_DROPIN, [f"127.0.0.1:{TOR_DNS_PORT}"], iface=state.get("default_iface", ""))

        lan_nat_rule = ""
        lan_out_rule = ""
        if allow_lan:
            lan_nat_rule = "        ip daddr { 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16 } return\n"
            lan_out_rule = "        ip daddr { 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16 } accept\n"

        # Apply strict nftables Transparent Tor Proxy + Kernel Kill-Switch
        # NOTE: In NF_INET_LOCAL_OUT, output_filter runs AFTER output_nat rewrites
        # ip daddr -> 127.0.0.1:9040/9053, BEFORE rerouting updates oifname to "lo"!
        # Therefore output_filter MUST explicitly accept redirected 127.0.0.1:{9040,9053}
        # and MUST NOT blanket-accept `ct state established` (which would let pre-existing
        # browser TCP/QUIC connections keep leaking the real ISP IP!).
        ruleset = f"""
table inet {NFT_TABLE_STEALTH} {{
    chain output_nat {{
        type nat hook output priority dstnat; policy accept;
        # Never redirect Tor daemon's own traffic
        meta skuid {tor_uid} return
        # Force ALL IPv4 DNS (UDP & TCP port 53, including 127.0.0.53) into Tor DNSPort
        meta nfproto ipv4 meta l4proto {{ tcp, udp }} th dport 53 redirect to :{TOR_DNS_PORT}
        # Allow local loopback (127.0.0.1:9050 SOCKS, 9051 Control, local apps)
        ip daddr 127.0.0.0/8 return
        # Always redirect Tor .onion virtual address space (10.192.0.0/10) before LAN bypass
        meta nfproto ipv4 meta l4proto tcp ip daddr 10.192.0.0/10 redirect to :{TOR_TRANS_PORT}
{lan_nat_rule}
        # Redirect ALL remaining IPv4 TCP traffic transparently through Tor TransPort
        meta nfproto ipv4 meta l4proto tcp redirect to :{TOR_TRANS_PORT}
    }}

    chain input_filter {{
        type filter hook input priority filter - 10; policy accept;
        iifname "lo" accept
        ct state established,related accept
        drop
    }}

    chain output_filter {{
        type filter hook output priority filter - 10; policy accept;
        # Allow Tor daemon itself to reach guards/bridges
        meta skuid {tor_uid} accept
        # Allow local loopback traffic (SOCKS 9050, Control 9051, systemd-resolved stub)
        oifname "lo" accept
        # CRITICAL: Allow NAT-redirected packets destined for Tor TransPort & DNSPort
        # (their oifname is still physical WAN until post-LOCAL_OUT rerouting!)
        ip daddr 127.0.0.1 tcp dport {TOR_TRANS_PORT} accept
        ip daddr 127.0.0.1 meta l4proto {{ tcp, udp }} th dport {TOR_DNS_PORT} accept
        # Block ALL IPv6 (zero leak)
        meta nfproto ipv6 drop
        # Allow DHCP client renewal on local link
        udp sport 68 udp dport 67 accept
{lan_out_rule}
        # Kill pre-existing non-Tor TCP connections immediately (prevents real IP leak
        # on already-open browser tabs and forces instant reconnect through Tor!)
        meta l4proto tcp reject with tcp reset
        # Block ALL non-Tor UDP (kills WebRTC STUN/TURN, QUIC/HTTP3, raw DNS leaks!)
        meta l4proto udp drop
        # Strict Kill-Switch: drop anything attempting to bypass Tor
        drop
    }}
}}
"""
        ok_nft, err_nft = _nft_apply(ruleset)
        if not ok_nft:
            raise RuntimeError(f"Tor Kill-Switch uygulanamadı: {err_nft}")

        state["mode"] = "ghost"
        state["tor_bridge_mode"] = bridge_mode
        _save_state(state)
        status = _build_status_dict(state)
        _write_status(status)
        return {
            "ok": True,
            "message": "Hayalet Mod aktif — tüm trafik Tor + Kill-Switch koruması altında.",
            "status": status,
        }
    except Exception as e:
        # Atomic rollback to Daily Mode on any error
        cmd_daily(emergency=False)
        return {"ok": False, "error": str(e)}


def cmd_newnym() -> dict[str, Any]:
    _require_root()
    if _tor_pid() is None or not TOR_COOKIE_FILE.exists():
        return {"ok": False, "error": "Hayalet Mod (Tor) şu an aktif değil."}
    try:
        cookie_hex = TOR_COOKIE_FILE.read_bytes().hex()
        with socket.create_connection(("127.0.0.1", TOR_CONTROL_PORT), timeout=5) as s:
            f = s.makefile("rwb", buffering=0)
            f.write(f"AUTHENTICATE {cookie_hex}\r\n".encode("ascii"))
            resp1 = f.readline().decode("ascii", errors="ignore").strip()
            if not resp1.startswith("250"):
                return {"ok": False, "error": f"Tor kimlik doğrulaması başarısız: {resp1}"}
            f.write(b"SIGNAL NEWNYM\r\n")
            resp2 = f.readline().decode("ascii", errors="ignore").strip()
            f.write(b"QUIT\r\n")
            if not resp2.startswith("250"):
                return {"ok": False, "error": f"Yeni kimlik alınamadı: {resp2}"}
        return {"ok": True, "message": "Yeni Tor devresi (Yeni IP / Kimlik) oluşturuldu."}
    except Exception as e:
        return {"ok": False, "error": f"Tor kontrol hatası: {e}"}


def cmd_status() -> dict[str, Any]:
    state = _load_state()
    status = _build_status_dict(state)
    if os.geteuid() == 0:
        _write_status(status)
    return {"ok": True, "status": status}


def main() -> int:
    parser = argparse.ArgumentParser(description="Aether Stealth Privileged Helper")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("status")
    sub.add_parser("daily")
    sub.add_parser("emergency-reset")
    sub.add_parser("newnym")

    p_pass = sub.add_parser("passive")
    p_pass.add_argument("state", choices=("on", "off"))

    p_sh = sub.add_parser("shield")
    p_sh.add_argument("--profile", required=True)
    p_sh.add_argument("--allow-lan", choices=("0", "1"), default="1")
    p_sh.add_argument("--randomize-mac", choices=("0", "1"), default="0")
    p_sh.add_argument("--pause-tailscale", choices=("0", "1"), default="1")

    p_gh = sub.add_parser("ghost")
    p_gh.add_argument("--bridge", choices=("none", "obfs4", "snowflake"), default="none")
    p_gh.add_argument("--bridges-file", default="")
    p_gh.add_argument("--allow-lan", choices=("0", "1"), default="0")
    p_gh.add_argument("--randomize-mac", choices=("0", "1"), default="0")
    p_gh.add_argument("--user-home", default="")

    args = parser.parse_args()

    if args.cmd == "status":
        res = cmd_status()
    elif args.cmd == "daily":
        res = cmd_daily(emergency=False)
    elif args.cmd == "emergency-reset":
        res = cmd_daily(emergency=True)
    elif args.cmd == "newnym":
        res = cmd_newnym()
    elif args.cmd == "passive":
        res = cmd_passive(args.state == "on")
    elif args.cmd == "shield":
        res = cmd_shield(
            profile_path_str=args.profile,
            allow_lan=args.allow_lan == "1",
            randomize_mac=args.randomize_mac == "1",
            pause_tailscale=args.pause_tailscale == "1",
        )
    elif args.cmd == "ghost":
        res = cmd_ghost(
            bridge_mode=args.bridge,
            bridges_file=args.bridges_file,
            allow_lan=args.allow_lan == "1",
            randomize_mac=args.randomize_mac == "1",
            user_home=args.user_home,
        )
    else:
        res = {"ok": False, "error": "Bilinmeyen komut"}

    print(json.dumps(res, ensure_ascii=False))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
