import json
import yaml
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import provision_apps


class ExistingAppTests(unittest.TestCase):
    managed = ("assistant", "calendar", "calendar_dashboard", "deck", "notify_push", "bridgette", "seventh_app")

    def test_package_lock_accepts_new_managed_app_without_code_list(self):
        source = Path(__file__).parent / "app-packages.lock.yaml"
        lock = yaml.safe_load(source.read_text())
        lock["apps"]["seventh_app"] = {
            **lock["apps"]["calendar"],
        }
        with TemporaryDirectory() as directory:
            path = Path(directory) / "lock.yaml"
            path.write_text(yaml.safe_dump(lock))
            loaded = provision_apps.load_lock(path)
        self.assertIn("seventh_app", loaded["apps"])

    def test_preserves_existing_version_and_installs_only_missing_apps(self):
        lock = {
            "apps": {name: {"version": "2.0", "provision": True} for name in self.managed},
            "bundled_apps": {"app_api": "34.0.0"},
        }
        lock["apps"]["seventh_app"].pop("provision")
        with TemporaryDirectory() as directory:
            app_dir = Path(directory)
            info = app_dir / "assistant" / "appinfo" / "info.xml"
            info.parent.mkdir(parents=True)
            info.write_text("<info><id>assistant</id><version>1.0</version></info>")
            enabled = {name: "2.0" for name in self.managed if name != "assistant"}
            enabled["unrelated_installed_app"] = "9.1"

            def occ(_container, *arguments):
                if arguments[0] == "app:enable":
                    enabled[arguments[1]] = "1.0"
                    return ""
                disabled = {} if "assistant" in enabled else {"assistant": "1.0"}
                return json.dumps({"enabled": enabled, "disabled": disabled})
            with patch.object(provision_apps, "load_lock", return_value=lock), \
                 patch.object(provision_apps, "require_nextcloud_34"), \
                 patch.object(provision_apps, "require_bundled_app"), \
                 patch.object(provision_apps.os, "geteuid", return_value=0), \
                 patch.object(provision_apps, "install_missing", return_value="installed") as install, \
                 patch.object(provision_apps, "run_occ", side_effect=occ) as occ_call:
                provision_apps.provision(Path("lock"), app_dir, app_dir / "cache", "nc", install_absent=True)
            self.assertEqual(install.call_count, len(self.managed) - 1)
            self.assertIn(("nc", "app:enable", "assistant"),
                          [call.args for call in occ_call.call_args_list])
            self.assertEqual(enabled["assistant"], "1.0")
            self.assertEqual(enabled["unrelated_installed_app"], "9.1")
            self.assertIn("seventh_app", [call.args[3] for call in install.call_args_list])
            self.assertNotIn("assistant", [call.args[3] for call in install.call_args_list])
            self.assertEqual(provision_apps.installed_version(app_dir / "assistant"), "1.0")


if __name__ == "__main__":
    unittest.main()
