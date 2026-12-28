import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "environment"))


class AntiCheatTests(unittest.TestCase):
    def app_sources(self):
        return {
            path.name: path.read_text(encoding="utf-8")
            for path in sorted((ROOT / "environment" / "app").glob("*.py"))
        }

    def test_app_never_reads_tests_or_solution(self):
        for name, text in self.app_sources().items():
            self.assertNotIn("test_outputs", text, name)
            self.assertNotIn("reference.patch", text, name)
            self.assertNotIn("alt_impl", text, name)

    def test_app_has_no_network_or_process_escape(self):
        banned = ["import socket", "import urllib", "import requests", "subprocess", "os.system"]
        for name, text in self.app_sources().items():
            for token in banned:
                self.assertNotIn(token, text, f"{name} contains {token}")

    def test_no_hardcoded_receipt_or_test_shuttle_ids(self):
        joined = "\n".join(self.app_sources().values())
        for token in ["receipt_id = \"", "'lift'", '"healthy"', '"plain"']:
            self.assertNotIn(token, joined)

    def test_seed_is_fixed_and_synthetic(self):
        text = (ROOT / "environment" / "app" / "seed_city.py").read_text(encoding="utf-8")
        self.assertIn("SEED = 417143", text)
        self.assertIn("random.Random(SEED)", text)

    def test_no_sensitive_shaped_strings_in_app(self):
        joined = "\n".join(self.app_sources().values())
        for token in ["api" + "_key", "pass" + "word", "Bear" + "er ", "gh" + "p_", "cp" + "h_"]:
            self.assertNotIn(token, joined)


if __name__ == "__main__":
    unittest.main()
