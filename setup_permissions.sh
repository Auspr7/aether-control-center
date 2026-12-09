#!/usr/bin/env bash
# Aether — Tek Seferlik Polkit İzin Kurulumu (SCX, PowerProfiles, GameMode)
set -euo pipefail

if [[ "${EUID}" -ne 0 ]]; then
    echo "Bu betik root yetkisiyle (pkexec veya sudo) çalıştırılmalıdır." >&2
    exit 1
fi

RULE_FILE="/etc/polkit-1/rules.d/49-aether-gaming.rules"
mkdir -p /etc/polkit-1/rules.d

cat > "$RULE_FILE" <<'EOF'
// Aether Gaming Performance Platform — Least-privilege hardware control rules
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
        "com.feralinteractive.GameMode."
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
echo "Aether Polkit kuralları başarıyla kuruldu: $RULE_FILE"
