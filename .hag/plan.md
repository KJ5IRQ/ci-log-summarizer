# Night Build Plan — harden and stream `ci-log-summarizer`

The first two hardening tasks are complete. Review found one remaining terminal-safety boundary: log and profile filenames are rendered in CLI output and read/profile errors, but those externally supplied labels were not normalized. A malicious pathname can contain OSC/CSI bytes just as a log line can.

## 1. Sanitize untrusted log text and recognize colorized diagnostics — complete

Implemented in commits `c6a9e11` and `4485bd3`: event content, context, and serialized text are normalized before matching and output; ANSI-colored diagnostics and profile matches work; parsing is incremental and stdin is supported.

## 2. Stream large logs and support standard input — complete

Implemented in commit `4485bd3`: `summarize_lines()` streams with bounded look-behind, regular files iterate UTF-8 text, stdin uses `-`, and colliding basename reports have a serialized tiebreaker.

## 3. Sanitize externally supplied filenames in every user-visible diagnostic — complete

**Priority:** highest — a terminal-safe log body is insufficient when an attacker-controlled artifact/profile name can still inject controls through CLI labels or exception text.

**Files:** `src/ci_log_summarizer/parser.py`, `src/ci_log_summarizer/profile.py`, `src/ci_log_summarizer/cli.py`, `tests/test_parser.py`, `README.md`.

- Make the existing deterministic terminal-control normalization reusable for non-log text without introducing a second sanitizer.
- Apply it to basename labels and to the source names included in `LogReadError` and `ProfileError`; ensure a safe nonempty fallback label is used if normalization removes an entire name.
- Keep schemas and ordinary basename behavior unchanged. Preserve `<stdin>`.
- Add subprocess regressions for OSC/CSI-bearing log and profile paths, covering text stderr and JSON report labels/error messages. Assert no C0/C1/ESC controls or payload survives.
- Document that log and profile filenames, as well as log content, are treated as untrusted terminal text.

**Expected outcome:** every CLI-controlled string that reaches stdout or stderr is safe to render in a terminal.

**Verification:** run `PYTHONPATH=src python -m unittest discover -s tests -v`, `python -m compileall -q src tests`, then invoke the installed CLI against a deliberately control-bearing missing filename and confirm its error is readable and inert.
