from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from ci_log_summarizer.parser import summarize_text

ROOT = Path(__file__).resolve().parents[1]


class ParserTests(unittest.TestCase):
    def test_extracts_common_diagnostics_with_context_and_deduplication(self) -> None:
        log = "setup started\ncompile now\nsrc/main.c:12:4: error: expected ';'\nsrc/main.c:12:4: error: expected ';'\n::error file=tests/test_api.py,line=7,col=2::assertion failed\nFAILED tests/test_api.py::test_login - AssertionError: denied\nFAIL: test_cli (tests.CliTests)\n"
        summary = summarize_text(log, context_lines=2)
        self.assertEqual(["compiler-error", "github-error", "pytest-failure", "unittest-fail"], [event.kind for event in summary.events])
        self.assertEqual("src/main.c:12:4", summary.events[0].location)
        self.assertEqual(("setup started", "compile now"), summary.events[0].context)
        self.assertEqual("tests/test_api.py:7:2", summary.events[1].location)
        self.assertEqual(4, len(summary.events))

    def test_limits_and_negative_arguments(self) -> None:
        self.assertEqual((), summarize_text("FAIL: test_one\n", max_events=0).events)
        with self.assertRaises(ValueError):
            summarize_text("", context_lines=-1)
        with self.assertRaises(ValueError):
            summarize_text("", max_events=-1)


class CliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tempdir.name)

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    def run_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "ci_log_summarizer", *args],
            cwd=self.root,
            env=os.environ | {"PYTHONPATH": str(ROOT / "src")},
            text=True,
            capture_output=True,
            check=False,
        )

    def test_json_is_stable_sorted_and_returns_one_for_events(self) -> None:
        zulu = self.root / "zulu.log"
        alpha = self.root / "alpha.log"
        zulu.write_text("FAIL: test_z\n", encoding="utf-8")
        alpha.write_text("::error file=x.py,line=3::bad\n", encoding="utf-8")
        first = self.run_cli("--format", "json", str(zulu), str(alpha))
        second = self.run_cli("--format", "json", str(alpha), str(zulu))
        self.assertEqual(1, first.returncode)
        self.assertEqual(first.stdout, second.stdout)
        document = json.loads(first.stdout)
        self.assertEqual(1, document["schema_version"])
        self.assertEqual(["alpha.log", "zulu.log"], [report["log"] for report in document["logs"]])
        self.assertNotIn(str(self.root), first.stdout)

    def test_clean_and_missing_logs_have_correct_exit_codes(self) -> None:
        clean = self.root / "clean.log"
        clean.write_text("all green\n", encoding="utf-8")
        result = self.run_cli(str(clean))
        self.assertEqual(0, result.returncode)
        self.assertEqual("", result.stdout)
        missing = self.run_cli("--format", "json", "missing.log")
        self.assertEqual(2, missing.returncode)
        self.assertEqual("", missing.stderr)
        self.assertEqual("read-error", json.loads(missing.stdout)["logs"][0]["error"]["code"])


if __name__ == "__main__":
    unittest.main()
