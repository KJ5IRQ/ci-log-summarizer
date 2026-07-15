# Night Build Plan — harden and stream `ci-log-summarizer`

The CLI and parser hardening work is complete. The documented API has one mismatch: README calls `summarize_lines(iterable, ...)` public, but the package root does not export it even though it exports the older text/file wrappers. Consumers following the public API description receive an import failure.

## 1–11. Terminal safety, streaming, profiles, GitHub annotations, compiler formats, stdin, argparse, and file validation — complete

Implemented in commits through `7b02438`.

## 12. Export the documented streaming API from the package root — complete

**Priority:** high — public documentation and the importable API must agree, especially for the streaming entry point that makes this package practical for large CI logs.

**Files:** `src/ci_log_summarizer/__init__.py`, `tests/test_parser.py`, `README.md`.

- Re-export `summarize_lines` and include it in `__all__`, alongside the existing `summarize_text` and `summarize_file` wrappers.
- Add an API regression importing it from `ci_log_summarizer` and exercising a single-pass iterable through the public import.
- Add a concise API import example to README without changing behavior or schemas.

**Expected outcome:** the documented streaming API is directly usable from the package root and remains consistent with the CLI implementation.

**Verification:** run `PYTHONPATH=src python -m unittest discover -s tests -v` and `python -m compileall -q src tests`; execute a package-root import and summarize a streamed failure.
