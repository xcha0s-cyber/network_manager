"""Integration tests for DNSInfo.

These tests run against the live system (Pop!_OS 22.04, systemd-resolved active).
"""

import pytest
from backend.dns import DNSInfo


@pytest.fixture(scope='module')
def dns():
    return DNSInfo()


# ------------------------------------------------------------------
# get_system_dns
# ------------------------------------------------------------------

def test_get_system_dns_returns_list(dns):
    result = dns.get_system_dns()
    assert isinstance(result, list)


def test_system_dns_has_at_least_one(dns):
    result = dns.get_system_dns()
    assert len(result) >= 1, (
        f"Expected at least one nameserver in /etc/resolv.conf, got: {result}"
    )


# ------------------------------------------------------------------
# get_dns_source
# ------------------------------------------------------------------

def test_get_dns_source_returns_string(dns):
    result = dns.get_dns_source()
    assert isinstance(result, str)
    assert len(result) > 0, "get_dns_source() returned an empty string"


# ------------------------------------------------------------------
# get_per_interface_dns
# ------------------------------------------------------------------

def test_get_per_interface_dns(dns):
    result = dns.get_per_interface_dns()
    assert isinstance(result, dict), (
        f"Expected dict from get_per_interface_dns(), got {type(result)}"
    )
    # Each value must be a list
    for iface, servers in result.items():
        assert isinstance(iface, str), f"Interface key is not a string: {iface!r}"
        assert isinstance(servers, list), (
            f"DNS servers for '{iface}' should be a list, got {type(servers)}"
        )
