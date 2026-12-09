"""KDE Plasma / Freedesktop Do Not Disturb (Notifications Inhibit) controller."""

from __future__ import annotations

from gi.repository import Gio, GLib


class DndController:
    """Suppresses desktop notifications cleanly during gaming via org.freedesktop.Notifications."""

    def __init__(self) -> None:
        self._cookie: int | None = None

    @property
    def is_active(self) -> bool:
        return self._cookie is not None

    def _get_proxy(self) -> Gio.DBusProxy:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        return Gio.DBusProxy.new_sync(
            bus,
            Gio.DBusProxyFlags.NONE,
            None,
            "org.freedesktop.Notifications",
            "/org/freedesktop/Notifications",
            "org.freedesktop.Notifications",
            None,
        )

    def enable(self, reason: str = "Aether Oyun Modu") -> bool:
        if self._cookie is not None:
            return True
        try:
            proxy = self._get_proxy()
            res = proxy.call_sync(
                "Inhibit",
                GLib.Variant("(ssa{sv})", ("aether", reason, {})),
                Gio.DBusCallFlags.NONE,
                2000,
                None,
            )
            self._cookie = int(res.unpack()[0])
            return True
        except Exception:
            return False

    def disable(self) -> bool:
        if self._cookie is None:
            return True
        cookie = self._cookie
        self._cookie = None
        try:
            proxy = self._get_proxy()
            proxy.call_sync(
                "UnInhibit",
                GLib.Variant("(u)", (cookie,)),
                Gio.DBusCallFlags.NONE,
                2000,
                None,
            )
            return True
        except Exception:
            return False
