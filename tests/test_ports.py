import unittest

from backend.ports import PortScanner


class TestPortScanner(unittest.TestCase):
    def setUp(self):
        self.scanner = PortScanner()

    # ------------------------------------------------------------------
    # Listening
    # ------------------------------------------------------------------

    def test_get_listening_returns_list(self):
        result = self.scanner.get_listening()
        self.assertIsInstance(result, list)

    def test_listening_entry_has_fields(self):
        result = self.scanner.get_listening()
        if not result:
            self.skipTest("No listening ports found on this system")
        required = {"protocol", "local_address", "local_port", "process", "pid", "state"}
        for entry in result:
            for field in required:
                self.assertIn(
                    field,
                    entry,
                    msg=f"Field '{field}' missing from listening entry: {entry}",
                )

    # ------------------------------------------------------------------
    # Established
    # ------------------------------------------------------------------

    def test_get_established_returns_list(self):
        result = self.scanner.get_established()
        self.assertIsInstance(result, list)

    def test_established_entry_has_fields(self):
        result = self.scanner.get_established()
        if not result:
            self.skipTest("No established connections found on this system")
        required = {
            "protocol",
            "local_address",
            "local_port",
            "remote_address",
            "remote_port",
            "state",
            "process",
            "pid",
        }
        for entry in result:
            for field in required:
                self.assertIn(
                    field,
                    entry,
                    msg=f"Field '{field}' missing from established entry: {entry}",
                )

    # ------------------------------------------------------------------
    # Protocol values
    # ------------------------------------------------------------------

    def test_protocol_values(self):
        listening = self.scanner.get_listening()
        established = self.scanner.get_established()
        all_entries = listening + established
        if not all_entries:
            self.skipTest("No entries found to check protocol values")
        valid_protocols = {"tcp", "udp"}
        for entry in all_entries:
            self.assertIn(
                entry["protocol"],
                valid_protocols,
                msg=f"Unexpected protocol value: {entry['protocol']}",
            )


if __name__ == "__main__":
    unittest.main()
