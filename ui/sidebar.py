import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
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
    def __init__(self, icon: str, label: str):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.set_margin_top(6)
        self.set_margin_bottom(6)
        self.set_margin_start(8)
        self.set_margin_end(8)

        icon_label = Gtk.Label(label=icon)
        icon_label.add_css_class("sidebar-icon")
        self.append(icon_label)

        text_label = Gtk.Label(label=label)
        text_label.set_xalign(0)
        text_label.set_hexpand(True)
        self.append(text_label)


class Sidebar(Gtk.Box):
    __gsignals__ = {
        "section-changed": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
    }

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.set_size_request(160, -1)

        self._list_box = Gtk.ListBox()
        self._list_box.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self._list_box.add_css_class("navigation-sidebar")
        self._list_box.connect("row-selected", self._on_row_selected)

        for icon, name in SECTIONS:
            row = Gtk.ListBoxRow()
            row.set_child(SidebarRow(icon, name))
            row._section_name = name
            self._list_box.append(row)

        self.append(self._list_box)

        # Select first row by default
        first_row = self._list_box.get_row_at_index(0)
        if first_row:
            self._list_box.select_row(first_row)

    def _on_row_selected(self, list_box, row):
        if row is not None:
            self.emit("section-changed", row._section_name)

    def select_section(self, name: str):
        for i, (_, section_name) in enumerate(SECTIONS):
            if section_name == name:
                row = self._list_box.get_row_at_index(i)
                if row:
                    self._list_box.select_row(row)
                break
