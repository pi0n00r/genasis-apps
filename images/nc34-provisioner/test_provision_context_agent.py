import json
from pathlib import Path
import unittest
from unittest.mock import patch

import provision_context_agent as context


class ContextAgentRetryTests(unittest.TestCase):
    def test_newer_version_is_preserved(self):
        with patch.object(context, "verify_lock", return_value={"version": "2.13.0.1"}), \
             patch.object(context, "occ", side_effect=lambda _container, *args:
                          json.dumps({"installed": True, "maintenance": False, "versionstring": "34.0.8"})
                          if args[0] == "status" else ""), \
             patch.object(context, "installed_version", return_value=("2.14.0", "enabled")), \
             patch.object(context, "verify_runtime_health") as health, \
             patch.object(context, "command") as command:
            result = context.provision("nc", Path("lock"), Path("xml"), expected_current="2.14.0")
        self.assertEqual(result, "preserved-newer")
        health.assert_called_once()
        command.assert_not_called()

    def test_disabled_current_version_recovers_after_health_check(self):
        states = iter([("2.13.0.1", "disabled"), ("2.13.0.1", "enabled")])
        calls = []

        def occ(_container, *args):
            calls.append(args)
            if args[0] == "status":
                return json.dumps({"installed": True, "maintenance": False, "versionstring": "34.0.7"})
            return ""
        with patch.object(context, "verify_lock", return_value={"version": "2.13.0.1"}), \
             patch.object(context, "occ", side_effect=occ), \
             patch.object(context, "installed_version", side_effect=lambda _container: next(states)), \
             patch.object(context, "verify_runtime_image") as image, \
             patch.object(context, "verify_runtime_health") as health:
            result = context.provision("nc", Path("lock"), Path("xml"), project="ix-nc-test")
        self.assertEqual(result, "recovered-current")
        image.assert_called_once()
        health.assert_called_once()
        self.assertIn(("app_api:app:enable", "context_agent"), calls)

    def test_disabled_older_version_updates_and_enables(self):
        states = iter([
            ("2.13.0", "disabled"),
            ("2.13.0.1", "disabled"),
            ("2.13.0.1", "enabled"),
        ])
        calls = []

        def occ(_container, *args):
            calls.append(args)
            if args[0] == "status":
                return json.dumps({"installed": True, "maintenance": False, "versionstring": "34.0.7"})
            return ""

        def command(*args):
            if args[:4] == ("docker", "exec", "-i", "nc") and "sha256sum" in args:
                return "abc  /tmp/genasis-context-agent-info.xml"
            return ""
        with patch.object(context, "verify_lock",
                          return_value={"version": "2.13.0.1", "info_xml_sha256": "abc"}), \
             patch.object(context, "occ", side_effect=occ), \
             patch.object(context, "installed_version", side_effect=lambda _container: next(states)), \
             patch.object(context, "command", side_effect=command), \
             patch.object(context, "verify_runtime_image") as image, \
             patch.object(context, "verify_runtime_health") as health:
            result = context.provision("nc", Path("lock"), Path("xml"),
                                       expected_current="2.13.0")
        self.assertEqual(result, "updated")
        image.assert_called_once()
        health.assert_called_once()
        self.assertIn(("app_api:app:update", "context_agent", "--info-xml",
                       context.CONTAINER_PATH, "--wait-finish"), calls)
        self.assertIn(("app_api:app:enable", "context_agent"), calls)

    def test_disabled_current_version_stopped_on_current_network_restarts(self):
        network = "ix-internal-nc-test-nc-harp-net"
        started = False
        calls = []
        versions = iter([("2.13.0.1", "disabled"), ("2.13.0.1", "enabled")])

        def command(*args):
            nonlocal started
            calls.append(args)
            if args[:3] == ("docker", "inspect", "--format"):
                if args[3] == "{{.State.Running}} {{.Image}}":
                    return ("true" if started else "false") + " sha256:abc"
                if args[3] == "{{json .NetworkSettings.Networks}}":
                    return json.dumps({network: {"NetworkID": "current"}})
                if args[3] == "{{.State.Running}}":
                    return "true"
                if args[3] == "{{.State.Health.Status}}":
                    return "healthy"
            if args[:3] == ("docker", "ps", "-a"):
                return "harp-id"
            if args[:3] == ("docker", "network", "inspect"):
                return "current"
            if args[:3] == ("docker", "start", "nc_app_context_agent"):
                started = True
                return ""
            raise AssertionError(args)

        def occ(_container, *args):
            if args[0] == "status":
                return json.dumps({"installed": True, "maintenance": False, "versionstring": "34.0.7"})
            return ""

        with patch.object(context, "verify_lock", return_value={"version": "2.13.0.1", "image": "test"}), \
             patch.object(context, "occ", side_effect=occ), \
             patch.object(context, "installed_version", side_effect=lambda _container: next(versions)), \
             patch.object(context, "command", side_effect=command), \
             patch.object(context, "verify_image_digest"), \
             patch.object(context, "verify_runtime_health"):
            result = context.provision("nc", Path("lock"), Path("xml"), project="ix-nc-test")
        self.assertEqual(result, "recovered-current")
        self.assertTrue(started)
        self.assertNotIn(("docker", "network", "connect", network, "nc_app_context_agent"), calls)

    def test_disabled_current_version_with_missing_container_reregisters(self):
        versions = iter([("2.13.0.1", "disabled"), None,
                         ("2.13.0.1", "enabled"), ("2.13.0.1", "enabled")])
        calls = []

        def occ(_container, *args):
            calls.append(args)
            if args[0] == "status":
                return json.dumps({"installed": True, "maintenance": False, "versionstring": "34.0.7"})
            return ""

        def command(*args):
            if "sha256sum" in args:
                return "abc  /tmp/genasis-context-agent-info.xml"
            return ""
        with patch.object(context, "verify_lock", return_value={"version": "2.13.0.1", "info_xml_sha256": "abc"}), \
             patch.object(context, "occ", side_effect=occ), \
             patch.object(context, "installed_version", side_effect=lambda _container: next(versions)), \
             patch.object(context, "command", side_effect=command), \
             patch.object(context, "verify_runtime_image",
                          side_effect=[RuntimeError("docker inspect: No such container"), None]), \
             patch.object(context, "verify_runtime_health"):
            result = context.provision("nc", Path("lock"), Path("xml"), project="ix-nextcloud")
        self.assertEqual(result, "recovered-current")
        self.assertIn(("app_api:app:unregister", "context_agent", "--force"), calls)
        register = ("app_api:app:register", "context_agent", "--info-xml", context.CONTAINER_PATH, "--wait-finish")
        self.assertIn(register, calls)

    def test_starting_health_waits_until_healthy(self):
        states = iter(["true starting", "true healthy"])
        with patch.object(context, "command", side_effect=lambda *args: next(states)), \
             patch.object(context.time, "sleep") as sleep:
            context.verify_runtime_health()
        sleep.assert_called_once_with(2)

    def test_unhealthy_health_fails(self):
        with patch.object(context, "command", return_value="true unhealthy"), \
             patch.object(context.time, "sleep") as sleep:
            with self.assertRaisesRegex(RuntimeError, "not running and healthy"):
                context.verify_runtime_health()
        sleep.assert_not_called()

    def test_named_instance_stale_network_repair(self):
        name = "ix-internal-nc-test-nc-harp-net"
        started = False

        def command(*args):
            nonlocal started
            if args[:3] == ("docker", "inspect", "--format"):
                if args[3] == "{{.State.Running}} {{.Image}}":
                    return "false sha256:abc"
                if args[3] == "{{json .NetworkSettings.Networks}}":
                    if args[4] == "nc_app_context_agent":
                        network_id = "new" if started else "old"
                        return json.dumps({name: {"NetworkID": network_id}})
                    return json.dumps({name: {"NetworkID": "new"}})
                if args[3] == "{{.State.Running}}":
                    return "true"
                if args[3] == "{{.State.Health.Status}}":
                    return "healthy"
            if args[:3] == ("docker", "ps", "-a"):
                return "harp-id"
            if args[:3] == ("docker", "network", "inspect"):
                return "new"
            if args[:3] == ("docker", "network", "connect"):
                return ""
            if args[:3] == ("docker", "start", "nc_app_context_agent"):
                started = True
                return ""
            raise AssertionError(args)
        with patch.object(context, "command", side_effect=command), \
             patch.object(context, "verify_image_digest"), \
             patch.object(context, "verify_runtime_image"):
            context.repair_stale_network({"image": "test"}, "ix-nc-test")
        self.assertTrue(started)


if __name__ == "__main__":
    unittest.main()
