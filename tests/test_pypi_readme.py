"""The PyPI long description must not contain relative URLs."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import pypi_readme  # noqa: E402


class PypiReadmeTests(unittest.TestCase):
    def test_relative_doc_link_becomes_blob_url(self):
        out = pypi_readme.absolutize("see [docs](docs/AUTH_SETUP.md) for details")
        self.assertIn(f"({pypi_readme.BLOB_BASE}docs/AUTH_SETUP.md)", out)

    def test_relative_image_becomes_raw_url(self):
        out = pypi_readme.absolutize("![shot](docs/images/doctor.png)")
        self.assertIn(f"({pypi_readme.RAW_BASE}docs/images/doctor.png)", out)

    def test_absolute_anchor_and_mailto_are_untouched(self):
        text = "[a](https://example.com/x) [b](#quick-start) [c](mailto:x@example.com)"
        self.assertEqual(pypi_readme.absolutize(text), text)

    def test_committed_readme_is_left_alone(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("](docs/", readme, "README should keep relative links for GitHub")
        out = pypi_readme.absolutize(readme)
        relative = [
            target
            for target in __import__("re").findall(r"\]\(([^)\s]+)\)", out)
            if not target.startswith(("http://", "https://", "mailto:", "#"))
        ]
        self.assertEqual(relative, [])
        self.assertNotIn("](docs/", out)


if __name__ == "__main__":
    unittest.main()
