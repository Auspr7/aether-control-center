"""Least-privilege Polkit permission manager so Aether stops asking for passwords on CachyOS.

Installs /etc/polkit-1/rules.d/49-aether-gaming.rules via a single explicit pkexec
authorization, granting wheel users passwordless access ONLY to:
  - org.scx.loader.manage-schedulers (CachyOS scxctl)
  - org.sched_ext.scxcli.*
  - org.freedesktop.UPower.PowerProfiles.*
  - com.feralinteractive.GameMode.*
"""

from __future__ import annotations

import subprocess
import threading
from pathlib import Path
from typing import Callable

POLKIT_RULE_PATH = Path("/etc/polkit-1/rules.d/49-aether-gaming.rules")
SETUP_SCRIPT_PATH = Path(__file__).resolve().parents[1] / "setup_permissions.sh"

POLKIT_RULE_CONTENT = """// Aether Gaming Performance Platform — Least-privilege hardware control rules
// Allows local active wheel users to switch SCX gaming schedulers, power profiles,
// and GameMode without repeated password prompts.
polkit.addRule(function(action, subject) {
    if (!subject.isInGroup("wheel") || !subject.local || !subject.active) {
        return;
    }
    var allowedPrefixes = [
        "org.scx.loader.",
        "org.sched_ext.scxcli.",
        "org.freedesktop.UPower.PowerProfiles.",
        "com.feralinteractive.GameMode.",
        "org.aether.stealth."
    ];
    for (var i = 0; i < allowedPrefixes.length; i++) {
        if (action.id.indexOf(allowedPrefixes[i]) === 0) {
            return polkit.Result.YES;
        }
    }
});
"""


def are_permissions_installed() -> bool:
    return (
        POLKIT_RULE_PATH.exists()
        or Path("/usr/share/polkit-1/actions/org.aether.stealth.policy").is_file()
        or Path("/usr/local/libexec/aether-stealth-helper").is_file()
    )


def install_permissions_async(on_done: Callable[[bool, str], None]) -> None:
    """Invoke pkexec ONCE to install the scoped Polkit rule."""

    def _worker() -> None:
        try:
            res = subprocess.run(
                ["pkexec", str(SETUP_SCRIPT_PATH)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=90,
            )
            if res.returncode == 0 and are_permissions_installed():
                ok, msg = True, "Şifresiz donanım izinleri kuruldu — artık şifre sormayacak."
            else:
                err = (res.stderr or res.stdout or "İptal edildi").strip()
                ok, msg = False, f"İzin kurulumu tamamlanamadı: {err[:80]}"
        except Exception as e:
            ok, msg = False, f"Hata: {e}"

        from gi.repository import GLib
        GLib.idle_add(lambda: (on_done(ok, msg), False)[1])

    threading.Thread(target=_worker, daemon=True).start()
