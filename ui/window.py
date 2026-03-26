import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Adw

from ui.sidebar import Sidebar


class NetManagerWindow(Adw.ApplicationWindow):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_default_size(1100, 700)
        self.set_title("Network Manager")

        self._section_handlers: dict = {}

        # Root vertical box
        root_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.set_content(root_box)

        # Header bar
        header = Adw.HeaderBar()
        self.traffic_label = Gtk.Label(label="↑ 0 B/s  ↓ 0 B/s")
        self.traffic_label.add_css_class("caption")
        header.pack_start(self.traffic_label)

        self.status_label = Gtk.Label(label="Ready")
        self.status_label.add_css_class("caption")
        header.pack_end(self.status_label)

        root_box.append(header)

        # Main horizontal layout
        main_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        main_box.set_vexpand(True)
        root_box.append(main_box)

        # Sidebar
        self._sidebar = Sidebar()
        self._sidebar.connect("section-changed", self._on_section_changed)
        main_box.append(self._sidebar)

        # Separator between sidebar and list panel
        sep1 = Gtk.Separator(orientation=Gtk.Orientation.VERTICAL)
        main_box.append(sep1)

        # List panel (180px wide, scrollable)
        list_scroll = Gtk.ScrolledWindow()
        list_scroll.set_size_request(180, -1)
        list_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self._list_panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        list_scroll.set_child(self._list_panel)
        main_box.append(list_scroll)

        # Separator between list panel and detail panel
        sep2 = Gtk.Separator(orientation=Gtk.Orientation.VERTICAL)
        main_box.append(sep2)

        # Detail panel (expandable, scrollable)
        detail_scroll = Gtk.ScrolledWindow()
        detail_scroll.set_hexpand(True)
        detail_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self._detail_panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self._detail_panel.set_hexpand(True)
        detail_scroll.set_child(self._detail_panel)
        main_box.append(detail_scroll)

        # Status bar at bottom
        status_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        status_bar.set_margin_start(12)
        status_bar.set_margin_end(12)
        status_bar.set_margin_top(4)
        status_bar.set_margin_bottom(4)

        self._status_bar_label = Gtk.Label(label="")
        self._status_bar_label.set_xalign(0)
        self._status_bar_label.set_hexpand(True)
        self._status_bar_label.add_css_class("caption")
        status_bar.append(self._status_bar_label)

        self._iface_counts_label = Gtk.Label(label="")
        self._iface_counts_label.add_css_class("caption")
        status_bar.append(self._iface_counts_label)

        sep_bottom = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        root_box.append(sep_bottom)
        root_box.append(status_bar)

        # Show placeholder in detail panel on start
        self._show_placeholder(self._detail_panel)

    def _clear_panel(self, panel: Gtk.Box):
        while True:
            child = panel.get_first_child()
            if child is None:
                break
            panel.remove(child)

    def _show_placeholder(self, panel: Gtk.Box):
        placeholder = Gtk.Label(label="Select a section from the sidebar")
        placeholder.add_css_class("dim-label")
        placeholder.set_vexpand(True)
        placeholder.set_hexpand(True)
        placeholder.set_valign(Gtk.Align.CENTER)
        placeholder.set_halign(Gtk.Align.CENTER)
        panel.append(placeholder)

    def register_section(self, name: str, handler):
        """Register a handler for a named section.

        The handler must implement:
            show_list(panel: Gtk.Box) — populate the list panel
            show_detail(panel: Gtk.Box) — populate the detail panel
        """
        self._section_handlers[name] = handler

    def _on_section_changed(self, sidebar, section_name: str):
        self._clear_panel(self._list_panel)
        self._clear_panel(self._detail_panel)

        handler = self._section_handlers.get(section_name)
        if handler is not None:
            handler.show_list(self._list_panel)
            handler.show_detail(self._detail_panel)
        else:
            self._show_placeholder(self._list_panel)
            self._show_placeholder(self._detail_panel)

    def update_status(self, text: str):
        self._status_bar_label.set_text(text)

    def update_traffic(self, text: str):
        self.traffic_label.set_text(text)

    def update_interface_counts(self, up: int, down: int, idle: int):
        self._iface_counts_label.set_markup(
            f'<span foreground="#48b685">▲{up}</span>  '
            f'<span foreground="#c94040">▼{down}</span>  '
            f'<span foreground="#dcdcaa">◌{idle}</span>'
        )
