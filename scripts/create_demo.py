#!/usr/bin/env python3
"""Create a disposable local coding task; never call an agent or a network."""
import argparse
import json
from pathlib import Path
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    target = args.directory.expanduser().resolve()
    if target.exists():
        parser.error("Destination already exists; choose a new directory.")
    target.mkdir(parents=True)
    (target / "tests").mkdir()
    (target / ".gitignore").write_text("__pycache__/\n")
    (target / "names.py").write_text('def normalize_name(text: str) -> str:\n    """Trim and collapse whitespace in a display name."""\n    return text.strip()\n')
    (target / "tests/test_names.py").write_text('import unittest\nfrom names import normalize_name\n\nclass NamesTest(unittest.TestCase):\n    def test_edges(self):\n        self.assertEqual(normalize_name("  Alice  "), "Alice")\n\n    def test_internal_whitespace(self):\n        self.assertEqual(normalize_name("Alice  \\t Smith"), "Alice Smith")\n\n    def test_empty(self):\n        self.assertEqual(normalize_name(" \\t\\n"), "")\n')
    for argv in (["git", "init", "-b", "main"],
                 ["git", "config", "user.name", "Factory demo fixture"],
                 ["git", "config", "user.email", "demo@example.invalid"],
                 ["git", "add", "."], ["git", "commit", "-m", "demo: seed whitespace regression"]):
        subprocess.run(argv, cwd=target, check=True, capture_output=True, text=True)
    print(json.dumps({"repository": str(target), "expected_baseline": "one failing regression test",
                      "task": "examples/tasks/normalize-whitespace.json",
                      "note": "Disposable demo identity configured locally; no provider or remote invoked."}, indent=2))


if __name__ == "__main__":
    main()
