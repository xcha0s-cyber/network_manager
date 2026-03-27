import subprocess

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, GLib

from backend.nm_client import NMClientWrapper
from ui.widgets import InfoCard


def _signal_bars(strength: int) -> str:
    """Return Unicode block-bar representation of signal strength."""
    if strength > 75:
        return "▂▄▆█"
    elif strength > 50:
        return "▂▄▆"
    elif strength > 25:
        return "▂▄"
    else:
        return "▂"


def _security_label(ap: dict) -> str:
    """Return a human-readable security type string for an AP dict."""
    wpa = ap.get("wpa_flags", 0)
    rsn = ap.get("rsn_flags", 0)
    if rsn:
        return "WPA2"
    elif wpa:
        return "WPA"
    else:
        return "Open"


class WiFiSection:
    """Handles the WiFi section: AP list panel and detail panel."""

    def __init__(self, window):
        self._win = window
        self._nm = NMClientWrapper()

        self._selected_ap = None
        self._listbox = None
        self._list_panel = None
        self._detail_panel = None
        self._scan_button = None
        self._scan_timer_id = None

    # ------------------------------------------------------------------
    # Public interface (called by window)
    # ------------------------------------------------------------------

    def show_list(self, panel: Gtk.Box):
        self._list_panel = panel

        # Header row: label + scan button
        header_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        header_box.set_margin_start(10)
        header_box.set_margin_top(8)
        header_box.set_margin_bottom(4)
        header_box.set_margin_end(6)

        header_label = Gtk.Label(label="WIFI NETWORKS")
        header_label.set_xalign(0)
        header_label.set_hexpand(True)
        header_label.add_css_class("heading")
        header_box.append(header_label)

        self._scan_button = Gtk.Button(label="Scan")
        self._scan_button.add_css_class("flat")
        self._scan_button.connect("clicked", self._on_scan)
        header_box.append(self._scan_button)

        panel.append(header_box)

        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        panel.append(sep)

        self._listbox = Gtk.ListBox()
        self._listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self._listbox.add_css_class("navigation-sidebar")
        self._listbox.connect("row-selected", self._on_ap_selected)
        panel.append(self._listbox)

        self._refresh_ap_list()

    def show_detail(self, panel: Gtk.Box):
        self._detail_panel = panel
        self._refresh_detail()

    # ------------------------------------------------------------------
    # AP list population
    # ------------------------------------------------------------------

    def _refresh_ap_list(self):
        """Fetch APs, deduplicate by SSID, sort by strength, rebuild rows."""
        if self._listbox is None:
            return

        aps = []
        try:
            aps = self._nm.get_wifi_access_points()
        except Exception:
            pass

        # Deduplicate by SSID — keep the strongest signal per SSID
        seen: dict = {}
        for ap in aps:
            ssid = ap.get("ssid") or ""
            strength = ap.get("strength", 0)
            if ssid not in seen or strength > seen[ssid].get("strength", 0):
                seen[ssid] = ap

        sorted_aps = sorted(seen.values(), key=lambda a: a.get("strength", 0), reverse=True)

        # Clear existing rows
        while True:
            child = self._listbox.get_first_child()
            if child is None:
                break
            self._listbox.remove(child)

        for ap in sorted_aps:
            row_widget = self._build_ap_row(ap)
            row = Gtk.ListBoxRow()
            row.set_child(row_widget)
            row._ap_data = ap
            self._listbox.append(row)

        # Restore selection if possible
        if self._selected_ap is not None:
            selected_bssid = self._selected_ap.get("bssid")
            child = self._listbox.get_first_child()
            while child is not None:
                if hasattr(child, "_ap_data") and child._ap_data.get("bssid") == selected_bssid:
                    self._listbox.select_row(child)
                    break
                child = child.get_next_sibling()

    def _build_ap_row(self, ap: dict) -> Gtk.Box:
        """Build a list row widget for an AP."""
        ssid = ap.get("ssid") or "(hidden)"
        strength = ap.get("strength", 0)
        freq = ap.get("frequency", 0)
        security = _security_label(ap)

        outer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        outer.set_margin_top(6)
        outer.set_margin_bottom(6)
        outer.set_margin_start(8)
        outer.set_margin_end(8)
        outer._ap_data = ap

        # Left: SSID name + security/frequency detail
        info_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        info_box.set_hexpand(True)

        name_label = Gtk.Label(label=ssid)
        name_label.set_xalign(0)
        name_label.add_css_class("heading")
        info_box.append(name_label)

        detail_text = f"{security}  •  {freq} MHz"
        detail_label = Gtk.Label(label=detail_text)
        detail_label.set_xalign(0)
        detail_label.add_css_class("dim-label")
        detail_label.add_css_class("caption")
        info_box.append(detail_label)

        outer.append(info_box)

        # Right: signal bars
        bars_label = Gtk.Label(label=_signal_bars(strength))
        bars_label.set_valign(Gtk.Align.CENTER)
        bars_label.add_css_class("caption")
        outer.append(bars_label)

        return outer

    # ------------------------------------------------------------------
    # Selection
    # ------------------------------------------------------------------

    def _on_ap_selected(self, listbox, row):
        if row is not None and hasattr(row, "_ap_data"):
            self._selected_ap = row._ap_data
        else:
            self._selected_ap = None
        if self._detail_panel is not None:
            self._refresh_detail()

    # ------------------------------------------------------------------
    # Detail panel
    # ------------------------------------------------------------------

    def _refresh_detail(self):
        if self._detail_panel is None:
            return
        self._clear_panel(self._detail_panel)

        if self._selected_ap is None:
            placeholder = Gtk.Label(label="Scan and select a network")
            placeholder.add_css_class("dim-label")
            placeholder.set_vexpand(True)
            placeholder.set_hexpand(True)
            placeholder.set_valign(Gtk.Align.CENTER)
            placeholder.set_halign(Gtk.Align.CENTER)
            self._detail_panel.append(placeholder)
            return

        self._show_ap_detail()

    def _show_ap_detail(self):
        """Render the detail view for the selected AP."""
        ap = self._selected_ap
        if ap is None:
            return

        ssid = ap.get("ssid") or "(hidden)"
        strength = ap.get("strength", 0)
        freq = ap.get("frequency", 0)
        bssid = ap.get("bssid") or "—"
        security = _security_label(ap)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        outer.set_margin_top(16)
        outer.set_margin_start(16)
        outer.set_margin_end(16)
        outer.set_margin_bottom(16)
        outer.set_hexpand(True)

        # Title
        title_label = Gtk.Label(label=ssid)
        title_label.set_xalign(0)
        title_label.add_css_class("title-2")
        outer.append(title_label)

        # InfoCard grid
        grid = Gtk.Grid()
        grid.set_column_spacing(8)
        grid.set_row_spacing(8)
        grid.set_hexpand(True)

        signal_card = InfoCard("Signal Strength", f"{strength}%")
        signal_card.set_hexpand(True)

        freq_card = InfoCard("Frequency (MHz)", str(freq))
        freq_card.set_hexpand(True)

        bssid_card = InfoCard("BSSID", bssid)
        bssid_card.set_hexpand(True)

        security_card = InfoCard("Security", security)
        security_card.set_hexpand(True)

        grid.attach(signal_card, 0, 0, 1, 1)
        grid.attach(freq_card, 1, 0, 1, 1)
        grid.attach(bssid_card, 0, 1, 1, 1)
        grid.attach(security_card, 1, 1, 1, 1)

        outer.append(grid)

        # Connect button
        connect_btn = Gtk.Button(label="Connect")
        connect_btn.add_css_class("suggested-action")
        connect_btn.set_halign(Gtk.Align.START)
        connect_btn.connect("clicked", self._on_connect, ap)
        outer.append(connect_btn)

        self._detail_panel.append(outer)

    # ------------------------------------------------------------------
    # Action handlers
    # ------------------------------------------------------------------

    def _on_scan(self, button):
        """Trigger a WiFi scan; re-enable and refresh after 3 seconds."""
        try:
            self._nm.request_wifi_scan()
        except Exception:
            pass

        button.set_label("Scanning...")
        button.set_sensitive(False)

        # Cancel any pending restore timer
        if self._scan_timer_id is not None:
            GLib.source_remove(self._scan_timer_id)

        def _after_scan():
            self._refresh_ap_list()
            button.set_label("Scan")
            button.set_sensitive(True)
            self._scan_timer_id = None
            return False  # one-shot

        self._scan_timer_id = GLib.timeout_add(3000, _after_scan)

    def _on_connect(self, button, ap: dict):
        """Connect to the selected AP via nmcli."""
        bssid = ap.get("bssid")
        if not bssid:
            return
        subprocess.Popen(
            ["nmcli", "device", "wifi", "connect", bssid],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _clear_panel(self, panel: Gtk.Box):
        while True:
            child = panel.get_first_child()
            if child is None:
                break
            panel.remove(child)
