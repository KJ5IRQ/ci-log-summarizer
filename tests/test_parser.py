from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from importlib.metadata import version as distribution_version
from pathlib import Path
from unittest.mock import patch

from ci_log_summarizer import __version__, summarize_lines as public_summarize_lines
from ci_log_summarizer.cli import build_parser, main
from ci_log_summarizer.parser import LogReadError, summarize_file, summarize_lines, summarize_text
from ci_log_summarizer.profile import ProfileError, load_profile

ROOT = Path(__file__).resolve().parents[1]


class ParserTests(unittest.TestCase):
    def assert_safe_event_values(self, summary: object) -> None:
        for event in summary.events:  # type: ignore[attr-defined]
            values = (event.message, event.location or "", *event.context)
            for value in values:
                self.assertFalse(
                    any(
                        ord(character) < 32 and character != "\t" or 127 <= ord(character) <= 159
                        for character in value
                    ),
                    repr(value),
                )

    def test_extracts_common_diagnostics_with_context_and_deduplication(self) -> None:
        log = "setup started\ncompile now\nsrc/main.c:12:4: error: expected ';'\nsrc/main.c:12:4: error: expected ';'\n::error file=tests/test_api.py,line=7,col=2::assertion failed\nFAILED tests/test_api.py::test_login - AssertionError: denied\nFAIL: test_cli (tests.CliTests)\n"
        summary = summarize_text(log, context_lines=2)
        self.assertEqual(["compiler-error", "github-error", "pytest-failure", "unittest-fail"], [event.kind for event in summary.events])
        self.assertEqual("src/main.c:12:4", summary.events[0].location)
        self.assertEqual(("setup started", "compile now"), summary.events[0].context)
        self.assertEqual("tests/test_api.py:7:2", summary.events[1].location)
        self.assertEqual(4, len(summary.events))

    def test_extracts_pytest_error_summaries_without_matching_generic_errors(self) -> None:
        summary = summarize_text(
            "setup\n"
            "\x1b[31mERROR tests/test_collect.py\x1b[0m\n"
            "ERROR tests/test_collect.py\n"
            "ERROR tests/test_fixture.py::db - fixture setup failed\n"
            "ERROR build.log\n"
            "ERROR not-a-test.pyc\n",
            context_lines=1,
        )
        self.assertEqual(2, len(summary.events))
        collection, fixture = summary.events
        self.assertEqual("pytest-error", collection.kind)
        self.assertEqual("pytest collection error", collection.message)
        self.assertEqual("tests/test_collect.py", collection.location)
        self.assertEqual(("setup",), collection.context)
        self.assertEqual("fixture setup failed", fixture.message)
        self.assertEqual("tests/test_fixture.py::db", fixture.location)
        self.assert_safe_event_values(summary)

    def test_github_annotation_decodes_values_once_and_sanitizes_decoded_controls(self) -> None:
        summary = summarize_text(
            "::error file=src%2Cgenerated%25.c,line=14,col=3::bad%0Amessage%1b]52;c;clipboard-secret%07%20literal%250A\n"
        )
        self.assertEqual(1, len(summary.events))
        event = summary.events[0]
        self.assertEqual("github-error", event.kind)
        self.assertEqual("src,generated%.c:14:3", event.location)
        self.assertEqual("badmessage literal%0A", event.message)
        self.assert_safe_event_values(summary)

    def test_extracts_azure_annotations_with_context_deduplication_and_empty_fallback(self) -> None:
        summary = summarize_text(
            "setup\n"
            "\x1b[31m##[error] deployment failed\x1b[0m\n"
            "##[error] deployment failed\n"
            "##[error]\n",
            context_lines=1,
        )
        self.assertEqual(2, len(summary.events))
        failure, empty = summary.events
        self.assertEqual("azure-error", failure.kind)
        self.assertEqual("deployment failed", failure.message)
        self.assertEqual(2, failure.source_line)
        self.assertEqual(("setup",), failure.context)
        self.assertEqual("Azure Pipelines error", empty.message)
        self.assertEqual(4, empty.source_line)
        self.assert_safe_event_values(summary)

    def test_extracts_structured_azure_errors_with_locations_and_filters_other_types(self) -> None:
        summary = summarize_text(
            "setup\n"
            "\x1b[31m##vso[task.logissue type=error;sourcepath=src/main.py;linenumber=12;columnnumber=4;] deployment failed\x1b[0m\n"
            "##vso[task.logissue type=error;sourcepath=src/main.py;linenumber=12;columnnumber=4;] deployment failed\n"
            "##vso[task.logissue type=warning;sourcepath=src/main.py;linenumber=99;] ignored\n"
            "##vso[task.logissue type=error;sourcepath=src/only.py;]\n",
            context_lines=1,
        )
        self.assertEqual(2, len(summary.events))
        failure, empty = summary.events
        self.assertEqual("azure-error", failure.kind)
        self.assertEqual("deployment failed", failure.message)
        self.assertEqual("src/main.py:12:4", failure.location)
        self.assertEqual(2, failure.source_line)
        self.assertEqual(("setup",), failure.context)
        self.assertEqual("Azure DevOps error", empty.message)
        self.assertEqual("src/only.py", empty.location)
        self.assertEqual(5, empty.source_line)
        self.assert_safe_event_values(summary)

    def test_extracts_teamcity_build_problems_with_strict_escape_handling(self) -> None:
        summary = summarize_text(
            "setup\n"
            "\x1b[31m##teamcity[buildProblem description='can|[t deploy || worker|]']\x1b[0m\n"
            "##teamcity[buildProblem description='can|[t deploy || worker|]']\n"
            "##teamcity[buildProblem description='bad|nmessage']\n"
            "##teamcity[buildProblem details='missing description']\n"
            "##teamcity[buildProblem description='unterminated]\n",
            context_lines=1,
        )
        self.assertEqual(2, len(summary.events))
        deployment, encoded_control = summary.events
        self.assertEqual("teamcity-build-problem", deployment.kind)
        self.assertEqual("can[t deploy | worker]", deployment.message)
        self.assertEqual(2, deployment.source_line)
        self.assertEqual(("setup",), deployment.context)
        self.assertEqual("badmessage", encoded_control.message)
        self.assertEqual(4, encoded_control.source_line)
        self.assert_safe_event_values(summary)

    def test_extracts_msvc_compiler_errors_with_and_without_columns(self) -> None:
        summary = summarize_text(
            "build started\n"
            "\x1b[31msrc\\main.cpp(12,4): error C2143: syntax error: missing ';' before '}'\x1b[0m\n"
            "main.c(8): fatal error C1083: Cannot open include file: 'missing.h'\n",
            context_lines=1,
        )
        self.assertEqual(["compiler-error", "compiler-error"], [event.kind for event in summary.events])
        self.assertEqual("src\\main.cpp:12:4", summary.events[0].location)
        self.assertEqual("syntax error: missing ';' before '}'", summary.events[0].message)
        self.assertEqual(("build started",), summary.events[0].context)
        self.assertEqual("main.c:8", summary.events[1].location)
        self.assertEqual("Cannot open include file: 'missing.h'", summary.events[1].message)
        self.assert_safe_event_values(summary)

    def test_extracts_go_compiler_errors_without_matching_other_colon_lines(self) -> None:
        summary = summarize_text(
            "# example.com/project/pkg\n"
            "\x1b[31mpkg/main.go:12:4: undefined: missingName\x1b[0m\n"
            "C:\\work\\tool.go:7:2: cannot use value (variable of type int) as string value\n"
            "notes.txt:1:2: ordinary log text\n",
            context_lines=1,
        )
        self.assertEqual(["compiler-error", "compiler-error"], [event.kind for event in summary.events])
        self.assertEqual("pkg/main.go:12:4", summary.events[0].location)
        self.assertEqual("undefined: missingName", summary.events[0].message)
        self.assertEqual(("# example.com/project/pkg",), summary.events[0].context)
        self.assertEqual("C:\\work\\tool.go:7:2", summary.events[1].location)
        self.assertIn("cannot use value", summary.events[1].message)
        self.assert_safe_event_values(summary)

    def test_extracts_two_line_rust_errors_with_bounded_pending_state(self) -> None:
        summary = summarize_text(
            "compiling crate\n"
            "\x1b[31merror[E0425]: cannot find value `missing` in this scope\x1b[0m\n"
            "\x1b[36m --> src/main.rs:2:5\x1b[0m\n"
            "error: plain failure\n"
            " --> src/lib.rs:8:1\n"
            "error[E0308]: stale header\n"
            "this is not a location\n"
            "error[E0425]: cannot find value `missing` in this scope\n"
            " --> src/main.rs:2:5\n",
            context_lines=1,
        )
        self.assertEqual(2, len(summary.events))
        coded, uncoded = summary.events
        self.assertEqual("compiler-error", coded.kind)
        self.assertEqual("E0425: cannot find value `missing` in this scope", coded.message)
        self.assertEqual("src/main.rs:2:5", coded.location)
        self.assertEqual(2, coded.source_line)
        self.assertEqual(("compiling crate",), coded.context)
        self.assertEqual("plain failure", uncoded.message)
        self.assertEqual("src/lib.rs:8:1", uncoded.location)
        self.assertEqual(4, uncoded.source_line)
        self.assert_safe_event_values(summary)

    def test_limits_and_negative_arguments(self) -> None:
        self.assertEqual((), summarize_text("FAIL: test_one\n", max_events=0).events)
        with self.assertRaises(ValueError):
            summarize_text("", context_lines=-1)
        with self.assertRaises(ValueError):
            summarize_text("", max_events=-1)

    def test_summarize_lines_is_incremental_and_keeps_bounded_context(self) -> None:
        def lines() -> object:
            yield "discarded first\n"
            yield "discarded second\n"
            yield "retained first\n"
            yield "retained second\n"
            yield "FAIL: test_stream (tests.StreamTests)\n"
            raise AssertionError("parser consumed input after reaching max_events")

        summary = summarize_lines(lines(), context_lines=2, max_events=1)
        self.assertEqual(1, len(summary.events))
        self.assertEqual(5, summary.events[0].source_line)
        self.assertEqual(("retained first", "retained second"), summary.events[0].context)

    def test_package_root_exports_streaming_api(self) -> None:
        summary = public_summarize_lines(line for line in ("setup\n", "FAIL: test_public_api\n"))
        self.assertEqual(1, len(summary.events))
        self.assertEqual("unittest-fail", summary.events[0].kind)
        self.assertEqual(2, summary.events[0].source_line)

    def test_distribution_metadata_matches_package_version(self) -> None:
        self.assertEqual(__version__, distribution_version("ci-log-summarizer"))

    def test_invalid_utf8_during_streamed_file_read_is_a_log_read_error(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / "invalid.log"
            log.write_bytes(b"setup\nFAIL: test_invalid\n\xff")
            with self.assertRaisesRegex(LogReadError, r"cannot read invalid\.log"):
                summarize_file(log)
            with self.assertRaisesRegex(LogReadError, r"cannot read invalid\.log"):
                summarize_file(log, max_events=0)
            valid = Path(directory) / "valid.log"
            valid.write_text("FAIL: test_suppressed\n", encoding="utf-8")
            self.assertEqual((), summarize_file(valid, max_events=0).events)

    def test_checked_in_profile_extracts_custom_diagnostic(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            profile_file = Path(directory) / "profile.json"
            profile_file.write_text(json.dumps({"diagnostics": [{"kind": "lint-error", "pattern": "^LINT (?P<location>[^:]+): (?P<message>.+)$"}]}), encoding="utf-8")
            summary = summarize_text("LINT docs/guide.md: heading is malformed\n", profile=load_profile(profile_file))
        self.assertEqual("lint-error", summary.events[0].kind)
        self.assertEqual("docs/guide.md", summary.events[0].location)
        self.assertEqual("heading is malformed", summary.events[0].message)

    def test_profile_validation_is_strict(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "profile.json"
            path.write_text(json.dumps({"diagnostics": [{"kind": "x", "pattern": "^oops$"}]}), encoding="utf-8")
            with self.assertRaisesRegex(ProfileError, "named message group"):
                load_profile(path)
            path.write_text(json.dumps({"diagnostics": [{"kind": "x", "pattern": "oops (?P<message>.+)"}]}), encoding="utf-8")
            with self.assertRaisesRegex(ProfileError, "anchored"):
                load_profile(path)
            path.write_text(json.dumps({"diagnostics": [{"kind": "x", "pattern": "^(?P<message>x)(?P<other>y)$"}]}), encoding="utf-8")
            with self.assertRaisesRegex(ProfileError, "unsupported named groups"):
                load_profile(path)

    def test_ansi_and_osc_controls_are_removed_before_matching_and_context(self) -> None:
        log = (
            "before\x1b]52;c;clipboard-secret\x07\x00\n"
            "\x1b]8;;https://untrusted.example/\x1b\\\x1b[31msrc/main.c:12:4: error:\x1b[0m bad\x1b]8;;\x1b\\\n"
            "after\x9d52;c;another-secret\x9c\n"
        )
        summary = summarize_text(log, context_lines=1)
        self.assertEqual(1, len(summary.events))
        event = summary.events[0]
        self.assertEqual("compiler-error", event.kind)
        self.assertEqual("src/main.c:12:4", event.location)
        self.assertEqual("bad", event.message)
        self.assertEqual(("before",), event.context)
        self.assert_safe_event_values(summary)

    def test_malformed_controls_do_not_survive_and_colored_profile_matches(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            profile_file = Path(directory) / "profile.json"
            profile_file.write_text(json.dumps({"diagnostics": [{"kind": "lint-error", "pattern": "^LINT (?P<location>[^:]+): (?P<message>.+)$"}]}), encoding="utf-8")
            summary = summarize_text("context\x01\x1b]52;c;partial\n\x1b[35mLINT docs/a.md: broken\x1b[", profile=load_profile(profile_file))
        self.assertEqual(1, len(summary.events))
        self.assertEqual("broken", summary.events[0].message)
        self.assertEqual(("context",), summary.events[0].context)
        self.assert_safe_event_values(summary)


class CliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tempdir.name)

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    def run_cli(self, *args: str, input_text: str | None = None) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "ci_log_summarizer", *args],
            cwd=self.root,
            env=os.environ | {"PYTHONPATH": str(ROOT / "src")},
            text=True,
            input=input_text,
            capture_output=True,
            check=False,
        )

    def assert_terminal_safe_output(self, output: str) -> None:
        self.assertFalse(
            any(ord(character) < 32 and character != "\n" or 127 <= ord(character) <= 159 for character in output),
            repr(output),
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

    def test_zero_event_limit_still_reports_invalid_utf8_files(self) -> None:
        invalid = self.root / "invalid.log"
        invalid.write_bytes(b"FAIL: test_invalid\n\xff")
        result = self.run_cli("--format", "json", "--max-events", "0", str(invalid))
        self.assertEqual(2, result.returncode)
        self.assertEqual("", result.stderr)
        self.assertEqual("read-error", json.loads(result.stdout)["logs"][0]["error"]["code"])

    def test_invalid_profile_is_clean_exit_two(self) -> None:
        log = self.root / "ci.log"
        log.write_text("all green\n", encoding="utf-8")
        profile = self.root / "profile.json"
        profile.write_text('{"diagnostics": []}', encoding="utf-8")
        result = self.run_cli("--profile", str(profile), str(log))
        self.assertEqual(2, result.returncode)
        self.assertIn("non-empty list", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_cli_neutralizes_terminal_controls_in_text_and_json(self) -> None:
        log = self.root / "unsafe.log"
        log.write_text("prefix\x1b]52;c;clipboard\x07\n\x1b[31msrc/main.c:8: error: bad\x1b[0m\x1b]8;;https://bad.example/\x1b\\\n", encoding="utf-8")
        text_result = self.run_cli(str(log))
        json_result = self.run_cli("--format", "json", str(log))
        self.assertEqual(1, text_result.returncode)
        self.assertEqual(1, json_result.returncode)
        for output in (text_result.stdout, json_result.stdout):
            self.assertNotIn("\x1b", output)
            self.assertNotIn("clipboard", output)
            self.assertNotIn("https://bad.example", output)
            self.assertFalse(
                any(ord(character) < 32 and character != "\n" or 127 <= ord(character) <= 159 for character in output),
                repr(output),
            )

    def test_control_bearing_missing_log_name_is_safe_in_json(self) -> None:
        missing = self.root / "\x1b]52;c;log-clipboard-secret\x07"
        result = self.run_cli("--format", "json", str(missing))
        self.assertEqual(2, result.returncode)
        self.assertEqual("", result.stderr)
        self.assertNotIn("log-clipboard-secret", result.stdout)
        self.assert_terminal_safe_output(result.stdout)
        report = json.loads(result.stdout)["logs"][0]
        self.assertEqual("<unnamed log>", report["log"])
        self.assertIn("cannot read <unnamed log>", report["error"]["message"])

    def test_control_bearing_profile_name_is_safe_in_stderr(self) -> None:
        log = self.root / "clean.log"
        log.write_text("all green\n", encoding="utf-8")
        profile = self.root / "\x1b[31mprofile.json"
        profile.write_text("{", encoding="utf-8")
        result = self.run_cli("--profile", str(profile), str(log))
        self.assertEqual(2, result.returncode)
        self.assertEqual("", result.stdout)
        self.assertIn("cannot read profile profile.json", result.stderr)
        self.assert_terminal_safe_output(result.stderr)

    def test_cli_json_decodes_and_neutralizes_github_annotation_values(self) -> None:
        log = self.root / "escaped-github.log"
        log.write_text(
            "::error file=src%2Cgenerated%25.c,line=14,col=3::bad%0Amessage%1b]52;c;clipboard-secret%07\n",
            encoding="utf-8",
        )
        result = self.run_cli("--format", "json", str(log))
        self.assertEqual(1, result.returncode)
        self.assertNotIn("clipboard-secret", result.stdout)
        self.assert_terminal_safe_output(result.stdout)
        event = json.loads(result.stdout)["logs"][0]["events"][0]
        self.assertEqual("src,generated%.c:14:3", event["location"])
        self.assertEqual("badmessage", event["message"])

    def test_cli_json_extracts_colored_azure_annotation_safely(self) -> None:
        log = self.root / "azure.log"
        log.write_text("\x1b[31m##[error] deployment failed\x1b[0m\n", encoding="utf-8")
        result = self.run_cli("--format", "json", str(log))
        self.assertEqual(1, result.returncode)
        self.assert_terminal_safe_output(result.stdout)
        event = json.loads(result.stdout)["logs"][0]["events"][0]
        self.assertEqual("azure-error", event["kind"])
        self.assertEqual("deployment failed", event["message"])
        self.assertEqual(1, event["source_line"])

    def test_cli_json_extracts_colored_structured_azure_error_safely(self) -> None:
        log = self.root / "azure-structured.log"
        log.write_text("\x1b[31m##vso[task.logissue type=error;sourcepath=src/main.py;linenumber=12;columnnumber=4;] deployment failed\x1b[0m\n", encoding="utf-8")
        result = self.run_cli("--format", "json", str(log))
        self.assertEqual(1, result.returncode)
        self.assert_terminal_safe_output(result.stdout)
        event = json.loads(result.stdout)["logs"][0]["events"][0]
        self.assertEqual("azure-error", event["kind"])
        self.assertEqual("deployment failed", event["message"])
        self.assertEqual("src/main.py:12:4", event["location"])

    def test_cli_json_extracts_colored_teamcity_build_problem_safely(self) -> None:
        log = self.root / "teamcity.log"
        log.write_text("\x1b[31m##teamcity[buildProblem description='deployment failed']\x1b[0m\n", encoding="utf-8")
        result = self.run_cli("--format", "json", str(log))
        self.assertEqual(1, result.returncode)
        self.assert_terminal_safe_output(result.stdout)
        event = json.loads(result.stdout)["logs"][0]["events"][0]
        self.assertEqual("teamcity-build-problem", event["kind"])
        self.assertEqual("deployment failed", event["message"])
        self.assertEqual(1, event["source_line"])

    def test_cli_json_extracts_colored_msvc_diagnostic_safely(self) -> None:
        log = self.root / "msvc.log"
        log.write_text("\x1b[31msrc\\main.cpp(12,4): error C2143: syntax error\x1b[0m\n", encoding="utf-8")
        result = self.run_cli("--format", "json", str(log))
        self.assertEqual(1, result.returncode)
        self.assert_terminal_safe_output(result.stdout)
        event = json.loads(result.stdout)["logs"][0]["events"][0]
        self.assertEqual("compiler-error", event["kind"])
        self.assertEqual("src\\main.cpp:12:4", event["location"])
        self.assertEqual("syntax error", event["message"])

    def test_cli_json_extracts_colored_go_diagnostic_safely(self) -> None:
        log = self.root / "go.log"
        log.write_text("\x1b[31mpkg/main.go:12:4: undefined: missingName\x1b[0m\n", encoding="utf-8")
        result = self.run_cli("--format", "json", str(log))
        self.assertEqual(1, result.returncode)
        self.assert_terminal_safe_output(result.stdout)
        event = json.loads(result.stdout)["logs"][0]["events"][0]
        self.assertEqual("compiler-error", event["kind"])
        self.assertEqual("pkg/main.go:12:4", event["location"])
        self.assertEqual("undefined: missingName", event["message"])

    def test_cli_json_extracts_colored_rust_diagnostic_safely(self) -> None:
        log = self.root / "rust.log"
        log.write_text(
            "\x1b[31merror[E0425]: cannot find value `missing` in this scope\x1b[0m\n"
            "\x1b[36m --> src/main.rs:2:5\x1b[0m\n",
            encoding="utf-8",
        )
        result = self.run_cli("--format", "json", str(log))
        self.assertEqual(1, result.returncode)
        self.assert_terminal_safe_output(result.stdout)
        event = json.loads(result.stdout)["logs"][0]["events"][0]
        self.assertEqual("compiler-error", event["kind"])
        self.assertEqual("src/main.rs:2:5", event["location"])
        self.assertEqual("E0425: cannot find value `missing` in this scope", event["message"])
        self.assertEqual(1, event["source_line"])

    def test_cli_json_extracts_colored_pytest_error_safely(self) -> None:
        log = self.root / "pytest-error.log"
        log.write_text("\x1b[31mERROR tests/test_collect.py\x1b[0m\n", encoding="utf-8")
        result = self.run_cli("--format", "json", str(log))
        self.assertEqual(1, result.returncode)
        self.assert_terminal_safe_output(result.stdout)
        event = json.loads(result.stdout)["logs"][0]["events"][0]
        self.assertEqual("pytest-error", event["kind"])
        self.assertEqual("pytest collection error", event["message"])
        self.assertEqual("tests/test_collect.py", event["location"])
        self.assertEqual(1, event["source_line"])

    def test_stdin_reports_clean_and_failing_logs_in_both_formats(self) -> None:
        clean = self.run_cli("-", input_text="all green\n")
        self.assertEqual(0, clean.returncode)
        self.assertEqual("", clean.stdout)
        text = self.run_cli("-", input_text="FAIL: test_stdin (tests.StdinTests)\n")
        self.assertEqual(1, text.returncode)
        self.assertIn("<stdin>:1: unittest-fail: test_stdin (tests.StdinTests)", text.stdout)
        json_result = self.run_cli("--format", "json", "-", input_text="FAIL: test_stdin (tests.StdinTests)\n")
        self.assertEqual(1, json_result.returncode)
        document = json.loads(json_result.stdout)
        self.assertEqual("<stdin>", document["logs"][0]["log"])
        self.assertEqual("unittest-fail", document["logs"][0]["events"][0]["kind"])

    def test_duplicate_stdin_is_an_exit_two_usage_error(self) -> None:
        result = self.run_cli("-", "-", input_text="FAIL: test_unused\n")
        self.assertEqual(2, result.returncode)
        self.assertIn("at most one '-' log operand", result.stderr)

    def test_control_bearing_unknown_argument_is_safe_usage_error(self) -> None:
        result = self.run_cli("--unknown", "\x1b]52;c;clipboard-secret\x07\t")
        self.assertEqual(2, result.returncode)
        self.assertIn("unrecognized arguments: --unknown", result.stderr)
        self.assertNotIn("clipboard-secret", result.stderr)
        self.assert_terminal_safe_output(result.stderr)

    def test_control_bearing_program_name_cannot_enter_usage_error(self) -> None:
        stderr = io.StringIO()
        with patch.object(sys, "argv", ["\x1b]52;c;clipboard-secret\x07runner"]), redirect_stderr(stderr):
            with self.assertRaises(SystemExit) as raised:
                build_parser().error("forced error")
        self.assertEqual(2, raised.exception.code)
        self.assertIn("usage: ci-log-summarizer", stderr.getvalue())
        self.assertNotIn("clipboard-secret", stderr.getvalue())
        self.assert_terminal_safe_output(stderr.getvalue())

    def test_cli_version_matches_package_version_without_log_operands(self) -> None:
        result = self.run_cli("--version")
        self.assertEqual(0, result.returncode)
        self.assertEqual(f"ci-log-summarizer {__version__}\n", result.stdout)
        self.assertEqual("", result.stderr)

    def test_stdin_iteration_error_is_safe_in_text_and_json(self) -> None:
        class BrokenStdin:
            def __iter__(self) -> "BrokenStdin":
                return self

            def __next__(self) -> str:
                raise OSError(5, "\x1b]52;c;clipboard-secret\x07input failed")

        for args, expect_json in ((["-"], False), (["--format", "json", "-"], True)):
            stdout = io.StringIO()
            stderr = io.StringIO()
            with patch("ci_log_summarizer.cli.sys.stdin", BrokenStdin()), redirect_stdout(stdout), redirect_stderr(stderr):
                self.assertEqual(2, main(args))
            output = stdout.getvalue() if expect_json else stderr.getvalue()
            self.assertNotIn("clipboard-secret", output)
            self.assertIn("cannot read <stdin>: input failed", output)
            self.assert_terminal_safe_output(output)
            if expect_json:
                self.assertEqual("read-error", json.loads(output)["logs"][0]["error"]["code"])
                self.assertEqual("", stderr.getvalue())
            else:
                self.assertEqual("", stdout.getvalue())

    def test_same_basename_reports_have_stable_serialized_order(self) -> None:
        alpha = self.root / "alpha" / "ci.log"
        zulu = self.root / "zulu" / "ci.log"
        alpha.parent.mkdir()
        zulu.parent.mkdir()
        alpha.write_text("FAIL: test_alpha\n", encoding="utf-8")
        zulu.write_text("FAIL: test_zulu\n", encoding="utf-8")
        first = self.run_cli("--format", "json", str(zulu), str(alpha))
        second = self.run_cli("--format", "json", str(alpha), str(zulu))
        self.assertEqual(1, first.returncode)
        self.assertEqual(first.stdout, second.stdout)
        document = json.loads(first.stdout)
        self.assertEqual(["test_alpha", "test_zulu"], [report["events"][0]["message"] for report in document["logs"]])


if __name__ == "__main__":
    unittest.main()
