#!/usr/bin/env bash
# Aether — Tek Seferlik Polkit İzin Kurulumu (SCX, PowerProfiles, GameMode, Stealth Helper)
set -euo pipefail

if [[ "${EUID}" -ne 0 ]]; then
    echo "Bu betik root yetkisiyle (pkexec veya sudo) çalıştırılmalıdır." >&2
    exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HELPER_SRC="$SCRIPT_DIR/aether_stealth_helper.py"
HELPER_DST="/usr/local/libexec/aether-stealth-helper"
POLICY_FILE="/usr/share/polkit-1/actions/org.aether.stealth.policy"
RULE_FILE="/etc/polkit-1/rules.d/49-aether-gaming.rules"

mkdir -p /etc/polkit-1/rules.d /usr/local/libexec /usr/share/polkit-1/actions

# Install root-owned tamper-proof Stealth Helper if present
if [[ -f "$HELPER_SRC" ]]; then
    install -o root -g root -m 755 "$HELPER_SRC" "$HELPER_DST"
    cat > "$POLICY_FILE" <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE policyconfig PUBLIC
 "-//freedesktop//DTD PolicyKit Policy Configuration 1.0//EN"
 "http://www.freedesktop.org/standards/PolicyKit/1/policyconfig.dtd">
<policyconfig>
  <action id="org.aether.stealth.helper">
    <description>Aether Gizlilik ve Anonimlik Modu Geçişi</description>
    <message>Aether ağ gizlilik modunu değiştirmek için yönetici yetkisi gerekiyor.</message>
    <defaults>
      <allow_any>auth_admin</allow_any>
      <allow_inactive>auth_admin</allow_inactive>
      <allow_active>auth_admin_keep</allow_active>
    </defaults>
    <annotate key="org.freedesktop.policykit.exec.path">/usr/local/libexec/aether-stealth-helper</annotate>
  </action>
</policyconfig>
EOF
    chmod 644 "$POLICY_FILE"
fi

cat > "$RULE_FILE" <<'EOF'
// Aether Platform — Least-privilege hardware & stealth control rules
// Allows local active wheel users to switch SCX gaming schedulers, power profiles,
// GameMode, and the root-owned Aether Stealth Helper without repeated password prompts.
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
EOF

chmod 644 "$RULE_FILE"
systemctl reload polkit 2>/dev/null || true
echo "Aether Polkit kuralları ve Stealth Helper başarıyla kuruldu: $RULE_FILE"
