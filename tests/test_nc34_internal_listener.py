# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=LGPL-3.0-only
# AI-NOTICE:Project=genasis-apps
# AI-NOTICE:Repository=https://github.com/pi0n00r/genasis-apps
"""Render the Nextcloud Nginx macro for every internal-client combination."""

import copy
import itertools
from pathlib import Path
import shutil
import tempfile
import unittest

from jinja2 import Environment, FileSystemLoader
from catalog_templating.render import render_templates
import yaml


APP = Path(__file__).resolve().parents[1] / "ix-dev/genasis-nextcloud34/nextcloud"
TEMPLATES = APP / "templates"


class InternalListenerTest(unittest.TestCase):
    def test_listener_tracks_harp_or_notify_push_without_changing_external_tls(self):
        base = yaml.safe_load((TEMPLATES / "test_values/basic-values.yaml").read_text())
        base.update(yaml.safe_load((APP / "ix_values.yaml").read_text()))
        env = Environment(loader=FileSystemLoader(TEMPLATES), extensions=["jinja2.ext.do"])
        macro = env.get_template("macros/nginx.conf").module.nginx_conf

        for harp, push, tls in itertools.product((False, True), repeat=3):
            with self.subTest(harp=harp, push=push, tls=tls):
                values = copy.deepcopy(base)
                values["nextcloud"]["harp"]["enabled"] = harp
                values["nextcloud"]["notify_push"]["enabled"] = push
                values["network"]["certificate_id"] = "test-certificate" if tls else None
                rendered = macro(values)
                self.assertEqual("listen 8779;" in rendered, harp or push)
                self.assertEqual("listen [::]:8779;" in rendered, harp or push)
                self.assertIn("listen 8080 ssl;" if tls else "listen 8080;", rendered)
                self.assertIn("listen [::]:8080 ssl;" if tls else "listen [::]:8080;", rendered)
                self.assertEqual("ssl_certificate " in rendered, tls)


    def test_full_chart_render_keeps_listener_internal_for_all_feature_combinations(self):
        published = APP.parents[2] / "trains/genasis-nextcloud34/nextcloud/1.2.6"
        self.assertEqual(
            (APP / "templates/docker-compose.yaml").read_bytes(),
            (published / "templates/docker-compose.yaml").read_bytes(),
        )
        with tempfile.TemporaryDirectory() as root:
            package = Path(root) / "chart"
            shutil.copytree(published, package)
            shutil.copy2(TEMPLATES / "macros/nginx.conf", package / "templates/macros/nginx.conf")
            for harp, push, tls in itertools.product((False, True), repeat=3):
                with self.subTest(harp=harp, push=push, tls=tls):
                    fixture = "https-values.yaml" if tls else "basic-values.yaml"
                    values = yaml.safe_load((package / "templates/test_values" / fixture).read_text())
                    values.update(yaml.safe_load((package / "ix_values.yaml").read_text()))
                    values["nextcloud"]["harp"]["enabled"] = harp
                    values["nextcloud"]["notify_push"]["enabled"] = push
                    rendered = render_templates(str(package), values)
                    compose = yaml.safe_load(rendered["docker-compose.yaml"])
                    nginx = compose["configs"]["nginx.conf"]["content"]
                    self.assertEqual("listen 8779;" in nginx, harp or push)
                    self.assertEqual("listen [::]:8779;" in nginx, harp or push)
                    self.assertEqual("harp" in compose["services"], harp)
                    self.assertEqual("notify-push" in compose["services"], push)
                    self.assertEqual("listen 8080 ssl;" in nginx, tls)
                    self.assertEqual("ssl_certificate " in nginx, tls)
                    self.assertEqual(
                        compose["services"]["nginx"].get("ports"),
                        [{"mode": "ingress", "protocol": "tcp", "published": 8080, "target": 8080}],
                    )


if __name__ == "__main__":
    unittest.main()
