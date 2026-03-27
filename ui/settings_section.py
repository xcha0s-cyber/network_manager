import os
import subprocess

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Adw

from backend.privilege import run_privileged


class SettingsSection:
    """Handles the Settings section: theme, conntrack, nftables, NM info."""

    def __init__(self, window):
        self._win = window
        self._detail_panel = None

    # ------------------------------------------------------------------
    # Public interface (called by window)
    # ------------------------------------------------------------------

    def show_list(self, panel: Gtk.Box):
        header = Gtk.Label(label="SETTINGS")
        header.set_xalign(0)
        header.set_margin_start(10)
        header.set_margin_top(8)
        header.set_margin_bottom(4)
        header.add_css_class("heading")
        panel.append(header)

        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        panel.append(sep)

    def show_detail(self, panel: Gtk.Box):
        self._detail_panel = panel
        self._build_detail(panel)

    # ------------------------------------------------------------------
    # Detail panel
    # ------------------------------------------------------------------

    def _build_detail(self, panel: Gtk.Box):
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        outer.set_margin_top(16)
        outer.set_margin_start(16)
        outer.set_margin_end(16)
        outer.set_margin_bottom(16)
        outer.set_hexpand(True)
        panel.append(outer)

        # Title
        title = Gtk.Label(label="Settings")
        title.set_xalign(0)
        title.add_css_class("title-2")
        outer.append(title)

        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        outer.append(sep)

        # --- Theme row ---
        theme_row = self._make_row_box()

        theme_label = Gtk.Label(label="Theme")
        theme_label.set_xalign(0)
        theme_label.set_hexpand(True)
        theme_row.append(theme_label)

        theme_dropdown = Gtk.DropDown.new_from_strings(["Force Dark", "Follow System"])
        style_manager = Adw.StyleManager.get_default()
        # Pre-select based on current scheme
        if style_manager.get_color_scheme() == Adw.ColorScheme.FORCE_DARK:
            theme_dropdown.set_selected(0)
        else:
            theme_dropdown.set_selected(1)
        theme_dropdown.connect("notify::selected", self._on_theme_changed)
        theme_row.append(theme_dropdown)

        outer.append(theme_row)

        # --- Conntrack row ---
        conntrack_row = self._make_row_box()

        conntrack_label = Gtk.Label(label="Conntrack")
        conntrack_label.set_xalign(0)
        conntrack_label.set_hexpand(True)
        conntrack_row.append(conntrack_label)

        conntrack_enabled = self._read_conntrack_acct()
        if conntrack_enabled:
            ct_status = Gtk.Label(label="Enabled")
            ct_status.add_css_class("status-up")
            conntrack_row.append(ct_status)
        else:
            ct_status = Gtk.Label(label="Disabled")
            ct_status.add_css_class("status-idle")
            conntrack_row.append(ct_status)

            enable_btn = Gtk.Button(label="Enable")
            enable_btn.add_css_class("accent-button")
            enable_btn.connect("clicked", self._on_enable_conntrack)
            conntrack_row.append(enable_btn)

        outer.append(conntrack_row)

        # --- nftables row ---
        nft_row = self._make_row_box()

        nft_label = Gtk.Label(label="nftables")
        nft_label.set_xalign(0)
        nft_label.set_hexpand(True)
        nft_row.append(nft_label)

        nft_available = os.path.exists("/usr/sbin/nft")
        nft_status = Gtk.Label(label="Available" if nft_available else "Not found")
        if nft_available:
            nft_status.add_css_class("status-up")
        else:
            nft_status.add_css_class("status-idle")
        nft_row.append(nft_status)

        outer.append(nft_row)

        # --- NetworkManager version row ---
        nm_row = self._make_row_box()

        nm_label = Gtk.Label(label="NetworkManager")
        nm_label.set_xalign(0)
        nm_label.set_hexpand(True)
        nm_row.append(nm_label)

        nm_version = self._get_nm_version()
        nm_ver_label = Gtk.Label(label=nm_version)
        nm_ver_label.add_css_class("dim-label")
        nm_row.append(nm_ver_label)

        outer.append(nm_row)

        sep2 = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        outer.append(sep2)

        # --- Config paths info ---
        config_dir = os.path.expanduser("~/.config/netmanager/")
        paths_caption = Gtk.Label()
        paths_caption.set_markup(
            f"<span alpha='70%' size='small'>"
            f"Config directory: {config_dir}\n"
            f"Connections: {config_dir}connections/\n"
            f"Logs: {config_dir}logs/"
            f"</span>"
        )
        paths_caption.set_xalign(0)
        paths_caption.set_wrap(True)
        paths_caption.add_css_class("dim-label")
        outer.append(paths_caption)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _make_row_box(self) -> Gtk.Box:
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        row.add_css_class("info-card")
        row.set_hexpand(True)
        row.set_margin_top(2)
        return row

    def _read_conntrack_acct(self) -> bool:
        """Return True if nf_conntrack_acct is enabled (reads 1)."""
        path = "/proc/sys/net/netfilter/nf_conntrack_acct"
        try:
            with open(path, "r") as f:
                return f.read().strip() == "1"
        except Exception:
            return False

    def _get_nm_version(self) -> str:
        try:
            result = subprocess.run(
                ["nmcli", "--version"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            return result.stdout.strip()
        except Exception:
            return "Unknown"

    # ------------------------------------------------------------------
    # Signal handlers
    # ------------------------------------------------------------------

    def _on_theme_changed(self, dropdown, _param):
        selected = dropdown.get_selected()
        style_manager = Adw.StyleManager.get_default()
        if selected == 0:
            style_manager.set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        else:
            style_manager.set_color_scheme(Adw.ColorScheme.DEFAULT)

    def _on_enable_conntrack(self, button):
        try:
            run_privileged(
                ["sysctl", "-w", "net.netfilter.nf_conntrack_acct=1"]
            )
        except Exception:
            pass
        # Refresh the detail panel to reflect the new state
        if self._detail_panel is not None:
            self._clear_panel(self._detail_panel)
            self._build_detail(self._detail_panel)

    def _clear_panel(self, panel: Gtk.Box):
        while True:
            child = panel.get_first_child()
            if child is None:
                break
            panel.remove(child)
