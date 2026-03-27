import sys
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Adw, Gdk

from ui.window import NetManagerWindow
from ui.interfaces import InterfacesSection
from ui.wifi import WiFiSection
from ui.vpn import VPNSection
from ui.docker_section import DockerSection
from ui.monitor import MonitorSection
from ui.ports import PortsSection
from ui.dns_section import DNSSection
from ui.firewall_section import FirewallSection
from ui.settings_section import SettingsSection
from ui.routes_section import RoutesSection

CSS = b"""
.sidebar-icon {
    font-size: 16px;
    min-width: 24px;
}

.info-card {
    border-radius: 8px;
    padding: 12px;
    background-color: alpha(@card_bg_color, 0.8);
}

.info-card-label {
    font-size: 11px;
    opacity: 0.6;
}

.info-card-value {
    font-size: 14px;
    font-weight: bold;
}

.status-up {
    color: #48b685;
    font-weight: bold;
}

.status-down {
    color: #c94040;
    font-weight: bold;
}

.status-idle {
    color: #dcdcaa;
}

.accent-button {
    background-color: @accent_bg_color;
    color: @accent_fg_color;
    border-radius: 6px;
}

.danger-button {
    background-color: #c94040;
    color: white;
    border-radius: 6px;
}

.sparkline {
    min-height: 40px;
}
"""


class NetManagerApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id="com.netmanager.app")
        self.connect("activate", self._on_activate)

    def _on_activate(self, app):
        # Apply CSS
        css_provider = Gtk.CssProvider()
        css_provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(),
            css_provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )

        # Force dark theme
        style_manager = Adw.StyleManager.get_default()
        style_manager.set_color_scheme(Adw.ColorScheme.FORCE_DARK)

        # Create and show window
        window = NetManagerWindow(application=app)

        interfaces = InterfacesSection(window)
        window.register_section("Interfaces", interfaces)

        wifi = WiFiSection(window)
        window.register_section("WiFi", wifi)

        vpn = VPNSection(window)
        window.register_section("VPN", vpn)

        docker = DockerSection(window)
        window.register_section("Docker", docker)

        monitor = MonitorSection(window)
        window.register_section("Monitor", monitor)

        ports = PortsSection(window)
        window.register_section("Ports", ports)

        firewall = FirewallSection(window)
        window.register_section("Firewall", firewall)

        dns = DNSSection(window)
        window.register_section("DNS", dns)

        routes = RoutesSection(window)
        window.register_section("Routes", routes)

        settings = SettingsSection(window)
        window.register_section("Settings", settings)

        import subprocess, os
        try:
            nm_ver = subprocess.run(["nmcli", "--version"], capture_output=True, text=True, timeout=5).stdout.strip()
        except Exception:
            nm_ver = "NM unknown"
        nft = "nftables active" if os.path.exists("/usr/sbin/nft") else "nftables N/A"
        window.update_status(f"{nm_ver} · {nft}")

        window.present()


def main():
    app = NetManagerApp()
    return app.run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
