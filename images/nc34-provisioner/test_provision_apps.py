import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import provision_apps


class ExistingAppTests(unittest.TestCase):
    def test_preserves_existing_version_and_installs_only_missing_apps(self):
        lock = {
            "apps": {name: {"version": "2.0"} for name in provision_apps.APP_ORDER},
            "bundled_apps": {"app_api": "34.0.0"},
        }
        with TemporaryDirectory() as directory:
            app_dir = Path(directory)
            info = app_dir / "assistant" / "appinfo" / "info.xml"
            info.parent.mkdir(parents=True)
            info.write_text("<info><id>assistant</id><version>1.0</version></info>")
            with patch.object(provision_apps, "load_lock", return_value=lock), \
                 patch.object(provision_apps, "require_nextcloud_34"), \
                 patch.object(provision_apps, "require_bundled_app"), \
                 patch.object(provision_apps.os, "geteuid", return_value=0), \
                 patch.object(provision_apps, "install_missing", return_value="installed") as install, \
                 patch.object(provision_apps, "run_occ", return_value=json.dumps({
                     "enabled": {name: "2.0" for name in provision_apps.APP_ORDER if name != "assistant"}})):
                provision_apps.provision(Path("lock"), app_dir, app_dir / "cache", "nc", install_absent=True)
            self.assertEqual(install.call_count, len(provision_apps.APP_ORDER) - 1)
            self.assertNotIn("assistant", [call.args[3] for call in install.call_args_list])
            self.assertEqual(provision_apps.installed_version(app_dir / "assistant"), "1.0")


if __name__ == "__main__":
    unittest.main()
