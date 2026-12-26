# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=LGPL-3.0-only
# AI-NOTICE:Project=genasis-apps
# AI-NOTICE:Repository=https://github.com/pi0n00r/genasis-apps
"""Keep the geNASis NC34 package distinct from the stock stable Nextcloud chart."""

from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]
NEW = ROOT / "ix-dev/stable/genasis-nextcloud34"
OLD = ROOT / "trains/genasis-nextcloud34/nextcloud/1.2.7"
STOCK = ROOT / "ix-dev/stable/nextcloud"


class StableIdentityTest(unittest.TestCase):
    def test_distinct_stable_package_and_legacy_chart(self):
        new = yaml.safe_load((NEW / "app.yaml").read_text())
        old = yaml.safe_load((OLD / "app.yaml").read_text())
        stock = yaml.safe_load((STOCK / "app.yaml").read_text())
        self.assertEqual((new["train"], new["name"], new["version"]),
                         ("stable", "genasis-nextcloud34", "1.2.8"))
        self.assertEqual((old["train"], old["name"], old["version"]),
                         ("genasis-nextcloud34", "nextcloud", "1.2.7"))
        self.assertEqual((stock["train"], stock["name"]), ("stable", "nextcloud"))
        self.assertIn(
            "https://github.com/pi0n00r/genasis-apps/tree/master/ix-dev/stable/genasis-nextcloud34",
            new["sources"],
        )


if __name__ == "__main__":
    unittest.main()
