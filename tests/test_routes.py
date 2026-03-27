"""
Tests for backend.routes — RouteManager and DisabledRoutesStore.
"""

import json
import os
import tempfile
import unittest

from backend.routes import DisabledRoutesStore, RouteManager


# ---------------------------------------------------------------------------
# RouteManager tests
# ---------------------------------------------------------------------------

class TestRouteReader(unittest.TestCase):

    def setUp(self):
        self.manager = RouteManager()
        self._routes = self.manager.get_routes()

    def test_get_routes_returns_list(self):
        """get_routes() must return a list."""
        self.assertIsInstance(self._routes, list)

    def test_routes_have_required_fields(self):
        """Every route dict must contain the four mandatory keys."""
        if not self._routes:
            self.skipTest("No routes returned — nothing to validate")

        required = {"destination", "gateway", "interface", "metric"}
        for route in self._routes:
            missing = required - route.keys()
            self.assertFalse(
                missing,
                f"Route is missing fields {missing}: {route}",
            )

    def test_default_route_exists(self):
        """There should be at least one route with destination 'default'."""
        destinations = [r["destination"] for r in self._routes]
        self.assertIn(
            "default",
            destinations,
            "Expected a 'default' route but none was found",
        )


# ---------------------------------------------------------------------------
# DisabledRoutesStore tests
# ---------------------------------------------------------------------------

class TestDisabledRoutes(unittest.TestCase):

    def setUp(self):
        # Use a fresh temporary directory for each test so tests are isolated.
        self._tmpdir = tempfile.TemporaryDirectory()
        self._store_path = os.path.join(self._tmpdir.name, "disabled-routes.json")

    def tearDown(self):
        self._tmpdir.cleanup()

    # helpers
    def _make_store(self):
        return DisabledRoutesStore(config_path=self._store_path)

    def test_save_and_load_disabled(self):
        """Routes added to the store survive a reload from disk."""
        route = {
            "destination": "10.0.0.0/8",
            "gateway": "192.168.1.1",
            "interface": "eth0",
            "metric": 100,
        }

        store = self._make_store()
        store.add(route)

        # Create a brand-new store instance that reads from the same file.
        reloaded = self._make_store()
        all_routes = reloaded.get_all()

        self.assertEqual(len(all_routes), 1)
        self.assertEqual(all_routes[0]["destination"], "10.0.0.0/8")

    def test_remove_disabled(self):
        """Removing a destination from the store persists across reloads."""
        route_a = {"destination": "192.168.0.0/16", "gateway": "", "interface": "eth0", "metric": 0}
        route_b = {"destination": "10.0.0.0/8",     "gateway": "", "interface": "eth1", "metric": 0}

        store = self._make_store()
        store.add(route_a)
        store.add(route_b)

        store.remove("192.168.0.0/16")

        # Verify in-memory state.
        remaining = [r["destination"] for r in store.get_all()]
        self.assertNotIn("192.168.0.0/16", remaining)
        self.assertIn("10.0.0.0/8", remaining)

        # Verify persisted state.
        reloaded = self._make_store()
        reloaded_dests = [r["destination"] for r in reloaded.get_all()]
        self.assertNotIn("192.168.0.0/16", reloaded_dests)
        self.assertIn("10.0.0.0/8", reloaded_dests)


if __name__ == "__main__":
    unittest.main()
