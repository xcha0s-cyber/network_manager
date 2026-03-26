import re
import subprocess


class PortScanner:
    """Wraps ss to retrieve listening and established port/connection info."""

    def get_listening(self):
        """Return list of listening ports (TCP + UDP).

        Each entry is a dict with keys:
            protocol, local_address, local_port, process, pid, state
        """
        tcp = self._parse_ss(["-tlnp"])
        udp = self._parse_ss(["-ulnp"])
        for entry in tcp:
            entry["protocol"] = "tcp"
            entry["state"] = "LISTEN"
        for entry in udp:
            entry["protocol"] = "udp"
            entry["state"] = "UNCONN"
        return tcp + udp

    def get_established(self):
        """Return list of established TCP connections.

        Each entry is a dict with keys:
            protocol, local_address, local_port, remote_address, remote_port,
            state, process, pid
        """
        entries = self._parse_ss(["-tnp"], state_filter="established")
        for entry in entries:
            entry["protocol"] = "tcp"
            entry["state"] = "ESTABLISHED"
        return entries

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _parse_ss(self, flags, state_filter=None):
        """Run ss with *flags* and return parsed list of dicts."""
        cmd = ["ss"] + flags
        if state_filter:
            cmd += ["state", state_filter]
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
            )
            output = result.stdout
        except Exception:
            return []

        entries = []
        lines = output.splitlines()
        # Skip header line
        for line in lines[1:]:
            line = line.strip()
            if not line:
                continue
            entry = self._parse_line(line, flags)
            if entry:
                entries.append(entry)
        return entries

    def _parse_line(self, line, flags):
        """Parse a single ss output line and return a dict or None."""
        # ss columns (listening/unconn):
        #   State Recv-Q Send-Q Local Address:Port Peer Address:Port [Process]
        # ss columns (established, no State column):
        #   Recv-Q Send-Q Local Address:Port Peer Address:Port [Process]

        # Determine whether this line has a State column.
        # Listening output always starts with LISTEN or UNCONN.
        # Established output (ss -tnp state established) has no State column.
        has_state_col = line.split()[0] in ("LISTEN", "UNCONN", "ESTAB", "TIME-WAIT",
                                             "CLOSE-WAIT", "SYN-SENT", "SYN-RECV",
                                             "FIN-WAIT-1", "FIN-WAIT-2", "LAST-ACK",
                                             "CLOSED")

        parts = line.split()
        try:
            if has_state_col:
                # state recv-q send-q local peer [process]
                local_str = parts[3]
                peer_str = parts[4]
            else:
                # recv-q send-q local peer [process]
                local_str = parts[2]
                peer_str = parts[3]
        except IndexError:
            return None

        local_addr, local_port = self._split_addr_port(local_str)
        remote_addr, remote_port = self._split_addr_port(peer_str)

        # Extract process / pid from users:(("name",pid=N,...)) pattern
        process = ""
        pid = ""
        users_match = re.search(r'users:\(\("([^"]+)",pid=(\d+)', line)
        if users_match:
            process = users_match.group(1)
            pid = users_match.group(2)

        entry = {
            "local_address": local_addr,
            "local_port": local_port,
            "remote_address": remote_addr,
            "remote_port": remote_port,
            "process": process,
            "pid": pid,
        }
        return entry

    def _split_addr_port(self, addr_str):
        """Split "127.0.0.1:8080", "[::1]:8080", or "*:8080" into (addr, port).

        Returns (address_str, port_str).  Port may be "*" for wildcard.
        """
        if addr_str.startswith("["):
            # IPv6 format: [addr]:port
            bracket_end = addr_str.index("]")
            addr = addr_str[1:bracket_end]
            port = addr_str[bracket_end + 2:]  # skip "]:"
        elif ":" in addr_str:
            # Could be "host%iface:port" or "host:port"
            # Split on last colon to handle addresses like "127.0.0.53%lo:53"
            last_colon = addr_str.rfind(":")
            addr = addr_str[:last_colon]
            port = addr_str[last_colon + 1:]
        else:
            addr = addr_str
            port = ""
        return addr, port
