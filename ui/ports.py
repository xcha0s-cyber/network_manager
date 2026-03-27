import os
import signal

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, GLib

from backend.ports import PortScanner
from backend.privilege import run_privileged
from backend.firewall import FirewallManager


class PortsSection:
    """Handles the Ports & Processes section: listening ports and active connections."""

    def __init__(self, window):
        self._win = window
        self._scanner = PortScanner()

        self._list_panel = None
        self._detail_panel = None

        # Current tab: "listening" or "established"
        self._current_tab = "listening"
        self._filter_text = ""

        # Widget refs for in-place updates
        self._ports_box = None
        self._conns_box = None
        self._search_entry = None

        # Timer ID
        self._timer_id = None

    # ------------------------------------------------------------------
    # Public interface (called by window)
    # ------------------------------------------------------------------

    def show_list(self, panel: Gtk.Box):
        self._list_panel = panel

        header = Gtk.Label(label="PORTS & PROCESSES")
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

        for tab_name in ("Listening Ports", "Active Connections"):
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

        # Select first row by default
        first = listbox.get_row_at_index(0)
        if first is not None:
            listbox.select_row(first)

    def show_detail(self, panel: Gtk.Box):
        self._detail_panel = panel
        self._current_tab = "listening"
        self._show_listening()
        self._start_timer()

    # ------------------------------------------------------------------
    # Tab switching
    # ------------------------------------------------------------------

    def _on_tab_selected(self, listbox, row):
        if row is None:
            return
        tab_name = getattr(row, "tab_name", None)
        if tab_name == "Listening Ports":
            self._current_tab = "listening"
            self._show_listening()
        elif tab_name == "Active Connections":
            self._current_tab = "established"
            self._show_established()

    # ------------------------------------------------------------------
    # Listening view
    # ------------------------------------------------------------------

    def _show_listening(self):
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

        title = Gtk.Label(label="Listening Ports")
        title.set_xalign(0)
        title.add_css_class("title-2")
        outer.append(title)

        self._search_entry = Gtk.SearchEntry()
        self._search_entry.set_placeholder_text("Filter ports…")
        self._search_entry.connect("search-changed", self._on_search_changed)
        outer.append(self._search_entry)

        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        outer.append(sep)

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_vexpand(True)
        scroll.set_hexpand(True)

        self._ports_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self._ports_box.set_hexpand(True)
        scroll.set_child(self._ports_box)
        outer.append(scroll)

        self._update_listening()

    def _update_listening(self):
        if self._current_tab != "listening" or self._ports_box is None:
            return True

        entries = []
        try:
            entries = self._scanner.get_listening()
        except Exception:
            pass

        self._clear_panel(self._ports_box)

        filter_text = self._filter_text
        shown = 0

        for entry in entries:
            proto = entry.get("protocol", "?").upper()
            addr = entry.get("local_address", "*")
            port = entry.get("local_port", "?")
            process = entry.get("process", "")
            pid_str = entry.get("pid", "")

            pid = 0
            try:
                pid = int(pid_str) if pid_str else 0
            except (ValueError, TypeError):
                pid = 0

            if process and pid > 0:
                proc_info = f"[{process} pid={pid}]"
            elif process:
                proc_info = f"[{process}]"
            else:
                proc_info = ""

            line_text = f"{proto} {addr}:{port} {proc_info}".strip()

            if filter_text and filter_text not in line_text.lower():
                continue

            row_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            row_box.set_hexpand(True)
            row_box.set_margin_top(2)
            row_box.set_margin_bottom(2)

            entry_label = Gtk.Label(label=line_text)
            entry_label.set_xalign(0)
            entry_label.set_hexpand(True)
            entry_label.set_ellipsize(3)  # PANGO_ELLIPSIZE_END
            entry_label.add_css_class("caption")
            row_box.append(entry_label)

            if pid > 0:
                kill_btn = Gtk.Button(label="Kill")
                kill_btn.add_css_class("destructive-action")
                kill_btn.add_css_class("flat")
                kill_btn.connect("clicked", self._on_kill, pid)
                row_box.append(kill_btn)

            block_btn = Gtk.Button(label="Block Port")
            block_btn.add_css_class("flat")
            block_btn.connect("clicked", self._on_block_port, proto.lower(), port)
            row_box.append(block_btn)

            self._ports_box.append(row_box)
            shown += 1

        if shown == 0:
            if not entries:
                hint = Gtk.Label(label="No listening ports found")
            else:
                hint = Gtk.Label(label="No ports match the filter")
            hint.set_xalign(0)
            hint.add_css_class("dim-label")
            self._ports_box.append(hint)

        return True  # keep timer running

    # ------------------------------------------------------------------
    # Established connections view
    # ------------------------------------------------------------------

    def _show_established(self):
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

        title = Gtk.Label(label="Active Connections")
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

        self._conns_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self._conns_box.set_hexpand(True)
        scroll.set_child(self._conns_box)
        outer.append(scroll)

        self._update_established()

    def _update_established(self):
        if self._current_tab != "established" or self._conns_box is None:
            return True

        connections = []
        try:
            connections = self._scanner.get_established()
        except Exception:
            pass

        self._clear_panel(self._conns_box)

        filter_text = self._filter_text
        shown = 0

        for entry in connections:
            proto = entry.get("protocol", "?").upper()
            local_port = entry.get("local_port", "?")
            remote_addr = entry.get("remote_address", "?")
            remote_port = entry.get("remote_port", "?")
            process = entry.get("process", "")
            pid_str = entry.get("pid", "")

            pid = 0
            try:
                pid = int(pid_str) if pid_str else 0
            except (ValueError, TypeError):
                pid = 0

            proc_info = f"[{process}]" if process else ""
            line_text = (
                f"{proto} :{local_port} \u2192 {remote_addr}:{remote_port} {proc_info}"
            ).strip()

            if filter_text and filter_text not in line_text.lower():
                continue

            row_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            row_box.set_hexpand(True)
            row_box.set_margin_top(2)
            row_box.set_margin_bottom(2)

            entry_label = Gtk.Label(label=line_text)
            entry_label.set_xalign(0)
            entry_label.set_hexpand(True)
            entry_label.set_ellipsize(3)  # PANGO_ELLIPSIZE_END
            entry_label.add_css_class("caption")
            row_box.append(entry_label)

            block_host_btn = Gtk.Button(label="Block Host")
            block_host_btn.add_css_class("destructive-action")
            block_host_btn.add_css_class("flat")
            block_host_btn.connect("clicked", self._on_block_host, remote_addr)
            row_box.append(block_host_btn)

            if pid > 0:
                kill_btn = Gtk.Button(label="Kill")
                kill_btn.add_css_class("destructive-action")
                kill_btn.add_css_class("flat")
                kill_btn.connect("clicked", self._on_kill, pid)
                row_box.append(kill_btn)

            self._conns_box.append(row_box)
            shown += 1

        if shown == 0:
            if not connections:
                hint = Gtk.Label(label="No established connections found")
            else:
                hint = Gtk.Label(label="No connections match the filter")
            hint.set_xalign(0)
            hint.add_css_class("dim-label")
            self._conns_box.append(hint)

        return True  # keep timer running

    # ------------------------------------------------------------------
    # Search / filter
    # ------------------------------------------------------------------

    def _on_search_changed(self, entry):
        self._filter_text = entry.get_text().strip().lower()
        if self._current_tab == "listening":
            self._update_listening()
        elif self._current_tab == "established":
            self._update_established()

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def _on_kill(self, button, pid):
        try:
            os.kill(pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            try:
                run_privileged(["kill", "-TERM", str(pid)])
            except Exception:
                pass
        except Exception:
            try:
                run_privileged(["kill", "-TERM", str(pid)])
            except Exception:
                pass

    def _on_block_port(self, button, proto, port):
        try:
            run_privileged([
                "/usr/sbin/nft", "add", "rule", "inet", "filter", "input",
                proto, "dport", str(port), "drop",
            ])
        except Exception:
            pass

    def _on_block_host(self, button, ip):
        try:
            fw = FirewallManager()
            fw.block_ip(ip)
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Timer
    # ------------------------------------------------------------------

    def _start_timer(self):
        if self._timer_id is None:
            self._timer_id = GLib.timeout_add_seconds(3, self._on_timer)

    def _on_timer(self):
        if self._current_tab == "listening":
            self._update_listening()
        elif self._current_tab == "established":
            self._update_established()
        return True  # keep timer running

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
