#!/usr/bin/env bash
set -euo pipefail

SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/aether"
BIN_DIR="$HOME/.local/bin"
DESKTOP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"

echo "==> Aether Linux Kontrol Merkezi kuruluyor..."
mkdir -p "$APP_DIR" "$BIN_DIR" "$DESKTOP_DIR"

# Copy codebase cleanly (skip git/dist/caches)
rm -rf "$APP_DIR/aether"
cp -a "$SRC_DIR/aether" "$APP_DIR/"
cp -a "$SRC_DIR/aether.py" "$SRC_DIR/aether_stealth_helper.py" "$SRC_DIR/launch.sh" "$SRC_DIR/setup_permissions.sh" "$APP_DIR/"
chmod +x "$APP_DIR/aether.py" "$APP_DIR/aether_stealth_helper.py" "$APP_DIR/launch.sh" "$APP_DIR/setup_permissions.sh"

# Wrapper scripts in ~/.local/bin
cat > "$BIN_DIR/aether" <<EOF
#!/usr/bin/env bash
exec "$APP_DIR/launch.sh" "\$@"
EOF

cat > "$BIN_DIR/aether-hud" <<EOF
#!/usr/bin/env bash
exec "$APP_DIR/launch.sh" --hud "\$@"
EOF

cat > "$BIN_DIR/aether-crosshair" <<EOF
#!/usr/bin/env bash
exec "$APP_DIR/launch.sh" --crosshair "\$@"
EOF

chmod +x "$BIN_DIR/aether" "$BIN_DIR/aether-hud" "$BIN_DIR/aether-crosshair"

# Desktop launchers
cat > "$DESKTOP_DIR/aether.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Aether Kontrol Merkezi
GenericName=Oyun & Performans Kontrol Merkezi
Comment=Evrensel Linux oyun performansı, GameVisual, Enchant ve telemetri merkezi
Exec=$BIN_DIR/aether
Icon=preferences-system-performance
Terminal=false
Categories=System;Settings;Game;
StartupNotify=true
EOF

cat > "$DESKTOP_DIR/aether-hud.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Aether HUD
Comment=Wayland Oyun İçi Hızlı Kontrol Katmanı (Alt+Z)
Exec=$BIN_DIR/aether-hud
Icon=applications-games
Terminal=false
NoDisplay=true
Categories=Game;Utility;
X-KDE-Shortcuts=Alt+Z
EOF

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$DESKTOP_DIR" >/dev/null 2>&1 || true
fi

if [[ "${XDG_CURRENT_DESKTOP:-}" == *KDE* ]] && command -v kwriteconfig6 >/dev/null 2>&1; then
    python3 -c "import sys; sys.path.insert(0, '$APP_DIR'); from aether.desktop import install_kde_hud_shortcut; print(install_kde_hud_shortcut('Alt+Z')[1])" || true
fi

echo "==> Kurulum tamamlandı!"
echo "    Uygulama konumu : $APP_DIR"
echo "    Çalıştır        : aether   (veya Uygulama Menüsünden 'Aether Kontrol Merkezi')"
echo "    HUD Kısayolu    : Alt+Z (KDE) / Super+G (Hyprland)"
echo ""
echo "İpucu: İlk açılışta Aether donanımını otomatik tarayacak ve eksik yardımcı paketler"
echo "varsa şeffaf kurulum penceresinden tek tıkla kurmanı önerecektir."
