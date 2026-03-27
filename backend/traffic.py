"""Traffic statistics poller — reads /sys/class/net statistics and calculates rates."""

import os
import time


def format_bytes(num_bytes: int) -> str:
    """Return a human-readable string for a byte count."""
    if num_bytes < 1024:
        return f"{num_bytes} B"
    elif num_bytes < 1024 ** 2:
        return f"{num_bytes / 1024:.1f} KB"
    elif num_bytes < 1024 ** 3:
        return f"{num_bytes / 1024 ** 2:.1f} MB"
    else:
        return f"{num_bytes / 1024 ** 3:.1f} GB"


def format_rate(bytes_per_sec: float) -> str:
    """Return a human-readable bandwidth rate string."""
    return format_bytes(int(bytes_per_sec)) + "/s"


class TrafficPoller:
    """Polls /sys/class/net interface statistics and calculates transfer rates."""

    def __init__(self):
        self._prev_stats = None
        self._prev_time = None
        self._session_totals = {}

    def read_stats(self) -> dict:
        """Read raw byte counters from /sys/class/net.

        Returns:
            {iface: {"rx_bytes": int, "tx_bytes": int}}
        """
        stats = {}
        net_path = "/sys/class/net"
        try:
            interfaces = os.listdir(net_path)
        except OSError:
            return stats

        for iface in interfaces:
            rx_path = os.path.join(net_path, iface, "statistics", "rx_bytes")
            tx_path = os.path.join(net_path, iface, "statistics", "tx_bytes")
            try:
                with open(rx_path) as f:
                    rx = int(f.read().strip())
                with open(tx_path) as f:
                    tx = int(f.read().strip())
                stats[iface] = {"rx_bytes": rx, "tx_bytes": tx}
            except (OSError, ValueError):
                continue

        return stats

    def calc_rates(self) -> dict:
        """Calculate per-interface transfer rates since the last call.

        On the first call, rates are reported as 0 and the current counters are
        stored as the baseline.

        Returns:
            {iface: {"rx_rate": float, "tx_rate": float,
                     "rx_bytes": int, "tx_bytes": int}}
        """
        now = time.monotonic()
        current = self.read_stats()

        result = {}

        if self._prev_stats is None or self._prev_time is None:
            # First call — no previous data, return zero rates.
            for iface, counters in current.items():
                result[iface] = {
                    "rx_rate": 0.0,
                    "tx_rate": 0.0,
                    "rx_bytes": counters["rx_bytes"],
                    "tx_bytes": counters["tx_bytes"],
                }
                # Initialise session totals.
                if iface not in self._session_totals:
                    self._session_totals[iface] = {"rx_bytes": 0, "tx_bytes": 0}
        else:
            elapsed = now - self._prev_time
            if elapsed <= 0:
                elapsed = 1e-9  # avoid division by zero

            for iface, counters in current.items():
                prev = self._prev_stats.get(iface)
                if prev is not None:
                    rx_delta = max(0, counters["rx_bytes"] - prev["rx_bytes"])
                    tx_delta = max(0, counters["tx_bytes"] - prev["tx_bytes"])
                else:
                    rx_delta = 0
                    tx_delta = 0

                rx_rate = rx_delta / elapsed
                tx_rate = tx_delta / elapsed

                result[iface] = {
                    "rx_rate": rx_rate,
                    "tx_rate": tx_rate,
                    "rx_bytes": counters["rx_bytes"],
                    "tx_bytes": counters["tx_bytes"],
                }

                # Accumulate session totals.
                if iface not in self._session_totals:
                    self._session_totals[iface] = {"rx_bytes": 0, "tx_bytes": 0}
                self._session_totals[iface]["rx_bytes"] += rx_delta
                self._session_totals[iface]["tx_bytes"] += tx_delta

        self._prev_stats = current
        self._prev_time = now
        return result

    def get_session_totals(self) -> dict:
        """Return a copy of the cumulative session byte totals per interface."""
        return {
            iface: dict(counters)
            for iface, counters in self._session_totals.items()
        }
