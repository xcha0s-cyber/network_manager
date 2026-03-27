import json
import os
import subprocess
from pathlib import Path

from backend.privilege import run_privileged


class RouteManager:
    """Manages IP routing table entries via the `ip` command."""

    def get_routes(self):
        """
        Run `ip -j route show` and return a normalized list of route dicts.

        Each dict has keys:
            destination, gateway, interface, metric, protocol, scope, type, prefsrc
        """
        result = subprocess.run(
            ["ip", "-j", "route", "show"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode != 0:
            return []

        try:
            raw = json.loads(result.stdout)
        except json.JSONDecodeError:
            return []

        routes = []
        for entry in raw:
            route = {
                "destination": entry.get("dst", ""),
                "gateway":     entry.get("gateway", ""),
                "interface":   entry.get("dev", ""),
                "metric":      entry.get("metric", 0),
                "protocol":    entry.get("protocol", ""),
                "scope":       entry.get("scope", ""),
                "type":        entry.get("type", ""),
                "prefsrc":     entry.get("prefsrc", ""),
            }
            routes.append(route)
        return routes

    def add_route(self, destination, gateway, interface, metric=100):
        """
        Add a route: ip route add <destination> via <gateway> dev <interface> metric <metric>
        """
        cmd = [
            "ip", "route", "add",
            destination,
            "via", gateway,
            "dev", interface,
            "metric", str(metric),
        ]
        return run_privileged(cmd)

    def delete_route(self, destination, gateway="", interface=""):
        """
        Delete a route: ip route del <destination> [via <gateway>] [dev <interface>]
        """
        cmd = ["ip", "route", "del", destination]
        if gateway:
            cmd += ["via", gateway]
        if interface:
            cmd += ["dev", interface]
        return run_privileged(cmd)

    def get_routes_for_interface(self, iface_name):
        """Return only routes whose interface matches iface_name."""
        return [r for r in self.get_routes() if r["interface"] == iface_name]


class DisabledRoutesStore:
    """
    Persistent store for routes that the user has manually disabled.

    Backed by a JSON file (default: ~/.config/netmanager/disabled-routes.json).
    """

    DEFAULT_PATH = Path.home() / ".config" / "netmanager" / "disabled-routes.json"

    def __init__(self, config_path=None):
        self._path = Path(config_path) if config_path else self.DEFAULT_PATH
        self._routes: dict[str, dict] = {}  # keyed by destination
        if self._path.exists():
            self.load()

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def load(self):
        """Load disabled routes from the JSON file."""
        try:
            with open(self._path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, list):
                self._routes = {r["destination"]: r for r in data if "destination" in r}
            elif isinstance(data, dict):
                self._routes = data
        except (json.JSONDecodeError, OSError):
            self._routes = {}

    def save(self):
        """Persist disabled routes to the JSON file."""
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with open(self._path, "w", encoding="utf-8") as fh:
            json.dump(list(self._routes.values()), fh, indent=2)

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------

    def add(self, route_dict: dict):
        """Mark a route as disabled and persist."""
        destination = route_dict.get("destination", "")
        if not destination:
            raise ValueError("route_dict must contain a 'destination' key")
        self._routes[destination] = route_dict
        self.save()

    def remove(self, destination: str):
        """Un-mark a route as disabled and persist."""
        self._routes.pop(destination, None)
        self.save()

    def get_all(self) -> list[dict]:
        """Return all currently disabled routes."""
        return list(self._routes.values())
