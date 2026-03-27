"""Docker network information backend using the docker CLI."""

import json
import subprocess


class DockerNetInfo:
    """Provides Docker network information by shelling out to the docker CLI."""

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def is_available(self):
        """Return True if the docker daemon is reachable (docker info succeeds)."""
        try:
            result = subprocess.run(
                ['docker', 'info'],
                capture_output=True,
                timeout=5,
            )
            return result.returncode == 0
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return False

    def get_networks(self):
        """Return a list of network dicts enriched with subnet, gateway and containers.

        Each dict has the keys:
            name, id, driver, scope, subnet, gateway, containers
        """
        try:
            result = subprocess.run(
                ['docker', 'network', 'ls', '--format', '{{json .}}'],
                capture_output=True,
                text=True,
                timeout=10,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return []

        if result.returncode != 0:
            return []

        networks = []
        for line in result.stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue

            network_id = entry.get('ID', '')
            details = self._inspect_network(network_id)

            networks.append({
                'name': entry.get('Name', ''),
                'id': network_id,
                'driver': entry.get('Driver', ''),
                'scope': entry.get('Scope', ''),
                'subnet': details.get('subnet', ''),
                'gateway': details.get('gateway', ''),
                'containers': details.get('containers', []),
            })

        return networks

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _inspect_network(self, network_id):
        """Run docker network inspect and return a dict with subnet, gateway, containers."""
        try:
            result = subprocess.run(
                ['docker', 'network', 'inspect', network_id],
                capture_output=True,
                text=True,
                timeout=10,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return {'subnet': '', 'gateway': '', 'containers': []}

        if result.returncode != 0:
            return {'subnet': '', 'gateway': '', 'containers': []}

        try:
            data = json.loads(result.stdout)
        except json.JSONDecodeError:
            return {'subnet': '', 'gateway': '', 'containers': []}

        if not data:
            return {'subnet': '', 'gateway': '', 'containers': []}

        network = data[0]

        # Extract subnet and gateway from IPAM.Config[0]
        subnet = ''
        gateway = ''
        ipam = network.get('IPAM', {})
        ipam_configs = ipam.get('Config', [])
        if ipam_configs:
            first = ipam_configs[0]
            subnet = first.get('Subnet', '')
            gateway = first.get('Gateway', '')

        # Extract containers from Containers dict
        containers = []
        raw_containers = network.get('Containers', {})
        for full_id, cinfo in raw_containers.items():
            containers.append({
                'id': full_id[:12],
                'name': cinfo.get('Name', ''),
                'ipv4': cinfo.get('IPv4Address', ''),
                'mac': cinfo.get('MacAddress', ''),
            })

        return {
            'subnet': subnet,
            'gateway': gateway,
            'containers': containers,
        }
