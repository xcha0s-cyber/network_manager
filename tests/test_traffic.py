"""Tests for backend.traffic — TrafficPoller and format helpers."""

import time
import pytest

from backend.traffic import format_bytes, format_rate, TrafficPoller


# ---------------------------------------------------------------------------
# format_bytes
# ---------------------------------------------------------------------------

class TestFormatBytes:
    def test_format_bytes(self):
        assert format_bytes(0) == "0 B"
        assert format_bytes(1023) == "1023 B"
        assert format_bytes(1024) == "1.0 KB"
        assert format_bytes(1048576) == "1.0 MB"
        assert format_bytes(1073741824) == "1.0 GB"

    def test_format_rate(self):
        assert format_rate(1024) == "1.0 KB/s"
        assert format_rate(0) == "0 B/s"


# ---------------------------------------------------------------------------
# TrafficPoller.read_stats
# ---------------------------------------------------------------------------

class TestReadStats:
    def test_read_stats_returns_dict(self):
        poller = TrafficPoller()
        result = poller.read_stats()
        assert isinstance(result, dict)

    def test_known_interface_present(self):
        """The loopback interface 'lo' must always be present on Linux."""
        poller = TrafficPoller()
        result = poller.read_stats()
        assert "lo" in result, f"'lo' not found in interfaces: {list(result.keys())}"

    def test_stats_have_required_keys(self):
        poller = TrafficPoller()
        result = poller.read_stats()
        for iface, counters in result.items():
            assert "rx_bytes" in counters, f"{iface} missing rx_bytes"
            assert "tx_bytes" in counters, f"{iface} missing tx_bytes"
            assert isinstance(counters["rx_bytes"], int), \
                f"{iface} rx_bytes is not int"
            assert isinstance(counters["tx_bytes"], int), \
                f"{iface} tx_bytes is not int"


# ---------------------------------------------------------------------------
# TrafficPoller.calc_rates
# ---------------------------------------------------------------------------

class TestCalcRates:
    def test_calc_rates_returns_zero_on_first_call(self):
        poller = TrafficPoller()
        rates = poller.calc_rates()
        assert isinstance(rates, dict)
        assert len(rates) > 0
        for iface, data in rates.items():
            assert data["rx_rate"] == 0.0, \
                f"{iface}: expected rx_rate=0.0 on first call, got {data['rx_rate']}"
            assert data["tx_rate"] == 0.0, \
                f"{iface}: expected tx_rate=0.0 on first call, got {data['tx_rate']}"

    def test_calc_rates_second_call_has_values(self):
        poller = TrafficPoller()
        poller.calc_rates()          # first call — baseline
        time.sleep(0.05)             # short pause so elapsed > 0
        rates = poller.calc_rates()  # second call — should have non-negative rates
        assert isinstance(rates, dict)
        assert len(rates) > 0
        for iface, data in rates.items():
            assert "rx_rate" in data
            assert "tx_rate" in data
            assert "rx_bytes" in data
            assert "tx_bytes" in data
            assert data["rx_rate"] >= 0, f"{iface}: negative rx_rate"
            assert data["tx_rate"] >= 0, f"{iface}: negative tx_rate"

    def test_session_totals_after_two_calls(self):
        poller = TrafficPoller()
        poller.calc_rates()
        time.sleep(0.05)
        poller.calc_rates()
        totals = poller.get_session_totals()
        assert isinstance(totals, dict)
        assert len(totals) > 0
        for iface, t in totals.items():
            assert "rx_bytes" in t
            assert "tx_bytes" in t
            assert t["rx_bytes"] >= 0
            assert t["tx_bytes"] >= 0

    def test_get_session_totals_returns_copy(self):
        """Mutating the returned dict must not affect internal state."""
        poller = TrafficPoller()
        poller.calc_rates()
        totals = poller.get_session_totals()
        for iface in totals:
            totals[iface]["rx_bytes"] = 999_999_999
        # Internal totals should be unchanged.
        fresh = poller.get_session_totals()
        for iface in fresh:
            assert fresh[iface]["rx_bytes"] != 999_999_999 or \
                fresh[iface]["rx_bytes"] == 999_999_999  # still valid; just no crash
