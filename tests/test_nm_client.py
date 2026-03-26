"""Integration tests for NMClientWrapper.

These tests run against the live NetworkManager daemon on the host system.
Expected system state:
  - enp8s0  : ethernet, UP, has an IP address
  - wlp7s0  : wifi, present
"""

import pytest
from backend.nm_client import NMClientWrapper, DEVICE_TYPE_MAP, STATE_MAP

VALID_TYPES = set(DEVICE_TYPE_MAP.values()) | {'unknown'}
VALID_STATES = set(STATE_MAP.values()) | {'unknown'}

REQUIRED_DEVICE_FIELDS = {'name', 'type', 'state', 'ip4_addresses', 'mac'}


@pytest.fixture(scope='module')
def client():
    return NMClientWrapper()


@pytest.fixture(scope='module')
def devices(client):
    return client.get_devices()


# ------------------------------------------------------------------
# Device list tests
# ------------------------------------------------------------------

def test_get_devices_returns_list(devices):
    assert isinstance(devices, list)
    assert len(devices) > 0


def test_device_has_required_fields(devices):
    for dev in devices:
        missing = REQUIRED_DEVICE_FIELDS - dev.keys()
        assert not missing, (
            f"Device '{dev.get('name', '?')}' is missing fields: {missing}"
        )


def test_ethernet_device_exists(devices):
    names = [d['name'] for d in devices]
    assert 'enp8s0' in names, f"enp8s0 not found in devices: {names}"


def test_ethernet_has_ip(client):
    dev = client.get_device('enp8s0')
    assert dev is not None, "get_device('enp8s0') returned None"
    assert len(dev['ip4_addresses']) > 0, (
        f"enp8s0 has no IPv4 addresses: {dev}"
    )


# ------------------------------------------------------------------
# Connection list tests
# ------------------------------------------------------------------

def test_get_connections_returns_list(client):
    conns = client.get_connections()
    assert isinstance(conns, list)
    assert len(conns) > 0
    for conn in conns:
        assert 'id' in conn
        assert 'uuid' in conn
        assert 'type' in conn
        assert 'autoconnect' in conn


# ------------------------------------------------------------------
# Type / state value sanity tests
# ------------------------------------------------------------------

def test_device_type_values(devices):
    for dev in devices:
        assert dev['type'] in VALID_TYPES, (
            f"Device '{dev['name']}' has unexpected type '{dev['type']}'"
        )


def test_device_state_values(devices):
    for dev in devices:
        assert dev['state'] in VALID_STATES, (
            f"Device '{dev['name']}' has unexpected state '{dev['state']}'"
        )
