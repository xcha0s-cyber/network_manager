import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk

from backend.docker_net import DockerNetInfo
from ui.widgets import InfoCard


class DockerSection:
    """Handles the Docker section: network list panel and detail panel."""

    def __init__(self, window):
        self._win = window
        self._docker = DockerNetInfo()

        self._selected_net = None
        self._networks = []
        self._listbox = None
        self._list_panel = None
        self._detail_panel = None

    # ------------------------------------------------------------------
    # Public interface (called by window)
    # ------------------------------------------------------------------

    def show_list(self, panel: Gtk.Box):
        self._list_panel = panel

        if not self._docker.is_available():
            msg = Gtk.Label(label="Docker is not available")
            msg.add_css_class("dim-label")
            msg.set_vexpand(True)
            msg.set_hexpand(True)
            msg.set_valign(Gtk.Align.CENTER)
            msg.set_halign(Gtk.Align.CENTER)
            msg.set_margin_top(16)
            panel.append(msg)
            return

        header = Gtk.Label(label="DOCKER NETWORKS")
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
        self._listbox.connect("row-selected", self._on_net_selected)
        panel.append(self._listbox)

        self._refresh_list()

    def show_detail(self, panel: Gtk.Box):
        self._detail_panel = panel
        self._refresh_detail()

    # ------------------------------------------------------------------
    # List refresh
    # ------------------------------------------------------------------

    def _refresh_list(self):
        if self._listbox is None:
            return

        self._networks = []
        try:
            self._networks = self._docker.get_networks()
        except Exception:
            pass

        # Remove existing rows
        while True:
            child = self._listbox.get_first_child()
            if child is None:
                break
            self._listbox.remove(child)

        for net in self._networks:
            row_widget = self._build_row(net)
            row = Gtk.ListBoxRow()
            row.set_child(row_widget)
            row._net_name = net["name"]
            self._listbox.append(row)

        # Restore selection
        if self._selected_net is not None:
            child = self._listbox.get_first_child()
            while child is not None:
                if hasattr(child, "_net_name") and child._net_name == self._selected_net:
                    self._listbox.select_row(child)
                    break
                child = child.get_next_sibling()

    def _build_row(self, net: dict) -> Gtk.Widget:
        """Build a list row widget for a Docker network."""
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        box.set_margin_top(6)
        box.set_margin_bottom(6)
        box.set_margin_start(8)
        box.set_margin_end(8)

        name_label = Gtk.Label(label=net["name"])
        name_label.set_xalign(0)
        name_label.add_css_class("heading")
        box.append(name_label)

        driver = net.get("driver") or "—"
        subnet = net.get("subnet") or "—"
        detail_text = f"{driver} · {subnet}"
        detail_label = Gtk.Label(label=detail_text)
        detail_label.set_xalign(0)
        detail_label.add_css_class("dim-label")
        detail_label.add_css_class("caption")
        box.append(detail_label)

        containers = net.get("containers", [])
        if len(containers) > 0:
            count = len(containers)
            noun = "container" if count == 1 else "containers"
            count_label = Gtk.Label(label=f"{count} {noun}")
            count_label.set_xalign(0)
            count_label.add_css_class("caption")
            box.append(count_label)

        return box

    # ------------------------------------------------------------------
    # Selection
    # ------------------------------------------------------------------

    def _on_net_selected(self, listbox, row):
        if row is not None and hasattr(row, "_net_name"):
            self._selected_net = row._net_name
        else:
            self._selected_net = None
        if self._detail_panel is not None:
            self._refresh_detail()

    # ------------------------------------------------------------------
    # Detail panel
    # ------------------------------------------------------------------

    def _refresh_detail(self):
        if self._detail_panel is None:
            return

        self._clear_panel(self._detail_panel)

        if self._selected_net is None:
            placeholder = Gtk.Label(label="Select a network")
            placeholder.add_css_class("dim-label")
            placeholder.set_vexpand(True)
            placeholder.set_hexpand(True)
            placeholder.set_valign(Gtk.Align.CENTER)
            placeholder.set_halign(Gtk.Align.CENTER)
            self._detail_panel.append(placeholder)
            return

        # Find the selected network dict
        net = None
        for n in self._networks:
            if n["name"] == self._selected_net:
                net = n
                break

        if net is None:
            placeholder = Gtk.Label(label=f"Network '{self._selected_net}' not found")
            placeholder.add_css_class("dim-label")
            placeholder.set_vexpand(True)
            placeholder.set_hexpand(True)
            placeholder.set_valign(Gtk.Align.CENTER)
            placeholder.set_halign(Gtk.Align.CENTER)
            self._detail_panel.append(placeholder)
            return

        self._show_detail(net)

    def _show_detail(self, net: dict):
        """Populate the detail panel for the given network dict."""
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        outer.set_margin_top(16)
        outer.set_margin_start(16)
        outer.set_margin_end(16)
        outer.set_margin_bottom(16)
        outer.set_hexpand(True)
        self._detail_panel.append(outer)

        # Title
        title = Gtk.Label(label=net["name"])
        title.set_xalign(0)
        title.add_css_class("title-2")
        outer.append(title)

        # Info cards grid: Driver, Scope, Subnet, Gateway
        grid = Gtk.Grid()
        grid.set_column_spacing(8)
        grid.set_row_spacing(8)
        grid.set_hexpand(True)

        driver_card = InfoCard("Driver", net.get("driver") or "—")
        driver_card.set_hexpand(True)

        scope_card = InfoCard("Scope", net.get("scope") or "—")
        scope_card.set_hexpand(True)

        subnet_card = InfoCard("Subnet", net.get("subnet") or "—")
        subnet_card.set_hexpand(True)

        gateway_card = InfoCard("Gateway", net.get("gateway") or "—")
        gateway_card.set_hexpand(True)

        grid.attach(driver_card, 0, 0, 1, 1)
        grid.attach(scope_card, 1, 0, 1, 1)
        grid.attach(subnet_card, 0, 1, 1, 1)
        grid.attach(gateway_card, 1, 1, 1, 1)

        outer.append(grid)

        # Containers section
        containers = net.get("containers", [])

        containers_title = Gtk.Label(label="CONTAINERS")
        containers_title.set_xalign(0)
        containers_title.add_css_class("heading")
        containers_title.set_margin_top(8)
        outer.append(containers_title)

        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        outer.append(sep)

        if not containers:
            no_containers = Gtk.Label(label="No containers on this network")
            no_containers.set_xalign(0)
            no_containers.add_css_class("dim-label")
            no_containers.set_margin_top(4)
            outer.append(no_containers)
        else:
            for cinfo in containers:
                container_row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
                container_row.add_css_class("info-card")
                container_row.set_hexpand(True)
                container_row.set_margin_top(4)

                cname = cinfo.get("name") or cinfo.get("id") or "unknown"
                name_lbl = Gtk.Label(label=cname)
                name_lbl.set_xalign(0)
                name_lbl.add_css_class("info-card-value")
                container_row.append(name_lbl)

                ipv4 = cinfo.get("ipv4") or "—"
                # Strip CIDR suffix if present for display
                ipv4_display = ipv4.split("/")[0] if "/" in ipv4 else ipv4
                ip_lbl = Gtk.Label(label=f"IPv4: {ipv4_display}")
                ip_lbl.set_xalign(0)
                ip_lbl.add_css_class("dim-label")
                ip_lbl.add_css_class("caption")
                container_row.append(ip_lbl)

                outer.append(container_row)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _clear_panel(self, panel: Gtk.Box):
        while True:
            child = panel.get_first_child()
            if child is None:
                break
            panel.remove(child)
