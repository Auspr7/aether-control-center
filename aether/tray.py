"""Pure-Python GDBus StatusNotifierItem (System Tray) for KDE Plasma 6 — zero GTK3 conflicts."""

from __future__ import annotations

import os
from typing import Callable

from gi.repository import Gio, GLib

SNI_XML = """
<node>
  <interface name="org.kde.StatusNotifierItem">
    <property name="Category" type="s" access="read"/>
    <property name="Id" type="s" access="read"/>
    <property name="Title" type="s" access="read"/>
    <property name="Status" type="s" access="read"/>
    <property name="IconName" type="s" access="read"/>
    <property name="ToolTip" type="(sa(iiay)ss)" access="read"/>
    <property name="ItemIsMenu" type="b" access="read"/>
    <method name="Activate">
      <arg name="x" type="i" direction="in"/>
      <arg name="y" type="i" direction="in"/>
    </method>
    <method name="SecondaryActivate">
      <arg name="x" type="i" direction="in"/>
      <arg name="y" type="i" direction="in"/>
    </method>
  </interface>
</node>
"""


class TrayService:
    """Registers an Aether icon in KDE Plasma's System Tray.
    Left-click toggles main window; middle-click opens the in-game HUD."""

    def __init__(
        self,
        on_toggle_window: Callable[[], None],
        on_toggle_hud: Callable[[], None],
    ) -> None:
        self._on_toggle_window = on_toggle_window
        self._on_toggle_hud = on_toggle_hud
        self._bus: Gio.DBusConnection | None = None
        self._reg_id: int = 0
        self._bus_name: str = f"org.kde.StatusNotifierItem-{os.getpid()}-1"
        self._status_text = "Aether Kontrol Merkezi"

    def set_tooltip(self, text: str) -> None:
        self._status_text = text

    def start(self) -> bool:
        try:
            self._bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            node = Gio.DBusNodeInfo.new_for_xml(SNI_XML)
            self._reg_id = self._bus.register_object(
                "/StatusNotifierItem",
                node.interfaces[0],
                self._on_method_call,
                self._on_get_property,
                None,
            )
            Gio.bus_own_name_on_connection(
                self._bus,
                self._bus_name,
                Gio.BusNameOwnerFlags.NONE,
                None,
                None,
            )
            watcher = Gio.DBusProxy.new_sync(
                self._bus,
                Gio.DBusProxyFlags.NONE,
                None,
                "org.kde.StatusNotifierWatcher",
                "/StatusNotifierWatcher",
                "org.kde.StatusNotifierWatcher",
                None,
            )
            watcher.call_sync(
                "RegisterStatusNotifierItem",
                GLib.Variant("(s)", (self._bus_name,)),
                Gio.DBusCallFlags.NONE,
                2000,
                None,
            )
            return True
        except Exception:
            return False

    def stop(self) -> None:
        if self._bus and self._reg_id:
            try:
                self._bus.unregister_object(self._reg_id)
            except Exception:
                pass
            self._reg_id = 0

    def _on_method_call(self, _conn, _sender, _path, _iface, method, _params, invocation) -> None:
        if method == "Activate":
            GLib.idle_add(lambda: (self._on_toggle_window(), False)[1])
        elif method == "SecondaryActivate":
            GLib.idle_add(lambda: (self._on_toggle_hud(), False)[1])
        invocation.return_value(None)

    def _on_get_property(self, _conn, _sender, _path, _iface, prop_name):
        if prop_name == "Category":
            return GLib.Variant("s", "SystemServices")
        if prop_name == "Id":
            return GLib.Variant("s", "aether-control-center")
        if prop_name == "Title":
            return GLib.Variant("s", "Aether")
        if prop_name == "Status":
            return GLib.Variant("s", "Active")
        if prop_name == "IconName":
            return GLib.Variant("s", "applications-games")
        if prop_name == "ItemIsMenu":
            return GLib.Variant("b", False)
        if prop_name == "ToolTip":
            return GLib.Variant("(sa(iiay)ss)", ("applications-games", [], "Aether", self._status_text))
        return None
