import subprocess

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Adw, GLib

from ui.widgets import InfoCard, StatusBadge, SparklineDrawing, InterfaceListRow
from backend.nm_client import NMClientWrapper
from backend.traffic import TrafficPoller, format_rate, format_bytes
from backend.routes import RouteManager


class InterfacesSection:
    """Handles the Interfaces section: list panel and detail panel."""

    def __init__(self, window):
        self._win = window
        self._nm = NMClientWrapper()
        self._poller = TrafficPoller()
        self._route_mgr = RouteManager()

        self._selected_iface = None
        self._listbox = None
        self._list_panel = None
        self._detail_panel = None
        self._header_label = None

        # Detail panel widgets updated by _update_traffic
        self._detail_sparkline = None
        self._detail_rates_label = None

        self._refresh_id = None
        self._traffic_id = None
        self._populating = False  # Guard to prevent selection signal during repopulation

    # ------------------------------------------------------------------
    # Public interface (called by window)
    # ------------------------------------------------------------------

    def show_list(self, panel: Gtk.Box):
        self._list_panel = panel

        self._header_label = Gtk.Label(label="ALL INTERFACES")
        self._header_label.set_xalign(0)
        self._header_label.set_margin_start(10)
        self._header_label.set_margin_top(8)
        self._header_label.set_margin_bottom(4)
        self._header_label.add_css_class("heading")
        panel.append(self._header_label)

        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        panel.append(sep)

        self._listbox = Gtk.ListBox()
        self._listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self._listbox.add_css_class("navigation-sidebar")
        self._listbox.connect("row-selected", self._on_iface_selected)
        panel.append(self._listbox)

        self._populate_listbox()
        self._start_timers()

    def show_detail(self, panel: Gtk.Box):
        self._detail_panel = panel
        self._refresh_detail()

    # ------------------------------------------------------------------
    # List population / refresh
    # ------------------------------------------------------------------

    def _populate_listbox(self):
        """Fill listbox from NM devices, restore selection if possible."""
        if self._listbox is None:
            return

        self._populating = True  # Block selection signal during rebuild

        devices = []
        try:
            devices = self._nm.get_devices()
        except Exception:
            pass

        # Remove all existing rows
        while True:
            child = self._listbox.get_first_child()
            if child is None:
                break
            self._listbox.remove(child)

        up = down = idle = 0
        for dev in devices:
            state = dev.get("state", "unknown")
            if state == "activated":
                up += 1
            elif state in ("disconnected", "unavailable"):
                down += 1
            else:
                idle += 1

            row_widget = InterfaceListRow(
                iface_name=dev["name"],
                iface_type=dev.get("type", ""),
                status=state,
            )
            row = Gtk.ListBoxRow()
            row.set_child(row_widget)
            row._iface_name = dev["name"]
            self._listbox.append(row)

        # Update header bar counts
        try:
            self._win.update_interface_counts(up, down, idle)
        except Exception:
            pass

        # Restore selection
        if self._selected_iface is not None:
            child = self._listbox.get_first_child()
            while child is not None:
                if hasattr(child, "_iface_name") and child._iface_name == self._selected_iface:
                    self._listbox.select_row(child)
                    break
                child = child.get_next_sibling()

        self._populating = False  # Re-enable selection signal

    def _refresh_list(self):
        """Timer callback: refresh list panel only (detail updates via traffic timer)."""
        self._populate_listbox()
        return True  # keep timer running

    # ------------------------------------------------------------------
    # Selection
    # ------------------------------------------------------------------

    def _on_iface_selected(self, listbox, row):
        if self._populating:
            return  # Ignore signals fired during list rebuild
        if row is not None and hasattr(row, "_iface_name"):
            self._selected_iface = row._iface_name
        else:
            return  # Don't clear selection on deselect (happens during rebuild)
        if self._detail_panel is not None:
            self._refresh_detail()

    # ------------------------------------------------------------------
    # Detail panel
    # ------------------------------------------------------------------

    def _refresh_detail(self):
        if self._detail_panel is None:
            return

        self._detail_sparkline = None
        self._detail_rates_label = None
        self._clear_panel(self._detail_panel)

        if self._selected_iface is None:
            placeholder = Gtk.Label(label="Select an interface")
            placeholder.add_css_class("dim-label")
            placeholder.set_vexpand(True)
            placeholder.set_hexpand(True)
            placeholder.set_valign(Gtk.Align.CENTER)
            placeholder.set_halign(Gtk.Align.CENTER)
            self._detail_panel.append(placeholder)
            return

        dev = None
        try:
            dev = self._nm.get_device(self._selected_iface)
        except Exception:
            pass

        if dev is None:
            placeholder = Gtk.Label(label=f"Interface '{self._selected_iface}' not found")
            placeholder.add_css_class("dim-label")
            placeholder.set_vexpand(True)
            placeholder.set_hexpand(True)
            placeholder.set_valign(Gtk.Align.CENTER)
            placeholder.set_halign(Gtk.Align.CENTER)
            self._detail_panel.append(placeholder)
            return

        # Outer container with margin
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        outer.set_margin_top(16)
        outer.set_margin_start(16)
        outer.set_margin_end(16)
        outer.set_margin_bottom(16)
        outer.set_hexpand(True)
        self._detail_panel.append(outer)

        # --- Header row ---
        header_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        header_box.set_hexpand(True)

        title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        title_box.set_hexpand(True)

        name_label = Gtk.Label(label=dev["name"])
        name_label.set_xalign(0)
        name_label.add_css_class("title-2")
        title_box.append(name_label)

        conn_id = dev.get("connection_id") or ""
        subtitle_text = dev.get("type", "unknown")
        if conn_id:
            subtitle_text += f"  •  {conn_id}"
        subtitle_label = Gtk.Label(label=subtitle_text)
        subtitle_label.set_xalign(0)
        subtitle_label.add_css_class("dim-label")
        subtitle_label.add_css_class("caption")
        title_box.append(subtitle_label)

        header_box.append(title_box)

        badge = StatusBadge()
        badge.set_status(dev.get("state", "unknown"))
        badge.set_valign(Gtk.Align.CENTER)
        header_box.append(badge)

        outer.append(header_box)

        # --- Action buttons ---
        btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        btn_box.set_margin_top(4)

        edit_ip_btn = Gtk.Button(label="Edit IP")
        edit_ip_btn.add_css_class("suggested-action")
        edit_ip_btn.connect("clicked", self._on_edit_ip)
        btn_box.append(edit_ip_btn)

        edit_dns_btn = Gtk.Button(label="Edit DNS")
        edit_dns_btn.connect("clicked", self._on_edit_dns)
        btn_box.append(edit_dns_btn)

        state = dev.get("state", "unknown")
        is_up = (state == "activated")
        toggle_label = "Disable" if is_up else "Enable"
        toggle_btn = Gtk.Button(label=toggle_label)
        if is_up:
            toggle_btn.add_css_class("destructive-action")
        toggle_btn.connect("clicked", self._on_toggle_iface)
        btn_box.append(toggle_btn)

        outer.append(btn_box)

        # --- Notebook with tabs ---
        notebook = Gtk.Notebook()
        notebook.set_hexpand(True)
        notebook.set_vexpand(True)

        notebook.append_page(
            self._build_general_tab(dev),
            Gtk.Label(label="General"),
        )
        notebook.append_page(
            self._build_dns_tab(dev),
            Gtk.Label(label="DNS"),
        )
        notebook.append_page(
            self._build_routes_tab(dev),
            Gtk.Label(label="Routes"),
        )
        notebook.append_page(
            self._build_advanced_tab(dev),
            Gtk.Label(label="Advanced"),
        )

        outer.append(notebook)

    # ------------------------------------------------------------------
    # Tab builders
    # ------------------------------------------------------------------

    def _tab_scroll(self, child: Gtk.Widget) -> Gtk.ScrolledWindow:
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_child(child)
        scroll.set_vexpand(True)
        return scroll

    def _build_general_tab(self, dev: dict) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.set_margin_top(12)
        box.set_margin_start(12)
        box.set_margin_end(12)
        box.set_margin_bottom(12)

        # Grid of InfoCards
        grid = Gtk.Grid()
        grid.set_column_spacing(8)
        grid.set_row_spacing(8)
        grid.set_hexpand(True)

        ip4 = ", ".join(dev.get("ip4_addresses", [])) or "—"
        gw = dev.get("gateway") or "—"
        dns = ", ".join(dev.get("dns_servers", [])) or "—"
        mac = dev.get("mac") or "—"

        ip4_card = InfoCard("IPv4 Address", ip4)
        ip4_card.set_hexpand(True)
        gw_card = InfoCard("Gateway", gw)
        gw_card.set_hexpand(True)
        dns_card = InfoCard("DNS Servers", dns)
        dns_card.set_hexpand(True)
        mac_card = InfoCard("MAC Address", mac)
        mac_card.set_hexpand(True)

        grid.attach(ip4_card, 0, 0, 1, 1)
        grid.attach(gw_card, 1, 0, 1, 1)
        grid.attach(dns_card, 0, 1, 1, 1)
        grid.attach(mac_card, 1, 1, 1, 1)

        box.append(grid)

        # Traffic section
        traffic_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        traffic_box.add_css_class("info-card")

        traffic_title = Gtk.Label(label="TRAFFIC")
        traffic_title.set_xalign(0)
        traffic_title.add_css_class("info-card-label")
        traffic_title.add_css_class("dim-label")
        traffic_title.add_css_class("caption")
        traffic_box.append(traffic_title)

        rates_label = Gtk.Label(label="↑ 0 B/s  ↓ 0 B/s")
        rates_label.set_xalign(0)
        rates_label.add_css_class("info-card-value")
        traffic_box.append(rates_label)

        sparkline = SparklineDrawing()
        sparkline.set_hexpand(True)
        sparkline.add_css_class("sparkline")
        traffic_box.append(sparkline)

        self._detail_sparkline = sparkline
        self._detail_rates_label = rates_label

        box.append(traffic_box)

        return self._tab_scroll(box)

    def _build_dns_tab(self, dev: dict) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_margin_top(12)
        box.set_margin_start(12)
        box.set_margin_end(12)
        box.set_margin_bottom(12)

        dns_servers = dev.get("dns_servers", [])
        if dns_servers:
            for server in dns_servers:
                card = InfoCard("DNS Server", server)
                card.set_hexpand(True)
                box.append(card)
        else:
            lbl = Gtk.Label(label="No DNS servers")
            lbl.add_css_class("dim-label")
            lbl.set_xalign(0)
            box.append(lbl)

        return self._tab_scroll(box)

    def _build_routes_tab(self, dev: dict) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_margin_top(12)
        box.set_margin_start(12)
        box.set_margin_end(12)
        box.set_margin_bottom(12)

        routes = []
        try:
            routes = self._route_mgr.get_routes_for_interface(dev["name"])
        except Exception:
            pass

        if routes:
            for route in routes:
                dst = route.get("destination") or "—"
                gw = route.get("gateway") or "—"
                proto = route.get("protocol") or "—"
                metric = route.get("metric", 0)

                route_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
                route_card.add_css_class("info-card")
                route_card.set_hexpand(True)

                dst_lbl = Gtk.Label(label=f"Destination: {dst}")
                dst_lbl.set_xalign(0)
                dst_lbl.add_css_class("info-card-value")
                route_card.append(dst_lbl)

                detail_lbl = Gtk.Label(
                    label=f"Gateway: {gw}  •  Protocol: {proto}  •  Metric: {metric}"
                )
                detail_lbl.set_xalign(0)
                detail_lbl.add_css_class("dim-label")
                detail_lbl.add_css_class("caption")
                route_card.append(detail_lbl)

                box.append(route_card)
        else:
            lbl = Gtk.Label(label="No routes found")
            lbl.add_css_class("dim-label")
            lbl.set_xalign(0)
            box.append(lbl)

        return self._tab_scroll(box)

    def _build_advanced_tab(self, dev: dict) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.set_margin_top(12)
        box.set_margin_start(12)
        box.set_margin_end(12)
        box.set_margin_bottom(12)

        grid = Gtk.Grid()
        grid.set_column_spacing(8)
        grid.set_row_spacing(8)
        grid.set_hexpand(True)

        driver = dev.get("driver") or "—"
        mtu = str(dev.get("mtu") or "—")
        mac = dev.get("mac") or "—"
        dev_type = dev.get("type", "unknown")
        state = dev.get("state", "unknown")

        items = [
            ("Driver", driver),
            ("MTU", mtu),
            ("MAC Address", mac),
            ("Type", dev_type),
            ("State", state),
        ]

        for i, (label, value) in enumerate(items):
            card = InfoCard(label, value)
            card.set_hexpand(True)
            col = i % 2
            row = i // 2
            grid.attach(card, col, row, 1, 1)

        box.append(grid)

        return self._tab_scroll(box)

    # ------------------------------------------------------------------
    # Action handlers
    # ------------------------------------------------------------------

    def _on_toggle_iface(self, btn):
        if self._selected_iface is None:
            return
        dev = None
        try:
            dev = self._nm.get_device(self._selected_iface)
        except Exception:
            pass
        if dev is None:
            return

        state = dev.get("state", "unknown")
        is_up = (state == "activated")
        if is_up:
            subprocess.Popen(
                ["nmcli", "device", "disconnect", self._selected_iface],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        else:
            subprocess.Popen(
                ["nmcli", "device", "connect", self._selected_iface],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

    def _on_edit_ip(self, btn):
        if self._selected_iface is None:
            return
        dev = self._nm.get_device(self._selected_iface)
        if dev is None:
            return

        conn_id = dev.get("connection_id", "")
        current_ip = ", ".join(dev.get("ip4_addresses", [])) or ""
        current_gw = dev.get("gateway", "") or ""

        dialog = Gtk.Dialog(title=f"Edit IP — {self._selected_iface}", transient_for=self._win, modal=True)
        dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
        apply_btn = dialog.add_button("Apply", Gtk.ResponseType.OK)
        apply_btn.add_css_class("suggested-action")

        content = dialog.get_content_area()
        content.set_spacing(8)
        content.set_margin_start(16)
        content.set_margin_end(16)
        content.set_margin_top(12)
        content.set_margin_bottom(12)

        # DHCP vs Static toggle
        method_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        method_label = Gtk.Label(label="Method:")
        method_box.append(method_label)
        method_combo = Gtk.DropDown.new_from_strings(["DHCP (automatic)", "Manual (static)"])
        method_combo.set_selected(1 if current_ip else 0)
        method_box.append(method_combo)
        content.append(method_box)

        ip_entry = Gtk.Entry()
        ip_entry.set_placeholder_text("IP Address/Prefix (e.g. 192.168.1.100/24)")
        ip_entry.set_text(current_ip)
        content.append(ip_entry)

        gw_entry = Gtk.Entry()
        gw_entry.set_placeholder_text("Gateway (e.g. 192.168.1.1)")
        gw_entry.set_text(current_gw)
        content.append(gw_entry)

        def _on_response(dlg, response):
            if response == Gtk.ResponseType.OK and conn_id:
                method = "auto" if method_combo.get_selected() == 0 else "manual"
                ip_text = ip_entry.get_text().strip()
                gw_text = gw_entry.get_text().strip()

                if method == "auto":
                    subprocess.Popen(
                        ["nmcli", "connection", "modify", conn_id,
                         "ipv4.method", "auto", "ipv4.addresses", "", "ipv4.gateway", ""],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    )
                elif ip_text:
                    cmd = ["nmcli", "connection", "modify", conn_id,
                           "ipv4.method", "manual", "ipv4.addresses", ip_text]
                    if gw_text:
                        cmd.extend(["ipv4.gateway", gw_text])
                    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

                # Reactivate to apply
                subprocess.Popen(
                    ["nmcli", "connection", "up", conn_id],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                GLib.timeout_add(2000, self._deferred_refresh)
            dlg.destroy()

        dialog.connect("response", _on_response)
        dialog.present()

    def _on_edit_dns(self, btn):
        if self._selected_iface is None:
            return
        dev = self._nm.get_device(self._selected_iface)
        if dev is None:
            return

        conn_id = dev.get("connection_id", "")
        current_dns = " ".join(dev.get("dns_servers", []))

        dialog = Gtk.Dialog(title=f"Edit DNS — {self._selected_iface}", transient_for=self._win, modal=True)
        dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
        apply_btn = dialog.add_button("Apply", Gtk.ResponseType.OK)
        apply_btn.add_css_class("suggested-action")

        content = dialog.get_content_area()
        content.set_spacing(8)
        content.set_margin_start(16)
        content.set_margin_end(16)
        content.set_margin_top(12)
        content.set_margin_bottom(12)

        hint = Gtk.Label(label="Enter DNS servers separated by spaces:")
        hint.set_xalign(0)
        hint.add_css_class("dim-label")
        content.append(hint)

        dns_entry = Gtk.Entry()
        dns_entry.set_placeholder_text("e.g. 1.1.1.1 8.8.8.8")
        dns_entry.set_text(current_dns)
        content.append(dns_entry)

        # Quick presets
        presets_label = Gtk.Label(label="Quick presets:")
        presets_label.set_xalign(0)
        presets_label.add_css_class("dim-label")
        presets_label.add_css_class("caption")
        presets_label.set_margin_top(8)
        content.append(presets_label)

        presets_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        for name, servers in [("Cloudflare", "1.1.1.1 1.0.0.1"),
                               ("Google", "8.8.8.8 8.8.4.4"),
                               ("Quad9", "9.9.9.9 149.112.112.112")]:
            preset_btn = Gtk.Button(label=name)
            preset_btn.add_css_class("flat")
            preset_btn.connect("clicked", lambda b, s=servers: dns_entry.set_text(s))
            presets_box.append(preset_btn)
        content.append(presets_box)

        def _on_response(dlg, response):
            if response == Gtk.ResponseType.OK and conn_id:
                dns_text = dns_entry.get_text().strip()
                dns_servers = dns_text.replace(",", " ").split()

                subprocess.Popen(
                    ["nmcli", "connection", "modify", conn_id,
                     "ipv4.dns", " ".join(dns_servers)],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                # Reactivate to apply
                subprocess.Popen(
                    ["nmcli", "connection", "up", conn_id],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                GLib.timeout_add(2000, self._deferred_refresh)
            dlg.destroy()

        dialog.connect("response", _on_response)
        dialog.present()

    def _deferred_refresh(self):
        """Called after nmcli changes to refresh the UI."""
        self._populate_listbox()
        self._refresh_detail()
        return False

    # ------------------------------------------------------------------
    # Traffic / timers
    # ------------------------------------------------------------------

    def _start_timers(self):
        # Seed the poller with an initial reading
        try:
            self._poller.calc_rates()
        except Exception:
            pass

        if self._refresh_id is None:
            self._refresh_id = GLib.timeout_add_seconds(5, self._refresh_list)
        if self._traffic_id is None:
            self._traffic_id = GLib.timeout_add_seconds(1, self._update_traffic)

    def _update_traffic(self):
        rates = {}
        try:
            rates = self._poller.calc_rates()
        except Exception:
            pass

        # Aggregate totals for header bar
        total_rx = sum(r.get("rx_rate", 0.0) for r in rates.values())
        total_tx = sum(r.get("tx_rate", 0.0) for r in rates.values())
        try:
            self._win.update_traffic(
                f"↑ {format_rate(total_tx)}  ↓ {format_rate(total_rx)}"
            )
        except Exception:
            pass

        # Update sparkline + rates label for selected interface
        if self._selected_iface and self._selected_iface in rates:
            iface_rates = rates[self._selected_iface]
            rx = iface_rates.get("rx_rate", 0.0)
            tx = iface_rates.get("tx_rate", 0.0)
            if self._detail_rates_label is not None:
                self._detail_rates_label.set_text(
                    f"↑ {format_rate(tx)}  ↓ {format_rate(rx)}"
                )
            if self._detail_sparkline is not None:
                self._detail_sparkline.add_point(rx + tx)

        return True  # keep timer running

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _clear_panel(self, panel: Gtk.Box):
        while True:
            child = panel.get_first_child()
            if child is None:
                break
            panel.remove(child)
