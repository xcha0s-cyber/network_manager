# NetManager Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a GTK 4 + Libadwaita network management GUI for Pop!_OS that provides full visibility and control over interfaces, WiFi, VPN, Docker networks, traffic monitoring, ports/processes, firewall, DNS, and routing.

**Architecture:** Three-panel layout (sidebar → list → detail) using Adw.Application with Adw.NavigationSplitView. Backend modules read system state and return plain dataclasses; UI modules subscribe to periodic refreshes via GLib.timeout_add. Privileged operations use pkexec or NetworkManager's polkit integration.

**Tech Stack:** Python 3, GTK 4, Libadwaita 1.x, gi.repository.NM, nftables, /sys/class/net, /proc/net/nf_conntrack, ss

---

## File Structure

```
netmanager.py                  # Entry point — Adw.Application subclass
ui/
  window.py                    # Main window: header bar, three-panel layout, status bar
  sidebar.py                   # Section navigation (ListBox with symbolic icons)
  widgets.py                   # Shared widgets: InfoCard, StatusBadge, SparklineDrawing, TabSwitcher
  interfaces.py                # Interfaces section: list + detail with General/DNS/Routes/Advanced tabs
  wifi.py                      # WiFi section: scan list + connect dialog
  vpn.py                       # VPN section: NM VPN + Tailscale
  docker_section.py            # Docker section: bridge list + container details
  monitor.py                   # Monitor section: traffic graphs + connection tracker
  ports.py                     # Ports & Processes section: listening + active tabs
  firewall_section.py          # Firewall section: blocked hosts + rules
  dns_section.py               # DNS section: global + per-interface
  routes_section.py            # Routes section: routing table + add/edit/disable
  settings_section.py          # Settings section: refresh intervals, theme, conntrack
backend/
  nm_client.py                 # NetworkManager wrapper: devices, connections, WiFi, VPN
  traffic.py                   # Traffic stats poller: reads /sys/class/net/*/statistics/
  conntrack.py                 # Connection tracker: parses /proc/net/nf_conntrack
  ports.py                     # Port scanner: wraps ss command
  firewall.py                  # nftables manager: block/unblock, list rules, import/export
  docker_net.py                # Docker network info: bridge list, container IPs
  routes.py                    # Route manager: read/add/edit/delete routes, disabled-routes persistence
  dns.py                       # DNS info: resolv.conf, systemd-resolved, per-interface DNS
  privilege.py                 # Privilege helper: pkexec wrapper for root commands
tests/
  test_traffic.py              # Tests for traffic backend
  test_conntrack.py            # Tests for conntrack parser
  test_ports.py                # Tests for port scanner
  test_firewall.py             # Tests for firewall backend
  test_routes.py               # Tests for route manager
  test_dns.py                  # Tests for DNS backend
  test_nm_client.py            # Tests for NM client wrapper
  test_docker_net.py           # Tests for Docker network backend
netmanager.desktop             # .desktop launcher file
```

---

### Task 1: Project Skeleton — Entry Point, Window, and Sidebar

**Files:**
- Create: `netmanager.py`
- Create: `ui/__init__.py`
- Create: `ui/window.py`
- Create: `ui/sidebar.py`
- Create: `backend/__init__.py`
- Create: `tests/__init__.py`

- [ ] **Step 1: Create package init files**

Create empty `__init__.py` files for the three packages:

```python
# ui/__init__.py — empty
# backend/__init__.py — empty
# tests/__init__.py — empty
```

- [ ] **Step 2: Create the sidebar**

```python
# ui/sidebar.py
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Gtk, GObject

SECTIONS = [
    ("⊞", "Interfaces"),
    ("◎", "WiFi"),
    ("⊘", "VPN"),
    ("▦", "Docker"),
    ("⊿", "Monitor"),
    ("⊡", "Ports"),
    ("⊕", "Firewall"),
    ("⊜", "DNS"),
    ("⋔", "Routes"),
    ("⚙", "Settings"),
]


class SidebarRow(Gtk.Box):
    def __init__(self, icon_text, label_text):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.set_margin_start(8)
        self.set_margin_end(8)
        self.set_margin_top(4)
        self.set_margin_bottom(4)
        icon = Gtk.Label(label=icon_text)
        icon.add_css_class("sidebar-icon")
        label = Gtk.Label(label=label_text)
        label.set_halign(Gtk.Align.START)
        self.append(icon)
        self.append(label)
        self.section_name = label_text


class Sidebar(Gtk.Box):
    __gsignals__ = {
        "section-changed": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
    }

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.set_size_request(160, -1)
        self.add_css_class("sidebar")

        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.listbox.add_css_class("navigation-sidebar")
        self.listbox.connect("row-selected", self._on_row_selected)

        for icon_text, label_text in SECTIONS:
            row = SidebarRow(icon_text, label_text)
            self.listbox.append(row)

        self.append(self.listbox)

    def _on_row_selected(self, listbox, row):
        if row is not None:
            child = row.get_child()
            self.emit("section-changed", child.section_name)

    def select_section(self, name):
        for i, (_, label) in enumerate(SECTIONS):
            if label == name:
                row = self.listbox.get_row_at_index(i)
                if row:
                    self.listbox.select_row(row)
                break
```

- [ ] **Step 3: Create the main window**

```python
# ui/window.py
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Gtk, Adw

from ui.sidebar import Sidebar


class NetManagerWindow(Adw.ApplicationWindow):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_title("Network Manager")
        self.set_default_size(1100, 700)

        # Main vertical layout
        main_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)

        # Header bar
        header = Adw.HeaderBar()
        self.traffic_label = Gtk.Label(label="▲ 0 B/s  ▼ 0 B/s")
        self.traffic_label.add_css_class("dim-label")
        header.pack_end(self.traffic_label)

        self.status_label = Gtk.Label()
        self.status_label.add_css_class("dim-label")
        header.pack_end(self.status_label)
        main_box.append(header)

        # Three-panel content
        content_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        content_box.set_vexpand(True)

        # Sidebar
        self.sidebar = Sidebar()
        self.sidebar.connect("section-changed", self._on_section_changed)
        content_box.append(self.sidebar)

        # Separator
        content_box.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))

        # List panel (middle)
        self.list_panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.list_panel.set_size_request(180, -1)
        list_scroll = Gtk.ScrolledWindow()
        list_scroll.set_child(self.list_panel)
        content_box.append(list_scroll)

        # Separator
        content_box.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))

        # Detail panel (right)
        self.detail_panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.detail_panel.set_hexpand(True)
        detail_scroll = Gtk.ScrolledWindow()
        detail_scroll.set_child(self.detail_panel)
        content_box.append(detail_scroll)

        main_box.append(content_box)

        # Status bar
        self.statusbar = Gtk.Label(label="Ready")
        self.statusbar.set_halign(Gtk.Align.START)
        self.statusbar.set_margin_start(12)
        self.statusbar.set_margin_top(4)
        self.statusbar.set_margin_bottom(4)
        self.statusbar.add_css_class("dim-label")
        self.statusbar.add_css_class("caption")
        main_box.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
        main_box.append(self.statusbar)

        self.set_content(main_box)

        # Section handlers will be registered here
        self._section_handlers = {}
        self._current_section = None

        # Select first section
        self.sidebar.select_section("Interfaces")

    def register_section(self, name, handler):
        """Register a section handler. handler must have show_list(panel) and show_detail(panel) methods."""
        self._section_handlers[name] = handler

    def _on_section_changed(self, sidebar, section_name):
        self._current_section = section_name
        handler = self._section_handlers.get(section_name)

        # Clear panels
        while child := self.list_panel.get_first_child():
            self.list_panel.remove(child)
        while child := self.detail_panel.get_first_child():
            self.detail_panel.remove(child)

        if handler:
            handler.show_list(self.list_panel)
            handler.show_detail(self.detail_panel)
        else:
            placeholder = Gtk.Label(label=f"{section_name}\n\nComing soon")
            placeholder.set_vexpand(True)
            self.detail_panel.append(placeholder)

    def update_status(self, text):
        self.statusbar.set_label(text)

    def update_traffic(self, text):
        self.traffic_label.set_label(text)

    def update_interface_counts(self, up, down, idle):
        parts = []
        if up:
            parts.append(f"{up} active")
        if down:
            parts.append(f"{down} down")
        if idle:
            parts.append(f"{idle} idle")
        self.status_label.set_label("  ".join(parts))
```

- [ ] **Step 4: Create the entry point with CSS**

```python
# netmanager.py
#!/usr/bin/env python3
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Gtk, Adw, Gdk
import sys

from ui.window import NetManagerWindow

CSS = """
.sidebar-icon {
    font-family: monospace;
    font-size: 14px;
    opacity: 0.6;
}
.navigation-sidebar row:selected .sidebar-icon {
    opacity: 1.0;
}
.info-card {
    background: alpha(@card_bg_color, 0.5);
    border-radius: 6px;
    padding: 10px;
}
.info-card-label {
    font-size: 9px;
    text-transform: uppercase;
    opacity: 0.6;
}
.info-card-value {
    font-size: 13px;
}
.status-up {
    color: #48b685;
}
.status-down {
    color: #c94040;
}
.status-idle {
    color: #dcdcaa;
}
.accent-button {
    background: #48b685;
    color: white;
}
.danger-button {
    background: #c94040;
    color: white;
}
.sparkline {
    min-height: 30px;
}
"""


class NetManagerApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id="com.netmanager.app")

    def do_activate(self):
        # Load CSS
        css_provider = Gtk.CssProvider()
        css_provider.load_from_data(CSS.encode())
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(),
            css_provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )

        # Force dark theme
        style_manager = Adw.StyleManager.get_default()
        style_manager.set_color_scheme(Adw.ColorScheme.FORCE_DARK)

        win = NetManagerWindow(application=self)
        win.present()


def main():
    app = NetManagerApp()
    app.run(sys.argv)


if __name__ == "__main__":
    main()
```

- [ ] **Step 5: Run and verify the skeleton launches**

Run: `cd /home/xchaos/Desktop/networkmnager && python3 netmanager.py`
Expected: A dark-themed GTK 4 window appears with the sidebar listing all 10 sections. Clicking sections shows "Coming soon" placeholders. The header bar shows "Network Manager" title.

- [ ] **Step 6: Commit**

```bash
git add netmanager.py ui/ backend/ tests/
git commit -m "feat: app skeleton with three-panel layout and sidebar navigation"
```

---

### Task 2: Shared Widgets — InfoCard, StatusBadge, SparklineDrawing

**Files:**
- Create: `ui/widgets.py`

- [ ] **Step 1: Create shared widgets**

```python
# ui/widgets.py
import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gtk, Gdk, GLib
import cairo
import math


class InfoCard(Gtk.Box):
    """A card showing a label and value, used in detail panels."""

    def __init__(self, label_text, value_text=""):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.add_css_class("info-card")

        self.label = Gtk.Label(label=label_text.upper())
        self.label.set_halign(Gtk.Align.START)
        self.label.add_css_class("info-card-label")
        self.label.add_css_class("caption")

        self.value = Gtk.Label(label=value_text)
        self.value.set_halign(Gtk.Align.START)
        self.value.add_css_class("info-card-value")
        self.value.set_selectable(True)

        self.append(self.label)
        self.append(self.value)

    def set_value(self, text):
        self.value.set_label(text)


class StatusBadge(Gtk.Label):
    """A small colored badge showing interface status."""

    def __init__(self, status="unknown"):
        super().__init__()
        self.set_status(status)

    def set_status(self, status):
        # Remove old classes
        for cls in ("status-up", "status-down", "status-idle"):
            self.remove_css_class(cls)

        status = status.lower()
        if status in ("up", "activated", "connected"):
            self.set_label("●")
            self.add_css_class("status-up")
        elif status in ("down", "disconnected", "unavailable"):
            self.set_label("●")
            self.add_css_class("status-down")
        else:
            self.set_label("●")
            self.add_css_class("status-idle")


class SparklineDrawing(Gtk.DrawingArea):
    """A mini sparkline area chart for traffic visualization."""

    def __init__(self, color=(0.282, 0.714, 0.522, 1.0), max_points=60):
        super().__init__()
        self.set_size_request(-1, 30)
        self.add_css_class("sparkline")
        self._color = color
        self._max_points = max_points
        self._data = []
        self.set_draw_func(self._draw)

    def add_point(self, value):
        self._data.append(value)
        if len(self._data) > self._max_points:
            self._data.pop(0)
        self.queue_draw()

    def clear(self):
        self._data.clear()
        self.queue_draw()

    def _draw(self, area, cr, width, height):
        if not self._data or width <= 0 or height <= 0:
            return

        max_val = max(self._data) if max(self._data) > 0 else 1
        n = len(self._data)
        step = width / max(n - 1, 1)

        # Draw filled area
        cr.move_to(0, height)
        for i, val in enumerate(self._data):
            x = i * step
            y = height - (val / max_val) * height * 0.9
            cr.line_to(x, y)
        cr.line_to((n - 1) * step, height)
        cr.close_path()

        r, g, b, a = self._color
        cr.set_source_rgba(r, g, b, 0.3)
        cr.fill_preserve()
        cr.set_source_rgba(r, g, b, 0.8)
        cr.set_line_width(1.5)
        cr.stroke()


class InterfaceListRow(Gtk.Box):
    """A row in the interface list panel showing name, type, and status."""

    def __init__(self, iface_name, iface_type, status):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.set_margin_start(8)
        self.set_margin_end(8)
        self.set_margin_top(6)
        self.set_margin_bottom(6)
        self.iface_name = iface_name

        # Left border color indicator
        left_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        left_box.set_hexpand(True)

        name_label = Gtk.Label(label=iface_name)
        name_label.set_halign(Gtk.Align.START)
        name_label.add_css_class("heading")
        left_box.append(name_label)

        type_label = Gtk.Label(label=iface_type)
        type_label.set_halign(Gtk.Align.START)
        type_label.add_css_class("dim-label")
        type_label.add_css_class("caption")
        left_box.append(type_label)

        self.append(left_box)

        self.badge = StatusBadge(status)
        self.append(self.badge)
```

- [ ] **Step 2: Run to verify import works**

Run: `cd /home/xchaos/Desktop/networkmnager && python3 -c "from ui.widgets import InfoCard, StatusBadge, SparklineDrawing, InterfaceListRow; print('OK')"`
Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add ui/widgets.py
git commit -m "feat: shared widgets — InfoCard, StatusBadge, SparklineDrawing, InterfaceListRow"
```

---

### Task 3: Backend — NetworkManager Client Wrapper

**Files:**
- Create: `backend/nm_client.py`
- Create: `tests/test_nm_client.py`

- [ ] **Step 1: Write tests for NM client**

```python
# tests/test_nm_client.py
"""Tests for NetworkManager client wrapper.
These are integration tests that require NetworkManager running.
"""
import unittest
import subprocess


class TestNMClientIntegration(unittest.TestCase):
    """Test that our wrapper returns data consistent with nmcli."""

    def setUp(self):
        from backend.nm_client import NMClientWrapper
        self.client = NMClientWrapper()

    def test_get_devices_returns_list(self):
        devices = self.client.get_devices()
        self.assertIsInstance(devices, list)
        self.assertTrue(len(devices) > 0, "Should find at least one device")

    def test_device_has_required_fields(self):
        devices = self.client.get_devices()
        dev = devices[0]
        self.assertIn("name", dev)
        self.assertIn("type", dev)
        self.assertIn("state", dev)
        self.assertIn("ip4_addresses", dev)
        self.assertIn("mac", dev)

    def test_ethernet_device_exists(self):
        """We know enp8s0 exists on this system."""
        devices = self.client.get_devices()
        names = [d["name"] for d in devices]
        self.assertIn("enp8s0", names)

    def test_ethernet_has_ip(self):
        devices = self.client.get_devices()
        eth = [d for d in devices if d["name"] == "enp8s0"][0]
        self.assertTrue(len(eth["ip4_addresses"]) > 0)

    def test_get_connections_returns_list(self):
        conns = self.client.get_connections()
        self.assertIsInstance(conns, list)

    def test_device_type_values(self):
        devices = self.client.get_devices()
        valid_types = {"ethernet", "wifi", "bridge", "wireguard", "tun", "loopback", "veth", "unknown"}
        for dev in devices:
            self.assertIn(dev["type"], valid_types, f"Unknown type for {dev['name']}: {dev['type']}")

    def test_device_state_values(self):
        devices = self.client.get_devices()
        valid_states = {"activated", "disconnected", "unmanaged", "unavailable", "deactivating",
                        "prepare", "config", "ip-config", "ip-check", "secondaries", "need-auth", "failed", "unknown"}
        for dev in devices:
            self.assertIn(dev["state"], valid_states, f"Unknown state for {dev['name']}: {dev['state']}")


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /home/xchaos/Desktop/networkmnager && python3 -m pytest tests/test_nm_client.py -v 2>&1 | head -30`
Expected: FAIL — `ModuleNotFoundError: No module named 'backend.nm_client'`

- [ ] **Step 3: Implement NM client wrapper**

```python
# backend/nm_client.py
import gi
gi.require_version('NM', '1.0')
from gi.repository import NM


DEVICE_TYPE_MAP = {
    NM.DeviceType.ETHERNET: "ethernet",
    NM.DeviceType.WIFI: "wifi",
    NM.DeviceType.BRIDGE: "bridge",
    NM.DeviceType.WIREGUARD: "wireguard",
    NM.DeviceType.TUN: "tun",
    NM.DeviceType.LOOPBACK: "loopback",
    NM.DeviceType.VETH: "veth",
}

STATE_MAP = {
    NM.DeviceState.ACTIVATED: "activated",
    NM.DeviceState.DISCONNECTED: "disconnected",
    NM.DeviceState.UNMANAGED: "unmanaged",
    NM.DeviceState.UNAVAILABLE: "unavailable",
    NM.DeviceState.DEACTIVATING: "deactivating",
    NM.DeviceState.PREPARE: "prepare",
    NM.DeviceState.CONFIG: "config",
    NM.DeviceState.IP_CONFIG: "ip-config",
    NM.DeviceState.IP_CHECK: "ip-check",
    NM.DeviceState.SECONDARIES: "secondaries",
    NM.DeviceState.NEED_AUTH: "need-auth",
    NM.DeviceState.FAILED: "failed",
}


class NMClientWrapper:
    def __init__(self):
        self._client = NM.Client.new(None)

    def get_devices(self):
        """Return list of dicts with device info."""
        result = []
        for dev in self._client.get_devices():
            info = self._device_to_dict(dev)
            result.append(info)
        return result

    def get_device(self, iface_name):
        """Return info dict for a single device by interface name."""
        dev = self._client.get_device_by_iface(iface_name)
        if dev is None:
            return None
        return self._device_to_dict(dev)

    def get_connections(self):
        """Return list of saved connection profiles."""
        result = []
        for conn in self._client.get_connections():
            s_conn = conn.get_setting_connection()
            result.append({
                "id": s_conn.get_id() if s_conn else "",
                "uuid": s_conn.get_uuid() if s_conn else "",
                "type": s_conn.get_connection_type() if s_conn else "",
                "autoconnect": s_conn.get_autoconnect() if s_conn else False,
            })
        return result

    def get_wifi_access_points(self):
        """Return list of visible WiFi access points."""
        result = []
        for dev in self._client.get_devices():
            if dev.get_device_type() != NM.DeviceType.WIFI:
                continue
            for ap in dev.get_access_points():
                ssid_bytes = ap.get_ssid()
                ssid = ssid_bytes.get_data().decode("utf-8", errors="replace") if ssid_bytes else "<hidden>"
                result.append({
                    "ssid": ssid,
                    "strength": ap.get_strength(),
                    "frequency": ap.get_frequency(),
                    "flags": ap.get_flags().value_nick,
                    "wpa_flags": ap.get_wpa_flags().value_nick,
                    "rsn_flags": ap.get_rsn_flags().value_nick,
                    "bssid": ap.get_bssid(),
                })
        return result

    def request_wifi_scan(self):
        """Request a WiFi scan on all WiFi devices."""
        for dev in self._client.get_devices():
            if dev.get_device_type() == NM.DeviceType.WIFI:
                dev.request_scan_async(None, None, None)

    def _device_to_dict(self, dev):
        dtype = DEVICE_TYPE_MAP.get(dev.get_device_type(), "unknown")
        state = STATE_MAP.get(dev.get_state(), "unknown")

        ip4_addresses = []
        gateway = None
        dns_servers = []
        ip4 = dev.get_ip4_config()
        if ip4:
            for addr in ip4.get_addresses():
                ip4_addresses.append(f"{addr.get_address()}/{addr.get_prefix()}")
            gateway = ip4.get_gateway()
            dns_servers = list(ip4.get_nameservers())

        ip6_addresses = []
        ip6 = dev.get_ip6_config()
        if ip6:
            for addr in ip6.get_addresses():
                ip6_addresses.append(f"{addr.get_address()}/{addr.get_prefix()}")

        hw_address = ""
        if hasattr(dev, "get_hw_address"):
            hw_address = dev.get_hw_address() or ""

        active_conn = dev.get_active_connection()
        conn_id = ""
        if active_conn:
            conn = active_conn.get_connection()
            if conn:
                s = conn.get_setting_connection()
                if s:
                    conn_id = s.get_id()

        driver = dev.get_driver() or ""
        mtu = dev.get_mtu()

        return {
            "name": dev.get_iface(),
            "type": dtype,
            "state": state,
            "ip4_addresses": ip4_addresses,
            "ip6_addresses": ip6_addresses,
            "gateway": gateway,
            "dns_servers": dns_servers,
            "mac": hw_address,
            "driver": driver,
            "mtu": mtu,
            "connection_id": conn_id,
        }
```

- [ ] **Step 4: Run tests**

Run: `cd /home/xchaos/Desktop/networkmnager && python3 -m pytest tests/test_nm_client.py -v`
Expected: All tests PASS

- [ ] **Step 5: Commit**

```bash
git add backend/nm_client.py tests/test_nm_client.py
git commit -m "feat: NetworkManager client wrapper with device and connection info"
```

---

### Task 4: Backend — Traffic Stats Poller

**Files:**
- Create: `backend/traffic.py`
- Create: `tests/test_traffic.py`

- [ ] **Step 1: Write tests for traffic poller**

```python
# tests/test_traffic.py
import unittest
import os


class TestTrafficStats(unittest.TestCase):
    def setUp(self):
        from backend.traffic import TrafficPoller
        self.poller = TrafficPoller()

    def test_read_stats_returns_dict(self):
        stats = self.poller.read_stats()
        self.assertIsInstance(stats, dict)

    def test_known_interface_present(self):
        stats = self.poller.read_stats()
        self.assertIn("lo", stats)

    def test_stats_have_required_keys(self):
        stats = self.poller.read_stats()
        for iface, data in stats.items():
            self.assertIn("rx_bytes", data)
            self.assertIn("tx_bytes", data)
            self.assertIsInstance(data["rx_bytes"], int)
            self.assertIsInstance(data["tx_bytes"], int)

    def test_calc_rates_returns_zero_on_first_call(self):
        rates = self.poller.calc_rates()
        for iface, data in rates.items():
            self.assertEqual(data["rx_rate"], 0)
            self.assertEqual(data["tx_rate"], 0)

    def test_calc_rates_second_call_has_values(self):
        self.poller.calc_rates()
        rates = self.poller.calc_rates()
        self.assertIsInstance(rates, dict)
        # Rates should be >= 0
        for iface, data in rates.items():
            self.assertGreaterEqual(data["rx_rate"], 0)
            self.assertGreaterEqual(data["tx_rate"], 0)

    def test_format_bytes(self):
        from backend.traffic import format_bytes
        self.assertEqual(format_bytes(0), "0 B")
        self.assertEqual(format_bytes(1023), "1023 B")
        self.assertEqual(format_bytes(1024), "1.0 KB")
        self.assertEqual(format_bytes(1048576), "1.0 MB")
        self.assertEqual(format_bytes(1073741824), "1.0 GB")


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /home/xchaos/Desktop/networkmnager && python3 -m pytest tests/test_traffic.py -v 2>&1 | head -20`
Expected: FAIL

- [ ] **Step 3: Implement traffic poller**

```python
# backend/traffic.py
import os
import time

SYS_NET = "/sys/class/net"


def format_bytes(num_bytes):
    """Format byte count to human-readable string."""
    if num_bytes < 1024:
        return f"{num_bytes} B"
    elif num_bytes < 1048576:
        return f"{num_bytes / 1024:.1f} KB"
    elif num_bytes < 1073741824:
        return f"{num_bytes / 1048576:.1f} MB"
    else:
        return f"{num_bytes / 1073741824:.1f} GB"


def format_rate(bytes_per_sec):
    """Format bytes/sec to human-readable rate string."""
    return f"{format_bytes(bytes_per_sec)}/s"


class TrafficPoller:
    def __init__(self):
        self._prev_stats = None
        self._prev_time = None
        self._session_totals = {}  # {iface: {"rx": int, "tx": int}}

    def read_stats(self):
        """Read current byte counters from /sys/class/net/*/statistics/."""
        stats = {}
        try:
            for iface in os.listdir(SYS_NET):
                rx_path = os.path.join(SYS_NET, iface, "statistics", "rx_bytes")
                tx_path = os.path.join(SYS_NET, iface, "statistics", "tx_bytes")
                try:
                    with open(rx_path) as f:
                        rx = int(f.read().strip())
                    with open(tx_path) as f:
                        tx = int(f.read().strip())
                    stats[iface] = {"rx_bytes": rx, "tx_bytes": tx}
                except (OSError, ValueError):
                    continue
        except OSError:
            pass
        return stats

    def calc_rates(self):
        """Calculate per-interface rates in bytes/sec. Returns dict of {iface: {rx_rate, tx_rate, rx_total, tx_total}}."""
        now = time.monotonic()
        current = self.read_stats()

        result = {}
        if self._prev_stats is None or self._prev_time is None:
            # First call — no rates yet
            for iface, data in current.items():
                result[iface] = {
                    "rx_rate": 0,
                    "tx_rate": 0,
                    "rx_bytes": data["rx_bytes"],
                    "tx_bytes": data["tx_bytes"],
                }
        else:
            elapsed = now - self._prev_time
            if elapsed <= 0:
                elapsed = 1

            for iface, data in current.items():
                prev = self._prev_stats.get(iface)
                if prev is None:
                    rx_rate = 0
                    tx_rate = 0
                else:
                    rx_diff = max(0, data["rx_bytes"] - prev["rx_bytes"])
                    tx_diff = max(0, data["tx_bytes"] - prev["tx_bytes"])
                    rx_rate = int(rx_diff / elapsed)
                    tx_rate = int(tx_diff / elapsed)

                    # Track session totals
                    if iface not in self._session_totals:
                        self._session_totals[iface] = {"rx": 0, "tx": 0}
                    self._session_totals[iface]["rx"] += rx_diff
                    self._session_totals[iface]["tx"] += tx_diff

                result[iface] = {
                    "rx_rate": rx_rate,
                    "tx_rate": tx_rate,
                    "rx_bytes": data["rx_bytes"],
                    "tx_bytes": data["tx_bytes"],
                }

        self._prev_stats = current
        self._prev_time = now
        return result

    def get_session_totals(self):
        return dict(self._session_totals)
```

- [ ] **Step 4: Run tests**

Run: `cd /home/xchaos/Desktop/networkmnager && python3 -m pytest tests/test_traffic.py -v`
Expected: All PASS

- [ ] **Step 5: Commit**

```bash
git add backend/traffic.py tests/test_traffic.py
git commit -m "feat: traffic stats poller with rate calculation and byte formatting"
```

---

### Task 5: Backend — Port Scanner

**Files:**
- Create: `backend/ports.py`
- Create: `tests/test_ports.py`

- [ ] **Step 1: Write tests for port scanner**

```python
# tests/test_ports.py
import unittest


class TestPortScanner(unittest.TestCase):
    def setUp(self):
        from backend.ports import PortScanner
        self.scanner = PortScanner()

    def test_get_listening_returns_list(self):
        result = self.scanner.get_listening()
        self.assertIsInstance(result, list)

    def test_listening_entry_has_fields(self):
        result = self.scanner.get_listening()
        if len(result) == 0:
            self.skipTest("No listening ports found")
        entry = result[0]
        self.assertIn("protocol", entry)
        self.assertIn("local_address", entry)
        self.assertIn("local_port", entry)
        self.assertIn("process", entry)
        self.assertIn("pid", entry)

    def test_get_established_returns_list(self):
        result = self.scanner.get_established()
        self.assertIsInstance(result, list)

    def test_established_entry_has_fields(self):
        result = self.scanner.get_established()
        if len(result) == 0:
            self.skipTest("No established connections found")
        entry = result[0]
        self.assertIn("protocol", entry)
        self.assertIn("local_address", entry)
        self.assertIn("local_port", entry)
        self.assertIn("remote_address", entry)
        self.assertIn("remote_port", entry)
        self.assertIn("state", entry)
        self.assertIn("process", entry)
        self.assertIn("pid", entry)

    def test_protocol_values(self):
        for entry in self.scanner.get_listening():
            self.assertIn(entry["protocol"], ("tcp", "udp"))


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /home/xchaos/Desktop/networkmnager && python3 -m pytest tests/test_ports.py -v 2>&1 | head -20`
Expected: FAIL

- [ ] **Step 3: Implement port scanner**

```python
# backend/ports.py
import subprocess
import re


class PortScanner:
    def get_listening(self):
        """Get all listening ports (TCP + UDP)."""
        tcp = self._parse_ss("-tlnp")
        udp = self._parse_ss("-ulnp")
        return tcp + udp

    def get_established(self):
        """Get all established connections."""
        return self._parse_ss("-tnp", state_filter="established")

    def _parse_ss(self, flags, state_filter=None):
        cmd = ["ss", flags]
        if state_filter:
            cmd.extend(["state", state_filter])

        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
            lines = out.stdout.strip().split("\n")
        except (subprocess.TimeoutExpired, FileNotFoundError):
            return []

        if len(lines) < 2:
            return []

        results = []
        for line in lines[1:]:  # Skip header
            entry = self._parse_line(line, flags)
            if entry:
                results.append(entry)
        return results

    def _parse_line(self, line, flags):
        parts = line.split()
        if len(parts) < 5:
            return None

        protocol = "tcp" if "t" in flags else "udp"
        state_offset = 0

        if protocol == "tcp" and "-l" not in flags:
            state = parts[0].lower()
            state_offset = 1
        elif protocol == "tcp" and "-l" in flags:
            state = "listen"
            state_offset = 0
        else:
            state = "listen" if "-l" in flags else ""
            state_offset = 0

        # Parse local address:port
        local_idx = 3 + state_offset if protocol == "tcp" and "-l" not in flags else 3
        peer_idx = local_idx + 1

        if local_idx >= len(parts):
            return None

        local_addr, local_port = self._split_addr_port(parts[local_idx])

        entry = {
            "protocol": protocol,
            "local_address": local_addr,
            "local_port": local_port,
            "state": state,
            "process": "",
            "pid": 0,
        }

        # Parse remote address if present and not listening
        if "-l" not in flags and peer_idx < len(parts):
            remote_addr, remote_port = self._split_addr_port(parts[peer_idx])
            entry["remote_address"] = remote_addr
            entry["remote_port"] = remote_port

        # Parse process info from the line
        proc_match = re.search(r'users:\(\("([^"]+)",pid=(\d+)', line)
        if proc_match:
            entry["process"] = proc_match.group(1)
            entry["pid"] = int(proc_match.group(2))

        return entry

    def _split_addr_port(self, addr_str):
        """Split '127.0.0.1:8080' or '[::1]:8080' or '*:8080' into (addr, port)."""
        if addr_str.startswith("["):
            # IPv6
            bracket_end = addr_str.rfind("]")
            addr = addr_str[1:bracket_end]
            port_str = addr_str[bracket_end + 2:]
        else:
            last_colon = addr_str.rfind(":")
            if last_colon == -1:
                return addr_str, 0
            addr = addr_str[:last_colon]
            port_str = addr_str[last_colon + 1:]

        try:
            port = int(port_str)
        except ValueError:
            port = 0
        return addr, port
```

- [ ] **Step 4: Run tests**

Run: `cd /home/xchaos/Desktop/networkmnager && python3 -m pytest tests/test_ports.py -v`
Expected: All PASS

- [ ] **Step 5: Commit**

```bash
git add backend/ports.py tests/test_ports.py
git commit -m "feat: port scanner wrapping ss for listening and established connections"
```

---

### Task 6: Backend — Conntrack Parser

**Files:**
- Create: `backend/conntrack.py`
- Create: `tests/test_conntrack.py`

- [ ] **Step 1: Write tests for conntrack parser**

```python
# tests/test_conntrack.py
import unittest


class TestConntrackParser(unittest.TestCase):
    def test_parse_line_tcp(self):
        from backend.conntrack import parse_conntrack_line
        line = "ipv4     2 tcp      6 300 ESTABLISHED src=192.168.1.60 dst=140.82.121.3 sport=54321 dport=443 packets=100 bytes=50000 src=140.82.121.3 dst=192.168.1.60 sport=443 dport=54321 packets=200 bytes=150000 [ASSURED] mark=0 use=2"
        result = parse_conntrack_line(line)
        self.assertIsNotNone(result)
        self.assertEqual(result["protocol"], "tcp")
        self.assertEqual(result["src"], "192.168.1.60")
        self.assertEqual(result["dst"], "140.82.121.3")
        self.assertEqual(result["sport"], 54321)
        self.assertEqual(result["dport"], 443)
        self.assertEqual(result["state"], "ESTABLISHED")
        self.assertEqual(result["tx_bytes"], 50000)
        self.assertEqual(result["rx_bytes"], 150000)

    def test_parse_line_udp(self):
        from backend.conntrack import parse_conntrack_line
        line = "ipv4     2 udp      17 30 src=192.168.1.60 dst=1.1.1.1 sport=12345 dport=53 packets=5 bytes=500 src=1.1.1.1 dst=192.168.1.60 sport=53 dport=12345 packets=5 bytes=800 mark=0 use=2"
        result = parse_conntrack_line(line)
        self.assertIsNotNone(result)
        self.assertEqual(result["protocol"], "udp")
        self.assertEqual(result["dst"], "1.1.1.1")
        self.assertEqual(result["dport"], 53)

    def test_parse_line_invalid(self):
        from backend.conntrack import parse_conntrack_line
        result = parse_conntrack_line("garbage data")
        self.assertIsNone(result)

    def test_conntrack_reader_returns_list(self):
        from backend.conntrack import ConntrackReader
        reader = ConntrackReader()
        result = reader.read()
        self.assertIsInstance(result, list)

    def test_reverse_dns_caches(self):
        from backend.conntrack import reverse_dns
        # Same IP should return same result (cached)
        r1 = reverse_dns("127.0.0.1")
        r2 = reverse_dns("127.0.0.1")
        self.assertEqual(r1, r2)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /home/xchaos/Desktop/networkmnager && python3 -m pytest tests/test_conntrack.py -v 2>&1 | head -20`
Expected: FAIL

- [ ] **Step 3: Implement conntrack parser**

```python
# backend/conntrack.py
import re
import socket
from functools import lru_cache

CONNTRACK_FILE = "/proc/net/nf_conntrack"


@lru_cache(maxsize=1024)
def reverse_dns(ip):
    """Reverse DNS lookup with caching. Returns hostname or the IP if lookup fails."""
    try:
        hostname, _, _ = socket.gethostbyaddr(ip)
        return hostname
    except (socket.herror, socket.gaierror, OSError):
        return ip


def parse_conntrack_line(line):
    """Parse a single line from /proc/net/nf_conntrack. Returns dict or None."""
    parts = line.split()
    if len(parts) < 10:
        return None

    try:
        # Protocol is the third field
        protocol = parts[2] if parts[2] in ("tcp", "udp", "icmp") else None
        if protocol is None:
            return None
    except IndexError:
        return None

    # Extract key=value pairs
    kv = {}
    for part in parts:
        if "=" in part:
            key, val = part.split("=", 1)
            # First occurrence is the original direction
            if key not in kv:
                kv[key] = val

    # For bytes, we need original and reply directions
    tx_bytes = 0
    rx_bytes = 0
    byte_values = []
    for part in parts:
        if part.startswith("bytes="):
            byte_values.append(int(part.split("=")[1]))

    if len(byte_values) >= 2:
        tx_bytes = byte_values[0]  # Original direction = what we sent
        rx_bytes = byte_values[1]  # Reply direction = what we received

    # Extract state for TCP
    state = ""
    for part in parts:
        if part in ("ESTABLISHED", "TIME_WAIT", "CLOSE_WAIT", "SYN_SENT",
                     "SYN_RECV", "FIN_WAIT", "CLOSE", "LAST_ACK", "LISTEN"):
            state = part
            break

    try:
        return {
            "protocol": protocol,
            "src": kv.get("src", ""),
            "dst": kv.get("dst", ""),
            "sport": int(kv.get("sport", 0)),
            "dport": int(kv.get("dport", 0)),
            "state": state,
            "tx_bytes": tx_bytes,
            "rx_bytes": rx_bytes,
        }
    except (ValueError, KeyError):
        return None


class ConntrackReader:
    def read(self):
        """Read and parse all connections from /proc/net/nf_conntrack."""
        results = []
        try:
            with open(CONNTRACK_FILE) as f:
                for line in f:
                    entry = parse_conntrack_line(line.strip())
                    if entry:
                        results.append(entry)
        except (OSError, PermissionError):
            pass
        return results

    def read_with_dns(self):
        """Read connections and add reverse DNS for remote hosts."""
        entries = self.read()
        for entry in entries:
            entry["dst_hostname"] = reverse_dns(entry["dst"])
        return entries
```

- [ ] **Step 4: Run tests**

Run: `cd /home/xchaos/Desktop/networkmnager && python3 -m pytest tests/test_conntrack.py -v`
Expected: All PASS (parse tests pass; read() may return empty list if conntrack file not readable — that's fine)

- [ ] **Step 5: Commit**

```bash
git add backend/conntrack.py tests/test_conntrack.py
git commit -m "feat: conntrack parser for connection tracking with reverse DNS"
```

---

### Task 7: Backend — Firewall Manager (nftables)

**Files:**
- Create: `backend/firewall.py`
- Create: `backend/privilege.py`
- Create: `tests/test_firewall.py`

- [ ] **Step 1: Write tests for firewall manager**

```python
# tests/test_firewall.py
import unittest
import json
import tempfile
import os


class TestFirewallConfig(unittest.TestCase):
    """Test firewall config persistence (no root needed)."""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.config_path = os.path.join(self.tmpdir, "blocked.json")

    def tearDown(self):
        if os.path.exists(self.config_path):
            os.remove(self.config_path)
        os.rmdir(self.tmpdir)

    def test_save_and_load_blocked_hosts(self):
        from backend.firewall import FirewallConfig
        config = FirewallConfig(self.config_path)
        config.add_blocked("1.2.3.4", "manual")
        config.add_blocked("10.0.0.0/8", "imported")
        config.save()

        config2 = FirewallConfig(self.config_path)
        config2.load()
        hosts = config2.get_blocked()
        self.assertEqual(len(hosts), 2)
        ips = [h["ip"] for h in hosts]
        self.assertIn("1.2.3.4", ips)
        self.assertIn("10.0.0.0/8", ips)

    def test_remove_blocked(self):
        from backend.firewall import FirewallConfig
        config = FirewallConfig(self.config_path)
        config.add_blocked("1.2.3.4", "manual")
        config.add_blocked("5.6.7.8", "manual")
        config.remove_blocked("1.2.3.4")
        hosts = config.get_blocked()
        self.assertEqual(len(hosts), 1)
        self.assertEqual(hosts[0]["ip"], "5.6.7.8")

    def test_import_blocklist(self):
        from backend.firewall import FirewallConfig
        config = FirewallConfig(self.config_path)
        blocklist = "1.1.1.1\n2.2.2.2\n# comment\n\n3.3.3.3\n"
        count = config.import_blocklist(blocklist)
        self.assertEqual(count, 3)
        self.assertEqual(len(config.get_blocked()), 3)

    def test_export_blocklist(self):
        from backend.firewall import FirewallConfig
        config = FirewallConfig(self.config_path)
        config.add_blocked("1.2.3.4", "manual")
        config.add_blocked("5.6.7.8", "manual")
        export = config.export_blocklist()
        self.assertIn("1.2.3.4", export)
        self.assertIn("5.6.7.8", export)

    def test_no_duplicate_blocks(self):
        from backend.firewall import FirewallConfig
        config = FirewallConfig(self.config_path)
        config.add_blocked("1.2.3.4", "manual")
        config.add_blocked("1.2.3.4", "manual")
        self.assertEqual(len(config.get_blocked()), 1)


class TestNftablesCommands(unittest.TestCase):
    """Test that nftables command builders produce correct strings."""

    def test_block_ip_command(self):
        from backend.firewall import FirewallManager
        mgr = FirewallManager.__new__(FirewallManager)
        cmd = mgr._build_block_cmd("1.2.3.4")
        self.assertIn("nft", cmd[0])
        self.assertIn("1.2.3.4", " ".join(cmd))

    def test_unblock_ip_command(self):
        from backend.firewall import FirewallManager
        mgr = FirewallManager.__new__(FirewallManager)
        cmd = mgr._build_unblock_cmd("1.2.3.4")
        self.assertIn("nft", cmd[0])


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /home/xchaos/Desktop/networkmnager && python3 -m pytest tests/test_firewall.py -v 2>&1 | head -20`
Expected: FAIL

- [ ] **Step 3: Create privilege helper**

```python
# backend/privilege.py
import subprocess
import shutil


def run_privileged(cmd, use_pkexec=True):
    """Run a command with elevated privileges via pkexec.

    Args:
        cmd: List of command arguments
        use_pkexec: If True, prepend pkexec. If False, run directly (for testing).

    Returns:
        subprocess.CompletedProcess
    """
    if use_pkexec and shutil.which("pkexec"):
        full_cmd = ["pkexec"] + cmd
    else:
        full_cmd = cmd

    return subprocess.run(full_cmd, capture_output=True, text=True, timeout=30)


def check_root():
    """Check if current process is running as root."""
    import os
    return os.geteuid() == 0
```

- [ ] **Step 4: Implement firewall manager**

```python
# backend/firewall.py
import json
import os
import subprocess
import time
from backend.privilege import run_privileged

TABLE_NAME = "netmanager"
CHAIN_NAME = "blocked"


class FirewallConfig:
    """Manages the persistent blocked hosts list (JSON file, no root needed)."""

    def __init__(self, config_path=None):
        if config_path is None:
            config_dir = os.path.expanduser("~/.config/netmanager")
            os.makedirs(config_dir, exist_ok=True)
            config_path = os.path.join(config_dir, "blocked-hosts.json")
        self._path = config_path
        self._blocked = []
        if os.path.exists(self._path):
            self.load()

    def load(self):
        try:
            with open(self._path) as f:
                self._blocked = json.load(f)
        except (json.JSONDecodeError, OSError):
            self._blocked = []

    def save(self):
        with open(self._path, "w") as f:
            json.dump(self._blocked, f, indent=2)

    def get_blocked(self):
        return list(self._blocked)

    def add_blocked(self, ip, source="manual"):
        # No duplicates
        for entry in self._blocked:
            if entry["ip"] == ip:
                return
        self._blocked.append({
            "ip": ip,
            "source": source,
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        })

    def remove_blocked(self, ip):
        self._blocked = [e for e in self._blocked if e["ip"] != ip]

    def import_blocklist(self, text):
        count = 0
        for line in text.strip().split("\n"):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            self.add_blocked(line, source="imported")
            count += 1
        return count

    def export_blocklist(self):
        return "\n".join(e["ip"] for e in self._blocked) + "\n"


class FirewallManager:
    """Manages nftables rules for blocking hosts."""

    def __init__(self):
        self.config = FirewallConfig()

    def ensure_table(self):
        """Create the netmanager table and chain if they don't exist."""
        cmds = [
            ["nft", "add", "table", "inet", TABLE_NAME],
            ["nft", "add", "chain", "inet", TABLE_NAME, CHAIN_NAME,
             "{ type filter hook input priority 0 ; policy accept ; }"],
            ["nft", "add", "chain", "inet", TABLE_NAME, f"{CHAIN_NAME}_output",
             "{ type filter hook output priority 0 ; policy accept ; }"],
        ]
        for cmd in cmds:
            run_privileged(cmd)

    def block_ip(self, ip):
        """Block an IP address or CIDR range."""
        self.ensure_table()
        cmd = self._build_block_cmd(ip)
        result = run_privileged(cmd)
        # Also block outgoing
        cmd_out = self._build_block_output_cmd(ip)
        run_privileged(cmd_out)
        self.config.add_blocked(ip, "manual")
        self.config.save()
        return result.returncode == 0

    def unblock_ip(self, ip):
        """Remove block for an IP. Flushes and re-applies all remaining rules."""
        self.config.remove_blocked(ip)
        self.config.save()
        self._reapply_all_rules()

    def _reapply_all_rules(self):
        """Flush chains and re-add all blocked hosts."""
        run_privileged(["nft", "flush", "chain", "inet", TABLE_NAME, CHAIN_NAME])
        run_privileged(["nft", "flush", "chain", "inet", TABLE_NAME, f"{CHAIN_NAME}_output"])
        for entry in self.config.get_blocked():
            ip = entry["ip"]
            run_privileged(self._build_block_cmd(ip))
            run_privileged(self._build_block_output_cmd(ip))

    def _build_block_cmd(self, ip):
        return ["nft", "add", "rule", "inet", TABLE_NAME, CHAIN_NAME,
                "ip", "saddr", ip, "drop"]

    def _build_block_output_cmd(self, ip):
        return ["nft", "add", "rule", "inet", TABLE_NAME, f"{CHAIN_NAME}_output",
                "ip", "daddr", ip, "drop"]

    def _build_unblock_cmd(self, ip):
        return ["nft", "delete", "rule", "inet", TABLE_NAME, CHAIN_NAME,
                "ip", "saddr", ip, "drop"]

    def list_rules(self):
        """List current nftables ruleset (read-only)."""
        try:
            result = subprocess.run(["nft", "list", "ruleset"],
                                    capture_output=True, text=True, timeout=5)
            return result.stdout
        except (subprocess.TimeoutExpired, FileNotFoundError):
            return "nftables not available"

    def is_available(self):
        """Check if nft command is available."""
        try:
            result = subprocess.run(["nft", "--version"],
                                    capture_output=True, text=True, timeout=5)
            return result.returncode == 0
        except FileNotFoundError:
            return False
```

- [ ] **Step 5: Run tests**

Run: `cd /home/xchaos/Desktop/networkmnager && python3 -m pytest tests/test_firewall.py -v`
Expected: All PASS

- [ ] **Step 6: Commit**

```bash
git add backend/privilege.py backend/firewall.py tests/test_firewall.py
git commit -m "feat: firewall manager with nftables rules and persistent blocked hosts"
```

---

### Task 8: Backend — DNS Info

**Files:**
- Create: `backend/dns.py`
- Create: `tests/test_dns.py`

- [ ] **Step 1: Write tests for DNS backend**

```python
# tests/test_dns.py
import unittest


class TestDNSInfo(unittest.TestCase):
    def setUp(self):
        from backend.dns import DNSInfo
        self.dns = DNSInfo()

    def test_get_system_dns_returns_list(self):
        servers = self.dns.get_system_dns()
        self.assertIsInstance(servers, list)

    def test_system_dns_has_at_least_one(self):
        servers = self.dns.get_system_dns()
        self.assertTrue(len(servers) > 0, "Should have at least one DNS server")

    def test_get_dns_source_returns_string(self):
        source = self.dns.get_dns_source()
        self.assertIsInstance(source, str)
        self.assertTrue(len(source) > 0)

    def test_get_per_interface_dns(self):
        result = self.dns.get_per_interface_dns()
        self.assertIsInstance(result, dict)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /home/xchaos/Desktop/networkmnager && python3 -m pytest tests/test_dns.py -v 2>&1 | head -20`
Expected: FAIL

- [ ] **Step 3: Implement DNS backend**

```python
# backend/dns.py
import os
import subprocess

import gi
gi.require_version('NM', '1.0')
from gi.repository import NM


class DNSInfo:
    def __init__(self):
        self._client = NM.Client.new(None)

    def get_system_dns(self):
        """Get system-wide DNS servers from /etc/resolv.conf."""
        servers = []
        try:
            with open("/etc/resolv.conf") as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("nameserver"):
                        parts = line.split()
                        if len(parts) >= 2:
                            servers.append(parts[1])
        except OSError:
            pass
        return servers

    def get_dns_source(self):
        """Determine what manages DNS resolution."""
        # Check if systemd-resolved is active
        try:
            result = subprocess.run(
                ["systemctl", "is-active", "systemd-resolved"],
                capture_output=True, text=True, timeout=5
            )
            if result.stdout.strip() == "active":
                return "systemd-resolved"
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pass

        # Check if /etc/resolv.conf is a symlink to resolved
        resolv = "/etc/resolv.conf"
        if os.path.islink(resolv):
            target = os.readlink(resolv)
            if "systemd" in target:
                return "systemd-resolved"
            if "NetworkManager" in target:
                return "NetworkManager"

        return "resolv.conf (direct)"

    def get_per_interface_dns(self):
        """Get DNS servers configured per interface via NetworkManager."""
        result = {}
        for dev in self._client.get_devices():
            iface = dev.get_iface()
            ip4 = dev.get_ip4_config()
            if ip4:
                servers = list(ip4.get_nameservers())
                if servers:
                    result[iface] = servers
        return result

    def get_resolved_status(self):
        """Get systemd-resolved status if available."""
        try:
            result = subprocess.run(
                ["resolvectl", "status"],
                capture_output=True, text=True, timeout=5
            )
            return result.stdout if result.returncode == 0 else None
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return None
```

- [ ] **Step 4: Run tests**

Run: `cd /home/xchaos/Desktop/networkmnager && python3 -m pytest tests/test_dns.py -v`
Expected: All PASS

- [ ] **Step 5: Commit**

```bash
git add backend/dns.py tests/test_dns.py
git commit -m "feat: DNS info backend with system and per-interface DNS"
```

---

### Task 9: Backend — Route Manager

**Files:**
- Create: `backend/routes.py`
- Create: `tests/test_routes.py`

- [ ] **Step 1: Write tests for route manager**

```python
# tests/test_routes.py
import unittest
import tempfile
import os
import json


class TestRouteReader(unittest.TestCase):
    def setUp(self):
        from backend.routes import RouteManager
        self.mgr = RouteManager()

    def test_get_routes_returns_list(self):
        routes = self.mgr.get_routes()
        self.assertIsInstance(routes, list)

    def test_routes_have_required_fields(self):
        routes = self.mgr.get_routes()
        if len(routes) == 0:
            self.skipTest("No routes found")
        route = routes[0]
        self.assertIn("destination", route)
        self.assertIn("gateway", route)
        self.assertIn("interface", route)
        self.assertIn("metric", route)

    def test_default_route_exists(self):
        routes = self.mgr.get_routes()
        defaults = [r for r in routes if r["destination"] == "default"]
        self.assertTrue(len(defaults) > 0, "Should have at least one default route")


class TestDisabledRoutes(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.config_path = os.path.join(self.tmpdir, "disabled-routes.json")

    def tearDown(self):
        if os.path.exists(self.config_path):
            os.remove(self.config_path)
        os.rmdir(self.tmpdir)

    def test_save_and_load_disabled(self):
        from backend.routes import DisabledRoutesStore
        store = DisabledRoutesStore(self.config_path)
        store.add({"destination": "10.0.0.0/8", "gateway": "192.168.1.1", "interface": "enp8s0", "metric": 100})
        store.save()

        store2 = DisabledRoutesStore(self.config_path)
        store2.load()
        self.assertEqual(len(store2.get_all()), 1)
        self.assertEqual(store2.get_all()[0]["destination"], "10.0.0.0/8")

    def test_remove_disabled(self):
        from backend.routes import DisabledRoutesStore
        store = DisabledRoutesStore(self.config_path)
        store.add({"destination": "10.0.0.0/8", "gateway": "192.168.1.1", "interface": "eth0", "metric": 100})
        store.add({"destination": "172.16.0.0/12", "gateway": "192.168.1.1", "interface": "eth0", "metric": 200})
        store.remove("10.0.0.0/8")
        self.assertEqual(len(store.get_all()), 1)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /home/xchaos/Desktop/networkmnager && python3 -m pytest tests/test_routes.py -v 2>&1 | head -20`
Expected: FAIL

- [ ] **Step 3: Implement route manager**

```python
# backend/routes.py
import json
import os
import subprocess
from backend.privilege import run_privileged


class RouteManager:
    def get_routes(self):
        """Get the full system routing table."""
        routes = []
        try:
            result = subprocess.run(
                ["ip", "-j", "route", "show"],
                capture_output=True, text=True, timeout=5
            )
            if result.returncode == 0 and result.stdout.strip():
                raw = json.loads(result.stdout)
                for r in raw:
                    routes.append({
                        "destination": r.get("dst", "default"),
                        "gateway": r.get("gateway", ""),
                        "interface": r.get("dev", ""),
                        "metric": r.get("metric", 0),
                        "protocol": r.get("protocol", ""),
                        "scope": r.get("scope", ""),
                        "type": r.get("type", ""),
                        "prefsrc": r.get("prefsrc", ""),
                    })
        except (subprocess.TimeoutExpired, FileNotFoundError, json.JSONDecodeError):
            pass
        return routes

    def add_route(self, destination, gateway, interface, metric=100):
        """Add a static route."""
        cmd = ["ip", "route", "add", destination, "via", gateway, "dev", interface, "metric", str(metric)]
        result = run_privileged(cmd)
        return result.returncode == 0

    def delete_route(self, destination, gateway="", interface=""):
        """Delete a route."""
        cmd = ["ip", "route", "del", destination]
        if gateway:
            cmd.extend(["via", gateway])
        if interface:
            cmd.extend(["dev", interface])
        result = run_privileged(cmd)
        return result.returncode == 0

    def get_routes_for_interface(self, iface_name):
        """Get routes associated with a specific interface."""
        return [r for r in self.get_routes() if r["interface"] == iface_name]


class DisabledRoutesStore:
    """Persists disabled routes so they can be re-enabled."""

    def __init__(self, config_path=None):
        if config_path is None:
            config_dir = os.path.expanduser("~/.config/netmanager")
            os.makedirs(config_dir, exist_ok=True)
            config_path = os.path.join(config_dir, "disabled-routes.json")
        self._path = config_path
        self._routes = []
        if os.path.exists(self._path):
            self.load()

    def load(self):
        try:
            with open(self._path) as f:
                self._routes = json.load(f)
        except (json.JSONDecodeError, OSError):
            self._routes = []

    def save(self):
        with open(self._path, "w") as f:
            json.dump(self._routes, f, indent=2)

    def add(self, route_dict):
        self._routes.append(route_dict)

    def remove(self, destination):
        self._routes = [r for r in self._routes if r["destination"] != destination]

    def get_all(self):
        return list(self._routes)
```

- [ ] **Step 4: Run tests**

Run: `cd /home/xchaos/Desktop/networkmnager && python3 -m pytest tests/test_routes.py -v`
Expected: All PASS

- [ ] **Step 5: Commit**

```bash
git add backend/routes.py tests/test_routes.py
git commit -m "feat: route manager with add/delete/disable and persistent disabled routes"
```

---

### Task 10: Backend — Docker Network Info

**Files:**
- Create: `backend/docker_net.py`
- Create: `tests/test_docker_net.py`

- [ ] **Step 1: Write tests for Docker network backend**

```python
# tests/test_docker_net.py
import unittest
import subprocess


def docker_available():
    try:
        result = subprocess.run(["docker", "info"], capture_output=True, text=True, timeout=5)
        return result.returncode == 0
    except FileNotFoundError:
        return False


@unittest.skipUnless(docker_available(), "Docker not available")
class TestDockerNet(unittest.TestCase):
    def setUp(self):
        from backend.docker_net import DockerNetInfo
        self.docker = DockerNetInfo()

    def test_get_networks_returns_list(self):
        networks = self.docker.get_networks()
        self.assertIsInstance(networks, list)

    def test_network_has_fields(self):
        networks = self.docker.get_networks()
        if not networks:
            self.skipTest("No Docker networks found")
        net = networks[0]
        self.assertIn("name", net)
        self.assertIn("id", net)
        self.assertIn("driver", net)
        self.assertIn("subnet", net)

    def test_bridge_network_exists(self):
        networks = self.docker.get_networks()
        names = [n["name"] for n in networks]
        self.assertIn("bridge", names)


class TestDockerNotAvailable(unittest.TestCase):
    def test_is_available_returns_bool(self):
        from backend.docker_net import DockerNetInfo
        docker = DockerNetInfo()
        result = docker.is_available()
        self.assertIsInstance(result, bool)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /home/xchaos/Desktop/networkmnager && python3 -m pytest tests/test_docker_net.py -v 2>&1 | head -20`
Expected: FAIL

- [ ] **Step 3: Implement Docker network backend**

```python
# backend/docker_net.py
import json
import subprocess


class DockerNetInfo:
    def is_available(self):
        """Check if Docker is installed and running."""
        try:
            result = subprocess.run(
                ["docker", "info"],
                capture_output=True, text=True, timeout=5
            )
            return result.returncode == 0
        except FileNotFoundError:
            return False

    def get_networks(self):
        """Get all Docker networks with details."""
        try:
            result = subprocess.run(
                ["docker", "network", "ls", "--format", "{{json .}}"],
                capture_output=True, text=True, timeout=10
            )
            if result.returncode != 0:
                return []

            networks = []
            for line in result.stdout.strip().split("\n"):
                if not line:
                    continue
                raw = json.loads(line)
                detail = self._inspect_network(raw.get("ID", ""))
                networks.append({
                    "name": raw.get("Name", ""),
                    "id": raw.get("ID", ""),
                    "driver": raw.get("Driver", ""),
                    "scope": raw.get("Scope", ""),
                    "subnet": detail.get("subnet", ""),
                    "gateway": detail.get("gateway", ""),
                    "containers": detail.get("containers", []),
                })
            return networks
        except (subprocess.TimeoutExpired, FileNotFoundError, json.JSONDecodeError):
            return []

    def _inspect_network(self, network_id):
        """Get detailed info for a single network."""
        try:
            result = subprocess.run(
                ["docker", "network", "inspect", network_id],
                capture_output=True, text=True, timeout=5
            )
            if result.returncode != 0:
                return {}

            data = json.loads(result.stdout)
            if not data:
                return {}

            net = data[0]
            ipam = net.get("IPAM", {}).get("Config", [])
            subnet = ipam[0].get("Subnet", "") if ipam else ""
            gateway = ipam[0].get("Gateway", "") if ipam else ""

            containers = []
            for cid, cinfo in net.get("Containers", {}).items():
                containers.append({
                    "id": cid[:12],
                    "name": cinfo.get("Name", ""),
                    "ipv4": cinfo.get("IPv4Address", ""),
                    "mac": cinfo.get("MacAddress", ""),
                })

            return {"subnet": subnet, "gateway": gateway, "containers": containers}
        except (subprocess.TimeoutExpired, json.JSONDecodeError):
            return {}
```

- [ ] **Step 4: Run tests**

Run: `cd /home/xchaos/Desktop/networkmnager && python3 -m pytest tests/test_docker_net.py -v`
Expected: All PASS

- [ ] **Step 5: Commit**

```bash
git add backend/docker_net.py tests/test_docker_net.py
git commit -m "feat: Docker network backend with network list and container details"
```

---

### Task 11: UI — Interfaces Section (List + Detail Panel)

**Files:**
- Create: `ui/interfaces.py`

- [ ] **Step 1: Implement the Interfaces section**

```python
# ui/interfaces.py
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Gtk, Adw, GLib

from ui.widgets import InfoCard, StatusBadge, SparklineDrawing, InterfaceListRow
from backend.nm_client import NMClientWrapper
from backend.traffic import TrafficPoller, format_rate, format_bytes


class InterfacesSection:
    """Handles the Interfaces sidebar section."""

    def __init__(self, window):
        self.window = window
        self.nm = NMClientWrapper()
        self.traffic = TrafficPoller()
        self._list_rows = {}
        self._selected_iface = None
        self._detail_widgets = {}
        self._sparklines = {}
        self._list_panel = None
        self._detail_panel = None
        self._refresh_id = None
        self._traffic_id = None

    def show_list(self, panel):
        self._list_panel = panel
        header = Gtk.Label(label="ALL INTERFACES")
        header.set_halign(Gtk.Align.START)
        header.set_margin_start(8)
        header.set_margin_top(8)
        header.add_css_class("dim-label")
        header.add_css_class("caption")
        panel.append(header)

        self._listbox = Gtk.ListBox()
        self._listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self._listbox.add_css_class("navigation-sidebar")
        self._listbox.connect("row-selected", self._on_iface_selected)
        panel.append(self._listbox)

        self._refresh_list()
        self._start_timers()

    def show_detail(self, panel):
        self._detail_panel = panel
        if self._selected_iface:
            self._refresh_detail()
        else:
            label = Gtk.Label(label="Select an interface")
            label.set_vexpand(True)
            panel.append(label)

    def _refresh_list(self):
        devices = self.nm.get_devices()

        # Clear existing rows
        while row := self._listbox.get_first_child():
            self._listbox.remove(row)
        self._list_rows.clear()

        for dev in devices:
            iface_type = dev["type"].capitalize()
            state = dev["state"]
            row_widget = InterfaceListRow(dev["name"], iface_type, state)
            self._listbox.append(row_widget)
            self._list_rows[dev["name"]] = row_widget

        # Re-select if we had a selection
        if self._selected_iface:
            for i in range(len(devices)):
                row = self._listbox.get_row_at_index(i)
                if row and row.get_child().iface_name == self._selected_iface:
                    self._listbox.select_row(row)
                    break

        # Update header bar counts
        up = sum(1 for d in devices if d["state"] == "activated")
        down = sum(1 for d in devices if d["state"] in ("disconnected", "unavailable"))
        idle = sum(1 for d in devices if d["state"] not in ("activated", "disconnected", "unavailable"))
        self.window.update_interface_counts(up, down, idle)

        return True  # Keep timer alive

    def _on_iface_selected(self, listbox, row):
        if row is None:
            return
        child = row.get_child()
        self._selected_iface = child.iface_name
        if self._detail_panel:
            self._refresh_detail()

    def _refresh_detail(self):
        panel = self._detail_panel
        # Clear
        while child := panel.get_first_child():
            panel.remove(child)

        dev = self.nm.get_device(self._selected_iface)
        if dev is None:
            panel.append(Gtk.Label(label="Interface not found"))
            return

        panel.set_margin_start(16)
        panel.set_margin_end(16)
        panel.set_margin_top(12)

        # Header row
        header_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        header_box.set_margin_bottom(12)
        title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        title = Gtk.Label(label=dev["name"])
        title.set_halign(Gtk.Align.START)
        title.add_css_class("title-2")
        subtitle = Gtk.Label(label=f"{dev['type'].capitalize()} — {dev.get('connection_id', '')}")
        subtitle.set_halign(Gtk.Align.START)
        subtitle.add_css_class("dim-label")
        title_box.append(title)
        title_box.append(subtitle)
        header_box.append(title_box)
        title_box.set_hexpand(True)

        badge = StatusBadge(dev["state"])
        state_label = Gtk.Label(label=f" {dev['state'].capitalize()}")
        state_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        state_box.append(badge)
        state_box.append(state_label)
        header_box.append(state_box)
        panel.append(header_box)

        # Tabs (using Gtk.Notebook)
        notebook = Gtk.Notebook()
        notebook.set_vexpand(True)

        # General tab
        general_page = self._build_general_tab(dev)
        notebook.append_page(general_page, Gtk.Label(label="General"))

        # DNS tab
        dns_page = self._build_dns_tab(dev)
        notebook.append_page(dns_page, Gtk.Label(label="DNS"))

        # Routes tab
        routes_page = self._build_routes_tab(dev)
        notebook.append_page(routes_page, Gtk.Label(label="Routes"))

        # Advanced tab
        advanced_page = self._build_advanced_tab(dev)
        notebook.append_page(advanced_page, Gtk.Label(label="Advanced"))

        panel.append(notebook)

        # Action buttons
        btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        btn_box.set_margin_top(12)
        btn_box.set_margin_bottom(12)

        edit_btn = Gtk.Button(label="Edit IP")
        edit_btn.add_css_class("suggested-action")
        edit_btn.connect("clicked", self._on_edit_ip, dev["name"])
        btn_box.append(edit_btn)

        dns_btn = Gtk.Button(label="Edit DNS")
        dns_btn.connect("clicked", self._on_edit_dns, dev["name"])
        btn_box.append(dns_btn)

        toggle_label = "Disable" if dev["state"] == "activated" else "Enable"
        toggle_btn = Gtk.Button(label=toggle_label)
        if dev["state"] == "activated":
            toggle_btn.add_css_class("destructive-action")
        else:
            toggle_btn.add_css_class("suggested-action")
        toggle_btn.connect("clicked", self._on_toggle_iface, dev["name"], dev["state"])
        btn_box.append(toggle_btn)

        panel.append(btn_box)

    def _build_general_tab(self, dev):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_margin_top(12)
        box.set_margin_start(4)
        box.set_margin_end(4)

        # Info cards grid
        grid = Gtk.Grid()
        grid.set_column_spacing(8)
        grid.set_row_spacing(8)
        grid.set_column_homogeneous(True)

        ip_text = ", ".join(dev["ip4_addresses"]) if dev["ip4_addresses"] else "None"
        ip_card = InfoCard("IPv4 Address", ip_text)
        grid.attach(ip_card, 0, 0, 1, 1)

        gw_card = InfoCard("Gateway", dev["gateway"] or "None")
        grid.attach(gw_card, 1, 0, 1, 1)

        dns_text = ", ".join(dev["dns_servers"]) if dev["dns_servers"] else "None"
        dns_card = InfoCard("DNS Servers", dns_text)
        grid.attach(dns_card, 0, 1, 1, 1)

        mac_card = InfoCard("MAC Address", dev["mac"] or "N/A")
        grid.attach(mac_card, 1, 1, 1, 1)

        box.append(grid)

        # Traffic sparkline
        traffic_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        traffic_box.add_css_class("info-card")
        traffic_box.set_margin_top(8)

        traffic_header = Gtk.Label(label="TRAFFIC")
        traffic_header.set_halign(Gtk.Align.START)
        traffic_header.add_css_class("info-card-label")
        traffic_header.add_css_class("caption")
        traffic_box.append(traffic_header)

        self._traffic_rates_label = Gtk.Label(label="▲ 0 B/s  ▼ 0 B/s")
        self._traffic_rates_label.set_halign(Gtk.Align.START)
        traffic_box.append(self._traffic_rates_label)

        sparkline = SparklineDrawing()
        self._sparklines[dev["name"]] = sparkline
        traffic_box.append(sparkline)
        box.append(traffic_box)

        return box

    def _build_dns_tab(self, dev):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_margin_top(12)
        box.set_margin_start(4)

        if dev["dns_servers"]:
            for i, server in enumerate(dev["dns_servers"]):
                row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                row.set_margin_bottom(4)
                label = Gtk.Label(label=f"Server {i+1}: {server}")
                label.set_halign(Gtk.Align.START)
                label.set_selectable(True)
                row.append(label)
                box.append(row)
        else:
            box.append(Gtk.Label(label="No DNS servers configured for this interface"))

        return box

    def _build_routes_tab(self, dev):
        from backend.routes import RouteManager
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_margin_top(12)
        box.set_margin_start(4)

        mgr = RouteManager()
        routes = mgr.get_routes_for_interface(dev["name"])

        if not routes:
            box.append(Gtk.Label(label="No routes for this interface"))
            return box

        # Simple list
        for r in routes:
            row_text = f"{r['destination']}  via {r['gateway'] or 'direct'}  metric {r['metric']}"
            row = Gtk.Label(label=row_text)
            row.set_halign(Gtk.Align.START)
            row.set_selectable(True)
            row.set_margin_bottom(4)
            box.append(row)

        return box

    def _build_advanced_tab(self, dev):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_margin_top(12)
        box.set_margin_start(4)

        fields = [
            ("Driver", dev.get("driver", "N/A")),
            ("MTU", str(dev.get("mtu", 0))),
            ("MAC Address", dev.get("mac", "N/A")),
            ("Type", dev.get("type", "unknown")),
            ("State", dev.get("state", "unknown")),
        ]
        for label, value in fields:
            card = InfoCard(label, value)
            box.append(card)

        return box

    def _on_edit_ip(self, button, iface_name):
        dialog = Adw.MessageDialog(
            transient_for=self.window,
            heading="Edit IP Address",
            body=f"Edit IP settings for {iface_name}.\nUse nmcli or NetworkManager settings for now.",
        )
        dialog.add_response("close", "Close")
        dialog.present()

    def _on_edit_dns(self, button, iface_name):
        dialog = Adw.MessageDialog(
            transient_for=self.window,
            heading="Edit DNS",
            body=f"Edit DNS settings for {iface_name}.\nUse nmcli or NetworkManager settings for now.",
        )
        dialog.add_response("close", "Close")
        dialog.present()

    def _on_toggle_iface(self, button, iface_name, current_state):
        import subprocess
        if current_state == "activated":
            subprocess.Popen(["nmcli", "device", "disconnect", iface_name])
        else:
            subprocess.Popen(["nmcli", "device", "connect", iface_name])
        GLib.timeout_add(1000, self._refresh_after_toggle)

    def _refresh_after_toggle(self):
        self._refresh_list()
        if self._selected_iface:
            self._refresh_detail()
        return False

    def _update_traffic(self):
        rates = self.traffic.calc_rates()
        # Update header bar total
        total_rx = sum(r["rx_rate"] for r in rates.values())
        total_tx = sum(r["tx_rate"] for r in rates.values())
        self.window.update_traffic(f"▲ {format_rate(total_tx)}  ▼ {format_rate(total_rx)}")

        # Update sparkline for selected interface
        if self._selected_iface and self._selected_iface in rates:
            r = rates[self._selected_iface]
            sparkline = self._sparklines.get(self._selected_iface)
            if sparkline:
                sparkline.add_point(r["tx_rate"] + r["rx_rate"])
            if hasattr(self, '_traffic_rates_label'):
                self._traffic_rates_label.set_label(
                    f"▲ {format_rate(r['tx_rate'])}  ▼ {format_rate(r['rx_rate'])}"
                )

        return True

    def _start_timers(self):
        if self._refresh_id is None:
            self._refresh_id = GLib.timeout_add_seconds(5, self._refresh_list)
        if self._traffic_id is None:
            self._traffic_id = GLib.timeout_add_seconds(1, self._update_traffic)

    def stop_timers(self):
        if self._refresh_id:
            GLib.source_remove(self._refresh_id)
            self._refresh_id = None
        if self._traffic_id:
            GLib.source_remove(self._traffic_id)
            self._traffic_id = None
```

- [ ] **Step 2: Wire it into the main app**

Update `netmanager.py` to register the Interfaces section:

Add after `win = NetManagerWindow(application=self)`:

```python
        # Register sections
        from ui.interfaces import InterfacesSection
        interfaces = InterfacesSection(win)
        win.register_section("Interfaces", interfaces)
```

- [ ] **Step 3: Run the app and verify Interfaces section works**

Run: `cd /home/xchaos/Desktop/networkmnager && python3 netmanager.py`
Expected: App launches, Interfaces section shows all interfaces in the list panel. Clicking an interface shows its details with IP, gateway, DNS, MAC. Traffic sparkline updates. Enable/Disable buttons work.

- [ ] **Step 4: Commit**

```bash
git add ui/interfaces.py netmanager.py
git commit -m "feat: Interfaces section with list, detail tabs, traffic sparkline, and toggle"
```

---

### Task 12: UI — WiFi Section

**Files:**
- Create: `ui/wifi.py`

- [ ] **Step 1: Implement WiFi section**

```python
# ui/wifi.py
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Gtk, Adw, GLib

from backend.nm_client import NMClientWrapper


class WiFiSection:
    def __init__(self, window):
        self.window = window
        self.nm = NMClientWrapper()
        self._list_panel = None
        self._detail_panel = None
        self._selected_ap = None

    def show_list(self, panel):
        self._list_panel = panel

        header_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        header_box.set_margin_start(8)
        header_box.set_margin_top(8)
        header_box.set_margin_end(8)

        header = Gtk.Label(label="WIFI NETWORKS")
        header.set_halign(Gtk.Align.START)
        header.set_hexpand(True)
        header.add_css_class("dim-label")
        header.add_css_class("caption")
        header_box.append(header)

        scan_btn = Gtk.Button(label="Scan")
        scan_btn.add_css_class("flat")
        scan_btn.connect("clicked", self._on_scan)
        header_box.append(scan_btn)
        panel.append(header_box)

        self._listbox = Gtk.ListBox()
        self._listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self._listbox.add_css_class("navigation-sidebar")
        self._listbox.connect("row-selected", self._on_ap_selected)
        panel.append(self._listbox)

        self._refresh_ap_list()

    def show_detail(self, panel):
        self._detail_panel = panel
        if self._selected_ap:
            self._show_ap_detail()
        else:
            label = Gtk.Label(label="Scan and select a network")
            label.set_vexpand(True)
            panel.append(label)

    def _refresh_ap_list(self):
        while row := self._listbox.get_first_child():
            self._listbox.remove(row)

        aps = self.nm.get_wifi_access_points()
        # Sort by signal strength
        aps.sort(key=lambda a: a["strength"], reverse=True)
        # Deduplicate by SSID (keep strongest)
        seen = set()
        unique_aps = []
        for ap in aps:
            if ap["ssid"] not in seen:
                seen.add(ap["ssid"])
                unique_aps.append(ap)

        for ap in unique_aps:
            row = self._build_ap_row(ap)
            self._listbox.append(row)

    def _build_ap_row(self, ap):
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        box.set_margin_start(8)
        box.set_margin_end(8)
        box.set_margin_top(4)
        box.set_margin_bottom(4)
        box.ap_data = ap

        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        left.set_hexpand(True)
        name = Gtk.Label(label=ap["ssid"])
        name.set_halign(Gtk.Align.START)
        left.append(name)

        security = "Open" if ap["rsn_flags"] == "none" and ap["wpa_flags"] == "none" else "Secured"
        freq = f"{ap['frequency']} MHz"
        detail = Gtk.Label(label=f"{security} · {freq}")
        detail.set_halign(Gtk.Align.START)
        detail.add_css_class("dim-label")
        detail.add_css_class("caption")
        left.append(detail)
        box.append(left)

        # Signal strength bar
        strength = ap["strength"]
        bars = "▂▄▆█" if strength > 75 else "▂▄▆" if strength > 50 else "▂▄" if strength > 25 else "▂"
        signal_label = Gtk.Label(label=bars)
        signal_label.add_css_class("status-up" if strength > 50 else "status-idle")
        box.append(signal_label)

        return box

    def _on_ap_selected(self, listbox, row):
        if row is None:
            return
        child = row.get_child()
        self._selected_ap = child.ap_data
        if self._detail_panel:
            self._show_ap_detail()

    def _show_ap_detail(self):
        panel = self._detail_panel
        while child := panel.get_first_child():
            panel.remove(child)

        ap = self._selected_ap
        panel.set_margin_start(16)
        panel.set_margin_end(16)
        panel.set_margin_top(12)

        title = Gtk.Label(label=ap["ssid"])
        title.set_halign(Gtk.Align.START)
        title.add_css_class("title-2")
        panel.append(title)

        from ui.widgets import InfoCard
        grid = Gtk.Grid()
        grid.set_column_spacing(8)
        grid.set_row_spacing(8)
        grid.set_column_homogeneous(True)
        grid.set_margin_top(12)

        grid.attach(InfoCard("Signal Strength", f"{ap['strength']}%"), 0, 0, 1, 1)
        grid.attach(InfoCard("Frequency", f"{ap['frequency']} MHz"), 1, 0, 1, 1)
        grid.attach(InfoCard("BSSID", ap["bssid"]), 0, 1, 1, 1)

        security = "Open" if ap["rsn_flags"] == "none" and ap["wpa_flags"] == "none" else "WPA/WPA2"
        grid.attach(InfoCard("Security", security), 1, 1, 1, 1)
        panel.append(grid)

        # Connect button
        btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        btn_box.set_margin_top(16)

        connect_btn = Gtk.Button(label="Connect")
        connect_btn.add_css_class("suggested-action")
        connect_btn.connect("clicked", self._on_connect, ap)
        btn_box.append(connect_btn)

        panel.append(btn_box)

    def _on_scan(self, button):
        self.nm.request_wifi_scan()
        GLib.timeout_add(3000, self._scan_done)
        button.set_sensitive(False)
        button.set_label("Scanning...")
        self._scan_button = button

    def _scan_done(self):
        self._refresh_ap_list()
        if hasattr(self, '_scan_button'):
            self._scan_button.set_sensitive(True)
            self._scan_button.set_label("Scan")
        return False

    def _on_connect(self, button, ap):
        import subprocess
        subprocess.Popen(["nmcli", "device", "wifi", "connect", ap["bssid"]])
```

- [ ] **Step 2: Register WiFi section in netmanager.py**

Add after the Interfaces registration:

```python
        from ui.wifi import WiFiSection
        wifi = WiFiSection(win)
        win.register_section("WiFi", wifi)
```

- [ ] **Step 3: Run and verify**

Run: `cd /home/xchaos/Desktop/networkmnager && python3 netmanager.py`
Expected: WiFi section shows available networks with signal strength. Scan button triggers a new scan.

- [ ] **Step 4: Commit**

```bash
git add ui/wifi.py netmanager.py
git commit -m "feat: WiFi section with scan, AP list, signal strength, and connect"
```

---

### Task 13: UI — VPN Section

**Files:**
- Create: `ui/vpn.py`

- [ ] **Step 1: Implement VPN section**

```python
# ui/vpn.py
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Gtk, Adw, GLib
import subprocess

from backend.nm_client import NMClientWrapper
from ui.widgets import InfoCard, StatusBadge


class VPNSection:
    def __init__(self, window):
        self.window = window
        self.nm = NMClientWrapper()
        self._list_panel = None
        self._detail_panel = None
        self._selected_vpn = None

    def show_list(self, panel):
        self._list_panel = panel

        header = Gtk.Label(label="VPN CONNECTIONS")
        header.set_halign(Gtk.Align.START)
        header.set_margin_start(8)
        header.set_margin_top(8)
        header.add_css_class("dim-label")
        header.add_css_class("caption")
        panel.append(header)

        self._listbox = Gtk.ListBox()
        self._listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self._listbox.add_css_class("navigation-sidebar")
        self._listbox.connect("row-selected", self._on_vpn_selected)
        panel.append(self._listbox)

        self._refresh_list()

    def show_detail(self, panel):
        self._detail_panel = panel
        if self._selected_vpn:
            self._show_detail()
        else:
            label = Gtk.Label(label="Select a VPN connection")
            label.set_vexpand(True)
            panel.append(label)

    def _refresh_list(self):
        while row := self._listbox.get_first_child():
            self._listbox.remove(row)

        # NM VPN/WireGuard devices
        devices = self.nm.get_devices()
        vpn_devices = [d for d in devices if d["type"] in ("wireguard", "tun")]

        for dev in vpn_devices:
            row = self._build_vpn_row(dev["name"], dev["type"].capitalize(), dev["state"], "nm", dev)
            self._listbox.append(row)

        # Tailscale
        ts = self._get_tailscale_status()
        if ts is not None:
            state = "activated" if ts.get("online", False) else "disconnected"
            row = self._build_vpn_row("Tailscale", "Tailscale", state, "tailscale", ts)
            self._listbox.append(row)

    def _build_vpn_row(self, name, vpn_type, state, source, data):
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        box.set_margin_start(8)
        box.set_margin_end(8)
        box.set_margin_top(4)
        box.set_margin_bottom(4)
        box.vpn_data = {"name": name, "type": vpn_type, "state": state, "source": source, "raw": data}

        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        left.set_hexpand(True)
        name_label = Gtk.Label(label=name)
        name_label.set_halign(Gtk.Align.START)
        left.append(name_label)

        type_label = Gtk.Label(label=vpn_type)
        type_label.set_halign(Gtk.Align.START)
        type_label.add_css_class("dim-label")
        type_label.add_css_class("caption")
        left.append(type_label)
        box.append(left)

        badge = StatusBadge(state)
        box.append(badge)
        return box

    def _on_vpn_selected(self, listbox, row):
        if row is None:
            return
        child = row.get_child()
        self._selected_vpn = child.vpn_data
        if self._detail_panel:
            self._show_detail()

    def _show_detail(self):
        panel = self._detail_panel
        while child := panel.get_first_child():
            panel.remove(child)

        vpn = self._selected_vpn
        panel.set_margin_start(16)
        panel.set_margin_end(16)
        panel.set_margin_top(12)

        title = Gtk.Label(label=vpn["name"])
        title.set_halign(Gtk.Align.START)
        title.add_css_class("title-2")
        panel.append(title)

        subtitle = Gtk.Label(label=vpn["type"])
        subtitle.set_halign(Gtk.Align.START)
        subtitle.add_css_class("dim-label")
        panel.append(subtitle)

        grid = Gtk.Grid()
        grid.set_column_spacing(8)
        grid.set_row_spacing(8)
        grid.set_column_homogeneous(True)
        grid.set_margin_top(12)

        if vpn["source"] == "nm":
            raw = vpn["raw"]
            ip_text = ", ".join(raw.get("ip4_addresses", [])) or "None"
            grid.attach(InfoCard("IP Address", ip_text), 0, 0, 1, 1)
            grid.attach(InfoCard("State", raw.get("state", "unknown")), 1, 0, 1, 1)
            grid.attach(InfoCard("Driver", raw.get("driver", "N/A")), 0, 1, 1, 1)
            grid.attach(InfoCard("MTU", str(raw.get("mtu", 0))), 1, 1, 1, 1)
        elif vpn["source"] == "tailscale":
            raw = vpn["raw"]
            grid.attach(InfoCard("Status", "Online" if raw.get("online") else "Offline"), 0, 0, 1, 1)
            grid.attach(InfoCard("Hostname", raw.get("hostname", "N/A")), 1, 0, 1, 1)
            if raw.get("ip"):
                grid.attach(InfoCard("IP Address", raw["ip"]), 0, 1, 1, 1)

        panel.append(grid)

        # Toggle button
        btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        btn_box.set_margin_top(16)

        if vpn["state"] == "activated":
            btn = Gtk.Button(label="Disconnect")
            btn.add_css_class("destructive-action")
        else:
            btn = Gtk.Button(label="Connect")
            btn.add_css_class("suggested-action")
        btn.connect("clicked", self._on_toggle, vpn)
        btn_box.append(btn)
        panel.append(btn_box)

    def _on_toggle(self, button, vpn):
        if vpn["source"] == "nm":
            if vpn["state"] == "activated":
                subprocess.Popen(["nmcli", "device", "disconnect", vpn["name"]])
            else:
                subprocess.Popen(["nmcli", "device", "connect", vpn["name"]])
        elif vpn["source"] == "tailscale":
            if vpn["state"] == "activated":
                subprocess.Popen(["tailscale", "down"])
            else:
                subprocess.Popen(["tailscale", "up"])
        GLib.timeout_add(2000, self._refresh_list)

    def _get_tailscale_status(self):
        try:
            result = subprocess.run(
                ["tailscale", "status", "--json"],
                capture_output=True, text=True, timeout=5
            )
            if result.returncode == 0:
                import json
                data = json.loads(result.stdout)
                self_node = data.get("Self", {})
                return {
                    "online": self_node.get("Online", False),
                    "hostname": self_node.get("HostName", ""),
                    "ip": self_node.get("TailscaleIPs", [""])[0] if self_node.get("TailscaleIPs") else "",
                }
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pass
        return None
```

- [ ] **Step 2: Register VPN section in netmanager.py**

Add after WiFi registration:

```python
        from ui.vpn import VPNSection
        vpn = VPNSection(win)
        win.register_section("VPN", vpn)
```

- [ ] **Step 3: Run and verify**

Run: `cd /home/xchaos/Desktop/networkmnager && python3 netmanager.py`
Expected: VPN section shows guild-vpn (WireGuard), tailscale0, and Tailscale with status and details.

- [ ] **Step 4: Commit**

```bash
git add ui/vpn.py netmanager.py
git commit -m "feat: VPN section with NM WireGuard and Tailscale support"
```

---

### Task 14: UI — Docker Section

**Files:**
- Create: `ui/docker_section.py`

- [ ] **Step 1: Implement Docker section**

```python
# ui/docker_section.py
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Gtk, Adw

from backend.docker_net import DockerNetInfo
from ui.widgets import InfoCard, StatusBadge


class DockerSection:
    def __init__(self, window):
        self.window = window
        self.docker = DockerNetInfo()
        self._list_panel = None
        self._detail_panel = None
        self._selected_net = None

    def show_list(self, panel):
        self._list_panel = panel

        if not self.docker.is_available():
            msg = Gtk.Label(label="Docker is not available")
            msg.set_margin_top(20)
            panel.append(msg)
            return

        header = Gtk.Label(label="DOCKER NETWORKS")
        header.set_halign(Gtk.Align.START)
        header.set_margin_start(8)
        header.set_margin_top(8)
        header.add_css_class("dim-label")
        header.add_css_class("caption")
        panel.append(header)

        self._listbox = Gtk.ListBox()
        self._listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self._listbox.add_css_class("navigation-sidebar")
        self._listbox.connect("row-selected", self._on_net_selected)
        panel.append(self._listbox)

        self._refresh_list()

    def show_detail(self, panel):
        self._detail_panel = panel
        if not self.docker.is_available():
            return
        if self._selected_net:
            self._show_detail()
        else:
            label = Gtk.Label(label="Select a Docker network")
            label.set_vexpand(True)
            panel.append(label)

    def _refresh_list(self):
        while row := self._listbox.get_first_child():
            self._listbox.remove(row)

        networks = self.docker.get_networks()
        for net in networks:
            row = self._build_row(net)
            self._listbox.append(row)

    def _build_row(self, net):
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        box.set_margin_start(8)
        box.set_margin_end(8)
        box.set_margin_top(4)
        box.set_margin_bottom(4)
        box.net_data = net

        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        left.set_hexpand(True)
        name = Gtk.Label(label=net["name"])
        name.set_halign(Gtk.Align.START)
        left.append(name)

        detail = Gtk.Label(label=f"{net['driver']} · {net['subnet'] or 'no subnet'}")
        detail.set_halign(Gtk.Align.START)
        detail.add_css_class("dim-label")
        detail.add_css_class("caption")
        left.append(detail)
        box.append(left)

        container_count = len(net.get("containers", []))
        if container_count > 0:
            count = Gtk.Label(label=str(container_count))
            count.add_css_class("status-up")
            box.append(count)

        return box

    def _on_net_selected(self, listbox, row):
        if row is None:
            return
        self._selected_net = row.get_child().net_data
        if self._detail_panel:
            self._show_detail()

    def _show_detail(self):
        panel = self._detail_panel
        while child := panel.get_first_child():
            panel.remove(child)

        net = self._selected_net
        panel.set_margin_start(16)
        panel.set_margin_end(16)
        panel.set_margin_top(12)

        title = Gtk.Label(label=net["name"])
        title.set_halign(Gtk.Align.START)
        title.add_css_class("title-2")
        panel.append(title)

        grid = Gtk.Grid()
        grid.set_column_spacing(8)
        grid.set_row_spacing(8)
        grid.set_column_homogeneous(True)
        grid.set_margin_top(12)

        grid.attach(InfoCard("Driver", net["driver"]), 0, 0, 1, 1)
        grid.attach(InfoCard("Scope", net.get("scope", "")), 1, 0, 1, 1)
        grid.attach(InfoCard("Subnet", net["subnet"] or "None"), 0, 1, 1, 1)
        grid.attach(InfoCard("Gateway", net["gateway"] or "None"), 1, 1, 1, 1)
        panel.append(grid)

        # Containers
        containers = net.get("containers", [])
        if containers:
            container_header = Gtk.Label(label="CONTAINERS")
            container_header.set_halign(Gtk.Align.START)
            container_header.set_margin_top(16)
            container_header.add_css_class("dim-label")
            container_header.add_css_class("caption")
            panel.append(container_header)

            for c in containers:
                row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                row.set_margin_top(4)
                row.append(Gtk.Label(label=c["name"] or c["id"]))
                ip_label = Gtk.Label(label=c["ipv4"])
                ip_label.add_css_class("dim-label")
                ip_label.set_selectable(True)
                row.append(ip_label)
                panel.append(row)
```

- [ ] **Step 2: Register Docker section in netmanager.py**

Add after VPN registration:

```python
        from ui.docker_section import DockerSection
        docker = DockerSection(win)
        win.register_section("Docker", docker)
```

- [ ] **Step 3: Run and verify**

Run: `cd /home/xchaos/Desktop/networkmnager && python3 netmanager.py`
Expected: Docker section shows networks with containers and subnet info.

- [ ] **Step 4: Commit**

```bash
git add ui/docker_section.py netmanager.py
git commit -m "feat: Docker section with network list, containers, and subnet info"
```

---

### Task 15: UI — Monitor Section (Traffic + Connections)

**Files:**
- Create: `ui/monitor.py`

- [ ] **Step 1: Implement Monitor section**

```python
# ui/monitor.py
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Gtk, Adw, GLib

from backend.traffic import TrafficPoller, format_rate, format_bytes
from backend.conntrack import ConntrackReader, reverse_dns
from ui.widgets import SparklineDrawing


class MonitorSection:
    def __init__(self, window):
        self.window = window
        self.traffic = TrafficPoller()
        self.conntrack = ConntrackReader()
        self._detail_panel = None
        self._list_panel = None
        self._traffic_id = None
        self._conntrack_id = None
        self._sparklines = {}
        self._tab = "traffic"  # "traffic" or "connections"

    def show_list(self, panel):
        self._list_panel = panel

        header = Gtk.Label(label="MONITOR")
        header.set_halign(Gtk.Align.START)
        header.set_margin_start(8)
        header.set_margin_top(8)
        header.add_css_class("dim-label")
        header.add_css_class("caption")
        panel.append(header)

        self._listbox = Gtk.ListBox()
        self._listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self._listbox.add_css_class("navigation-sidebar")
        self._listbox.connect("row-selected", self._on_tab_selected)

        for tab_name in ("Traffic Stats", "Connection Tracker"):
            label = Gtk.Label(label=tab_name)
            label.set_halign(Gtk.Align.START)
            label.set_margin_start(8)
            label.set_margin_top(6)
            label.set_margin_bottom(6)
            label.tab_name = tab_name
            self._listbox.append(label)

        panel.append(self._listbox)

    def show_detail(self, panel):
        self._detail_panel = panel
        self._show_traffic()
        self._start_timers()

    def _on_tab_selected(self, listbox, row):
        if row is None:
            return
        child = row.get_child()
        if child.tab_name == "Traffic Stats":
            self._tab = "traffic"
            self._show_traffic()
        else:
            self._tab = "connections"
            self._show_connections()

    def _show_traffic(self):
        panel = self._detail_panel
        if panel is None:
            return
        while child := panel.get_first_child():
            panel.remove(child)

        panel.set_margin_start(16)
        panel.set_margin_end(16)
        panel.set_margin_top(12)

        title = Gtk.Label(label="Traffic Stats")
        title.set_halign(Gtk.Align.START)
        title.add_css_class("title-2")
        panel.append(title)

        self._traffic_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self._traffic_box.set_margin_top(12)
        panel.append(self._traffic_box)

        self._update_traffic()

    def _update_traffic(self):
        if self._tab != "traffic" or self._traffic_box is None:
            return True

        rates = self.traffic.calc_rates()
        # Clear
        while child := self._traffic_box.get_first_child():
            self._traffic_box.remove(child)

        for iface, data in sorted(rates.items()):
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            row.set_margin_bottom(4)

            name = Gtk.Label(label=iface)
            name.set_size_request(120, -1)
            name.set_halign(Gtk.Align.START)
            row.append(name)

            tx = Gtk.Label(label=f"▲ {format_rate(data['tx_rate'])}")
            tx.set_size_request(100, -1)
            tx.add_css_class("status-up")
            row.append(tx)

            rx = Gtk.Label(label=f"▼ {format_rate(data['rx_rate'])}")
            rx.set_size_request(100, -1)
            row.append(rx)

            self._traffic_box.append(row)

            # Sparkline per interface
            if iface not in self._sparklines:
                self._sparklines[iface] = SparklineDrawing()
            sparkline = self._sparklines[iface]
            sparkline.add_point(data["tx_rate"] + data["rx_rate"])
            self._traffic_box.append(sparkline)

        return True

    def _show_connections(self):
        panel = self._detail_panel
        if panel is None:
            return
        while child := panel.get_first_child():
            panel.remove(child)

        panel.set_margin_start(16)
        panel.set_margin_end(16)
        panel.set_margin_top(12)

        title = Gtk.Label(label="Connection Tracker")
        title.set_halign(Gtk.Align.START)
        title.add_css_class("title-2")
        panel.append(title)

        # Filter/search
        search = Gtk.SearchEntry()
        search.set_placeholder_text("Filter connections...")
        search.set_margin_top(8)
        search.connect("search-changed", self._on_filter_changed)
        panel.append(search)
        self._filter_text = ""

        # Scrollable connection list
        scroll = Gtk.ScrolledWindow()
        scroll.set_vexpand(True)
        scroll.set_margin_top(8)

        self._conn_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        scroll.set_child(self._conn_box)
        panel.append(scroll)

        self._update_connections()

    def _on_filter_changed(self, search_entry):
        self._filter_text = search_entry.get_text().lower()
        self._update_connections()

    def _update_connections(self):
        if self._tab != "connections" or not hasattr(self, '_conn_box'):
            return True

        while child := self._conn_box.get_first_child():
            self._conn_box.remove(child)

        entries = self.conntrack.read()

        for entry in entries:
            hostname = reverse_dns(entry["dst"])
            line = f"{entry['protocol'].upper()} {entry['src']}:{entry['sport']} → {hostname}:{entry['dport']}"
            if entry.get("tx_bytes") or entry.get("rx_bytes"):
                line += f"  ▲{format_bytes(entry['tx_bytes'])} ▼{format_bytes(entry['rx_bytes'])}"

            if self._filter_text and self._filter_text not in line.lower():
                continue

            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            row.set_margin_start(4)
            row.set_margin_end(4)

            label = Gtk.Label(label=line)
            label.set_halign(Gtk.Align.START)
            label.set_hexpand(True)
            label.set_selectable(True)
            label.add_css_class("caption")
            row.append(label)

            block_btn = Gtk.Button(label="Block")
            block_btn.add_css_class("destructive-action")
            block_btn.add_css_class("flat")
            block_btn.connect("clicked", self._on_block, entry["dst"])
            row.append(block_btn)

            self._conn_box.append(row)

        if not self._conn_box.get_first_child():
            msg = "No connections found"
            if not entries:
                msg = "Cannot read conntrack. Enable nf_conntrack_acct in Settings."
            self._conn_box.append(Gtk.Label(label=msg))

        return True

    def _on_block(self, button, ip):
        from backend.firewall import FirewallManager
        mgr = FirewallManager()
        mgr.block_ip(ip)
        self._update_connections()

    def _start_timers(self):
        if self._traffic_id is None:
            self._traffic_id = GLib.timeout_add_seconds(1, self._update_traffic)
        if self._conntrack_id is None:
            self._conntrack_id = GLib.timeout_add_seconds(2, self._update_connections)

    def stop_timers(self):
        if self._traffic_id:
            GLib.source_remove(self._traffic_id)
            self._traffic_id = None
        if self._conntrack_id:
            GLib.source_remove(self._conntrack_id)
            self._conntrack_id = None
```

- [ ] **Step 2: Register Monitor section in netmanager.py**

Add after Docker registration:

```python
        from ui.monitor import MonitorSection
        monitor = MonitorSection(win)
        win.register_section("Monitor", monitor)
```

- [ ] **Step 3: Run and verify**

Run: `cd /home/xchaos/Desktop/networkmnager && python3 netmanager.py`
Expected: Monitor section shows two sub-tabs. Traffic Stats shows per-interface bandwidth with sparklines. Connection Tracker shows active connections (if conntrack readable) with Block buttons.

- [ ] **Step 4: Commit**

```bash
git add ui/monitor.py netmanager.py
git commit -m "feat: Monitor section with real-time traffic stats and connection tracker"
```

---

### Task 16: UI — Ports & Processes Section

**Files:**
- Create: `ui/ports.py`

- [ ] **Step 1: Implement Ports section**

```python
# ui/ports.py
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Gtk, Adw, GLib
import subprocess
import signal

from backend.ports import PortScanner


class PortsSection:
    def __init__(self, window):
        self.window = window
        self.scanner = PortScanner()
        self._list_panel = None
        self._detail_panel = None
        self._tab = "listening"
        self._refresh_id = None
        self._filter_text = ""

    def show_list(self, panel):
        self._list_panel = panel

        header = Gtk.Label(label="PORTS & PROCESSES")
        header.set_halign(Gtk.Align.START)
        header.set_margin_start(8)
        header.set_margin_top(8)
        header.add_css_class("dim-label")
        header.add_css_class("caption")
        panel.append(header)

        self._listbox = Gtk.ListBox()
        self._listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self._listbox.add_css_class("navigation-sidebar")
        self._listbox.connect("row-selected", self._on_tab_selected)

        for name in ("Listening Ports", "Active Connections"):
            label = Gtk.Label(label=name)
            label.set_halign(Gtk.Align.START)
            label.set_margin_start(8)
            label.set_margin_top(6)
            label.set_margin_bottom(6)
            label.tab_name = name
            self._listbox.append(label)

        panel.append(self._listbox)

    def show_detail(self, panel):
        self._detail_panel = panel
        self._show_listening()
        self._start_timer()

    def _on_tab_selected(self, listbox, row):
        if row is None:
            return
        child = row.get_child()
        if child.tab_name == "Listening Ports":
            self._tab = "listening"
            self._show_listening()
        else:
            self._tab = "established"
            self._show_established()

    def _show_listening(self):
        panel = self._detail_panel
        if panel is None:
            return
        while child := panel.get_first_child():
            panel.remove(child)

        panel.set_margin_start(16)
        panel.set_margin_end(16)
        panel.set_margin_top(12)

        title = Gtk.Label(label="Listening Ports")
        title.set_halign(Gtk.Align.START)
        title.add_css_class("title-2")
        panel.append(title)

        search = Gtk.SearchEntry()
        search.set_placeholder_text("Filter by port, process...")
        search.set_margin_top(8)
        search.connect("search-changed", self._on_filter)
        panel.append(search)

        scroll = Gtk.ScrolledWindow()
        scroll.set_vexpand(True)
        scroll.set_margin_top(8)

        self._port_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        scroll.set_child(self._port_box)
        panel.append(scroll)

        self._update_listening()

    def _show_established(self):
        panel = self._detail_panel
        if panel is None:
            return
        while child := panel.get_first_child():
            panel.remove(child)

        panel.set_margin_start(16)
        panel.set_margin_end(16)
        panel.set_margin_top(12)

        title = Gtk.Label(label="Active Connections")
        title.set_halign(Gtk.Align.START)
        title.add_css_class("title-2")
        panel.append(title)

        search = Gtk.SearchEntry()
        search.set_placeholder_text("Filter...")
        search.set_margin_top(8)
        search.connect("search-changed", self._on_filter)
        panel.append(search)

        scroll = Gtk.ScrolledWindow()
        scroll.set_vexpand(True)
        scroll.set_margin_top(8)

        self._port_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        scroll.set_child(self._port_box)
        panel.append(scroll)

        self._update_established()

    def _on_filter(self, search_entry):
        self._filter_text = search_entry.get_text().lower()
        if self._tab == "listening":
            self._update_listening()
        else:
            self._update_established()

    def _update_listening(self):
        if self._tab != "listening" or not hasattr(self, '_port_box'):
            return True

        while child := self._port_box.get_first_child():
            self._port_box.remove(child)

        entries = self.scanner.get_listening()
        for entry in entries:
            line = f"{entry['protocol'].upper():4} {entry['local_address']}:{entry['local_port']}"
            if entry['process']:
                line += f"  [{entry['process']} pid={entry['pid']}]"

            if self._filter_text and self._filter_text not in line.lower():
                continue

            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            label = Gtk.Label(label=line)
            label.set_halign(Gtk.Align.START)
            label.set_hexpand(True)
            label.set_selectable(True)
            label.add_css_class("caption")
            row.append(label)

            if entry['pid'] > 0:
                kill_btn = Gtk.Button(label="Kill")
                kill_btn.add_css_class("destructive-action")
                kill_btn.add_css_class("flat")
                kill_btn.connect("clicked", self._on_kill, entry['pid'])
                row.append(kill_btn)

            block_btn = Gtk.Button(label="Block Port")
            block_btn.add_css_class("flat")
            block_btn.connect("clicked", self._on_block_port, entry['local_port'], entry['protocol'])
            row.append(block_btn)

            self._port_box.append(row)

        return True

    def _update_established(self):
        if self._tab != "established" or not hasattr(self, '_port_box'):
            return True

        while child := self._port_box.get_first_child():
            self._port_box.remove(child)

        entries = self.scanner.get_established()
        for entry in entries:
            remote = f"{entry.get('remote_address', '?')}:{entry.get('remote_port', '?')}"
            line = f"{entry['protocol'].upper():4} :{entry['local_port']} → {remote}"
            if entry['process']:
                line += f"  [{entry['process']}]"

            if self._filter_text and self._filter_text not in line.lower():
                continue

            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            label = Gtk.Label(label=line)
            label.set_halign(Gtk.Align.START)
            label.set_hexpand(True)
            label.set_selectable(True)
            label.add_css_class("caption")
            row.append(label)

            if entry.get('remote_address'):
                block_btn = Gtk.Button(label="Block")
                block_btn.add_css_class("destructive-action")
                block_btn.add_css_class("flat")
                block_btn.connect("clicked", self._on_block_host, entry['remote_address'])
                row.append(block_btn)

            if entry['pid'] > 0:
                kill_btn = Gtk.Button(label="Kill")
                kill_btn.add_css_class("flat")
                kill_btn.connect("clicked", self._on_kill, entry['pid'])
                row.append(kill_btn)

            self._port_box.append(row)

        return True

    def _on_kill(self, button, pid):
        try:
            import os
            os.kill(pid, signal.SIGTERM)
        except PermissionError:
            from backend.privilege import run_privileged
            run_privileged(["kill", str(pid)])

    def _on_block_port(self, button, port, protocol):
        from backend.privilege import run_privileged
        run_privileged(["nft", "add", "rule", "inet", "netmanager", "blocked",
                        protocol, "dport", str(port), "drop"])

    def _on_block_host(self, button, ip):
        from backend.firewall import FirewallManager
        mgr = FirewallManager()
        mgr.block_ip(ip)

    def _start_timer(self):
        if self._refresh_id is None:
            self._refresh_id = GLib.timeout_add_seconds(3, self._tick)

    def _tick(self):
        if self._tab == "listening":
            self._update_listening()
        else:
            self._update_established()
        return True

    def stop_timers(self):
        if self._refresh_id:
            GLib.source_remove(self._refresh_id)
            self._refresh_id = None
```

- [ ] **Step 2: Register Ports section in netmanager.py**

Add after Monitor registration:

```python
        from ui.ports import PortsSection
        ports = PortsSection(win)
        win.register_section("Ports", ports)
```

- [ ] **Step 3: Run and verify**

Run: `cd /home/xchaos/Desktop/networkmnager && python3 netmanager.py`
Expected: Ports section shows listening ports and active connections with Kill/Block buttons.

- [ ] **Step 4: Commit**

```bash
git add ui/ports.py netmanager.py
git commit -m "feat: Ports & Processes section with listening ports, connections, kill and block"
```

---

### Task 17: UI — Firewall Section

**Files:**
- Create: `ui/firewall_section.py`

- [ ] **Step 1: Implement Firewall section**

```python
# ui/firewall_section.py
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Gtk, Adw

from backend.firewall import FirewallManager, FirewallConfig
from ui.widgets import InfoCard


class FirewallSection:
    def __init__(self, window):
        self.window = window
        self.mgr = FirewallManager()
        self._list_panel = None
        self._detail_panel = None
        self._tab = "blocked"

    def show_list(self, panel):
        self._list_panel = panel

        header = Gtk.Label(label="FIREWALL")
        header.set_halign(Gtk.Align.START)
        header.set_margin_start(8)
        header.set_margin_top(8)
        header.add_css_class("dim-label")
        header.add_css_class("caption")
        panel.append(header)

        self._listbox = Gtk.ListBox()
        self._listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self._listbox.add_css_class("navigation-sidebar")
        self._listbox.connect("row-selected", self._on_tab_selected)

        for name in ("Blocked Hosts", "Active Rules"):
            label = Gtk.Label(label=name)
            label.set_halign(Gtk.Align.START)
            label.set_margin_start(8)
            label.set_margin_top(6)
            label.set_margin_bottom(6)
            label.tab_name = name
            self._listbox.append(label)

        panel.append(self._listbox)

        if not self.mgr.is_available():
            msg = Gtk.Label(label="nftables not available")
            msg.add_css_class("dim-label")
            msg.set_margin_top(12)
            panel.append(msg)

    def show_detail(self, panel):
        self._detail_panel = panel
        self._show_blocked()

    def _on_tab_selected(self, listbox, row):
        if row is None:
            return
        child = row.get_child()
        if child.tab_name == "Blocked Hosts":
            self._tab = "blocked"
            self._show_blocked()
        else:
            self._tab = "rules"
            self._show_rules()

    def _show_blocked(self):
        panel = self._detail_panel
        if panel is None:
            return
        while child := panel.get_first_child():
            panel.remove(child)

        panel.set_margin_start(16)
        panel.set_margin_end(16)
        panel.set_margin_top(12)

        title = Gtk.Label(label="Blocked Hosts")
        title.set_halign(Gtk.Align.START)
        title.add_css_class("title-2")
        panel.append(title)

        # Add block manually
        add_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        add_box.set_margin_top(12)

        self._ip_entry = Gtk.Entry()
        self._ip_entry.set_placeholder_text("IP or CIDR (e.g. 1.2.3.4 or 10.0.0.0/8)")
        self._ip_entry.set_hexpand(True)
        add_box.append(self._ip_entry)

        add_btn = Gtk.Button(label="Block")
        add_btn.add_css_class("destructive-action")
        add_btn.connect("clicked", self._on_manual_block)
        add_box.append(add_btn)
        panel.append(add_box)

        # Import/Export buttons
        ie_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        ie_box.set_margin_top(8)

        import_btn = Gtk.Button(label="Import Blocklist")
        import_btn.connect("clicked", self._on_import)
        ie_box.append(import_btn)

        export_btn = Gtk.Button(label="Export")
        export_btn.connect("clicked", self._on_export)
        ie_box.append(export_btn)
        panel.append(ie_box)

        # Blocked hosts list
        scroll = Gtk.ScrolledWindow()
        scroll.set_vexpand(True)
        scroll.set_margin_top(12)

        self._blocked_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        scroll.set_child(self._blocked_box)
        panel.append(scroll)

        self._refresh_blocked()

    def _refresh_blocked(self):
        while child := self._blocked_box.get_first_child():
            self._blocked_box.remove(child)

        hosts = self.mgr.config.get_blocked()
        if not hosts:
            self._blocked_box.append(Gtk.Label(label="No blocked hosts"))
            return

        for entry in hosts:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            row.set_margin_start(4)

            ip_label = Gtk.Label(label=entry["ip"])
            ip_label.set_halign(Gtk.Align.START)
            ip_label.set_hexpand(True)
            ip_label.set_selectable(True)
            row.append(ip_label)

            source_label = Gtk.Label(label=entry.get("source", ""))
            source_label.add_css_class("dim-label")
            source_label.add_css_class("caption")
            row.append(source_label)

            ts_label = Gtk.Label(label=entry.get("timestamp", ""))
            ts_label.add_css_class("dim-label")
            ts_label.add_css_class("caption")
            row.append(ts_label)

            unblock_btn = Gtk.Button(label="Unblock")
            unblock_btn.add_css_class("flat")
            unblock_btn.connect("clicked", self._on_unblock, entry["ip"])
            row.append(unblock_btn)

            self._blocked_box.append(row)

    def _on_manual_block(self, button):
        ip = self._ip_entry.get_text().strip()
        if ip:
            self.mgr.block_ip(ip)
            self._ip_entry.set_text("")
            self._refresh_blocked()

    def _on_unblock(self, button, ip):
        self.mgr.unblock_ip(ip)
        self._refresh_blocked()

    def _on_import(self, button):
        dialog = Gtk.FileDialog()
        dialog.open(self.window, None, self._on_import_response)

    def _on_import_response(self, dialog, result):
        try:
            file = dialog.open_finish(result)
            if file:
                path = file.get_path()
                with open(path) as f:
                    text = f.read()
                count = self.mgr.config.import_blocklist(text)
                self.mgr.config.save()
                # Apply all rules
                for entry in self.mgr.config.get_blocked():
                    self.mgr.block_ip(entry["ip"])
                self._refresh_blocked()
        except Exception:
            pass

    def _on_export(self, button):
        dialog = Gtk.FileDialog()
        dialog.save(self.window, None, self._on_export_response)

    def _on_export_response(self, dialog, result):
        try:
            file = dialog.save_finish(result)
            if file:
                path = file.get_path()
                with open(path, "w") as f:
                    f.write(self.mgr.config.export_blocklist())
        except Exception:
            pass

    def _show_rules(self):
        panel = self._detail_panel
        if panel is None:
            return
        while child := panel.get_first_child():
            panel.remove(child)

        panel.set_margin_start(16)
        panel.set_margin_end(16)
        panel.set_margin_top(12)

        title = Gtk.Label(label="Active nftables Rules")
        title.set_halign(Gtk.Align.START)
        title.add_css_class("title-2")
        panel.append(title)

        rules_text = self.mgr.list_rules()
        text_view = Gtk.TextView()
        text_view.set_editable(False)
        text_view.set_monospace(True)
        text_view.get_buffer().set_text(rules_text)
        text_view.set_margin_top(12)
        text_view.set_vexpand(True)

        scroll = Gtk.ScrolledWindow()
        scroll.set_child(text_view)
        scroll.set_vexpand(True)
        panel.append(scroll)
```

- [ ] **Step 2: Register Firewall section in netmanager.py**

Add after Ports registration:

```python
        from ui.firewall_section import FirewallSection
        firewall = FirewallSection(win)
        win.register_section("Firewall", firewall)
```

- [ ] **Step 3: Run and verify**

Run: `cd /home/xchaos/Desktop/networkmnager && python3 netmanager.py`
Expected: Firewall section shows blocked hosts list, manual block input, import/export buttons, and rules tab.

- [ ] **Step 4: Commit**

```bash
git add ui/firewall_section.py netmanager.py
git commit -m "feat: Firewall section with block/unblock, import/export, and rules view"
```

---

### Task 18: UI — DNS Section

**Files:**
- Create: `ui/dns_section.py`

- [ ] **Step 1: Implement DNS section**

```python
# ui/dns_section.py
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Gtk, Adw

from backend.dns import DNSInfo
from ui.widgets import InfoCard


class DNSSection:
    def __init__(self, window):
        self.window = window
        self.dns = DNSInfo()
        self._detail_panel = None

    def show_list(self, panel):
        header = Gtk.Label(label="DNS")
        header.set_halign(Gtk.Align.START)
        header.set_margin_start(8)
        header.set_margin_top(8)
        header.add_css_class("dim-label")
        header.add_css_class("caption")
        panel.append(header)

        listbox = Gtk.ListBox()
        listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        listbox.add_css_class("navigation-sidebar")
        listbox.connect("row-selected", self._on_tab_selected)

        for name in ("System DNS", "Per-Interface DNS"):
            label = Gtk.Label(label=name)
            label.set_halign(Gtk.Align.START)
            label.set_margin_start(8)
            label.set_margin_top(6)
            label.set_margin_bottom(6)
            label.tab_name = name
            listbox.append(label)

        panel.append(listbox)
        self._tab = "system"

    def show_detail(self, panel):
        self._detail_panel = panel
        self._show_system_dns()

    def _on_tab_selected(self, listbox, row):
        if row is None:
            return
        child = row.get_child()
        if child.tab_name == "System DNS":
            self._tab = "system"
            self._show_system_dns()
        else:
            self._tab = "per-iface"
            self._show_per_interface()

    def _show_system_dns(self):
        panel = self._detail_panel
        if panel is None:
            return
        while child := panel.get_first_child():
            panel.remove(child)

        panel.set_margin_start(16)
        panel.set_margin_end(16)
        panel.set_margin_top(12)

        title = Gtk.Label(label="System DNS")
        title.set_halign(Gtk.Align.START)
        title.add_css_class("title-2")
        panel.append(title)

        source = self.dns.get_dns_source()
        source_card = InfoCard("Resolution Source", source)
        source_card.set_margin_top(12)
        panel.append(source_card)

        servers = self.dns.get_system_dns()
        servers_header = Gtk.Label(label="ACTIVE DNS SERVERS")
        servers_header.set_halign(Gtk.Align.START)
        servers_header.set_margin_top(16)
        servers_header.add_css_class("dim-label")
        servers_header.add_css_class("caption")
        panel.append(servers_header)

        for i, server in enumerate(servers):
            card = InfoCard(f"Server {i+1}", server)
            card.set_margin_top(4)
            panel.append(card)

        if not servers:
            panel.append(Gtk.Label(label="No DNS servers found"))

    def _show_per_interface(self):
        panel = self._detail_panel
        if panel is None:
            return
        while child := panel.get_first_child():
            panel.remove(child)

        panel.set_margin_start(16)
        panel.set_margin_end(16)
        panel.set_margin_top(12)

        title = Gtk.Label(label="Per-Interface DNS")
        title.set_halign(Gtk.Align.START)
        title.add_css_class("title-2")
        panel.append(title)

        per_iface = self.dns.get_per_interface_dns()
        if not per_iface:
            label = Gtk.Label(label="No per-interface DNS configured")
            label.set_margin_top(12)
            panel.append(label)
            return

        for iface, servers in per_iface.items():
            iface_label = Gtk.Label(label=iface)
            iface_label.set_halign(Gtk.Align.START)
            iface_label.set_margin_top(12)
            iface_label.add_css_class("heading")
            panel.append(iface_label)

            for server in servers:
                server_label = Gtk.Label(label=f"  {server}")
                server_label.set_halign(Gtk.Align.START)
                server_label.set_selectable(True)
                panel.append(server_label)
```

- [ ] **Step 2: Register DNS section in netmanager.py**

Add after Firewall registration:

```python
        from ui.dns_section import DNSSection
        dns = DNSSection(win)
        win.register_section("DNS", dns)
```

- [ ] **Step 3: Run and verify**

Run: `cd /home/xchaos/Desktop/networkmnager && python3 netmanager.py`
Expected: DNS section shows system DNS servers, resolution source, and per-interface DNS.

- [ ] **Step 4: Commit**

```bash
git add ui/dns_section.py netmanager.py
git commit -m "feat: DNS section with system and per-interface DNS info"
```

---

### Task 19: UI — Routes Section

**Files:**
- Create: `ui/routes_section.py`

- [ ] **Step 1: Implement Routes section**

```python
# ui/routes_section.py
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Gtk, Adw, GLib

from backend.routes import RouteManager, DisabledRoutesStore
from ui.widgets import InfoCard


class RoutesSection:
    def __init__(self, window):
        self.window = window
        self.mgr = RouteManager()
        self.disabled_store = DisabledRoutesStore()
        self._detail_panel = None
        self._refresh_id = None

    def show_list(self, panel):
        header = Gtk.Label(label="ROUTES")
        header.set_halign(Gtk.Align.START)
        header.set_margin_start(8)
        header.set_margin_top(8)
        header.add_css_class("dim-label")
        header.add_css_class("caption")
        panel.append(header)

        listbox = Gtk.ListBox()
        listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        listbox.add_css_class("navigation-sidebar")
        listbox.connect("row-selected", self._on_tab_selected)

        for name in ("Active Routes", "Disabled Routes"):
            label = Gtk.Label(label=name)
            label.set_halign(Gtk.Align.START)
            label.set_margin_start(8)
            label.set_margin_top(6)
            label.set_margin_bottom(6)
            label.tab_name = name
            listbox.append(label)

        panel.append(listbox)
        self._tab = "active"

    def show_detail(self, panel):
        self._detail_panel = panel
        self._show_active()
        self._start_timer()

    def _on_tab_selected(self, listbox, row):
        if row is None:
            return
        child = row.get_child()
        if child.tab_name == "Active Routes":
            self._tab = "active"
            self._show_active()
        else:
            self._tab = "disabled"
            self._show_disabled()

    def _show_active(self):
        panel = self._detail_panel
        if panel is None:
            return
        while child := panel.get_first_child():
            panel.remove(child)

        panel.set_margin_start(16)
        panel.set_margin_end(16)
        panel.set_margin_top(12)

        # Header with Add button
        header_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        title = Gtk.Label(label="Routing Table")
        title.set_halign(Gtk.Align.START)
        title.set_hexpand(True)
        title.add_css_class("title-2")
        header_box.append(title)

        add_btn = Gtk.Button(label="+ Add Route")
        add_btn.add_css_class("suggested-action")
        add_btn.connect("clicked", self._on_add_route)
        header_box.append(add_btn)
        panel.append(header_box)

        scroll = Gtk.ScrolledWindow()
        scroll.set_vexpand(True)
        scroll.set_margin_top(12)

        self._route_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        scroll.set_child(self._route_box)
        panel.append(scroll)

        self._refresh_routes()

    def _refresh_routes(self):
        if not hasattr(self, '_route_box'):
            return True

        while child := self._route_box.get_first_child():
            self._route_box.remove(child)

        routes = self.mgr.get_routes()
        for route in routes:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            row.set_margin_start(4)

            dst = Gtk.Label(label=route["destination"])
            dst.set_size_request(140, -1)
            dst.set_halign(Gtk.Align.START)
            dst.set_selectable(True)
            row.append(dst)

            via = Gtk.Label(label=f"via {route['gateway'] or 'direct'}")
            via.set_size_request(120, -1)
            via.set_halign(Gtk.Align.START)
            via.add_css_class("dim-label")
            row.append(via)

            dev = Gtk.Label(label=route["interface"])
            dev.set_size_request(80, -1)
            dev.set_halign(Gtk.Align.START)
            row.append(dev)

            metric = Gtk.Label(label=f"metric {route['metric']}")
            metric.set_size_request(80, -1)
            metric.add_css_class("dim-label")
            metric.add_css_class("caption")
            row.append(metric)

            # Disable button
            disable_btn = Gtk.Button(label="Disable")
            disable_btn.add_css_class("flat")
            disable_btn.connect("clicked", self._on_disable_route, route)
            row.append(disable_btn)

            # Delete button
            del_btn = Gtk.Button(label="Delete")
            del_btn.add_css_class("destructive-action")
            del_btn.add_css_class("flat")
            del_btn.connect("clicked", self._on_delete_route, route)
            row.append(del_btn)

            self._route_box.append(row)

        return True

    def _show_disabled(self):
        panel = self._detail_panel
        if panel is None:
            return
        while child := panel.get_first_child():
            panel.remove(child)

        panel.set_margin_start(16)
        panel.set_margin_end(16)
        panel.set_margin_top(12)

        title = Gtk.Label(label="Disabled Routes")
        title.set_halign(Gtk.Align.START)
        title.add_css_class("title-2")
        panel.append(title)

        disabled = self.disabled_store.get_all()
        if not disabled:
            label = Gtk.Label(label="No disabled routes")
            label.set_margin_top(12)
            panel.append(label)
            return

        for route in disabled:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            row.set_margin_top(4)

            label = Gtk.Label(
                label=f"{route['destination']} via {route.get('gateway', 'direct')} dev {route.get('interface', '?')}"
            )
            label.set_halign(Gtk.Align.START)
            label.set_hexpand(True)
            row.append(label)

            enable_btn = Gtk.Button(label="Enable")
            enable_btn.add_css_class("suggested-action")
            enable_btn.add_css_class("flat")
            enable_btn.connect("clicked", self._on_enable_route, route)
            row.append(enable_btn)

            panel.append(row)

    def _on_add_route(self, button):
        dialog = Adw.MessageDialog(
            transient_for=self.window,
            heading="Add Static Route",
        )

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_margin_start(12)
        box.set_margin_end(12)

        dest_entry = Gtk.Entry()
        dest_entry.set_placeholder_text("Destination CIDR (e.g. 10.0.0.0/8)")
        box.append(dest_entry)

        gw_entry = Gtk.Entry()
        gw_entry.set_placeholder_text("Gateway (e.g. 192.168.1.1)")
        box.append(gw_entry)

        iface_entry = Gtk.Entry()
        iface_entry.set_placeholder_text("Interface (e.g. enp8s0)")
        box.append(iface_entry)

        metric_entry = Gtk.Entry()
        metric_entry.set_placeholder_text("Metric (default: 100)")
        box.append(metric_entry)

        dialog.set_extra_child(box)
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("add", "Add Route")
        dialog.set_response_appearance("add", Adw.ResponseAppearance.SUGGESTED)
        dialog.connect("response", self._on_add_response, dest_entry, gw_entry, iface_entry, metric_entry)
        dialog.present()

    def _on_add_response(self, dialog, response, dest, gw, iface, metric):
        if response == "add":
            dest_text = dest.get_text().strip()
            gw_text = gw.get_text().strip()
            iface_text = iface.get_text().strip()
            metric_text = metric.get_text().strip() or "100"
            if dest_text and gw_text and iface_text:
                self.mgr.add_route(dest_text, gw_text, iface_text, int(metric_text))
                GLib.timeout_add(500, self._refresh_routes)

    def _on_disable_route(self, button, route):
        self.disabled_store.add(route)
        self.disabled_store.save()
        self.mgr.delete_route(route["destination"], route.get("gateway", ""), route.get("interface", ""))
        GLib.timeout_add(500, self._refresh_routes)

    def _on_enable_route(self, button, route):
        self.mgr.add_route(
            route["destination"],
            route.get("gateway", ""),
            route.get("interface", ""),
            route.get("metric", 100)
        )
        self.disabled_store.remove(route["destination"])
        self.disabled_store.save()
        self._show_disabled()

    def _on_delete_route(self, button, route):
        self.mgr.delete_route(route["destination"], route.get("gateway", ""), route.get("interface", ""))
        GLib.timeout_add(500, self._refresh_routes)

    def _start_timer(self):
        if self._refresh_id is None:
            self._refresh_id = GLib.timeout_add_seconds(10, self._refresh_routes)

    def stop_timers(self):
        if self._refresh_id:
            GLib.source_remove(self._refresh_id)
            self._refresh_id = None
```

- [ ] **Step 2: Register Routes section in netmanager.py**

Add after DNS registration:

```python
        from ui.routes_section import RoutesSection
        routes = RoutesSection(win)
        win.register_section("Routes", routes)
```

- [ ] **Step 3: Run and verify**

Run: `cd /home/xchaos/Desktop/networkmnager && python3 netmanager.py`
Expected: Routes section shows full routing table with Add/Disable/Delete. Disabled routes tab shows stored disabled routes with Enable button.

- [ ] **Step 4: Commit**

```bash
git add ui/routes_section.py netmanager.py
git commit -m "feat: Routes section with full routing table, add/delete/disable/enable"
```

---

### Task 20: UI — Settings Section

**Files:**
- Create: `ui/settings_section.py`

- [ ] **Step 1: Implement Settings section**

```python
# ui/settings_section.py
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Gtk, Adw
import subprocess
import os


class SettingsSection:
    def __init__(self, window):
        self.window = window
        self._detail_panel = None

    def show_list(self, panel):
        header = Gtk.Label(label="SETTINGS")
        header.set_halign(Gtk.Align.START)
        header.set_margin_start(8)
        header.set_margin_top(8)
        header.add_css_class("dim-label")
        header.add_css_class("caption")
        panel.append(header)

    def show_detail(self, panel):
        self._detail_panel = panel
        panel.set_margin_start(16)
        panel.set_margin_end(16)
        panel.set_margin_top(12)

        title = Gtk.Label(label="Settings")
        title.set_halign(Gtk.Align.START)
        title.add_css_class("title-2")
        panel.append(title)

        # Theme
        theme_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        theme_box.set_margin_top(16)
        theme_label = Gtk.Label(label="Theme")
        theme_label.set_hexpand(True)
        theme_label.set_halign(Gtk.Align.START)
        theme_box.append(theme_label)

        theme_combo = Gtk.DropDown.new_from_strings(["Force Dark", "Follow System"])
        theme_combo.connect("notify::selected", self._on_theme_changed)
        theme_box.append(theme_combo)
        panel.append(theme_box)

        # Conntrack accounting
        ct_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        ct_box.set_margin_top(12)
        ct_label = Gtk.Label(label="Connection Tracking (nf_conntrack_acct)")
        ct_label.set_hexpand(True)
        ct_label.set_halign(Gtk.Align.START)
        ct_box.append(ct_label)

        ct_status = self._check_conntrack_acct()
        ct_status_label = Gtk.Label(label="Enabled" if ct_status else "Disabled")
        ct_status_label.add_css_class("status-up" if ct_status else "status-down")
        ct_box.append(ct_status_label)

        if not ct_status:
            enable_btn = Gtk.Button(label="Enable")
            enable_btn.add_css_class("suggested-action")
            enable_btn.connect("clicked", self._on_enable_conntrack)
            ct_box.append(enable_btn)

        panel.append(ct_box)

        # nftables status
        nft_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        nft_box.set_margin_top(12)
        nft_label = Gtk.Label(label="nftables")
        nft_label.set_hexpand(True)
        nft_label.set_halign(Gtk.Align.START)
        nft_box.append(nft_label)

        nft_available = os.path.exists("/usr/sbin/nft")
        nft_status = Gtk.Label(label="Available" if nft_available else "Not found")
        nft_status.add_css_class("status-up" if nft_available else "status-down")
        nft_box.append(nft_status)
        panel.append(nft_box)

        # NM version
        nm_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        nm_box.set_margin_top(12)
        nm_label = Gtk.Label(label="NetworkManager")
        nm_label.set_hexpand(True)
        nm_label.set_halign(Gtk.Align.START)
        nm_box.append(nm_label)

        try:
            result = subprocess.run(["nmcli", "--version"], capture_output=True, text=True, timeout=5)
            version = result.stdout.strip()
        except (FileNotFoundError, subprocess.TimeoutExpired):
            version = "Not found"
        nm_ver = Gtk.Label(label=version)
        nm_ver.add_css_class("dim-label")
        nm_box.append(nm_ver)
        panel.append(nm_box)

        # Config path info
        config_info = Gtk.Label(
            label=f"Config directory: ~/.config/netmanager/\nBlocked hosts: ~/.config/netmanager/blocked-hosts.json\nDisabled routes: ~/.config/netmanager/disabled-routes.json"
        )
        config_info.set_halign(Gtk.Align.START)
        config_info.set_margin_top(24)
        config_info.add_css_class("dim-label")
        config_info.add_css_class("caption")
        panel.append(config_info)

    def _on_theme_changed(self, dropdown, pspec):
        style_manager = Adw.StyleManager.get_default()
        if dropdown.get_selected() == 0:
            style_manager.set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        else:
            style_manager.set_color_scheme(Adw.ColorScheme.DEFAULT)

    def _check_conntrack_acct(self):
        try:
            with open("/proc/sys/net/netfilter/nf_conntrack_acct") as f:
                return f.read().strip() == "1"
        except OSError:
            return False

    def _on_enable_conntrack(self, button):
        from backend.privilege import run_privileged
        run_privileged(["sysctl", "-w", "net.netfilter.nf_conntrack_acct=1"])
        button.set_label("Enabled")
        button.set_sensitive(False)
```

- [ ] **Step 2: Register Settings section in netmanager.py**

Add after Routes registration:

```python
        from ui.settings_section import SettingsSection
        settings = SettingsSection(win)
        win.register_section("Settings", settings)
```

- [ ] **Step 3: Update the status bar with NM version**

In `netmanager.py`, after all registrations, add:

```python
        import subprocess
        try:
            nm_ver = subprocess.run(["nmcli", "--version"], capture_output=True, text=True, timeout=5).stdout.strip()
        except Exception:
            nm_ver = "NM unknown"
        nft = "nftables active" if os.path.exists("/usr/sbin/nft") else "nftables N/A"
        win.update_status(f"{nm_ver} · {nft}")
```

Add `import os` at the top of `netmanager.py` if not present.

- [ ] **Step 4: Run and verify**

Run: `cd /home/xchaos/Desktop/networkmnager && python3 netmanager.py`
Expected: Settings section shows theme toggle, conntrack status, nftables status, NM version, and config paths. Status bar shows NM version and nftables status.

- [ ] **Step 5: Commit**

```bash
git add ui/settings_section.py netmanager.py
git commit -m "feat: Settings section with theme, conntrack, nftables status, and config info"
```

---

### Task 21: Desktop Launcher File

**Files:**
- Create: `netmanager.desktop`

- [ ] **Step 1: Create .desktop file**

```ini
[Desktop Entry]
Name=Network Manager
Comment=GUI network management tool
Exec=python3 /home/xchaos/Desktop/networkmnager/netmanager.py
Icon=network-workgroup
Terminal=false
Type=Application
Categories=System;Network;
Keywords=network;interface;wifi;vpn;firewall;dns;routes;
```

- [ ] **Step 2: Make netmanager.py executable**

```bash
chmod +x /home/xchaos/Desktop/networkmnager/netmanager.py
```

- [ ] **Step 3: Commit**

```bash
git add netmanager.desktop
git commit -m "feat: add .desktop launcher file"
```

---

### Task 22: Final Integration Test

- [ ] **Step 1: Run all tests**

Run: `cd /home/xchaos/Desktop/networkmnager && python3 -m pytest tests/ -v`
Expected: All tests pass.

- [ ] **Step 2: Run the full app and verify all sections**

Run: `cd /home/xchaos/Desktop/networkmnager && python3 netmanager.py`
Expected:
- App launches with dark theme
- All 10 sidebar sections are clickable and load their content
- Interfaces: lists all interfaces, clicking shows details with tabs
- WiFi: shows scan button, lists APs
- VPN: shows WireGuard and Tailscale
- Docker: shows Docker networks and containers
- Monitor: shows traffic stats with sparklines and connection tracker
- Ports: shows listening ports and active connections
- Firewall: shows blocked hosts, manual block, import/export
- DNS: shows system and per-interface DNS
- Routes: shows routing table with add/disable/delete
- Settings: shows theme, conntrack, nftables, NM version
- Header bar shows live traffic rates
- Status bar shows NM version and nftables status

- [ ] **Step 3: Final commit**

```bash
git add -A
git commit -m "feat: NetManager v1.0 — complete GUI network management tool"
```
