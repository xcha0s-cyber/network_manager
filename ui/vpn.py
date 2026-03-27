import json
import subprocess

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, GLib

from ui.widgets import InfoCard, StatusBadge
from backend.nm_client import NMClientWrapper

# Device types treated as VPN interfaces
_VPN_TYPES = {"wireguard", "tun"}


class VPNSection:
    """Handles the VPN section: list panel and detail panel."""

    def __init__(self, window):
        self._win = window
        self._nm = NMClientWrapper()

        self._selected_vpn = None   # dict stored on the row box
        self._listbox = None
        self._list_panel = None
        self._detail_panel = None

    # ------------------------------------------------------------------
    # Public interface (called by window)
    # ------------------------------------------------------------------

    def show_list(self, panel: Gtk.Box):
        self._list_panel = panel

        header = Gtk.Label(label="VPN CONNECTIONS")
        header.set_xalign(0)
        header.set_margin_start(10)
        header.set_margin_top(8)
        header.set_margin_bottom(4)
        header.add_css_class("heading")
        panel.append(header)

        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        panel.append(sep)

        self._listbox = Gtk.ListBox()
        self._listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self._listbox.add_css_class("navigation-sidebar")
        self._listbox.connect("row-selected", self._on_vpn_selected)
        panel.append(self._listbox)

        self._refresh_list()

    def show_detail(self, panel: Gtk.Box):
        self._detail_panel = panel
        self._show_detail()

    # ------------------------------------------------------------------
    # List
    # ------------------------------------------------------------------

    def _refresh_list(self):
        if self._listbox is None:
            return

        # Clear existing rows
        while True:
            child = self._listbox.get_first_child()
            if child is None:
                break
            self._listbox.remove(child)

        vpn_entries = []

        # NetworkManager VPN devices (wireguard / tun)
        try:
            devices = self._nm.get_devices()
            for dev in devices:
                if dev.get("type") in _VPN_TYPES:
                    vpn_entries.append({
                        "name": dev["name"],
                        "vpn_type": dev["type"],
                        "state": dev.get("state", "unknown"),
                        "source": "nm",
                        "data": dev,
                    })
        except Exception:
            pass

        # Tailscale
        ts = self._get_tailscale_status()
        if ts is not None:
            state = "connected" if ts.get("online") else "disconnected"
            vpn_entries.append({
                "name": ts.get("hostname", "tailscale"),
                "vpn_type": "tailscale",
                "state": state,
                "source": "tailscale",
                "data": ts,
            })

        for entry in vpn_entries:
            row_box = self._build_vpn_row(
                name=entry["name"],
                vpn_type=entry["vpn_type"],
                state=entry["state"],
                source=entry["source"],
                data=entry["data"],
            )
            row_box.vpn_data = entry

            row = Gtk.ListBoxRow()
            row.set_child(row_box)
            self._listbox.append(row)

        if not vpn_entries:
            placeholder = Gtk.Label(label="No VPN interfaces found")
            placeholder.add_css_class("dim-label")
            placeholder.set_margin_top(12)
            placeholder.set_margin_start(8)
            self._list_panel.append(placeholder)

    def _build_vpn_row(self, name: str, vpn_type: str, state: str,
                       source: str, data: dict) -> Gtk.Box:
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        box.set_margin_top(6)
        box.set_margin_bottom(6)
        box.set_margin_start(8)
        box.set_margin_end(8)

        info_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        info_box.set_hexpand(True)

        name_label = Gtk.Label(label=name)
        name_label.set_xalign(0)
        name_label.add_css_class("heading")
        info_box.append(name_label)

        type_label = Gtk.Label(label=vpn_type)
        type_label.set_xalign(0)
        type_label.add_css_class("dim-label")
        type_label.add_css_class("caption")
        info_box.append(type_label)

        box.append(info_box)

        badge = StatusBadge()
        badge.set_status(state)
        badge.set_valign(Gtk.Align.CENTER)
        box.append(badge)

        # Store metadata on the widget for selection retrieval
        box.vpn_data = {
            "name": name,
            "vpn_type": vpn_type,
            "state": state,
            "source": source,
            "data": data,
        }

        return box

    # ------------------------------------------------------------------
    # Selection
    # ------------------------------------------------------------------

    def _on_vpn_selected(self, listbox, row):
        if row is not None:
            child = row.get_child()
            if child is not None and hasattr(child, "vpn_data"):
                self._selected_vpn = child.vpn_data
            else:
                self._selected_vpn = None
        else:
            self._selected_vpn = None

        if self._detail_panel is not None:
            self._show_detail()

    # ------------------------------------------------------------------
    # Detail panel
    # ------------------------------------------------------------------

    def _show_detail(self):
        if self._detail_panel is None:
            return

        self._clear_panel(self._detail_panel)

        if self._selected_vpn is None:
            placeholder = Gtk.Label(label="Select a VPN connection")
            placeholder.add_css_class("dim-label")
            placeholder.set_vexpand(True)
            placeholder.set_hexpand(True)
            placeholder.set_valign(Gtk.Align.CENTER)
            placeholder.set_halign(Gtk.Align.CENTER)
            self._detail_panel.append(placeholder)
            return

        vpn = self._selected_vpn
        source = vpn["source"]
        state = vpn["state"]
        data = vpn["data"]

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        outer.set_margin_top(16)
        outer.set_margin_start(16)
        outer.set_margin_end(16)
        outer.set_margin_bottom(16)
        outer.set_hexpand(True)
        self._detail_panel.append(outer)

        # --- Header ---
        header_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        header_box.set_hexpand(True)

        title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        title_box.set_hexpand(True)

        title_label = Gtk.Label(label=vpn["name"])
        title_label.set_xalign(0)
        title_label.add_css_class("title-2")
        title_box.append(title_label)

        subtitle_label = Gtk.Label(label=vpn["vpn_type"])
        subtitle_label.set_xalign(0)
        subtitle_label.add_css_class("dim-label")
        subtitle_label.add_css_class("caption")
        title_box.append(subtitle_label)

        header_box.append(title_box)

        badge = StatusBadge()
        badge.set_status(state)
        badge.set_valign(Gtk.Align.CENTER)
        header_box.append(badge)

        outer.append(header_box)

        # --- Info cards ---
        grid = Gtk.Grid()
        grid.set_column_spacing(8)
        grid.set_row_spacing(8)
        grid.set_hexpand(True)

        if source == "nm":
            ip4 = ", ".join(data.get("ip4_addresses", [])) or "—"
            nm_state = data.get("state", "—")
            driver = data.get("driver") or "—"
            mtu = str(data.get("mtu") or "—")

            cards = [
                InfoCard("IP Address", ip4),
                InfoCard("State", nm_state),
                InfoCard("Driver", driver),
                InfoCard("MTU", mtu),
            ]
        else:  # tailscale
            online = data.get("online", False)
            ts_status = "Online" if online else "Offline"
            hostname = data.get("hostname") or "—"
            ts_ip = data.get("ip") or "—"

            cards = [
                InfoCard("Status", ts_status),
                InfoCard("Hostname", hostname),
                InfoCard("IP Address", ts_ip),
            ]

        for i, card in enumerate(cards):
            card.set_hexpand(True)
            col = i % 2
            row = i // 2
            grid.attach(card, col, row, 1, 1)

        outer.append(grid)

        # --- Connect / Disconnect button ---
        is_up = state in ("activated", "connected")
        btn_label = "Disconnect" if is_up else "Connect"
        toggle_btn = Gtk.Button(label=btn_label)
        if is_up:
            toggle_btn.add_css_class("destructive-action")
        else:
            toggle_btn.add_css_class("suggested-action")
        toggle_btn.set_halign(Gtk.Align.START)
        toggle_btn.set_margin_top(8)
        toggle_btn.connect("clicked", self._on_toggle, vpn)
        outer.append(toggle_btn)

    # ------------------------------------------------------------------
    # Toggle action
    # ------------------------------------------------------------------

    def _on_toggle(self, button, vpn: dict):
        source = vpn["source"]
        name = vpn["name"]
        state = vpn["state"]
        is_up = state in ("activated", "connected")

        if source == "nm":
            cmd = ["nmcli", "device", "disconnect" if is_up else "connect", name]
        else:  # tailscale
            cmd = ["tailscale", "down" if is_up else "up"]

        try:
            subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception:
            pass

        # Refresh after 2 seconds to allow the command to take effect
        GLib.timeout_add(2000, self._delayed_refresh)

    def _delayed_refresh(self):
        self._refresh_list()
        if self._detail_panel is not None:
            self._show_detail()
        return False  # one-shot

    # ------------------------------------------------------------------
    # Tailscale
    # ------------------------------------------------------------------

    def _get_tailscale_status(self):
        """Run `tailscale status --json` and return Self node info dict or None."""
        try:
            result = subprocess.run(
                ["tailscale", "status", "--json"],
                capture_output=True,
                text=True,
                timeout=3,
            )
            if result.returncode != 0:
                return None
            parsed = json.loads(result.stdout)
            self_node = parsed.get("Self")
            if self_node is None:
                return None

            ips = self_node.get("TailscaleIPs") or []
            return {
                "online": self_node.get("Online", False),
                "hostname": self_node.get("HostName") or self_node.get("DNSName") or "",
                "ip": ips[0] if ips else "",
            }
        except FileNotFoundError:
            # tailscale not installed
            return None
        except Exception:
            return None

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _clear_panel(self, panel: Gtk.Box):
        while True:
            child = panel.get_first_child()
            if child is None:
                break
            panel.remove(child)
