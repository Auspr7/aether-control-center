#!/usr/bin/env bash
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ "${1:-}" == "--hud" || "${1:-}" == "--crosshair" ]]; then
    for _lib in \
        /usr/lib/libgtk4-layer-shell.so \
        /usr/lib64/libgtk4-layer-shell.so \
        /usr/lib/x86_64-linux-gnu/libgtk4-layer-shell.so; do
        if [[ -f "$_lib" ]]; then
            export LD_PRELOAD="${_lib}${LD_PRELOAD:+:$LD_PRELOAD}"
            break
        fi
    done
fi

exec python3 "$DIR/aether.py" "$@"
