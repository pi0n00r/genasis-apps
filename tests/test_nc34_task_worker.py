# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=LGPL-3.0-only
# AI-NOTICE:Project=genasis-apps
# AI-NOTICE:Repository=https://github.com/pi0n00r/genasis-apps
"""The optional Task Processing worker preserves explicit replica capacity."""

from pathlib import Path
import shutil
import tempfile
import unittest

from catalog_templating.render import render_templates
import yaml


APP = Path(__file__).resolve().parents[1] / "ix-dev/stable/genasis-nextcloud34"


def render_worker(enabled, replicas=1, ocr=False, additional=None):
    values = yaml.safe_load((APP / "templates/test_values/basic-values.yaml").read_text())
    values.update(yaml.safe_load((APP / "ix_values.yaml").read_text()))
    values["nextcloud"]["task_worker"].update(enabled=enabled, replicas=replicas, cpus=1, memory=2048)
    values["nextcloud"]["build"]["tesseract_languages"] = ["eng"] if ocr else []
    values["storage"]["additional_storage"] = additional or []
    with tempfile.TemporaryDirectory() as root:
        chart = Path(root) / "chart"
        shutil.copytree(APP, chart)
        shutil.copytree(APP.parents[2] / "library/2.3.25",
                        chart / "templates/library/base_v2_3_25", dirs_exist_ok=True)
        return yaml.safe_load(render_templates(str(chart), values)["docker-compose.yaml"])["services"]


class TaskWorkerTest(unittest.TestCase):
    def test_disabled_by_default(self):
        self.assertNotIn("task-worker", render_worker(False))

    def test_four_replicas_and_limits_preserve_live_capacity(self):
        services = render_worker(True, replicas=4)
        worker = services["task-worker"]
        self.assertEqual(worker["deploy"], {
            "replicas": 4,
            "resources": {"limits": {"cpus": "1", "memory": "2048M"}},
        })
        self.assertEqual(worker["entrypoint"], [
            "/bin/sh", "-c",
            "set -e; while true; do php /var/www/html/occ taskprocessing:worker -v -t 60; done",
        ])
        self.assertEqual(worker["restart"], "unless-stopped")
        self.assertEqual(worker["depends_on"], {"nextcloud": {"condition": "service_healthy"}})
        self.assertEqual(worker["security_opt"], ["no-new-privileges=true"])
        self.assertEqual(worker["cap_drop"], ["ALL"])
        self.assertNotIn("healthcheck", worker)
        self.assertNotIn("ports", worker)
        self.assertEqual(worker["image"], services["nextcloud"]["image"])
        self.assertEqual(worker["user"], services["nextcloud"]["user"])
        self.assertEqual(worker["volumes"], services["nextcloud"]["volumes"][-2:])

    def test_worker_inherits_read_only_session_mount(self):
        entry = {
            "type": "host_path", "mount_path": "/usr/local/etc/php/conf.d/zz-99-session.ini",
            "read_only": True,
            "host_path_config": {"path": "/mnt/saffron/users/zz-99-session.ini", "create_host_path": False},
        }
        services = render_worker(True, additional=[entry])
        worker = services["task-worker"]
        target = entry["mount_path"]
        worker_mount = next(v for v in worker["volumes"] if v["target"] == target)
        nextcloud_mount = next(v for v in services["nextcloud"]["volumes"] if v["target"] == target)
        self.assertEqual(worker_mount, nextcloud_mount)
        self.assertTrue(worker_mount["read_only"])
        self.assertFalse(worker_mount["bind"]["create_host_path"])

    def test_worker_uses_same_ocr_derived_image(self):
        services = render_worker(True, ocr=True)
        self.assertEqual(services["task-worker"]["image"], services["nextcloud"]["image"])
        self.assertEqual(services["task-worker"]["build"], services["nextcloud"]["build"])

    def test_rejects_replica_count_outside_reviewed_range(self):
        for count in (0, 9):
            with self.subTest(count=count):
                with self.assertRaises(Exception):
                    render_worker(True, replicas=count)


if __name__ == "__main__":
    unittest.main()
