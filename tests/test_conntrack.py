import sys
import os
import pytest
from unittest.mock import patch, mock_open

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from backend.conntrack import parse_conntrack_line, reverse_dns, ConntrackReader


# ---------------------------------------------------------------------------
# parse_conntrack_line tests
# ---------------------------------------------------------------------------

TCP_LINE = (
    "ipv4     2 tcp      6 300 ESTABLISHED "
    "src=192.168.1.60 dst=140.82.121.3 sport=54321 dport=443 "
    "packets=100 bytes=50000 "
    "src=140.82.121.3 dst=192.168.1.60 sport=443 dport=54321 "
    "packets=200 bytes=150000 [ASSURED] mark=0 use=2"
)

UDP_LINE = (
    "ipv4     2 udp      17 30 "
    "src=10.0.0.1 dst=8.8.8.8 sport=12345 dport=53 "
    "packets=1 bytes=76 "
    "src=8.8.8.8 dst=10.0.0.1 sport=53 dport=12345 "
    "packets=1 bytes=120 mark=0 use=1"
)


def test_parse_line_tcp():
    result = parse_conntrack_line(TCP_LINE)
    assert result is not None
    assert result["protocol"] == "tcp"
    assert result["src"] == "192.168.1.60"
    assert result["dst"] == "140.82.121.3"
    assert result["sport"] == 54321
    assert result["dport"] == 443
    assert result["state"] == "ESTABLISHED"
    assert result["tx_bytes"] == 50000
    assert result["rx_bytes"] == 150000


def test_parse_line_udp():
    result = parse_conntrack_line(UDP_LINE)
    assert result is not None
    assert result["protocol"] == "udp"
    assert result["src"] == "10.0.0.1"
    assert result["dst"] == "8.8.8.8"
    assert result["sport"] == 12345
    assert result["dport"] == 53
    # UDP has no state keyword
    assert result["state"] is None
    assert result["tx_bytes"] == 76
    assert result["rx_bytes"] == 120


def test_parse_line_invalid():
    assert parse_conntrack_line("") is None
    assert parse_conntrack_line("garbage nonsense line") is None
    assert parse_conntrack_line("ipv4 2 xyz 6 something") is None


# ---------------------------------------------------------------------------
# ConntrackReader tests
# ---------------------------------------------------------------------------

def test_conntrack_reader_returns_list():
    reader = ConntrackReader()

    # Case 1: /proc/net/nf_conntrack not readable — must return empty list
    with patch("builtins.open", side_effect=PermissionError("no access")):
        result = reader.read()
    assert isinstance(result, list)
    assert result == []

    # Case 2: readable file with one valid TCP line
    with patch("builtins.open", mock_open(read_data=TCP_LINE + "\n")):
        result = reader.read()
    assert isinstance(result, list)
    assert len(result) == 1
    assert result[0]["protocol"] == "tcp"


# ---------------------------------------------------------------------------
# reverse_dns tests
# ---------------------------------------------------------------------------

def test_reverse_dns_caches():
    """The same IP must return the identical object (cache hit)."""
    # Clear the LRU cache so this test is deterministic
    reverse_dns.cache_clear()

    with patch("socket.gethostbyaddr", return_value=("example.com", [], ["93.184.216.34"])) as mock_dns:
        result1 = reverse_dns("93.184.216.34")
        result2 = reverse_dns("93.184.216.34")

    assert result1 == "example.com"
    assert result2 == "example.com"
    # socket.gethostbyaddr should only have been called once due to caching
    mock_dns.assert_called_once_with("93.184.216.34")

    reverse_dns.cache_clear()


def test_reverse_dns_returns_ip_on_failure():
    reverse_dns.cache_clear()
    with patch("socket.gethostbyaddr", side_effect=socket.herror):
        result = reverse_dns("1.2.3.4")
    assert result == "1.2.3.4"
    reverse_dns.cache_clear()


import socket  # noqa: E402 — needed for the herror reference above
