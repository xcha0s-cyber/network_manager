import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Adw, GLib

from backend.routes import RouteManager, DisabledRoutesStore
from ui.widgets import InfoCard


class RoutesSection:
    """Handles the Routes section: routing table and disabled routes."""

    def __init__(self, window):
        self._win = window
        self._mgr = RouteManager()
        self._store = DisabledRoutesStore()

        self._list_panel = None
        self._detail_panel = None

        # Current sub-view: "active" or "disabled"
        self._current_view = "active"

        # Container for the scrollable route rows (active view)
        self._routes_box = None

        # Container for disabled routes rows
        self._disabled_box = None

        # Timer ID for 10s refresh
        self._timer_id = None

    # ------------------------------------------------------------------
    # Public interface (called by window)
    # ------------------------------------------------------------------

    def show_list(self, panel: Gtk.Box):
        self._list_panel = panel

        header = Gtk.Label(label="ROUTES")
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

        for tab_name in ("Active Routes", "Disabled Routes"):
            label = Gtk.Label(label=tab_name)
            label.set_xalign(0)
            label.set_margin_top(8)
            label.set_margin_bottom(8)
            label.set_margin_start(10)
            label.set_margin_end(10)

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
        self._current_view = "active"
        self._show_active()
        self._start_timer()

    # ------------------------------------------------------------------
    # Tab switching
    # ------------------------------------------------------------------

    def _on_tab_selected(self, listbox, row):
        if row is None:
            return
        tab_name = getattr(row, "tab_name", None)
        if tab_name == "Active Routes":
            self._current_view = "active"
            self._show_active()
        elif tab_name == "Disabled Routes":
            self._current_view = "disabled"
            self._show_disabled()

    # ------------------------------------------------------------------
    # Active Routes view
    # ------------------------------------------------------------------

    def _show_active(self):
        if self._detail_panel is None:
            return
        self._clear_panel(self._detail_panel)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        outer.set_margin_top(16)
        outer.set_margin_start(16)
        outer.set_margin_end(16)
        outer.set_margin_bottom(16)
        outer.set_hexpand(True)
        outer.set_vexpand(True)
        self._detail_panel.append(outer)

        # Title row with Add Route button
        title_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        title_row.set_hexpand(True)

        title = Gtk.Label(label="Routing Table")
        title.set_xalign(0)
        title.add_css_class("title-2")
        title.set_hexpand(True)
        title_row.append(title)

        add_btn = Gtk.Button(label="+ Add Route")
        add_btn.add_css_class("suggested-action")
        add_btn.connect("clicked", self._on_add_route)
        title_row.append(add_btn)

        outer.append(title_row)

        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        outer.append(sep)

        # Scrollable list of route rows
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_vexpand(True)
        scroll.set_hexpand(True)

        self._routes_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self._routes_box.set_hexpand(True)
        scroll.set_child(self._routes_box)
        outer.append(scroll)

        self._refresh_routes()

    def _refresh_routes(self):
        if self._current_view != "active" or self._routes_box is None:
            return True

        routes = []
        try:
            routes = self._mgr.get_routes()
        except Exception:
            pass

        self._clear_panel(self._routes_box)

        if not routes:
            placeholder = Gtk.Label(label="No routes found")
            placeholder.add_css_class("dim-label")
            placeholder.set_xalign(0)
            self._routes_box.append(placeholder)
            return True

        for route in routes:
            row = self._build_active_route_row(route)
            self._routes_box.append(row)

        return True  # keep timer running

    def _build_active_route_row(self, route: dict) -> Gtk.Widget:
        """Build a single row widget for an active route."""
        destination = route.get("destination", "")
        gateway = route.get("gateway", "") or "—"
        interface = route.get("interface", "")
        metric = route.get("metric", 0)

        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        row.add_css_class("info-card")
        row.set_hexpand(True)
        row.set_margin_top(2)
        row.set_margin_bottom(2)

        # Destination (140px)
        dest_label = Gtk.Label(label=destination or "—")
        dest_label.set_xalign(0)
        dest_label.set_size_request(140, -1)
        dest_label.add_css_class("heading")
        dest_label.set_ellipsize(3)  # PANGO_ELLIPSIZE_END
        row.append(dest_label)

        # Via gateway (120px, dim-label)
        gw_label = Gtk.Label(label=f"via {gateway}")
        gw_label.set_xalign(0)
        gw_label.set_size_request(120, -1)
        gw_label.add_css_class("dim-label")
        gw_label.set_ellipsize(3)
        row.append(gw_label)

        # Interface (80px)
        iface_label = Gtk.Label(label=interface or "—")
        iface_label.set_xalign(0)
        iface_label.set_size_request(80, -1)
        iface_label.set_ellipsize(3)
        row.append(iface_label)

        # Metric (dim-label caption), expands to fill remaining space
        metric_label = Gtk.Label(label=f"metric {metric}")
        metric_label.set_xalign(0)
        metric_label.add_css_class("dim-label")
        metric_label.add_css_class("caption")
        metric_label.set_hexpand(True)
        row.append(metric_label)

        # Disable button (flat)
        disable_btn = Gtk.Button(label="Disable")
        disable_btn.add_css_class("flat")
        disable_btn.connect("clicked", self._on_disable_route, route)
        row.append(disable_btn)

        # Delete button (destructive, flat)
        delete_btn = Gtk.Button(label="Delete")
        delete_btn.add_css_class("destructive-action")
        delete_btn.add_css_class("flat")
        delete_btn.connect("clicked", self._on_delete_route, route)
        row.append(delete_btn)

        return row

    # ------------------------------------------------------------------
    # Disabled Routes view
    # ------------------------------------------------------------------

    def _show_disabled(self):
        if self._detail_panel is None:
            return
        self._clear_panel(self._detail_panel)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        outer.set_margin_top(16)
        outer.set_margin_start(16)
        outer.set_margin_end(16)
        outer.set_margin_bottom(16)
        outer.set_hexpand(True)
        outer.set_vexpand(True)
        self._detail_panel.append(outer)

        title = Gtk.Label(label="Disabled Routes")
        title.set_xalign(0)
        title.add_css_class("title-2")
        outer.append(title)

        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        outer.append(sep)

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_vexpand(True)
        scroll.set_hexpand(True)

        self._disabled_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self._disabled_box.set_hexpand(True)
        scroll.set_child(self._disabled_box)
        outer.append(scroll)

        self._refresh_disabled()

    def _refresh_disabled(self):
        if self._disabled_box is None:
            return

        self._clear_panel(self._disabled_box)

        disabled = []
        try:
            disabled = self._store.get_all()
        except Exception:
            pass

        if not disabled:
            placeholder = Gtk.Label(label="No disabled routes")
            placeholder.add_css_class("dim-label")
            placeholder.set_xalign(0)
            self._disabled_box.append(placeholder)
            return

        for route in disabled:
            row = self._build_disabled_route_row(route)
            self._disabled_box.append(row)

    def _build_disabled_route_row(self, route: dict) -> Gtk.Widget:
        """Build a single row widget for a disabled route."""
        destination = route.get("destination", "")
        gateway = route.get("gateway", "") or "—"
        interface = route.get("interface", "")
        metric = route.get("metric", 0)

        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        row.add_css_class("info-card")
        row.set_hexpand(True)
        row.set_margin_top(2)
        row.set_margin_bottom(2)

        dest_label = Gtk.Label(label=destination or "—")
        dest_label.set_xalign(0)
        dest_label.set_size_request(140, -1)
        dest_label.add_css_class("heading")
        dest_label.set_ellipsize(3)
        row.append(dest_label)

        gw_label = Gtk.Label(label=f"via {gateway}")
        gw_label.set_xalign(0)
        gw_label.set_size_request(120, -1)
        gw_label.add_css_class("dim-label")
        gw_label.set_ellipsize(3)
        row.append(gw_label)

        iface_label = Gtk.Label(label=interface or "—")
        iface_label.set_xalign(0)
        iface_label.set_size_request(80, -1)
        iface_label.set_ellipsize(3)
        row.append(iface_label)

        metric_label = Gtk.Label(label=f"metric {metric}")
        metric_label.set_xalign(0)
        metric_label.add_css_class("dim-label")
        metric_label.add_css_class("caption")
        metric_label.set_hexpand(True)
        row.append(metric_label)

        enable_btn = Gtk.Button(label="Enable")
        enable_btn.add_css_class("suggested-action")
        enable_btn.add_css_class("flat")
        enable_btn.connect("clicked", self._on_enable_route, route)
        row.append(enable_btn)

        return row

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def _on_add_route(self, button):
        """Show a dialog to add a new route."""
        dialog = Adw.MessageDialog(
            transient_for=self._win,
            heading="Add Route",
            body="Enter the route details below.",
        )
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("add", "Add")
        dialog.set_response_appearance("add", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("add")
        dialog.set_close_response("cancel")

        # Form entries
        form_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        form_box.set_margin_top(8)

        dest_entry = Gtk.Entry()
        dest_entry.set_placeholder_text("Destination CIDR (e.g. 192.168.1.0/24)")
        form_box.append(dest_entry)

        gw_entry = Gtk.Entry()
        gw_entry.set_placeholder_text("Gateway (e.g. 10.0.0.1)")
        form_box.append(gw_entry)

        iface_entry = Gtk.Entry()
        iface_entry.set_placeholder_text("Interface (e.g. eth0)")
        form_box.append(iface_entry)

        metric_entry = Gtk.Entry()
        metric_entry.set_placeholder_text("Metric (default: 100)")
        form_box.append(metric_entry)

        dialog.set_extra_child(form_box)

        def _on_response(dlg, response):
            if response == "add":
                destination = dest_entry.get_text().strip()
                gateway = gw_entry.get_text().strip()
                interface = iface_entry.get_text().strip()
                metric_text = metric_entry.get_text().strip()
                metric = int(metric_text) if metric_text.isdigit() else 100

                if destination and gateway and interface:
                    try:
                        self._mgr.add_route(destination, gateway, interface, metric)
                    except Exception:
                        pass
                    self._refresh_routes()

        dialog.connect("response", _on_response)
        dialog.present()

    def _on_disable_route(self, button, route: dict):
        """Store route in DisabledRoutesStore, delete from kernel, refresh."""
        try:
            self._store.add(route)
        except Exception:
            pass

        try:
            self._mgr.delete_route(
                destination=route.get("destination", ""),
                gateway=route.get("gateway", ""),
                interface=route.get("interface", ""),
            )
        except Exception:
            pass

        self._refresh_routes()

    def _on_enable_route(self, button, route: dict):
        """Add route back via mgr.add_route, remove from store, refresh."""
        try:
            self._mgr.add_route(
                destination=route.get("destination", ""),
                gateway=route.get("gateway", ""),
                interface=route.get("interface", ""),
                metric=route.get("metric", 100),
            )
        except Exception:
            pass

        try:
            self._store.remove(route.get("destination", ""))
        except Exception:
            pass

        self._refresh_disabled()

    def _on_delete_route(self, button, route: dict):
        """Delete route from kernel, refresh active routes."""
        try:
            self._mgr.delete_route(
                destination=route.get("destination", ""),
                gateway=route.get("gateway", ""),
                interface=route.get("interface", ""),
            )
        except Exception:
            pass

        self._refresh_routes()

    # ------------------------------------------------------------------
    # Timer
    # ------------------------------------------------------------------

    def _start_timer(self):
        if self._timer_id is None:
            self._timer_id = GLib.timeout_add_seconds(10, self._refresh_routes)

    def stop_timer(self):
        if self._timer_id is not None:
            GLib.source_remove(self._timer_id)
            self._timer_id = None

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _clear_panel(self, panel: Gtk.Box):
        while True:
            child = panel.get_first_child()
            if child is None:
                break
            panel.remove(child)
