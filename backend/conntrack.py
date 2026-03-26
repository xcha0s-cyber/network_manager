import socket
import re
from functools import lru_cache


@lru_cache(maxsize=1024)
def reverse_dns(ip):
    """Resolve an IP address to a hostname. Returns hostname or IP on failure."""
    try:
        hostname, _, _ = socket.gethostbyaddr(ip)
        return hostname
    except (socket.herror, socket.gaierror, OSError):
        return ip


def parse_conntrack_line(line):
    """
    Parse a single line from /proc/net/nf_conntrack.

    Returns a dict with keys:
        protocol, src, dst, sport, dport, state, tx_bytes, rx_bytes
    or None on parse failure.
    """
    try:
        fields = line.split()
        if len(fields) < 3:
            return None

        # 3rd field (index 2) is the protocol name
        protocol = fields[2].lower()
        if protocol not in ("tcp", "udp", "icmp"):
            return None

        # Extract key=value pairs — first occurrence wins for src/dst/sport/dport/bytes
        src = dst = sport = dport = None
        bytes_values = []
        state = None

        # TCP state keywords that can appear as bare tokens
        tcp_states = {
            "ESTABLISHED", "TIME_WAIT", "CLOSE_WAIT", "LAST_ACK",
            "FIN_WAIT", "SYN_SENT", "SYN_RECV", "CLOSE", "LISTEN",
        }

        for token in fields:
            if "=" in token:
                key, _, value = token.partition("=")
                if key == "src" and src is None:
                    src = value
                elif key == "dst" and dst is None:
                    dst = value
                elif key == "sport" and sport is None:
                    sport = int(value)
                elif key == "dport" and dport is None:
                    dport = int(value)
                elif key == "bytes":
                    bytes_values.append(int(value))
            else:
                # Bare token — check for TCP state
                if state is None and token in tcp_states:
                    state = token

        if src is None or dst is None:
            return None

        tx_bytes = bytes_values[0] if len(bytes_values) > 0 else None
        rx_bytes = bytes_values[1] if len(bytes_values) > 1 else None

        return {
            "protocol": protocol,
            "src": src,
            "dst": dst,
            "sport": sport,
            "dport": dport,
            "state": state,
            "tx_bytes": tx_bytes,
            "rx_bytes": rx_bytes,
        }
    except Exception:
        return None


class ConntrackReader:
    """Reads and parses /proc/net/nf_conntrack."""

    CONNTRACK_PATH = "/proc/net/nf_conntrack"

    def read(self):
        """
        Read /proc/net/nf_conntrack and return a list of parsed connection dicts.
        Returns an empty list if the file cannot be read (e.g. no root access).
        """
        results = []
        try:
            with open(self.CONNTRACK_PATH, "r") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    parsed = parse_conntrack_line(line)
                    if parsed is not None:
                        results.append(parsed)
        except (OSError, PermissionError):
            return []
        return results

    def read_with_dns(self):
        """
        Like read(), but adds a 'dst_hostname' field resolved via reverse_dns.
        """
        connections = self.read()
        for conn in connections:
            conn["dst_hostname"] = reverse_dns(conn["dst"])
        return connections
