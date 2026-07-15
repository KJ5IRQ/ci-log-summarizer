# Night Build Plan — harden and stream `ci-log-summarizer`

The package now has regression CI. Parser review found a real format gap in pytest itself: collection and fixture failures use short-summary lines beginning `ERROR path/to/test.py` (optionally with `::node` and a ` - message` suffix), while only pytest `FAILED` entries are recognized.

## 1–18. Terminal safety, streaming, profiles, diagnostics, CLI safety, package API, release metadata, CI annotations, and continuous integration — complete

Implemented in commits through `6575f99`.

## 19. Recognize pytest ERROR short-summary entries — complete

**Priority:** high — collection/fixture errors can fail a test job before any test reaches the existing `FAILED` format, leaving summaries falsely clean.

**Files:** `src/ci_log_summarizer/parser.py`, `tests/test_parser.py`, `README.md`.

- Add a narrow pytest-error matcher for `ERROR` summary lines with a Python test path, optional node id, and optional message.
- Emit `pytest-error` events with the test node as location and a useful fallback for message-less collection failures.
- Avoid matching generic uppercase `ERROR` log lines and preserve unittest `ERROR:` recognition.
- Run matching after normalized input processing and cover color/control safety, context, fallback, deduplication, negative cases, and CLI JSON output.
- Document pytest ERROR summary support.

**Expected outcome:** pytest collection and fixture failures are surfaced consistently with ordinary failed-test summaries without broad false positives.

**Verification:** run `PYTHONPATH=src python -m unittest discover -s tests -v`, `python -m compileall -q src tests`, and pipe a colored pytest `ERROR tests/test_example.py` summary through the installed CLI in JSON mode.
