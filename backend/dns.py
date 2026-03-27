"""DNS information backend using NM and system utilities."""

import os
import subprocess

import gi
gi.require_version('NM', '1.0')
from gi.repository import NM


class DNSInfo:
    """Provides DNS information from NetworkManager, systemd-resolved, and resolv.conf."""

    def __init__(self):
        self._client = NM.Client.new(None)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_system_dns(self):
        """Parse /etc/resolv.conf for nameserver lines. Returns list of IP strings."""
        servers = []
        try:
            with open('/etc/resolv.conf', 'r') as fh:
                for line in fh:
                    line = line.strip()
                    if line.startswith('nameserver'):
                        parts = line.split()
                        if len(parts) >= 2:
                            servers.append(parts[1])
        except OSError:
            pass
        return servers

    def get_dns_source(self):
        """Determine the DNS resolution source.

        Checks (in order):
          1. Whether systemd-resolved is active.
          2. Whether /etc/resolv.conf is a symlink pointing to systemd or NetworkManager.

        Returns one of:
          "systemd-resolved", "NetworkManager", or "resolv.conf (direct)"
        """
        # Check if systemd-resolved is running
        try:
            result = subprocess.run(
                ['systemctl', 'is-active', 'systemd-resolved'],
                capture_output=True, text=True
            )
            resolved_active = result.stdout.strip() == 'active'
        except OSError:
            resolved_active = False

        # Inspect /etc/resolv.conf symlink target
        resolv = '/etc/resolv.conf'
        symlink_target = None
        if os.path.islink(resolv):
            try:
                symlink_target = os.path.realpath(resolv)
            except OSError:
                pass

        if symlink_target is not None:
            target_lower = symlink_target.lower()
            if 'systemd' in target_lower or 'resolved' in target_lower:
                if resolved_active:
                    return 'systemd-resolved'
                # symlink points to systemd path but service is not active
                return 'systemd-resolved'
            if 'networkmanager' in target_lower or 'network-manager' in target_lower:
                return 'NetworkManager'

        # Fallback: if resolved is active but resolv.conf is not a symlink
        if resolved_active:
            return 'systemd-resolved'

        return 'resolv.conf (direct)'

    def get_per_interface_dns(self):
        """Return DNS servers per interface from NM ip4_config.

        Returns a dict of {interface_name: [server, ...]}. Interfaces with no
        DNS servers are omitted.
        """
        result = {}
        for dev in self._client.get_devices():
            iface = dev.get_iface()
            if iface is None:
                continue
            ip4_cfg = dev.get_ip4_config()
            if ip4_cfg is None:
                continue
            servers = list(ip4_cfg.get_nameservers())
            if servers:
                result[iface] = servers
        return result

    def get_resolved_status(self):
        """Run `resolvectl status` and return stdout, or None on failure."""
        try:
            result = subprocess.run(
                ['resolvectl', 'status'],
                capture_output=True, text=True
            )
            return result.stdout if result.returncode == 0 else None
        except OSError:
            return None
