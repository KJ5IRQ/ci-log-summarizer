# Night Build Plan — harden and stream `ci-log-summarizer`

All log, filename, profile, stdin, and compiler-format work is complete. One terminal-safety edge remains outside those paths: argparse includes unrecognized positional text verbatim in usage errors. An invalid invocation carrying an OSC/CSI argument can therefore inject controls into stderr.

## 1–8. Terminal safety, streaming, profiles, GitHub annotations, compiler formats, and stdin safety — complete

Implemented in commits `c6a9e11`, `4485bd3`, `1dffae1`, `4ed1b5c`, `3c1825d`, `e8cbe16`, `3d70e1f`, and `df85614`.

## 9. Sanitize argparse usage-error arguments — complete

**Priority:** highest — terminal-safe output must include invalid invocation handling, not only normal report/error paths.

**Files:** `src/ci_log_summarizer/cli.py`, `tests/test_parser.py`, `README.md`.

- Use the existing shared normalizer for argparse error messages before the standard formatter writes stderr; preserve argparse’s usage text, exit status 2, and ordinary diagnostics.
- Do not add a separate sanitizer or alter valid command behavior.
- Add a subprocess regression passing an OSC-bearing unknown argument. Assert exit 2, useful unrecognized-argument text, no payload, and no ESC/C0/C1 controls in stderr.
- Document that invalid-invocation diagnostics are also normalized.

**Expected outcome:** every CLI stdout/stderr path, including argparse failures before normal parsing begins, is safe to render.

**Verification:** run `PYTHONPATH=src python -m unittest discover -s tests -v` and `python -m compileall -q src tests`; invoke the installed CLI with a control-bearing unknown argument and inspect its inert exit-2 diagnostic.
