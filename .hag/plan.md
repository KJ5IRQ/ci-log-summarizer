# Night Build Plan — harden and stream `ci-log-summarizer`

The terminal-safety and parser work is complete. A streaming regression remains: `summarize_file(..., max_events=0)` opens a file but returns before iterating it, so malformed UTF-8 is silently accepted as a clean log. Before streaming, the compatibility path decoded the complete file even with an event limit of zero; unreadable files must still be exit-2 failures.

## 1–9. Terminal safety, streaming, profiles, GitHub annotations, compiler formats, stdin, and argparse safety — complete

Implemented in commits through `03f880e`.

## 10. Preserve streamed-file decode failures when max-events is zero — complete

**Priority:** highest — an invalid UTF-8 log currently exits cleanly when `--max-events 0`, contradicting unreadable-log semantics and the prior behavior.

**Files:** `src/ci_log_summarizer/parser.py`, `tests/test_parser.py`, `README.md`.

- When `summarize_file` receives `max_events=0`, iterate the explicitly opened UTF-8 stream solely to validate reads and decoding, while retaining no events or context.
- Preserve existing negative-option validation and `LogReadError` wrapping for open and iteration failures.
- Keep `summarize_lines(..., max_events=0)` non-consuming for callers that deliberately supply an arbitrary iterable; this change is specifically file-read correctness.
- Add direct and CLI JSON regressions for invalid UTF-8 files with zero max events, plus a valid zero-limit file case.
- Document that max-events limits reports, not UTF-8/read validation for regular files.

**Expected outcome:** every regular-file read failure remains an exit-2 error regardless of event limit, without restoring whole-file memory usage.

**Verification:** run `PYTHONPATH=src python -m unittest discover -s tests -v` and `python -m compileall -q src tests`.
