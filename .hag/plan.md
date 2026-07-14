# Night Build Plan — ci-log-summarizer

## 1. Build a deterministic CI failure extractor — COMPLETE (2026-07-14)

**Priority:** highest

- Create a dependency-free Python 3.11 package and `ci-log-summarizer` CLI.
- Parse plain text logs without executing embedded commands or following links.
- Extract common GitHub Actions annotations, compiler diagnostics, pytest failures, and unittest FAIL/ERROR summaries.
- Preserve source line numbers, bounded preceding context, deterministic ordering, deduplication, text/JSON output, and useful exit codes.
- Add generated log fixtures, README usage, and subprocess tests.

**Completion standard:** run unit tests, compile sources, perform an editable install, and exercise both CLI entry points.

**Completed:** Added the dependency-free parser and CLI, bounded context/events, deterministic text/JSON reports, GitHub Actions/compiler/pytest/unittest extraction, and generated fixture/subprocess coverage. Tests, compilation, editable installation, and both CLI help paths passed on 2026-07-14.

## 2. Add configurable parser profiles — COMPLETE (2026-07-14)

**Priority:** medium; only after task 1 is green

- Support strict checked-in profile configuration for additional diagnostic regexes.
- Add profile validation and tests for malformed configuration.

**Completed:** Added strict JSON parser profiles with anchored custom patterns, stable kinds, required message capture, optional location capture, and CLI `--profile` support. Tests cover custom extraction plus invalid roots, groups, and patterns; all tests passed on 2026-07-14.
