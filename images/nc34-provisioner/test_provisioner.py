import json
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import provisioner


class ProvisionerTests(unittest.TestCase):
    def test_locked_inputs(self):
        with patch.object(provisioner, "ROOT", Path(__file__).parent):
            self.assertEqual(provisioner.verify_files()["chart_version"], "1.2.10")

    def test_readiness_precedes_appapi_install(self):
        nc = {"Id": "a" * 64, "State": {"Running": True, "Health": {"Status": "healthy"}}}
        harp = {"State": {"Running": True, "Health": {"Status": "healthy"}}}
        status = {"installed": True, "maintenance": False, "versionstring": "34.0.7"}
        with patch.object(provisioner, "service",
                          side_effect=lambda _, name: nc if name == "nextcloud" else harp):
            with patch.object(provisioner.provision_apps, "run_occ",
                              return_value=json.dumps(status)) as occ:
                provisioner.ready("ix-nextcloud", nc["Id"])
        occ.assert_called_once_with(nc["Id"], "status", "--output=json")

    def test_explicit_provisioning_retries_and_updates_existing_context_agent(self):
        own = {
            "Config": {
                "Labels": {
                    "com.docker.compose.project": "ix-nc-test",
                    "com.docker.compose.service": provisioner.SERVICE}}}
        nc = {
            "Id": "a" * 64,
            "Image": "sha256:" + "b" * 64,
            "Config": {
                "Image": provisioner.BASE},
            "State": {
                "Running": True}}
        with TemporaryDirectory() as directory:
            state = Path(directory) / "receipt.json"
            with ExitStack() as stack:
                stack.enter_context(patch.object(provisioner, "STATE", state))
                stack.enter_context(patch.object(provisioner, "ROOT", Path(__file__).parent))
                stack.enter_context(patch.dict(provisioner.os.environ,
                                               {"HOSTNAME": "self", "OCR_LANGUAGES": ""}))
                stack.enter_context(patch.object(provisioner, "inspect", return_value=own))
                stack.enter_context(patch.object(provisioner, "service", return_value=nc))
                stack.enter_context(patch.object(provisioner, "verify_image"))
                stack.enter_context(patch.object(provisioner, "verify_mounts"))
                stack.enter_context(patch.object(provisioner, "ready"))
                apps = stack.enter_context(patch.object(provisioner.provision_apps, "provision"))
                context = stack.enter_context(patch.object(
                    provisioner.provision_context_agent, "provision", return_value="installed"))
                stack.enter_context(patch.object(
                    provisioner.provision_context_agent, "verify_lock",
                    return_value={"version": "2.13.0.1"}))
                stack.enter_context(patch.object(
                    provisioner.provision_context_agent, "installed_version",
                    side_effect=[("2.13.0", "enabled"), ("2.13.0.1", "enabled")]))
                state.write_text(json.dumps({"schema": 1, "generation": "prior", "state": "failed"}))
                provisioner.main()
                self.assertEqual(json.loads(state.read_text())["state"], "qualified")
                self.assertTrue(apps.call_args.kwargs["install_absent"])
                self.assertEqual(context.call_args.kwargs["expected_current"], "2.13.0")
                self.assertEqual(context.call_args.kwargs["project"], "ix-nc-test")
                provisioner.main()
                self.assertEqual(json.loads(state.read_text())["state"], "qualified")
                self.assertTrue(apps.call_args.kwargs["install_absent"])
                self.assertEqual(context.call_args.kwargs["expected_current"], "2.13.0.1")
                self.assertEqual(context.call_count, 2)


if __name__ == "__main__":
    unittest.main()
