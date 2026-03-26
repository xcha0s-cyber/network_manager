import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk
import math


class InfoCard(Gtk.Box):
    """Shows a label (uppercase, dim, caption) and a selectable value."""

    def __init__(self, label_text: str, value_text: str = ""):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.add_css_class("info-card")

        self._label = Gtk.Label(label=label_text.upper())
        self._label.set_xalign(0)
        self._label.add_css_class("info-card-label")
        self._label.add_css_class("dim-label")
        self._label.add_css_class("caption")
        self.append(self._label)

        self._value = Gtk.Label(label=value_text)
        self._value.set_xalign(0)
        self._value.set_selectable(True)
        self._value.add_css_class("info-card-value")
        self.append(self._value)

    def set_value(self, text: str):
        self._value.set_text(text)


class StatusBadge(Gtk.Label):
    """Colored dot label showing connection status."""

    _UP_STATUSES = {"up", "activated", "connected"}
    _DOWN_STATUSES = {"down", "disconnected", "unavailable"}
    _ALL_STATUS_CLASSES = {"status-up", "status-down", "status-idle"}

    def __init__(self):
        super().__init__(label="●")
        self.add_css_class("status-idle")

    def set_status(self, status: str):
        status_lower = status.lower()
        for cls in self._ALL_STATUS_CLASSES:
            self.remove_css_class(cls)

        if status_lower in self._UP_STATUSES:
            self.add_css_class("status-up")
        elif status_lower in self._DOWN_STATUSES:
            self.add_css_class("status-down")
        else:
            self.add_css_class("status-idle")


class SparklineDrawing(Gtk.DrawingArea):
    """Mini area chart for displaying time-series data."""

    def __init__(self, color=(0.282, 0.714, 0.522, 1.0), max_points=60):
        super().__init__()
        self._color = color
        self._max_points = max_points
        self._points = []
        self.set_size_request(-1, 30)
        self.set_draw_func(self._draw)

    def add_point(self, value: float):
        self._points.append(value)
        if len(self._points) > self._max_points:
            self._points = self._points[-self._max_points:]
        self.queue_draw()

    def clear(self):
        self._points = []
        self.queue_draw()

    def _draw(self, area, cr, width, height):
        if len(self._points) < 2:
            return

        max_val = max(self._points) or 1.0
        n = len(self._points)

        def x_for(i):
            return i / (n - 1) * width

        def y_for(v):
            return height - (v / max_val) * height

        r, g, b, a = self._color

        # Build path
        cr.move_to(x_for(0), height)
        cr.line_to(x_for(0), y_for(self._points[0]))
        for i in range(1, n):
            cr.line_to(x_for(i), y_for(self._points[i]))
        cr.line_to(x_for(n - 1), height)
        cr.close_path()

        # Filled area
        cr.set_source_rgba(r, g, b, a * 0.3)
        cr.fill_preserve()

        # Stroke
        cr.set_source_rgba(r, g, b, a * 0.8)
        cr.set_line_width(1.5)
        cr.stroke()


class InterfaceListRow(Gtk.Box):
    """Horizontal row showing interface name, type, and status badge."""

    def __init__(self, iface_name: str, iface_type: str = "", status: str = ""):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.iface_name = iface_name

        self.set_margin_top(6)
        self.set_margin_bottom(6)
        self.set_margin_start(8)
        self.set_margin_end(8)

        # Left side: name + type stacked vertically
        info_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        info_box.set_hexpand(True)

        name_label = Gtk.Label(label=iface_name)
        name_label.set_xalign(0)
        name_label.add_css_class("heading")
        info_box.append(name_label)

        self._type_label = Gtk.Label(label=iface_type)
        self._type_label.set_xalign(0)
        self._type_label.add_css_class("dim-label")
        self._type_label.add_css_class("caption")
        info_box.append(self._type_label)

        self.append(info_box)

        # Status badge on the right
        self._badge = StatusBadge()
        if status:
            self._badge.set_status(status)
        self._badge.set_valign(Gtk.Align.CENTER)
        self.append(self._badge)

    def set_status(self, status: str):
        self._badge.set_status(status)

    def set_type(self, iface_type: str):
        self._type_label.set_text(iface_type)
