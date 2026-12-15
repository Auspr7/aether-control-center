#!/usr/bin/env python3
"""Aether for Windows 10/11 — Single-Instance Entrypoint.

Usage:
  python aether_win.py              Launch main GUI (or raise existing instance)
  python aether_win.py --hud        Toggle in-game HUD on running instance (or standalone)
  python aether_win.py --crosshair  Toggle crosshair overlay on running instance
  python aether_win.py --quit       Cleanly quit any running background Aether instance
"""

from __future__ import annotations

import sys

from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from aether_win import APP_NAME

SERVER_NAME = "AetherControlCenterWindowsIPC"


def _send_ipc(cmd: str) -> bool:
    sock = QLocalSocket()
    sock.connectToServer(SERVER_NAME)
    if sock.waitForConnected(400):
        sock.write(cmd.encode("utf-8"))
        sock.flush()
        sock.waitForBytesWritten(400)
        sock.disconnectFromServer()
        return True
    return False


def main() -> int:
    arg = sys.argv[1] if len(sys.argv) > 1 else "show"
    if arg == "--quit":
        ok = _send_ipc("quit")
        print("Aether arka plan süreci kapatıldı." if ok else "Çalışan Aether bulunamadı.")
        return 0

    cmd_map = {"--hud": "hud", "--crosshair": "crosshair"}
    ipc_cmd = cmd_map.get(arg, "show")
    if _send_ipc(ipc_cmd):
        return 0

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)

    from aether_win.ui.window import AetherMainWindow

    win = AetherMainWindow()

    server = QLocalServer()
    QLocalServer.removeServer(SERVER_NAME)
    server.listen(SERVER_NAME)

    def _on_ipc_conn() -> None:
        conn = server.nextPendingConnection()
        if conn and conn.waitForReadyRead(300):
            msg = bytes(conn.readAll()).decode("utf-8", errors="ignore").strip()
            if msg == "show":
                win.show_and_raise()
            elif msg == "hud":
                win.toggle_hud()
            elif msg == "crosshair":
                win.toggle_crosshair()
            elif msg == "quit":
                win.force_quit()
        if conn:
            conn.close()

    server.newConnection.connect(_on_ipc_conn)

    if arg == "--hud":
        win.toggle_hud()
    elif arg == "--crosshair":
        win.toggle_crosshair()
    else:
        win.show()

    rc = app.exec()
    server.close()
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
