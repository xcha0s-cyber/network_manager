"""NetworkManager client wrapper using gi.repository.NM."""

import gi
gi.require_version('NM', '1.0')
from gi.repository import NM


DEVICE_TYPE_MAP = {
    NM.DeviceType.ETHERNET: 'ethernet',
    NM.DeviceType.WIFI: 'wifi',
    NM.DeviceType.BRIDGE: 'bridge',
    NM.DeviceType.WIREGUARD: 'wireguard',
    NM.DeviceType.TUN: 'tun',
    NM.DeviceType.VETH: 'veth',
    # NM.DeviceType.LOOPBACK does not exist in NM 1.36; loopback appears as GENERIC (14)
    NM.DeviceType.GENERIC: 'loopback',
}

STATE_MAP = {
    NM.DeviceState.ACTIVATED: 'activated',
    NM.DeviceState.DISCONNECTED: 'disconnected',
    NM.DeviceState.UNMANAGED: 'unmanaged',
    NM.DeviceState.UNAVAILABLE: 'unavailable',
    NM.DeviceState.DEACTIVATING: 'deactivating',
    NM.DeviceState.PREPARE: 'prepare',
    NM.DeviceState.CONFIG: 'config',
    NM.DeviceState.IP_CONFIG: 'ip-config',
    NM.DeviceState.IP_CHECK: 'ip-check',
    NM.DeviceState.SECONDARIES: 'secondaries',
    NM.DeviceState.NEED_AUTH: 'need-auth',
    NM.DeviceState.FAILED: 'failed',
}


class NMClientWrapper:
    """Thin wrapper around NM.Client providing dicts for UI consumption."""

    def __init__(self):
        self._client = NM.Client.new(None)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_devices(self):
        """Return a list of device dicts for all NM-managed devices."""
        return [self._device_to_dict(dev) for dev in self._client.get_devices()]

    def get_device(self, iface_name):
        """Return a device dict for *iface_name*, or None if not found."""
        dev = self._client.get_device_by_iface(iface_name)
        if dev is None:
            return None
        return self._device_to_dict(dev)

    def get_connections(self):
        """Return a list of dicts for all stored NM connections."""
        result = []
        for conn in self._client.get_connections():
            s_conn = conn.get_setting_connection()
            if s_conn is None:
                continue
            result.append({
                'id': s_conn.get_id(),
                'uuid': s_conn.get_uuid(),
                'type': s_conn.get_connection_type(),
                'autoconnect': s_conn.get_autoconnect(),
            })
        return result

    def get_wifi_access_points(self):
        """Return APs visible to all WiFi devices."""
        result = []
        for dev in self._client.get_devices():
            if dev.get_device_type() != NM.DeviceType.WIFI:
                continue
            for ap in dev.get_access_points():
                ssid_bytes = ap.get_ssid()
                if ssid_bytes is not None:
                    ssid = NM.utils_ssid_to_utf8(ssid_bytes.get_data())
                else:
                    ssid = ''
                result.append({
                    'ssid': ssid,
                    'strength': ap.get_strength(),
                    'frequency': ap.get_frequency(),
                    'flags': int(ap.get_flags()),
                    'wpa_flags': int(ap.get_wpa_flags()),
                    'rsn_flags': int(ap.get_rsn_flags()),
                    'bssid': ap.get_bssid(),
                })
        return result

    def request_wifi_scan(self):
        """Trigger a passive scan on all WiFi devices (fire-and-forget)."""
        for dev in self._client.get_devices():
            if dev.get_device_type() != NM.DeviceType.WIFI:
                continue
            try:
                dev.request_scan_async(None, None, None)
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _device_to_dict(self, dev):
        """Convert an NM.Device to a plain dict."""
        ip4_addresses = []
        ip6_addresses = []
        gateway = None
        dns_servers = []

        ip4_cfg = dev.get_ip4_config()
        if ip4_cfg is not None:
            for addr in ip4_cfg.get_addresses():
                ip4_addresses.append(f'{addr.get_address()}/{addr.get_prefix()}')
            gateway = ip4_cfg.get_gateway()
            dns_servers = list(ip4_cfg.get_nameservers())

        ip6_cfg = dev.get_ip6_config()
        if ip6_cfg is not None:
            for addr in ip6_cfg.get_addresses():
                ip6_addresses.append(f'{addr.get_address()}/{addr.get_prefix()}')

        # Connection profile name
        connection_id = None
        ac = dev.get_active_connection()
        if ac is not None:
            remote_conn = ac.get_connection()
            if remote_conn is not None:
                s_conn = remote_conn.get_setting_connection()
                if s_conn is not None:
                    connection_id = s_conn.get_id()

        dev_type = dev.get_device_type()
        dev_state = dev.get_state()

        return {
            'name': dev.get_iface(),
            'type': DEVICE_TYPE_MAP.get(dev_type, 'unknown'),
            'state': STATE_MAP.get(dev_state, 'unknown'),
            'ip4_addresses': ip4_addresses,
            'ip6_addresses': ip6_addresses,
            'gateway': gateway,
            'dns_servers': dns_servers,
            'mac': dev.get_hw_address(),
            'driver': dev.get_driver(),
            'mtu': dev.get_mtu(),
            'connection_id': connection_id,
        }
