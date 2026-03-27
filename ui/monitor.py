import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, GLib

from backend.traffic import TrafficPoller, format_rate
from backend.conntrack import ConntrackReader, reverse_dns
from ui.widgets import SparklineDrawing


class MonitorSection:
    """Handles the Monitor section: traffic stats and connection tracker."""

    def __init__(self, window):
        self._win = window
        self._poller = TrafficPoller()
        self._conntrack = ConntrackReader()

        self._list_panel = None
        self._detail_panel = None

        # Current tab: "traffic" or "connections"
        self._current_tab = "traffic"
        self._filter_text = ""

        # Traffic view widgets
        self._traffic_box = None
        self._sparklines = {}  # iface -> SparklineDrawing

        # Connections view widgets
        self._conn_box = None
        self._search_entry = None

        # Timer IDs
        self._traffic_timer_id = None
        self._conn_timer_id = None

    # ------------------------------------------------------------------
    # Public interface (called by window)
    # ------------------------------------------------------------------

    def show_list(self, panel: Gtk.Box):
        self._list_panel = panel

        header = Gtk.Label(label="MONITOR")
        header.set_xalign(0)
        header.set_margin_start(10)
        header.set_margin_top(8)
        header.set_margin_bottom(4)
        header.add_css_class("heading")
        panel.append(header)

        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        panel.append(sep)

        listbox = Gtk.ListBox()
        listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        listbox.add_css_class("navigation-sidebar")
        listbox.connect("row-selected", self._on_tab_selected)
        panel.append(listbox)

        for tab_name in ("Traffic Stats", "Connection Tracker"):
            label = Gtk.Label(label=tab_name)
            label.set_xalign(0)
            label.set_margin_top(8)
            label.set_margin_bottom(8)
            label.set_margin_start(10)
            label.set_margin_end(10)
            label.tab_name = tab_name

            row = Gtk.ListBoxRow()
            row.set_child(label)
            row.tab_name = tab_name
            listbox.append(row)

        # Select the first row by default
        first = listbox.get_row_at_index(0)
        if first is not None:
            listbox.select_row(first)

    def show_detail(self, panel: Gtk.Box):
        self._detail_panel = panel
        self._current_tab = "traffic"
        self._show_traffic()
        self._start_timers()

    # ------------------------------------------------------------------
    # Tab switching
    # ------------------------------------------------------------------

    def _on_tab_selected(self, listbox, row):
        if row is None:
            return
        tab_name = getattr(row, "tab_name", None)
        if tab_name == "Traffic Stats":
            self._current_tab = "traffic"
            self._show_traffic()
        elif tab_name == "Connection Tracker":
            self._current_tab = "connections"
            self._show_connections()

    # ------------------------------------------------------------------
    # Traffic view
    # ------------------------------------------------------------------

    def _show_traffic(self):
        if self._detail_panel is None:
            return
        self._clear_panel(self._detail_panel)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        outer.set_margin_top(16)
        outer.set_margin_start(16)
        outer.set_margin_end(16)
        outer.set_margin_bottom(16)
        outer.set_hexpand(True)
        self._detail_panel.append(outer)

        title = Gtk.Label(label="Traffic Stats")
        title.set_xalign(0)
        title.add_css_class("title-2")
        outer.append(title)

        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        outer.append(sep)

        self._traffic_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self._traffic_box.set_hexpand(True)
        outer.append(self._traffic_box)

        self._update_traffic()

    def _update_traffic(self):
        if self._current_tab != "traffic" or self._traffic_box is None:
            return True

        rates = {}
        try:
            rates = self._poller.calc_rates()
        except Exception:
            pass

        self._clear_panel(self._traffic_box)

        for iface in sorted(rates.keys()):
            iface_rates = rates[iface]
            tx = iface_rates.get("tx_rate", 0.0)
            rx = iface_rates.get("rx_rate", 0.0)

            row_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            row_box.add_css_class("info-card")
            row_box.set_hexpand(True)

            info_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            info_row.set_hexpand(True)

            name_label = Gtk.Label(label=iface)
            name_label.set_xalign(0)
            name_label.set_size_request(120, -1)
            name_label.add_css_class("heading")
            info_row.append(name_label)

            tx_label = Gtk.Label(label=f"▲ {format_rate(tx)}")
            tx_label.set_xalign(0)
            tx_label.add_css_class("status-up")
            tx_label.set_hexpand(True)
            info_row.append(tx_label)

            rx_label = Gtk.Label(label=f"▼ {format_rate(rx)}")
            rx_label.set_xalign(0)
            info_row.append(rx_label)

            row_box.append(info_row)

            # Cached sparkline per interface
            if iface not in self._sparklines:
                self._sparklines[iface] = SparklineDrawing(
                    color=(0.282, 0.714, 0.522, 1.0)
                )
                self._sparklines[iface].set_hexpand(True)
                self._sparklines[iface].add_css_class("sparkline")

            sparkline = self._sparklines[iface]
            sparkline.add_point(tx + rx)

            # Re-parent: remove from old parent if needed
            parent = sparkline.get_parent()
            if parent is not None:
                parent.remove(sparkline)

            row_box.append(sparkline)
            self._traffic_box.append(row_box)

        if not rates:
            placeholder = Gtk.Label(label="No network interfaces found")
            placeholder.add_css_class("dim-label")
            self._traffic_box.append(placeholder)

        return True  # keep timer running

    # ------------------------------------------------------------------
    # Connections view
    # ------------------------------------------------------------------

    def _show_connections(self):
        if self._detail_panel is None:
            return
        self._clear_panel(self._detail_panel)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        outer.set_margin_top(16)
        outer.set_margin_start(16)
        outer.set_margin_end(16)
        outer.set_margin_bottom(16)
        outer.set_hexpand(True)
        outer.set_vexpand(True)
        self._detail_panel.append(outer)

        title = Gtk.Label(label="Connection Tracker")
        title.set_xalign(0)
        title.add_css_class("title-2")
        outer.append(title)

        self._search_entry = Gtk.SearchEntry()
        self._search_entry.set_placeholder_text("Filter connections…")
        self._search_entry.connect("search-changed", self._on_search_changed)
        outer.append(self._search_entry)

        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        outer.append(sep)

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_vexpand(True)
        scroll.set_hexpand(True)

        self._conn_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self._conn_box.set_hexpand(True)
        scroll.set_child(self._conn_box)
        outer.append(scroll)

        self._update_connections()

    def _on_search_changed(self, entry):
        self._filter_text = entry.get_text().strip().lower()
        if self._current_tab == "connections":
            self._update_connections()

    def _update_connections(self):
        if self._current_tab != "connections" or self._conn_box is None:
            return True

        connections = []
        try:
            connections = self._conntrack.read_with_dns()
        except Exception:
            pass

        self._clear_panel(self._conn_box)

        filter_text = self._filter_text

        shown = 0
        for conn in connections:
            proto = conn.get("protocol", "?").upper()
            src = conn.get("src", "?")
            sport = conn.get("sport")
            dst = conn.get("dst", "?")
            dport = conn.get("dport")
            hostname = conn.get("dst_hostname") or dst
            tx_bytes = conn.get("tx_bytes")
            rx_bytes = conn.get("rx_bytes")

            sport_str = f":{sport}" if sport is not None else ""
            dport_str = f":{dport}" if dport is not None else ""

            tx_str = f"▲{_fmt_bytes(tx_bytes)}" if tx_bytes is not None else ""
            rx_str = f"▼{_fmt_bytes(rx_bytes)}" if rx_bytes is not None else ""
            bytes_str = f"  {tx_str} {rx_str}".rstrip() if (tx_str or rx_str) else ""

            line_text = f"{proto} {src}{sport_str} → {hostname}{dport_str}{bytes_str}"

            # Apply filter
            if filter_text and filter_text not in line_text.lower():
                continue

            entry_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            entry_box.set_hexpand(True)
            entry_box.set_margin_top(2)
            entry_box.set_margin_bottom(2)

            conn_label = Gtk.Label(label=line_text)
            conn_label.set_xalign(0)
            conn_label.set_hexpand(True)
            conn_label.set_ellipsize(3)  # PANGO_ELLIPSIZE_END
            conn_label.add_css_class("caption")
            entry_box.append(conn_label)

            block_btn = Gtk.Button(label="Block")
            block_btn.add_css_class("destructive-action")
            block_btn.add_css_class("flat")
            block_ip_val = dst
            block_btn.connect("clicked", self._on_block, block_ip_val)
            entry_box.append(block_btn)

            self._conn_box.append(entry_box)
            shown += 1

        if shown == 0:
            if not connections:
                hint = Gtk.Label()
                hint.set_markup(
                    "No connections found.\n"
                    "<span size='small' alpha='70%'>"
                    "conntrack requires root access and the nf_conntrack kernel module.\n"
                    "Try running with sudo or: modprobe nf_conntrack"
                    "</span>"
                )
                hint.set_xalign(0)
                hint.set_wrap(True)
                hint.add_css_class("dim-label")
                self._conn_box.append(hint)
            else:
                no_match = Gtk.Label(label="No connections match the filter")
                no_match.add_css_class("dim-label")
                no_match.set_xalign(0)
                self._conn_box.append(no_match)

        return True  # keep timer running

    def _on_block(self, button, ip):
        try:
            from backend.firewall import FirewallManager
            fw = FirewallManager()
            fw.block_ip(ip)
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Timers
    # ------------------------------------------------------------------

    def _start_timers(self):
        # Seed poller
        try:
            self._poller.calc_rates()
        except Exception:
            pass

        if self._traffic_timer_id is None:
            self._traffic_timer_id = GLib.timeout_add_seconds(1, self._update_traffic)
        if self._conn_timer_id is None:
            self._conn_timer_id = GLib.timeout_add_seconds(2, self._update_connections)

    def stop_timers(self):
        if self._traffic_timer_id is not None:
            GLib.source_remove(self._traffic_timer_id)
            self._traffic_timer_id = None
        if self._conn_timer_id is not None:
            GLib.source_remove(self._conn_timer_id)
            self._conn_timer_id = None

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _clear_panel(self, panel: Gtk.Box):
        while True:
            child = panel.get_first_child()
            if child is None:
                break
            panel.remove(child)


def _fmt_bytes(num_bytes):
    """Compact byte formatter for connection list."""
    if num_bytes is None:
        return ""
    if num_bytes < 1024:
        return f"{num_bytes}B"
    elif num_bytes < 1024 ** 2:
        return f"{num_bytes / 1024:.0f}K"
    elif num_bytes < 1024 ** 3:
        return f"{num_bytes / 1024 ** 2:.1f}M"
    else:
        return f"{num_bytes / 1024 ** 3:.1f}G"
