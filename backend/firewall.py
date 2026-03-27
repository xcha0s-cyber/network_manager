import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from .privilege import run_privileged

TABLE_NAME = "netmanager"
CHAIN_NAME = "blocked"


class FirewallConfig:
    """
    Manages the persistent JSON config file for blocked hosts.
    Does not require root privileges.
    """

    DEFAULT_CONFIG_PATH = Path.home() / ".config" / "netmanager" / "blocked-hosts.json"

    def __init__(self, config_path=None):
        if config_path is None:
            self.config_path = self.DEFAULT_CONFIG_PATH
        else:
            self.config_path = Path(config_path)

        self._blocked = []

        if self.config_path.exists():
            self.load()

    def load(self):
        """Load blocked hosts from JSON file."""
        try:
            with open(self.config_path, "r") as fh:
                data = json.load(fh)
            self._blocked = data.get("blocked", [])
        except (OSError, json.JSONDecodeError):
            self._blocked = []

    def save(self):
        """Save blocked hosts to JSON file."""
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.config_path, "w") as fh:
            json.dump({"blocked": self._blocked}, fh, indent=2)

    def get_blocked(self):
        """Returns a copy of the blocked hosts list."""
        return list(self._blocked)

    def add_blocked(self, ip, source="manual"):
        """
        Add an IP to the blocked list with metadata.
        No-op if the IP is already blocked.
        """
        for entry in self._blocked:
            if entry.get("ip") == ip:
                return  # already blocked, no duplicate

        timestamp = datetime.now(timezone.utc).isoformat()
        self._blocked.append({
            "ip": ip,
            "source": source,
            "timestamp": timestamp,
        })

    def remove_blocked(self, ip):
        """Remove an IP from the blocked list."""
        self._blocked = [e for e in self._blocked if e.get("ip") != ip]

    def import_blocklist(self, text):
        """
        Parse a plain-text blocklist (one IP per line).
        Lines starting with '#' and blank lines are skipped.
        Returns the count of newly added IPs.
        """
        count = 0
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            ip = line.split()[0]  # take first token on the line
            before = len(self._blocked)
            self.add_blocked(ip, source="import")
            if len(self._blocked) > before:
                count += 1
        return count

    def export_blocklist(self):
        """Export blocked IPs as a plain-text list, one IP per line."""
        return "\n".join(e["ip"] for e in self._blocked)


class FirewallManager:
    """
    Manages nftables rules for blocking/unblocking IPs.
    Requires root or pkexec for nft commands.
    """

    NFT_BIN = "/usr/sbin/nft"

    def __init__(self, config_path=None):
        self.config = FirewallConfig(config_path)

    def is_available(self):
        """Check whether nft is available on this system."""
        try:
            result = subprocess.run(
                [self.NFT_BIN, "--version"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            return result.returncode == 0
        except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
            return False

    def ensure_table(self):
        """
        Create the netmanager inet table and blocked / blocked_output chains
        if they don't already exist.
        """
        cmds = [
            [self.NFT_BIN, "add", "table", "inet", TABLE_NAME],
            [
                self.NFT_BIN, "add", "chain", "inet", TABLE_NAME, CHAIN_NAME,
                "{", "type", "filter", "hook", "input", "priority", "0", ";", "}",
            ],
            [
                self.NFT_BIN, "add", "chain", "inet", TABLE_NAME, f"{CHAIN_NAME}_output",
                "{", "type", "filter", "hook", "output", "priority", "0", ";", "}",
            ],
        ]
        for cmd in cmds:
            run_privileged(cmd)

    def _build_block_cmd(self, ip):
        """Build the nft command to block incoming traffic from an IP."""
        return [
            self.NFT_BIN, "add", "rule", "inet", TABLE_NAME, CHAIN_NAME,
            "ip", "saddr", ip, "drop",
        ]

    def _build_block_output_cmd(self, ip):
        """Build the nft command to block outgoing traffic to an IP."""
        return [
            self.NFT_BIN, "add", "rule", "inet", TABLE_NAME, f"{CHAIN_NAME}_output",
            "ip", "daddr", ip, "drop",
        ]

    def _build_unblock_cmd(self, ip):
        """
        Build the nft command to flush all rules from the blocked chains.
        Used as part of the reapply-all strategy.
        """
        return [self.NFT_BIN, "flush", "chain", "inet", TABLE_NAME, CHAIN_NAME]

    def _reapply_all_rules(self):
        """Flush both chains and re-add rules for all currently blocked hosts."""
        # Flush input chain
        run_privileged([self.NFT_BIN, "flush", "chain", "inet", TABLE_NAME, CHAIN_NAME])
        # Flush output chain
        run_privileged([
            self.NFT_BIN, "flush", "chain", "inet", TABLE_NAME, f"{CHAIN_NAME}_output",
        ])

        for entry in self.config.get_blocked():
            ip = entry["ip"]
            run_privileged(self._build_block_cmd(ip))
            run_privileged(self._build_block_output_cmd(ip))

    def block_ip(self, ip):
        """
        Block an IP address: add nftables drop rules and save to config.
        """
        self.ensure_table()
        run_privileged(self._build_block_cmd(ip))
        run_privileged(self._build_block_output_cmd(ip))
        self.config.add_blocked(ip)
        self.config.save()

    def unblock_ip(self, ip):
        """
        Unblock an IP address: remove from config, flush and reapply remaining rules.
        """
        self.config.remove_blocked(ip)
        self.config.save()
        self._reapply_all_rules()

    def list_rules(self):
        """
        List the current nftables ruleset.
        Runs nft directly (without pkexec) and returns stdout.
        """
        result = subprocess.run(
            [self.NFT_BIN, "list", "ruleset"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        return result.stdout
