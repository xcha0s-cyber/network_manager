"""Tests for DockerNetInfo.

TestDockerNet requires a running Docker daemon and is skipped otherwise.
TestDockerNotAvailable runs unconditionally.
"""

import subprocess
import unittest

from backend.docker_net import DockerNetInfo


def docker_available():
    """Return True if the Docker daemon is reachable."""
    try:
        result = subprocess.run(
            ['docker', 'info'],
            capture_output=True,
            timeout=5,
        )
        return result.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


@unittest.skipUnless(docker_available(), "Docker not available")
class TestDockerNet(unittest.TestCase):
    """Integration tests that require a running Docker daemon."""

    def setUp(self):
        self.client = DockerNetInfo()
        self.networks = self.client.get_networks()

    def test_get_networks_returns_list(self):
        self.assertIsInstance(self.networks, list)

    def test_network_has_fields(self):
        if not self.networks:
            self.skipTest("No Docker networks found on this system")
        required = {'name', 'id', 'driver', 'subnet'}
        for net in self.networks:
            missing = required - net.keys()
            self.assertFalse(
                missing,
                f"Network '{net.get('name', '?')}' is missing fields: {missing}",
            )

    def test_bridge_network_exists(self):
        names = [n['name'] for n in self.networks]
        self.assertIn('bridge', names, f"'bridge' not found in networks: {names}")


class TestDockerNotAvailable(unittest.TestCase):
    """Tests that work regardless of whether Docker is running."""

    def test_is_available_returns_bool(self):
        client = DockerNetInfo()
        result = client.is_available()
        self.assertIsInstance(result, bool)


if __name__ == '__main__':
    unittest.main()
