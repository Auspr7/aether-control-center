"""Pure-Python GDBus StatusNotifierItem + DbusMenu (System Tray) for KDE Plasma 6."""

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
    <property name="Menu" type="o" access="read"/>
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

DBUSMENU_XML = """
<node>
  <interface name="com.canonical.dbusmenu">
    <property name="Version" type="u" access="read"/>
    <property name="Status" type="s" access="read"/>
    <method name="GetLayout">
      <arg name="parentId" type="i" direction="in"/>
      <arg name="recursionDepth" type="i" direction="in"/>
      <arg name="propertyNames" type="as" direction="in"/>
      <arg name="revision" type="u" direction="out"/>
      <arg name="layout" type="(ia{sv}av)" direction="out"/>
    </method>
    <method name="GetGroupProperties">
      <arg name="ids" type="ai" direction="in"/>
      <arg name="propertyNames" type="as" direction="in"/>
      <arg name="properties" type="a(ia{sv})" direction="out"/>
    </method>
    <method name="GetProperty">
      <arg name="id" type="i" direction="in"/>
      <arg name="name" type="s" direction="in"/>
      <arg name="value" type="v" direction="out"/>
    </method>
    <method name="Event">
      <arg name="id" type="i" direction="in"/>
      <arg name="eventId" type="s" direction="in"/>
      <arg name="data" type="v" direction="in"/>
      <arg name="timestamp" type="u" direction="in"/>
    </method>
    <method name="AboutToShow">
      <arg name="id" type="i" direction="in"/>
      <arg name="needUpdate" type="b" direction="out"/>
    </method>
  </interface>
</node>
"""


class TrayService:
    """Registers an Aether icon with right-click Quit menu in KDE Plasma's System Tray.
    Left-click toggles main window; middle-click opens HUD; right-click shows context menu."""

    def __init__(
        self,
        on_toggle_window: Callable[[], None],
        on_toggle_hud: Callable[[], None],
        on_quit: Callable[[], None] | None = None,
    ) -> None:
        self._on_toggle_window = on_toggle_window
        self._on_toggle_hud = on_toggle_hud
        self._on_quit = on_quit
        self._bus: Gio.DBusConnection | None = None
        self._reg_id: int = 0
        self._menu_reg_id: int = 0
        self._own_id: int = 0
        self._bus_name: str = f"org.kde.StatusNotifierItem-{os.getpid()}-1"
        self._status_text = "Aether Kontrol Merkezi"

    def set_tooltip(self, text: str) -> None:
        self._status_text = text

    def _menu_items_props(self) -> dict[int, dict[str, GLib.Variant]]:
        return {
            1: {
                "label": GLib.Variant("s", "Aether'ı Göster / Gizle"),
                "enabled": GLib.Variant("b", True),
                "visible": GLib.Variant("b", True),
            },
            2: {
                "label": GLib.Variant("s", "Oyun İçi HUD Aç (Alt+Z)"),
                "enabled": GLib.Variant("b", True),
                "visible": GLib.Variant("b", True),
            },
            3: {
                "type": GLib.Variant("s", "separator"),
                "visible": GLib.Variant("b", True),
            },
            4: {
                "label": GLib.Variant("s", "Tamamen Kapat (Çıkış)"),
                "icon-name": GLib.Variant("s", "application-exit"),
                "enabled": GLib.Variant("b", True),
                "visible": GLib.Variant("b", True),
            },
        }

    def start(self) -> bool:
        try:
            self._bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            sni_node = Gio.DBusNodeInfo.new_for_xml(SNI_XML)
            self._reg_id = self._bus.register_object(
                "/StatusNotifierItem",
                sni_node.interfaces[0],
                self._on_method_call,
                self._on_get_property,
                None,
            )
            menu_node = Gio.DBusNodeInfo.new_for_xml(DBUSMENU_XML)
            self._menu_reg_id = self._bus.register_object(
                "/MenuBar",
                menu_node.interfaces[0],
                self._on_menu_method_call,
                self._on_menu_get_property,
                None,
            )
            self._own_id = Gio.bus_own_name_on_connection(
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
        if self._bus:
            if self._reg_id:
                try:
                    self._bus.unregister_object(self._reg_id)
                except Exception:
                    pass
                self._reg_id = 0
            if self._menu_reg_id:
                try:
                    self._bus.unregister_object(self._menu_reg_id)
                except Exception:
                    pass
                self._menu_reg_id = 0
        if self._own_id:
            try:
                Gio.bus_unown_name(self._own_id)
            except Exception:
                pass
            self._own_id = 0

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
        if prop_name == "Menu":
            return GLib.Variant("o", "/MenuBar")
        if prop_name == "ToolTip":
            return GLib.Variant("(sa(iiay)ss)", ("applications-games", [], "Aether", self._status_text))
        return None

    def _on_menu_method_call(self, _conn, _sender, _path, _iface, method, params, invocation) -> None:
        items = self._menu_items_props()
        if method == "GetLayout":
            parent_id = params.unpack()[0]
            if parent_id == 0:
                children = [
                    GLib.Variant("(ia{sv}av)", (item_id, props, []))
                    for item_id, props in items.items()
                ]
                layout = (0, {"children-display": GLib.Variant("s", "submenu")}, children)
            elif parent_id in items:
                layout = (parent_id, items[parent_id], [])
            else:
                layout = (parent_id, {}, [])
            invocation.return_value(GLib.Variant("(u(ia{sv}av))", (1, layout)))
            return

        if method == "GetGroupProperties":
            ids = params.unpack()[0]
            res = [(i, items[i]) for i in ids if i in items]
            invocation.return_value(GLib.Variant("(a(ia{sv}))", (res,)))
            return

        if method == "GetProperty":
            item_id, prop_name = params.unpack()
            val = items.get(item_id, {}).get(prop_name, GLib.Variant("s", ""))
            invocation.return_value(GLib.Variant("(v)", (val,)))
            return

        if method == "AboutToShow":
            invocation.return_value(GLib.Variant("(b)", (False,)))
            return

        if method == "Event":
            item_id, event_id, _data, _ts = params.unpack()
            if event_id == "clicked":
                if item_id == 1:
                    GLib.idle_add(lambda: (self._on_toggle_window(), False)[1])
                elif item_id == 2:
                    GLib.idle_add(lambda: (self._on_toggle_hud(), False)[1])
                elif item_id == 4 and self._on_quit:
                    GLib.idle_add(lambda: (self._on_quit(), False)[1])
            invocation.return_value(None)
            return

        invocation.return_value(None)

    def _on_menu_get_property(self, _conn, _sender, _path, _iface, prop_name):
        if prop_name == "Version":
            return GLib.Variant("u", 2)
        if prop_name == "Status":
            return GLib.Variant("s", "normal")
        return None
