import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk

from backend.dns import DNSInfo
from ui.widgets import InfoCard

# Keys used to identify list rows
_VIEW_SYSTEM = "system"
_VIEW_PER_INTERFACE = "per_interface"


class DNSSection:
    """Handles the DNS section: system DNS and per-interface DNS views."""

    def __init__(self, window):
        self._win = window
        self._dns = DNSInfo()

        self._selected_view = None
        self._listbox = None
        self._list_panel = None
        self._detail_panel = None

    # ------------------------------------------------------------------
    # Public interface (called by window)
    # ------------------------------------------------------------------

    def show_list(self, panel: Gtk.Box):
        self._list_panel = panel

        header = Gtk.Label(label="DNS")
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
        self._listbox.connect("row-selected", self._on_row_selected)
        panel.append(self._listbox)

        for label, view_key in [
            ("System DNS", _VIEW_SYSTEM),
            ("Per-Interface DNS", _VIEW_PER_INTERFACE),
        ]:
            row_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            row_box.set_margin_top(6)
            row_box.set_margin_bottom(6)
            row_box.set_margin_start(8)
            row_box.set_margin_end(8)
            row_box._view_key = view_key

            name_label = Gtk.Label(label=label)
            name_label.set_xalign(0)
            name_label.add_css_class("heading")
            row_box.append(name_label)

            row = Gtk.ListBoxRow()
            row.set_child(row_box)
            self._listbox.append(row)

    def show_detail(self, panel: Gtk.Box):
        self._detail_panel = panel
        self._refresh_detail()

    # ------------------------------------------------------------------
    # Selection
    # ------------------------------------------------------------------

    def _on_row_selected(self, listbox, row):
        if row is not None:
            child = row.get_child()
            if child is not None and hasattr(child, "_view_key"):
                self._selected_view = child._view_key
            else:
                self._selected_view = None
        else:
            self._selected_view = None

        if self._detail_panel is not None:
            self._refresh_detail()

    # ------------------------------------------------------------------
    # Detail panel dispatch
    # ------------------------------------------------------------------

    def _refresh_detail(self):
        if self._detail_panel is None:
            return

        self._clear_panel(self._detail_panel)

        if self._selected_view is None:
            placeholder = Gtk.Label(label="Select a DNS view")
            placeholder.add_css_class("dim-label")
            placeholder.set_vexpand(True)
            placeholder.set_hexpand(True)
            placeholder.set_valign(Gtk.Align.CENTER)
            placeholder.set_halign(Gtk.Align.CENTER)
            self._detail_panel.append(placeholder)
            return

        if self._selected_view == _VIEW_SYSTEM:
            self._show_system_dns(self._detail_panel)
        elif self._selected_view == _VIEW_PER_INTERFACE:
            self._show_per_interface(self._detail_panel)

    # ------------------------------------------------------------------
    # System DNS view
    # ------------------------------------------------------------------

    def _show_system_dns(self, panel: Gtk.Box):
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        outer.set_margin_top(16)
        outer.set_margin_start(16)
        outer.set_margin_end(16)
        outer.set_margin_bottom(16)
        outer.set_hexpand(True)
        panel.append(outer)

        title = Gtk.Label(label="System DNS")
        title.set_xalign(0)
        title.add_css_class("title-2")
        outer.append(title)

        # DNS source card
        try:
            dns_source = self._dns.get_dns_source()
        except Exception:
            dns_source = "Unknown"

        source_card = InfoCard("DNS Source", dns_source)
        source_card.set_hexpand(True)
        outer.append(source_card)

        # DNS server list
        servers_title = Gtk.Label(label="DNS SERVERS")
        servers_title.set_xalign(0)
        servers_title.add_css_class("heading")
        servers_title.set_margin_top(8)
        outer.append(servers_title)

        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        outer.append(sep)

        try:
            servers = self._dns.get_system_dns()
        except Exception:
            servers = []

        if servers:
            for i, server in enumerate(servers):
                card = InfoCard(f"Server {i + 1}", server)
                card.set_hexpand(True)
                outer.append(card)
        else:
            no_servers = Gtk.Label(label="No DNS servers found in /etc/resolv.conf")
            no_servers.set_xalign(0)
            no_servers.add_css_class("dim-label")
            no_servers.set_margin_top(4)
            outer.append(no_servers)

    # ------------------------------------------------------------------
    # Per-interface DNS view
    # ------------------------------------------------------------------

    def _show_per_interface(self, panel: Gtk.Box):
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        outer.set_margin_top(16)
        outer.set_margin_start(16)
        outer.set_margin_end(16)
        outer.set_margin_bottom(16)
        outer.set_hexpand(True)
        panel.append(outer)

        title = Gtk.Label(label="Per-Interface DNS")
        title.set_xalign(0)
        title.add_css_class("title-2")
        outer.append(title)

        try:
            per_iface = self._dns.get_per_interface_dns()
        except Exception:
            per_iface = {}

        if not per_iface:
            no_data = Gtk.Label(label="No per-interface DNS servers found")
            no_data.set_xalign(0)
            no_data.add_css_class("dim-label")
            no_data.set_margin_top(4)
            outer.append(no_data)
            return

        for iface_name, servers in per_iface.items():
            # Interface heading
            iface_label = Gtk.Label(label=iface_name.upper())
            iface_label.set_xalign(0)
            iface_label.add_css_class("heading")
            iface_label.set_margin_top(8)
            outer.append(iface_label)

            sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
            outer.append(sep)

            for i, server in enumerate(servers):
                card = InfoCard(f"Server {i + 1}", server)
                card.set_hexpand(True)
                outer.append(card)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _clear_panel(self, panel: Gtk.Box):
        while True:
            child = panel.get_first_child()
            if child is None:
                break
            panel.remove(child)
