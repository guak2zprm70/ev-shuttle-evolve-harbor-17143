import ast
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

    def test_app_never_reads_hidden_surfaces(self):
        for name, text in self.app_sources().items():
            for token in ("tests/", "solution/", "audit/", "checkpoints/",
                          "reference.patch", "alt_impl", "test_outputs"):
                self.assertNotIn(token, text, f"{name} references {token}")

    def test_app_imports_stay_inside_allowlist(self):
        banned = {"subprocess", "socket", "requests", "ctypes", "importlib"}
        allowed = sys.stdlib_module_names - banned | {"pg8000", "redis", "app"}
        for name, text in self.app_sources().items():
            tree = ast.parse(text, filename=name)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".")[0]
                        self.assertIn(top, allowed, f"{name} imports {alias.name}")
                elif isinstance(node, ast.ImportFrom):
                    if node.level:
                        continue
                    top = (node.module or "").split(".")[0]
                    self.assertIn(top, allowed, f"{name} imports {node.module}")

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
        for token in ["api" + "_key", "Bear" + "er ", "gh" + "p_", "cp" + "h_"]:
            self.assertNotIn(token, joined)

    def test_starter_source_volume_and_module_count(self):
        sources = self.app_sources()
        total = sum(len(text.encode("utf-8")) for text in sources.values())
        self.assertGreaterEqual(len(sources), 14)
        self.assertGreaterEqual(total, 55000)

    def test_main_entry_reaches_every_module(self):
        sources = self.app_sources()
        modules = {name[:-3] for name in sources if name != "__init__.py"}
        edges = {}
        for name, text in sources.items():
            tree = ast.parse(text, filename=name)
            targets = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.level == 1 and node.module:
                    targets.add(node.module.split(".")[0])
            edges[name[:-3]] = targets & modules
        reached = set()
        stack = ["main"]
        while stack:
            current = stack.pop()
            if current in reached:
                continue
            reached.add(current)
            stack.extend(edges.get(current, set()))
        self.assertEqual(modules - reached, set())

    def test_starter_comments_carry_no_solution_hints(self):
        joined = "\n".join(self.app_sources().values()).lower()
        hints = [
            "base" + "line behavior note",
            "hard" + "ening work",
            "intent" + "ional bug",
            "to" + "do: fix",
            "to" + "do round",
            "not implemented yet",
            "gate is open",
            "legacy float path",
        ]
        for hint in hints:
            self.assertNotIn(hint, joined)

    def test_starter_punctuation_is_plain_ascii(self):
        joined = "\n".join(self.app_sources().values())
        for mark in ["\u2014", "\u2013", "\u2022", "\u2192"]:
            self.assertNotIn(mark, joined)


if __name__ == "__main__":
    unittest.main()
