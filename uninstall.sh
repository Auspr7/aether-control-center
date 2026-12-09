#!/usr/bin/env bash
set -euo pipefail

APP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/aether"
BIN_DIR="$HOME/.local/bin"
DESKTOP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"

echo "==> Aether kaldırılıyor..."
rm -rf "$APP_DIR"
rm -f "$BIN_DIR/aether" "$BIN_DIR/aether-hud" "$BIN_DIR/aether-crosshair"
rm -f "$DESKTOP_DIR/aether.desktop" "$DESKTOP_DIR/aether-hud.desktop"

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$DESKTOP_DIR" >/dev/null 2>&1 || true
fi

echo "==> Aether dosyaları kaldırıldı. (Ayarların korundu: ~/.config/aether)"
