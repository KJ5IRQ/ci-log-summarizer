# Night Build Plan — harden and stream `ci-log-summarizer`

The parser and custom-profile MVP are complete and its seven tests pass. The next useful work is to make it safe and practical for real CI logs: today text mode writes attacker-controlled terminal escape sequences back to the operator, colorized diagnostics are missed, and every input is loaded fully into memory.

## 1. Sanitize untrusted log text and recognize colorized diagnostics — complete

**Priority:** highest — this is a terminal-injection boundary, not cosmetic cleanup.

**Files:** `src/ci_log_summarizer/parser.py` (or a small new `sanitize.py` module), `tests/test_parser.py`, `README.md`.

- Add one deterministic line-normalization path before matching, context capture, deduplication, and rendering. Remove common ECMA-48 ANSI CSI sequences (including SGR color), OSC sequences terminated by BEL or ST, and stray escape/control bytes so a log cannot emit terminal commands through text output.
- Preserve ordinary Unicode and useful horizontal tabs. Make the treatment of malformed/incomplete escape sequences explicit and fail closed: no ESC/C0/C1 control character from an input log may survive in an `Event` field that text mode prints.
- Apply normalization to both built-in and profile diagnostics so colorized compiler/pytest/custom lines still match. Keep source line numbers tied to physical input lines.
- Add parser and subprocess regressions covering colored diagnostics, OSC 8 hyperlinks, OSC 52 clipboard payloads, malformed escape sequences, and controls in preceding context. Assert diagnostics still extract and neither stdout nor serialized event values contain unsafe controls.
- Document that logs are untrusted text and that terminal controls are neutralized.

**Expected outcome:** text output can safely be printed in a terminal, and ordinary ANSI-colored CI errors are detected rather than silently ignored.

**Verification:** run `PYTHONPATH=src python -m unittest discover -s tests -v` and `python -m compileall -q src tests`; pipe a generated colored compiler error plus an OSC payload through the installed CLI and verify the error is reported while the escape payload is absent.

## 2. Stream large logs and support standard input — complete

**Priority:** high — CI logs are commonly piped and can be hundreds of megabytes.

**Files:** `src/ci_log_summarizer/parser.py`, `src/ci_log_summarizer/cli.py`, `tests/test_parser.py`, `README.md`.

- Introduce a public/internal `summarize_lines(Iterable[str], ...)` core using a bounded `collections.deque` for preceding context and the existing bounded event list. Keep `summarize_text` as a compatibility wrapper and change `summarize_file` to iterate an explicitly opened UTF-8 text stream instead of `Path.read_text()`/`splitlines()`.
- Accept `-` as a log operand and consume `sys.stdin` without closing it. Give it the stable label `<stdin>`, reject multiple `-` operands with a concise exit-2 error, and preserve the existing text/JSON schemas and exit semantics.
- Make read failures that occur during iteration (including invalid UTF-8) surface as `LogReadError`; ensure file handles are closed on success and failure.
- Add tests with a single-pass generator to prove incremental parsing and bounded look-behind, a subprocess stdin test for clean and failing logs in both formats, duplicate-stdin validation, and an invalid-UTF-8 streamed file regression.
- While touching report ordering, add a deterministic serialized-report tiebreaker so two input paths with the same basename produce byte-identical JSON regardless of argument order.
- Update usage examples and API behavior in `README.md`.

**Expected outcome:** users can run `producer | ci-log-summarizer -`, regular files no longer need to fit in memory, and colliding basenames do not undermine deterministic output.

**Verification:** run the full unittest and compileall commands; install editable with `.venv/bin/pip install -e .`; exercise stdin through both `.venv/bin/ci-log-summarizer -` and `PYTHONPATH=src python -m ci_log_summarizer -`; generate a large temporary log under a memory limit and confirm extraction completes with bounded resident memory.
