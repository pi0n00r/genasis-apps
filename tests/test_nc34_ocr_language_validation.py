# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=LGPL-3.0-only
# AI-NOTICE:Project=genasis-apps
# AI-NOTICE:Repository=https://github.com/pi0n00r/genasis-apps
"""Validate OCR language input before it reaches the chart's Dockerfile."""

from pathlib import Path
import re
import shutil
import tempfile
import unittest

from catalog_templating.render import render_templates
import yaml


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "ix-dev/genasis-nextcloud34/nextcloud"
PUBLISHED = ROOT / "trains/genasis-nextcloud34/nextcloud/1.2.7"


class NextcloudOCRLanguageValidationTest(unittest.TestCase):
    def test_question_and_renderer_reject_unsafe_codes(self):
        questions = yaml.safe_load((SOURCE / "questions.yaml").read_text())
        nextcloud = next(q for q in questions["questions"] if q["variable"] == "nextcloud")
        build = next(q for q in nextcloud["schema"]["attrs"] if q["variable"] == "build")
        languages = next(q for q in build["schema"]["attrs"] if q["variable"] == "tesseract_languages")
        pattern = languages["schema"]["items"][0]["schema"]["valid_chars"]

        with tempfile.TemporaryDirectory() as temporary:
            chart = Path(temporary) / "chart"
            shutil.copytree(PUBLISHED, chart)
            for file in ("app.yaml", "questions.yaml"):
                shutil.copy2(SOURCE / file, chart / file)
            shutil.copy2(SOURCE / "templates/docker-compose.yaml", chart / "templates/docker-compose.yaml")
            values = yaml.safe_load((chart / "templates/test_values/basic-values.yaml").read_text())
            values.update(yaml.safe_load((chart / "ix_values.yaml").read_text()))

            for code in ("eng", "chi_sim", "chi-sim", "ABC123"):
                with self.subTest(code=code):
                    self.assertIsNotNone(re.fullmatch(pattern, code))
                    values["nextcloud"]["build"]["tesseract_languages"] = [code]
                    rendered = render_templates(str(chart), values)["docker-compose.yaml"]
                    self.assertIn("tesseract-ocr-" + code.replace("_", "-"), rendered)

            for code in ("en", "eng;rm", "eng x", "eng/xx", "toolongxx"):
                with self.subTest(code=code):
                    self.assertIsNone(re.fullmatch(pattern, code))
                    values["nextcloud"]["build"]["tesseract_languages"] = [code]
                    with self.assertRaisesRegex(Exception, "Tesseract language codes"):
                        render_templates(str(chart), values)


if __name__ == "__main__":
    unittest.main()
