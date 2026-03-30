import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, GLib, Pango

from backend.firewall import FirewallManager, FirewallConfig


class FirewallSection:
    """Handles the Firewall section: blocked hosts panel and rules detail panel."""

    def __init__(self, window):
        self._win = window
        self._mgr = FirewallManager()

        self._list_panel = None
        self._detail_panel = None

        # Widgets in the blocked hosts view
        self._blocked_list_box = None   # Gtk.Box holding the scrollable rows
        self._ip_entry = None

    # ------------------------------------------------------------------
    # Public interface (called by window)
    # ------------------------------------------------------------------

    def show_list(self, panel: Gtk.Box):
        self._list_panel = panel

        header = Gtk.Label(label="FIREWALL")
        header.set_xalign(0)
        header.set_margin_start(10)
        header.set_margin_top(8)
        header.set_margin_bottom(4)
        header.add_css_class("heading")
        panel.append(header)

        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        panel.append(sep)

        if not self._mgr.is_available():
            msg = Gtk.Label(label="nftables not available")
            msg.add_css_class("dim-label")
            msg.set_vexpand(True)
            msg.set_hexpand(True)
            msg.set_valign(Gtk.Align.CENTER)
            msg.set_halign(Gtk.Align.CENTER)
            msg.set_margin_top(16)
            panel.append(msg)
            return

        listbox = Gtk.ListBox()
        listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        listbox.add_css_class("navigation-sidebar")
        listbox.connect("row-selected", self._on_view_selected)
        panel.append(listbox)

        for label_text in ("Blocked Hosts", "Active Rules"):
            row_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            row_box.set_margin_top(6)
            row_box.set_margin_bottom(6)
            row_box.set_margin_start(8)
            row_box.set_margin_end(8)

            lbl = Gtk.Label(label=label_text)
            lbl.set_xalign(0)
            lbl.set_hexpand(True)
            row_box.append(lbl)

            row = Gtk.ListBoxRow()
            row.set_child(row_box)
            row._view_name = label_text
            listbox.append(row)

        # Select first row by default
        first = listbox.get_row_at_index(0)
        if first:
            listbox.select_row(first)

    def show_detail(self, panel: Gtk.Box):
        self._detail_panel = panel
        self._show_blocked(panel)

    # ------------------------------------------------------------------
    # View selection (list panel)
    # ------------------------------------------------------------------

    def _on_view_selected(self, listbox, row):
        if row is None:
            return
        view_name = getattr(row, "_view_name", None)
        if self._detail_panel is None:
            return
        self._clear_panel(self._detail_panel)
        if view_name == "Active Rules":
            self._show_rules(self._detail_panel)
        else:
            self._show_blocked(self._detail_panel)

    # ------------------------------------------------------------------
    # Blocked Hosts view
    # ------------------------------------------------------------------

    def _show_blocked(self, panel: Gtk.Box):
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        outer.set_margin_top(16)
        outer.set_margin_start(16)
        outer.set_margin_end(16)
        outer.set_margin_bottom(16)
        outer.set_hexpand(True)
        panel.append(outer)

        # Title
        title = Gtk.Label(label="Blocked Hosts")
        title.set_xalign(0)
        title.add_css_class("title-2")
        outer.append(title)

        # IP entry row
        entry_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        entry_row.set_hexpand(True)

        self._ip_entry = Gtk.Entry()
        self._ip_entry.set_placeholder_text("IP address to block…")
        self._ip_entry.set_hexpand(True)
        self._ip_entry.connect("activate", self._on_manual_block)
        entry_row.append(self._ip_entry)

        block_btn = Gtk.Button(label="Block")
        block_btn.add_css_class("destructive-action")
        block_btn.connect("clicked", self._on_manual_block)
        entry_row.append(block_btn)

        outer.append(entry_row)

        # Import / Export buttons
        io_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)

        import_btn = Gtk.Button(label="Import…")
        import_btn.connect("clicked", self._on_import)
        io_row.append(import_btn)

        export_btn = Gtk.Button(label="Export…")
        export_btn.connect("clicked", self._on_export)
        io_row.append(export_btn)

        outer.append(io_row)

        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        outer.append(sep)

        # Scrollable list of blocked hosts
        scroll = Gtk.ScrolledWindow()
        scroll.set_vexpand(True)
        scroll.set_hexpand(True)
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        self._blocked_list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self._blocked_list_box.set_hexpand(True)
        scroll.set_child(self._blocked_list_box)

        outer.append(scroll)

        self._refresh_blocked()

    def _refresh_blocked(self):
        if self._blocked_list_box is None:
            return

        # Remove existing rows
        while True:
            child = self._blocked_list_box.get_first_child()
            if child is None:
                break
            self._blocked_list_box.remove(child)

        entries = self._mgr.config.get_blocked()

        if not entries:
            placeholder = Gtk.Label(label="No blocked hosts")
            placeholder.add_css_class("dim-label")
            placeholder.set_margin_top(8)
            placeholder.set_halign(Gtk.Align.START)
            self._blocked_list_box.append(placeholder)
            return

        for entry in entries:
            ip = entry.get("ip", "")
            source = entry.get("source", "manual")
            timestamp = entry.get("timestamp", "")

            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            row.add_css_class("info-card")
            row.set_hexpand(True)
            row.set_margin_top(2)

            info_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            info_box.set_hexpand(True)

            ip_label = Gtk.Label(label=ip)
            ip_label.set_xalign(0)
            ip_label.add_css_class("info-card-value")
            info_box.append(ip_label)

            meta_text = f"{source}"
            if timestamp:
                # Show only date+time portion for readability
                ts_display = timestamp[:19].replace("T", " ")
                meta_text = f"{source} · {ts_display}"
            meta_label = Gtk.Label(label=meta_text)
            meta_label.set_xalign(0)
            meta_label.add_css_class("dim-label")
            meta_label.add_css_class("caption")
            info_box.append(meta_label)

            row.append(info_box)

            unblock_btn = Gtk.Button(label="Unblock")
            unblock_btn.add_css_class("accent-button")
            unblock_btn.set_valign(Gtk.Align.CENTER)
            unblock_btn.connect("clicked", self._on_unblock, ip)
            row.append(unblock_btn)

            self._blocked_list_box.append(row)

    # ------------------------------------------------------------------
    # Blocked Hosts callbacks
    # ------------------------------------------------------------------

    def _on_manual_block(self, widget, *args):
        if self._ip_entry is None:
            return
        ip = self._ip_entry.get_text().strip()
        if not ip:
            return
        try:
            self._mgr.block_ip(ip)
        except Exception:
            pass
        self._ip_entry.set_text("")
        self._refresh_blocked()

    def _on_unblock(self, button, ip: str):
        try:
            self._mgr.unblock_ip(ip)
        except Exception:
            pass
        self._refresh_blocked()

    def _on_import(self, button):
        dialog = Gtk.FileChooserDialog(
            title="Import Blocklist",
            transient_for=self._win,
            action=Gtk.FileChooserAction.OPEN,
        )
        dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dialog.add_button("Open", Gtk.ResponseType.ACCEPT)
        dialog.connect("response", self._on_import_response)
        dialog.present()

    def _on_import_response(self, dialog, response):
        if response == Gtk.ResponseType.ACCEPT:
            gfile = dialog.get_file()
            if gfile:
                try:
                    ok, contents, _etag = gfile.load_contents(None)
                    if ok:
                        text = contents.decode("utf-8", errors="replace")
                        self._mgr.config.import_blocklist(text)
                        self._mgr.config.save()
                except Exception:
                    pass
                self._refresh_blocked()
        dialog.destroy()

    def _on_export(self, button):
        dialog = Gtk.FileChooserDialog(
            title="Export Blocklist",
            transient_for=self._win,
            action=Gtk.FileChooserAction.SAVE,
        )
        dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dialog.add_button("Save", Gtk.ResponseType.ACCEPT)
        dialog.set_current_name("blocklist.txt")
        dialog.connect("response", self._on_export_response)
        dialog.present()

    def _on_export_response(self, dialog, response):
        if response == Gtk.ResponseType.ACCEPT:
            gfile = dialog.get_file()
            if gfile:
                try:
                    content = self._mgr.config.export_blocklist()
                    data = content.encode("utf-8")
                    gfile.replace_contents(data, None, False, 0, None)
                except Exception:
                    pass
        dialog.destroy()

    # ------------------------------------------------------------------
    # Active Rules view
    # ------------------------------------------------------------------

    def _show_rules(self, panel: Gtk.Box):
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        outer.set_margin_top(16)
        outer.set_margin_start(16)
        outer.set_margin_end(16)
        outer.set_margin_bottom(16)
        outer.set_hexpand(True)
        outer.set_vexpand(True)
        panel.append(outer)

        title = Gtk.Label(label="Active nftables Rules")
        title.set_xalign(0)
        title.add_css_class("title-2")
        outer.append(title)

        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        outer.append(sep)

        scroll = Gtk.ScrolledWindow()
        scroll.set_vexpand(True)
        scroll.set_hexpand(True)
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)

        text_view = Gtk.TextView()
        text_view.set_editable(False)
        text_view.set_cursor_visible(False)
        text_view.set_monospace(True)
        text_view.set_wrap_mode(Gtk.WrapMode.NONE)
        text_view.set_left_margin(8)
        text_view.set_right_margin(8)
        text_view.set_top_margin(8)
        text_view.set_bottom_margin(8)

        try:
            rules_text = self._mgr.list_rules()
        except Exception:
            rules_text = "(failed to retrieve rules)"

        if not rules_text.strip():
            rules_text = "(no rules)"

        text_view.get_buffer().set_text(rules_text)

        scroll.set_child(text_view)
        outer.append(scroll)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _clear_panel(self, panel: Gtk.Box):
        while True:
            child = panel.get_first_child()
            if child is None:
                break
            panel.remove(child)
