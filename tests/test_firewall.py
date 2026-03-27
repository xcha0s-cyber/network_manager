import json
import os
import tempfile
import unittest
from pathlib import Path

from backend.firewall import FirewallConfig, FirewallManager


class TestFirewallConfig(unittest.TestCase):
    """Tests for FirewallConfig — no root required."""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.config_path = os.path.join(self.tmpdir, "blocked-hosts.json")

    def _make_config(self):
        return FirewallConfig(config_path=self.config_path)

    def test_save_and_load_blocked_hosts(self):
        cfg = self._make_config()
        cfg.add_blocked("192.168.1.1")
        cfg.add_blocked("10.0.0.1", source="import")
        cfg.save()

        cfg2 = self._make_config()
        blocked = cfg2.get_blocked()
        ips = [e["ip"] for e in blocked]
        self.assertIn("192.168.1.1", ips)
        self.assertIn("10.0.0.1", ips)
        self.assertEqual(len(blocked), 2)

        # Verify metadata
        entry = next(e for e in blocked if e["ip"] == "10.0.0.1")
        self.assertEqual(entry["source"], "import")
        self.assertIn("timestamp", entry)

    def test_remove_blocked(self):
        cfg = self._make_config()
        cfg.add_blocked("1.2.3.4")
        cfg.add_blocked("5.6.7.8")
        cfg.remove_blocked("1.2.3.4")

        blocked = cfg.get_blocked()
        ips = [e["ip"] for e in blocked]
        self.assertNotIn("1.2.3.4", ips)
        self.assertIn("5.6.7.8", ips)

    def test_import_blocklist(self):
        cfg = self._make_config()
        text = """
# This is a comment
192.168.0.1
  10.0.0.2
# another comment

172.16.0.1
"""
        count = cfg.import_blocklist(text)
        self.assertEqual(count, 3)
        ips = [e["ip"] for e in cfg.get_blocked()]
        self.assertIn("192.168.0.1", ips)
        self.assertIn("10.0.0.2", ips)
        self.assertIn("172.16.0.1", ips)

    def test_export_blocklist(self):
        cfg = self._make_config()
        cfg.add_blocked("1.1.1.1")
        cfg.add_blocked("2.2.2.2")
        exported = cfg.export_blocklist()
        lines = exported.splitlines()
        self.assertIn("1.1.1.1", lines)
        self.assertIn("2.2.2.2", lines)
        self.assertEqual(len(lines), 2)

    def test_no_duplicate_blocks(self):
        cfg = self._make_config()
        cfg.add_blocked("9.9.9.9")
        cfg.add_blocked("9.9.9.9")  # duplicate
        cfg.add_blocked("9.9.9.9", source="import")  # duplicate with different source

        blocked = cfg.get_blocked()
        ips = [e["ip"] for e in blocked]
        self.assertEqual(ips.count("9.9.9.9"), 1)


class TestNftablesCommands(unittest.TestCase):
    """Tests for FirewallManager command builders — no root required."""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.config_path = os.path.join(self.tmpdir, "blocked-hosts.json")
        self.manager = FirewallManager(config_path=self.config_path)

    def test_block_ip_command(self):
        ip = "203.0.113.42"
        cmd = self.manager._build_block_cmd(ip)
        # Should be a list
        self.assertIsInstance(cmd, list)
        # Must contain 'nft' (via the NFT_BIN path)
        cmd_str = " ".join(cmd)
        self.assertIn("nft", cmd_str)
        # Must reference the target IP
        self.assertIn(ip, cmd)

    def test_unblock_ip_command(self):
        ip = "203.0.113.42"
        cmd = self.manager._build_unblock_cmd(ip)
        self.assertIsInstance(cmd, list)
        cmd_str = " ".join(cmd)
        self.assertIn("nft", cmd_str)


if __name__ == "__main__":
    unittest.main()
