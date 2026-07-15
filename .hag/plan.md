# Night Build Plan — harden and stream `ci-log-summarizer`

All parser formats and prior terminal-safety work are complete. Review found one remaining inconsistent error path: an `OSError` or decode failure raised while iterating `sys.stdin` is interpolated with raw `str(error)`, unlike file and profile errors that use `safe_error_detail`. An unusual stdin backend can therefore still place terminal controls in output.

## 1–6. Log safety, streaming, filename safety, GitHub escaping, MSVC, and Go diagnostics — complete

Implemented in commits `c6a9e11`, `4485bd3`, `1dffae1`, `4ed1b5c`, `3c1825d`, and `e8cbe16`.

## 7. Apply safe error rendering to stdin iteration failures — complete

**Priority:** highest — the CLI promises terminal-safe output, and stdin has one remaining exception-rendering path outside the shared sanitizer.

**Files:** `src/ci_log_summarizer/cli.py`, `tests/test_parser.py`, `README.md`.

- Replace raw stdin exception interpolation with the existing shared `safe_error_detail` helper while retaining the stable `<stdin>` label and read-error schema.
- Add a regression with an iterable stdin surrogate that raises an `OSError` containing OSC/CSI controls. Exercise both text stderr and JSON report paths through `cli.main` with redirected streams.
- Assert the emitted messages retain a useful safe detail and contain no ESC/C0/C1 controls or injected payload.
- Document that read errors from stdin receive the same normalization treatment as file/profile errors.

**Expected outcome:** all error rendering paths, including unusual stdin reader failures, are terminal-safe.

**Verification:** run `PYTHONPATH=src python -m unittest discover -s tests -v` and `python -m compileall -q src tests`.
